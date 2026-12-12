"""pi coding agent (earendil-works/pi) platform: session-file reader for the session list and timeline.

Records: `<agent dir>/sessions/--<cwd>--/<timestamp>_<id>.jsonl` — line 1 is the `session` header (id, cwd, timestamp),
then tree entries (`message`, `model_change`, `usage`, `compaction`, `branch_summary`, ...).
⚠Metadata only: header id/cwd/timestamp, entry ids and times, provider/model, thinkingLevel, token counts, cost
and tool names.
Message content, tool output, thinking, summaries, session names and system sections are never read; of tool arguments
only the `path` of edit/write calls is read (gitinfo session repos, file_owner ownership).
⚠No hooks yet: rows come from the files alone (ext_presence), so state is always unknown; a running `pi` process
in the same cwd keeps its newest file listed past the window and gives the row its pid (ext_presence._pi_procs).
"""
import glob
import hashlib
import json
import math
import os
import re
import stat
import threading
import time

from sidereus import config   # module access: tests patch `config.ASSET_DIR`
from sidereus.ident import _proj_name, _real_home
from sidereus.transcript import iso_epoch
from sidereus.warn import warn_once

PLAT = "pi"              # hook `platform` value
KEY = "pi"               # row `plat` key (same as the logo `AILG.pi`)
NAME = "Pi"
CHILD_LABEL = "pi -p"    # a run launched from a Claude session's Bash
SCAN_MAX = 256 << 20     # a file first seen above this is read from its last SCAN_MAX bytes (later growth: appended part)
CHK_N = 256              # bytes before the resume offset compared on resume (an in-place rewrite -> full reparse)
TOOLS_N = 50             # tool names kept per session (timeline label, work panel)
HEAD_MAX = 64 << 10      # bytes read for the line-1 header alone (read_head)
_TOOL = re.compile(r"^[A-Za-z0-9_.:-]{1,40}$")
_lock = threading.Lock()
_cache = {}              # path -> ((size, mtime), parsed | None)
REV_HEX = re.compile(r"[0-9a-f]{12}")   # extension rev, fullmatch only (same shape as ext_hook.build)
_REV_LINE = re.compile(rb'^const REV: string = "([0-9a-f]{12})";', re.M)
REV_READ_MAX = 256 << 10  # bytes read from the installed extension when looking for its rev
_rev_memo = {}           # (kind, path) -> ((mtime, size), rev | None)


def root():
    # pi's own override of its config dir; ⚠only an absolute value (a relative one would follow our cwd).
    d = os.environ.get("PI_CODING_AGENT_DIR") or ""
    return d if os.path.isabs(d) else os.path.join(_real_home(), ".pi", "agent")


def _sid_ok(s):
    # ⚠Same rule as ext_store._sid_ok (that module imports this one, so it cannot be imported here); tested on both.
    return isinstance(s, str) and 0 < len(s) <= 64 and all(c.isalnum() or c in "-_" for c in s)


def path_ok(path):
    """A `.jsonl` file whose real path is under the real sessions folder (a symlink out of it is refused)."""
    if not path or not str(path).endswith(".jsonl"):
        return False
    base = os.path.realpath(os.path.join(root(), "sessions"))
    return os.path.realpath(path).startswith(base + os.sep)


def _n(v):
    return int(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) and v > 0 else 0


def _pm(prov, model):
    p = prov if isinstance(prov, str) else ""
    m = model if isinstance(model, str) else ""
    return (p + "/" + m if p and m else m or p)[:40]


def _tuple(u, ts, model):
    """pi `Usage` -> (uncached in, out, cache, thought, ts, model, cost). `reasoning` is already inside `output`."""
    c = u.get("cost")
    tot = c.get("total") if isinstance(c, dict) else None
    usd = float(tot) if isinstance(tot, (int, float)) and not isinstance(tot, bool) and math.isfinite(tot) else None
    return (_n(u.get("input")), _n(u.get("output")), _n(u.get("cacheRead")) + _n(u.get("cacheWrite")), 0,
            float(ts), model, usd)


def _cut(head):
    # ⚠/clone and /fork copy the parent's entries (same ids, usage, times): count only entries after this header.
    hts = head.get("timestamp")
    return iso_epoch(hts) if head.get("parentSession") and isinstance(hts, str) else 0.0


