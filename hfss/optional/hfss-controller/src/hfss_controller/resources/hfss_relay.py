from __future__ import print_function

# This file intentionally targets IronPython 2.7. Keep it independent from the
# Python 3 package and do not introduce Python 3-only syntax.

import hashlib
import json
import os
import sys
import time
import traceback
import uuid
from StringIO import StringIO


RELAY_VERSION = "0.1.0a3+manual.1"
PROTOCOL_VERSION = 1
MANUAL = globals().get("_manual_session")
SESSION_DIR = MANUAL["folder"] if MANUAL else os.environ["HFSS_BRIDGE_SESSION_DIR"]
INSTALL_ROOT = MANUAL["target"]["install"] if MANUAL else os.environ["HFSS_BRIDGE_INSTALL_ROOT"]
TASK_POLL_INTERVAL_MS = max(50, int(os.environ.get("HFSS_BRIDGE_POLL_INTERVAL_MS", "500")))
TASK_POLL_SECONDS = TASK_POLL_INTERVAL_MS / 1000.0
UI_PUMP_INTERVAL_MS = max(5, int(os.environ.get("HFSS_BRIDGE_UI_PUMP_INTERVAL_MS", "20")))
UI_PUMP_SECONDS = UI_PUMP_INTERVAL_MS / 1000.0
HEARTBEAT_SECONDS = max(1.0, float(os.environ.get("HFSS_BRIDGE_HEARTBEAT_SECONDS", "5")))
SCRIPTING_GUIDE = os.environ.get("HFSS_BRIDGE_SCRIPTING_GUIDE")
SCRIPTENV_DIR = os.path.join(INSTALL_ROOT, "PythonFiles", "DesktopPlugin")
if not MANUAL and SCRIPTENV_DIR not in sys.path:
    sys.path.insert(0, SCRIPTENV_DIR)

STATUS_DIR = os.path.join(SESSION_DIR, "status")
LOG_DIR = os.path.join(SESSION_DIR, "logs")
TASKS_DIR = os.path.join(SESSION_DIR, "tasks")
PENDING_DIR = os.path.join(TASKS_DIR, "pending")
RUNNING_DIR = os.path.join(TASKS_DIR, "running")
COMPLETED_DIR = os.path.join(TASKS_DIR, "completed")
FAILED_DIR = os.path.join(TASKS_DIR, "failed")
ORPHANED_DIR = os.path.join(TASKS_DIR, "orphaned")
LOG_PATH = os.path.join(LOG_DIR, "relay.log")
SESSION_PATH = os.path.join(SESSION_DIR, "session.json")
CONTROL_REQUEST_PATH = os.path.join(STATUS_DIR, "control.request.json")
INTERACTIVE_LEASE_PATH = os.path.join(STATUS_DIR, "interactive.lease.json")
LEGACY_STOP_REQUEST_PATH = os.path.join(STATUS_DIR, "stop.request")
BOOTSTRAP_THREAD_ID = None
CALLBACK_THREAD_ID = None
RELAY_INSTANCE_ID = None
AEDT_START_TICKS = None
INTERACTIVE_LEASE = None
UI_PUMP_COUNT = 0
UI_PUMP_LAST_AT = None
UI_PUMP_MAX_GAP_SECONDS = 0.0


def now():
    return time.strftime("%Y-%m-%dT%H:%M:%S%z")


def ensure_dir(path):
    if not os.path.isdir(path):
        os.makedirs(path)


def write_text(path, value):
    temporary = path + ".tmp"
    handle = open(temporary, "w")
    try:
        handle.write(value)
        if value and not value.endswith("\n"):
            handle.write("\n")
    finally:
        handle.close()
    if os.path.exists(path):
        os.remove(path)
    os.rename(temporary, path)


def write_json(path, value):
    write_text(path, json.dumps(value, sort_keys=True, indent=2))


def read_json(path):
    handle = open(path, "r")
    try:
        return json.load(handle)
    finally:
        handle.close()


def log(message):
    line = "%s %s" % (now(), message)
    handle = open(LOG_PATH, "a")
    try:
        handle.write(line + "\n")
    finally:
        handle.close()
    print(line)


def process_start_ticks(pid):
    try:
        handle = open("/proc/%d/stat" % int(pid), "r")
        try:
            raw = handle.read()
        finally:
            handle.close()
        end = raw.rfind(")")
        if end < 0:
            return None
        fields = raw[end + 2:].split()
        if len(fields) < 20:
            return None
        return int(fields[19])
    except BaseException:
        return None


def modal_health():
    """Best-effort, read-only WinForms modal detection."""
    try:
        forms = []
        blocking = []
        for form in Application.OpenForms:
            visible = bool(form.Visible)
            modal = bool(form.Modal)
            record = {
                "title": str(form.Text or ""),
                "visible": visible,
                "modal": modal,
                "enabled": bool(form.Enabled),
            }
            forms.append(record)
            if visible and modal:
                blocking.append(record)
        return {
            "status": "BLOCKING_MODAL" if blocking else "CLEAR",
            "source": "System.Windows.Forms.Application.OpenForms",
            "blocking_forms": blocking,
            "visible_form_count": len([item for item in forms if item["visible"]]),
        }
    except BaseException:
        return {
            "status": "UNAVAILABLE",
            "source": "System.Windows.Forms.Application.OpenForms",
            "error": traceback.format_exc(),
        }


