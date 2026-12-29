"""Git basics shared below the session layer: repo root, branch state, session repos, worktrees."""
import contextlib
import os
import re
import subprocess
import threading
import time
from chouette.warn import warn_once
from chouette.ident import _disk_name, _git_walk
from chouette.memo import BoundedMemo
from chouette import git_filters
from chouette.tool_paths import (_Card, _path_re, _tool_inputs,  # noqa: F401 (pi_* re-exported)
                              pi_abs_path, pi_child_edits, pi_edit_path)


_git_cache = {}                 # cwd -> (lookup time, marker, TTL for this entry)
# ★The unpushed count is already in the `status --branch` header — `## main...origin/main [ahead 3, behind 1]`.
#   No need for a separate `rev-list --count @{u}..HEAD` (measured 2026-09-21: across 16 repo states
#   — ahead · ahead+behind · no upstream · detached · worktree (.git is a file) · bare · non-repo — both methods'
#   output matched everywhere). Forks per session go 2 → 1.
_AHEAD_RE = re.compile(r"\[(?:[^\]]*?\bahead (\d+))")
# The same header names the checked-out branch. The transcript `gitBranch` is stale after a session leaves an
# isolation worktree (it keeps `worktree-agent-<id>`), so the row prefers this live name; detached -> "".
_git_branch_cache = {}          # cwd -> branch from the last successful `status --branch` ("" = detached / unknown)
_BRANCH_RE = re.compile(r"^## (?:No commits yet on |Initial commit on )?(.+?)(?:\.\.\.\S+)?(?: \[[^\]]*\])?$")
# ★A cwd that is not a git repo is **not re-asked every time** (⚠`.mailbox-mcp` itself is one).
#   It was forking every 20 s only to get 128 and discard it. Not permanent, since `git init` may come later.
GIT_NOREPO_TTL = 300
SHA_HEX_RE = re.compile(r"^[0-9a-fA-F]{4,64}$")   # user-supplied commit id (4-64 hex, either case; a full SHA-256 id is 64)


# ★One cap on concurrent git processes for every viewer path (tabs, rapid clicks, warm-ups).
# ⚠A wait past GIT_WAIT_S raises TimeoutExpired, so callers' existing "timeout" handling applies unchanged.
GIT_MAX_PROCS = 3
GIT_WAIT_S = 10
_GIT_SEM = threading.BoundedSemaphore(GIT_MAX_PROCS)
_SLOT_CMD = "git (slot wait)"   # TimeoutExpired.cmd of a slot miss (vs. a git process timeout)


@contextlib.contextmanager
def _git_slot(wait=None):
    """Hold one git slot; raises subprocess.TimeoutExpired if none frees within `wait` (default GIT_WAIT_S)."""
    wait = GIT_WAIT_S if wait is None else wait
    sem = _GIT_SEM
    if not sem.acquire(timeout=wait):
        raise subprocess.TimeoutExpired(_SLOT_CMD, wait)
    try:
        yield
    finally:
        sem.release()


def git_slot_free(wait=0.0):
    """True if a slot can be taken within `wait` (probe only; released at once). Background warm-ups skip when False."""
    sem = _GIT_SEM
    if not sem.acquire(timeout=wait):
        return False
    sem.release()
    return True


def git_write_env():
    """Environment for git writes (chouette/git_write.py) and the base of git_env.
    ★GIT_OPTIONAL_LOCKS=0: `git status` otherwise refreshes `.git/index` and takes `index.lock` in the watched repo —
    measured 2026-09-25: after a stat-dirty touch, plain status changed the index mtime; with the flag it did not.
    ⚠A poll landing during an agent's `git add`/`commit` made it fail with "index.lock: File exists". Viewer is read-only."""
    env = dict(os.environ)
    env["GIT_OPTIONAL_LOCKS"] = "0"
    return env


