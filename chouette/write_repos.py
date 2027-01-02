"""Git roots a session WROTE in (row `wrepos`): edit tools, shell write forms and script writes, main transcript + subagents.
Only root strings leave this module for a row — never a command, a path inside a repo or a tool input (AGENTS.md rule 1).
⚠`session_writes` hands {file path: write time} of Bash commands, and {git root: newest time} of writes they do not name, to
sess_verdict only, which replies with counts: in memory, never on disk, in state(), a log or an error text.
⚠`diff_changes` hands the paths and times of a result's `bashEditDiff` to file_bash, which keeps them in memory only.
⚠`session_tests` does the same for test files: of a result's `bashEditDiff` only file paths and the line time are kept, the changed
text is dropped with the parsed line."""
import glob
import json
import os
import re
import threading
import time
from chouette.warn import warn_once
from chouette.memo import BoundedMemo, Refresher
from chouette import gitinfo   # module access: tests patch `gitinfo._git_root` / `_HOME` / `_GITROOT`
from chouette.transcript import _line_ts
from chouette.write_shell import _Gone, _GitW, _Implicit, _Into, _NoFile, _folder, _split_heredocs, tool_write_targets, write_targets  # noqa: F401 (re-exported)

WR_KEEP_S = 86400          # subagent files older than this are not scanned
WR_FW_KEEP_S = 7 * 86400   # `session_writes` window (= file_hist.FH_KEEP_S)
WR_FW_MAX = 1000           # file writes kept per transcript file, the newest
WR_TD_MAX = 1000           # `session_tests` records kept per transcript file, the newest
WR_PEND_MAX = 64           # Bash calls per file that wait for a result with a diff
WR_PATH_MAX = 4096         # a longer path in a diff is not a path
WR_SUB_TTL_S = 10          # the subagent file list is re-globbed at most this often
WR_MAX = 16                # roots kept per session (most recent first)
WR_REAL_MAX = 32           # real roots kept per transcript file and per row (most recent first)
WR_FILE_MAX = 512          # per-file scan cache entries
WR_INLINE_MAX = 262144     # unscanned bytes read inline; more goes to the background scan
WR_PACE_N, WR_PACE_S = 32, 0.004   # background cold scan sleeps this long every N tool lines
_now = time.time           # patched by tests (never the real clock there)
_sleep = time.sleep
# file -> (mtime, offset, [roots], [explicit roots], {file: Bash write time}, read without error, {root: newest unnamed write},
#          ([`session_tests` record], {tool id: (command time, unnamed write, moves the tree)}), [real roots]) — incremental like gitinfo.session_repos
_WR_FILE = BoundedMemo(WR_FILE_MAX)
_WR_OLD = BoundedMemo(4096)           # same for subagent files past WR_KEEP_S (`session_writes` only); ⚠in _WR_FILE they would push out live ones
# transcript -> (glob time, ((sub path, mtime), ...) up to WR_KEEP_S old, the same for older ones up to WR_FW_KEEP_S)
_WR_SUBS = BoundedMemo(WR_FILE_MAX)
_WR_OUT = BoundedMemo(WR_FILE_MAX)    # transcript -> ((mtime, glob time, cwd), [roots], [explicit roots], [real roots])
_WR_RP = BoundedMemo(WR_FILE_MAX)     # root -> realpath, stamped with a 60 s bucket (merge_written runs per row per poll)
_WR_IGN = BoundedMemo(4096)           # (root, target) -> git-ignored there (a missed check is not stored)
_WR_DIR = BoundedMemo(WR_FILE_MAX)    # root -> still a directory, stamped with a 60 s bucket (card_repos runs per row per poll)
WR_GIT_TIMEOUT = 3                    # check-ignore timeout and git slot wait (s)
WR_IGN_MAX = 256                      # paths per check-ignore call (argv length)
_WR_PENDING = {}                      # transcript (or (transcript, "old")) -> (files, cwd, old) waiting for the background cold scan
_WR_LOCK = threading.Lock()
_WR_HOLD = threading.Event()          # set while the first sessions() build runs: queue scans, start none
_WR_BG = Refresher()                  # one "scan" run at a time; tests set `_WR_BG.spawn = memo.run_inline`

