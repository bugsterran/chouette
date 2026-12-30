"""Mailbox identity, project slugs and binary lookup (rich_env / bin_path)."""
import json
import os
import re
import shutil
import time
try:
    from fcntl import F_GETPATH, fcntl
except ImportError:            # not macOS
    F_GETPATH = None
from chouette.config import DATA_DIR, IS_MAC, IS_WIN, claude_json
from chouette.bus import _load, codex_env_ok
from chouette.memo import BoundedMemo


GENERIC_DIRS ={"admin", "api", "web", "app", "server", "src", "backend", "frontend", "packages"}
_SID_PREFIX = ("session-", "rollout-")   # file-stem fallbacks: gemini `session-<ts>-<hex8>`, codex `rollout-<ts>-<uuid>`
_SID_TS = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}-\d{2}(?:-\d{2})?-")


def _sid8(sid):
    """8-char display id for a session. ⚠A plain sid[:8] of a file-stem sid shows «session-» for every row —
    strip prefix + timestamp first. Display only: never use it as a lookup key (it is not the old sid[:8])."""
    s = str(sid) if sid else ""
    for p in _SID_PREFIX:
        if s.startswith(p):
            s = _SID_TS.sub("", s[len(p):])
            break
    return s[:8]


# ★Under launchd PATH is only `/usr/bin:/bin:/usr/sbin:/sbin`, so homebrew-installed tools are not found.
#   Measured 2026-08-24: `FileNotFoundError` kept piling up in `viewer.err`, and the on-screen usage was the old value
#   from the cache (usage-cache.json) — **silently stale**. EnvironmentVariables in the plist would work, but get lost
#   whenever the plist is regenerated, so the code finds absolute paths (cached once found, used directly afterwards).
_BIN_CACHE = {}
# ⚠POSIX dirs only off Windows — "/bin" there resolves to `C:\bin` on the current drive.
_BIN_DIRS = () if IS_WIN else (("/opt/homebrew/bin",) if IS_MAC else ()) + (
    "/usr/local/bin", os.path.expanduser("~/.local/bin"), os.path.expanduser("~/.bun/bin"), "/usr/bin", "/bin")


def _real_home():
    # External CLI hook paths are pwd-based, so a HOME override alone does not isolate a sandbox;
    # ⚠honoured only when absolute and an existing dir (a typo must not point hook writes elsewhere).
    o = os.environ.get("CHOUETTE_USER_HOME") or ""
    if o and os.path.isabs(o) and os.path.isdir(o):
        return o
    try:
        import pwd
        return pwd.getpwuid(os.getuid()).pw_dir     # ⚠not $HOME — the viewer runs with HOME=data dir
    except (ImportError, KeyError):
        return os.path.expanduser("~")


def node_dir():
    """Folder of `node` on PATH, else the old Homebrew node@22 path (kept as fallback)."""
    n = shutil.which("node")
    return os.path.dirname(n) if n else "/opt/homebrew/opt/node@22/bin"


def rich_env():
    """Environment with a boosted PATH. **Absolute paths alone are not enough** — measured 2026-08-24:
    `ccusage` is a `#!/usr/bin/env node` script and `node` lives in `/opt/homebrew/opt/node@22/bin`.
    Called by absolute path it runs, but the shebang cannot find `node` and prints `env: node: No such file or directory`
    **to stderr, not stdout**; the empty stdout then became a JSONDecodeError.
    launchd's PATH is only `/usr/bin:/bin:/usr/sbin:/sbin`, so children get a generous PATH."""
    env = dict(os.environ)
    extra = [d for d in _BIN_DIRS if os.path.isdir(d)]
    brew = ("/opt/homebrew/opt/node@22/bin", "/opt/homebrew/opt/node/bin") if IS_MAC else ()
    extra += [d for d in (node_dir(),) + brew if d and os.path.isdir(d)]
    cur = env.get("PATH", "")
    have = set(cur.split(os.pathsep))     # ⚠os.pathsep — ":" splits `C:\...` entries on Windows
    env["PATH"] = os.pathsep.join([d for d in extra if d not in have] + ([cur] if cur else []))
    return env


