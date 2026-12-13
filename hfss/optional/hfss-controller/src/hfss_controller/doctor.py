import os
import shutil
import subprocess
from pathlib import Path

from .process_info import current_user_aedt_processes, disk_usage


def _find_first(root, patterns, executable=False):
    for pattern in patterns:
        matches = [path for path in Path(root).glob(pattern)
                   if path.is_file() and (not executable or os.access(str(path), os.X_OK))]
        if matches:
            return str(matches[0])
    return None


def _version_output(command):
    try:
        completed = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                   universal_newlines=True, timeout=10, check=False)
        return completed.stdout.strip()[:2000]
    except Exception as exc:
        return None if isinstance(exc, FileNotFoundError) else str(exc)


def run_doctor(config):
    root = Path(config["installation"]["root"])
    launcher = Path(config["installation"]["launcher"])
    session_root = Path(config["storage"]["session_root"])
    display = config.get("display", {})
    script_env = root / "PythonFiles" / "DesktopPlugin" / "ScriptEnv.py"
    guide = config["installation"].get("scripting_guide") or _find_first(root, ["Help/HFSS/HFSSScriptingGuide.pdf", "**/HFSSScriptingGuide.pdf"])
    ironpython = config["installation"].get("ironpython") or _find_first(
        root, ["common/IronPython/ipy.exe", "**/ipy", "**/ipy.exe"])
    mono = config["installation"].get("mono") or _find_first(
        root, ["common/mono/Linux64/bin/mono", "**/bin/mono", "**/mono-sgen"], executable=True)
    if ironpython and ironpython.lower().endswith(".exe") and os.name == "posix" and mono:
        ironpython_command = [mono, ironpython, "-V"]
    else:
        ironpython_command = [ironpython, "-V"] if ironpython else None
    checks = {
        "installation_root": {"ok": root.is_dir(), "path": str(root)},
        "launcher": {"ok": launcher.is_file() and (os.name != "posix" or os.access(launcher, os.X_OK)), "path": str(launcher)},
        "script_env": {"ok": script_env.is_file(), "path": str(script_env)},
        "display": {"ok": bool(display.get("display")), "value": display.get("display")},
        "xauthority": {"ok": not display.get("xauthority") or Path(display["xauthority"]).is_file(), "path": display.get("xauthority")},
    }
    try:
        session_root.mkdir(parents=True, exist_ok=True)
        checks["session_root"] = {"ok": os.access(session_root, os.W_OK), "path": str(session_root)}
    except OSError as exc:
        checks["session_root"] = {"ok": False, "path": str(session_root), "reason": str(exc)}
    required_ok = all(item["ok"] for item in checks.values())
    return {
        "schema_version": 1,
        "status": "OK" if required_ok else "ERROR",
        "checks": checks,
        "runtime": {
            "ironpython_path": ironpython,
            "ironpython_version_output": _version_output(ironpython_command) if ironpython_command else None,
            "mono_path": mono,
            "mono_version_output": _version_output([mono, "--version"]) if mono else None,
        },
        "official_resources": {
            "hfss_scripting_guide": guide,
            "manual_script_recording": True,
            "ironpython_command_window": (root / "IronPythonCommandWindow.exe").is_file(),
        },
        "processes": {"same_user_aedt": current_user_aedt_processes()},
        "storage": disk_usage(session_root if session_root.exists() else session_root.parent),
        "capabilities": {
            "raw_script_execution": True,
            "context_snapshot": True,
            "message_capture": True,
            "artifact_capture": True,
            "runtime_object_introspection": "experimental_capability_detected_at_runtime",
            "command_coverage_export": "experimental_disabled_by_default",
            "static_api_catalog": False,
            "attach_arbitrary_existing_gui": False,
        },
    }