def git_env():
    """Environment for every git read. ⚠No lazy fetch: in a partial clone a read fetches missing objects through programs
    of the repo's config (core.sshCommand, uploadpack, credential.helper of a bundle URI). Never for writes: fetch fails.
    GIT_NO_LAZY_FETCH: git 2.45+ (and 2.39.4/2.43.4 fixes) · fetch.parallel in GIT_SAFE_OPTS: 2.29+ · no protocol: older."""
    return dict(git_write_env(), **{"GIT_NO_LAZY_FETCH": "1", "GIT_ALLOW_PROTOCOL": "none", git_filters.EMPTY_VAR: ""})


# ★Security audit 2026-09-25: the viewer runs git in repos sessions merely touched (e.g. a downloaded repo), so
#   repo-local config must not run code.
# core.quotePath=false: non-ASCII paths come out raw (not "\355..." octal) so diff headers match numstat -z paths.
GIT_SAFE_OPTS = ["-c", "core.fsmonitor=false", "-c", "core.hooksPath=/dev/null", "-c", "core.quotePath=false"]
# Worktree .gitattributes is read from the empty tree (git >= 2.40), so the user's own LFS filter never runs either;
# trade-off: LFS/eol attributes are ignored for display. ⚠Not the guard against repo-defined filters: .git/info/attributes
# is still read. git_argv empties those filters by name (git_filters).
EMPTY_TREE = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"
# ⚠A SHA-256 repo dies on the SHA-1 id («bad --attr-source»). Swap the id, never drop the flag: .gitattributes would apply.
EMPTY_TREE_256 = "6ef19b41225c5369f1c104d45d8d85efa9b057b53b14b4b9b939dd74decc5321"


def _attr_opts(version_text):
    """["--attr-source=<empty tree>"] when `git --version` output is >= 2.40, else [] (older git rejects the flag)."""
    return ["--attr-source=" + EMPTY_TREE] if _ver(version_text) >= (2, 40) else []


def _ver(text):
    m = re.search(r"(\d+)\.(\d+)", text or "")
    return (int(m.group(1)), int(m.group(2))) if m else (0, 0)


def _git_version():
    """`git --version` text, "" when git is missing or fails. Probed once at import (before tests fake subprocess)."""
    try:
        return subprocess.run(["git", "--version"], capture_output=True, text=True, timeout=5).stdout  # nosec B607 -- PATH lookup on purpose: the tool's location differs per OS
    except (OSError, subprocess.SubprocessError):
        return ""


GIT_VERSION_TEXT = _git_version()
GIT_SAFE_OPTS += _attr_opts(GIT_VERSION_TEXT)
# Writes (chouette/git_write.py): no --attr-source, since checkout/merge must apply the repo's .gitattributes (eol);
# filter/merge drivers stay safe because git_write refuses repo-local config that defines them. No submodule recursion.
# Never signs: a gpg/ssh signing program from any config level would run, and the confirm does not mention signing.
GIT_WRITE_OPTS = [o for o in GIT_SAFE_OPTS if not o.startswith("--attr-source=")] + [
    "-c", "submodule.recurse=false", "-c", "tag.gpgSign=false", "-c", "commit.gpgSign=false"]
# log.showSignature runs gpg.program; diff.submodule=diff runs a second git diff under the submodule's own config.
# ⚠fetch.parallel=-1 is invalid on purpose: the `git fetch` child of a lazy fetch dies while it reads its config, before
#   it looks at a remote or bundle URI (the protocol block comes later). No read uses the key.
GIT_SAFE_OPTS += ["-c", "log.showSignature=false", "-c", "diff.submodule=short", "-c", "fetch.parallel=-1"]


def empty_tree(cwd):
    """Id of the empty tree in the object format of cwd's repo. ⚠Raises OSError when its config cannot be read."""
    return EMPTY_TREE_256 if git_filters.local(cwd)[2] else EMPTY_TREE


def _safe_opts(sha256):
    """GIT_SAFE_OPTS, with the empty tree of a SHA-256 repo when asked."""
    return [o.replace(EMPTY_TREE, EMPTY_TREE_256) for o in GIT_SAFE_OPTS] if sha256 else GIT_SAFE_OPTS


