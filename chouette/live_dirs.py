"""Live sessions in a folder: who works in it now, or None when that cannot be told (fail closed).

`_live_in` answers for git work folders (used by git_write); `_unlisted` lists the folders running Claude sessions are in
now (also used by srcedit, whose own `_live_in` asks about path overlap). Feature-neutral: ⚠do not list it in features/*.json.
"""
import os
import stat

from chouette import live as LV
from chouette.live import live_cwds_now as live_cwds
from chouette.live_agents import lookup_unknown
from chouette.gitinfo import _wt_of, git_tops
from chouette.git_filters import _line_of
from chouette.sessions import sessions_cached
from chouette.ident import folder_name

LIVE_WAIT_S = 3                   # wait for a session list when the last one is too old or there is none yet


def _real(p):
    try:
        return os.path.realpath(p)
    except (OSError, ValueError, TypeError):
        return ""


def _same(p, root):
    """`p` is the folder `root`; a gone folder is not. ⚠By identity: one folder has several spellings (letter case).
    ⚠Any other OSError/ValueError is raised: the caller cannot tell, so it must count as busy."""
    if not isinstance(p, str) or not p:
        return False
    try:
        return p == root or os.path.samefile(p, root)
    except (FileNotFoundError, NotADirectoryError):
        return False


def _dot_git(p):
    """The git dir `p/.git` is or names, "" for neither. ⚠Raises OSError/ValueError, FileNotFoundError when it is missing."""
    g = os.path.join(p, ".git")
    mode = os.stat(g).st_mode
    if stat.S_ISREG(mode):
        line = _line_of(g)
        return os.path.join(p, line[8:]) if line.startswith("gitdir: ") else ""
    return g if stat.S_ISDIR(mode) else ""


def _uses(p, gitdir):
    """Git in the folder `p` uses the git dir `gitdir`: its HEAD and index are the ones an op there changes.
    ⚠Raises like `_same`: only a missing `.git` or git dir is a plain no."""
    if not isinstance(p, str) or not p:
        return False
    try:
        g = _dot_git(p)
        return bool(g) and os.path.samefile(g, gitdir)
    except (FileNotFoundError, NotADirectoryError):
        return False


def _cwd_in(c, hit):
    """A session or process working in `c` is in a folder `hit` accepts."""
    if not isinstance(c, str) or not c:
        return False
    w = _wt_of(c)
    # ⚠`_wt_of` alone stops at an empty `.git` that git walks past, and climbs a symlink by its name
    return bool(w and hit(w.get("root"))) or any(hit(t) for t in git_tops(c))


def _row_in(r, hit):
    wt = r.get("wt")
    for x in [wt.get("root") if isinstance(wt, dict) else None] + list(r.get("repos") or ()) + list(r.get("lrepos") or ()):
        if hit(x) or (isinstance(x, str) and os.path.exists(x) and any(hit(t) for t in git_tops(x))):
            return True
    return _cwd_in(r.get("cwd"), hit)


def _unlisted(rows):
    """Folders where the running Claude sessions known by id work now. None = one without an open row in `rows` (built up
    to 60 s ago) cannot be located. ⚠After `live_cwds()`: it fills the ids and leaves these folders out."""
    # ⚠Sessions with a row too: after `git worktree move` or `mv` the row still names the old folder.
    # ⚠Not every claude process: a parked terminal or the spawner of a job is no session of its own.
    sids, view, snap, cwds = LV.guard_seen()
    lost = sids - {r.get("sid") for r in rows if isinstance(r, dict) and r.get("state") != "done" and not r.get("noproc")}
    out = []
    for s in sids:
        got = [c for p, x in view.items() if isinstance(x, dict) and x.get("sessionId") == s
               for c in (x.get("cwd"), cwds.get(p)) if c]
        got += [cwds[p] for p, _pp, cmd in snap if p in cwds and s in cmd]
        # ⚠A `claude -c` argv names no id: any of them may be this session. Only when needed: it may be a parked terminal
        if s in lost or not got:
            got += [cwds[p] for p, _pp, cmd in snap if p in cwds and LV._CONT_ARG_RE.search(cmd)]
        if not got and s in lost:
            return None
        out += got
    return out


def _open(r):
    """The row `r` is a session that runs. ⚠After `live_cwds()`: a session resumed since the rows were built still says "done"
    or `noproc` (waits for an answer without a process), and with the official list unknown a `noproc` row counts as running."""
    if not isinstance(r, dict):
        return False
    ended = r.get("state") == "done" or (r.get("noproc") is True and not lookup_unknown())
    return not ended or r.get("sid") in LV.guard_seen()[0]


def _live_in(root, gitdir, peers=()):
    """[{sid, mbox, project}] of live sessions in work folder `root`, in another folder on the same `gitdir` or in one of
    `peers` (every CLI row; state other than "done" = live, "unknown" included) plus running Claude processes there.
    None = unknown (no fresh rows, no process list, a folder that cannot be compared, `peers` None)."""
    # ⚠Not by folder alone: a copied `--separate-git-dir` checkout shares HEAD with its original
    def hit(p):
        return any(_same(p, f) or _uses(p, g) for f, g in places)
    root = _real(root)
    if peers is None:
        return None
    places = [(root, gitdir)] + list(peers)
    try:
        rows, fresh = sessions_cached(wait=LIVE_WAIT_S)
        cw = live_cwds()
        if not fresh or cw is None or not root:    # ⚠not fresh = [] after a start, never «no sessions»
            return None
        out = [{"sid": r.get("sid") or "", "mbox": r.get("mbox") or "", "project": r.get("project") or ""}
               for r in rows if _open(r) and _row_in(r, hit)]
        if not out:
            more = _unlisted(rows)
            if more is None:
                return None
            if any(_cwd_in(k, hit) for k in list(cw) + more):
                out.append({"sid": "", "mbox": "", "project": folder_name(root)})
    except Exception:
        return None
    return out
