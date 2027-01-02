"""Recorded verification evidence for the harness view («Results»): `scan(proj)` / `recent(proj)` read the tail of `evidence.jsonl`.

⚠Metadata only: rows keep a fixed field whitelist (counts, rc, names, the test tool as one word of EV_RUNNERS); anything else in
a line is dropped.
⚠Only the last EV_READ_MAX bytes are read; hooks/evf_store.py keeps the file below that.
"""
import functools
import json
import os
import re
import subprocess
import time

from chouette import config, gitinfo

EV_FILE = os.path.join(config.DATA_DIR, "evidence.jsonl")
# Per-repo caps = hooks/evf_store.py (tests/test_ev_run_rows.py compares them): a repo below them was never cut.
EV_KEEP = 200                 # newest rows a cut keeps
EV_KEEP_BYTES = 160 * 1024    # and at most this many bytes
EV_LINE_MAX = 4 * 1024        # longest line
EV_REPOS_MAX = 40             # repos kept; temp folders share one more group
EV_FULL_BYTES = EV_KEEP_BYTES - EV_LINE_MAX   # a repo cut by bytes holds at least this much
EV_READ_MAX = 13 * 1024 * 1024                # above the largest file the caps allow
EV_WT = os.sep + os.path.join(".claude", "worktrees") + os.sep
EV_TMP = "<tmp>"
EV_TMP_RE = re.compile(r"(?:/private)?/(?:tmp|var/tmp|var/folders)/")   # POSIX temp roots; $TMPDIR, %TEMP% and %TMP% count too
_EV_MEMO = {}                 # path -> ((inode, mtime_ns, size, EV_READ_MAX), _parse() result)
EV_LIMIT_MAX = 200
EV_SCAN_MAX = 4000    # rows per scan(); the flow windows each run over all of them
EV_TS_MAX = 4102444800   # 2100-01-01 UTC
EV_KINDS = ("check", "ci")   # ci = ev_hook `gh run watch|view --exit-status` row (rc · head only)
EV_RUN = "run"               # ev_hook row whose exit code was lost (piped or combined command)
EV_GATE = "gate"             # ev_hook row of a declared gate inside a longer call (`gk`, `res`; gate_rows reads it)
EV_RES = ("pass", "fail")    # anything else is "unknown"
EV_TESTS = ("test", "tests")   # step names that are a test run (hooks/ev_hook.py, scripts/check.sh)
# Test tools a step may name = hooks/evf_cmd.py RUNNERS (tests/test_ev_run_rows.py compares them).
EV_RUNNERS = ("pytest", "unittest", "jest", "vitest", "mocha", "playwright", "node", "go", "cargo", "gradle", "maven")
EV_STEP = re.compile(r"[a-z0-9_-]{1,20}")
EV_MODE = re.compile(r"[a-z0-9_-]{1,20}")
EV_HEAD = re.compile(r"[0-9a-f]{4,40}")
EV_COMMIT = re.compile(r"[0-9a-f]{40,64}")   # full id in a ref file
EV_LANG = re.compile(r"[a-z]{2,5}")
EV_CM_N = 30          # newest commits matched against plrun commit stamps
EV_CM_TTL = 20.0      # s; the pipeline view polls evidence every 20 s
EV_CM_HASH = re.compile(r"[0-9a-f]{7,12}")
_CM_CACHE = {}        # repo -> (fetched_at, [{"h", "ct"}])


def _int(v, lo=-1, hi=10 ** 9):
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return 0
    return max(lo, min(hi, int(v)))


def _rc(v):
    # ⚠Missing or non-numeric exit code stays None: _int's 0 would render PASS for a record that proves nothing.
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    return max(-255, min(255, int(v)))


def _num(v):
    if isinstance(v, bool) or not isinstance(v, (int, float)) or v != v:
        return 0.0
    return round(max(0.0, min(1e7, float(v))), 2)


def _ts(v):
    # ⚠Epoch seconds: _num's 1e7 cap would turn a real ts into 1970; bound at 2100-01-01 instead.
    if isinstance(v, bool) or not isinstance(v, (int, float)) or v != v or v <= 0 or v > EV_TS_MAX:
        return 0.0
    return round(float(v), 3)


def other_runner(a, b):
    """True when both test tools are known and differ: the pass of one says nothing about a red run of the other.
    ⚠'' = not known, which matches any tool: scripts/check.sh rows and rows written before the field have none."""
    return bool(a and b and a != b)


