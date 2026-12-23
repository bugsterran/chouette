"""Work folders of a repo from `git worktree list` (Branches tab, branch operations)."""
import os
import subprocess


WT_MAX = 40


def _worktrees(run):
    """`git worktree list --porcelain` -> [{path, head, branch, main, detached}]. First entry is the main checkout.
    ⚠Paths are realpath'd — session roots (`_wt_of`) are realpath'd too, so /tmp vs /private/tmp still match."""
    try:
        r = run(["worktree", "list", "--porcelain"])
        if r.returncode != 0:
            return []
    except (OSError, subprocess.SubprocessError):
        return []                 # git missing/timeout/slot busy: graph shows without worktrees
    out, cur = [], None
    for line in r.stdout.splitlines() + [""]:
        if line.startswith("worktree "):
            cur = {"path": os.path.realpath(line[9:].strip()), "head": "", "branch": "",
                   "main": not out, "detached": False}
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
    return out