def _lvl(v):
    return v[:20] if isinstance(v, str) and v else None


def _entry(o, s):
    """Fold one parsed line into state `s` (msgs, acts, tools, model)."""
    if not isinstance(o, dict):
        return
    typ, eid = o.get("type"), o.get("id")
    eid = eid[:64] if isinstance(eid, str) and eid else ""
    ets = iso_epoch(o.get("timestamp")) if isinstance(o.get("timestamp"), str) else 0.0
    old = bool(s["cut"] and ets and ets < s["cut"])      # copied parent entry: model tracking only
    s["t1"] = max(s.get("t1") or 0.0, ets)                # R3: newest entry time
    if typ == "model_change":
        s["model"] = _pm(o.get("provider"), o.get("modelId")) or s["model"]
    elif typ == "thinking_level_change":
        s["lvl"] = _lvl(o.get("thinkingLevel")) or s.get("lvl")   # R2: newest level wins (copied ones too, like model)
    elif typ == "message":
        m = o.get("message")
        if not isinstance(m, dict):
            return
        role = m.get("role")
        if role not in ("user", "assistant", "toolResult"):
            return
        mt = m.get("timestamp")
        ts = mt / 1000.0 if isinstance(mt, (int, float)) and not isinstance(mt, bool) and mt > 0 else ets
        if eid and ts and not old:
            s["acts"][eid] = float(ts)
        if role == "assistant":
            pm = _pm(m.get("provider"), m.get("model"))
            s["model"] = pm or s["model"]
            s["lvl"] = _lvl(m.get("thinkingLevel")) or s.get("lvl")
            if eid and not old and isinstance(m.get("usage"), dict):
                s["msgs"][eid] = _tuple(m["usage"], ts, pm or s["model"])
        elif role == "toolResult":
            nm = m.get("toolName")
            if not old and isinstance(nm, str) and _TOOL.fullmatch(nm):
                s["tools"].append((float(ts), nm))
                del s["tools"][:-TOOLS_N]
    elif typ in ("usage", "compaction", "branch_summary"):
        if eid and not old and isinstance(o.get("usage"), dict):
            s["msgs"]["u:" + eid] = _tuple(o["usage"], ets, _pm(o.get("provider"), o.get("model")) or s["model"])


def _feed(f, s):
    """Fold the complete lines from f's position into `s`; s["off"] ends after the last newline. False = line 1 is no header."""
    off = f.tell()
    for ln in f:
        if not ln.endswith(b"\n"):
            break        # ⚠an unterminated last line may be mid-write: it is taken once its newline lands
        off += len(ln)
        try:
            o = json.loads(ln)
        except ValueError:
            o = None
        if s["head"] is None:
            if not isinstance(o, dict) or o.get("type") != "session":
                return False
            s["head"], s["cut"] = o, _cut(o)
            continue
        _entry(o, s)
    s["off"] = off
    return True


def _chk(f, off):
    f.seek(max(0, off - CHK_N))
    return f.read(off - max(0, off - CHK_N))


def _resume(path, st, prev):
    """State of one session file: continue `prev` from its offset when the file only grew, else parse anew.
    A file first seen above SCAN_MAX: header + its last SCAN_MAX bytes (tokens before that are not counted)."""
    try:
        with open(path, "rb") as f:
            if (prev and prev["ino"] == st.st_ino and prev["off"] <= st.st_size
                    and _chk(f, prev["off"]) == prev["chk"]):
                # ⚠copy, never mutate: rows handed out earlier share these dicts and may be iterated on another thread
                s = dict(prev, msgs=dict(prev["msgs"]), acts=dict(prev["acts"]), tools=list(prev["tools"]))
                f.seek(s["off"])
            else:
                s = {"head": None, "cut": 0.0, "model": "", "msgs": {}, "acts": {}, "tools": [],
                     "off": 0, "chk": b"", "ino": st.st_ino, "lvl": None, "t1": 0.0}
                f.seek(0)                         # ⚠the _chk probe above moved the position
                if st.st_size > SCAN_MAX:
                    ln = f.readline(HEAD_MAX)
                    try:
                        h = json.loads(ln) if ln.endswith(b"\n") else None
                    except ValueError:
                        h = None
                    if not isinstance(h, dict) or h.get("type") != "session":
                        return None
                    s["head"], s["cut"] = h, _cut(h)
                    f.seek(st.st_size - SCAN_MAX)
                    f.readline()                  # skip the partial line the cut lands in
            if not _feed(f, s):
                return None
            s["chk"] = _chk(f, s["off"])
    except OSError:
        return None
    return s if s["head"] is not None else None


