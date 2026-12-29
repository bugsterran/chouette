"""Branches tab git writes (feature `gitops`): POST /api/git/op preview (`dry`) and run.

Flow: allow-listed repo (`_branch_ok`) -> work folder must be one of the repo's worktrees -> repo-local config gate ->
`git_ops.build()` -> op checks -> token (op, argv, folder, HEAD). Run: same token, no live session for work-folder ops
in the folder or in another one on the branch the op moves (unknown = busy), one Chouette write per common git dir, no
`index.lock`, `deny()` on the final argv, then spawn.
Every run (refusals too) appends one metadata line to DATA_DIR/gitops.jsonl. Never a shell; never stdin.
"""
import hashlib
import json
import os
import signal
import stat
import subprocess
import threading
import time

from chouette.config import DATA_DIR, read_bytes
from chouette.bus import _atomic_write
from chouette.redact import redact
from chouette import live as LV
from chouette.live import live_cwds
from chouette.gitinfo import GIT_VERSION_TEXT, SHA_HEX_RE, _git_run, _wt_of, git_tops, git_write_argv, git_write_env
from chouette.git_filters import _line_of
from chouette import git_wtlist
from chouette.git_wtlist import _worktrees
from chouette.sessions import sessions_cached
from chouette.git import _branch_ok, branch_cache_drop
from chouette import git_ops as G
from chouette.ident import _disk_name, folder_name

LOG_PATH = os.path.join(DATA_DIR, "gitops.jsonl")
LOG_KEEP = 2000
T_LOCAL, T_NET = 30, 90           # seconds; past it the process group is killed (outcome "timeout")
T_READ = 10
LIVE_WAIT_S = 3                   # wait for a session list when the last one is too old or there is none yet
TAIL_MAX = 2000
PATH_MAX = 1024
_LOCKS = {}                       # common git dir (st_dev, st_ino) -> Lock (one Chouette write per repo, from any work folder)
_LOCKS_GUARD = threading.Lock()
_LOG_LOCK = threading.Lock()
_POP_CONFLICT = {}                # work folder -> HEAD sha when our own `stash pop` conflicted on a clean tree


class _Stop(Exception):
    def __init__(self, code, out):
        Exception.__init__(self, out.get("err"))
        self.code, self.out = code, out


def _refuse(why, code=400, **extra):
    raise _Stop(code, dict({"ok": False, "err": why}, **extra))


def _read(d, args, timeout=T_READ):
    """Read-only git in `d` (safe opts, shared slot). ⚠Raises TimeoutExpired/OSError."""
    return _git_run(d, args, timeout)


def _ok(d, args):
    return _read(d, args).returncode == 0


def _out(d, args):
    r = _read(d, args)
    return r.stdout if r.returncode == 0 else None


# ── work folder, config gate, op checks ─────────────────────────────────────

def _folder(req, op):
    """(work folder realpath, main checkout realpath or "", worktrees, branch of an unlisted main or None).
    Folder = `wt` for work-folder ops, else the repo."""
    repo = req.get("repo")
    if not isinstance(repo, str) or not os.path.isabs(repo) or "\0" in repo or len(repo) > PATH_MAX:
        _refuse("repo required")
    if not _branch_ok(repo):
        _refuse("not allowed", 403)
    if not G.version_ok(GIT_VERSION_TEXT):
        _refuse("git 2.24 or newer required")
    wts, held = _worktrees(lambda a: _read(repo, a), repo)
    if not wts and held is None:
        _refuse("not a git repo")
    paths = [w["path"] for w in wts]
    wt = req.get("wt") if (op == "state" or G.OPS[op]["r3"]) and req.get("wt") else repo
    if not isinstance(wt, str) or not os.path.isabs(wt) or "\0" in wt or len(wt) > PATH_MAX:
        _refuse("bad work folder")
    d = _disk_name(os.path.realpath(wt))      # ⚠as `_worktrees` spells its paths, else an old spelling is refused
    if d not in paths:
        # ⚠A session cwd is often a subfolder: resolve its top level, but run git only inside a known worktree
        if not any(d.startswith(p.rstrip(os.sep) + os.sep) for p in paths):
            _refuse("work folder is not a worktree of this repo")
        top = _out(d, ["rev-parse", "--show-toplevel"])
        d = os.path.realpath(top.strip()) if top and top.strip() else ""
        if d not in paths:
            _refuse("work folder is not a worktree of this repo")
    return d, next((w["path"] for w in wts if w["main"]), ""), wts, held


