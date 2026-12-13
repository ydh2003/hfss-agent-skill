import json
import hashlib
import os
import shutil
import time
from pathlib import Path

from . import __version__
from .errors import (BridgeError, RELAY_BUSY, RELAY_STOPPED,
                     SESSION_BINDING_MISMATCH, TASK_SUBMISSION_FAILED)
from .util import atomic_write_json, read_json, sha256_file, sortable_id, utc_now


def _ensure_relay_accepting_tasks(session_dir):
    session_path = Path(session_dir) / "session.json"
    status_path = Path(session_dir) / "status" / "relay.json"
    if not status_path.is_file():
        return
    status = read_json(status_path)
    if session_path.is_file():
        session = read_json(session_path)
        for name in ("aedt_pid", "aedt_start_ticks", "relay_instance_id"):
            expected = session.get(name)
            if expected is not None and status.get(name) != expected:
                raise BridgeError(
                    SESSION_BINDING_MISMATCH,
                    "Relay status does not match the bound session identity",
                    {"field": name, "expected": expected, "relay": status},
                )
    lease = status.get("interactive_lease") or {}
    if (status.get("state") in ("STOPPED", "DETACHED") or
            lease.get("state") in ("ACTIVE", "EXPIRED")):
        message = (
            "Relay has a manual-interaction lease; release the exact lease token "
            "before submitting a task"
            if lease.get("state") in ("ACTIVE", "EXPIRED") else
            "Relay is stopped for interactive GUI use; resume it before submitting a task"
        )
        raise BridgeError(
            RELAY_STOPPED,
            message,
            {"relay": status},
        )
    if (status.get("state") == "BLOCKED" or
            status.get("interaction_mode") == "MODAL_BLOCKED_INTERACTIVE"):
        raise BridgeError(
            RELAY_BUSY,
            "Relay detected a modal GUI window and will not accept automation",
            {"relay": status},
        )
    if status.get("state") == "FAILED":
        raise BridgeError(
            TASK_SUBMISSION_FAILED,
            "Relay is in a failed state",
            {"relay": status},
        )


def _existing_idempotent_task(session_dir, key):
    if not key:
        return None
    tasks = Path(session_dir) / "tasks"
    for state in ("pending", "running", "completed", "failed", "orphaned"):
        for directory in (tasks / state).glob("*"):
            manifest = directory / "manifest.json"
            try:
                value = json.loads(manifest.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if value.get("idempotency_key") == key:
                return {"task_id": value.get("task_id"), "state": state.upper(), "reused": True}
    return None


def submit_task(session_dir, session_id, kind, request_source=None, request_value=None,
                mode="isolated", idempotency_key=None):
    if kind not in ("script", "context", "inspect"):
        raise BridgeError(TASK_SUBMISSION_FAILED, "Unsupported task kind", {"kind": kind})
    _ensure_relay_accepting_tasks(session_dir)
    idempotency_dir = None
    owns_idempotency = False
    if idempotency_key:
        key_hash = hashlib.sha256(idempotency_key.encode("utf-8")).hexdigest()
        idempotency_dir = Path(session_dir) / "tasks" / "idempotency" / key_hash
        try:
            idempotency_dir.mkdir()
            owns_idempotency = True
        except FileExistsError:
            deadline = time.monotonic() + 5.0
            while time.monotonic() < deadline:
                existing = _existing_idempotent_task(session_dir, idempotency_key)
                if existing:
                    return existing
                record = idempotency_dir / "record.json"
                if record.is_file():
                    value = json.loads(record.read_text(encoding="utf-8"))
                    value["reused"] = True
                    return value
                time.sleep(0.05)
            raise BridgeError(TASK_SUBMISSION_FAILED, "An idempotent submission is still unresolved",
                              {"idempotency_key_sha256": key_hash})
    task_id = sortable_id("task-")
    tasks = Path(session_dir) / "tasks"
    staging = tasks / "incoming" / (task_id + ".part")
    pending = tasks / "pending" / task_id
    try:
        staging.mkdir()
        if kind == "script":
            request_name = "request.py"
            shutil.copyfile(request_source, staging / request_name)
        else:
            request_name = "request.json"
            atomic_write_json(staging / request_name, request_value or {})
        digest = sha256_file(staging / request_name)
        (staging / "request.sha256").write_text(digest + "  " + request_name + "\n", encoding="ascii")
        manifest = {
            "schema_version": 1,
            "session_id": session_id,
            "task_id": task_id,
            "kind": kind,
            "mode": mode,
            "idempotency_key": idempotency_key,
            "submitted_at": utc_now(),
            "request_file": request_name,
            "request_sha256": digest,
            "client": {"name": "hfss-controller", "version": __version__},
        }
        atomic_write_json(staging / "manifest.json", manifest)
        os.replace(staging, pending)
        result = {"task_id": task_id, "state": "PENDING", "reused": False, "request_sha256": digest}
        if idempotency_dir is not None:
            atomic_write_json(idempotency_dir / "record.json", result)
        return result
    except Exception as exc:
        if staging.exists():
            shutil.rmtree(staging, ignore_errors=True)
        if owns_idempotency and idempotency_dir is not None and idempotency_dir.exists():
            shutil.rmtree(idempotency_dir, ignore_errors=True)
        if isinstance(exc, BridgeError):
            raise
        raise BridgeError(TASK_SUBMISSION_FAILED, "Task submission failed", {"reason": str(exc)})
