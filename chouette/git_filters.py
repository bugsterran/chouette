"""Options that keep a git read from running programs the repo's own config names (used by gitinfo.git_argv).

safe_args: flags per subcommand. off_opts: `-c` options that empty the repo's filter drivers and config hooks.

Config files are found and scanned here without a process (cached per file); only a config with an include asks git.
Finding too many names is harmless, missing one runs its program, so every doubt adds files and names.
"""
import contextlib
import os
import re
import stat
import subprocess
import tempfile

from chouette.config import _RD_FLAGS
from chouette.memo import BoundedMemo

CFG_MAX = 8 << 20
INDEX_MAX = 256 << 20              # about 2 million files
EMPTY_VAR = "CHOUETTE_EMPTY"      # set to "" in gitinfo.git_env, for --config-env
_CFG = BoundedMemo(2048)          # config path -> (stat stamp, scan() result)
# Section headers as git reads them: [filter "x"], [filter.x] and [filter.x "y"] (= x.y); \\ quotes the next character.
_HEAD = re.compile(rb'\[(filter|hook)((?:\.[-.0-9a-z]*)?)(?:[ \t\r]+"((?:\\[^\n]|[^"\\\n])*)")?', re.I)
ASK_RE = "^(filter|hook)[.]"
# Keys emptied per section; an empty `required` is false. ⚠hook.<x>.command runs whatever core.hooksPath says (git 2.54):
#   `git diff` refreshes the index and so fires post-index-change. An empty `event` clears the hook's event list.
_OFF = {"filter": ("clean", "smudge", "process", "required"), "hook": ("event",)}
_INCLUDE = re.compile(rb"\[include", re.I)          # include and includeIf
# One config token: a comment, a section header (name, subsection) or a key with its raw value.
_TOKEN = re.compile(rb'[#;][^\n]*|\[([-.0-9a-z]+)(?:[ \t\r]+("(?:\\[^\n]|[^"\\\n])*"))?\]'
                    rb'|([a-z][-0-9a-z]*)[ \t\r]*(?:=((?:"(?:\\(?:\r?\n|.)|[^"\\\n])*"|\\(?:\r?\n|.)|[^"\\\n#;])*))?', re.I)
_DIFF_SAFE = ["--no-ext-diff", "--no-textconv"]     # diff.external / diff.<drv>.command / textconv
# ⚠Without it git runs status inside each submodule, whose config is not scanned. A -c diff.ignoreSubmodules loses to
#   the repo's submodule.<name>.ignore. Trade-off: edits inside a submodule show only as that repo's own changes.
_SUB_SAFE = ["--ignore-submodules=dirty"]
_CMD_SAFE = {"diff": _DIFF_SAFE + _SUB_SAFE, "status": _SUB_SAFE, "show": _DIFF_SAFE, "log": _DIFF_SAFE,
             "blame": ["--no-textconv"]}


def _sub_at(args):
    """Index of the subcommand; global options (`-c k=v`) may come before it."""
    i = 0
    while i < len(args) and args[i].startswith("-"):
        i += 2 if args[i] in ("-c", "-C") else 1
    return i


def _copy_index(src, dst):
    """Copies a git index, its time included; False when git should read the real one (none, not a regular file, too big).
    ⚠The repo controls the path: a FIFO blocks a plain open() and a link to /dev/zero never ends, before git's timeout starts."""
    try:
        if not stat.S_ISREG(os.stat(src).st_mode):
            return False
        with open(os.open(src, _RD_FLAGS), "rb") as f, open(dst, "wb") as out:
            st = os.fstat(f.fileno())
            if not stat.S_ISREG(st.st_mode) or st.st_size > INDEX_MAX:
                return False
            left = st.st_size
            while left > 0:
                b = f.read(min(left, 1 << 20))
                if not b:
                    return False      # cut short while reading
                left -= len(b)
                out.write(b)
        os.utime(dst, ns=(st.st_atime_ns, st.st_mtime_ns))    # ⚠git re-reads files as new as the index; a newer copy hides an edit
        return True
    except OSError:
        return False


@contextlib.contextmanager
def own_index(args, ask_dir, env):
    """env for one git read; `git diff` gets a throwaway copy of the index. ask_dir() -> argv that prints the git dir
    (⚠ask git: its test for a usable `.git` is stricter than a look at the files).
    ⚠It writes the refreshed index back even with GIT_OPTIONAL_LOCKS=0, and an agent's commit then fails on index.lock.
    ⚠Not `-c diff.autoRefreshIndex=false`: that also lists a touched binary as changed."""
    i = _sub_at(args)
    if args[i:i + 1] != ["diff"]:
        yield env
        return
    src = os.fsdecode(subprocess.run(ask_dir(), capture_output=True, timeout=2, env=env).stdout).rstrip("\r\n")
    with tempfile.TemporaryDirectory(prefix="chouette-ix-") as td:
        p = os.path.join(td, "index")
        yield dict(env, GIT_INDEX_FILE=p) if src and _copy_index(os.path.join(src, "index"), p) else env


def safe_args(args):
    """args with the subcommand's safe flags inserted."""
    args = list(args)
    i = _sub_at(args)
    args[i + 1:i + 1] = _CMD_SAFE.get(args[i], []) if i < len(args) else []
    return args


