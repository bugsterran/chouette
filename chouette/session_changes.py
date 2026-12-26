"""Overview «Changes» layer lists (GET /api/session/changes): `?sid=` one session's files · `?root=` one project's files
(every session's, each tagged with the sids that edited it) · `?index=1` projects → sessions with their row counts.
Linked worktrees of one main checkout form a group (`_groups`): index entries carry `main`/`mproj`, and `?root=<group key>`
answers every member repo (main first). A main with no records is only a group key — no git call, no entry.

Files = file history records of the session(s) (main + subagents; Claude Code and pi), plus the test files a live Claude Code
session surely changed through Bash (`_add_bash`, the rule of the Overview verdict line). Which records become rows is one
rule (`_rows`) for all three replies, so every count the layer shows equals the rows it lists; git never drops a row —
a file edited at least once stays with no net change (`same`). Counts are against the last commit before the start
(kind "start"; a project: the earliest start of its sessions, `_project_start`), else against HEAD (kind "head").
An ended session (no visible row) still answers from its file-history records.
⛔Metadata only: paths, status letter, line counts, flags, sids and To-do labels (one-line labels). Never diff text,
  Agent descriptions, messages or tool input — the layer loads each file's diff through /api/git/diff. Read-only git.
"""
import os
import re
import stat as _st
import subprocess
import time

from chouette import git_wt, sess_verdict, sessions, todo   # module access: tests patch these on their own modules
from chouette.memo import BoundedMemo
from chouette.ident import _proj_name
from chouette.redact import redact
from chouette.gitinfo import DIFF_TIMEOUT, SHA_HEX_RE, _git_run
from chouette.work import _SID_SAFE
from chouette.git_view import DIFF_UNTR_MAX, _base_scope, _diff_repo_ok, _numstat, _secret_name, _untracked_patch, work_base
from chouette.git_rail import _session_start
from chouette.file_hist import _where, recorded_roots, sid_files, sids_files
from chouette.review import _roots, _row_of

OVC_REPO_MAX = 6             # repos per reply, newest edit first
OVC_FILES_MAX = 200          # files per reply (all repos), newest edit first; the rest is counted in `cut`
OVC_IX_SESS_MAX = 120        # index sessions, newest edit first; live ones are never dropped (the rest is counted in `cut`)
OVC_ROOT_MAX = 4096          # ?root= length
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
    out, gone = {}, []
    for x in _numstat("\0".join(toks[i:])):
        out[x["path"]] = {"st": st.get(x["path"], "M"), "add": x["add"], "del": x["del"], "untr": False, "bin": x["bin"]}
        if x["from"] and st.get(x["path"]) == "R":
            gone.append(x["from"])
    for old in gone:
        # ⚠A rename's old path is keyed nowhere in numstat; without this the session's edit of it read as `same`.
        # Its lines are counted on the new path, so here they are unknown (None), never 0.
        out.setdefault(old, {"st": "R", "add": None, "del": None, "untr": False, "bin": False})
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
    def diff(ref):
        return _git_run(root, ["diff", "-M", ref, "--raw", "--numstat", "-z"] + spec, DIFF_TIMEOUT)
    r = diff(base or "HEAD")
    if r.returncode != 0 and not base:
        ref = work_base(root)            # no commit yet: every tracked file is new
        r = diff(ref) if ref != "HEAD" else r
    if r.returncode != 0:
        return None
    files = _parse(r.stdout or "")
    u = _git_run(root, ["ls-files", "--others", "--exclude-standard", "-z"] + spec, DIFF_TIMEOUT)
    if u.returncode != 0:
        return None
    untr = [x for x in (u.stdout or "").split("\0") if x and x not in files]
    for i, rel in enumerate(untr):
        files[rel] = _untracked(root, rel, i < OVC_UNTR_MAX)
    rest = [x for x in rels if x not in files]
    if rest:
        # ⚠A gitignored file is in neither list above; without this it read as `same` (no change) — it is unknown.
        g = _git_run(root, ["ls-files", "--others", "--ignored", "--exclude-standard", "-z", "--"]
                     + [":(literal)" + x for x in rest], DIFF_TIMEOUT)
        if g.returncode != 0:
            return None
        for x in (g.stdout or "").split("\0"):
            if x in rest:
                files[x] = {"st": "!", "add": None, "del": None, "untr": False, "bin": False, "ign": True}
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
        if v is not None and v.get("ign"):
            f["ign"] = True              # ignored by git: no diff, counts unknown (key present only when true)
        f.update(t=t, sec=_secret_name(rel))
        files.append(f)
    files.sort(key=lambda f: (-f["t"], f["rel"]))
    ent["files"] = files
    return ent


