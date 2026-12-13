import time
from pathlib import Path

from .errors import BridgeError, CLIENT_TIMEOUT, RESULT_NOT_READY, TASK_NOT_FOUND
from .util import age_seconds, read_json


STATE_ORDER = ("pending", "running", "completed", "failed", "orphaned")


def locate_task(session_dir, task_id):
    tasks = Path(session_dir) / "tasks"
    for state in STATE_ORDER:
        directory = tasks / state / task_id
        if directory.is_dir():
            return state.upper(), directory
    raise BridgeError(TASK_NOT_FOUND, "Task was not found", {"task_id": task_id})


def task_status(session_dir, task_id):
    state, directory = locate_task(session_dir, task_id)
    value = {"task_id": task_id, "task_state": state, "task_dir": str(directory)}
    manifest_path = directory / "manifest.json"
    if manifest_path.is_file():
        value["manifest"] = read_json(manifest_path)
    result_path = directory / "task_result.json"
    if result_path.is_file():
        value["result_summary"] = read_json(result_path)
    value["state_age_seconds"] = age_seconds(directory)
    return value


def wait_for_task(session_dir, task_id, timeout=60.0, poll_interval=0.25):
    deadline = time.monotonic() + timeout
    while True:
        status = task_status(session_dir, task_id)
        if status["task_state"] in ("COMPLETED", "FAILED", "ORPHANED"):
            return status
        if time.monotonic() >= deadline:
            return {
                "task_id": task_id,
                "task_state": status["task_state"],
                "client_status": CLIENT_TIMEOUT,
                "client_timeout_seconds": timeout,
            }
        time.sleep(poll_interval)


def task_result(session_dir, task_id):
    state, directory = locate_task(session_dir, task_id)
    path = directory / "task_result.json"
    if not path.is_file():
        raise BridgeError(RESULT_NOT_READY, "Task result is not ready", {"task_id": task_id, "state": state})
    value = read_json(path)
    value["task_dir"] = str(directory)
    return value