def read(path):
    """{head, msgs, acts, tools, model, ...} of one session file, or None when line 1 is not a `session` header."""
    try:
        st = os.stat(path)
    except OSError:
        return None
    return _resume(path, st, None)


def _parsed(path, st):
    # ⚠Active pi files grow to tens of MB (★2026-11-26: 42 MB, +3 MB/day); a full reparse per append scaled with the
    # file and the old hard SCAN_MAX skip dropped the session from every list once it crossed the cap.
    key = (st.st_size, st.st_mtime)
    with _lock:
        c = _cache.get(path)
    if c and c[0] == key:
        return c[1]
    r = _resume(path, st, c[1] if c else None)
    with _lock:
        _cache[path] = (key, r)
    return r


def sid_of(path, head):
    """Session id: header `id`, else the `<id>` of file name `<timestamp>_<id>.jsonl`; "" when neither is valid."""
    sid = head.get("id") if isinstance(head, dict) else None
    if not _sid_ok(sid):
        sid = os.path.basename(path)[:-6].split("_", 1)[-1]   # file name = <timestamp>_<id>
    return sid if _sid_ok(sid) else ""


def read_head(path):
    """Line-1 `session` header dict of a session file, or None (only this line is read; HEAD_MAX caps it)."""
    try:
        with open(path, "rb") as f:
            ln = f.readline(HEAD_MAX)
        o = json.loads(ln) if ln.endswith(b"\n") else None
    except (OSError, ValueError):
        return None
    return o if isinstance(o, dict) and o.get("type") == "session" else None


def _row(path, st, r):
    h = r["head"]
    sid = sid_of(path, h)
    if not sid:
        return None
    # ⚠cwd only from the header: the `--<cwd>--` folder name is lossy (`/`, `\`, `:` all became `-`).
    cwd = h.get("cwd") if isinstance(h.get("cwd"), str) else ""
    ts = h.get("timestamp")
    return {"sid": sid, "path": path, "cwd": cwd, "project": _proj_name(cwd) or "?",
            "start": iso_epoch(ts) if isinstance(ts, str) else 0.0, "kind": "",
            "msgs": r["msgs"], "acts": r["acts"], "model": r["model"], "tools": list(r["tools"]),
            "mtime": st.st_mtime}


def _rows(paths, since):
    out, seen = [], set()
    for p in paths:
        try:
            st = os.stat(p)
        except OSError:
            continue
        if st.st_mtime < since or not path_ok(p):
            continue
        seen.add(p)
        r = _parsed(p, st)
        row = _row(p, st, r) if r else None
        if row:
            out.append(row)
    return out, seen


def scan(since=0.0):
    """Session files modified since `since` -> adapter rows (+ model, tools, mtime), cached by (size, mtime)."""
    out, seen = _rows(glob.glob(os.path.join(root(), "sessions", "*", "*.jsonl")), since)
    with _lock:
        if len(_cache) > 2 * len(seen) + 64:
            for k in [k for k in _cache if k not in seen]:
                _cache.pop(k, None)
    return out


NEWEST_N = 8           # files read per cwd folder when looking for a running session's file


def folder(cwd):
    """pi's session folder name for `cwd` (lossy: leading separator dropped, `/`, `\\`, `:` -> `-`)."""
    return "--" + re.sub(r"[/\\:]", "-", re.sub(r"^[/\\]", "", cwd)) + "--"


def newest(cwd):
    """Row of the newest session file (any age) whose header cwd is `cwd`, or None.
    ⚠The folder name is lossy, so the header cwd is checked; only the newest NEWEST_N files are read."""
    if not isinstance(cwd, str) or not cwd:
        return None
    d = os.path.join(root(), "sessions", folder(cwd))
    paths = []
    for p in glob.glob(os.path.join(glob.escape(d), "*.jsonl")):
        try:
            paths.append((os.stat(p).st_mtime, p))
        except OSError:
            continue
    paths.sort(reverse=True)
    for _mt, p in paths[:NEWEST_N]:
        hit = next((c for c in _rows([p], 0.0)[0] if c["cwd"] == cwd), None)
        if hit:
            return hit
    return None


