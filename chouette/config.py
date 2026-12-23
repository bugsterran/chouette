"""Paths, install config, port and platform flags. DATA_DIR is runtime state; CODE_DIR is the repo root (parent of chouette/)."""
import contextlib
import errno
import io
import os
import stat
import sys
import threading

# DATA_DIR = runtime state (bus, cursors, caches, logs); CODE_DIR = the repo root (chat_server.py, mailbox_config.py, web/).
# ⚠ Same folder today, but never join code paths with DATA_DIR. Older comments say `HOME` for DATA_DIR, not the user's home.
DATA_DIR = os.environ.get("MAILBOX_DIR") or os.path.expanduser("~/.mailbox-mcp")
CODE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # ⚠this file is chouette/config.py — one level up


def claude_home():
    """Claude Code config root: $CLAUDE_CONFIG_DIR, else ~/.claude. ⚠Every reader of the Claude root derives from this."""
    return os.path.expanduser(os.environ.get("CLAUDE_CONFIG_DIR") or "~/.claude")


def claude_json():
    """User-level config: $CLAUDE_CONFIG_DIR/.claude.json when that is set, else ~/.claude.json (Claude Code's rule)."""
    d = os.environ.get("CLAUDE_CONFIG_DIR")
    return os.path.join(os.path.expanduser(d), ".claude.json") if d else os.path.expanduser("~/.claude.json")


# ── Bounded reads of config files (repo- or CLI-owned) ──
CFG_READ_MAX = 16 * 1024 * 1024  # whole-file cap of one config file (★2026-12-23: largest here is ~/.claude.json, 408 KB)
_RD_FLAGS = os.O_RDONLY | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_BINARY", 0)


def _need_regular(st, p):
    if not stat.S_ISREG(st.st_mode):
        raise OSError(errno.EINVAL, "not a regular file", p)


def read_bytes(p, cap=CFG_READ_MAX, head=0):
    """Bytes of a regular file (symlinks followed): all of it, or the first `head`. OSError for a FIFO, device or folder, or over `cap`.
    ⚠Config paths can be repo-controlled: a link to /dev/zero never ends and a FIFO blocks open(). The stat refuses them
    before any open; O_NONBLOCK + fstat cover a swap in between."""
    _need_regular(os.stat(p), p)
    fd = os.open(p, _RD_FLAGS)
    try:
        st = os.fstat(fd)
        _need_regular(st, p)
        if not head and st.st_size > cap:
            raise OSError(errno.EFBIG, "file too large", p)
        lim = head or cap + 1
        b = os.read(fd, min(lim, st.st_size + 1))   # ⚠read(k) reserves k bytes up front: ask for the size, not the cap
        while len(b) != st.st_size and len(b) < lim:   # short read, grew since the stat, or a pseudo file of size 0
            c = os.read(fd, min(lim - len(b), 65536))
            if not c:
                break
            b += c
    finally:
        os.close(fd)
    if not head and len(b) > cap:
        raise OSError(errno.EFBIG, "file too large", p)
    return b


def read_text(p, n=-1, errors="strict", encoding="utf-8-sig", cap=CFG_READ_MAX):
    """Text of a config file (first `n` chars, or all of it up to `cap` bytes); a leading UTF-8 BOM is dropped (editors on Windows write one).
    OSError as in read_bytes. UTF-8 needs at most 4 bytes a char, so 4n + BOM always holds `n` chars."""
    b = read_bytes(p, cap, 4 * n + 3 if n >= 0 else 0)
    return io.TextIOWrapper(io.BytesIO(b), encoding=encoding, errors=errors).read(n)


# First run on a new PC: nothing else creates DATA_DIR (bus writes use mkdir=False). ⚠Never fatal.
try:
    os.makedirs(DATA_DIR, exist_ok=True)
except OSError as _e:
    print(f"⚠ chat_server: cannot create {DATA_DIR} ({_e})", file=sys.stderr, flush=True)
BUS =os.path.join(DATA_DIR, "bus.jsonl")
# Install-specific values come from mailbox_config; ⚠ an import failure must not kill the viewer.
try:
    sys.path.insert(0, CODE_DIR)
    import mailbox_config as _mcfg
    CFG = _mcfg.load()