def bin_path(name):
    """Absolute path of an executable. If not on PATH, scan known directories. If absent, the bare name (old behavior)."""
    hit = _BIN_CACHE.get(name)
    if hit:
        return hit
    found = shutil.which(name)
    if not found:
        for d in _BIN_DIRS:
            cand = os.path.join(d, name)
            if os.path.isfile(cand) and os.access(cand, os.X_OK):
                found = cand
                break
    _BIN_CACHE[name] = found or name
    return _BIN_CACHE[name]


def bin_forget(name):
    """Drop the cached path so the next `bin_path` re-resolves it.
    ⚠Call on FileNotFoundError: a CLI update can swap the binary, and the cache would keep the dead path forever."""
    _BIN_CACHE.pop(name, None)


# Lives here (not live_probe) only because live_probe is at its size cap; live_probe re-exports it.
_CLAUDE_ARGV0 = ("claude", "claude.exe")
_CLAUDE_HELPER_ARGS = ("--bg-spare", "--bg-pty-host", "bg-pty-host")
# One-shot CLI subcommands (`claude --help` Commands) — never a session.
# ⚠`attach` is only a viewer of a background job that keeps running on its own, and its argv has the short id, not the
#   sid: counting it lent its cwd a second live slot. Its tab is never the jump target (term.py `_bg_term` uses the spawner).
_CLAUDE_SUBCMDS = frozenset((
    "daemon", "accept-program", "agents", "attach", "auth", "auto-mode", "config", "doctor", "gateway", "import", "install",
    "kill", "logs", "mcp", "migrate-installer", "plugin", "plugins", "purge", "respawn", "rm", "setup-token", "stop",
    "ultrareview", "update", "upgrade"))


def is_claude_argv(cmd):
    """True for a claude CLI session process (`ps` command line); False for helpers and one-shot subcommands."""
    # ⚠The npm install runs as `.../bin/claude.exe` (macOS too); daemon, pty host and spare are helpers with their
    #   own cwd (home, /tmp/cc-daemon-*) and must not lend a live path slot.
    # ⚠A subcommand (the viewer's own `claude agents --json`) has no sid in argv, so counting it lent the folder a
    #   free slot and a dead transcript showed live. Only an exact word at argv[1]; flags or prompt text still count.
    parts = (cmd or "").split()
    if not parts or os.path.basename(parts[0].replace("\\", "/")).lower() not in _CLAUDE_ARGV0:
        return False
    if len(parts) > 1 and parts[1] in _CLAUDE_SUBCMDS:
        return False
    return not any(t in _CLAUDE_HELPER_ARGS for t in parts[1:])


# ── Mailbox identity ─────────────────────────────────────────────────────────
# ★Resolved **in the same order** as the MCP server (`mailbox_mcp.server._me`): a value a session set via login is
#   unknowable here (it lives only inside that session's process), so only identity.json saved with remember=true
#   and MAILBOX_ME from the MCP config are consulted.
# ★~/.claude.json is ~165KB and mbox_of runs per session row every poll (8-20 ms/poll unmemoized), so the parsed
#   value is kept per path, stamped by (st_mtime_ns, size). ⚠Keyed by path: claude_json() follows CLAUDE_CONFIG_DIR,
#   so another root never reuses this one's value. (ctxsrc._cj_memo keeps MCP names only and imports this module.)
_ENV_MEMO = BoundedMemo(4)


