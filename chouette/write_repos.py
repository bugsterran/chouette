"""Git roots a session WROTE in (row `wrepos`): edit tools, shell write forms and script writes, main transcript + subagents.
Only root strings leave this module — never a command, a path inside a repo or a tool input (AGENTS.md rule 1)."""
import glob
import json
import os
import re
import threading
import time
from chouette.warn import warn_once
from chouette.memo import BoundedMemo, Refresher
from chouette import gitinfo   # module access: tests patch `gitinfo._git_root` / `_HOME` / `_GITROOT`
from chouette.write_shell import _GitW, _Implicit, tool_write_targets, write_targets  # noqa: F401 (re-exported)

WR_KEEP_S = 86400          # subagent files older than this are not scanned
WR_SUB_TTL_S = 10          # the subagent file list is re-globbed at most this often
WR_MAX = 16                # roots kept per session (most recent first)
WR_FILE_MAX = 512          # per-file scan cache entries
WR_INLINE_MAX = 262144     # unscanned bytes read inline; more goes to the background scan
WR_PACE_N, WR_PACE_S = 32, 0.004   # background cold scan sleeps this long every N tool lines
_now = time.time           # patched by tests (never the real clock there)
_sleep = time.sleep
_WR_FILE = BoundedMemo(WR_FILE_MAX)   # file -> (mtime, offset, [roots], [explicit roots]) — incremental like gitinfo.session_repos
_WR_SUBS = BoundedMemo(WR_FILE_MAX)   # transcript -> (glob time, ((sub path, mtime), ...))
_WR_OUT = BoundedMemo(WR_FILE_MAX)    # transcript -> ((mtime, glob time, cwd), [roots], [explicit roots])
_WR_RP = BoundedMemo(WR_FILE_MAX)     # root -> realpath, stamped with a 60 s bucket (merge_written runs per row per poll)
_WR_IGN = BoundedMemo(4096)           # (root, target) -> git-ignored there (a missed check is not stored)
_WR_DIR = BoundedMemo(WR_FILE_MAX)    # root -> still a directory, stamped with a 60 s bucket (card_repos runs per row per poll)
WR_GIT_TIMEOUT = 3                    # check-ignore timeout and git slot wait (s)
WR_IGN_MAX = 256                      # paths per check-ignore call (argv length)
_WR_PENDING = {}                      # transcript -> (files, cwd) waiting for the background cold scan
_WR_LOCK = threading.Lock()
_WR_HOLD = threading.Event()          # set while the first sessions() build runs: queue scans, start none
_WR_BG = Refresher()                  # one "scan" run at a time; tests set `_WR_BG.spawn = memo.run_inline`

_LINE_RE = re.compile(rb'"(?:tool_use|toolCall)"[\s\S]*?"name":\s*"(?:Bash|Edit|Write|MultiEdit|NotebookEdit|bash|edit|write)"'
                      rb'|"toolName":\s*"subagent"')


def _root_of(p):
    d = p if os.path.isdir(p) else os.path.dirname(p)
    r = gitinfo._git_root(d)
    if not r or os.path.dirname(r) == r:
        return ""
    home = gitinfo._HOME
    if home and os.path.normpath(r) == os.path.normpath(home):
        return ""
    # ⚠`repos` is the diff/work-log allow-list: keep the same home-parent bound session_repos' `_PATH_RE` applies.
    return r if gitinfo._PATH_RE.match(r + "/") else ""