def write_interactive_lease():
    if INTERACTIVE_LEASE is not None:
        write_json(INTERACTIVE_LEASE_PATH, INTERACTIVE_LEASE)
        context_path = os.path.join(STATUS_DIR, "context.json")
        if os.path.isfile(context_path):
            try:
                value = read_json(context_path)
                relay = value.get("relay") or {}
                relay["interactive_lease"] = INTERACTIVE_LEASE
                relay["instance_id"] = RELAY_INSTANCE_ID
                relay["aedt_start_ticks"] = AEDT_START_TICKS
                value["relay"] = relay
                write_json(context_path, value)
            except BaseException:
                try:
                    log("CONTEXT_LEASE_METADATA_UPDATE_FAILED")
                except BaseException:
                    pass


def update_session_lifecycle(state, interaction_mode):
    try:
        value = read_json(SESSION_PATH)
        value["state"] = state
        if MANUAL:
            value["aedt_pid"] = int(oDesktop.GetProcessID())
        value["interaction_mode"] = interaction_mode
        value["aedt_start_ticks"] = AEDT_START_TICKS
        value["relay_instance_id"] = RELAY_INSTANCE_ID
        value["interactive_lease"] = INTERACTIVE_LEASE
        value["lifecycle_updated_at"] = now()
        write_json(SESSION_PATH, value)
        return True
    except BaseException:
        try:
            log("SESSION_LIFECYCLE_UPDATE_FAILED")
        except BaseException:
            pass
        return False


def write_relay_status(state, interaction_mode, aedt_pid, request_id=None, error=None,
                       session_state_synced=None):
    value = {
        "schema_version": 1,
        "state": state,
        "interaction_mode": interaction_mode,
        "updated_at": now(),
        "relay_version": RELAY_VERSION,
        "protocol_version": PROTOCOL_VERSION,
        "aedt_pid": aedt_pid,
        "aedt_start_ticks": AEDT_START_TICKS,
        "relay_instance_id": RELAY_INSTANCE_ID,
        "interactive_lease": INTERACTIVE_LEASE,
        "modal_health": modal_health(),
        "task_poll_interval_ms": TASK_POLL_INTERVAL_MS,
        "ui_pump_interval_ms": UI_PUMP_INTERVAL_MS,
        "callback_dispatch": "System.Windows.Forms.Application.DoEvents",
        "bootstrap_thread_id": BOOTSTRAP_THREAD_ID,
        "callback_thread_id": CALLBACK_THREAD_ID,
        "callback_thread_matches_bootstrap": (
            CALLBACK_THREAD_ID is not None and CALLBACK_THREAD_ID == BOOTSTRAP_THREAD_ID),
        "ui_pump_count": UI_PUMP_COUNT,
        "ui_pump_max_gap_seconds": UI_PUMP_MAX_GAP_SECONDS,
        "aedt_start_ticks": AEDT_START_TICKS,
        "relay_instance_id": RELAY_INSTANCE_ID,
        "interactive_lease": INTERACTIVE_LEASE,
        "modal_health": modal_health(),
    }
    if request_id is not None:
        value["last_control_request_id"] = request_id
    if error is not None:
        value["error"] = error
    if session_state_synced is not None:
        value["session_state_synced"] = bool(session_state_synced)
    write_json(os.path.join(STATUS_DIR, "relay.json"), value)
    return value


def write_heartbeat(state, interaction_mode, current_task_id=None):
    write_json(os.path.join(STATUS_DIR, "heartbeat.json"), {
        "schema_version": 1,
        "state": state,
        "interaction_mode": interaction_mode,
        "current_task_id": current_task_id,
        "ui_pump_count": UI_PUMP_COUNT,
        "ui_pump_max_gap_seconds": UI_PUMP_MAX_GAP_SECONDS,
        "updated_at": now(),
    })


def sha256_file(path):
    digest = hashlib.sha256()
    handle = open(path, "rb")
    try:
        while True:
            block = handle.read(1024 * 1024)
            if not block:
                break
            digest.update(block)
    finally:
        handle.close()
    return digest.hexdigest()


def json_safe(value, limit=10000):
    if value is None or isinstance(value, (str, unicode, int, long, float, bool)):
        return value
    if isinstance(value, dict):
        result = {}
        count = 0
        for key, item in value.items():
            if count >= limit:
                result["<truncated>"] = True
                break
            result[str(key)] = json_safe(item, limit)
            count += 1
        return result
    if isinstance(value, (list, tuple)):
        return [json_safe(item, limit) for item in value[:limit]]
    try:
        result = []
        for item in value:
            result.append(json_safe(item, limit))
            if len(result) >= limit:
                result.append("<truncated>")
                break
        return result
    except BaseException:
        return repr(value)


def safe_repr(value):
    try:
        return repr(value)
    except BaseException:
        return "<repr failed: %s>" % traceback.format_exc()


def safe_context_field(errors, name, callback, default=None):
    try:
        return json_safe(callback())
    except BaseException:
        errors[name] = traceback.format_exc()
        return default


