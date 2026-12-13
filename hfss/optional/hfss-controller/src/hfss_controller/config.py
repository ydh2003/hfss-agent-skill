import json
import os
from pathlib import Path

from .errors import BridgeError, CONFIG_INVALID


DEFAULTS = {
    "relay": {
        "poll_interval_ms": 500,
        "ui_pump_interval_ms": 20,
        "default_namespace": "isolated",
        "ready_timeout_seconds": 180,
    },
    "safety": {"require_no_unowned_same_user_aedt": True, "session_directory_mode": "0700"},
}


def _scalar(value):
    value = value.strip()
    if not value:
        return {}
    if (value.startswith('"') and value.endswith('"')) or (value.startswith("'") and value.endswith("'")):
        return value[1:-1]
    lowered = value.lower()
    if lowered in ("true", "yes", "on"):
        return True
    if lowered in ("false", "no", "off"):
        return False
    if lowered in ("null", "none", "~"):
        return None
    try:
        return int(value)
    except ValueError:
        return value


def _minimal_yaml(text):
    root = {}
    stack = [(-1, root)]
    for number, raw in enumerate(text.splitlines(), 1):
        line = raw.split("#", 1)[0].rstrip()
        if not line.strip():
            continue
        indent = len(line) - len(line.lstrip(" "))
        if "\t" in raw[:indent]:
            raise ValueError("tabs are not supported at line %d" % number)
        item = line.strip()
        if ":" not in item:
            raise ValueError("expected key: value at line %d" % number)
        key, value = item.split(":", 1)
        key = key.strip()
        while stack[-1][0] >= indent:
            stack.pop()
        parent = stack[-1][1]
        parsed = _scalar(value)
        parent[key] = parsed
        if isinstance(parsed, dict):
            stack.append((indent, parsed))
    return root


def _merge_defaults(value):
    result = {key: dict(section) for key, section in DEFAULTS.items()}
    for key, section in value.items():
        if isinstance(section, dict) and isinstance(result.get(key), dict):
            result[key].update(section)
        else:
            result[key] = section
    return result


def load_config(path):
    path = Path(path).expanduser().resolve()
    try:
        text = path.read_text(encoding="utf-8")
        if path.suffix.lower() == ".json":
            value = json.loads(text)
        else:
            try:
                import yaml  # optional convenience dependency
                value = yaml.safe_load(text)
            except ImportError:
                value = _minimal_yaml(text)
    except Exception as exc:
        raise BridgeError(CONFIG_INVALID, "Cannot read configuration", {"path": str(path), "reason": str(exc)})
    if not isinstance(value, dict):
        raise BridgeError(CONFIG_INVALID, "Configuration root must be an object", {"path": str(path)})
    value = _merge_defaults(value)
    value["_config_path"] = str(path)
    validate_config(value)
    return value


def validate_config(config):
    problems = []
    if config.get("schema_version") != 1:
        problems.append("schema_version must equal 1")
    for section in ("installation", "display", "storage", "relay", "safety"):
        if not isinstance(config.get(section), dict):
            problems.append("%s must be an object" % section)
    installation = config.get("installation", {})
    storage = config.get("storage", {})
    for name in ("root", "launcher"):
        if not installation.get(name):
            problems.append("installation.%s is required" % name)
    if not storage.get("session_root"):
        problems.append("storage.session_root is required")
    if config.get("relay", {}).get("default_namespace") not in ("isolated", "persistent"):
        problems.append("relay.default_namespace must be isolated or persistent")
    for name in ("poll_interval_ms", "ui_pump_interval_ms"):
        try:
            if int(config.get("relay", {}).get(name, 0)) <= 0:
                problems.append("relay.%s must be a positive integer" % name)
        except (TypeError, ValueError):
            problems.append("relay.%s must be a positive integer" % name)
    try:
        int(config.get("safety", {}).get("session_directory_mode", "0700"), 8)
    except (TypeError, ValueError):
        problems.append("safety.session_directory_mode must be an octal string")
    if problems:
        raise BridgeError(CONFIG_INVALID, "Invalid configuration", {"problems": problems})
    return config


def config_from_args(path=None):
    selected = path or os.environ.get("HFSS_CONTROLLER_CONFIG") or os.environ.get("HFSS_BRIDGE_CONFIG")
    if not selected:
        raise BridgeError(
            CONFIG_INVALID,
            "A config file is required (--config or HFSS_CONTROLLER_CONFIG)",
        )
    return load_config(selected)