def _ignored(root, paths):
    """Subset of `paths` (absolute, under root) git ignores there: one `git check-ignore` per call, memoised per path.
    ⚠A failed or timed-out check ignores nothing (the write still links, as before the check existed)."""
    out, ask = set(), {}
    for p in paths:
        hit = _WR_IGN.get((root, p))
        if hit is not None:
            if hit:
                out.add(p)
            continue
        rel = os.path.relpath(p, root).replace(os.sep, "/")   # ⚠git prints '/' on Windows: a '\' key never matched its output line
        if rel != "." and not rel.startswith(".."):
            ask[rel + ("/" if os.path.isdir(p) else "")] = p   # a directory matches `dir/` patterns only with the slash
    if not ask:
        return out
    try:
        cp = gitinfo._git_run(root, ["check-ignore", "--"] + list(ask)[:WR_IGN_MAX], WR_GIT_TIMEOUT, wait=WR_GIT_TIMEOUT)
    except Exception:                    # timeout, missing git, no free slot: the targets count
        return out
    if cp.returncode not in (0, 1):
        return out                       # 128 = fatal (not a repo, bad path): unknown, not ignored
    # ⚠-z needs --stdin, which _git_run cannot feed: lines, so a C-quoted odd name never matches and stays a target
    hits = {ask[x] for x in cp.stdout.split("\n") if x in ask}
    for p in list(ask.values())[:WR_IGN_MAX]:   # paths past the cap were not asked: not stored, they count
        _WR_IGN.put((root, p), p in hits)
    return out | hits


def _line_targets(raw, row_cwd):
    try:
        obj = json.loads(raw)
    except (ValueError, RecursionError):
        return []
    if not isinstance(obj, dict):
        return []
    lc = obj.get("cwd")
    cwd = lc if isinstance(lc, str) and os.path.isabs(lc) else row_cwd
    m = obj.get("message") if isinstance(obj.get("message"), dict) else {}
    out = [gitinfo.pi_abs_path(p, cwd) for _a, _g, p in gitinfo.pi_child_edits(m)]
    c = m.get("content")
    for blk in c if isinstance(c, list) else ():
        if not isinstance(blk, dict):
            continue
        if blk.get("type") == "tool_use":
            out += tool_write_targets(blk.get("name"), blk.get("input"), cwd)
        elif blk.get("type") == "toolCall":
            out += tool_write_targets(blk.get("name"), blk.get("arguments"), cwd)
    return [p for p in out if p]


def _link(roots, r):
    if r in roots:
        roots.remove(r)
    roots.insert(0, r)                   # most recently written first


def _scan_file(fp, mt, cwd, pace=False):
    """Roots written by one transcript file, most recent first; only appended complete lines are read again."""
    return _scan_both(fp, mt, cwd, pace)[0]


def _scan_both(fp, mt, cwd, pace=False):
    """(roots written, roots with an explicit non-ignored target) of one transcript file, most recent first."""
    # ⚠The second list drops `_Implicit` (cwd fallback of a literal-less script): it feeds the Overview
    #   card's «wrote» chip, where a script writing git-ignored data in the cwd's repo must not count.
    # ⚠A git write verb (`_GitW`) is explicit and skips the ignore check: it writes the repo, whatever the cwd.
    hit = _WR_FILE.get(fp)
    if hit is not None and hit[0] == mt:
        return hit[2], (hit[3] if len(hit) > 3 else [])
    offset, roots = (hit[1], list(hit[2])) if hit is not None else (0, [])
    eroots = list(hit[3]) if hit is not None and len(hit) > 3 else []
    n, pend, epend = 0, {}, {}
    try:
        with open(fp, "rb") as f:
            if os.fstat(f.fileno()).st_size < offset:
                offset, roots, eroots = 0, [], []   # rewritten file: read it again from the start
            f.seek(offset)
            for raw in f:
                if not raw.endswith(b"\n"):
                    break                # partial last line: re-read it next scan
                offset += len(raw)
                if not _LINE_RE.search(raw):
                    continue             # cheap filter: no write tool on this line (Read, Grep, text, results)
                n += 1
                if pace and not n % WR_PACE_N:
                    _sleep(WR_PACE_S)    # background scan: hand the GIL back to the poll build
                for p in _line_targets(raw, cwd):
                    r = _root_of(p)
                    if r and isinstance(p, _GitW):
                        _link(roots, r)
                        _link(eroots, r)
                        continue
                    imp = isinstance(p, _Implicit)
                    if r and not imp:
                        if r in eroots:
                            _link(eroots, r)
                        else:
                            epend.setdefault(r, []).append(p)
                    if r and r not in roots and not imp:
                        pend.setdefault(r, []).append(p)   # explicit target of an unlinked root: ignore-check first
                    elif r:
                        _link(roots, r)
    except OSError as e:                 # vanished mid-scan: keep the roots found so far
        warn_once("wrepos-io", "Could not list the session's repos ({err})",
                  vars={"err": type(e).__name__}, soft=True)
    for r, ps in pend.items():           # one check-ignore per root per scan batch
        if r not in roots and set(ps) - _ignored(r, ps):
            _link(roots, r)
    for r, ps in epend.items():          # _WR_IGN memo: paths pend already asked cost no second git call
        if set(ps) - _ignored(r, ps):
            _link(eroots, r)
    del roots[32:]
    del eroots[32:]
    _WR_FILE.put(fp, (mt, offset, roots, eroots))
    return roots, eroots