def safe_context_object(errors, name, callback):
    try:
        return callback()
    except BaseException:
        errors[name] = traceback.format_exc()
        return None


def detect_introspection(obj):
    return all(hasattr(obj, name) for name in ("GetDynamicMemberNames", "match", "matchwithdoc"))


def collect_context(relay_state="IDLE", current_task_id=None):
    errors = {}
    runtime = {
        "ironpython_version": sys.version,
        "aedt_version": safe_context_field(errors, "runtime.aedt_version", lambda: oDesktop.GetVersion()),
        "exe_dir": safe_context_field(errors, "runtime.exe_dir", lambda: oDesktop.GetExeDir()),
        "aedt_pid": safe_context_field(errors, "runtime.aedt_pid", lambda: int(oDesktop.GetProcessID())),
    }
    projects = safe_context_field(errors, "desktop.projects", lambda: list(oDesktop.GetProjectList()), [])
    project = safe_context_object(errors, "desktop.active_project.object", lambda: oDesktop.GetActiveProject())
    active_project = None
    designs = []
    design = None
    active_design = None
    setups = []
    sweeps = {}
    if project is not None:
        active_project = safe_context_field(errors, "desktop.active_project", lambda: project.GetName())
        designs = safe_context_field(errors, "desktop.designs", lambda: list(project.GetTopDesignList()), [])
        design = safe_context_object(errors, "desktop.active_design.object", lambda: project.GetActiveDesign())
    if design is not None:
        active_design = safe_context_field(errors, "desktop.active_design", lambda: design.GetName())
        module = safe_context_object(errors, "desktop.analysis_setup.object", lambda: design.GetModule("AnalysisSetup"))
        if module is not None:
            setups = safe_context_field(errors, "desktop.setups", lambda: list(module.GetSetups()), [])
            for setup in setups:
                setup_name = str(setup)
                sweeps[setup_name] = safe_context_field(
                    errors, "desktop.sweeps.%s" % setup_name,
                    lambda module=module, setup=setup: list(module.GetSweeps(setup)), [])
    desktop_introspection = safe_context_field(
        errors, "capabilities.runtime_object_introspection",
        lambda: detect_introspection(oDesktop), False)
    value = {
        "schema_version": 1,
        "context_id": "%s-%s" % (int(time.time() * 1000), os.getpid()),
        "collected_at": now(),
        "hfss_context_stale": False,
        "runtime": runtime,
        "desktop": {
            "projects": projects,
            "active_project": active_project,
            "designs": designs,
            "active_design": active_design,
            "setups": setups,
            "sweeps": sweeps,
        },
        "relay": {
            "version": RELAY_VERSION,
            "protocol_version": PROTOCOL_VERSION,
            "state": relay_state,
            "current_task_id": current_task_id,
            "instance_id": RELAY_INSTANCE_ID,
            "aedt_start_ticks": AEDT_START_TICKS,
            "interactive_lease": INTERACTIVE_LEASE,
        },
        "capabilities": {
            "raw_script_execution": True,
            "context_snapshot": True,
            "message_capture": True,
            "artifact_capture": True,
            "runtime_object_introspection": desktop_introspection,
            "command_coverage_export": "experimental_disabled_by_default",
            "static_api_catalog": False,
            "modal_dialog_detection": "winforms_open_forms_best_effort",
        },
        "official_resources": {
            "hfss_scripting_guide": SCRIPTING_GUIDE,
            "manual_script_recording": True,
            "ironpython_command_window": True,
        },
        "errors": errors,
    }
    write_json(os.path.join(STATUS_DIR, "context.json"), value)
    return value


def capture_messages():
    try:
        return {"status": "CAPTURED", "messages": json_safe(oDesktop.GetMessages("", "", 0)), "error": None}
    except BaseException:
        return {"status": "CAPTURE_FAILED", "messages": None, "error": traceback.format_exc()}


def artifact_manifest(artifact_dir):
    files = []
    if os.path.isdir(artifact_dir):
        for root, dirs, names in os.walk(artifact_dir):
            dirs.sort()
            names.sort()
            for name in names:
                path = os.path.join(root, name)
                relative = os.path.relpath(path, artifact_dir).replace(os.sep, "/")
                files.append({"relative_path": relative, "size": os.path.getsize(path), "sha256": sha256_file(path)})
    return {"files": files}


def provided_namespace(task_dir):
    artifact_dir = os.path.join(task_dir, "artifacts")
    ensure_dir(artifact_dir)
    return {
        "__builtins__": __builtins__,
        "oDesktop": oDesktop,
        "SESSION_DIR": SESSION_DIR,
        "TASK_DIR": task_dir,
        "ARTIFACT_DIR": artifact_dir,
    }


def resolve_target(descriptor):
    if descriptor == "desktop":
        return oDesktop, False
    project = oDesktop.GetActiveProject()
    if project is None:
        raise RuntimeError("TARGET_NOT_AVAILABLE: no active project")
    if descriptor == "active_project":
        return project, False
    design = project.GetActiveDesign()
    if design is None:
        raise RuntimeError("TARGET_NOT_AVAILABLE: no active design")
    if descriptor == "active_design":
        return design, False
    if descriptor.startswith("module:"):
        return design.GetModule(descriptor.split(":", 1)[1]), False
    if descriptor.startswith("editor:"):
        return design.SetActiveEditor(descriptor.split(":", 1)[1]), True
    raise RuntimeError("TARGET_NOT_AVAILABLE: unsupported target %s" % descriptor)