def _rows(paths, allowed, memo):
    """The one rule for which edit records become a session's rows (its list, the index counts, the project list):
    (roots {realpath key: repo}, kept [(t, key, rel)] newest first, repo keys in order, cut). Paths outside every repo or
    the allowed roots are dropped; ≤ OVC_REPO_MAX repos, ≤ OVC_FILES_MAX rows. ⚠git never drops a kept row."""
    groups, roots = {}, {}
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
    return roots, kept, order[:OVC_REPO_MAX], len(ents) - len(kept)


def _allowed(row, now, rec):
    """Roots a session's rows may come from. ⚠Ended session: no row to bound them, so the recorded roots git_diff also
    accepts (one rule). `rec` = one-item memo list for recorded_roots across many sessions."""
    if row is not None:
        return _roots(row)
    if not rec:
        rec.append(recorded_roots(now))
    return rec[0]


def _start_of(sid, row, first):
    """Session start: the transcript's; none (ended row gone, pi) -> the oldest recorded edit, still before every change."""
    return (_session_start(row.get("cwd") or "", sid) if row is not None else 0) or first


def _add_bash(by_sid, firsts, live, partial, now):
    """Add to `by_sid` {sid: {path: newest edit}} and `firsts` {sid: oldest} the test files Bash commands of the `live` {sid: row}
    sessions surely changed; returns the sids that are not read yet. ⚠A half-read edit history (`partial`) cannot tell whose
    change it was: nothing is added then."""
    cwds = {sid: r.get("cwd") or "" for sid, r in live.items() if (r.get("plat") or "cc") == "cc"}
    if partial or not cwds:
        return set()
    got, unread = sess_verdict.bash_test_files(cwds, now)
    ok, memo = {}, {}
    for sid, fs in got.items():
        for p, ts in fs.items():
            root = _where(p, memo)[1]
            if root not in ok:
                ok[root] = _diff_repo_ok(root)   # ⚠no edit record opens this root, so list only what /api/git/diff will show
            if ok[root]:
                by = by_sid.setdefault(sid, {})
                by[p] = max(ts + [by.get(p, 0)])
                firsts[sid] = min(ts + [firsts.get(sid) or ts[0]])
    return unread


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
    by, firsts = {sid: paths}, {sid: first}
    partial = bool(_add_bash(by, firsts, {sid: row} if row is not None else {}, partial, now)) or partial
    roots, kept, order, cut = _rows(by[sid], _allowed(row, now, []), {})
    start = _start_of(sid, row, firsts[sid])
    out = {"ok": True, "partial": partial, "repos": []}
    for k in order:
        rels = {rel: t for t, kk, rel in kept if kk == k}
        if rels:
            out["repos"].append(_repo_entry(roots[k], rels, start, now))
    if cut:
        out["cut"] = cut
    return 200, out


