"""Live «now» line per Claude Code session, from the tool hooks' records (hooks/now_mark.py).

Files: `DATA_DIR/nowmark/<sid>.json` (main thread) · `<sid>.<aid>.json` (one per subagent).
`now_lines(sid, since, now)` -> (main record or None, {aid: record}); `row_now(...)` = row keys `nowl`/`nowa`.
`turn_start(fp)` = time of the newest turn-end marker in the transcript tail (the current turn began after it).
Metadata only: a record leaves here as {k, n, g, t0[, t1, ok]} — kind, tool name, label (file path or the Bash
`description`, cut again), start/end time, ok flag. Every other key in the file is dropped, whatever the hook wrote.
"""
import json
import math
import os
import re
import stat
import time

from sidereus.config import DATA_DIR
from sidereus.memo import BoundedMemo
from sidereus.redact import redact
from sidereus.transcript import _tail_lines, iso_epoch

NM_DIR = os.path.join(DATA_DIR, "nowmark")
NM_READ_MAX = 2048                   # a hook record is < 1 KB (hooks/now_mark.py REC_MAX); larger is not ours
NM_MAX_S = 21600                     # a record whose last time is older than 6 h is not "now"
NM_KEEP_S = 86400                    # files untouched for a day are deleted (lazily, on read)
NM_PRUNE_S = 600                     # at most one retention sweep per 10 min
NM_SKEW_S = 60                       # t0 further in the future than this is refused
NM_SUB_MAX = 32                      # subagent records per session; newest kept (open ones first)
NM_MEMO_MAX = 1024
NM_TURN_TAIL = 262144                # transcript tail bytes searched for the last turn-end marker
NM_TURN_ENDS = ("turn_duration", "stop_hook_summary")   # system subtypes stamped only when a turn ends (parse._scan_tail)
# ⚠Same caps and cut as hooks/now_mark.py DESC_MAX / PATH_MAX / _label (tests/test_now_marks.py pins both sides).
NM_DESC_MAX = 80
NM_PATH_MAX = 300
NM_KINDS = ("edit", "read", "bash", "agent", "tool")
_SID_RE = re.compile(r"[0-9a-zA-Z-]{8,64}")      # fullmatch only: `$` would allow a trailing newline
_AID_RE = re.compile(r"[0-9a-zA-Z_-]{1,64}")
_NAME_RE = re.compile(r"[A-Za-z0-9_.:-]{1,64}")
_CTRL_RE = re.compile(u"[\x00-\x1f\x7f-\x9f  ]")
_NM_MEMO = BoundedMemo(NM_MEMO_MAX)  # file name -> validated record or False, stamped by (mtime_ns, size)
_NM_LS = {}                          # "v" -> (dir mtime_ns, {sid: [aid, ...]})
_NM_TURN = BoundedMemo(NM_MEMO_MAX)  # transcript path -> last turn-end epoch (0 = none in the tail), stamped by (mtime_ns, size)
_NM_PRUNE_AT = [0.0]
_now = time.time


def _num(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x) and x > 0


def _cut(k, g):
    """The label, one line, cut to the kind's cap (the hook already did this; a forged file is cut again here)."""
    if not isinstance(g, str):
        return ""
    g = " ".join(_CTRL_RE.sub(" ", g).split())
    if k == "bash":
        # ⚠The description is model-written and may quote a secret (`export API_KEY=...`); mask before the cut
        #   so a cut never leaves a half token unmasked. The hook cannot import this module, so it is done on read.
        g = redact(g)
        return g if len(g) <= NM_DESC_MAX else g[:NM_DESC_MAX - 1].rstrip() + u"…"
    return g[:NM_PATH_MAX]


def _valid(d, sid, aid):
    """Allow-listed copy of one record, or False. ⚠sid/aid inside must equal the file name."""
    if not isinstance(d, dict) or d.get("v") != 1 or d.get("sid") != sid:
        return False
    if (d.get("aid") or "") != aid:
        return False
    k, n, t0 = d.get("k"), d.get("n"), d.get("t0")
    if k not in NM_KINDS or not isinstance(n, str) or not _NAME_RE.fullmatch(n) or not _num(t0):
        return False
    # ⚠Built key by key: an unknown key (e.g. a forged `command`) never reaches a row.
    rec = {"k": k, "n": n, "g": _cut(k, d.get("g")), "t0": t0}
    t1 = d.get("t1")
    if _num(t1) and t1 >= t0:
        rec["t1"] = t1
        if type(d.get("ok")) is int and d["ok"] in (0, 1):
            rec["ok"] = d["ok"]
    return rec


