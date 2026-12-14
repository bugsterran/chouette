"""Context window reported by Claude Code's Stop hook (hooks/mailbox_stop.py writes `DATA_DIR/ctxwin/<sid>.json`).

`hook_win(sid)` = that session's window, 0 = no usable record (callers fall back to live_win's 3-tier estimate).
Metadata only: the record holds `{"sid", "w", "t"}` — session id, window size, time.
"""
import json
import os
import re
import stat

from sidereus.config import DATA_DIR
from sidereus.memo import BoundedMemo

HW_DIR = os.path.join(DATA_DIR, "ctxwin")
# ⚠Same range as hooks/mailbox_stop.py HW_MIN/HW_MAX (tests/test_ctx_marks.py pins both sides).
HW_MIN = 100_000
HW_MAX = 10_000_000
HW_READ_MAX = 4096                   # a record is ~80 bytes; anything larger is not ours
HW_MEMO_MAX = 512
_SID_RE = re.compile(r"[0-9a-zA-Z-]{8,64}")   # = hooks/mailbox_stop.py WIN_SID (fullmatch: `$` would allow a trailing newline)
_HW_MEMO = BoundedMemo(HW_MEMO_MAX)  # sid -> w, stamped by the file's (mtime_ns, size)


def _ok_w(w):
    return isinstance(w, int) and not isinstance(w, bool) and HW_MIN <= w <= HW_MAX


def _read(fp, sid):
    try:
        with open(fp, "rb") as f:
            raw = f.read(HW_READ_MAX + 1)
        if len(raw) > HW_READ_MAX:
            return 0
        d = json.loads(raw.decode("utf-8"))
    except (OSError, ValueError):
        return 0
    if not isinstance(d, dict) or d.get("sid") != sid:
        return 0                     # ⚠a record whose sid is not its file name is never trusted
    w = d.get("w")
    return w if _ok_w(w) else 0


def hook_win(sid):
    """Window from the session's Stop-hook record -> int, 0 when missing, unreadable, mismatched or out of range."""
    if not isinstance(sid, str) or not _SID_RE.fullmatch(sid):
        return 0
    fp = os.path.join(HW_DIR, sid + ".json")
    try:
        st = os.lstat(fp)
    except OSError:
        return 0
    if not stat.S_ISREG(st.st_mode):
        return 0                     # ⚠a symlink is not a hook record (the hook writes regular files via os.replace)
    key = (st.st_mtime_ns, st.st_size)
    w = _HW_MEMO.get(sid, None, stamp=key)
    if w is None:
        w = _HW_MEMO.put(sid, _read(fp, sid), stamp=key)
    return w if _ok_w(w) else 0


def prune(now, days=30):
    """Drop records older than `days` -> count dropped. Fail-silent: a listing or unlink error drops nothing more."""
    cut, n = now - days * 86400, 0
    try:
        names = os.listdir(HW_DIR)
    except OSError:
        return 0
    for name in names:
        fp = os.path.join(HW_DIR, name)
        try:
            st = os.lstat(fp)
            if stat.S_ISREG(st.st_mode) and st.st_mtime < cut:
                os.unlink(fp)
                _HW_MEMO.pop(name[:-5] if name.endswith(".json") else name, None)
                n += 1
        except OSError:
            continue
    return n
