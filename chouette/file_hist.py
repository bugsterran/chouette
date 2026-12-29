"""File history: a 7-day on-disk store of file-edit tool calls (metadata only), plus the commits that touched a file.

Claude Code Edit/Write/MultiEdit/NotebookEdit targets (session + subagent transcripts) and pi edit/write targets are
read whole by a background loop (file_owner keeps 24 h from a 1 MB tail); request threads only read memory.
⛔Kept per edit: path · time · session id · aid · agent type · Agent description · model · cwd. Tool inputs
  (old_string/new_string/content) are parsed and dropped — never stored or returned.
⚠Not recorded: Bash-made edits and Codex/Gemini/Cursor/Copilot edits (same scope as file_owner).
"""
import glob
import hashlib
import json
import math
import os
import re
import subprocess
import sys
import threading
import time

from chouette import boot_queue, git_view, plat_pi, write_repos   # module access: tests patch `plat_pi.root`
from chouette.config import DATA_DIR
from chouette.redact import redact
from chouette.warn import warn_once
from chouette.bus import _atomic_write
from chouette.claude_roots import projects_dirs
from chouette.transcript import CLAUDE_PROJECTS, _line_ts
from chouette.ident import _proj_name, _sid8
from chouette.gitinfo import _git_root, _git_run
from chouette.agents import sub_globs
from chouette.file_owner import FO_MAIN, FO_TOOLS, _pi_edits, _pi_who, _who

FH_DIR = os.path.join(DATA_DIR, "file-hist")   # edits-YYYYMMDD.jsonl (UTC day of the edit) + offsets.json
FH_KEEP_S = 7 * 86400          # reads keep 7 days
FH_FILE_DAYS = 8               # day files older than this are removed
FH_TICK_S = 30                 # loop period
FH_TICK_BYTES = 256 << 20      # bytes read per pass; the rest waits for the next pass (`partial`)
FH_CHUNK = 1 << 20             # read size
FH_MAX = 200_000               # records kept in memory; the oldest are dropped past it
FH_LIST_MAX = 3000             # /api/filehist rows
FH_EDITS_MAX = 500             # /api/filehist/file edit rows
FH_DESC_MAX = 200
FH_MODEL_MAX = 80
FH_PATH_MAX = 4096
FH_GIT_N = 50
FH_GIT_TIMEOUT = 3
FH_GIT_TTL = 60
FH_GIT_MAX = 256
FH_SUBJ_MAX = 200
_DAY_RE = re.compile(r"edits-(\d{8})\.jsonl\Z")
_K_RE = re.compile(r"[0-9a-f]{16}\Z")
_OFF_FILE = "offsets.json"


def _fresh():
    """Empty store. by_p: abs path -> [(t, s, a, g, d, m, c, k)] · keys: dedupe keys · off: fp -> {i, o, w} ·
    pend: records whose disk append failed (retried before offsets are saved)."""
    return {"loaded": False, "partial": True, "by_p": {}, "keys": set(), "n": 0, "off": {}, "pend": []}


_FH = _fresh()                  # mutated in place, never rebound (tests: _FH.clear(); _FH.update(_fresh()))
_FH_LOCK = threading.Lock()     # guards _FH and _FH_GIT
_FH_LOAD = threading.Lock()     # one disk load
_FH_SCAN = threading.Lock()     # one scanner
_FH_GIT = {}                    # (repo root, rel) -> (at, [commit] | None), insertion order = age


def _key(*parts):
    # nosemgrep: python.lang.security.insecure-hash-algorithms.insecure-hash-algorithm-sha1 -- dedup key, not security
    return hashlib.sha1("|".join(str(x) for x in parts).encode("utf-8", "replace"), usedforsecurity=False).hexdigest()[:16]


def _s(v, cap):
    return sys.intern(v[:cap]) if isinstance(v, str) else ""