def runner_of(steps):
    """Test tool of the first test step in a row's `steps` (raw or whitelisted), '' when it is not known."""
    s = next((s for s in steps if isinstance(s, dict) and s.get("name") in EV_TESTS), {}) if isinstance(steps, list) else {}
    return s["runner"] if s.get("runner") in EV_RUNNERS else ""


def _runner(s):
    return {"runner": s["runner"]} if s.get("runner") in EV_RUNNERS else {}


def _step(s):
    if not isinstance(s, dict) or not isinstance(s.get("name"), str) or not EV_STEP.fullmatch(s["name"]):
        return None
    out = {"name": s["name"], "rc": _rc(s.get("rc")), "n": _int(s.get("n"), 0),
           "failed": _int(s.get("failed"), 0), "secs": _num(s.get("secs"))}
    if _cnt(s.get("skip")) is not None:
        out["skip"] = _cnt(s["skip"])
    if s.get("zero") is True and out["rc"] == 0 and not out["n"] and not out["failed"]:
        out["zero"] = True   # no test ran (hooks/ev_hook.py); n 0 without it = passed, count not known
    if s.get("res") == "fail" and out["rc"] == 0:
        out["res"] = "fail"   # tests failed under exit code 0, count not known (hooks/ev_hook.py); no other word is kept
    return dict(out, **_runner(s))


def _cnt(v):
    # ⚠A count the run did not print stays None, never 0.
    return None if isinstance(v, bool) or not isinstance(v, int) else _int(v, 0)


def _run_step(s):
    if not isinstance(s, dict) or not isinstance(s.get("name"), str) or not EV_STEP.fullmatch(s["name"]):
        return None
    return dict({"name": s["name"], "n": _cnt(s.get("n")), "failed": _cnt(s.get("failed")), "skip": _cnt(s.get("skip")),
                 "secs": None if s.get("secs") is None else _num(s["secs"])}, **_runner(s))


def _shot(s):
    if not isinstance(s, dict):
        return None
    lang = s.get("lang") if isinstance(s.get("lang"), str) and EV_LANG.fullmatch(s["lang"]) else ""
    return {"w": _int(s.get("w"), 0, 10000), "lang": lang, "ok": s.get("ok") is True, "diff": _num(s.get("diff"))}


def dirty_of(d):
    """Worktree state of a raw or whitelisted row: True | False | None = recorded as unknown (git gave no answer).
    ⚠A missing key is an older row and reads False; only an explicit null is unknown."""
    return None if d.get("dirty", False) is None else d.get("dirty") is True


def _row(d, repos, kinds=EV_KINDS):
    """Whitelisted row for one parsed line, or None when it is not a v1 record of one of `repos`."""
    if not isinstance(d, dict) or d.get("v") != 1 or d.get("kind") not in kinds or d.get("repo") not in repos:
        return None
    mode, head = d.get("mode"), d.get("head")
    run = d["kind"] == EV_RUN
    steps = [x for x in ((_run_step if run else _step)(s) for s in (d.get("steps") if isinstance(d.get("steps"), list) else [])[:40]) if x]
    row = {"kind": d["kind"], "ts": _ts(d.get("ts")), "mode": mode if isinstance(mode, str) and EV_MODE.fullmatch(mode) else "",
           "head": head if isinstance(head, str) and EV_HEAD.fullmatch(head) else "", "dirty": dirty_of(d),
           "rc": _rc(d.get("rc")), "steps": steps}
    if run:
        # ⚠No `rc` key: a reader that takes a missing rc for red or 0 must not see one. Only a summary can say pass or fail.
        del row["rc"]
        row["src"] = "sum" if d.get("src") == "sum" else "none"
        row["res"] = d["res"] if row["src"] == "sum" and d.get("res") in EV_RES else "unknown"
        return row
    if d["kind"] == "ci":
        row.update(mode="ci", steps=[], dirty=False)   # a CI row has no local steps or worktree state
    if isinstance(d.get("screen"), list):
        row["screen"] = [x for x in (_shot(s) for s in d["screen"][:20]) if x]
    return row