PATH_MISS_S = 30        # a sid with no file yet is looked up again after this long (no glob per poll)
PATH_MEMO_N = 256
_path_memo = {}         # sid -> (path, 0) hit | ("", t) miss


def sid_path(sid, cwd=""):
    """Session file of `sid` (`<ts>_<sid>.jsonl`), or "" — for hook rows: the pi extension sends no transcript_path.
    The cwd folder first, then every folder; memoised (a hit while the file exists, a miss for PATH_MISS_S)."""
    if not _sid_ok(sid):
        return ""
    now = time.time()
    with _lock:
        m = _path_memo.get(sid)
    if m and (m[0] and os.path.isfile(m[0]) and path_ok(m[0]) or not m[0] and 0 <= now - m[1] < PATH_MISS_S):
        return m[0]
    base = os.path.join(root(), "sessions")
    pats = [os.path.join(glob.escape(base), "*", "*_" + sid + ".jsonl")]   # ⚠_sid_ok: no glob metacharacters
    if isinstance(cwd, str) and cwd and "\0" not in cwd and len(cwd) <= 4096:   # ⚠hook cwd is stored raw
        pats.insert(0, os.path.join(glob.escape(os.path.join(base, folder(cwd))), "*_" + sid + ".jsonl"))
    p = ""
    try:
        for pat in pats:
            hits = [h for h in glob.glob(pat) if path_ok(h)]
            if hits:
                p = max(hits)
                break
    except (OSError, ValueError):   # ⚠a raise here would drop every later row in ext_rows' loop-wide except
        p = ""
    with _lock:
        if len(_path_memo) >= PATH_MEMO_N:
            _path_memo.clear()
        _path_memo[sid] = (p, 0) if p else ("", now)
    return p


def one(sid):
    """Row of one session by sid (any age), or None. File name first, then every file (a custom header id)."""
    if not _sid_ok(sid):
        return None
    base = os.path.join(root(), "sessions", "*")
    for paths in (glob.glob(os.path.join(base, "*_" + sid + ".jsonl")), glob.glob(os.path.join(base, "*.jsonl"))):
        hit = next((c for c in _rows(paths, 0.0)[0] if c["sid"] == sid), None)
        if hit:
            return hit
    return None


def session_msgs(path):
    """Per-request tuples of one session file, or None (outside the sessions folder, unreadable)."""
    if not path_ok(path):
        return None
    try:
        st = os.stat(path)
    except OSError:
        return None
    r = _parsed(path, st)
    return dict(r["msgs"]) if r else None


def session_meta(path):
    """Optional adapter key: {effort, think, t0, t1} from the cached pass, or None. R2: think = level is not "off";
    no level entry -> effort and think None (unknown, not off). t0 = this file's own header (a fork's, not the parent's)."""
    if not path_ok(path):
        return None
    try:
        st = os.stat(path)
    except OSError:
        return None
    r = _parsed(path, st)
    if not r:
        return None
    lvl, ts = r.get("lvl"), r["head"].get("timestamp")
    t0 = iso_epoch(ts) if isinstance(ts, str) else 0.0
    return {"effort": lvl, "think": None if lvl is None else lvl != "off", "t0": t0, "t1": max(r.get("t1") or 0.0, t0)}


def who_5h(start, now):
    """{project: {"tok", "sids": {sid: tok}}} of Anthropic-billed entries with start <= ts <= now (QWHO pi rows).
    ⚠Only provider `anthropic` draws on the Claude 5h window; openai/github-copilot/... are other quotas."""
    out = {}
    for r in scan(since=start):
        n = 0
        for t in r["msgs"].values():
            if start <= t[4] <= now and str(t[5]).startswith("anthropic/"):
                n += t[0] + t[1] + t[2]          # in + out + cacheRead + cacheWrite
        if n:
            e = out.setdefault(r["project"], {"tok": 0, "sids": {}})
            e["tok"] += n
            e["sids"][r["sid"]] = e["sids"].get(r["sid"], 0) + n
    return out