_LINE_RE = re.compile(rb'"(?:tool_use|toolCall)"[\s\S]*?"name":\s*"(?:Bash|Edit|Write|MultiEdit|NotebookEdit|bash|edit|write)"'
                      rb'|"toolName":\s*"subagent"')
_DIFF = b'"bashEditDiff"'   # ⚠text that mentions it does not match: its quotes are escaped inside a JSON string
_TEST_RE = re.compile(r"(?i:test|spec|fixture|mock)|IT\.[^/\\.]+\Z")
_VAL = r"""(?:"[^"]*"|'[^']*'|[^\s"']\S*)"""
# ⚠Each option can match in one way only: an ambiguous one makes `git -C -C -C ...` exponential inside the poll build.
_MOVE_RE = re.compile(r"\bgit\s+(?:(?:-[Cc]|--(?:git-dir|work-tree|namespace))\s+" + _VAL + r"\s+"
                      r"|-(?![Cc]\s|-(?:git-dir|work-tree|namespace)\s)\S*\s+)*"
                      r"(?:checkout|switch|stash|restore|reset|merge|rebase|pull|cherry-pick|revert|am|clean|bisect)(?![\w-])"
                      r"|\bgh\s[^\n;|&]{0,80}?\bpr\s+(?:checkout|co|merge)(?![\w-])")   # ⚠{0,80}: unbounded took 1.2 s on 30 KB
_SH_RE = re.compile(r"\b(?:ba|z)?sh\b")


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


def _real_root(p, memo):
    """Git root of the folder a write to `p` really lands in, "" when none; `memo` (one per scan) = one realpath per distinct path."""
    gone = isinstance(p, _Gone)          # ⚠rm and mv act on a link itself: resolve only its folder
    k = (gone, str(p))
    if k not in memo:
        q = str(p) if os.path.isabs(p) and "\0" not in p else ""   # ⚠realpath("") is the server's cwd
        try:
            q = q and (os.path.join(os.path.realpath(os.path.dirname(q)), os.path.basename(q)) if gone else os.path.realpath(q))
        except OSError as e:             # the path as typed counts
            warn_once("lrepos", "Could not list the session's repos ({err})", vars={"err": type(e).__name__}, soft=True)
        memo[k] = gitinfo._git_root(q if os.path.isdir(q) else os.path.dirname(q))
    return memo[k]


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


_GLOB_RE = re.compile(r"[*?\[{]")


def maybe_test(p):
    """Wide filter: True for every path sess_verdict may take as a test file, and for others."""
    return bool(_TEST_RE.search(p))


def _td_add(recs, t0, t1, p, sure):
    """Add a `session_tests` record. ⚠Past WR_TD_MAX the two oldest become one unnamed marker: a dropped change stays «or more»."""
    recs.append((t0, t1, p, sure))
    if len(recs) > WR_TD_MAX:
        recs[:2] = [(0.0, max(recs[0][1], recs[1][1]), "", False)]


def _moves(cmd):
    """True when a command runs a git or gh verb that swaps files of the work tree: its diff also lists what other commits changed."""
    if not isinstance(cmd, str) or not _MOVE_RE.search(cmd):
        return False
    head, bodies = _split_heredocs(cmd)      # a test file written by a heredoc may only mention such a command
    return bool(_MOVE_RE.search(head) or bodies and _SH_RE.search(head))


def _wait(td, blk, t, blind):
    """Keep a Bash call until its result line; one without a diff there leaves an unnamed record when it wrote unnamed files."""
    recs, pend = td
    inp, k = blk.get("input"), blk.get("id")
    gone = [pend.pop(k, None)] if isinstance(k, str) else [(t, blind, False)]
    if isinstance(k, str):
        pend[k] = (t, blind, _moves(inp.get("command") if isinstance(inp, dict) else None))
    while len(pend) > WR_PEND_MAX:
        gone.append(pend.pop(next(iter(pend))))
    for x in gone:
        if x and x[1]:
            _td_add(recs, x[0], x[0], "", False)


