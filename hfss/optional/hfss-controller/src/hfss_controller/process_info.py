import os
import shutil
from pathlib import Path


def _pid_alive_windows(pid):
    """Query a Windows process without sending it a signal.

    On Windows, ``os.kill(pid, 0)`` calls TerminateProcess rather than acting
    as the POSIX existence probe. Use a synchronizable process handle instead.
    """
    import ctypes
    from ctypes import wintypes

    synchronize = 0x00100000
    wait_timeout = 0x00000102
    error_access_denied = 5
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.WaitForSingleObject.argtypes = (wintypes.HANDLE, wintypes.DWORD)
    kernel32.WaitForSingleObject.restype = wintypes.DWORD
    kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)
    kernel32.CloseHandle.restype = wintypes.BOOL
    handle = kernel32.OpenProcess(synchronize, False, int(pid))
    if not handle:
        return ctypes.get_last_error() == error_access_denied
    try:
        return kernel32.WaitForSingleObject(handle, 0) == wait_timeout
    finally:
        kernel32.CloseHandle(handle)


def pid_alive(pid):
    if not pid:
        return False
    if os.name == "nt":
        try:
            return _pid_alive_windows(int(pid))
        except (OSError, ValueError, TypeError):
            return False
    try:
        os.kill(int(pid), 0)
        return True
    except (OSError, ValueError, TypeError):
        return False


def _linux_process_stat(pid, proc_root="/proc"):
    """Read identity fields without being confused by spaces in ``comm``."""
    raw = (Path(proc_root) / str(int(pid)) / "stat").read_text(errors="replace")
    end = raw.rfind(")")
    if end < 0:
        raise ValueError("invalid /proc stat record")
    fields = raw[end + 2:].split()
    if len(fields) < 20:
        raise ValueError("incomplete /proc stat record")
    return {
        "state": fields[0],
        "ppid": int(fields[1]),
        "start_ticks": int(fields[19]),
    }


def process_start_ticks(pid, proc_root="/proc"):
    if not pid:
        return None
    try:
        return _linux_process_stat(pid, proc_root)["start_ticks"]
    except (OSError, ValueError, TypeError):
        return None


def pid_identity_matches(pid, expected_start_ticks=None, proc_root="/proc"):
    """Verify a live PID and, on Linux, its non-reusable process birth value."""
    if not pid_alive(pid):
        return False
    if expected_start_ticks is None:
        return True
    actual = process_start_ticks(pid, proc_root)
    return actual is not None and actual == int(expected_start_ticks)


def process_record(pid):
    record = {"pid": int(pid), "alive": pid_alive(pid)}
    proc = Path("/proc") / str(pid)
    if proc.is_dir():
        try:
            record["comm"] = (proc / "comm").read_text(errors="replace").strip()
        except OSError:
            pass
        try:
            raw = (proc / "cmdline").read_bytes().replace(b"\0", b" ").strip()
            record["command"] = raw.decode("utf-8", "replace")
        except OSError:
            pass
        try:
            record.update(_linux_process_stat(pid))
        except (OSError, ValueError, TypeError):
            pass
    return record


def current_user_aedt_processes():
    records = []
    proc_root = Path("/proc")
    if not proc_root.is_dir():
        return records
    own_uid = os.getuid() if hasattr(os, "getuid") else None
    for entry in proc_root.iterdir():
        if not entry.name.isdigit():
            continue
        try:
            if own_uid is not None and entry.stat().st_uid != own_uid:
                continue
            comm = (entry / "comm").read_text(errors="replace").strip().lower()
            command = (entry / "cmdline").read_bytes().replace(b"\0", b" ").decode("utf-8", "replace").lower()
        except OSError:
            continue
        if "ansysedt" in comm or "ansysedt" in command:
            records.append(process_record(int(entry.name)))
    return sorted(records, key=lambda item: item["pid"])


def related_processes(root_pids):
    """Return only the supplied processes and descendants discoverable in /proc."""
    roots = set(int(pid) for pid in root_pids if pid)
    records = {}
    proc_root = Path("/proc")
    if not proc_root.is_dir():
        return [process_record(pid) for pid in sorted(roots)]
    all_records = {}
    for entry in proc_root.iterdir():
        if not entry.name.isdigit():
            continue
        record = process_record(int(entry.name))
        all_records[record["pid"]] = record
    selected = set(roots)
    changed = True
    while changed:
        changed = False
        for pid, record in all_records.items():
            if pid not in selected and record.get("ppid") in selected:
                selected.add(pid)
                changed = True
    for pid in selected:
        records[pid] = all_records.get(pid, process_record(pid))
    return [records[pid] for pid in sorted(records)]


def disk_usage(path):
    try:
        usage = shutil.disk_usage(path)
        return {"total_bytes": usage.total, "used_bytes": usage.used, "free_bytes": usage.free}
    except OSError as exc:
        return {"error": str(exc)}