def _gate(d):
    """Remote names from repo-local config; refuses a repo whose local config would make git run a program."""
    txt = _out(d, ["config", "--local", "--null", "--list"])
    if txt is None:
        _refuse("repo config unreadable")
    keys = G.local_exec_keys(txt)
    # ⚠Any spelling of the key (true/yes/on/1) enables it: scan the worktree file whenever the key is present
    if "\0extensions.worktreeconfig\n" in "\0" + txt.lower():
        wtxt = _out(d, ["config", "--worktree", "--null", "--list"])
        if wtxt is None:
            _refuse("worktree config unreadable")
        keys = sorted(set(keys) | set(G.local_exec_keys(wtxt)))
    if keys:
        _refuse("repo-local config runs programs; run this in a terminal", keys=keys[:20])
    rems = []
    for rec in txt.split("\0"):
        k = rec.split("\n", 1)[0]
        if k.lower().startswith("remote.") and k.lower().endswith(".url"):
            rems.append(k[7:-4])
    return rems


def _own_tree(d):
    """Refuse when git would write files in a folder other than `d` (core.worktree in any config file of the repo)."""
    # ⚠Not --show-toplevel: a path compare breaks on letter case and trailing blanks. Empty prefix = `d` is the top.
    if _out(d, ["rev-parse", "--is-inside-work-tree", "--show-prefix"]) != "true\n\n":
        _refuse("git would write outside this work folder (check core.worktree in the repo config); run this in a terminal")


def _exists(d, ref):
    return _ok(d, ["rev-parse", "-q", "--verify", ref])


def _commit_ok(d, rev):
    return _ok(d, ["rev-parse", "-q", "--verify", rev + "^{commit}"])   # rev passed git_ops.rev_ok: no leading "-"


def _new_branch(d, name):
    if not _ok(d, ["check-ref-format", "--branch", name]):
        _refuse("bad branch name")
    if _exists(d, "refs/heads/" + name):
        _refuse("branch exists")


def _lfs(d, gitdirs):
    try:
        txt = read_bytes(os.path.join(d, ".gitattributes"), head=200_000).decode("utf-8", "replace")
    except OSError:
        txt = ""                  # no .gitattributes: not LFS by attributes
    return "filter=lfs" in txt or any(os.path.isdir(os.path.join(g, "lfs")) for g in gitdirs)


def _check(op, p, d, wts, held, gitdirs):
    """Per-op checks that need the repo; raises _Stop."""
    if op == "create":
        _new_branch(d, p["name"])
        if not _commit_ok(d, p["start"]):
            _refuse("start not found")
    elif op == "delete":
        if not _exists(d, "refs/heads/" + p["name"]):
            _refuse("no such branch")
        if p["name"] in [w.get("branch") for w in wts] + [held]:
            _refuse("branch is checked out in a worktree")
        got = _out(d, ["for-each-ref", "--merged=HEAD", "--format=%(refname)", "refs/heads/" + p["name"]]) or ""
        if "refs/heads/" + p["name"] not in got.split("\n"):
            _refuse("branch is not merged into HEAD")
    elif op == "tag":
        if not _ok(d, ["check-ref-format", "refs/tags/" + p["name"]]) or _exists(d, "refs/tags/" + p["name"]):
            _refuse("bad or existing tag name")
        if not _commit_ok(d, p["target"]):
            _refuse("target not found")
    elif op == "push":
        _check_push_url(p, d)
        _check_push(p, d, gitdirs)
    else:
        _check_r3(op, p, d)