def _subs(fp, now):
    """((sub path, mtime), ...) of this transcript's recent subagent and workflow agent files, re-globbed every WR_SUB_TTL_S."""
    hit = _WR_SUBS.get(fp)
    if hit is not None and now - hit[0] < WR_SUB_TTL_S:
        return hit
    base = fp[:-6] if fp.endswith(".jsonl") else fp
    found = []
    for pat in (os.path.join(base, "subagents", "*.jsonl"),
                os.path.join(base, "subagents", "workflows", "*", "agent-*.jsonl")):
        for p in glob.glob(pat):
            try:
                m = os.path.getmtime(p)
            except OSError:
                continue
            if m >= now - WR_KEEP_S:
                found.append((p, m))
    found.sort(key=lambda x: -x[1])
    return _WR_SUBS.put(fp, (now, tuple(found)))


def _realpath(r):
    stamp = int(_now() // 60)
    v = _WR_RP.get(r, stamp=stamp)
    return v if v is not None else _WR_RP.put(r, os.path.realpath(r), stamp=stamp)


def _isdir(r):
    stamp = int(_now() // 60)
    v = _WR_DIR.get(r, stamp=stamp)
    return v if v is not None else _WR_DIR.put(r, os.path.isdir(r), stamp=stamp)


def _drain():
    """Background cold scans, one at a time (one thread for every pending session keeps the poll build's CPU share)."""
    while True:
        with _WR_LOCK:
            if not _WR_PENDING:
                return
            fp, (files, cwd) = _WR_PENDING.popitem()
        try:
            for p, m in files:
                _scan_file(p, m, cwd, pace=True)
        except Exception as e:
            warn_once("wrepos-bg", "Could not list the session's repos ({err})", vars={"err": type(e).__name__}, soft=True)


def hold():
    """Queue cold scans without starting them. ★2026-12-22: the scan shared the GIL with the first sessions() build (first state 4.2 -> 2.8 s without it)."""
    _WR_HOLD.set()


def release():
    """End of `hold`: start what was queued. ⚠Clear before reading the queue, or a scan queued in between never starts."""
    _WR_HOLD.clear()
    with _WR_LOCK:
        pend = bool(_WR_PENDING)
    if pend:
        _WR_BG.kick("scan", _drain)


def session_wrepos(fp, mt, cwd):
    """Git roots this session (main transcript + its subagents) wrote in, most recent first, ≤ WR_MAX.
    None = unknown: files never scanned above WR_INLINE_MAX in total are read off-thread first (no `wrepos` until then)."""
    # ★A cold inline scan made the first sessions() build 1.7 s -> 3.5 s (live set, 11 sessions, 144 files, 6.3k Bash commands).
    got = _written(fp, mt, cwd)
    return got[0] if got is not None else None


def session_ewrepos(fp, mt, cwd):
    """Roots with an explicit, non-ignored write target (no `_Implicit`), same scan and cache as `session_wrepos`; None = unknown."""
    got = _written(fp, mt, cwd)
    return got[1] if got is not None else None


def _dedupe(rs):
    out, seen = [], set()
    for r in rs:
        k = _realpath(r)
        if k not in seen:
            seen.add(k)
            out.append(r)
    return out[:WR_MAX]


def _written(fp, mt, cwd):
    """(wrepos, explicit wrepos) of a session, or None while unknown; memoised in `_WR_OUT`."""
    cwd = cwd if isinstance(cwd, str) and os.path.isabs(cwd) else ""
    try:
        now = _now()
        gt, subs = _subs(fp, now)
        key = (mt, gt, cwd)
        hit = _WR_OUT.get(fp)
        if hit is not None and hit[0] == key and len(hit) > 2:
            return hit[1], hit[2]
        files = ((fp, mt),) + subs
        # a file gone between isfile and getsize raises into the except below: unknown this poll, retried next
        if sum(os.path.getsize(p) for p, _m in files if _WR_FILE.get(p) is None and os.path.isfile(p)) > WR_INLINE_MAX:
            with _WR_LOCK:
                _WR_PENDING[fp] = (files, cwd)
            if not _WR_HOLD.is_set():
                _WR_BG.kick("scan", _drain)
            if any(_WR_FILE.get(p) is None for p, _m in files):   # ⚠re-read: an inline spawn (tests) has filled it
                return None
        allr, alle = [], []
        for p, m in files:
            r, e = _scan_both(p, m, cwd)   # appended lines only
            allr += r
            alle += e
        out, eout = _dedupe(allr), _dedupe(alle)
        _WR_OUT.put(fp, (key, out, eout))
        return out, eout
    except Exception as e:
        warn_once("wrepos", "Could not list the session's repos ({err})", vars={"err": type(e).__name__}, soft=True)
        return None


def merge_written(repos, wr):
    """(repos with unseen written roots appended, wrepos as the repos strings). ⚠Never mutates `repos` (a cached list)."""
    if not wr:
        return repos, wr                 # [] = wrote nothing · None = unknown (the row then omits `wrepos`)
    out = list(repos or [])
    idx = {}
    for r in out:
        idx.setdefault(_realpath(r), r)
    w = []
    for r in wr:
        k = _realpath(r)
        s = idx.get(k)
        if s is None:
            out.append(r)
            idx[k] = s = r
        if s not in w:
            w.append(s)
    return out, w


def card_repos(repos, fp, mt, cwd):
    """Row `crepos` (Overview card only): [[root, "w"|"t"]] in `repos` order, each root a `repos` string; None = unknown.
    "w" = an explicit non-ignored write (main + subagents) · "t" = a Read/Edit/Write/MultiEdit/NotebookEdit (pi edit/write) path."""
    # ⚠Not `repos`/`wrepos`: those take any path a Bash command mentions and a script's cwd fallback (the diff allow-list needs them).
    try:
        ew, tt = session_ewrepos(fp, mt, cwd), gitinfo.session_touched(fp, mt, cwd)
        if ew is None or tt is None:
            return None
        wk, tk = {_realpath(r) for r in ew}, {_realpath(r) for r in tt}
        out, seen = [], set()
        for r in repos or ():
            k = _realpath(r) if isinstance(r, str) and r else None
            if k is None or k in seen:
                continue
            seen.add(k)
            # ⚠A removed root (a subagent worktree deleted after its run) has no `.git` for repoMain and no diff: leave it out
            if (k in wk or k in tk) and _isdir(r):
                out.append([r, "w" if k in wk else "t"])
        return out
    except Exception as e:
        warn_once("crepos", "Could not list the session's repos ({err})", vars={"err": type(e).__name__}, soft=True)
        return None


def row_wrepos(repos, fp, cwd):
    """{"repos", "wrepos", "crepos"?} for an external row with a session file; {} when the file is unreadable (unknown, not none)."""
    try:
        mt = os.path.getmtime(fp) if isinstance(fp, str) and fp else None
    except OSError:
        mt = None
    if mt is None:
        return {}
    r, w = merge_written(repos, session_wrepos(fp, mt, cwd))
    if w is None:
        return {}
    c = card_repos(r, fp, mt, cwd)
    return dict({"repos": r, "wrepos": w}, **({"crepos": c} if c is not None else {}))