AUTH_MAX = 64 << 10      # auth.json bytes read at most (larger -> unknown)
_AUTH_KEY = re.compile(r"[a-z0-9_-]{1,40}")
_AUTH = {}               # memo: {"key": (mtime, size), "kinds": {provider: type}}


def auth_kinds():
    """{provider: login type} from `<root()>/auth.json` (e.g. {"anthropic": "oauth"}), or {} when missing/unreadable.
    ⚠Credential file: only each entry's `type` string is kept; tokens never leave this function (not even in the memo)."""
    p = os.path.join(root(), "auth.json")
    try:
        st = os.stat(p)
    except OSError:
        return {}
    key = (st.st_mtime, st.st_size)
    with _lock:
        if _AUTH.get("key") == key:
            return dict(_AUTH["kinds"])
    kinds = {}
    if st.st_size <= AUTH_MAX and stat.S_ISREG(st.st_mode):   # ⚠a FIFO/device would block or stream
        try:
            with open(p, "rb") as f:
                if not stat.S_ISREG(os.fstat(f.fileno()).st_mode):   # swapped after the stat
                    raise OSError("not a regular file")
                d = json.loads(f.read(AUTH_MAX + 1).decode("utf-8"))
            for k, v in (d.items() if isinstance(d, dict) else ()):
                t = v.get("type") if isinstance(v, dict) else None
                if isinstance(k, str) and _AUTH_KEY.fullmatch(k) and isinstance(t, str) and 0 < len(t) <= 20:
                    kinds[k] = t
            d = None
        except (OSError, ValueError, RecursionError) as e:
            # ⚠type name only: a JSON error message can quote file bytes (a token)
            warn_once("pi-auth", "Could not read pi auth file ({err})", vars={"err": type(e).__name__})
            kinds = {}
    with _lock:
        _AUTH["key"], _AUTH["kinds"] = key, kinds
    return dict(kinds)


def credit_last(msgs):
    """Time of the newest `anthropic/` entry in a session's per-request tuples, or 0."""
    return max([t[4] for t in (msgs or {}).values() if str(t[5]).startswith("anthropic/")] or [0])


def credit(msgs):
    """Row `credit` ({"lastAt": int}) when pi is logged in to Anthropic with OAuth and `msgs` has anthropic/ entries, else None.
    One rule for hook rows (ext.ext_rows) and hook-less rows (ext_presence._row)."""
    if auth_kinds().get("anthropic") != "oauth":
        return None
    la = credit_last(msgs)
    return {"lastAt": int(la)} if la > 0 else None


def _rev_of(kind, path, fn):
    """Memoised fn(bytes) for `path` keyed on (mtime, size); None when missing or unreadable."""
    try:
        st = os.stat(path)
        key = (st.st_mtime, st.st_size)
        with _lock:
            c = _rev_memo.get((kind, path))
        if c and c[0] == key:
            return c[1]
        with open(path, "rb") as f:
            r = fn(f.read(REV_READ_MAX + 1) if kind == "inst" else f.read())
    except OSError:
        return None
    with _lock:
        _rev_memo[(kind, path)] = (key, r)
    return r


def ext_rev(tpl=None):
    """Current extension rev: sha256(raw template bytes)[:12], or None when the template is unreadable."""
    p = tpl or os.path.join(config.ASSET_DIR, "ext-hooks", "pi-extension.ts")
    return _rev_of("tpl", p, lambda b: hashlib.sha256(b).hexdigest()[:12])


def installed_rev():
    """REV of the installed `<root>/extensions/sidereus.ts`, or None (missing, unreadable, no rev, outside root)."""
    p = os.path.join(root(), "extensions", "sidereus.ts")
    # ⚠Same rule as path_ok: the real path must stay under the real agent dir; a symlinked root is resolved.
    if not os.path.realpath(p).startswith(os.path.realpath(root()) + os.sep) or not os.path.isfile(p):
        return None

    def _find(b):
        m = _REV_LINE.search(b[:REV_READ_MAX])
        return m.group(1).decode("ascii") if m else None
    return _rev_of("inst", p, _find)
