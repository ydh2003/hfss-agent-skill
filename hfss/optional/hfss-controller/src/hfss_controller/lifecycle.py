import time
from datetime import datetime, timezone
from pathlib import Path

from .errors import BridgeError, RELAY_TRANSITION_FAILED
from .process_info import pid_identity_matches
from .session import resolve_session
from .util import atomic_write_json, read_json, sortable_id, utc_now


CONTROL_REQUEST = "control.request.json"
CONTROL_EXPECTATIONS = {
    "stop": ("STOPPED", "STOPPED_INTERACTIVE"),
    "resume": ("READY", "IDLE_INTERACTIVE"),
    "acquire-interactive": ("STOPPED", "STOPPED_INTERACTIVE"),
    "release-interactive": ("READY", "IDLE_INTERACTIVE"),
}


def relay_status(session_dir):
    path = Path(session_dir) / "status" / "relay.json"
    if not path.is_file():
        return None
    try:
        return read_json(path)
    except (OSError, ValueError):
        return None


def interactive_status(config, session):
    directory, manifest = resolve_session(config, session)
    lease_path = directory / "status" / "interactive.lease.json"
    return {
        "session_id": manifest["session_id"],
        "aedt_pid": manifest.get("aedt_pid"),
        "aedt_start_ticks": manifest.get("aedt_start_ticks"),
        "relay_instance_id": manifest.get("relay_instance_id"),
        "session_state": manifest.get("state"),
        "interaction_mode": manifest.get("interaction_mode"),
        "interactive_lease": read_json(lease_path) if lease_path.is_file() else None,
        "relay": relay_status(directory),
    }


def _identity_details(manifest):
    return {
        "aedt_pid": manifest.get("aedt_pid"),
        "aedt_start_ticks": manifest.get("aedt_start_ticks"),
        "relay_instance_id": manifest.get("relay_instance_id"),
    }


def _validate_relay_identity(action, manifest, latest):
    expected = _identity_details(manifest)
    if latest.get("aedt_pid") != expected["aedt_pid"]:
        raise BridgeError(
            RELAY_TRANSITION_FAILED,
            "Relay acknowledged the request from a different AEDT PID",
            {"action": action, "expected_identity": expected, "relay": latest},
        )
    if (expected["aedt_start_ticks"] is not None and
            latest.get("aedt_start_ticks") != expected["aedt_start_ticks"]):
        raise BridgeError(
            RELAY_TRANSITION_FAILED,
            "Relay acknowledged the request from a reused or different AEDT process",
            {"action": action, "expected_identity": expected, "relay": latest},
        )
    if (expected["relay_instance_id"] is not None and
            latest.get("relay_instance_id") != expected["relay_instance_id"]):
        raise BridgeError(
            RELAY_TRANSITION_FAILED,
            "Relay acknowledgement came from a different Relay instance",
            {"action": action, "expected_identity": expected, "relay": latest},
        )