@functools.lru_cache(maxsize=1024)
def _group(repo):
    """Cap group of a repo path (= hooks/evf_store.py): a Claude worktree counts with its main repo, temp folders share one."""
    repo = repo.split(EV_WT, 1)[0]
    roots = [os.path.realpath(os.environ[k]) for k in ("TMPDIR", "TEMP", "TMP") if os.environ.get(k)]
    return EV_TMP if EV_TMP_RE.match(repo.replace(os.sep, "/") + "/") or any(repo.startswith(t.rstrip(os.sep) + os.sep) for t in roots) else repo


def _parse(raw, cut):
    """{"repos": {repo: [(line no, row)]}, "gates": the same for `gate` rows, "groups": {group: [rows, bytes, oldest ts, newest ts]},
    "first": oldest ts read, "cut"}. ⚠Readers of "repos" (pl_eval, sess_verdict, findings_runs) must not see a gate row."""
    out = {"repos": {}, "gates": {}, "groups": {}, "first": 0.0, "cut": cut}
    lines = raw.split(b"\n")
    for i, ln in enumerate(lines[1:] if cut else lines):   # ⚠first line of a mid-file seek is partial
        try:
            d = json.loads(ln.decode("utf-8"))
        except (ValueError, RecursionError):
            continue   # junk / half-written line
        if not isinstance(d, dict):
            continue
        ts, repo = _ts(d.get("ts")), d.get("repo")
        out["first"] = out["first"] or ts
        if not isinstance(repo, str):
            continue
        g = out["groups"].setdefault(_group(repo), [0, 0, 0.0, 0.0])
        g[:] = [g[0] + 1, g[1] + len(ln) + 1, g[2] or ts, ts or g[3]]
        if d.get("kind") in EV_KINDS + (EV_RUN,):
            out["repos"].setdefault(repo, []).append((i, d))
        elif d.get("kind") == EV_GATE:
            out["gates"].setdefault(repo, []).append((i, d))
    return out


def parsed(path):
    """_parse() of the last EV_READ_MAX bytes of `path`, kept until the file changes. ⚠Shared: callers never mutate it."""
    try:
        with open(path, "rb") as f:
            st = os.fstat(f.fileno())
            key = (st.st_ino, st.st_mtime_ns, st.st_size, EV_READ_MAX)
            hit = _EV_MEMO.get(path)
            if hit and hit[0] == key:
                return hit[1]
            cut = st.st_size > EV_READ_MAX
            f.seek(st.st_size - EV_READ_MAX if cut else 0)
            raw = f.read(EV_READ_MAX)
    except OSError:
        return _parse(b"", False)
    out = _parse(raw, cut)
    if len(_EV_MEMO) >= 4:
        _EV_MEMO.clear()
    _EV_MEMO[path] = (key, out)
    return out


def _floor(p, repos):
    """ts below which rows of `repos` may be missing from the parsed file `p`; 0 = every row they ever wrote is there."""
    kept = [g for k, g in p["groups"].items() if k != EV_TMP]
    many = len(kept) >= EV_REPOS_MAX
    out = [p["first"]] if p["cut"] else []
    for k in {_group(r) for r in repos}:
        g = p["groups"].get(k)
        if g and (g[0] >= EV_KEEP or g[1] >= EV_FULL_BYTES or (many and k != EV_TMP)):
            out.append(g[2])
        elif not g and many and k != EV_TMP:
            out.append(min(x[3] for x in kept))   # a dropped repo was written less recently than every kept one
    return max(out) if out else 0.0


def repos_of(proj):
    """Repo names whose rows belong to `proj`: its real path and its git root."""
    repo = os.path.realpath(proj)
    # Hook rows are keyed by git root; _git_root is a cached fs walk (no git spawn) — safe on every poll.
    root = gitinfo._git_root(repo)
    return {repo, os.path.realpath(root)} if root else {repo}


def _scan(proj, kinds):
    if not isinstance(proj, str) or not proj:
        return [], 0.0
    repos = repos_of(proj)
    p, out = parsed(EV_FILE), []
    for _i, d in sorted((x for r in repos for x in p["repos"].get(r, ())), key=lambda x: -x[0]):
        if len(out) >= EV_SCAN_MAX:
            return out, out[-1]["ts"]   # cap hit: older rows are dropped just like a truncated tail
        r = _row(d, repos, kinds)
        if r:
            out.append(r)
    return out, _floor(p, repos)


