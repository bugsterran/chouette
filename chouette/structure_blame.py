"""«Source» popup hover blame: `GET /api/structure/blame?path=&file=` — per-line last commit of one listed file.
Read-only: one `git blame --incremental` (+ one `git log -1` when lines are uncommitted), capped, cached by content sha.
Body = commit metadata only (short hash · author name · author time · subject); author-mail is parsed and dropped.
Uncommitted lines are attributed per file to file-history sessions edited after the file's last commit (no line ranges).
⚠Failures are `{ok: false, why}` — never an empty `ranges` list (unknown is not «no commits»)."""
import hashlib
import os
import subprocess
import threading
import time

from chouette import file_hist, structure_tree as ST
from chouette.gitinfo import _git_run, _git_run_capped

BLAME_TIMEOUT_S = 8
BLAME_LOG_TIMEOUT_S = 3
BLAME_WAIT_S = 3               # git slot wait; a miss is a timeout, not an empty blame
BLAME_OUT_MAX = 4 << 20        # incremental output chars kept; past it the file answers "big"
BLAME_AUTHOR_MAX = 80
BLAME_SUBJ_MAX = 200
BLAME_TTL = 30.0
BLAME_CACHE_N = 16
BLAME_WT_N = 5                 # sessions listed for uncommitted lines
_BL_CACHE = {}                 # (root, rel, sha256 of the bytes) -> (at, body), insertion order = age
_BL_LOCK = threading.Lock()
_HEX = frozenset("0123456789abcdef")
# ⚠An empty ignoreRevsFile resets a repo's blame.ignoreRevsFile: a missing file there makes blame fail outright.
_BLAME_ARGS = ["-c", "blame.ignoreRevsFile=", "blame", "--incremental", "--no-textconv", "--"]


def _nlines(data):
    """Line count as git sees it (a final line without a newline still counts)."""
    return data.count(b"\n") + (1 if data and not data.endswith(b"\n") else 0)


def _parse(text):
    """(commits {h12: {a, t, s}}, ranges [[start, count, h12 | ""]]) from `blame --incremental` output.
    Only author, author-time and summary are kept; the all-zero sha (work tree) becomes ""."""
    commits, ranges, cur = {}, [], None
    for ln in text.split("\n"):
        if cur is None:
            x = ln.split(" ")
            if len(x) == 4 and len(x[0]) in (40, 64) and set(x[0]) <= _HEX and x[2].isdigit() and x[3].isdigit():
                cur = "" if not x[0].strip("0") else x[0][:12]
                ranges.append([int(x[2]), int(x[3]), cur])
                if cur and cur not in commits:
                    commits[cur] = {"a": "", "t": None, "s": ""}
            continue
        if ln.startswith("filename "):
            cur = None
        elif cur:
            k, _, v = ln.partition(" ")
            if k == "author":
                commits[cur]["a"] = v[:BLAME_AUTHOR_MAX]
            elif k == "author-time" and v.isdigit():
                commits[cur]["t"] = int(v)
            elif k == "summary":
                commits[cur]["s"] = v[:BLAME_SUBJ_MAX]
    return commits, ranges


def _merge(ranges, n):
    """Sorted ranges with same-commit neighbours joined, or None when they do not cover lines 1..n exactly."""
    out, nxt = [], 1
    for s, c, h in sorted(ranges):
        if s != nxt or c < 1:
            return None
        if out and out[-1][2] == h:
            out[-1][1] += c
        else:
            out.append([s, c, h])
        nxt = s + c
    return out if nxt == n + 1 else None


def _since(root, rel):
    """Committer time of the last HEAD commit that touched rel, or None (unknown: timeout, git error, no commit)."""
    try:
        r = _git_run(root, ["log", "-1", "--format=%ct", "--", ":(literal)" + rel], BLAME_LOG_TIMEOUT_S, wait=BLAME_WAIT_S)
    except (subprocess.TimeoutExpired, OSError):
        return None
    v = (r.stdout or "").strip()
    return int(v) if r.returncode == 0 and v.isdigit() else None


def _st_code(root, rel):
    """Work-tree status letter of rel ("A" also for a file under an untracked dir), "" when clean or unknown."""
    st = ST._st_get(root)
    if not st:
        return ""
    smap, dirs = st
    return smap.get(rel) or ("A" if dirs and rel.startswith(dirs) else "")