def _rec_from(d):
    """Allow-listed record tuple from a stored dict, or None (⚠a tampered file never adds keys to a reply)."""
    if not isinstance(d, dict):
        return None
    p, t, k = d.get("p"), d.get("t"), d.get("k")
    if not (isinstance(p, str) and os.path.isabs(p) and len(p) <= FH_PATH_MAX) or not isinstance(k, str) \
            or not _K_RE.match(k) or isinstance(t, bool) or not isinstance(t, (int, float)) or not math.isfinite(t):
        return None
    return (float(t), _s(d.get("s"), 128), _s(d.get("a"), 128), _s(d.get("g"), 128), _s(d.get("d"), FH_DESC_MAX),
            _s(d.get("m"), FH_MODEL_MAX), _s(d.get("c"), FH_PATH_MAX), k), sys.intern(os.path.normpath(p))


def _rec_dict(p, r):
    t, s, a, g, d, m, c, k = r
    return {"p": p, "t": t, "s": s, "a": a, "g": g, "d": d, "m": m, "c": c, "k": k}


def _add(p, r):
    """Under _FH_LOCK: add one record unless its key is known. True if added."""
    if r[7] in _FH["keys"]:
        return False
    _FH["keys"].add(r[7])
    _FH["by_p"].setdefault(p, []).append(r)
    _FH["n"] += 1
    return True


def _prune_mem(now):
    """Under _FH_LOCK: drop records older than FH_KEEP_S, then the oldest past FH_MAX."""
    cut = now - FH_KEEP_S
    if _FH["n"] > FH_MAX:
        ts = sorted(r[0] for lst in _FH["by_p"].values() for r in lst)
        cut = max(cut, ts[len(ts) - FH_MAX])
        warn_once("filehist:cap", "File history holds over {n} edits — the oldest are dropped", vars={"n": FH_MAX})
    n = 0
    for p in list(_FH["by_p"]):
        lst = _FH["by_p"][p]
        keep = [r for r in lst if r[0] >= cut]
        if len(keep) != len(lst):
            for r in lst:
                if r[0] < cut:
                    _FH["keys"].discard(r[7])
            if keep:
                _FH["by_p"][p] = keep
            else:
                del _FH["by_p"][p]
        n += len(keep)
    _FH["n"] = n


def _day(t):
    return time.strftime("%Y%m%d", time.gmtime(t))


def _ensure_loaded(now=None):
    """Load day files + offsets from FH_DIR once per process (restart keeps 7 days, R5)."""
    if _FH["loaded"]:
        return
    with _FH_LOAD:
        if _FH["loaded"]:
            return
        now = time.time() if now is None else now
        cut, oldest = now - FH_KEEP_S, _day(now - FH_FILE_DAYS * 86400)
        got = []
        try:
            names = sorted(os.listdir(FH_DIR))
        except OSError:
            names = []
        for fn in names:
            m = _DAY_RE.match(fn)
            if not m or m.group(1) < oldest:
                continue
            try:
                with open(os.path.join(FH_DIR, fn), "rb") as f:
                    for ln in f:
                        try:
                            x = _rec_from(json.loads(ln))
                        except ValueError:
                            continue          # torn last line of a crashed append
                        if x and x[0][0] >= cut:
                            got.append(x)
            except OSError:
                continue
        off = {}
        try:
            with open(os.path.join(FH_DIR, _OFF_FILE), encoding="utf-8") as f:
                raw = json.load(f)
        except (OSError, ValueError):
            raw = {}
        for fp, v in (raw.items() if isinstance(raw, dict) else ()):
            if isinstance(v, dict) and isinstance(v.get("i"), int) and isinstance(v.get("o"), int) and v["o"] >= 0:
                w = v.get("w")
                off[fp] = {"i": v["i"], "o": v["o"], "w": tuple(w) if isinstance(w, list) and len(w) in (3, 5) else None}
        with _FH_LOCK:
            for r, p in got:
                _add(p, r)
            _FH["off"] = off
            _prune_mem(now)
            _FH["loaded"] = True