def dispatch_guid(obj):
    try:
        return str(obj.DispatchTypeGuid)
    except BaseException:
        return None


def inspect_object(request):
    target = request.get("target")
    obj, may_change = resolve_target(target)
    if not detect_introspection(obj):
        raise RuntimeError("RUNTIME_INTROSPECTION_UNAVAILABLE")
    pattern = request.get("pattern")
    include_members = bool(request.get("include_members"))
    include_docs = bool(request.get("include_docs"))
    members = list(obj.GetDynamicMemberNames()) if include_members else []
    matches = list(obj.match(pattern)) if pattern is not None else []
    docs = list(obj.matchwithdoc(pattern)) if pattern is not None and include_docs else []
    return {
        "schema_version": 1,
        "target": target,
        "query": pattern,
        "members": json_safe(members),
        "matches": json_safe(matches),
        "docs": json_safe(docs),
        "docs_available": include_docs and bool(docs),
        "signature_available": bool(matches),
        "may_change_gui_state": may_change,
        "source": "runtime_adispatch_wrapper",
        "support_level": "runtime_verified_experimental",
        "aedt_version": oDesktop.GetVersion(),
        "dispatch_type_guid": dispatch_guid(obj),
        "collected_at": now(),
    }


def move_task(source, destination_root, task_id):
    destination = os.path.join(destination_root, task_id)
    if os.path.exists(destination):
        destination = destination + ".duplicate-%d" % int(time.time())
    os.rename(source, destination)
    return destination


def write_task_result(task_dir, manifest, started_at, execution_status, transport_status, extra=None):
    value = {
        "schema_version": 1,
        "session_id": manifest.get("session_id"),
        "task_id": manifest.get("task_id"),
        "kind": manifest.get("kind"),
        "transport_status": transport_status,
        "execution_status": execution_status,
        "submitted_at": manifest.get("submitted_at"),
        "started_at": started_at,
        "finished_at": now(),
        "request_sha256": manifest.get("request_sha256"),
        "stdout_path": "stdout.txt" if os.path.isfile(os.path.join(task_dir, "stdout.txt")) else None,
        "stderr_path": "stderr.txt" if os.path.isfile(os.path.join(task_dir, "stderr.txt")) else None,
        "traceback_path": "traceback.txt" if os.path.isfile(os.path.join(task_dir, "traceback.txt")) else None,
        "result_repr_path": "result.repr.txt" if os.path.isfile(os.path.join(task_dir, "result.repr.txt")) else None,
        "result_json_path": "script_result.json" if os.path.isfile(os.path.join(task_dir, "script_result.json")) else None,
        "messages_before_path": "hfss_messages.before.json" if os.path.isfile(os.path.join(task_dir, "hfss_messages.before.json")) else None,
        "messages_after_path": "hfss_messages.after.json" if os.path.isfile(os.path.join(task_dir, "hfss_messages.after.json")) else None,
        "artifact_manifest_path": "artifacts.json" if os.path.isfile(os.path.join(task_dir, "artifacts.json")) else None,
    }
    if extra:
        value.update(extra)
    write_json(os.path.join(task_dir, "task_result.json"), value)
    return value


def orphan_old_running_tasks():
    for task_id in sorted(os.listdir(RUNNING_DIR)):
        task_dir = os.path.join(RUNNING_DIR, task_id)
        if not os.path.isdir(task_dir):
            continue
        try:
            manifest = read_json(os.path.join(task_dir, "manifest.json"))
        except BaseException:
            manifest = {"task_id": task_id}
        write_task_result(task_dir, manifest, None, "EXECUTION_OUTCOME_UNKNOWN", "ORPHANED")
        move_task(task_dir, ORPHANED_DIR, task_id)
        log("TASK_ORPHANED id=" + task_id)
    current_task_path = os.path.join(STATUS_DIR, "current_task.json")
    if os.path.isfile(current_task_path):
        os.remove(current_task_path)


