"""Overview «Changes» pane list (GET /api/session/changes): files one session edited, per repo, with line counts.

Files = file history records of that session (main + its subagents; Claude Code and pi), so another session's edits in
the same repo never mix in. A file edited at least once stays listed even with no net change (`same`). Counts are
against the last commit before the session started (kind "start"), else against HEAD (kind "head", uncommitted only).
An ended session (no visible row) still answers from its file-history records.
⛔Metadata only: paths, status letter, line counts, flags. Never diff text, Agent descriptions, messages or tool input —
  the pane loads each file's diff through /api/git/diff. Read-only git.
"""
import os
import re
import stat as _st
import subprocess
import time

from sidereus.memo import BoundedMemo
from sidereus.ident import _proj_name
from sidereus.gitinfo import DIFF_TIMEOUT, SHA_HEX_RE, _git_run
from sidereus.work import _SID_SAFE
from sidereus.git_view import DIFF_UNTR_MAX, _base_scope, _numstat, _secret_name, _untracked_patch
from sidereus.git_rail import _session_start
from sidereus.file_hist import _where, recorded_roots, sid_files
from sidereus.review import _roots, _row_of

OVC_REPO_MAX = 6             # repos per reply, newest edit first
OVC_FILES_MAX = 200          # files per reply (all repos), newest edit first; the rest is counted in `cut`
OVC_TTL = 10                 # per (root, base, rels) git answer reused this long
OVC_UNTR_MAX = DIFF_UNTR_MAX  # untracked files whose lines are counted (each read whole); past it add is unknown
_OVC_CACHE = BoundedMemo(64)  # ("s", root, base, rels) -> {at, files} · ("b", root, start) -> {at, base}
_HUNK_RE = re.compile(r"^@@ -0,0 \+1,(\d+) @@", re.M)


def _parse(text):
    """`diff -M --raw --numstat -z` -> {rel: {st, add, del, untr, bin}}. git prints every raw record before numstat."""
    toks, i, st = text.split("\0"), 0, {}
    while i < len(toks) and toks[i].startswith(":"):
        letter = (toks[i].split() or ["M"])[-1][:1]
        if letter in ("R", "C") and i + 2 < len(toks):
            st[toks[i + 2]] = letter
            i += 3
        else:
            if i + 1 < len(toks):
                st[toks[i + 1]] = letter
            i += 2
    out = {}
    for x in _numstat("\0".join(toks[i:])):
        out[x["path"]] = {"st": st.get(x["path"], "M"), "add": x["add"], "del": x["del"], "untr": False, "bin": x["bin"]}
    return out


def _untracked(root, rel, count):
    """Counts of one untracked file. ⚠add None = unknown (secret never read, over the cap, unreadable) — never 0."""
    v = {"st": "A", "add": None, "del": 0, "untr": True, "bin": False}
    if not count or _secret_name(rel):
        return v
    body = _untracked_patch(root, rel)   # ⚠keeps its own literal/realpath/symlink/size guards
    m = _HUNK_RE.search(body)
    if "\nBinary files /dev/null" in body:
        v.update(add=0, bin=True)
    elif m:
        v["add"] = int(m.group(1))
    elif body:
        try:
            s = os.lstat(os.path.join(root, rel))
        except OSError:
            return v                     # gone between the git list and here: count stays unknown
        if _st.S_ISREG(s.st_mode) and s.st_size == 0:
            v["add"] = 0
    return v


def _base_of(root, start, now):
    """Last commit before `start` that is an ancestor of HEAD, or "" (no start, no such commit, refused)."""
    if not start:
        return ""
    ck = ("b", root, int(start))
    hit = _OVC_CACHE.get(ck)
    if hit and now - hit["at"] < OVC_TTL:
        return hit["base"]
    r = _git_run(root, ["rev-list", "-1", "--before=@%d" % int(start), "HEAD", "--"], DIFF_TIMEOUT)
    sha = (r.stdout or "").strip() if r.returncode == 0 else ""
    base = ""
    if SHA_HEX_RE.fullmatch(sha):
        base = _base_scope(root, "b:" + sha) or ""
    _OVC_CACHE.put(ck, {"at": now, "base": base})
    return base