def _lines(buf, start, end, needle, limit=0):
    """Complete lines of buf[start:end] holding `needle` (byte search before any json.loads)."""
    n, i = 0, buf.find(needle, start, end)
    while i >= 0:
        a = max(buf.rfind(b"\n", start, i) + 1, start)
        b = buf.find(b"\n", i, end)
        b = end if b < 0 else b
        yield buf[a:b]
        n += 1
        if (limit and n >= limit) or b >= end:
            return
        i = buf.find(needle, b + 1, end)


def _cc_line(ln):
    """[(abs path, ts, model, tool_use id)] of one Claude Code line's file-edit tool_use blocks (path only)."""
    try:
        e = json.loads(ln)
    except ValueError:
        return []
    m = e.get("message") if isinstance(e, dict) else None
    c = m.get("content") if isinstance(m, dict) else None
    if not isinstance(c, list) or e.get("forkedFrom"):   # ⚠a fork's copy: its file is newer, so it is read before the parent's
        return []
    ts = _line_ts(e, 0)
    model = m.get("model") if isinstance(m.get("model"), str) else ""
    out = []
    for it in c:
        if not isinstance(it, dict) or it.get("type") != "tool_use" or it.get("name") not in FO_TOOLS:
            continue
        inp = it.get("input") if isinstance(it.get("input"), dict) else {}
        p = inp.get("file_path") or inp.get("notebook_path") or ""
        if isinstance(p, str) and os.path.isabs(p) and len(p) <= FH_PATH_MAX and ts:
            out.append((os.path.normpath(p), ts, model, it.get("id") if isinstance(it.get("id"), str) else ""))
    return out


def _scan_buf(buf, start, end, fp, kind, who, cut, out):
    """Append (path, record) of complete lines buf[start:end] to `out`; returns the file's who tuple."""
    if kind == "pi":
        if who is None:
            w = _pi_who(fp)
            who = w if w[0] else None          # no header yet: nothing is attributed, re-read next pass
        if who is None:
            return None
        sid, cwd, since = who
        seen = {}
        lines = [x.decode("utf-8", "replace") for x in _lines(buf, start, end, b'"toolCall"')]
        for p, ts, aid, agent, lid in _pi_edits(lines, cwd, since, ids=True):
            if ts < cut or len(p) > FH_PATH_MAX:
                continue
            # ⚠Timestamps are whole seconds and `seen` lives for one buffer: two same-second edits of one file read in
            # different chunks or passes got one key and the second was dropped. The line's entry id is stable across
            # re-reads; a line with no id keeps the old (sid, aid, ts, path) key.
            g = (lid, aid, p) if lid else (aid, ts, p)
            j = seen[g] = seen.get(g, -1) + 1   # same call twice in one line: count both
            base = (sid, "id", lid, aid, p) if lid else (sid, aid, ts, p)
            out.append((p, (ts, sid, aid, agent or "", "", "", cwd, _key(*base, j) if j else _key(*base))))
        return who
    if who is None or not who[4]:
        cl = [x.decode("utf-8", "replace") for x in _lines(buf, start, end, b'"cwd"', 3)]
        if cl or who is None:
            w = _who(fp, kind is True, cl)
            who = w if who is None or w[4] else who
    sid, aid, agent, desc, cwd = who
    for ln in _lines(buf, start, end, b'"tool_use"'):
        if b'"file_path"' not in ln and b'"notebook_path"' not in ln:
            continue
        for p, ts, model, tid in _cc_line(ln):
            if ts < cut:
                continue
            # A tool_use id is unique across copies of the same line (a resumed session's new file): counted once.
            k = _key(tid, p) if tid else _key(sid, aid, ts, p)
            out.append((p, (ts, sid, aid, agent, (redact(desc or "") or "")[:FH_DESC_MAX], model[:FH_MODEL_MAX], cwd, k)))
    return who