def execute_script(task_dir, manifest, persistent_namespace):
    request_path = os.path.join(task_dir, manifest.get("request_file", "request.py"))
    mode = manifest.get("mode", "isolated")
    if mode not in ("isolated", "persistent"):
        raise RuntimeError("Unknown execution mode: " + str(mode))
    if mode == "persistent":
        namespace = persistent_namespace
        namespace.update(provided_namespace(task_dir))
    else:
        namespace = provided_namespace(task_dir)
    if "result" in namespace:
        del namespace["result"]
    before = capture_messages()
    write_json(os.path.join(task_dir, "hfss_messages.before.json"), before)
    stdout_buffer = StringIO()
    stderr_buffer = StringIO()
    previous_stdout = sys.stdout
    previous_stderr = sys.stderr
    execution_traceback = ""
    try:
        sys.stdout = stdout_buffer
        sys.stderr = stderr_buffer
        execfile(request_path, namespace, namespace)
    except BaseException:
        execution_traceback = traceback.format_exc()
    finally:
        sys.stdout = previous_stdout
        sys.stderr = previous_stderr
    write_text(os.path.join(task_dir, "stdout.txt"), stdout_buffer.getvalue())
    write_text(os.path.join(task_dir, "stderr.txt"), stderr_buffer.getvalue())
    write_text(os.path.join(task_dir, "traceback.txt"), execution_traceback)
    if "result" in namespace:
        write_text(os.path.join(task_dir, "result.repr.txt"), safe_repr(namespace["result"]))
        try:
            encoded = json.dumps(namespace["result"], sort_keys=True, indent=2)
            write_text(os.path.join(task_dir, "script_result.json"), encoded)
        except BaseException:
            pass
    else:
        write_text(os.path.join(task_dir, "result.repr.txt"), "")
    after = capture_messages()
    write_json(os.path.join(task_dir, "hfss_messages.after.json"), after)
    artifacts = artifact_manifest(os.path.join(task_dir, "artifacts"))
    write_json(os.path.join(task_dir, "artifacts.json"), artifacts)
    capture = {"before": before["status"], "after": after["status"]}
    if execution_traceback:
        return "SCRIPT_EXCEPTION", capture
    return "RETURNED", capture


def execute_management(task_dir, manifest):
    request = read_json(os.path.join(task_dir, manifest.get("request_file", "request.json")))
    if manifest.get("kind") == "context":
        value = collect_context("AUTOMATION_BUSY", manifest.get("task_id"))
    elif manifest.get("kind") == "inspect":
        value = inspect_object(request)
    else:
        raise RuntimeError("Unsupported management task")
    write_json(os.path.join(task_dir, "management_result.json"), value)
    return "RETURNED"


def process_task(task_id, persistent_namespace):
    pending = os.path.join(PENDING_DIR, task_id)
    running = os.path.join(RUNNING_DIR, task_id)
    try:
        os.rename(pending, running)
    except OSError:
        return
    started_at = now()
    write_json(os.path.join(STATUS_DIR, "current_task.json"), {
        "task_id": task_id, "state": "RUNNING", "started_at": started_at})
    log("TASK_CLAIMED id=" + task_id)
    try:
        manifest = read_json(os.path.join(running, "manifest.json"))
        request_path = os.path.join(running, manifest.get("request_file"))
        actual = sha256_file(request_path)
        if actual != manifest.get("request_sha256"):
            write_task_result(running, manifest, started_at, "CHECKSUM_MISMATCH", "FAILED",
                              {"actual_request_sha256": actual})
            move_task(running, FAILED_DIR, task_id)
            log("TASK_CHECKSUM_MISMATCH id=" + task_id)
            return
        if manifest.get("kind") == "script":
            execution_status, capture = execute_script(running, manifest, persistent_namespace)
            write_task_result(running, manifest, started_at, execution_status,
                              "COMPLETED" if execution_status == "RETURNED" else "FAILED",
                              {"message_capture": capture})
        else:
            execution_status = execute_management(running, manifest)
            write_task_result(running, manifest, started_at, execution_status, "COMPLETED",
                              {"management_result_path": "management_result.json"})
        destination = COMPLETED_DIR if execution_status == "RETURNED" else FAILED_DIR
        move_task(running, destination, task_id)
        log("TASK_FINISHED id=%s status=%s" % (task_id, execution_status))
    except BaseException:
        relay_traceback = traceback.format_exc()
        try:
            write_text(os.path.join(running, "relay_internal_traceback.txt"), relay_traceback)
            try:
                manifest
            except NameError:
                manifest = {"task_id": task_id}
            write_task_result(running, manifest, started_at, "RELAY_EXCEPTION", "FAILED",
                              {"relay_traceback_path": "relay_internal_traceback.txt"})
            move_task(running, FAILED_DIR, task_id)
        except BaseException:
            pass
        log("TASK_RELAY_EXCEPTION id=" + task_id)
    finally:
        current = os.path.join(STATUS_DIR, "current_task.json")
        if os.path.isfile(current):
            os.remove(current)
        try:
            collect_context("IDLE_INTERACTIVE", None)
        except BaseException:
            log("CONTEXT_REFRESH_FAILED")


for directory in (STATUS_DIR, LOG_DIR, PENDING_DIR, RUNNING_DIR, COMPLETED_DIR, FAILED_DIR, ORPHANED_DIR):
    ensure_dir(directory)

log("RELAY_SCRIPT_STARTED")