def diff_changes(obj, m, pend):
    """(tool id, command time or 0, result time, [abs path], sure, all files named) of a Bash result's `bashEditDiff`, or None.
    `pend` = the waiting calls (`_wait`). ⚠Reads paths and flags only, never the changed text."""
    res = obj.get("toolUseResult")
    d = res.get("bashEditDiff") if isinstance(res, dict) else None
    if d is None or obj.get("forkedFrom"):
        return None
    c = m.get("content")
    ids = [b.get("tool_use_id") for b in c if isinstance(b, dict) and b.get("type") == "tool_result"] if isinstance(c, list) else []
    calls = [pend.pop(k, None) for k in ids if isinstance(k, str)]
    t0, _blind, moves = calls[0] if len(calls) == 1 and calls[0] else (0.0, False, False)   # 0 = not known when it began
    t1 = max(t0, _line_ts(obj, 0))
    d = d if isinstance(d, dict) and ("files" in d or "changedFiles" in d) else {"unavailable": True}   # another client's shape
    files, changed, more = (d.get(k) or z for k, z in (("files", []), ("changedFiles", []), ("moreFiles", 0)))
    more = len(more) if isinstance(more, list) else more
    whole = isinstance(files, list) and isinstance(changed, list) and type(more) is int and not d.get("unavailable")
    names = [x.get("filePath") if isinstance(x, dict) else None for x in files] if isinstance(files, list) else []
    names += changed if isinstance(changed, list) else []
    paths = {os.path.normpath(p) for p in names if isinstance(p, str) and os.path.isabs(p) and len(p) <= WR_PATH_MAX and "\0" not in p}
    sure = bool(t0 and not moves and not d.get("shared") and not d.get("unavailable"))
    # ⚠`changedFiles` is capped: shorter than the shown and the remaining files = some are not named
    whole = whole and len(changed) >= len(files) + more and all(isinstance(p, str) and os.path.normpath(p) in paths for p in names)
    return next((k for k in ids if isinstance(k, str)), ""), t0, t1, sorted(paths), sure, whole


def _diff(obj, m, td):
    """Records of the test files a Bash result's `bashEditDiff` lists."""
    got = diff_changes(obj, m, td[1])
    if got is None:
        return
    _k, t0, t1, paths, sure, whole = got
    for p in paths:
        if maybe_test(p):
            _td_add(td[0], t0, t1, p, sure)
    if not whole:
        _td_add(td[0], t0, t1, "", False)


def edit_clash(sid, t0, t1, edits):
    """True when another session's edit tool wrote the file of `edits` [(time, sid)] in the same second as a Bash command
    t0..t1 of `sid`: its diff may show that edit. The one rule for the verdict, «Changes» and file history."""
    return any(s != sid and t0 - 1 <= t <= t1 + 1 for t, s in edits)


