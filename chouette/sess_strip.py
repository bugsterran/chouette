"""Row `rsn` — the reasoning strip `thinking | effort:<lvl> | session:Nm` (metadata only).

`rsn` = {"effort": str, "think": True, "min": int}; each key only when known, the whole key absent when none is.
⚠Only `strip_rsn` builds it: Claude Code rows (`parse`) and adapter rows (`ext`, `ext_presence`) share one rule.
⚠Inputs are metadata keys and block types only — never message bodies, thinking text or tool input.
"""
import math
import os
import re
from chouette.memo import BoundedMemo
from chouette.transcript import _TSRAW_RE, iso_epoch

STRIP_EFFORT_RE = re.compile(r"[a-z][a-z0-9-]{0,11}")   # a short level word; anything else is dropped, never shown
STRIP_HEAD_BYTES = 65536    # first-timestamp search window at the head of a transcript
STRIP_MEMO_N = 512          # head_ts memo entries; least-recent dropped first
_HEAD_MEMO = BoundedMemo(STRIP_MEMO_N)   # fp -> t0 stamped by inode; only found values (a short new file may gain its first stamp later)


def effort_word(v):
    """`v` if it is a valid effort level word, else None."""
    return v if isinstance(v, str) and STRIP_EFFORT_RE.fullmatch(v) else None


def _epoch(v):
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) and v > 0 else None


def strip_rsn(effort, think, t0, t1):
    """The row `rsn` dict, or None when nothing is known. ⚠Unknown is absent, never 0/false."""
    out = {}
    w = effort_word(effort)
    if w:
        out["effort"] = w
    if think is True:
        out["think"] = True
    a, b = _epoch(t0), _epoch(t1)
    if a is not None and b is not None and b >= a:   # ⚠a clock step backwards is unknown, not 0 min
        out["min"] = int((b - a) // 60)
    return out or None


def head_ts(fp):
    """Epoch of the first `"timestamp"` within the first STRIP_HEAD_BYTES of `fp`, or None (unreadable / none yet)."""
    try:
        with open(fp, "rb") as f:
            ino = os.fstat(f.fileno()).st_ino
            hit = _HEAD_MEMO.get(fp, stamp=ino)   # ⚠a rewritten file (new inode) is read again
            if hit is not None:
                return hit
            buf = f.read(STRIP_HEAD_BYTES)
    except OSError:
        return None
    for m in _TSRAW_RE.finditer(buf):
        t = iso_epoch(m.group(1).decode("ascii", "replace"), None)
        if t is not None:
            return _HEAD_MEMO.put(fp, t, stamp=ino)
    return None