def _check_push(p, d, gitdirs):
    if _lfs(d, gitdirs):
        _refuse("LFS repo: push from a terminal")
    if p.get("tag"):
        if not _exists(d, "refs/tags/" + p["tag"]):
            _refuse("no such tag")
        return
    if not _exists(d, "refs/heads/" + p["branch"]):
        _refuse("no such branch")
    if not _ok(d, ["check-ref-format", "--branch", p.get("dst") or p["branch"]]):
        _refuse("bad target branch name")


def _check_push_url(p, d):
    """The resolved push URL (insteadOf applied) must be a network remote; a local repo would run its own hooks."""
    url = _out(d, ["remote", "get-url", "--push", p["remote"]])
    if not G.push_url_ok(url):
        _refuse("push to a local path or file:// remote is not offered; push from a terminal")


def _check_r3(op, p, d):
    if op == "switch":
        if p.get("track"):
            _new_branch(d, p["name"])
            if not _exists(d, "refs/remotes/" + p["track"]):
                _refuse("no such remote branch")
        elif not _exists(d, "refs/heads/" + p["name"]):
            _refuse("no such branch")
    elif op in ("merge", "rebase"):
        ref = p["ref"] if op == "merge" else p["upstream"]
        if not _commit_ok(d, ref):
            _refuse("ref not found")
        if op == "rebase":
            rng = ref + "..HEAD"
            mine = _out(d, ["rev-list", "--count", rng])
            local = _out(d, ["rev-list", "--count", rng, "--not", "--remotes"])
            if mine is None or local is None or mine.strip() != local.strip():
                _refuse("rebase would rewrite pushed commits")
    elif op == "pull":
        if not _ok(d, ["rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}"]):
            _refuse("no upstream branch")
    elif op == "stash" and p.get("action") == "pop":
        if not _exists(d, "refs/stash"):
            _refuse("no stash entry")
        if _out(d, ["status", "--porcelain", "-uno"]) != "":
            _refuse("work folder has changes")
    elif op == "abort":
        st = op_state(d)
        if not st or st.get(p["kind"]) is not True:
            _refuse("nothing to abort")
        if p["kind"] == G.ABORT_KINDS[2] and _POP_CONFLICT.get(d) != _head(d):
            _refuse("not a Chouette stash pop; resolve it in the session")


def _head(d):
    return (_out(d, ["rev-parse", "-q", "--verify", "HEAD"]) or "").strip()


def _gitdirs(d):
    """(gitdir, common dir) absolute; [] when git does not answer."""
    out = _out(d, ["rev-parse", "--absolute-git-dir", "--git-common-dir"])
    ls = (out or "").split("\n")
    if len(ls) < 2 or not ls[0]:
        return []
    return [ls[0], os.path.normpath(os.path.join(d, ls[1]))]


def _one_repo(repo, d, common):
    """Refuse when git in `d` writes the refs of another repo than `repo` (a `commondir` file inside its git dir)."""
    repo = os.path.realpath(repo)
    if repo == d:
        return
    try:
        same = os.path.samefile(_gitdirs(repo)[1], common)
    except (OSError, ValueError, IndexError, subprocess.SubprocessError):
        same = False              # not comparable
    if not same:
        _refuse("work folder is not a worktree of this repo")


def op_state(d):
    """In-progress merge/rebase/stash-pop conflict of a work folder; unmerged None = unknown. None outside git."""
    gds = _gitdirs(d)
    if not gds:
        return None
    gd = gds[0]
    merge = os.path.isfile(os.path.join(gd, "MERGE_HEAD"))
    rebase = os.path.isdir(os.path.join(gd, "rebase-merge")) or os.path.isdir(os.path.join(gd, "rebase-apply"))
    um = _out(d, ["ls-files", "-u", "-z"])
    n = None if um is None else len({rec.split("\t", 1)[-1] for rec in um.split("\0") if "\t" in rec})
    pop = None if n is None else (n > 0 and not merge and not rebase)
    return dict(zip(G.STATE_KEYS, (merge, rebase, pop)), unmerged=n)


# ── live sessions (fail closed) ─────────────────────────────────────────────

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