def _note(fw, un, got, blind, t, recs):
    """Record what one Bash call at time `t` changed: fw[path] = t (written, removed or moved away) and, for a write whose files
    are not known (a glob, a folder copy, `blind`), un[git root] = t. ⚠Only a root and a time: "" = any repo. `recs` takes every
    write of a test file, not only the newest."""
    got = got + [d for d in blind if isinstance(d, _Into)]
    blind = [(d, t) for d in blind if not isinstance(d, _Into)]
    for p in got:
        if isinstance(p, (_Implicit, _GitW)) or type(p) is _NoFile:
            continue
        ps = [str(p)]
        if isinstance(p, _Into) and os.path.isdir(p):
            ps = [x for x in (os.path.join(p, n) for n in p.names) if os.path.isfile(x)]
            if len(ps) < len(p.names):
                blind.append((str(p), t))
        elif isinstance(p, _Into) and not os.path.isfile(p) and not os.path.splitext(p)[1]:
            blind.append((str(p), t))    # gone since: a name without an extension may have been a folder
            continue
        for x in ps:
            if _GLOB_RE.search(x) and not os.path.lexists(x):
                blind.append((_folder(x, ""), t))
                continue
            fw.pop(x, None)
            fw[x] = t
            if maybe_test(x):            # ⚠a removed name without an extension may have been a folder: how many files is not known
                _td_add(recs, t, t, x, not isinstance(p, _Gone) or bool(os.path.splitext(x)[1]))
            if len(fw) > WR_FW_MAX:
                old = next(iter(fw))
                blind.append((os.path.dirname(old), fw.pop(old)))
    for d, at in blind:
        r = gitinfo._git_root(d) if d else ""
        if r or not d or isinstance(d, _Implicit):   # a script or stdin names files anywhere; elsewhere no root = not in a repo
            un[r] = max(at, un.get(r, 0))


def _line_targets(raw, row_cwd, fw=None, un=None, td=None, more=None):
    """Targets of one transcript line; the file writes of its Bash calls go into `fw`, those it cannot name into `un`, changes
    of test files into `td`, places it writes that are no target (`tool_write_targets` blind) into `more`."""
    try:
        obj = json.loads(raw)
    except (ValueError, RecursionError):
        return []
    if not isinstance(obj, dict):
        return []
    lc = obj.get("cwd")
    cwd = lc if isinstance(lc, str) and os.path.isabs(lc) else row_cwd
    m = obj.get("message") if isinstance(obj.get("message"), dict) else {}
    if td is not None and "toolUseResult" in obj:
        _diff(obj, m, td)
    out = [gitinfo.pi_abs_path(p, cwd) for _a, _g, p in gitinfo.pi_child_edits(m)]
    c = m.get("content")
    for blk in c if isinstance(c, list) else ():
        if not isinstance(blk, dict):
            continue
        if blk.get("type") == "tool_use":
            blind = None if fw is None else []
            got = tool_write_targets(blk.get("name"), blk.get("input"), cwd, blind)
            out += got
            if more is not None:
                more += blind or ()
            # ⚠A line without `usage` repeats an old call; one with `forkedFrom` is the parent session's.
            if fw is not None and blk.get("name") == "Bash" and isinstance(m.get("usage"), dict) and not obj.get("forkedFrom"):
                t, mine = _line_ts(obj, 0), {}
                if t:
                    _note(fw, mine, got, blind, t, td[0])
                    _wait(td, blk, t, t in mine.values())
                    for r, at in mine.items():
                        un[r] = max(at, un.get(r, 0))
        elif blk.get("type") == "toolCall":
            out += tool_write_targets(blk.get("name"), blk.get("arguments"), cwd, more)
    return [p for p in out if p]


def _link(roots, r):
    if r in roots:
        roots.remove(r)
    roots.insert(0, r)                   # most recently written first


def _scan_file(fp, mt, cwd, pace=False):
    """Roots written by one transcript file, most recent first; only appended complete lines are read again."""
    return _scan(fp, mt, cwd, pace)[2]