try:
    import clr
    clr.AddReference("System.Windows.Forms")
    from System.Threading import Thread
    from System.Windows.Forms import Application

    BOOTSTRAP_THREAD_ID = int(Thread.CurrentThread.ManagedThreadId)
    CALLBACK_THREAD_ID = BOOTSTRAP_THREAD_ID
    if not MANUAL:
        import ScriptEnv
        ScriptEnv.Initialize("Ansoft.ElectronicsDesktop")
    orphan_old_running_tasks()
    persistent_namespace = {}
    aedt_pid = int(oDesktop.GetProcessID())
    AEDT_START_TICKS = process_start_ticks(aedt_pid)
    if AEDT_START_TICKS is None:
        raise RuntimeError("AEDT_PROCESS_START_TICKS_UNAVAILABLE")
    RELAY_INSTANCE_ID = uuid.uuid4().hex
    if MANUAL:
        if MANUAL["ticks"] != AEDT_START_TICKS or MANUAL["target"]["pid"] != aedt_pid:
            raise RuntimeError("Wrong GUI process or start time")
        # Reuse the normal task's active path, design and variable checks. Never open a file.
        initial = run_legacy(oDesktop, dict(MANUAL["target"], action="read"))
        write_json(os.path.join(STATUS_DIR, "initial.json"), initial)
    transport_enabled = True
    last_control_request_id = None
    last_heartbeat_at = 0.0
    next_task_poll_at = 0.0
    modal_blocked = False

    def maybe_write_heartbeat(state, interaction_mode, current_task_id=None, force=False):
        global last_heartbeat_at
        current_time = time.time()
        if force or current_time - last_heartbeat_at >= HEARTBEAT_SECONDS:
            write_heartbeat(state, interaction_mode, current_task_id)
            last_heartbeat_at = current_time

    def lease_blocks_automation():
        return (INTERACTIVE_LEASE is not None and
                INTERACTIVE_LEASE.get("state") in ("ACTIVE", "EXPIRED"))

    def stopped_interaction_mode():
        if INTERACTIVE_LEASE is not None and INTERACTIVE_LEASE.get("state") == "EXPIRED":
            return "LEASE_EXPIRED_INTERACTIVE"
        return "STOPPED_INTERACTIVE"

    def reject_control(request_id, error):
        global last_control_request_id
        last_control_request_id = request_id
        mode = "IDLE_INTERACTIVE" if transport_enabled else stopped_interaction_mode()
        state = "READY" if transport_enabled else "STOPPED"
        write_relay_status(state, mode, aedt_pid, request_id, error=error,
                           session_state_synced=True)
        maybe_write_heartbeat("IDLE" if transport_enabled else "STOPPED", mode, force=True)
        log("RELAY_CONTROL_REQUEST_REJECTED request_id=%s error=%s" % (request_id, error))

    def resume_transport(request_id, released_lease_id=None):
        global transport_enabled, last_control_request_id, INTERACTIVE_LEASE
        last_control_request_id = request_id
        transport_enabled = False
        write_relay_status("STARTING", "RESUMING", aedt_pid, request_id,
                           session_state_synced=False)
        try:
            collect_context("IDLE_INTERACTIVE", None)
        except BaseException:
            synced = update_session_lifecycle("STOPPED", stopped_interaction_mode())
            write_relay_status("STOPPED", stopped_interaction_mode(), aedt_pid, request_id,
                               error="RESUME_CONTEXT_FAILED",
                               session_state_synced=synced)
            maybe_write_heartbeat("STOPPED", stopped_interaction_mode(), force=True)
            log("RELAY_RESUME_FAILED request_id=" + str(request_id))
            return
        if released_lease_id is not None:
            INTERACTIVE_LEASE = dict(INTERACTIVE_LEASE)
            INTERACTIVE_LEASE["state"] = "RELEASED"
            INTERACTIVE_LEASE["released_at"] = now()
            INTERACTIVE_LEASE["release_request_id"] = request_id
            write_interactive_lease()
        synced = update_session_lifecycle("READY", "IDLE_INTERACTIVE")
        if not synced:
            transport_enabled = False
            write_relay_status("STOPPED", "STOPPED_INTERACTIVE", aedt_pid, request_id,
                               error="SESSION_STATE_SYNC_FAILED",
                               session_state_synced=False)
            maybe_write_heartbeat("STOPPED", "STOPPED_INTERACTIVE", force=True)
            log("RELAY_RESUME_FAILED_SESSION_SYNC request_id=" + str(request_id))
            return
        transport_enabled = True
        write_relay_status("READY", "IDLE_INTERACTIVE", aedt_pid, request_id,
                           session_state_synced=True)
        maybe_write_heartbeat("IDLE", "IDLE_INTERACTIVE", force=True)
        log("RELAY_RESUMED request_id=" + str(request_id))

    def set_interaction_mode(enabled, request_id):
        global transport_enabled, last_control_request_id
        if enabled:
            if lease_blocks_automation():
                reject_control(request_id, "ACTIVE_INTERACTIVE_LEASE")
                return
            resume_transport(request_id)
            return
        last_control_request_id = request_id
        transport_enabled = False
        synced = update_session_lifecycle("STOPPED", "STOPPED_INTERACTIVE")
        write_relay_status("STOPPED", "STOPPED_INTERACTIVE", aedt_pid, request_id,
                           session_state_synced=synced)
        maybe_write_heartbeat("STOPPED", "STOPPED_INTERACTIVE", force=True)
        log("RELAY_STOPPED request_id=" + str(request_id))

    def acquire_interactive_lease(request):
        global transport_enabled, last_control_request_id, INTERACTIVE_LEASE
        request_id = request.get("request_id")
        if lease_blocks_automation():
            reject_control(request_id, "INTERACTIVE_LEASE_ALREADY_ACTIVE")
            return
        try:
            expires_at_epoch = float(request.get("expires_at_epoch"))
        except (TypeError, ValueError):
            reject_control(request_id, "INVALID_INTERACTIVE_LEASE_EXPIRY")
            return
        if expires_at_epoch <= time.time():
            reject_control(request_id, "INTERACTIVE_LEASE_ALREADY_EXPIRED")
            return
        lease_id = request.get("lease_id")
        if not lease_id:
            reject_control(request_id, "INTERACTIVE_LEASE_ID_REQUIRED")
            return
        last_control_request_id = request_id
        transport_enabled = False
        INTERACTIVE_LEASE = {
            "schema_version": 1,
            "lease_id": str(lease_id),
            "owner": str(request.get("owner") or "manual"),
            "state": "ACTIVE",
            "acquired_at": now(),
            "expires_at": request.get("expires_at"),
            "expires_at_epoch": expires_at_epoch,
            "acquire_request_id": request_id,
        }
        write_interactive_lease()
        synced = update_session_lifecycle("STOPPED", "STOPPED_INTERACTIVE")
        write_relay_status("STOPPED", "STOPPED_INTERACTIVE", aedt_pid, request_id,
                           session_state_synced=synced)
        maybe_write_heartbeat("STOPPED", "STOPPED_INTERACTIVE", force=True)
        log("INTERACTIVE_LEASE_ACQUIRED lease_id=" + str(lease_id))

    def release_interactive_lease(request):
        request_id = request.get("request_id")
        lease_id = request.get("lease_id")
        if not lease_blocks_automation():
            reject_control(request_id, "NO_ACTIVE_INTERACTIVE_LEASE")
            return
        if str(lease_id) != str(INTERACTIVE_LEASE.get("lease_id")):
            reject_control(request_id, "INTERACTIVE_LEASE_ID_MISMATCH")
            return
        resume_transport(request_id, released_lease_id=lease_id)

    def refresh_interactive_lease():
        global INTERACTIVE_LEASE
        if (INTERACTIVE_LEASE is None or INTERACTIVE_LEASE.get("state") != "ACTIVE" or
                time.time() < float(INTERACTIVE_LEASE.get("expires_at_epoch"))):
            return
        INTERACTIVE_LEASE = dict(INTERACTIVE_LEASE)
        INTERACTIVE_LEASE["state"] = "EXPIRED"
        INTERACTIVE_LEASE["expired_at"] = now()
        write_interactive_lease()
        synced = update_session_lifecycle("STOPPED", "LEASE_EXPIRED_INTERACTIVE")
        write_relay_status("STOPPED", "LEASE_EXPIRED_INTERACTIVE", aedt_pid,
                           last_control_request_id, session_state_synced=synced)
        maybe_write_heartbeat("STOPPED", "LEASE_EXPIRED_INTERACTIVE", force=True)
        log("INTERACTIVE_LEASE_EXPIRED lease_id=" + str(INTERACTIVE_LEASE.get("lease_id")))

    def apply_control_request():
        global last_control_request_id
        if os.path.isfile(LEGACY_STOP_REQUEST_PATH):
            try:
                os.remove(LEGACY_STOP_REQUEST_PATH)
            except OSError:
                pass
            request_id = "legacy-stop-%d" % int(time.time() * 1000)
            set_interaction_mode(False, request_id)
            return
        if not os.path.isfile(CONTROL_REQUEST_PATH):
            return
        request = read_json(CONTROL_REQUEST_PATH)
        request_id = request.get("request_id")
        if not request_id or request_id == last_control_request_id:
            return
        if (request.get("aedt_pid") != aedt_pid or
                request.get("aedt_start_ticks") != AEDT_START_TICKS or
                request.get("relay_instance_id") != RELAY_INSTANCE_ID):
            reject_control(request_id, "CONTROL_IDENTITY_MISMATCH")
            return
        action = request.get("action")
        if action == "stop":
            set_interaction_mode(False, request_id)
        elif action == "resume":
            set_interaction_mode(True, request_id)
        elif action == "acquire-interactive":
            acquire_interactive_lease(request)
        elif action == "release-interactive":
            release_interactive_lease(request)
        else:
            reject_control(request_id, "UNSUPPORTED_CONTROL_ACTION")

    collect_context("IDLE_INTERACTIVE", None)
    synced = update_session_lifecycle("READY", "IDLE_INTERACTIVE")
    if not synced:
        raise RuntimeError("SESSION_STATE_SYNC_FAILED mode=IDLE_INTERACTIVE")
    write_relay_status("READY", "IDLE_INTERACTIVE", aedt_pid,
                       session_state_synced=True)
    maybe_write_heartbeat("IDLE", "IDLE_INTERACTIVE", force=True)
    log("RELAY_READY")

    while True:
        try:
            # Pump GUI messages only while no Controller task is executing.
            # process_task() is synchronous and never calls DoEvents(), so a
            # second task cannot re-enter while HFSS automation is active.
            Application.DoEvents()
            pump_time = time.time()
            if UI_PUMP_LAST_AT is not None:
                UI_PUMP_MAX_GAP_SECONDS = max(
                    UI_PUMP_MAX_GAP_SECONDS, pump_time - UI_PUMP_LAST_AT)
            UI_PUMP_LAST_AT = pump_time
            UI_PUMP_COUNT += 1
            if MANUAL and os.path.isfile(MANUAL["detach"]):
                request = read_json(MANUAL["detach"])
                if (request.get("session_id") == MANUAL["session_id"] and
                        request.get("identity") == dict(aedt_pid=aedt_pid, aedt_start_ticks=AEDT_START_TICKS,
                                                        relay_instance_id=RELAY_INSTANCE_ID) and
                        not any(os.listdir(d) for d in (PENDING_DIR, RUNNING_DIR,
                                                        os.path.join(TASKS_DIR, "incoming")))):
                    if not update_session_lifecycle("DETACHED", "DETACHED"):
                        raise RuntimeError("Detach sync failed")
                    write_relay_status("DETACHED", "DETACHED", aedt_pid, session_state_synced=True)
                    break
            apply_control_request()
            refresh_interactive_lease()
            if not transport_enabled:
                maybe_write_heartbeat("STOPPED", stopped_interaction_mode())
                time.sleep(UI_PUMP_SECONDS)
                continue
            health = modal_health()
            if health.get("status") == "BLOCKING_MODAL":
                if not modal_blocked:
                    modal_blocked = True
                    synced = update_session_lifecycle("READY", "MODAL_BLOCKED_INTERACTIVE")
                    write_relay_status("BLOCKED", "MODAL_BLOCKED_INTERACTIVE", aedt_pid,
                                       last_control_request_id,
                                       session_state_synced=synced)
                    log("RELAY_MODAL_BLOCKED")
                maybe_write_heartbeat("BLOCKED", "MODAL_BLOCKED_INTERACTIVE")
                time.sleep(UI_PUMP_SECONDS)
                continue
            if modal_blocked:
                modal_blocked = False
                synced = update_session_lifecycle("READY", "IDLE_INTERACTIVE")
                write_relay_status("READY", "IDLE_INTERACTIVE", aedt_pid,
                                   last_control_request_id,
                                   session_state_synced=synced)
                maybe_write_heartbeat("IDLE", "IDLE_INTERACTIVE", force=True)
                log("RELAY_MODAL_CLEARED")
            current_time = time.time()
            if current_time < next_task_poll_at:
                maybe_write_heartbeat("IDLE", "IDLE_INTERACTIVE")
                time.sleep(UI_PUMP_SECONDS)
                continue
            next_task_poll_at = current_time + TASK_POLL_SECONDS
            names = sorted([name for name in os.listdir(PENDING_DIR)
                            if os.path.isdir(os.path.join(PENDING_DIR, name))])
            if not names:
                maybe_write_heartbeat("IDLE", "IDLE_INTERACTIVE")
                time.sleep(UI_PUMP_SECONDS)
                continue
            task_id = names[0]
            synced = update_session_lifecycle("READY", "AUTOMATION_BUSY")
            if not synced:
                raise RuntimeError("SESSION_STATE_SYNC_FAILED mode=AUTOMATION_BUSY")
            write_relay_status("READY", "AUTOMATION_BUSY", aedt_pid, last_control_request_id,
                               session_state_synced=synced)
            maybe_write_heartbeat("RUNNING", "AUTOMATION_BUSY", task_id, force=True)
            process_task(task_id, persistent_namespace)
            synced = update_session_lifecycle("READY", "IDLE_INTERACTIVE")
            if not synced:
                raise RuntimeError("SESSION_STATE_SYNC_FAILED mode=IDLE_INTERACTIVE")
            write_relay_status("READY", "IDLE_INTERACTIVE", aedt_pid, last_control_request_id,
                               session_state_synced=synced)
            maybe_write_heartbeat("IDLE", "IDLE_INTERACTIVE", force=True)
            next_task_poll_at = time.time() + TASK_POLL_SECONDS
        except BaseException:
            relay_traceback = traceback.format_exc()
            try:
                write_text(os.path.join(STATUS_DIR, "relay_traceback.txt"), relay_traceback)
                synced = update_session_lifecycle("FAILED", "STOPPED_INTERACTIVE")
                write_relay_status("FAILED", "STOPPED_INTERACTIVE", aedt_pid,
                                   last_control_request_id, "IDLE_PUMP_EXCEPTION",
                                   session_state_synced=synced)
                log("RELAY_IDLE_PUMP_FAILED")
            except BaseException:
                pass
            break
except BaseException:
    failed_pid = None
    try:
        failed_pid = int(oDesktop.GetProcessID())
    except BaseException:
        pass
    bootstrap_traceback = traceback.format_exc()
    try:
        write_text(os.path.join(STATUS_DIR, "relay_traceback.txt"), bootstrap_traceback)
    except BaseException:
        pass
    synced = update_session_lifecycle("FAILED", "STOPPED_INTERACTIVE")
    try:
        write_relay_status("FAILED", "STOPPED_INTERACTIVE", failed_pid,
                           error="BOOTSTRAP_EXCEPTION", session_state_synced=synced)
    except BaseException:
        pass
    try:
        log("RELAY_FAILED")
    except BaseException:
        pass

# The idle loop deliberately remains in the startup script context, but pumps
# GUI messages whenever no Controller task is executing.
# Deliberately do not call ScriptEnv.Shutdown() or oDesktop.QuitApplication().