def _mbox_env_default():
    """MAILBOX_ME baked into the MCP config (~/.claude.json) — the value passed as env at session start."""
    path = claude_json()
    try:
        st = os.stat(path)
    except OSError:
        return ""        # no ~/.claude.json: no env default, same as the MCP server
    stamp = (st.st_mtime_ns, st.st_size)
    hit = _ENV_MEMO.get(path, stamp=stamp)
    if hit is not None:
        return hit
    try:
        with open(path, encoding="utf-8") as f:
            c = json.load(f)
        val = ((c.get("mcpServers") or {}).get("mailbox") or {}).get("env", {}).get("MAILBOX_ME") or ""
    except (OSError, ValueError, AttributeError):
        val = ""         # odd ~/.claude.json: no env default, same as the MCP server
    return _ENV_MEMO.put(path, val, stamp=stamp)


def mbox_of(cwd):
    """(id, source). Source: identity (saved per path) · env · folder · none

    ★Removed the `default` fallback of `identity.json` (2026-09-08) — the MCP server (`server.py:_me()`) never looks at
      `default` when a project path exists. So this branch was **a divergence existing only in the viewer**, the spot
      that made unregistered sessions appear under someone else's id (same spot as the 2026-08-12 incident).
      The only place that sets an id is `mailbox_login` (= `/room as <id>`)."""
    ident = _load("identity.json", {})
    if cwd and isinstance(ident, dict):
        if cwd in ident:
            return ident[cwd], "identity"
    env = _mbox_env_default()
    if env:
        return env, "env"
    if cwd:
        return os.path.basename(cwd), "folder"
    return "", "none"


def mbox_codex(cwd):
    """(id, source) of a Codex session — same rule as hooks/invite_notice.py `codex_id`.
    ⚠Not mbox_of: identity.json[cwd] is the Claude id of that folder, so a Codex row there would get the Claude mailbox."""
    # ⚠realpath raises on NUL on newer builds, and one raise in ext_rows drops every external row.
    if not cwd or "\0" in cwd:
        return "", "none"
    ident = _load("identity.json", {})
    ident = ident if isinstance(ident, dict) else {}
    real = os.path.realpath(cwd)
    me, src = ident.get("codex:" + real), "identity"
    if not isinstance(me, str) or not me:
        me, src = os.path.basename(real.rstrip("/")) + "-codex", "folder"
    if me in {v for k, v in ident.items() if not str(k).startswith("codex:")}:
        return "", "none"          # the hook refuses an id a Claude session owns, so no send
    if src == "folder" and codex_env_ok(me, ident):
        src = "env"                # last poll published it as sendable (ext.codex_env_dedupe re-judges every poll)
    return me, src


def mbox_pi(cwd):
    """(id, source) of a pi session — same rule as ext-hooks/gemini_mail_stop.py `gemini_id` with platform pi
    (the id `gemini_mailbox_mcp.sh pi` logs in as and pi_wake waits on).
    ⚠Not mbox_of: identity.json[cwd] is the Claude id; composer and run pickers would address the Claude session.
    An explicit `pi:<cwd>` entry may name a Claude-owned id (role takeover); the folder fallback may not."""
    # ⚠Same NUL guard as mbox_codex: realpath raises on NUL on newer builds.
    if not cwd or "\0" in cwd:
        return "", "none"
    ident = _load("identity.json", {})
    ident = ident if isinstance(ident, dict) else {}
    real = os.path.realpath(cwd)
    me = ident.get("pi:" + real)
    if isinstance(me, str) and me:
        return me, "identity"
    me = os.path.basename(real.rstrip("/")) + "-pi"
    if me in {v for k, v in ident.items() if not str(k).startswith("pi:")}:
        return "", "none"
    return me, "folder"   # not known to be logged in, so mboxIn() keeps it unsendable


def _slug(cwd):
    """cwd -> directory name under `~/.claude/projects/`. Every char outside [A-Za-z0-9] becomes `-` (matches observed harness values).

    The reverse (_cwd_from_slug) needs guessing, since `-` could have been `/`·`.`·`_`,
    but this direction is lossless. So finding "this path's directory" always uses this one."""
    # ⚠ASCII only: str.isalnum() keeps Hangul/accents, but the harness folder name turns them into `-`.
    return "".join(c if c.isascii() and c.isalnum() else "-" for c in cwd or "")