def _projects(now):
    """({realpath key: {root, proj, t, rels: {rel: [t, {sid}]}, sess: [(sid, row, first, kept)]}}, partial, cut, unread) over
    every session with rows in the window — the index and the project list read this one result. Sessions newest first, capped
    at OVC_IX_SESS_MAX; ⚠a live session is never dropped by the cap. partial = the edit history only; unread = {sid: roots its
    rows may come from} of the sessions whose Bash changes are not read yet."""
    by_sid, partial, firsts = sids_files(now)
    memo, rec, ss = {}, [], []
    sids = [s for s in dict.fromkeys(list(by_sid) + [r.get("sid") for r in sessions.sessions_rows()])
            if isinstance(s, str) and _SID_SAFE.fullmatch(s)]   # a live session may have changed files through Bash only
    row_of = {s: _row_of(s) for s in sids}
    unread = {s: _allowed(row_of[s], now, rec)
              for s in _add_bash(by_sid, firsts, {s: r for s, r in row_of.items() if r is not None}, partial, now)}
    for sid in sids:
        row, paths = row_of[sid], by_sid.get(sid, {})
        roots, kept, _order, _cut = _rows(paths, _allowed(row, now, rec), memo)
        if kept:
            ss.append((sid, row, firsts.get(sid, 0), kept, roots))
    ss.sort(key=lambda s: (-s[3][0][0], s[0]))
    keep = [s for i, s in enumerate(ss) if i < OVC_IX_SESS_MAX or s[1] is not None]
    out = {}
    for sid, row, first, kept, roots in keep:
        for t, k, rel in kept:
            pj = out.get(k)
            if pj is None:
                pj = out[k] = {"root": roots[k], "proj": _proj_name(roots[k]), "t": 0, "rels": {}, "sess": []}
            if not pj["sess"] or pj["sess"][-1][0] != sid:
                pj["sess"].append((sid, row, first, kept))
            pj["t"] = max(pj["t"], t)
            e = pj["rels"].setdefault(rel, [0, set()])
            e[0] = max(e[0], t)
            e[1].add(sid)
    return out, partial, len(ss) - len(keep), unread


def _project_kept(pj):
    """The project list's rows: every rel any of its sessions lists, newest first, ≤ OVC_FILES_MAX (the index count reads it)."""
    ents = sorted(pj["rels"].items(), key=lambda kv: (-kv[1][0], kv[0]))
    return ents[:OVC_FILES_MAX], max(0, len(ents) - OVC_FILES_MAX)


def _project_start(pj):
    """The one rule for a project list's base: the earliest start among its sessions (0 = none -> uncommitted)."""
    st = [s for s in (_start_of(sid, row, first) for sid, row, first, _k in pj["sess"]) if s]
    return min(st) if st else 0


def _groups(pjs):
    """{group key: [member keys newest first]} for main checkouts with ≥ 2 members among the projects. A member is a
    project whose root is a linked worktree of an existing main (`git_wt.main_of`, one memo with repo_mains), plus the
    main's own project when it has records. Group key = the main project's root if it has records, else the main realpath.
    ⚠Members are matched by realpath, so /private and symlink spellings never split a group; a removed, unresolvable or
    lone worktree stays ungrouped."""
    by = {}
    for k, pj in pjs.items():
        m = git_wt.main_of(pj["root"])
        if not m or not os.path.isdir(m):
            continue
        mk = os.path.realpath(m)
        if mk != k:
            by.setdefault(mk, []).append(k)
    out = {}
    for mk, wts in by.items():
        mem = sorted(wts + ([mk] if mk in pjs else []), key=lambda k: (-pjs[k]["t"], k))
        if len(mem) >= 2:
            out[pjs[mk]["root"] if mk in pjs else mk] = mem
    return out