def _request_control(config, session, action, timeout, poll_interval, fields=None,
                     expected_lease_id=None, expected_lease_state=None):
    if action not in CONTROL_EXPECTATIONS:
        raise ValueError("Unsupported Relay control action: " + str(action))
    directory, manifest = resolve_session(config, session)
    identity = _identity_details(manifest)
    if not pid_identity_matches(identity["aedt_pid"], identity["aedt_start_ticks"]):
        raise BridgeError(
            RELAY_TRANSITION_FAILED,
            "Cannot control Relay because the bound AEDT process identity is not alive",
            {"action": action, "expected_identity": identity},
        )
    request_id = sortable_id("control-")
    request = {
        "schema_version": 1,
        "request_id": request_id,
        "action": action,
        "requested_at": utc_now(),
        "aedt_pid": identity["aedt_pid"],
        "aedt_start_ticks": identity["aedt_start_ticks"],
        "relay_instance_id": identity["relay_instance_id"],
    }
    if fields:
        request.update(fields)
    atomic_write_json(directory / "status" / CONTROL_REQUEST, request)
    expected_state, expected_mode = CONTROL_EXPECTATIONS[action]
    deadline = time.monotonic() + timeout
    latest = None
    while time.monotonic() < deadline:
        latest = relay_status(directory)
        if latest and latest.get("last_control_request_id") == request_id:
            _validate_relay_identity(action, manifest, latest)
            if latest.get("error"):
                raise BridgeError(
                    RELAY_TRANSITION_FAILED,
                    "Relay rejected the control request",
                    {"action": action, "relay": latest},
                )
            if (latest.get("state") == expected_state and
                    latest.get("interaction_mode") == expected_mode):
                if latest.get("session_state_synced") is not True:
                    raise BridgeError(
                        RELAY_TRANSITION_FAILED,
                        "Relay changed mode without confirming session-state synchronization",
                        {"action": action, "relay": latest},
                    )
                lease = latest.get("interactive_lease")
                if expected_lease_id is not None and (
                        not lease or lease.get("lease_id") != expected_lease_id or
                        lease.get("state") != expected_lease_state):
                    raise BridgeError(
                        RELAY_TRANSITION_FAILED,
                        "Relay acknowledgement does not match the interactive lease",
                        {
                            "action": action,
                            "expected_lease_id": expected_lease_id,
                            "expected_lease_state": expected_lease_state,
                            "relay": latest,
                        },
                    )
                try:
                    synchronized = read_json(directory / "session.json")
                except (OSError, ValueError):
                    time.sleep(poll_interval)
                    continue
                if (synchronized.get("state") != expected_state or
                        synchronized.get("interaction_mode") != expected_mode or
                        synchronized.get("aedt_pid") != identity["aedt_pid"] or
                        synchronized.get("aedt_start_ticks") != identity["aedt_start_ticks"] or
                        synchronized.get("relay_instance_id") != identity["relay_instance_id"]):
                    raise BridgeError(
                        RELAY_TRANSITION_FAILED,
                        "Relay acknowledgement does not match the persisted session state",
                        {
                            "action": action,
                            "expected_state": expected_state,
                            "expected_interaction_mode": expected_mode,
                            "expected_identity": identity,
                            "session": synchronized,
                            "relay": latest,
                        },
                    )
                return {
                    "transition_status": "COMPLETED",
                    "action": action,
                    "request_id": request_id,
                    "session_id": manifest["session_id"],
                    "aedt_pid": identity["aedt_pid"],
                    "aedt_start_ticks": identity["aedt_start_ticks"],
                    "relay_instance_id": identity["relay_instance_id"],
                    "interactive_lease": lease,
                    "relay": latest,
                }
            if latest.get("state") == "FAILED":
                raise BridgeError(
                    RELAY_TRANSITION_FAILED,
                    "Relay failed while handling the control request",
                    {"action": action, "relay": latest},
                )
        time.sleep(poll_interval)
    return {
        "transition_status": "CLIENT_TIMEOUT",
        "action": action,
        "request_id": request_id,
        "session_id": manifest["session_id"],
        "aedt_pid": identity["aedt_pid"],
        "aedt_start_ticks": identity["aedt_start_ticks"],
        "relay_instance_id": identity["relay_instance_id"],
        "expected_state": expected_state,
        "expected_interaction_mode": expected_mode,
        "relay": latest,
    }


def request_transition(config, session, action, timeout=30.0, poll_interval=0.1):
    if action not in ("stop", "resume"):
        raise ValueError("Unsupported Relay transition: " + str(action))
    return _request_control(config, session, action, timeout, poll_interval)


def acquire_interactive(config, session, owner="manual", ttl_seconds=600.0,
                        timeout=30.0, poll_interval=0.1):
    ttl_seconds = float(ttl_seconds)
    if ttl_seconds <= 0 or ttl_seconds > 86400:
        raise ValueError("Interactive lease TTL must be greater than 0 and at most 86400 seconds")
    owner = str(owner or "manual").strip()
    if not owner or "\n" in owner or "\r" in owner:
        raise ValueError("Interactive lease owner must be a non-empty single line")
    lease_id = sortable_id("lease-")
    expires_at_epoch = time.time() + ttl_seconds
    expires_at = datetime.fromtimestamp(expires_at_epoch, timezone.utc).isoformat(
        timespec="milliseconds"
    ).replace("+00:00", "Z")
    return _request_control(
        config,
        session,
        "acquire-interactive",
        timeout,
        poll_interval,
        fields={
            "lease_id": lease_id,
            "owner": owner,
            "ttl_seconds": ttl_seconds,
            "expires_at": expires_at,
            "expires_at_epoch": expires_at_epoch,
        },
        expected_lease_id=lease_id,
        expected_lease_state="ACTIVE",
    )


def release_interactive(config, session, lease_id, timeout=30.0, poll_interval=0.1):
    if not lease_id:
        raise ValueError("Interactive lease ID is required")
    return _request_control(
        config,
        session,
        "release-interactive",
        timeout,
        poll_interval,
        fields={"lease_id": str(lease_id)},
        expected_lease_id=str(lease_id),
        expected_lease_state="RELEASED",
    )