def _ask_filters(cwd, opts):
    """Raw filter and hook key names of cwd's whole config, includes applied. ⚠Raises OSError/TimeoutExpired: never guess."""
    r = subprocess.run(["git"] + opts + ["-C", cwd, "config", "--null", "--name-only", "--get-regexp",
                                         git_filters.ASK_RE], capture_output=True, timeout=2, env=git_env())
    if r.returncode not in (0, 1):                  # 1 = no such key
        raise OSError("git config failed")
    return r.stdout


def git_argv(cwd, args):
    """Full argv for a read `git -C cwd <args>` with the safe options (every viewer git read goes through this).
    ⚠Raises OSError/TimeoutExpired when the repo's filters cannot be listed."""
    got = git_filters.local(cwd)
    opts = _safe_opts(got[2])
    off = git_filters.off_opts(cwd, lambda: _ask_filters(cwd, opts), _ver(GIT_VERSION_TEXT) >= (2, 31), got)
    return ["git"] + opts + off + ["-C", cwd] + git_filters.safe_args(args)


def git_write_argv(cwd, args, extra=()):
    """Full argv for a git write (`extra` = more -c pairs, e.g. push); ⚠called only from chouette/git_write.py."""
    return ["git"] + GIT_WRITE_OPTS + list(extra) + ["-C", cwd] + list(args)


def _git_run(cwd, args, timeout, wait=None):
    """`git -C cwd <args>` as UTF-8 text (errors replaced). Returns the CompletedProcess; ⚠raises TimeoutExpired/OSError."""
    with _git_slot(wait), git_filters.own_index(args, lambda: git_argv(cwd, _GIT_DIR), git_env()) as env:
        return subprocess.run(git_argv(cwd, args), capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=timeout, env=env)


_GIT_DIR = ["rev-parse", "--absolute-git-dir"]
GIT_COUNT_MAX = 16_000_000      # past the cap, output is only counted (for cutBytes) up to this, then git is killed


def _git_run_capped(cwd, args, timeout, cap, wait=None):
    """stdout of `git <args>` keeping at most cap+1 chars in memory; returns (text, total_chars).
    Same text as _git_run(...).stdout when total <= cap. ⚠Past GIT_COUNT_MAX, total is a lower bound.
    Raises TimeoutExpired like _git_run."""
    with _git_slot(wait), git_filters.own_index(args, lambda: git_argv(cwd, _GIT_DIR), git_env()) as env:
        p = subprocess.Popen(git_argv(cwd, args), stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True,
                             encoding="utf-8", errors="replace", env=env)
        fired = []
        t = threading.Timer(timeout, lambda: (fired.append(1), p.kill()))
        t.start()
        parts, kept, total = [], 0, 0
        try:
            while True:
                chunk = p.stdout.read(65536)
                if not chunk:
                    break
                total += len(chunk)
                if kept <= cap:
                    parts.append(chunk)
                    kept += len(chunk)
                if total > GIT_COUNT_MAX:
                    p.kill()
                    break
        finally:
            t.cancel()
            p.stdout.close()
            p.wait()
        if fired:
            raise subprocess.TimeoutExpired(p.args, timeout)
        text = "".join(parts)
        return (text if total <= cap else text[:cap + 1]), total


def _git_state(cwd, ttl=20):
    """Unpushed/dirty — the slot of Orca's git integration. **Cache and timeout are mandatory** (per-session calls slow the page)."""
    if not cwd or not os.path.isdir(cwd):
        return ""
    hit = _git_cache.get(cwd)
    if hit and time.time() - hit[0] < (hit[2] if len(hit) > 2 else ttl):
        return hit[1]
    val, keep = "", ttl
    try:
        # ⚠Poll path never waits for a slot: 1.5 s x N uncached cwds serialised state(). Slot miss -> previous value, uncached.
        r = _git_run(cwd, ["status", "--porcelain", "-uno", "--branch"], 1.5, wait=0)
        if r.returncode != 0:
            keep = GIT_NOREPO_TTL                 # not a repo — decide once and remember long
        else:
            lines = r.stdout.strip().splitlines()
            ahead = "0"
            if lines and lines[0].startswith("##"):
                m = _AHEAD_RE.search(lines[0])    # no upstream or detached ⇒ no match → 0
                ahead = m.group(1) if m else "0"
                b = _BRANCH_RE.fullmatch(lines[0])
                b = b.group(1) if b else ""
                _git_branch_cache[cwd] = "" if b.startswith("HEAD") else b   # "## HEAD (no branch)" = detached
                lines = lines[1:]
            dirty = len([x for x in lines if x])
            bits = []
            if ahead.isdigit() and int(ahead) > 0:
                bits.append(f"↑{ahead}")
            if dirty:
                bits.append(f"~{dirty}")
            val = " ".join(bits)
    except subprocess.TimeoutExpired as e:
        prev = hit[1] if hit else ""
        if e.cmd == _SLOT_CMD:
            return prev                           # no slot now — retry next poll, keep the last answer
        val, keep = prev, ttl                     # slow repo — keep the last answer, don't re-fork every poll
    except Exception:
        val, keep = "", ttl                       # not git or slow — just leave empty (no guessing)
    _git_cache[cwd] = (time.time(), val, keep)
    return val