def _branches(w, gitdir):
    """Branches the work folder `w` (a `_worktrees` entry) stands on: the checked-out one, and in a rebase (HEAD is
    detached) the one being rebased. Empty = detached. ⚠Raises OSError/ValueError when that cannot be read."""
    if not w["branch"] and not w["detached"]:
        raise ValueError("HEAD unreadable")
    out = {w["branch"]}
    for n in ("rebase-merge", "rebase-apply"):
        p = os.path.join(gitdir, n)
        try:
            b = read_bytes(os.path.join(p, "head-name"), head=4096).decode("utf-8", "replace").strip()
        except (FileNotFoundError, NotADirectoryError):
            if os.path.isdir(p) and not os.path.isfile(os.path.join(p, "applying")):     # `applying` = git am: HEAD stays
                raise ValueError("rebase without head-name")
            continue
        if b.startswith("refs/"):
            out.add(b[11:] if b.startswith("refs/heads/") else b)
        elif b != "detached HEAD":
            raise ValueError("bad head-name")
    # ⚠Letter case: on a case-insensitive disk `Main` and `main` are one ref file
    return {b.casefold() for b in out if b}


def _peers(c):
    """(folder or "", git dir) of every other work folder whose HEAD moves with the branch op `c` moves; None = unknown."""
    if c["op"] not in ("merge", "pull", "rebase") and c["tail"] != ["rebase", "--abort"]:
        return []
    wts, held, common = c["wts"], c["held"], c["common"]
    if len(wts) + (held is not None) >= git_wtlist.WT_MAX:
        return None               # ⚠the list may be cut
    try:
        mine = _branches(next(w for w in wts if w["path"] == c["dir"]), c["gitdir"])
        if not mine:
            return []
        rest = []
        for w in wts:
            try:
                g = _dot_git(w["path"])
            except (FileNotFoundError, NotADirectoryError):
                g = None          # a locked folder that is gone stays listed; its git dir is added below
            if g is not None and w["path"] != c["dir"]:
                rest.append((w, w["path"], g))
        if held is not None:
            sha = read_bytes(os.path.join(common, "HEAD"), head=80).strip()
            rest.append(({"branch": held, "detached": bool(SHA_HEX_RE.fullmatch(sha.decode("ascii", "replace")))}, "", common))
        out = [(p, g) for w, p, g in rest if _branches(w, g) & mine]
        seen = [os.stat(g) for g in [c["gitdir"]] + [g for _w, _p, g in rest]]
        links = os.path.join(common, "worktrees")
        # ⚠A linked folder moved with `mv` is prunable (not listed) or missing at its listed path, yet git still works in it
        for n in os.listdir(links) if os.path.isdir(links) else ():
            st = os.stat(os.path.join(links, n))
            if not any(os.path.samestat(st, x) for x in seen):
                out.append(("", os.path.join(links, n)))
        return out
    except (OSError, ValueError, StopIteration):
        return None


def _cwd_in(c, hit):
    """A session or process working in `c` is in a folder `hit` accepts."""
    if not isinstance(c, str) or not c:
        return False
    w = _wt_of(c)
    # ⚠`_wt_of` alone stops at an empty `.git` that git walks past, and climbs a symlink by its name
    return bool(w and hit(w.get("root"))) or any(hit(t) for t in git_tops(c))


def _row_in(r, hit):
    wt = r.get("wt")
    for x in [wt.get("root") if isinstance(wt, dict) else None] + list(r.get("repos") or ()):
        if hit(x) or (isinstance(x, str) and os.path.exists(x) and any(hit(t) for t in git_tops(x))):
            return True
    return _cwd_in(r.get("cwd"), hit)


