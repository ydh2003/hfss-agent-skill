"""Stable infrastructure error codes exposed by the bridge."""


class BridgeError(RuntimeError):
    def __init__(self, code, message, details=None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.details = details or {}

    def as_dict(self):
        value = {"ok": False, "error": {"code": self.code, "message": self.message}}
        if self.details:
            value["error"]["details"] = self.details
        return value


CONFIG_INVALID = "CONFIG_INVALID"
INSTALLATION_NOT_FOUND = "INSTALLATION_NOT_FOUND"
DISPLAY_UNAVAILABLE = "DISPLAY_UNAVAILABLE"
SESSION_LAUNCH_FAILED = "SESSION_LAUNCH_FAILED"
RELAY_NOT_READY = "RELAY_NOT_READY"
SESSION_BINDING_MISMATCH = "SESSION_BINDING_MISMATCH"
TASK_SUBMISSION_FAILED = "TASK_SUBMISSION_FAILED"
CHECKSUM_MISMATCH = "CHECKSUM_MISMATCH"
RUNTIME_INTROSPECTION_UNAVAILABLE = "RUNTIME_INTROSPECTION_UNAVAILABLE"
EXECUTION_OUTCOME_UNKNOWN = "EXECUTION_OUTCOME_UNKNOWN"
SESSION_LOST = "SESSION_LOST"
CLIENT_TIMEOUT = "CLIENT_TIMEOUT"
TASK_NOT_FOUND = "TASK_NOT_FOUND"
RESULT_NOT_READY = "RESULT_NOT_READY"
RELAY_BUSY = "RELAY_BUSY"
RELAY_STOPPED = "RELAY_STOPPED"
RELAY_TRANSITION_FAILED = "RELAY_TRANSITION_FAILED"