def _scan(fp, mt, cwd, pace=False, old=False):
    """`_WR_FILE` entry of one transcript file; `old` = into `_WR_OLD`, file writes only (no roots, no git)."""
    # ⚠The second list drops `_Implicit` (cwd fallback of a literal-less script): it feeds the Overview
    #   card's «wrote» chip, where a script writing git-ignored data in the cwd's repo must not count.
    # ⚠A git write verb (`_GitW`) is explicit and skips the ignore check: it writes the repo, whatever the cwd.
    memo = _WR_OLD if old else _WR_FILE
    hit = memo.get(fp)
    if hit is not None and hit[0] == mt:
        return hit
    offset, roots, eroots, fw, un = (hit[1], list(hit[2]), list(hit[3]), dict(hit[4]), dict(hit[6])) if hit is not None else (0, [], [], {}, {})
    td = (list(hit[7][0]), dict(hit[7][1])) if hit is not None else ([], {})
    reals, rmemo = list(hit[8]) if hit is not None else [], {}
    n, pend, epend, ok = 0, {}, {}, True
    try:
        with open(fp, "rb") as f:
            if os.fstat(f.fileno()).st_size < offset:
                offset, roots, eroots, fw, un, td, reals = 0, [], [], {}, {}, ([], {}), []   # rewritten file: read it again from the start
            f.seek(offset)
            for raw in f:
                if not raw.endswith(b"\n"):
                    break                # partial last line: re-read it next scan
                offset += len(raw)
                if not _LINE_RE.search(raw) and _DIFF not in raw:
                    continue             # cheap filter: no write tool on this line (Read, Grep, text, results without a diff)
                n += 1
                if pace and not n % WR_PACE_N:
                    _sleep(WR_PACE_S)    # background scan: hand the GIL back to the poll build
                more = []
                got = _line_targets(raw, cwd, fw, un, td, more)
                if old:
                    continue
                for p in got + more:
                    r = _real_root(p, rmemo)
                    if r:
                        _link(reals, r)
                for p in got:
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
        ok = False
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
    del reals[WR_REAL_MAX:]
    return memo.put(fp, (mt, offset, roots, eroots, fw, ok, un, td, reals))


def _subs(fp, now):
    """`_WR_SUBS` entry: this transcript's subagent and workflow agent files, re-globbed every WR_SUB_TTL_S."""
    hit = _WR_SUBS.get(fp)
    if hit is not None and now - hit[0] < WR_SUB_TTL_S:
        return hit
    base = fp[:-6] if fp.endswith(".jsonl") else fp
    found, older = [], []
    for pat in (os.path.join(base, "subagents", "*.jsonl"),
                os.path.join(base, "subagents", "workflows", "*", "agent-*.jsonl")):
        for p in glob.glob(pat):
            try:
                m = os.path.getmtime(p)
            except OSError:
                continue
            if m >= now - WR_FW_KEEP_S:
                (found if m >= now - WR_KEEP_S else older).append((p, m))
    found.sort(key=lambda x: -x[1])
    return _WR_SUBS.put(fp, (now, tuple(found), tuple(older)))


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
            _key, (files, cwd, old) = _WR_PENDING.popitem()
        try:
            for p, m in files:
                _scan(p, m, cwd, True, old)
        except Exception as e:
            warn_once("wrepos-bg", "Could not list the session's repos ({err})", vars={"err": type(e).__name__}, soft=True)


def _queue(key, files, cwd, old=False):
    with _WR_LOCK:
        _WR_PENDING[key] = (files, cwd, old)
    if not _WR_HOLD.is_set():
        _WR_BG.kick("scan", _drain)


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
    """(wrepos, explicit wrepos, real roots) of a session, or None while unknown; memoised in `_WR_OUT`."""
    cwd = cwd if isinstance(cwd, str) and os.path.isabs(cwd) else ""
    try:
        now = _now()
        gt, subs = _subs(fp, now)[:2]
        key = (mt, gt, cwd)
        hit = _WR_OUT.get(fp)
        if hit is not None and hit[0] == key and len(hit) > 3:
            return hit[1:4]
        files = ((fp, mt),) + subs
        # a file gone between isfile and getsize raises into the except below: unknown this poll, retried next
        if sum(os.path.getsize(p) for p, _m in files if _WR_FILE.get(p) is None and os.path.isfile(p)) > WR_INLINE_MAX:
            _queue(fp, files, cwd)
            if any(_WR_FILE.get(p) is None for p, _m in files):   # ⚠re-read: an inline spawn (tests) has filled it
                return None
        allr, alle, real = [], [], []
        for p, m in files:
            e = _scan(p, m, cwd)           # appended lines only
            allr += e[2]
            alle += e[3]
            real += enumerate(e[8])
        # each file's newest root first: a main transcript with many roots must not push out its subagents'
        real = list(dict.fromkeys(r for _i, r in sorted(real, key=lambda x: x[0])))
        return _WR_OUT.put(fp, (key, _dedupe(allr), _dedupe(alle), real))[1:4]
    except Exception as e:
        warn_once("wrepos", "Could not list the session's repos ({err})", vars={"err": type(e).__name__}, soft=True)
        return None