def _line_of(p):
    """Path text of a `.git` or `commondir` file; only line ends are trimmed, as git does."""
    with open(p, "rb") as f:
        return os.fsdecode(f.read(65536).rstrip(b"\r\n"))


def _stat(p):
    try:
        return os.stat(p)
    except OSError:
        return None                   # missing or unreachable: git cannot read it either


def _git_dirs(cwd):
    """Every folder git could take as the git dir from cwd. ⚠No stop at the first `.git`: git skips an unusable one."""
    out, d = [], os.path.realpath(cwd)
    while True:
        g = os.path.join(d, ".git")
        st = _stat(g)
        if st and stat.S_ISDIR(st.st_mode):
            out.append(g)
        elif st and stat.S_ISREG(st.st_mode):
            line = _line_of(g)
            if line.startswith("gitdir: "):
                out.append(os.path.join(d, line[8:]))
        if os.path.lexists(os.path.join(d, "HEAD")):
            out.append(d)             # d itself may be a bare repo
        up = os.path.dirname(d)
        if up == d:
            return out
        d = up


def _sha256(b):
    """True when these config bytes set extensions.objectFormat to sha256 (the last value counts, as in git)."""
    if b"objectformat" not in b.lower():
        return False
    ext, val = False, b""
    for m in _TOKEN.finditer(b):
        if m.group(1):
            ext = m.group(1).lower() == b"extensions" and m.group(2) is None
        elif ext and (m.group(3) or b"").lower() == b"objectformat":
            val = re.sub(rb'\\\r?\n|"', b"", m.group(4) or b"").strip()
    return val == b"sha256"


def _usable(g, common):
    """Whether git takes g as a git dir: a valid HEAD, plus objects and refs in its common dir."""
    p = os.path.join(g, "HEAD")
    try:
        if os.path.islink(p):
            head = b"ref: " + os.fsencode(os.readlink(p))
        elif os.path.isfile(p):                                # ⚠never open a FIFO: it blocks
            with open(os.open(p, _RD_FLAGS), "rb") as f:
                head = f.read(255)
        else:
            return False
    except OSError:
        return False
    return bool(re.match(rb"ref:\s*refs/|[0-9a-f]{40}", head, re.I)) \
        and all(os.access(os.path.join(common, n), os.X_OK) for n in ("objects", "refs"))


def scan(b):
    """({"filter.<x>", "hook.<x>"}, has an include, object format is sha256) of config file bytes."""
    names = set()
    for m in _HEAD.finditer(b):
        kind, base, sub = m.group(1).lower(), m.group(2).lower(), m.group(3)
        if base or sub is not None:
            names.add(os.fsdecode(kind + base + (b"" if sub is None else b"." + re.sub(rb"\\(.)", rb"\1", sub))))
    return frozenset(n for n in names if "\0" not in n), bool(_INCLUDE.search(b)), _sha256(b)


def local(cwd):
    """(names, has an include) over all repo-local config files + whether the repo git picks from cwd uses SHA-256 ids.
    ⚠The format is no union: only the common dir's `config` of the nearest usable git dir counts, or a SHA-1 repo
    nested in a SHA-256 one gets the wrong empty tree. ⚠Raises OSError when a file cannot be read."""
    names, inc, fmt = set(), False, []
    for g in _git_dirs(cwd):
        cd = os.path.join(g, "commondir")
        common = os.path.join(g, _line_of(cd)) if os.path.isfile(cd) else g
        fmt.append([g, common, False])
        for base in dict.fromkeys((g, common)):
            for n in ("config", "config.worktree"):
                p = os.path.join(base, n)
                st = _stat(p)
                if st is None or stat.S_ISDIR(st.st_mode):
                    continue
                if not stat.S_ISREG(st.st_mode) or st.st_size > CFG_MAX:
                    raise OSError("git config not readable")
                stamp = (st.st_mtime_ns, st.st_ctime_ns, st.st_size, st.st_ino)
                hit = _CFG.get(p, stamp=stamp)
                if hit is None:
                    with open(p, "rb") as f:
                        hit = _CFG.put(p, scan(f.read(CFG_MAX)), stamp=stamp)
                names |= hit[0]
                inc = inc or hit[1]
                if base == common and n == "config":
                    fmt[-1][2] = hit[2]
    sha256 = any(x[2] for x in fmt) and next((s for g, common, s in fmt if _usable(g, common)), False)
    return names, inc, sha256


def off_opts(cwd, ask, config_env, got=None):
    """`-c` options that empty every filter driver and config hook of cwd's repo-local config; [] for most repos.
    ask() -> `git config --null --name-only --get-regexp ASK_RE` bytes. ⚠Asked on every call when there is an
    include: the included file and its condition (branch, folder) can change without a change here.
    got: a local(cwd) answer the caller already has."""
    names, inc = (got or local(cwd))[:2]
    if inc:
        names = names | {os.fsdecode(k[:k.rfind(b".")]) for k in ask().split(b"\0") if k.count(b".") > 1}
    out = []
    for n in sorted(names):
        for key in _OFF[n.split(".", 1)[0]]:
            k = "%s.%s" % (n, key)
            if "=" not in n:
                out += ["-c", k + "="]
            elif config_env:
                out.append("--config-env=%s=%s" % (k, EMPTY_VAR))   # -c splits at the first "="
            else:
                raise OSError("git 2.31 or newer needed for this repo's config names")
    return out