def changes_index(now=None):
    """(200, {ok, partial, projects: [{root, proj, t, n, main?, mproj?, sessions: [{sid, t, n, top, todo?, partial?}]}], cut?}) — the
    layer's left column, newest project first; a session's sessions entry repeats under every project it has rows in.
    main = the group key of a worktree group the project belongs to (`_groups`), mproj = that main's project name;
    `projects` stays flat (same order and counts), the client nests by `main`.
    n = the rows the matching list shows (same `_rows` / `_project_kept`); top = its newest listed file's name;
    todo = the newest To-do label it recorded (one-line label, masked). ⚠A session entry's `partial` = its Bash changes are not read
    yet (key present only when true): the top-level one hides every count, so it says only that the edit history is half read."""
    now = time.time() if now is None else now
    pjs, partial, cut, unread = _projects(now)
    labs = todo.sid_labels({pj["root"] for pj in pjs.values()})
    out = {"ok": True, "partial": partial, "projects": []}
    gmain = {k: gk for gk, mem in _groups(pjs).items() for k in mem}
    for pj in sorted(pjs.values(), key=lambda p: (-p["t"], p["root"])):
        rows, _c = _project_kept(pj)
        se = []
        for sid, _row, _first, kept in pj["sess"]:
            e = {"sid": sid, "t": kept[0][0], "n": len(kept), "top": kept[0][2].rsplit("/", 1)[-1]}
            if labs.get(sid):
                e["todo"] = redact(labs[sid])   # ⚠model-written label: masked like the file-history descriptions
            if sid in unread:
                e["partial"] = True
            se.append(e)
        e = {"root": pj["root"], "proj": pj["proj"], "t": pj["t"], "n": len(rows), "sessions": se}
        gk = gmain.get(os.path.realpath(pj["root"]))
        if gk:
            e.update(main=gk, mproj=_proj_name(gk))
        out["projects"].append(e)
    if cut:
        out["cut"] = cut
    return 200, out


def _project_entry(pj, now):
    """(repo entry whose files carry `sids`, files cut) of one project — one repo of a ?root= reply."""
    rows, cut = _project_kept(pj)
    ent = _repo_entry(pj["root"], {rel: v[0] for rel, v in rows}, _project_start(pj), now)
    sids = {rel: sorted(v[1]) for rel, v in rows}
    for f in ent["files"] or []:
        f["sids"] = sids.get(f["rel"], [])
    return ent, cut


def project_changes(root, now=None):
    """(code, {ok, partial, repos: [entries whose files carry `sids`], cut?}) — every file any session listed in this
    project (or, for a group key, in each member repo: main first, then worktrees newest first, ≤ OVC_REPO_MAX) at least once (file level only, no per-line attribution). ⚠`root` is request input: only a project the index
    holds answers, so it is bounded by the same allowed roots as the session lists."""
    now = time.time() if now is None else now
    if not isinstance(root, str) or not root or "\0" in root or len(root) > OVC_ROOT_MAX or not os.path.isabs(root):
        return 400, {"ok": False, "err": "bad root"}
    pjs, partial, scut, unread = _projects(now)
    rk = os.path.realpath(root)
    # ⚠A group key comes only from recorded worktrees (`_wt_main` of a recorded root), never from the request: the
    # request only picks one, so no repo outside the recorded roots is opened (the /api/git/diff allow-list is unchanged).
    mem = next((m for gk, m in _groups(pjs).items() if gk == root or os.path.realpath(gk) == rk), None)
    if mem is None:
        mem = [rk] if rk in pjs else []
    elif rk in mem:
        mem = [rk] + [k for k in mem if k != rk]   # main first, then worktrees newest first
    if not mem:
        return 404, {"ok": False, "err": "no edits in this project"}
    repos, cut = [], 0
    for i, k in enumerate(mem):
        if i >= OVC_REPO_MAX:
            cut += len(pjs[k]["rels"])   # dropped member: all its files are missing
            continue
        ent, c = _project_entry(pjs[k], now)
        repos.append(ent)
        cut += c
    partial = partial or any({k, pjs[k]["root"]} & roots for roots in unread.values() for k in mem)   # the `_rows` root rule
    out = {"ok": True, "partial": partial, "repos": repos}
    if cut or scut:
        out["cut"] = cut + scut          # dropped files + dropped sessions (their files may be missing too)
    return 200, out