def _cwd_from_slug(dirname):
    """`-home-me-work-repo-A` → `/home/me/work/repo-A`.
    ★Why: when the transcript tail had no `cwd`, the project name fell to `?` (observed 2026-08-19; the session then looked
      as if it had not appeared). The folder name is the path, so it can be retraced —
      but names contain hyphens like `repo-A`, so segments are joined **while checking existing directories**."""
    parts = [x for x in dirname.split("-") if x]
    if not parts:
        return ""
    path, i = "/", 0
    # Windows `C:\Users\me` -> `C--Users-me`: start at the drive root, not `/` (else it never resolves).
    if os.name == "nt" and len(parts[0]) == 1 and parts[0].isalpha() and dirname.startswith(parts[0] + "--"):
        path, i = parts[0] + ":\\", 1
    while i < len(parts):
        # ★a hyphen may be part of a folder name (bot-A) — pick **the longest child name**.
        best, best_j = None, None
        name = parts[i]
        for j in range(i + 1, len(parts) + 1):
            if os.path.isdir(os.path.join(path, name)):
                best, best_j = name, j
            if j < len(parts):
                name = name + "-" + parts[j]
        if best is None:
            return ""
        path, i = os.path.join(path, best), best_j
    # ⚠A folder name with no ASCII letter or digit leaves no part, so the walk ends at its parent: accept only a round trip.
    return path if _slug(path) == dirname and os.path.isdir(path) else ""


def _home_cwd(dirname, *cwds):
    """Folder a session was started in: the cwd or its ancestor that slugs to `dirname`, else the restored slug, else the first cwd."""
    # ⚠Ancestors before `_cwd_from_slug`: that one guesses, and `my.app` next to a `my-app` would resolve to `my-app`.
    cwds = [c for c in cwds if c]
    for c in cwds:
        while os.path.isabs(c):
            if _slug(c) == dirname:
                return c
            up = os.path.dirname(c)
            if up == c:
                break
            c = up
    return _cwd_from_slug(dirname) or (cwds[0] if cwds else "")


PROJ_ROOT_MAX = 512
_PROJ_ROOT = BoundedMemo(PROJ_ROOT_MAX)   # cwd -> project root, hits only (no TTL, like gitinfo._GITROOT)
# ⚠A miss (no usable git root) is kept only for PROJ_MISS_TTL: cached forever, a later `git init`/clone above the
# cwd never renamed the project until restart. Not uncached either — _proj_root runs per row on every state().
PROJ_MISS_TTL = 30
_PROJ_MISS = BoundedMemo(PROJ_ROOT_MAX)   # cwd -> cwd, stamped with the PROJ_MISS_TTL time bucket
_mono = time.monotonic                    # patched by tests (never the real clock there)


def _disk_name(p):
    """`p` as the disk spells it (macOS; elsewhere realpath already does, or letter case matters). `p` when unreadable."""
    if F_GETPATH is None:
        return p
    try:
        fd = os.open(p, os.O_RDONLY | os.O_DIRECTORY | os.O_NONBLOCK)
        try:
            return os.fsdecode(fcntl(fd, F_GETPATH, bytes(1024)).split(b"\0", 1)[0]) or p
        finally:
            os.close(fd)
    except (OSError, ValueError):
        return p


def _git_walk(d):
    """Nearest ancestor of an absolute dir holding `.git` (dir, or file in a worktree); "" if none. Uncached fs walk."""
    if not d or not os.path.isabs(d):   # ⚠abspath would resolve it against the server cwd and widen the allow-list
        return ""
    cur = os.path.abspath(d)
    while True:
        g = os.path.join(cur, ".git")
        if os.path.isdir(g) or os.path.isfile(g):
            return cur
        up = os.path.dirname(cur)
        if up == cur:
            return ""
        cur = up


