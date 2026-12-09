"""One GPU, many processes, one at a time. Standard library only."""
import contextlib
import ctypes
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

__version__ = "0.1.0"
__all__ = ["acquire", "release", "hold", "queue", "free_vram"]

POLL = 1.0  # seconds between checks


def _folder(gpu):
    base = os.environ.get("GPU_TURN_DIR") or Path(tempfile.gettempdir()) / "gpu-turn"
    path = Path(base) / str(int(gpu))
    path.mkdir(parents=True, exist_ok=True)
    return path


def _log(text):
    print(f"[gpu-turn] {text}", file=sys.stderr, flush=True)


@contextlib.contextmanager
def _lock(folder):
    """Short OS-level lock around queue changes. The OS drops it if the process dies."""
    with open(folder / "lock", "a+b") as f:
        if os.name == "nt":
            import msvcrt
            while True:
                try:
                    f.seek(0)
                    msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
                    break
                except OSError:
                    time.sleep(0.02)
            try:
                yield
            finally:
                f.seek(0)
                msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl
            fcntl.flock(f, fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(f, fcntl.LOCK_UN)


def _alive(pid):
    if pid <= 0:
        return False
    if os.name != "nt":
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return False
        except PermissionError:
            return True
        return True
    # Never os.kill() here: on Windows it terminates the process.
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.OpenProcess.restype = ctypes.c_void_p
    k.GetExitCodeProcess.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_ulong)]
    k.CloseHandle.argtypes = [ctypes.c_void_p]
    handle = k.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not handle:
        return ctypes.get_last_error() == 5  # access denied: it exists
    code = ctypes.c_ulong()
    ok = k.GetExitCodeProcess(handle, ctypes.byref(code))
    k.CloseHandle(handle)
    return bool(ok) and code.value == 259  # STILL_ACTIVE


def _read(folder):
    """Tickets in order, dropping those whose process is gone. Call with the lock held."""
    tickets = []
    for path in sorted(folder.glob("*.json")):
        ticket = json.loads(path.read_text(encoding="utf-8"))
        if _alive(ticket["pid"]):
            tickets.append(ticket)
        else:
            path.unlink()
            _log(f"dropped '{ticket['name']}' (pid {ticket['pid']} is gone)")
    return tickets


def free_vram(gpu=0):
    """Free VRAM in MB, or None when nvidia-smi is not available."""
    try:
        out = subprocess.run(
            ["nvidia-smi", "-i", str(gpu), "--query-gpu=memory.free", "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=10, check=True).stdout
        return int(out.strip().splitlines()[0])
    except (OSError, subprocess.SubprocessError, ValueError, IndexError):
        return None


def queue(gpu=0):
    """Current tickets. The first one holds the GPU."""
    folder = _folder(gpu)
    with _lock(folder):
        return _read(folder)


def acquire(name, pid=None, gpu=0, vram=0, vram_timeout=600):
    """Join the queue and block until it is this ticket's turn. Returns the ticket id.

    vram: MB that must be free before starting (covers programs outside the queue).
    vram_timeout: after this many seconds, start anyway with a warning.
    """
    pid = pid or os.getpid()
    folder = _folder(gpu)
    with _lock(folder):
        tickets = _read(folder)
        number = tickets[-1]["id"] + 1 if tickets else 1
        path = folder / f"{number:012d}.json"
        path.write_text(json.dumps({"id": number, "name": name, "pid": pid, "since": time.time()}),
                        encoding="utf-8")
    try:
        told = None
        while True:
            tickets = queue(gpu)
            ids = [t["id"] for t in tickets]
            if number not in ids:
                raise RuntimeError(f"ticket for '{name}' was removed from the queue")
            ahead = ids.index(number)
            if ahead == 0:
                break
            if told != (ahead, ids[0]):
                _log(f"'{name}' waiting: '{tickets[0]['name']}' has the GPU ({ahead} ahead)")
                told = (ahead, ids[0])
            time.sleep(POLL)
        start, warned = time.monotonic(), False
        while vram:
            free = free_vram(gpu)
            if free is None or free >= vram:
                break
            if time.monotonic() - start >= vram_timeout:
                _log(f"only {free} MB free after {vram_timeout} s; starting '{name}' anyway")
                break
            if not warned:
                _log(f"'{name}' waiting for VRAM: {free} MB free, needs {vram} MB")
                warned = True
            time.sleep(POLL)
    except BaseException:
        path.unlink(missing_ok=True)
        raise
    _log(f"'{name}' has the GPU")
    return number


def release(pid=None, gpu=0, ticket=None):
    """Remove one ticket, or every ticket of a process."""
    pid = pid or os.getpid()
    folder = _folder(gpu)
    with _lock(folder):
        for t in _read(folder):
            if t["pid"] == pid and ticket in (None, t["id"]):
                (folder / f"{t['id']:012d}.json").unlink(missing_ok=True)


@contextlib.contextmanager
def hold(name, gpu=0, vram=0, vram_timeout=600):
    """with gpu_turn.hold("transcribe", vram=1500): ..."""
    ticket = acquire(name, gpu=gpu, vram=vram, vram_timeout=vram_timeout)
    try:
        yield
    finally:
        release(gpu=gpu, ticket=ticket)