except Exception as _e:
    print(f"⚠ chat_server: mailbox_config unavailable ({type(_e).__name__}: {_e}) — using defaults",
          file=sys.stderr, flush=True)
    CFG = {}
# ASSET_DIR = where web/, docs/, hooks/, mcp/ are read from: CODE_DIR in a clone, CODE_DIR/chouette/_bundle in a pipx/uv install.
try:
    ASSET_DIR = _mcfg.asset_dir(CODE_DIR)
except Exception:
    ASSET_DIR = CODE_DIR
IS_CLONE = ASSET_DIR == CODE_DIR   # False = installed package: no repo to point sessions at (pipelines, tour, arch-map)
MINE = list((CFG.get("self") or {}).get("ids") or [])      # our (this session's) ids — right-side bubbles
# Port: --port (below) > env CHOUETTE_PORT > config `port` > 8799, via mailbox_config.port() — the same resolver the clients use.
try:
    PORT = _mcfg.port()
except Exception:
    PORT = 8799
try:
    INSTANCE_ID = _mcfg.instance_id(DATA_DIR)   # sent as X-Chouette-Instance; chouette_cli compares it with its own data dir
except Exception:
    INSTANCE_ID = ""
GZIP_MIN = 4096         # below this, compression saves less than the header costs
# ★Mac-only gate — there were 0 branches, so "what is Mac-only" was recounted every time ⇒ collected here.
#   On non-Mac only these features switch off quietly (each function falls back to its "unavailable" value, no exception).
#     · session detection `ps -Ao`·`lsof -d cwd`     ⇒ needs /proc walk
#     · watcher process env `ps -Ewwo`               ⇒ /proc/<pid>/environ
#     · sleep intervals `pmset -g log`               ⇒ journalctl or other power-event log
#     · OAuth token `security find-generic-password` ⇒ libsecret · DPAPI
#     · idle-sleep prevention `caffeinate`           ⇒ systemd-inhibit etc.
#     · boot time `sysctl -n kern.boottime`          ⇒ /proc/stat btime
IS_MAC = sys.platform == "darwin"
IS_WIN = sys.platform == "win32"


@contextlib.contextmanager
def file_lock(path):
    """Exclusive lock on `path` (opened for append) for the with-block: fcntl.flock, else msvcrt byte-0 lock."""
    with open(path, "a", encoding="utf-8") as lf:
        try:
            import fcntl
        except ImportError:
            fcntl = None
        if fcntl is not None:
            fcntl.flock(lf.fileno(), fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(lf.fileno(), fcntl.LOCK_UN)
            return
        import msvcrt
        lf.seek(0)
        msvcrt.locking(lf.fileno(), msvcrt.LK_LOCK, 1)
        try:
            yield
        finally:
            lf.seek(0)
            msvcrt.locking(lf.fileno(), msvcrt.LK_UNLCK, 1)


def pid_alive(pid):
    """True = running, False = certainly gone, None = unknown (bad pid or unexpected error)."""
    # ⚠Windows: os.kill(pid, 0) calls TerminateProcess — it kills the target. Use OpenProcess there.
    try:
        pid = int(pid)
    except (TypeError, ValueError):
        return None
    if pid <= 0:
        return None
    if IS_WIN:
        return _win_pid_alive(pid)
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True                                   # exists under another user
    except (OSError, OverflowError, ValueError):
        return None
    return True


def _win_pid_alive(pid):
    """Windows half of pid_alive. ⚠An exited process still opens while any handle holds it (parent, terminal):
    a successful OpenProcess alone read a dead CLI as alive, so the handle is also waited on with timeout 0."""
    try:
        import ctypes
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)   # own instance: argtypes never leak to other callers
        k32.OpenProcess.restype = ctypes.c_void_p
        k32.OpenProcess.argtypes = (ctypes.c_uint32, ctypes.c_int, ctypes.c_uint32)
        k32.WaitForSingleObject.restype = ctypes.c_uint32
        k32.WaitForSingleObject.argtypes = (ctypes.c_void_p, ctypes.c_uint32)
        k32.CloseHandle.argtypes = (ctypes.c_void_p,)
        h = k32.OpenProcess(0x00101000, False, pid)             # SYNCHRONIZE | PROCESS_QUERY_LIMITED_INFORMATION
        if not h and ctypes.get_last_error() == 5:
            h = k32.OpenProcess(0x00100000, False, pid)         # SYNCHRONIZE alone
        if not h:
            err = ctypes.get_last_error()
            if err == 5:
                return True                                     # ERROR_ACCESS_DENIED = exists
            return False if err == 87 else None                 # ERROR_INVALID_PARAMETER = no such pid
        try:
            r = k32.WaitForSingleObject(h, 0)
        finally:
            k32.CloseHandle(h)
        if r == 0:
            return False                                        # WAIT_OBJECT_0: signalled = exited
        return True if r == 0x102 else None                     # WAIT_TIMEOUT = still running
    except Exception:
        return None


_DAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
_MONS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


def lstart_fmt(epoch):
    """`ps -o lstart` text (LC_ALL=C, whitespace collapsed) of an epoch in local time.
    ⚠Must stay byte-identical to ext-hooks/ext_hook.py `_lstart_fmt`: the server compares the hook's pstart verbatim."""
    import time
    t = time.localtime(int(epoch))
    return "%s %s %d %02d:%02d:%02d %d" % (_DAYS[t.tm_wday], _MONS[t.tm_mon - 1], t.tm_mday,
                                          t.tm_hour, t.tm_min, t.tm_sec, t.tm_year)


def win_pid_start(pid):
    """Windows start time of `pid` in `lstart_fmt` form; "" when the pid does not exist, None when unknown."""
    try:
        import ctypes
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)   # own instance: argtypes never leak to pid_alive
        k32.OpenProcess.restype = ctypes.c_void_p
        k32.OpenProcess.argtypes = (ctypes.c_uint32, ctypes.c_int, ctypes.c_uint32)
        k32.CloseHandle.argtypes = (ctypes.c_void_p,)
        h = k32.OpenProcess(0x1000, False, int(pid))            # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            return "" if ctypes.get_last_error() == 87 else None   # ERROR_INVALID_PARAMETER = no such pid
        try:
            c, e, k, u = (ctypes.c_ulonglong(), ctypes.c_ulonglong(), ctypes.c_ulonglong(), ctypes.c_ulonglong())
            if not k32.GetProcessTimes(ctypes.c_void_p(h), ctypes.byref(c), ctypes.byref(e),
                                       ctypes.byref(k), ctypes.byref(u)):
                return None
        finally:
            k32.CloseHandle(h)
        if not c.value:
            return None
        return lstart_fmt((c.value - 116444736000000000) // 10000000)   # FILETIME 1601 -> Unix epoch
    except Exception:
        return None


argv = sys.argv[1:]
if "--port" in argv:
    PORT = int(argv[argv.index("--port") + 1])


def viewer_origin(o):
    """True when an Origin header is this viewer's own page (chat_server `_origin_ok` · routes_post relay check)."""
    return (o or "").strip() in ("http://127.0.0.1:%d" % PORT, "http://localhost:%d" % PORT)


_lock = threading.Lock()


# ── Identity and target when the user posts directly ──────────────────────
#   The viewer is **a human's screen**, so it never borrows an agent id — mixed attribution corrupts judgments.
#   Override: env MAILBOX_VIEWER_ME / MAILBOX_VIEWER_ROOM > config viewer_me / default_room > default.
VIEWER_ME = os.environ.get("MAILBOX_VIEWER_ME") or CFG.get("viewer_me") or "사용자"
# ⚠Both default spellings (ko, en) count as «not set»: config.example.json ships "user", so a copied file still follows the UI language.
VIEWER_ME_DEFAULTS = ("사용자", "user")


def viewer_ids(me):
    """Ids matched as the viewer: an explicit name alone, else both default spellings (a language switch keeps old posts mine)."""
    return [me] if me not in VIEWER_ME_DEFAULTS else list(VIEWER_ME_DEFAULTS)


def viewer_me_for(me, lang):
    """Author id for one viewer post: an explicit name as-is, else the default spelling of the page's UI language."""
    return me if me not in VIEWER_ME_DEFAULTS else VIEWER_ME_DEFAULTS[1 if lang == "en" else 0]
ROOM_DEFAULT = os.environ.get("MAILBOX_VIEWER_ROOM") or CFG.get("default_room") or "general"
BUS_PATH = os.path.join(DATA_DIR, "bus.jsonl")