def _proj_root(cwd):
    """Project path of a cwd: its git root (a shell cd into a repo subfolder stays the same project), else the cwd.
    ⚠A git root at the user's home or `/` (dotfiles repo) is ignored — it would merge every project into one."""
    if not cwd or not os.path.isabs(cwd):
        return cwd or ""
    hit = _PROJ_ROOT.get(cwd)
    if hit is not None:
        return hit
    tick = int(_mono() // PROJ_MISS_TTL)
    if _PROJ_MISS.get(cwd, stamp=tick) is not None:
        return cwd
    r = _git_walk(cwd)
    if r and os.path.dirname(r) != r and os.path.normpath(r) != os.path.normpath(_real_home()):
        _PROJ_ROOT.put(cwd, r)
        return r
    _PROJ_MISS.put(cwd, cwd, stamp=tick)
    return cwd


_ALIASES = BoundedMemo(2)


def proj_aliases():
    """{project path with "/" separators: mailbox id saved for it by `mailbox_login`} — the name a person gave the project.
    ⚠Paths only: `codex:`/`pi:` keys and `default` name a CLI's mailbox, not the project. Read per name, so memoized on the file stamp."""
    path = os.path.join(DATA_DIR, "identity.json")
    try:
        st = os.stat(path)
    except OSError:
        return {}        # nobody logged in yet: folder names
    stamp = (st.st_mtime_ns, st.st_size)
    hit = _ALIASES.get(path, stamp=stamp)
    if hit is not None:
        return hit
    d = _load("identity.json", {})
    out = {k.replace(os.sep, "/").rstrip("/"): v.strip() for k, v in (d.items() if isinstance(d, dict) else ())
           if os.path.isabs(k) and isinstance(v, str) and v.strip()}
    home = _real_home().replace(os.sep, "/").rstrip("/")
    out.update({"~" + k[len(home):]: v for k, v in list(out.items()) if home and k.startswith(home + "/")})   # Tools rows carry `~/x`
    return _ALIASES.put(path, out, stamp=stamp)


def proj_alias(path):
    """Alias of a project path ("" = none). A `.claude/worktrees/<x>` copy answers for its repo."""
    p = (path or "").replace(os.sep, "/").rstrip("/")
    i = p.find("/.claude/worktrees/")
    return proj_aliases().get(p[:i] if i > 0 else p, "")


def folder_name(path):
    """Label of a project folder: its alias, else the last path segment."""
    return proj_alias(path) or os.path.basename((path or "").rstrip("/" + os.sep))


def _proj_name(cwd):
    """Working directory -> display name of its project (git root, `_proj_root`): its alias (`proj_alias`), else from the folder.
    If the basename is a common word, prefix one parent level (admin → proj-C/admin)."""
    if not cwd:
        return ""
    cwd = _proj_root(cwd)
    alias = proj_alias(cwd)
    if alias:
        return alias
    cwd = cwd.replace(os.sep, "/")   # Windows `C:\a\b` splits like POSIX; no-op elsewhere
    parts = [x for x in cwd.rstrip("/").split("/") if x]
    if not parts:
        return ""
    # ★A worktree is **a copy of the repo**, so name it by the repo (2026-09-08).
    #   The basename of `.../repo-A/.claude/worktrees/agent-<id>` is `agent-<id>`, so
    #   **something that is not a project** was printed after `@` in the failure catalog — which session to visit was unfindable.
    #   Measured: 10 of 127 in a 24 h window (two worktree agents, 6 + 4) looked like this.
    #   ⚠Only trim, then **run through the GENERIC_DIRS rule below** — returning right here makes
    #     `.../proj-C/admin/.claude/worktrees/agent-x` become `admin` (it must be `proj-C/admin`).
    #   ⚠`i > 0` condition: with nothing in front (`/.claude/worktrees/agent-x`) there is nothing to trim, so leave it.
    for i in range(len(parts) - 1):
        if i > 0 and parts[i] == ".claude" and parts[i + 1] == "worktrees":
            parts = parts[:i]
            break
    if parts[-1] in GENERIC_DIRS and len(parts) >= 2:
        return f"{parts[-2]}/{parts[-1]}"
    return parts[-1]