def scan(proj):
    """(rows, floor): newest-first check/ci rows of realpath(proj) or its git root (≤ EV_SCAN_MAX), and the ts below which this
    read saw nothing (0 = every row ever written was read). ⚠A run older than `floor` is outside the read, not «no evidence».
    ⚠The writer cuts each repo on its own (hooks/evf_store.py), so a repo that long may start late even when read whole."""
    return _scan(proj, EV_KINDS)


def run_rows(proj):
    """Newest-first `run` rows (exit code lost, `res` instead of `rc`). ⚠For the «Gate runs» list only: no verdict, pairing or
    time may count them, so scan() never returns them."""
    return _scan(proj, (EV_RUN,))[0]


def recent(proj, limit=30):
    """Newest-first check rows recorded for realpath(proj) or its git root; [] when none or unreadable.
    ⚠ci rows are left out: pipeline stage labels and the gate-FAIL line read local gate runs only."""
    try:
        limit = max(1, min(EV_LIMIT_MAX, int(limit)))
    except (TypeError, ValueError):
        limit = 30
    return [r for r in scan(proj)[0] if r["kind"] == "check"][:limit]


def _git_log(repo):
    """Raw `git log` text (hash TAB commit time), or None on any git miss. ⚠Slot wait 0.5 s: never stall the poll."""
    try:
        r = gitinfo._git_run(repo, ["log", "-n", str(EV_CM_N), "--format=%h%x09%ct"], 3, wait=0.5)
    except (subprocess.TimeoutExpired, OSError):
        return None
    return r.stdout if r.returncode == 0 else None


def _now():
    return time.time()


def _line_in(p):
    """Path text of a `.git`, `commondir` or ref file; only line ends are trimmed, as git does."""
    return os.fsdecode(config.read_bytes(p, 65536).rstrip(b"\r\n"))


def _packed(p, ref):
    """Commit id of `ref` in the packed-refs file `p`, '' when it is not there."""
    want = b" " + os.fsencode(ref)
    return next((ln[:-len(want)].decode("ascii", "replace") for ln in config.read_bytes(p).splitlines() if ln.endswith(want)), "")


def head7(repo):
    """First 7 characters of the commit checked out in `repo` (its .git folder or file), '' when unknown. Files only, no
    process: HEAD, then the ref in the git dir or the common dir, then packed-refs."""
    try:
        g = os.path.join(repo, ".git")
        if os.path.isfile(g):
            line = _line_in(g)
            if not line.startswith("gitdir: "):
                return ""
            g = os.path.join(repo, line[8:])
        h = _line_in(os.path.join(g, "HEAD"))
        if h.startswith("ref: "):
            ref, cd = h[5:].strip(), os.path.join(g, "commondir")
            if not ref.startswith("refs/") or ".." in ref.split("/"):   # ⚠HEAD is a repo file: never read outside the git dir
                return ""
            common = os.path.join(g, _line_in(cd)) if os.path.isfile(cd) else g
            loose = [p for p in (os.path.join(g, ref), os.path.join(common, ref)) if os.path.isfile(p)]
            h = _line_in(loose[0]) if loose else _packed(os.path.join(common, "packed-refs"), ref)
    except (OSError, ValueError):
        return ""
    return h[:7] if EV_COMMIT.fullmatch(h) else ""


def _parse_log(text):
    out = []
    for ln in (text or "").splitlines()[:EV_CM_N]:
        f = ln.strip().split("\t")
        if len(f) < 2 or not EV_CM_HASH.fullmatch(f[0]) or not f[1].isdigit():
            continue
        ct = int(f[1])
        if 0 < ct <= EV_TS_MAX:
            out.append({"h": f[0], "ct": ct})   # extra fields dropped: hash + time only, never the subject
    return out


def commits(proj):
    """Newest commits of proj's git root as [{"h", "ct"}]; cached EV_CM_TTL s per repo, [] on a git miss."""
    if not isinstance(proj, str) or not proj:
        return []
    repo = os.path.realpath(proj)
    root = gitinfo._git_root(repo)
    repo = os.path.realpath(root) if root else repo
    now = _now()
    hit = _CM_CACHE.get(repo)
    if hit and now - hit[0] < EV_CM_TTL:
        return list(hit[1])
    text = _git_log(repo)
    if text is None:
        return list(hit[1]) if hit else []   # slot miss keeps the previous list, uncached
    out = _parse_log(text)
    _CM_CACHE[repo] = (now, out)
    return list(out)
