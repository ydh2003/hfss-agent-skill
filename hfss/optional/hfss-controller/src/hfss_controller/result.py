from pathlib import Path

from .task import locate_task, task_result
from .util import read_json


def expanded_result(session_dir, task_id, include_payload=False):
    value = task_result(session_dir, task_id)
    if not include_payload:
        return value
    _, directory = locate_task(session_dir, task_id)
    payloads = {}
    for name in ("stdout.txt", "stderr.txt", "traceback.txt", "result.repr.txt"):
        path = directory / name
        if path.is_file():
            payloads[name] = path.read_text(encoding="utf-8", errors="replace")
    for name in ("script_result.json", "hfss_messages.before.json", "hfss_messages.after.json", "artifacts.json"):
        path = directory / name
        if path.is_file():
            payloads[name] = read_json(path)
    value["payloads"] = payloads
    return value

