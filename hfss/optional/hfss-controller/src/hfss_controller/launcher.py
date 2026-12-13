import os
import shutil
import subprocess
import time
from pathlib import Path

from .errors import (BridgeError, RELAY_NOT_READY, SESSION_BINDING_MISMATCH,
                     SESSION_LAUNCH_FAILED)
from .process_info import current_user_aedt_processes, process_record
from .session import create_session, update_session
from .util import copy_atomic, read_json


def relay_source_path():
    return Path(__file__).resolve().parent / "resources" / "hfss_relay.py"


def _wait_for_ready(directory, timeout):
    relay_status = directory / "status" / "relay.json"
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if relay_status.is_file():
            value = read_json(relay_status)
            if value.get("state") == "READY":
                return value
            if value.get("state") == "FAILED":
                raise BridgeError(RELAY_NOT_READY, "Relay failed during startup", value)
        time.sleep(0.5)
    raise BridgeError(RELAY_NOT_READY, "Timed out waiting for Relay", {"timeout_seconds": timeout})


def launch(config):
    existing = current_user_aedt_processes()
    if config["safety"].get("require_no_unowned_same_user_aedt", True) and existing:
        raise BridgeError(SESSION_LAUNCH_FAILED, "Existing same-user AEDT processes prevent a conservatively bound launch",
                          {"processes": existing})
    directory, manifest = create_session(config)
    relay_snapshot = directory / "relay" / "hfss_relay.py"
    copy_atomic(relay_source_path(), relay_snapshot)
    snapshot_name = "config.snapshot" + (Path(config["_config_path"]).suffix or ".yaml")
    shutil.copyfile(config["_config_path"], directory / snapshot_name)
    stdout_handle = (directory / "logs" / "launcher.stdout.log").open("ab", buffering=0)
    stderr_handle = (directory / "logs" / "launcher.stderr.log").open("ab", buffering=0)
    env = os.environ.copy()
    env["HFSS_BRIDGE_SESSION_DIR"] = str(directory)
    env["HFSS_BRIDGE_INSTALL_ROOT"] = str(Path(config["installation"]["root"]).resolve())
    env["HFSS_BRIDGE_POLL_INTERVAL_MS"] = str(config["relay"].get("poll_interval_ms", 500))
    env["HFSS_BRIDGE_UI_PUMP_INTERVAL_MS"] = str(config["relay"].get("ui_pump_interval_ms", 20))
    guide = config["installation"].get("scripting_guide")
    if guide:
        env["HFSS_BRIDGE_SCRIPTING_GUIDE"] = str(guide)
    if config.get("display", {}).get("display"):
        env["DISPLAY"] = str(config["display"]["display"])
    if config.get("display", {}).get("xauthority"):
        env["XAUTHORITY"] = str(config["display"]["xauthority"])
    command = [str(config["installation"]["launcher"]), "-RunScript", str(relay_snapshot)]
    try:
        process = subprocess.Popen(command, env=env, stdin=subprocess.DEVNULL,
                                   stdout=stdout_handle, stderr=stderr_handle, start_new_session=True)
    except Exception as exc:
        stdout_handle.close()
        stderr_handle.close()
        update_session(directory, state="LAUNCH_FAILED")
        raise BridgeError(SESSION_LAUNCH_FAILED, "Could not start HFSS", {"reason": str(exc), "command": command})
    finally:
        stdout_handle.close()
        stderr_handle.close()
    update_session(directory, state="STARTING", launcher_pid=process.pid)
    try:
        ready = _wait_for_ready(directory, float(config["relay"].get("ready_timeout_seconds", 180)))
    except BridgeError:
        relay_status = directory / "status" / "relay.json"
        status = read_json(relay_status) if relay_status.is_file() else {}
        update_session(
            directory,
            state="FAILED" if status.get("state") == "FAILED" else "RELAY_NOT_READY",
            interaction_mode=status.get("interaction_mode"),
        )
        raise
    aedt_pid = ready.get("aedt_pid")
    identity = process_record(aedt_pid) if aedt_pid else {"alive": False}
    aedt_start_ticks = ready.get("aedt_start_ticks")
    relay_instance_id = ready.get("relay_instance_id")
    identity_mismatch = (
        not aedt_pid or
        not identity.get("alive") or
        not relay_instance_id or
        (os.name == "posix" and (
            aedt_start_ticks is None or
            identity.get("start_ticks") != aedt_start_ticks
        ))
    )
    if identity_mismatch:
        update_session(directory, state="BINDING_MISMATCH", aedt_pid=aedt_pid)
        raise BridgeError(
            SESSION_BINDING_MISMATCH,
            "Relay did not report a verifiable AEDT process identity",
            {"relay": ready, "process": identity},
        )
    manifest = update_session(
        directory,
        state="READY",
        interaction_mode=ready.get("interaction_mode", "IDLE_INTERACTIVE"),
        launcher_pid=process.pid,
        aedt_pid=aedt_pid,
        aedt_start_ticks=aedt_start_ticks,
        relay_instance_id=relay_instance_id,
        interactive_lease=ready.get("interactive_lease"),
    )
    return {"session": manifest, "relay": ready, "context": read_json(directory / "status" / "context.json")}