def _load(name, sid, aid):
    """Validated record of one file (memo by (mtime_ns, size)) or None. Regular files only."""
    fp = os.path.join(NM_DIR, name)
    try:
        st = os.lstat(fp)
    except OSError:
        return None
    if not stat.S_ISREG(st.st_mode) or st.st_size > NM_READ_MAX:
        return None                  # ⚠a symlink is not a hook record (the hook writes via os.replace)
    key = (st.st_mtime_ns, st.st_size)
    rec = _NM_MEMO.get(name, None, stamp=key)
    if rec is None:
        try:
            fd = os.open(fp, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
            with os.fdopen(fd, "rb") as f:
                raw = f.read(NM_READ_MAX + 1)
            d = json.loads(raw.decode("utf-8")) if len(raw) <= NM_READ_MAX else None
        except (OSError, ValueError):
            d = None
        rec = _NM_MEMO.put(name, _valid(d, sid, aid), stamp=key)
    return rec or None


def _dir_ok():
    """Dir mtime_ns, or None when missing or not a real directory (⚠a symlinked nowmark dir is refused)."""
    try:
        st = os.lstat(NM_DIR)
    except OSError:
        return None
    return st.st_mtime_ns if stat.S_ISDIR(st.st_mode) else None


def _subs_of(sid, dmt):
    """Subagent ids with a record for `sid`; the listing is memoised by the dir's mtime_ns."""
    ent = _NM_LS.get("v")
    if not ent or ent[0] != dmt:
        idx = {}
        try:
            names = os.listdir(NM_DIR)
        except OSError:
            names = []
        for name in names:
            parts = name[:-5].split(".") if name.endswith(".json") else []
            if len(parts) == 2 and _SID_RE.fullmatch(parts[0]) and _AID_RE.fullmatch(parts[1]):
                idx.setdefault(parts[0], []).append(parts[1])
        ent = _NM_LS["v"] = (dmt, idx)
    return ent[1].get(sid, ())


def _fresh(rec, since, now):
    last = rec.get("t1") or rec["t0"]
    return (rec["t0"] >= since and now - last <= NM_MAX_S and rec["t0"] <= now + NM_SKEW_S)


def _out(rec):
    o = dict(rec, t0=int(rec["t0"]))
    if "t1" in o:
        o["t1"] = int(o["t1"])
    return o


def prune(now):
    """Delete regular files untouched for NM_KEEP_S -> count; runs at most once per NM_PRUNE_S. Fail-silent."""
    if now - _NM_PRUNE_AT[0] < NM_PRUNE_S:
        return 0
    _NM_PRUNE_AT[0] = now
    if _dir_ok() is None:
        return 0
    n = 0
    try:
        names = os.listdir(NM_DIR)
    except OSError:
        return 0
    for name in names:
        fp = os.path.join(NM_DIR, name)
        try:
            st = os.lstat(fp)
            if stat.S_ISREG(st.st_mode) and now - st.st_mtime > NM_KEEP_S:
                os.unlink(fp)
                _NM_MEMO.pop(name, None)
                n += 1
        except OSError:
            continue
    return n


def turn_start(fp):
    """Epoch of the newest main-thread turn-end marker in the transcript tail; 0 = unknown (no file, none in the tail)."""
    if not isinstance(fp, str) or not fp:
        return 0
    try:
        st = os.stat(fp)
    except OSError:
        return 0
    key = (st.st_mtime_ns, st.st_size)
    v = _NM_TURN.get(fp, None, stamp=key)
    if v is None:
        v = 0
        for line in reversed(_tail_lines(fp, nbytes=NM_TURN_TAIL, limit=100000)):
            if not any(('"%s"' % k) in line for k in NM_TURN_ENDS):
                continue
            try:
                d = json.loads(line)
            except ValueError:
                continue
            if isinstance(d, dict) and d.get("type") == "system" and d.get("subtype") in NM_TURN_ENDS \
                    and not d.get("isSidechain"):
                v = iso_epoch(d.get("timestamp"), 0.0) or 0
                if v:
                    break
        v = _NM_TURN.put(fp, v, stamp=key)
    return v


def now_lines(sid, since=0, now=None, turn_fp=None):
    """(main record or None, {aid: record}) for one session; records with t0 < since or stale are left out.
    With `turn_fp` the main record must also start after the transcript's last turn end (subagents may outlive a turn)."""
    now = _now() if now is None else now
    if not isinstance(sid, str) or not _SID_RE.fullmatch(sid):
        return None, {}
    prune(now)
    dmt = _dir_ok()
    if dmt is None:
        return None, {}
    since = since if _num(since) else 0
    m = _load(sid + ".json", sid, "")
    main = _out(m) if m and _fresh(m, since, now) and (not turn_fp or m["t0"] >= turn_start(turn_fp)) else None
    subs = []
    for aid in _subs_of(sid, dmt):
        r = _load("%s.%s.json" % (sid, aid), sid, aid)
        if r and _fresh(r, since, now):
            subs.append((aid, r))
    # ⚠Cap keeps the open (no t1) and newest records; a finished old subagent goes first.
    subs.sort(key=lambda x: ("t1" not in x[1], x[1]["t0"]), reverse=True)
    return main, {aid: _out(r) for aid, r in subs[:NM_SUB_MAX]}


def row_now(sid, alive, st0, human_at, now, fp=None):
    """Row keys: `nowl` (main, only while the turn is live) and `nowa` {aid: record}; absent = no record (not zero)."""
    if not alive:
        return {}
    busy = st0 in ("tool", "think", "run")
    # ⚠A turn woken without a prompt (asyncRewake, task notification) leaves humanAt behind: gate on the last turn end too.
    main, subs = now_lines(sid, human_at or 0, now, fp if busy else None)
    out = {}
    # R2: once the turn has ended (wait/ask/idle) the line goes; the row shows its own state instead.
    if main and busy:
        out["nowl"] = main
    if subs:
        out["nowa"] = subs
    return out