def git_branch(cwd, fallback=""):
    """Live branch of cwd from the cached `status --branch` header; `fallback` (transcript value) only when git never answered.
    ⚠A known detached HEAD returns "" (not the fallback): the transcript would show a branch the checkout is not on."""
    _git_state(cwd)                               # cached 20 s; the header is parsed in the same call, no extra fork
    return _git_branch_cache.get(cwd, fallback or "") if cwd else (fallback or "")


# ★Subagent changes are hard for a human to review (2026-08-25) — when a session launches several agents,
#   retracing what changed in the terminal is tedious. So they open straight from the session row.
# ★One session may touch several repos (2026-08-25) — looking at cwd alone hides the other changes.
#   So **paths actually touched in the transcript** are collected and folded into git roots.
#   No config list: where a session touched is already in its trace, and hand-written lists
#   go stale. The security condition holds too — **paths never touched cannot be opened.**
_REPO_CACHE = {}          # transcript path -> (mtime, [git roots], offset, recent, cwd's own root, card-touched), LRU order (oldest first)
_REPO_CACHE_MAX = 128
# Home parent comes from expanduser (`/Users` on macOS, `/home` on Linux); on macOS the pattern is byte-identical to the old literal.
_PATH_RE = _path_re(os.path.dirname(os.path.expanduser("~")) or "/Users")
# ⚠Sessions also write `~/repo/...` and `cd repo` (relative to cwd); absolute-only matching returned [] for them.
_HOME = os.path.expanduser("~")
_TILDE_RE = re.compile(r"(?<![\w/~.-])~/[A-Za-z0-9_.\-/]+")
_CD_RE = re.compile(r"(?:^|[\s;&|(])cd\s+[\"']?([A-Za-z0-9_.~][A-Za-z0-9_.\-/]*)")


def _extra_paths(blob, cmd, cwd):
    """`~/...` paths in any field and `cd <dir>` targets in the command, kept only inside the user's home."""
    out = [_HOME + m.group(0)[1:] for m in _TILDE_RE.finditer(blob)]
    for m in _CD_RE.finditer(cmd):
        t = m.group(1)
        if t.startswith("~"):
            continue                         # `cd ~/x` is already caught by _TILDE_RE; bare `cd ~` is just home
        d = os.path.normpath(t if t.startswith("/") else os.path.join(cwd or "", t))
        if os.path.isabs(d) and os.path.isdir(d):
            out.append(d)
    home = _HOME.rstrip(os.sep) + os.sep
    return [d for d in out if os.path.normpath(d).startswith(home)]

def _rel_paths(rel, cwd):
    """cwd-relative tool paths (pi) joined to cwd, kept only inside the user's home like `_extra_paths`."""
    home = _HOME.rstrip(os.sep) + os.sep
    out = [os.path.normpath(os.path.join(cwd, r)) for r in rel] if cwd and os.path.isabs(cwd) else []
    return [d for d in out if d.startswith(home)]

# ⚠`_git_root` used to live here (inferior version: `.git` directory only · 8-level climb cap · `_ROOT_CACHE`).
#   The version around :1600 redefined the same name later and **the later one won** — this one was never called.
#   Deleted 2026-09-21. The live version also accepts worktrees (`.git` is a file) and has no climb limit.