def _unlisted(rows):
    """Folders of running Claude sessions without an open row in `rows` (built up to 60 s ago, `sessions()` caps them).
    None = such a session cannot be located. ⚠After `live_cwds()`: it fills the ids and leaves these folders out."""
    lost = set(LV._live_sids[1]) - {r.get("sid") for r in rows if isinstance(r, dict) and r.get("state") != "done"}
    out, view, snap, cwds = [], (LV.agent_view() or {}) if lost else {}, LV._ps_snap() if lost else (), LV._live_pid_cwd[1]
    for s in lost:
        got = [x["cwd"] for x in view.values() if isinstance(x, dict) and x.get("sessionId") == s and x.get("cwd")]
        # ⚠A `claude -c` argv names no id: any of those processes may be this session
        got += [cwds[p] for p, _pp, cmd in snap if p in cwds and (s in cmd or LV._CONT_ARG_RE.search(cmd))]
        if not got:
            return None
        out += got
    return out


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
               for r in rows if isinstance(r, dict) and r.get("state") != "done" and _row_in(r, hit)]
        if not out:
            more = _unlisted(rows)
            if more is None:
                return None
            if any(_cwd_in(k, hit) for k in list(cw) + more):
                out.append({"sid": "", "mbox": "", "project": folder_name(root)})
    except Exception:
        return None
    return out


# ── plan / run ──────────────────────────────────────────────────────────────

def _params(req):
    return {k: v for k, v in req.items() if k not in ("op", "repo", "wt", "dry", "token")}


def _prepare(req):
    """Validated context for an op; raises _Stop."""
    if not isinstance(req, dict):
        _refuse("body must be an object")
    op = req.get("op")
    if not isinstance(op, str) or (op not in G.OPS and op != "state"):
        _refuse("unknown op")
    d, main, wts, held = _folder(req, op)
    if op == "state":
        return {"op": op, "dir": d}
    rems = _gate(d)
    if G.OPS[op]["r3"]:
        _own_tree(d)
    try:
        tail = G.build(op, _params(req), rems)
    except G.Refused as e:
        _refuse(str(e))
    gds = _gitdirs(d)
    if not gds:
        _refuse("not a git repo")
    _one_repo(req["repo"], d, gds[1])
    _check(op, _params(req), d, wts, held, gds)
    head = _head(d)
    tok = hashlib.sha256(json.dumps([op, tail, d, head]).encode("utf-8")).hexdigest()
    return {"op": op, "dir": d, "main": main, "tail": tail, "head": head, "token": tok, "gitdir": gds[0],
            "common": gds[1], "wts": wts, "held": held, "repo": req["repo"], "r3": G.OPS[op]["r3"], "net": G.OPS[op]["net"]}


def plan(req):
    """dry: {ok, cmd, target, live, token, r3}; live None = unknown (the UI offers «Ask the session», never Run)."""
    c = _prepare(req)
    if c["op"] == "state":
        return 200, dict(op_state(c["dir"]) or {}, ok=True)
    return 200, {"ok": True, "op": c["op"], "cmd": G.display(c["dir"], c["tail"]), "target": c["dir"],
                 "live": _live_in(c["dir"], c["gitdir"], _peers(c)), "token": c["token"], "r3": c["r3"]}


def _lock(common):
    """The lock of a common git dir. ⚠By inode: a path can differ in case, links or short names."""
    try:
        st = os.stat(common)
    except OSError:
        _refuse("not a git repo")
    key = (st.st_dev, st.st_ino)
    with _LOCKS_GUARD:
        return _LOCKS.setdefault(key, threading.Lock())


def _final_argv(d, tail):
    """git_write_argv + second check: the prefix is exactly the writer's and the tail passes deny()."""
    extra = G.PUSH_OPTS if tail[:1] == ["push"] else ()
    argv, pre = git_write_argv(d, tail, extra), git_write_argv(d, [], extra)
    if argv[:len(pre)] != pre or argv[len(pre):] != tail:
        _refuse("argv mismatch", 500)
    why = G.deny(argv[len(pre):])
    if why:
        _refuse(why)
    return argv


def _spawn(argv, timeout):
    """(rc or None on timeout, stderr+stdout text). No shell, stdin closed, own process group (killed on timeout)."""
    env = git_write_env()
    env.update(GIT_TERMINAL_PROMPT="0", GIT_EDITOR=":", GIT_SEQUENCE_EDITOR=":", GIT_MERGE_AUTOEDIT="no")
    p = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env,
                         start_new_session=True)
    try:
        out, err = p.communicate(timeout=timeout)
        rc = p.returncode
    except subprocess.TimeoutExpired:
        try:                      # ⚠the group too: ssh/credential children would otherwise outlive git
            if hasattr(os, "killpg"):
                os.killpg(p.pid, signal.SIGKILL)
            else:
                p.kill()
        except OSError:
            p.kill()
        out, err = p.communicate()
        rc = None
    return rc, (err or b"").decode("utf-8", "replace") + (out or b"").decode("utf-8", "replace")


