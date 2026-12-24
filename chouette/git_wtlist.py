"""Work folders of a repo from `git worktree list` (Branches tab, branch operations)."""
import os
import stat
import subprocess

from chouette.git_filters import _line_of
from chouette.ident import _disk_name, _git_walk


WT_MAX = 40


def _is_gitdir(d):
    """`d` is a git dir itself, not a checkout: git printed it because its name does not end in `/.git`."""
    return (not os.path.lexists(os.path.join(d, ".git")) and os.path.isfile(os.path.join(d, "HEAD"))
            and os.path.isdir(os.path.join(d, "objects")) and os.path.isdir(os.path.join(d, "refs")))


def _points_at(d, gitdir):
    """The regular file `d/.git` names `gitdir` itself. ⚠Raises OSError/ValueError."""
    p = os.path.join(d, ".git")
    if not stat.S_ISREG(os.lstat(p).st_mode):
        return False
    line = _line_of(p)
    return line.startswith("gitdir: ") and os.path.samefile(os.path.join(d, line[8:]), gitdir)


def _main_dir(run, cwd, first):
    """Main checkout (realpath) of the git dir `first`, or "" when it is not provable."""
    try:
        # ⚠Not `--local` from cwd (a linked tree misses a key in the main `config.worktree`), not `-C first`
        # (with safe.bareRepository=explicit git skips the repo config there and a set key reads as unset)
        r = run(["--git-dir=" + first, "config", "--null", "--get", "core.worktree"])
        if r.returncode == 0:
            v = r.stdout[:-1] if r.stdout.endswith("\0") else r.stdout
            if not v or v[:2].replace("\\", "/") == "//":     # a network path is never looked up
                return ""
            d = os.path.realpath(os.path.join(first, v))
        elif r.returncode == 1:                               # unset: `--separate-git-dir`
            d = os.path.realpath(_git_walk(os.path.realpath(cwd)) or first)
        else:
            return ""
        # ⚠The repo's config only proposes a folder; the folder's own `.git` file must name this git dir
        if not _points_at(d, first):
            return ""
        # ⚠Config and cwd may spell the folder in another letter case; sessions link by the on-disk name git prints
        r = run(["-C", d, "rev-parse", "--show-toplevel"])
        top = os.path.realpath(r.stdout.rstrip("\r\n")) if r.returncode == 0 and r.stdout.strip() else ""
        return top if top and os.path.samefile(top, d) and _points_at(top, first) else ""
    except (OSError, ValueError, subprocess.SubprocessError):
        return ""                 # ⚠a timeout is unknown, never «unset»


def _worktrees(run, cwd):
    """`git worktree list --porcelain` -> ([{path, head, branch, main, detached}], held). The first entry is the main
    checkout; when its folder is unknown it is left out and `held` is its branch ("" = detached), else `held` is None.
    ⚠Paths are realpath'd — session roots (`_wt_of`) are realpath'd too, so /tmp vs /private/tmp still match. git keeps
    the spelling a linked folder was added with, so a folder renamed in letter case only takes its on-disk name."""
    try:
        r = run(["worktree", "list", "--porcelain"])
        if r.returncode != 0:
            return [], None
    except (OSError, subprocess.SubprocessError):
        return [], None           # git missing/timeout/slot busy: graph shows without worktrees
    out, cur, first = [], None, None
    for line in r.stdout.splitlines() + [""]:
        if line.startswith("worktree "):
            cur = {"path": _disk_name(os.path.realpath(line[9:].strip())), "head": "", "branch": "",
                   "main": not out, "detached": False}
            first = first or cur
        elif cur is None:
            continue
        elif line.startswith("HEAD "):
            cur["head"] = line[5:].strip()[:7]
        elif line.startswith("branch "):
            b = line[7:].strip()
            cur["branch"] = b[11:] if b.startswith("refs/heads/") else b
        elif line == "detached":
            cur["detached"] = True
        elif line == "bare":
            cur["bare"] = True
        elif line == "prunable" or line.startswith("prunable "):
            cur["prunable"] = True        # dead dir (e.g. cleaned /tmp scratchpad) - not a work unit; read-only, no prune
        elif not line.strip():
            if not cur.get("bare") and not cur.get("prunable"):
                out.append(cur)
            cur = None
            if len(out) >= WT_MAX:
                break
    if out and out[0] is first and _is_gitdir(first["path"]):
        first["path"] = _main_dir(run, cwd, first["path"])
        if not first["path"]:
            return out[1:], first["branch"]     # ⚠never an entry with path "": every folder would match it
    return out, None
