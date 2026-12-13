from pathlib import Path

from .errors import BridgeError, RELAY_BUSY
from .process_info import (pid_alive, pid_identity_matches, process_record,
                           related_processes)
from .session import resolve_session
from .task import locate_task, wait_for_task
from .transport import submit_task
from .util import age_seconds, read_json


def context_bundle(config, session):
    directory, manifest = resolve_session(config, session)
    path = directory / "status" / "context.json"
    context = read_json(path) if path.is_file() else {
        "schema_version": 1,
        "collected_at": None,
        "hfss_context_stale": True,
        "stale_reason": "NO_CONTEXT_SNAPSHOT",
        "errors": {},
    }
    current_path = directory / "status" / "current_task.json"
    current = read_json(current_path) if current_path.is_file() else None
    context["bridge_facts"] = {
        "session_id": manifest["session_id"],
        "session_state": manifest.get("state"),
        "launcher_process": process_record(manifest.get("launcher_pid")) if manifest.get("launcher_pid") else None,
        "aedt_process": process_record(manifest.get("aedt_pid")) if manifest.get("aedt_pid") else None,
        "aedt_process_alive": pid_alive(manifest.get("aedt_pid")),
        "aedt_process_identity_matches": pid_identity_matches(
            manifest.get("aedt_pid"), manifest.get("aedt_start_ticks")
        ),
        "relay_instance_id": manifest.get("relay_instance_id"),
        "session_processes": related_processes((manifest.get("launcher_pid"), manifest.get("aedt_pid"))),
        "context_age_seconds": age_seconds(path),
        "heartbeat_age_seconds": age_seconds(directory / "status" / "heartbeat.json"),
        "current_task": current,
    }
    if current and current.get("state") == "RUNNING":
        context["hfss_context_stale"] = True
        context["stale_reason"] = "TASK_RUNNING"
        context["task_state"] = "RUNNING"
        context["last_hfss_context_collected_at"] = context.get("collected_at")
    return context


def refresh_context(config, session, timeout=30.0):
    directory, manifest = resolve_session(config, session)
    submission = submit_task(directory, manifest["session_id"], "context", request_value={})
    status = wait_for_task(directory, submission["task_id"], timeout)
    if status["task_state"] in ("COMPLETED", "FAILED"):
        return context_bundle(config, session)
    return {"refresh_task": status, "context": context_bundle(config, session)}


def inspect_runtime(config, session, target, pattern=None, with_doc=False, include_members=False, timeout=30.0):
    directory, manifest = resolve_session(config, session)
    current_path = directory / "status" / "current_task.json"
    if current_path.is_file():
        current = read_json(current_path)
        if current.get("state") == "RUNNING":
            raise BridgeError(RELAY_BUSY, "Relay is executing another task", {"current_task": current})
    request = {
        "target": target.replace("active-project", "active_project").replace("active-design", "active_design"),
        "pattern": pattern,
        "include_docs": bool(with_doc),
        "include_members": bool(include_members or not pattern),
    }
    submission = submit_task(directory, manifest["session_id"], "inspect", request_value=request)
    status = wait_for_task(directory, submission["task_id"], timeout)
    if status["task_state"] not in ("COMPLETED", "FAILED"):
        return status
    _, task_dir = locate_task(directory, submission["task_id"])
    result_path = task_dir / "management_result.json"
    if result_path.is_file():
        return read_json(result_path)
    return status