def _drop_same(roots, r, memo):
    """Remove from `roots` every root that is `r` by realpath (a repo reached through a symlink is one repo)."""
    # ⚠Dedupe key only: the kept string stays as seen, so the cwd's root still equals the row's cwd prefix.
    #   `memo` (one per scan) keeps it to one realpath per distinct root, not one per path x root.
    def key(x):
        if x not in memo:
            memo[x] = os.path.realpath(x)
        return memo[x]
    rr = key(r)
    roots[:] = [x for x in roots if x != r and key(x) != rr]


def session_repos(fp, mt, cwd):
    """Git repos this session touched. The cwd's repo goes first, then the most recently seen."""
    # ⚠Keyed by fp alone: an (fp, mtime) key grew on every write by an active session, and the bulk evict
    #   threw out stable sessions too, forcing 1.5MB tail re-reads (~11ms each, 322ms spikes with 5 active).
    hit = _REPO_CACHE.pop(fp, None)
    if hit is not None and hit[0] == mt:
        # ⚠An idle session's mtime never changes, so a cwd that became a repo later (`git init`) must be re-asked
        #   here or the row keeps repos=[] until the next write; _git_root's 30 s miss cache keeps this cheap.
        if cwd and not hit[4]:
            own = _git_root(cwd)
            if own:
                roots = list(hit[1])
                _drop_same(roots, own, {})
                roots.insert(0, own)
                hit = (mt, roots[:8], hit[2], hit[3], own) + tuple(hit[5:])
        _REPO_CACHE[fp] = hit                # reinsert = most recently used
        return hit[1]
    # ⚠Incremental, not a tail window: a 1.5MB tail dropped repos edited earlier in a 27MB transcript.
    #   First scan reads the whole file; later scans only the appended bytes (from 0 if the file shrank).
    offset, recent = (hit[2], list(hit[3])) if hit is not None else (0, [])
    card = list(hit[5]) if hit is not None and len(hit) > 5 else []
    memo = {}
    try:
        items, offset, restarted = _tool_inputs(fp, offset)
        if restarted:
            recent, card = [], []
        for blob, cmd, rel in items:
            isc = isinstance(blob, _Card) or any(isinstance(x, _Card) for x in rel)
            for d in [m.group(0) for m in _PATH_RE.finditer(blob)] + _extra_paths(blob, cmd, cwd) + _rel_paths(rel, cwd):
                r = _git_root(d if os.path.isdir(d) else os.path.dirname(d))
                if r:
                    _drop_same(recent, r, memo)
                    recent.insert(0, r)      # most recently seen first
                    if isc:
                        _drop_same(card, r, memo)
                        card.insert(0, r)
        del recent[32:]                      # bound the remembered list; only 8 are shown
        del card[32:]
    except OSError:
        pass                                 # path vanished mid-scan: keep the roots found so far
    except Exception as e:
        warn_once("sessrepos", "Could not list the session's repos ({err})", vars={"err": type(e).__name__}, soft=True)
    roots = list(recent)
    # ★Put the cwd's repo first. The UI opens the first tab by default.
    own = _git_root(cwd) if cwd else ""
    if own:
        _drop_same(roots, own, memo)
        roots.insert(0, own)
    roots = roots[:8]                        # cap — a longer list is harder to choose from
    while len(_REPO_CACHE) >= _REPO_CACHE_MAX:
        _REPO_CACHE.pop(next(iter(_REPO_CACHE)), None)   # least recently used
    _REPO_CACHE[fp] = (mt, roots, offset, recent, own, card)
    return roots


def session_touched(fp, mt, cwd):
    """Roots a Read/Edit/Write/MultiEdit/NotebookEdit (pi edit/write) file path reached, most recent first; None = unknown.
    Same scan and cache as `session_repos` (no second pass); feeds only the Overview card `crepos` "t"."""
    session_repos(fp, mt, cwd)
    hit = _REPO_CACHE.get(fp)
    return list(hit[5]) if hit is not None and hit[0] == mt and len(hit) > 5 else None