def _entries(fp, cwd, old):
    """(`_WR_FILE` entries of a session's main and subagent files, time, floor) for `session_writes`, or None."""
    cwd = cwd if isinstance(cwd, str) and os.path.isabs(cwd) else ""
    try:
        now, mt = _now(), os.path.getmtime(fp)
        if _written(fp, mt, cwd) is None:    # reads the appended lines, or queues the cold scan
            return None
        _at, subs, older = _subs(fp, now)
    except (OSError, TypeError, ValueError):
        return None

    def kept(x):
        e = _WR_OLD.get(x[0]) or _WR_FILE.get(x[0])
        return e if e and e[0] == x[1] else None
    left = [x for x in older if kept(x) is None]
    if left and old:
        _queue((fp, "old"), left, cwd, True)
        if any(kept(x) is None for x in left):   # ⚠re-read: an inline spawn (tests) has filled it
            return None
        left = []
    es = [_WR_FILE.get(p) for p, _m in ((fp, mt),) + subs] + [kept(x) for x in (() if left else older)]
    if any(e is None or not e[5] for e in es):
        return None
    return es, now, (_at - WR_KEEP_S if left else 0)


def session_writes(fp, cwd, old=False):
    """({abs path: newest time}, {git root: newest time}, floor): files that Bash commands of this session (main + subagents)
    wrote or removed in the last WR_FW_KEEP_S, and roots ("" = any) where they changed files they do not name. None = not read
    yet, or not readable: never «wrote nothing». floor > 0 = subagent files last written before
    it were not read; `old` reads them, off-thread (★not by default: a restart would read 7 days of them for every session)."""
    got, out, un = _entries(fp, cwd, old), {}, {}
    if got is None:
        return None
    for e in got[0]:
        for by, new in ((out, e[4]), (un, e[6])):
            for p, t in new.items():
                by[p] = max(t, by.get(p, 0))
    return {p: t for p, t in out.items() if t >= got[1] - WR_FW_KEEP_S}, un, got[2]


def session_tests(fp, cwd, old=False):
    """[(command time or 0, result time, abs path or "", sure)] of the files with a test-like name that Bash commands of this
    session changed in the last WR_FW_KEEP_S: named by the command, or listed in its result's `bashEditDiff`. "" = files that are
    not named. ⚠Not sure = maybe not this session's change. None = not read, never «none»; `old` as in `session_writes`."""
    got = _entries(fp, cwd, old)
    if got is None:
        return None
    recs = [r for e in got[0] for r in e[7][0]] + [(t, t, "", False) for e in got[0] for t, blind, _m in e[7][1].values() if blind]
    return [r for r in recs if r[1] >= got[1] - WR_FW_KEEP_S]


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


def linked_row(repos, fp, mt, cwd):
    """{"lrepos": [git root]} of the repos this session really wrote in (links followed, any folder) that `repos` lacks; {} when none
    or unknown."""
    # ⚠For the live-session guards only, never in `repos`: that is the diff allow-list, and following a link must not open a folder
    got = _written(fp, mt, cwd)
    if not got or not got[2]:
        return {}
    have = {_realpath(r) for r in repos or ()}
    out = [r for r in got[2] if r not in have][:WR_REAL_MAX]
    return {"lrepos": out} if out else {}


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
    """{"repos", "wrepos", "crepos"?, "lrepos"?} for an external row with a session file; {} when the file is unreadable (unknown, not none)."""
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
    return dict({"repos": r, "wrepos": w}, **({"crepos": c} if c is not None else {}), **linked_row(r, fp, mt, cwd))