def _stat(root, base, rels, now):
    """{rel: counts} of the changed or untracked `rels` against base (or HEAD); None when git failed."""
    ck = ("s", root, base, tuple(rels))
    hit = _OVC_CACHE.get(ck)
    if hit and now - hit["at"] < OVC_TTL:
        return hit["files"]
    # ⚠`:(literal)` keeps glob/magic characters in a file name from widening the pathspec.
    spec = ["--"] + [":(literal)" + x for x in rels]
    r = _git_run(root, ["diff", "-M", base or "HEAD", "--raw", "--numstat", "-z"] + spec, DIFF_TIMEOUT)
    if r.returncode != 0:
        return None
    files = _parse(r.stdout or "")
    u = _git_run(root, ["ls-files", "--others", "--exclude-standard", "-z"] + spec, DIFF_TIMEOUT)
    if u.returncode != 0:
        return None
    untr = [x for x in (u.stdout or "").split("\0") if x and x not in files]
    for i, rel in enumerate(untr):
        files[rel] = _untracked(root, rel, i < OVC_UNTR_MAX)
    _OVC_CACHE.put(ck, {"at": now, "files": files})
    return files


def _repo_entry(root, rels, start, now):
    ent = {"root": root, "proj": _proj_name(root), "base": "", "kind": "head", "files": None}
    try:
        base = _base_of(root, start, now)
        if base:
            ent.update(base=base, kind="start")
        got = _stat(root, base, sorted(rels), now)
    except subprocess.TimeoutExpired:
        ent["err"] = "timeout"           # ⚠unknown, never an empty list
        return ent
    except (OSError, ValueError) as e:
        ent["err"] = "git failed (%s)" % type(e).__name__
        return ent
    if got is None:
        ent["err"] = "git failed"
        return ent
    files = []
    for rel, t in rels.items():
        v = got.get(rel)
        # Edited at least once but no net change against the base: kept, flagged `same` (the pane is access to it).
        f = {"rel": rel, "st": "M", "add": 0, "del": 0, "untr": False, "bin": False, "same": True} if v is None else \
            {"rel": rel, "st": v["st"], "add": v["add"], "del": v["del"], "untr": v["untr"], "bin": v["bin"], "same": False}
        f.update(t=t, sec=_secret_name(rel))
        files.append(f)
    files.sort(key=lambda f: (-f["t"], f["rel"]))
    ent["files"] = files
    return ent


def session_changes(sid, now=None):
    """(code, {ok, partial, repos: [{root, proj, base, kind, files | None, err?}], cut?}) for one session, live or
    ended. 404 only when there is neither a visible row nor a file-history record."""
    now = time.time() if now is None else now
    if not isinstance(sid, str) or not _SID_SAFE.fullmatch(sid):
        return 400, {"ok": False, "err": "bad sid"}
    row = _row_of(sid)
    paths, partial, first = sid_files(sid, now)
    if row is None and not paths:
        return 404, {"ok": False, "err": "unknown session"}
    # ⚠Ended session: no row to bound the roots, so they are the recorded roots git_diff also accepts (one rule).
    allowed = _roots(row) if row is not None else recorded_roots(now)
    memo, groups, roots = {}, {}, {}
    for p, t in paths.items():
        rel, repo, _proj = _where(p, memo)
        if not repo or (repo not in allowed and os.path.realpath(repo) not in allowed):
            continue
        key = os.path.realpath(repo)     # a symlinked and a real path to one repo are one group
        roots.setdefault(key, repo)
        g = groups.setdefault(key, {})
        g[rel] = max(t, g.get(rel, 0))
    ents = sorted(((t, k, rel) for k, g in groups.items() for rel, t in g.items()), key=lambda x: (-x[0], x[1], x[2]))
    order = []
    for _t, k, _rel in ents:
        if k not in order:
            order.append(k)
    keep = set(order[:OVC_REPO_MAX])
    kept = [e for e in ents if e[1] in keep][:OVC_FILES_MAX]
    # Start from the transcript; none (ended row gone, pi) -> the oldest recorded edit, still before every change.
    start = (_session_start(row.get("cwd") or "", sid) if row is not None else 0) or first
    out = {"ok": True, "partial": partial, "repos": []}
    for k in order[:OVC_REPO_MAX]:
        rels = {rel: t for t, kk, rel in kept if kk == k}
        if rels:
            out["repos"].append(_repo_entry(roots[k], rels, start, now))
    if len(ents) > len(kept):
        out["cut"] = len(ents) - len(kept)
    return 200, out
