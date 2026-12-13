import os
from pathlib import Path

from . import PROTOCOL_VERSION, __version__
from .errors import BridgeError, SESSION_LOST
from .util import atomic_write_json, ensure_private_directory, read_json, sortable_id, utc_now


TASK_STATES = ("incoming", "pending", "running", "completed", "failed", "orphaned", "idempotency")


def session_root(config):
    mode = int(config["safety"].get("session_directory_mode", "0700"), 8)
    return ensure_private_directory(config["storage"]["session_root"], mode)


def create_session(config):
    root = session_root(config)
    session_id = sortable_id("session-")
    directory = root / session_id
    mode = int(config["safety"].get("session_directory_mode", "0700"), 8)
    ensure_private_directory(directory, mode)
    for child in ("relay", "status", "logs"):
        ensure_private_directory(directory / child, mode)
    for state in TASK_STATES:
        ensure_private_directory(directory / "tasks" / state, mode)
    manifest = {
        "schema_version": 1,
        "session_id": session_id,
        "created_at": utc_now(),
        "config_path": config["_config_path"],
        "session_dir": str(directory),
        "launcher_pid": None,
        "aedt_pid": None,
        "aedt_start_ticks": None,
        "relay_instance_id": None,
        "interactive_lease": None,
        "relay_version": __version__,
        "protocol_version": PROTOCOL_VERSION,
        "state": "CREATED",
    }
    atomic_write_json(directory / "session.json", manifest, mode)
    return directory, manifest


def resolve_session(config, session):
    candidate = Path(session).expanduser()
    if candidate.is_dir():
        directory = candidate.resolve()
    else:
        directory = (Path(config["storage"]["session_root"]) / session).resolve()
    manifest_path = directory / "session.json"
    if not manifest_path.is_file():
        raise BridgeError(SESSION_LOST, "Session was not found", {"session": session, "path": str(directory)})
    manifest = read_json(manifest_path)
    if manifest.get("session_dir") and Path(manifest["session_dir"]).resolve() != directory:
        raise BridgeError(SESSION_LOST, "Session manifest path does not match its directory", {"path": str(directory)})
    if os.name == "posix" and directory.stat().st_uid != os.getuid():
        raise BridgeError(SESSION_LOST, "Session is not owned by the current user", {"path": str(directory)})
    return directory, manifest


def update_session(directory, **changes):
    path = Path(directory) / "session.json"
    manifest = read_json(path)
    manifest.update(changes)
    atomic_write_json(path, manifest)
    return manifest


def session_info(config, session):
    directory, manifest = resolve_session(config, session)
    manifest["session_dir_exists"] = directory.is_dir()
    return manifest