def _guard(path, file):
    """(root, rel, fp_real, raw bytes, None) or (…, {ok: false, why}) — the same guards as structure_file."""
    root, err = ST._root_or_err(path)
    if err:
        return None, {"ok": False, "why": "root"}
    rel = ST._rel_ok(file)
    if not rel:
        return None, {"ok": False, "why": "path"}
    (_e, keep, git, _t), _w = ST._tree_get(root)
    if rel not in keep:
        return None, {"ok": False, "why": "list"}
    if not git:
        return None, {"ok": False, "why": "nogit"}
    if os.path.islink(os.path.join(root, rel)):
        return None, {"ok": False, "why": "link"}
    fp = os.path.realpath(os.path.join(root, rel))
    if not ST._under(fp, root) or fp == root or ST._claude_hit(fp) or fp.lower().endswith(".jsonl"):
        return None, {"ok": False, "why": "path"}
    if ST._is_secret(rel.rsplit("/", 1)[-1]) or ST._is_secret(os.path.basename(fp)):
        return None, {"ok": False, "why": "secret"}
    try:
        if not os.path.isfile(fp) or os.path.getsize(fp) > ST.FILE_MAX_BYTES:
            return None, {"ok": False, "why": "big" if os.path.isfile(fp) else "path"}
        with open(fp, "rb") as f:
            data = f.read(ST.FILE_MAX_BYTES + 1)
    except OSError:
        return None, {"ok": False, "why": "path"}
    if b"\x00" in data[:ST.BIN_PROBE]:
        return None, {"ok": False, "why": "bin"}
    if b"PRIVATE KEY-----" in data:
        return None, {"ok": False, "why": "secret"}
    if len(data) > ST.FILE_MAX_BYTES or _nlines(data) > ST.FILE_MAX_LINES:
        return None, {"ok": False, "why": "big"}
    return (root, rel, fp, data), None


def blame(path=None, file="", now=None):
    """Body of GET /api/structure/blame: {ok, path, file, sha, n, commits, ranges, wt: {since, partial, sessions}[, untracked]}."""
    got, err = _guard(path, file)
    if err:
        return err
    root, rel, fp, data = got
    now = time.time() if now is None else now
    sha = hashlib.sha256(data).hexdigest()
    key = (root, rel, sha)
    with _BL_LOCK:
        hit = _BL_CACHE.get(key)
    if hit and now - hit[0] < BLAME_TTL:
        return hit[1]
    n = _nlines(data)
    out = {"ok": True, "path": root, "file": rel, "sha": sha, "n": n, "commits": {}, "ranges": []}
    since = None
    if _st_code(root, rel) == "A":
        # untracked or staged new: blame would fail on «no such path in HEAD»; every line is the work tree's
        out["ranges"], out["untracked"], since = ([[1, n, ""]] if n else []), True, 0
    else:
        try:
            text, total = _git_run_capped(root, _BLAME_ARGS + [rel], BLAME_TIMEOUT_S, BLAME_OUT_MAX, wait=BLAME_WAIT_S)
        except subprocess.TimeoutExpired:
            return {"ok": False, "why": "timeout"}
        except OSError:
            return {"ok": False, "why": "git"}
        if total > BLAME_OUT_MAX:
            return {"ok": False, "why": "big"}
        commits, ranges = _parse(text)
        ranges = _merge(ranges, n)
        if ranges is None:            # ⚠a failed or cut blame prints nothing / too little: unknown, never «all uncommitted»
            return {"ok": False, "why": "git"}
        out["commits"], out["ranges"] = commits, ranges
        if any(not r[2] for r in ranges):
            since = _since(root, rel)
    sess, partial = [], False
    if any(not r[2] for r in out["ranges"]):
        sess, partial = file_hist.edits_after(fp, since, now=now, limit=BLAME_WT_N)
    out["wt"] = {"since": since, "partial": partial, "sessions": sess}
    if partial:                       # file history still loading: the next hover asks again
        return out
    with _BL_LOCK:
        _BL_CACHE.pop(key, None)
        while len(_BL_CACHE) >= BLAME_CACHE_N:
            _BL_CACHE.pop(next(iter(_BL_CACHE)))
        _BL_CACHE[key] = (now, out)
    return out
