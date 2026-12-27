"""The `git commit` in a Bash command, its records, and their match to `git log` (for `commit_link`).
⚠Only dir, subject, sha and time leave this module, never the command. Never imports `commit_link`."""
import os
import re
from chouette.gitinfo import _git_root, _wt_main

CL_CMD = 4000           # ⚠command prefix searched for `git commit`: beyond it sit heredoc documents that only quote one
CL_MATCH_S = 900        # subject fallback: tool_result may come up to this long after the commit time

_GIT_COMMIT_RE = re.compile(r"""\bgit((?:\s+(?:-C\s+(?:"[^"]*"|'[^']*'|[^\s;&|]+)|-c\s+\S+|--[\w-]+(?:=\S+)?))*)\s+commit\b""")
_C_RE = re.compile(r"""-C\s+("[^"]*"|'[^']*'|[^\s;&|]+)""")
_CD_RE = re.compile(r"""(?:^|[;&|(\n])\s*cd\s+("[^"]*"|'[^']*'|[^\s;&|)]+)""")
_OUT_RE = re.compile(r"^\[([^\]\n]+?) ([0-9a-f]{7,40})\] ?(.*)$", re.M)
_HEREDOC_RE = re.compile(r"""<<-?\s*(['"]?)(\w+)\1[^\n]*\n(.*?)(?:\n\s*\2\s*(?:\n|$)|$)""", re.S)
_MSG_RE = re.compile(r"""(?:^|\s)(?:-[a-zA-Z]*m|--message)(?:\s+|=)("(?:[^"\\]|\\.)*"|'[^']*'|[^\s;&|]+)""")
_NOTHING = ("nothing to commit", "no changes added to commit", "nothing added to commit")


def _unq(s):
    if len(s) >= 2 and s[0] == s[-1] == "'":
        return s[1:-1]
    if len(s) >= 2 and s[0] == s[-1] == '"':
        return re.sub(r'\\(["\\$`])', r"\1", s[1:-1])
    return s


def _abs(p, cwd):
    p = os.path.expanduser(_unq(p))
    return os.path.normpath(p if os.path.isabs(p) else os.path.join(cwd or "/", p))


def _subject(rest):
    """First line of the commit message in the command after `commit` ('' if none)."""
    hd = _HEREDOC_RE.search(rest)
    if hd and re.search(r"(?:-F\s*-|--file[=\s]-|\$\(cat)", rest[:hd.start() + 2]):
        body = hd.group(3)
    else:
        m = _MSG_RE.search(rest)
        if not m:
            return ""
        body = _unq(m.group(1))
    for ln in body.split("\n"):
        if ln.strip():
            return ln.strip()[:200]
    return ""


def _main_checkout_of(d):
    """Main checkout path for a dir (worktrees fold into their main repo), realpath'd."""
    if not d:
        return ""
    root = _git_root(d) or ""
    k = (_wt_main(root) or root) if root else d
    i = k.find("/.claude/worktrees/")
    if i > 0:
        k = k[:i]                    # deleted worktree: fall back to the path shape
    try:
        return os.path.realpath(k)
    except (OSError, ValueError):
        return k                     # NUL byte / unresolvable path: the raw key still groups


def _tool_text(c):
    if isinstance(c, list):
        c = "\n".join(str(b.get("text") or "") for b in c if isinstance(b, dict))
    return c if isinstance(c, str) else ""


def _cl_target(cmd, cwd):
    """[dir, subject] of the `git commit` in a Bash call, None without one: all that waits for the result, never the command."""
    cmd = (cmd or "")[:CL_CMD]
    m = _GIT_COMMIT_RE.search(cmd)
    if not m:
        return None
    c = _C_RE.search(m.group(1) or "") or ([None] + list(_CD_RE.finditer(cmd[:m.start()])))[-1]   # -C, else the last cd
    return [_abs(c.group(1), cwd) if c else (cwd or ""), _subject(cmd[m.end():])]


def _cl_records(d, sj, out, err, ts):
    """Commit records from one Bash result: [{sha, subj, ts, dir, rk}] (sha '' = match by subject later)."""
    rk = _main_checkout_of(d)
    hits = _OUT_RE.findall(out or "")
    if hits:
        return [{"sha": s[:7], "subj": x.strip()[:200], "ts": ts, "dir": d, "rk": rk} for _b, s, x in hits]
    low = (out or "").lower()
    if err or any(x in low for x in _NOTHING):
        return []
    return [{"sha": "", "subj": sj, "ts": ts, "dir": d, "rk": rk}] if sj else []


def _cl_match(recs, commits, want, rk):
    """{sha: rec}. Exact sha7 from `[branch sha]` output first; else same repo + same subject + tool_result within
    CL_MATCH_S after the commit time (closest wins, each record used once)."""
    by = {}
    for r in recs:
        if r.get("sha"):
            o = by.get(r["sha"])
            if o is None or r["ts"] > o["ts"]:
                by[r["sha"]] = r
    info = {c[0]: c for c in commits}
    free = [r for r in recs if not r.get("sha") and r.get("rk") == rk]
    used, out = set(), {}
    for s in want:
        r = by.get(s[:7])
        if r is not None:
            out[s] = r
            continue
        c = info.get(s[:7])
        if not c:
            continue
        best, bd = None, None
        for i, x in enumerate(free):
            if i in used or not x.get("subj") or not (c[2] == x["subj"] or c[2].startswith(x["subj"])):
                continue
            dt = (x.get("ts") or 0) - c[1]
            # dt = record ts - commit time; ⚠ rank records at/after the commit first, then by |dt| —
            # plain min(dt) let a negative dt (an earlier same-subject commit's record) win.
            k = (dt < 0, abs(dt))
            if -60 <= dt <= CL_MATCH_S and (bd is None or k < bd):
                best, bd = i, k
        if best is not None:
            used.add(best)
            out[s] = free[best]
    return out