def _read_file(fp, kind, off, who, budget, cut, out):
    """Read fp from `off` in FH_CHUNK pieces up to `budget` bytes -> (new offset, who, bytes read, reached EOF).
    ⚠The offset stays at the start of an unfinished line (same rule as failures_scan._fail_read)."""
    used, eof, rem, long_, new_off = 0, False, b"", [], off
    with open(fp, "rb") as f:
        skip_first = False
        if off > 0:
            f.seek(off - 1)
            skip_first = f.read(1) != b"\n"
        f.seek(off)
        while used < budget:
            chunk = f.read(FH_CHUNK)
            if not chunk:
                eof = True
                break
            used += len(chunk)
            new_off += len(chunk)
            if chunk.find(b"\n") < 0:
                long_.append(chunk)        # line longer than a chunk: join once
                continue
            if long_:
                rem += b"".join(long_)
                long_ = []
            buf = rem + chunk if rem else chunk
            end, start = buf.rfind(b"\n"), 0
            if skip_first:
                start, skip_first = buf.find(b"\n") + 1, False
            who = _scan_buf(buf, start, end, fp, kind, who, cut, out)
            rem = buf[end + 1:]
    new_off -= len(rem) + sum(len(x) for x in long_)
    return new_off, who, used, eof


def _targets(now):
    """[(mtime, fp, kind)] newest first; kind False = session, True = subagent, "pi" (same globs as file_owner)."""
    cut, pats, out, seen = now - FH_KEEP_S, [], [], set()
    for root in projects_dirs(CLAUDE_PROJECTS):
        pats += [(os.path.join(root, "*", "*.jsonl"), False)] + [(p, True) for p in sub_globs(root)]
    pats.append((os.path.join(glob.escape(plat_pi.root()), "sessions", "*", "*.jsonl"), "pi"))
    for pat, kind in pats:
        for fp in glob.glob(pat):
            if fp in seen or (kind == "pi" and not plat_pi.path_ok(fp)):
                continue                       # symlink out of the pi sessions folder
            try:
                mt = os.path.getmtime(fp)
            except OSError:
                continue
            if mt >= cut:
                seen.add(fp)
                out.append((mt, fp, kind))
    out.sort(key=lambda x: -x[0])
    return out