DIFF_MAX = 220_000          # body cap — sending a huge diff whole freezes the page
DIFF_TIMEOUT = 6            # some repos have slow git (a big working tree next to an 855MB transcript)


_GITROOT = {}
GITROOT_MAX = 512
# ⚠A miss is kept only for GITROOT_MISS_TTL: forever hid a later `git init`/clone from the Branches picker,
# uncached it walked the fs per external row on every poll (cwd_git). Same shape as ident._PROJ_MISS.
GITROOT_MISS_TTL = 30
_GITROOT_MISS = BoundedMemo(GITROOT_MAX)   # dir -> True, stamped with the GITROOT_MISS_TTL time bucket
_mono = time.monotonic                     # patched by tests (never the real clock there)


def _git_root(d):
    """Git root containing the directory. ★Working in **a subdirectory** like `cd .../frontend` is common
    (measured 2026-08-31: every TS file was such a case); passing that as the repo gets the diff request rejected
    and nothing shows. So climb to the root here, and rewrite paths relative to the root."""
    if not d:
        return ""
    if d in _GITROOT:
        return _GITROOT[d]
    tick = int(_mono() // GITROOT_MISS_TTL)
    if _GITROOT_MISS.get(d, stamp=tick) is not None:
        return ""
    hit = _git_walk(d)                      # walk lives in ident (loads earlier, _proj_name needs it); cache stays here
    if not hit:
        _GITROOT_MISS.put(d, True, stamp=tick)
        return ""
    if len(_GITROOT) >= GITROOT_MAX:        # API routes add arbitrary dirs — drop the oldest half
        for k in list(_GITROOT)[:GITROOT_MAX // 2]:
            _GITROOT.pop(k, None)
    _GITROOT[d] = hit
    return hit


def _wt_main(repo):
    """If the path is **a git worktree**, the main repo path; else an empty string.

    ★Why (measured 2026-09-03, from a screenshot): when an agent works in
      `repo-B/.claude/worktrees/dialog-siblings`, the file's repo is that worktree.
      But the allow list is built from paths in **session transcripts**, and the worktree path appears only in
      **agent transcripts** — so inline diffs were rejected wholesale with
      `Only repos touched by on-screen sessions can be viewed`.
    ★A worktree is part of the main repo. If the main repo is allowed, allowing its worktree is right
      (not widening scope, just recognizing another checkout of the same repo).
      Decided not by guess but by the `gitdir` path the `.git` file points to."""
    try:
        p = os.path.join(repo, ".git")
        if not os.path.isfile(p):
            return ""
        with open(p, encoding="utf-8") as f:
            s = f.read(500).strip()
        if not s.startswith("gitdir:"):
            return ""
        g = s.split(":", 1)[1].strip()
        # ⚠The .git file is untrusted text: realpath it and require <main>/.git/worktrees/<name>, else not a worktree.
        g = os.path.realpath(os.path.join(repo, g))
        main = _wt_split(g)
        return main if main and os.path.isdir(g) else ""
    except (OSError, ValueError):
        return ""                 # unreadable or odd .git file (NUL, bad UTF-8): not a worktree


def _wt_split(g, pm=os.path):
    """Realpath'd gitdir -> main repo if it is <main>/.git/worktrees/<name>, else ""."""
    # ⚠realpath uses the native separator (backslash on Windows): a literal "/.git/worktrees/" never matches there.
    mark = pm.sep + pm.join(".git", "worktrees") + pm.sep
    i = g.find(mark)
    if i <= 0:
        return ""
    main = g[:i]
    wt = pm.join(main, ".git", "worktrees") + pm.sep
    return main if g.startswith(wt) and len(g) > len(wt) else ""


_WTOF = {}        # cwd -> (at, value)


def _wt_of(cwd):
    """Session cwd -> {root, main, name}: its git root (realpath) and, if that root is a linked worktree, the main repo.
    main == "" means the main checkout. None outside git. 60 s cache (one small file read per miss)."""
    if not cwd:
        return None
    hit = _WTOF.get(cwd)
    if hit and time.time() - hit[0] < 60:
        return hit[1]
    val = None
    try:
        root = _git_root(cwd)
        if root:
            m = _wt_main(root)
            rr = _disk_name(os.path.realpath(root))      # ⚠as `_worktrees` spells it: the cards match by string
            val = {"root": rr, "main": _disk_name(os.path.realpath(m)) if m else "", "name": os.path.basename(rr)}
    except Exception:
        val = None
    if len(_WTOF) > 256:
        _WTOF.clear()
    _WTOF[cwd] = (time.time(), val)
    return val


def git_tops(p):
    """Every folder git may take as the top level from `p`: walking up, each one holding a `.git`, to the first that git
    accepts; for the path as given and for its realpath. Uncached; [] for a relative path.
    ⚠Liveness checks only (a doubt adds a folder); allow-lists stay on `_git_walk`."""
    def usable(g):
        """git's own test (setup.c `is_git_directory`); False when unreadable, so the walk goes on."""
        try:
            if os.path.isfile(g):
                line = git_filters._line_of(g)
                if not line.startswith("gitdir: "):
                    return False
                g = os.path.join(os.path.dirname(g), line[8:])
            h, cd = os.path.join(g, "HEAD"), os.path.join(g, "commondir")
            if os.path.islink(h):
                head = "ref: " + os.readlink(h)
            else:
                head = git_filters._line_of(h) if os.path.isfile(h) else ""
            if not re.match(r"ref:[ \t]*refs/|[0-9a-fA-F]{40}", head):
                return False
            g = os.path.join(g, git_filters._line_of(cd)) if os.path.isfile(cd) else g
            return all(os.path.isdir(x) and os.access(x, os.X_OK) for x in (os.path.join(g, "objects"), os.path.join(g, "refs")))
        except (OSError, ValueError):
            return False
    out = []
    if not isinstance(p, str) or not os.path.isabs(p):
        return out
    for cur in (os.path.abspath(p), os.path.realpath(p)):
        while True:
            g = os.path.join(cur, ".git")
            try:
                os.lstat(g)
                held = True
            except (FileNotFoundError, NotADirectoryError):
                held = False
            except OSError:
                held = True           # cannot tell: the caller's own check of the folder decides
            if held and cur not in out:
                out.append(cur)
            up = os.path.dirname(cur)
            if up == cur or (held and usable(g)):
                break
            cur = up
    return out


def repos_wt(cwd, repos, wt_of=None):
    """repos (git repos touched, most recent first) + wt (Branches tab work unit + sidebar worktree chip)."""
    wt_of = wt_of or _wt_of
    wt = wt_of(cwd)
    # ⚠A non-git cwd working in linked worktrees nests under its main repo via repos[0]; a plain repo there is not a worktree.
    if wt is None and repos:
        alt = wt_of(repos[0])
        wt = alt if alt and alt.get("main") else None
    return {"repos": repos, "wt": wt}


def cwd_git(cwd, branch="", fp=""):
    """branch · git · repos · wt of an external CLI row from its cwd — the helpers Claude rows use.
    `fp` = a session file in a shape `_tool_inputs` reads (pi): its edit/write paths add repos outside the cwd.
    ⚠Without this, pi/Codex/Cursor/Copilot rows never reached the Branches repo picker or its work units."""
    fb = str(branch or "")[:200]
    if not isinstance(cwd, str) or not cwd or not os.path.isdir(cwd):   # no git fork for an empty or vanished cwd
        return {"branch": fb, "git": "", "repos": [], "wt": None}
    root = _git_root(cwd)
    repos = [root] if root else []
    try:   # ⚠a raise here would drop every later row in ext_rows' loop-wide except
        mt = os.path.getmtime(fp) if fp and os.path.isfile(fp) else None
    except (OSError, TypeError, ValueError):
        mt = None                                # missing/unreadable session file: the cwd root alone
    if mt is not None:
        repos = session_repos(fp, mt, cwd) or repos   # cwd root first, incremental, cached per file; OSError kept inside
    return dict(repos_wt(cwd, repos), branch=git_branch(cwd, fb), git=_git_state(cwd))