def _log(e):
    """Append one line to LOG_PATH keeping the newest LOG_KEEP (metadata: argv tail with messages as lengths)."""
    line = json.dumps(e, ensure_ascii=False)
    with _LOG_LOCK:
        try:
            with open(LOG_PATH, encoding="utf-8") as f:
                old = f.read().splitlines()
        except OSError:
            old = []
        keep = (old + [line])[-LOG_KEEP:]
        try:
            _atomic_write(LOG_PATH, ("\n".join(keep) + "\n").encode("utf-8"))
        except OSError:
            return False
    return True


def _exec(c):
    """Run a prepared op under the repo lock -> (code, out, outcome)."""
    lk = _lock(c["common"])
    if not lk.acquire(False):
        _refuse("another Chouette git operation is running on this repo", 409)
    try:
        if os.path.exists(os.path.join(c["gitdir"], "index.lock")):
            _refuse("index.lock present: git is busy in this folder", 409)
        argv = _final_argv(c["dir"], c["tail"])
        rc, text = _spawn(argv, T_NET if c["net"] else T_LOCAL)
    finally:
        lk.release()
    out = {"ok": rc == 0, "rc": rc, "tail": redact(text)[:TAIL_MAX]}
    outcome = "ok" if rc == 0 else "timeout" if rc is None else "error"
    if rc != 0 and c["r3"]:
        st = op_state(c["dir"])
        out["state"] = st
        if st and (any(st.get(k) for k in G.STATE_KEYS) or (st.get("unmerged") or 0) > 0):
            out["conflict"], outcome = True, "conflict"
            if c["op"] == "stash" and st.get(G.STATE_KEYS[2]):
                _POP_CONFLICT[c["dir"]] = c["head"]
    if rc == 0:
        if c["r3"]:
            _POP_CONFLICT.pop(c["dir"], None)
        for k in {c["repo"], c["dir"], c["main"]}:
            branch_cache_drop(k)
    return 200, dict(out, outcome=outcome), outcome


def run(req):
    """dry:false: token must match the preview; work-folder ops refuse a live or unknown session (409 busy)."""
    t0, c = time.time(), None
    entry = {"t": int(t0), "op": str(req.get("op"))[:20] if isinstance(req, dict) else "", "root": "", "argv": [],
             "rc": None, "ms": 0, "outcome": "refused", "why": ""}
    try:
        c = _prepare(req)
        entry.update(root=c["dir"], argv=G.log_tail(c.get("tail") or []))
        if c["op"] == "state":
            return 200, dict(op_state(c["dir"]) or {}, ok=True)
        if req.get("token") != c["token"]:
            _refuse("moved", 409)
        if c["r3"]:
            live = _live_in(c["dir"], c["gitdir"], _peers(c))
            if live is None or live:
                _refuse("busy", 409, busy=live)
        code, out, entry["outcome"] = _exec(c)
        entry["rc"] = out.get("rc")
        return code, out
    except _Stop as e:
        entry["why"] = str(e.out.get("err"))[:200]
        return e.code, e.out
    finally:
        if not (c and c["op"] == "state"):
            entry["ms"] = int((time.time() - t0) * 1000)
            _log(entry)


def handle(req):
    """POST /api/git/op body -> (code, out). `dry` must be a bool (true = preview, false = run); op "state" needs none."""
    dry = req.get("dry") if isinstance(req, dict) else None
    if isinstance(req, dict) and req.get("op") == "state":
        dry = True                # read-only: no preview/run split
    if not isinstance(dry, bool):
        return 400, {"ok": False, "err": "dry must be true or false"}
    if not dry:
        return run(req)
    try:
        return plan(req)
    except _Stop as e:
        return e.code, e.out