def _append(recs):
    """Append records to their UTC day files. Raises OSError."""
    by_day = {}
    for p, r in recs:
        by_day.setdefault(_day(r[0]), []).append(json.dumps(_rec_dict(p, r), ensure_ascii=False))
    os.makedirs(FH_DIR, exist_ok=True)
    for day, lines in sorted(by_day.items()):
        with open(os.path.join(FH_DIR, "edits-%s.jsonl" % day), "a", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")


def _prune_files(now):
    oldest = _day(now - FH_FILE_DAYS * 86400)
    try:
        names = os.listdir(FH_DIR)
    except OSError:
        return
    for fn in names:
        m = _DAY_RE.match(fn)
        if m and m.group(1) < oldest:
            try:
                os.remove(os.path.join(FH_DIR, fn))
            except OSError as e:               # retried next pass
                warn_once("filehist:prune", "Old file history could not be removed ({err})",
                          vars={"err": type(e).__name__}, soft=True)


def scan_pass(now=None, budget=None):
    """One pass over transcripts written in the window: new edits to memory + day files, then offsets (R5).
    Order: records first, offsets second — a crash re-reads and the dedupe key drops the repeats."""
    now = time.time() if now is None else now
    budget = FH_TICK_BYTES if budget is None else budget
    _ensure_loaded(now)
    if not _FH_SCAN.acquire(blocking=False):
        return
    try:
        cut = now - FH_KEEP_S
        with _FH_LOCK:
            offs = dict(_FH["off"])
        new_offs, got, done = {}, [], True
        for _mt, fp, kind in _targets(now):
            try:
                st = os.stat(fp)
            except OSError:
                continue
            prev = offs.get(fp)
            off, who = 0, None
            if prev and prev["i"] == st.st_ino and prev["o"] <= st.st_size:
                off, who = prev["o"], prev["w"]   # ⚠a rewritten file (new inode, or shorter) is read again from 0
            if off >= st.st_size:
                new_offs[fp] = {"i": st.st_ino, "o": off, "w": who}
                continue
            if budget <= 0:
                done = False
                if prev:
                    new_offs[fp] = prev
                continue
            try:
                off2, who, used, eof = _read_file(fp, kind, off, who, budget, cut, got)
            except OSError:
                continue
            budget -= used
            done = done and eof
            new_offs[fp] = {"i": st.st_ino, "o": off2, "w": who}
        with _FH_LOCK:
            fresh = [(p, r) for p, r in got if _add(p, r)]
            todo = _FH["pend"] + fresh
            _FH["off"] = new_offs
            _prune_mem(now)
            _FH["partial"] = not done
        try:
            if todo:
                _append(todo)
            with _FH_LOCK:
                _FH["pend"] = []
            body = {fp: {"i": v["i"], "o": v["o"], "w": list(v["w"]) if v["w"] else None} for fp, v in new_offs.items()}
            _atomic_write(os.path.join(FH_DIR, _OFF_FILE), json.dumps(body, ensure_ascii=False).encode("utf-8"),
                          mkdir=True)
        except OSError as e:
            with _FH_LOCK:
                _FH["pend"] = todo[-FH_MAX:]   # offsets not saved: a restart re-reads these records
            warn_once("filehist:write", "File history could not be saved ({err}) — edits since then may be lost on restart",
                      vars={"err": type(e).__name__})
        _prune_files(now)
    finally:
        _FH_SCAN.release()


def filehist_loop():
    """Background thread (chat_server main): one pass every FH_TICK_S; the first waits its boot turn."""
    while True:
        try:
            with boot_queue.gate("filehist_loop"):   # ⚠first pass waits its boot turn; no-op after drain (traps/server.md)
                scan_pass()
        except Exception as e:
            warn_once("loop:filehist", "File history refresh failed ({err}) — the file history may be stale",
                      vars={"err": type(e).__name__})
        time.sleep(FH_TICK_S)


def _where(p, memo):
    """(rel, repo, proj) of an abs path; outside any repo: (abs path, "", "")."""
    d = os.path.dirname(p)
    if d not in memo:
        memo[d] = _git_root(d)
    repo = memo[d]
    if repo and p.startswith(repo.rstrip(os.sep) + os.sep):
        return os.path.relpath(p, repo).replace(os.sep, "/"), repo, _proj_name(repo)
    return p, "", ""


def _who_dict(r):
    """{sid, sid8, aid, agent, desc} of one record — the allow-list for file_detail edits."""
    _t, s, a, g, d = r[:5]
    # ⚠Masked again on read: records stored before the write-side mask keep the raw model-written description.
    return {"sid": s, "sid8": _sid8(s), "aid": a, "agent": "" if a == FO_MAIN else g, "desc": "" if a == FO_MAIN else redact(d)}


def edits_after(fp_real, since, now=None, limit=5):
    """([{sid8, main, agent, desc, model, t}] newest first, one per (sid, aid), ≤ limit; partial) — edits of one file
    after `since` (None = unknown: the 7-day window only). Keys match by basename, then realpath (symlinked roots)."""
    now = time.time() if now is None else now
    _ensure_loaded(now)
    cut, base = now - FH_KEEP_S, os.path.basename(fp_real)
    with _FH_LOCK:
        cand = [(p, list(lst)) for p, lst in _FH["by_p"].items() if os.path.basename(p) == base]
        partial = _FH["partial"]
    best = {}
    for p, lst in cand:
        if p != fp_real and os.path.realpath(p) != fp_real:   # realpath outside the lock: it touches the disk
            continue
        for r in lst:
            if r[0] >= cut and (since is None or r[0] > since) and r[0] > best.get((r[1], r[2]), (0,))[0]:
                best[(r[1], r[2])] = r
    out = []
    for r in sorted(best.values(), key=lambda r: -r[0])[:limit]:
        w = _who_dict(r)
        out.append({"sid8": w["sid8"], "main": r[2] == FO_MAIN, "agent": w["agent"], "desc": w["desc"], "model": r[5], "t": r[0]})
    return out, partial


def sid_files(sid, now=None):
    """({abs path: newest edit t}, partial, oldest edit t | 0) of one session (main + its subagents) in the 7-day window."""
    now = time.time() if now is None else now
    _ensure_loaded(now)
    cut, out, first = now - FH_KEEP_S, {}, 0
    if not isinstance(sid, str) or not sid:
        return out, _FH["partial"], first
    with _FH_LOCK:
        for p, lst in _FH["by_p"].items():
            for r in lst:
                if r[1] == sid and r[0] >= cut:
                    if r[0] > out.get(p, 0):
                        out[p] = r[0]
                    if not first or r[0] < first:
                        first = r[0]
        partial = _FH["partial"]
    return out, partial, first


def sids_files(now=None):
    """({sid: {abs path: newest edit t}}, partial, {sid: oldest edit t}) — sid_files for every session in the 7-day
    window in one pass (the Overview «Changes» index and project list)."""
    now = time.time() if now is None else now
    _ensure_loaded(now)
    cut, out, first = now - FH_KEEP_S, {}, {}
    with _FH_LOCK:
        for p, lst in _FH["by_p"].items():
            for r in lst:
                s = r[1]
                if not s or r[0] < cut:
                    continue
                m = out.setdefault(s, {})
                if r[0] > m.get(p, 0):
                    m[p] = r[0]
                if s not in first or r[0] < first[s]:
                    first[s] = r[0]
        partial = _FH["partial"]
    return out, partial, first


def sids_times(keep, now=None):
    """{abs path: [(edit t, sid)]}: every edit in the 7-day window of the paths `keep` accepts (⚠called under the lock)."""
    now = time.time() if now is None else now
    _ensure_loaded(now)
    cut = now - FH_KEEP_S
    with _FH_LOCK:
        got = {p: [(r[0], r[1]) for r in lst if r[0] >= cut] for p, lst in _FH["by_p"].items() if keep(p)}
    return {p: ts for p, ts in got.items() if ts}


def recorded_roots(now=None):
    """Git roots (raw and realpath) of every path with an edit record in the 7-day window — the one rule for which
    repos an ended session's diff may open (session_changes and git_view.git_diff both read it)."""
    now = time.time() if now is None else now
    _ensure_loaded(now)
    cut = now - FH_KEEP_S
    with _FH_LOCK:
        paths = [p for p, lst in _FH["by_p"].items() if any(r[0] >= cut for r in lst)]
    memo, out = {}, set()
    for p in paths:
        d = os.path.dirname(p)
        if d not in memo:
            # ⚠Same bound as the sessions' `repos` allow-list (no `/`, no HOME itself, home-parent pattern).
            memo[d] = write_repos._root_of(p)
        repo = memo[d]
        if repo and p.startswith(repo.rstrip(os.sep) + os.sep):   # same root rule as _where, without _proj_name
            out.add(repo)
            out.add(os.path.realpath(repo))
    return out


git_view.set_recorded_source(recorded_roots)


def files_list(now=None):
    """(200, {ok, partial, files: [{p, rel, repo, proj, t, n}] newest first, cut?, by_sid: {sid: distinct files},
    last_sid: {sid: newest edit t}}) — last 7 days.
    ⚠by_sid and last_sid count every in-window record before the FH_LIST_MAX cut (a cut must not lower a session's count)."""
    now = time.time() if now is None else now
    _ensure_loaded(now)
    cut = now - FH_KEEP_S
    by_sid, last_sid = {}, {}
    with _FH_LOCK:
        rows = []
        for p, lst in _FH["by_p"].items():
            win = [r for r in lst if r[0] >= cut]
            if win:
                rows.append((max(r[0] for r in win), len(win), p))
                for sid in {r[1] for r in win if r[1]}:
                    by_sid[sid] = by_sid.get(sid, 0) + 1
                for r in win:
                    if r[1] and r[0] > last_sid.get(r[1], 0):
                        last_sid[r[1]] = r[0]
        partial = _FH["partial"]
    rows.sort(key=lambda x: (-x[0], x[2]))
    out = {"ok": True, "partial": partial, "files": [], "by_sid": by_sid, "last_sid": last_sid}
    if len(rows) > FH_LIST_MAX:
        out["cut"] = len(rows) - FH_LIST_MAX
        rows = rows[:FH_LIST_MAX]
    memo = {}
    for t, n, p in rows:
        rel, repo, proj = _where(p, memo)
        out["files"].append({"p": p, "rel": rel, "repo": repo, "proj": proj, "t": t, "n": n})
    return 200, out


def _commits(root, rel, cut, now):
    """[{h, t, s}] of commits (any branch) since `cut` that touched rel, newest first; None = unknown (timeout,
    busy git slot, git error, refused path) — never an empty list for a failure."""
    if not root or not rel or rel.startswith(":") or "\0" in rel or os.path.isabs(rel):
        return None
    k = (root, rel)
    with _FH_LOCK:
        hit = _FH_GIT.get(k)
    if hit and now - hit[0] < FH_GIT_TTL:
        return hit[1]
    try:
        # ⚠`:(literal)` keeps glob/magic characters in a file name from widening the pathspec.
        r = _git_run(root, ["log", "--exclude=refs/stash", "--all", "--since=@%d" % int(cut), "-n", str(FH_GIT_N),
                            "--format=%h%x1f%ct%x1f%s", "--", ":(literal)" + rel], FH_GIT_TIMEOUT, wait=0)
    except (subprocess.TimeoutExpired, OSError):
        return None
    if r.returncode != 0:
        return None
    out = []
    for ln in (r.stdout or "").splitlines():
        x = ln.split("\x1f")
        if len(x) != 3 or not x[1].isdigit():
            continue
        out.append({"h": x[0][:12], "t": int(x[1]), "s": x[2][:FH_SUBJ_MAX]})
    with _FH_LOCK:
        _FH_GIT.pop(k, None)
        while len(_FH_GIT) >= FH_GIT_MAX:
            _FH_GIT.pop(next(iter(_FH_GIT)))
        _FH_GIT[k] = (now, out)
    return out


def file_detail(path, now=None):
    """(code, {ok, partial, path, rel, repo, edits: [{t, sid, sid8, proj, aid, agent, desc, model}] newest first,
    commits: [{h, t, s}] | None, cut?}). ⚠`path` must be an exact store key (normpath compare) — nothing else
    ever reaches the filesystem or git."""
    now = time.time() if now is None else now
    if not isinstance(path, str) or not path or "\0" in path or len(path) > FH_PATH_MAX:
        return 400, {"ok": False, "err": "path required"}
    _ensure_loaded(now)
    cut, key = now - FH_KEEP_S, os.path.normpath(path)
    with _FH_LOCK:
        lst = [r for r in _FH["by_p"].get(key) or () if r[0] >= cut]
        partial = _FH["partial"]
    if not lst:
        return 404, {"ok": False, "err": "not in file history"}
    lst.sort(key=lambda r: -r[0])
    rel, repo, proj = _where(key, {})
    out = {"ok": True, "partial": partial, "path": key, "rel": rel, "repo": repo, "edits": [], "commits": None}
    if len(lst) > FH_EDITS_MAX:
        out["cut"] = len(lst) - FH_EDITS_MAX
        lst = lst[:FH_EDITS_MAX]
    for r in lst:
        e = {"t": r[0], "proj": _proj_name(r[6]) if r[6] else proj, "model": r[5]}
        e.update(_who_dict(r))
        out["edits"].append(e)
    out["commits"] = _commits(repo, rel, cut, now) if repo else None
    return 200, out
