"""Organization-managed hooks: the list of them, and which firings are theirs rather than the person's hooks'.

Claude Code runs PreToolUse in two phases when managed settings carry a matching hook: the managed hooks first, then the rest, and
sends one hook_execution_complete for each (★CLI 2.1.358, 2026-12-24: Bash num_hooks 1 then 10, only the 1 without user settings).
Counting both made every user hook on Bash read about twice its runs and half its time.
⚠Read-only: script basename, matcher and timeout only — no command, argument, path, url or env of a managed hook leaves this module.
⚠Files only: MDM / registry policy and `managedSourcesBehavior` are not read.
`off_rule` is the one rule for hooks that settings turn off (`allowManagedHooksOnly`, `disableAllHooks`): a reason code, never the values behind it."""
import json
import os
import re
import shlex
import sys
import time
from chouette import claude_roots
from chouette.config import CFG_READ_MAX, read_text
from chouette.memo import BoundedMemo
from chouette.otel_hooks import OHN_AMBIG, hook_fits

HM_TTL_S = 30               # settings are re-read at most this often per account
_hm = BoundedMemo(16)       # config dir -> (read time, managed hooks, user hooks)
SYS_DIR = {"darwin": "/Library/Application Support/ClaudeCode", "win32": "C:\\Program Files\\ClaudeCode"}.get(sys.platform, "/etc/claude-code")
HM_DOC_MAX = 1 << 20        # one managed settings file; larger = unreadable
HM_GROUPS_MAX = 50          # listed groups per event
HM_NAME_MAX = 80
HM_TYPES = ("command", "http", "mcp_tool", "prompt", "agent")
HM_INTERP = re.compile(r"^(python[0-9.]*|node|bash|sh|zsh|deno|bun|ruby|perl|env|uv|uvx|npx|run)$")
_PY_FLAGS = ("-u", "-B", "-E", "-I", "-s", "-S")   # ⚠python only: on perl or env the same letters take an argument
_ASSIGN = re.compile(r"[A-Za-z_][A-Za-z0-9_]*=")
_NAME = re.compile(r"(?!-|\.+$)[A-Za-z0-9._@+-]{1,%d}" % HM_NAME_MAX)
_SHELL = re.compile(r"[<>|&;()`]")
_VAR = re.compile(r"\$(?:[A-Za-z_][A-Za-z0-9_]*|\{[A-Za-z_][A-Za-z0-9_]*\})")   # the only expansion that cannot hold a word of its own
_BIN_DIRS = ("/bin", "/usr/bin", "/usr/local/bin", "/opt/homebrew/bin")
_QUOTED = re.compile(r"\\.|'[^']*'|\"(?:[^\"\\]|\\.)*\"", re.S)   # `\x` first: an escaped quote opens nothing
_QUOTED_NT = re.compile(r"'[^']*'|\"[^\"]*\"")
_MASK = {ord(c): 0xE000 + k for k, c in enumerate("<>|&;()")}   # literal inside quotes; `$` and the backtick are not
_UNMASK = {v: k for k, v in _MASK.items()}
_KEYWORDS = frozenset("""if case for while until select function time coproc { ! [ [[ : . test true false echo printf cd export unset set shopt
    eval exec source trap read local declare typeset command builtin exit return umask ulimit wait""".split())   # inline shell code, no script
_EXTS = (".py", ".js", ".mjs", ".cjs", ".ts", ".sh", ".bash", ".zsh", ".rb", ".pl")
_EVENT = re.compile(r"[A-Za-z0-9_]{1,60}")


def _doc(path, cap=HM_DOC_MAX):
    """Settings object of one file: {} when missing, None when unreadable, broken, not an object or over `cap`."""
    try:
        d = json.loads(read_text(path, cap=cap))
    except (FileNotFoundError, NotADirectoryError):
        return {}
    except (OSError, ValueError, RecursionError):
        return None
    return d if isinstance(d, dict) else None


def _managed_read(cfg):
    """(managed settings in force, sure), first source wins: the account's remote-settings.json, else the system file + its `.d` folder in
    name order. `sure` is False when a file or the folder could not be read (missing is fine).
    ⚠A broken remote file is unknown, so nothing is listed: the file source is not what applies then."""
    remote = _doc(os.path.join(cfg, "remote-settings.json"))
    if remote is None or remote:
        return ([remote] if remote else []), remote is not None
    d, sure = os.path.join(SYS_DIR, "managed-settings.d"), True
    try:
        names = sorted(n for n in os.listdir(d) if n.endswith(".json") and not n.startswith("."))
    except (FileNotFoundError, NotADirectoryError):
        names = []
    except OSError:
        names, sure = [], False
    docs = [_doc(p) for p in [os.path.join(SYS_DIR, "managed-settings.json")] + [os.path.join(d, n) for n in names]]
    return [x for x in docs if x], sure and None not in docs


def _managed_docs(cfg):
    return _managed_read(cfg)[0]


def _plugins(docs):
    """{plugin id: bool} of the managed `enabledPlugins`, merged per id; a value that is not a boolean says nothing."""
    out = {}
    for doc in docs:
        if isinstance(doc.get("enabledPlugins"), dict):
            out.update(doc["enabledPlugins"])
    return {k: v for k, v in out.items() if isinstance(v, bool)}


def managed_plugins(cfg):
    """Plugins the organization turns on or off for config dir `cfg`: it beats the person's own `enabledPlugins`. {} when unreadable."""
    docs, sure = _managed_read(cfg)
    return _plugins(docs) if sure else {}


def off_rule(cfg):
    """reason(scope, pid="", proj="") -> why settings keep a Claude Code hook of config dir `cfg` from running: "managed-only" ·
    "all-off" · "all-off-managed", or "" when it runs. Reads each settings file once per rule object, so build one per request.
    ⚠Unknown is never off: any unreadable file, or a value that is not a boolean, gives ""."""
    docs, sure = _managed_read(cfg)
    vals, forced, files = {}, _plugins(docs), {}
    for doc in docs:   # the last file holding a key wins
        vals.update((k, doc[k]) for k in ("allowManagedHooksOnly", "disableAllHooks") if k in doc)

    def own(proj):
        """The person's own `disableAllHooks`: the first of project-local, project and user settings that holds the key decides."""
        base = os.path.join(proj, ".claude") if proj else ""
        for p in ([os.path.join(base, "settings.local.json"), os.path.join(base, "settings.json")] if base else []) + [os.path.join(cfg, "settings.json")]:
            if p not in files:
                d = _doc(p, CFG_READ_MAX)
                files[p] = None if d is None else {k: d[k] for k in ("disableAllHooks",) if k in d}
            if files[p] is None:
                return ""
            if files[p]:
                return "all-off" if files[p]["disableAllHooks"] is True else ""
        return ""

    def reason(scope, pid="", proj=""):
        if not sure:
            return ""
        if vals.get("disableAllHooks") is True:
            return "all-off-managed"
        if scope == "managed" or (pid and forced.get(pid) is True):
            return ""
        if vals.get("allowManagedHooksOnly") is True:
            return "managed-only"
        return "" if "disableAllHooks" in vals else own(proj)
    return reason


def own_off(cfg, pids=()):
    """Why no hook of the person's own (user settings, or one of plugins `pids`) runs in config dir `cfg`, or "" when one can."""
    rule = off_rule(cfg)
    whys = [rule("user")] + [rule("plugin", p) for p in pids]
    return "" if "" in whys else whys[0]


def _entries(docs):
    """(event, matcher as written, [hook objects]) per hook group of parsed settings; wrong-shaped parts are skipped."""
    for doc in docs:
        hs = doc.get("hooks")
        for ev, groups in (hs.items() if isinstance(hs, dict) else ()):
            for g in groups if isinstance(groups, list) else ():
                if isinstance(g, dict) and isinstance(g.get("hooks"), list):
                    yield ev, g.get("matcher"), [x for x in g["hooks"] if isinstance(x, dict)]


def _hooks(docs):
    """{event: [(matcher, canonical hook)]} of parsed settings. A hook with `if` may not run: left out."""
    out = {}
    for ev, m, hs in _entries(docs):
        for x in hs:
            if not x.get("if"):
                out.setdefault(ev, []).append((m, json.dumps(x, sort_keys=True)))
    return out


def _unsure(t):
    """True when the shell may split, expand or redirect token `t` in a way the split here did not follow."""
    return bool(_SHELL.search(t)) or "$" in _VAR.sub("", t)


def _interp(t, b):
    """Interpreter name when command token `t` (basename `b`) is one for certain, else "". ⚠`/opt/org/bin/env` is a script of that name."""
    nt = os.name == "nt"
    n = b[:-4] if nt and b.lower().endswith(".exe") else b
    sure = t == b or n != b or os.path.dirname(t) in _BIN_DIRS   # ⚠on Windows too: hooks run through Git Bash, so `/usr/bin/python3` is valid there
    return n if sure and n != "run" and HM_INTERP.fullmatch(n) else ""


def _path_interp(b, rest):
    """Interpreter name when a command token of basename `b` sits in any folder (venv, nvm, pyenv) and a script file follows it, else ""."""
    if b in ("env", "run", "npx", "uvx") or not HM_INTERP.fullmatch(b):
        return ""
    skip = _PY_FLAGS if b.startswith("python") else ("run",) if b in ("uv", "deno", "bun") else ()
    t = next((x for x in rest if x not in skip), "")
    return b if t.endswith(_EXTS) and "://" not in t and not (t.startswith("-") or _ASSIGN.match(t) or _unsure(t)) else ""


def script_at(cmd, own=False):
    """(tokens, index, interpreter) of a hook command: the index of the token that is certainly the script it runs, or -1.
    `own` (never for a managed hook): an interpreter outside _BIN_DIRS counts when a script file follows it (`/p/.venv/bin/python x.py`).
    ⚠When in doubt -1: any other token may be an argument, and a flag's value (`node --require x.js main.js`) can look like a script."""
    nt = os.name == "nt"
    if "$'" in cmd or (nt and re.search(r"\\[\s\"']", cmd)):   # quoting the split below does not know: it would cut a value in two
        return [], -1, ""
    try:
        lx = shlex.shlex((_QUOTED_NT if nt else _QUOTED).sub(lambda m: m.group().translate(_MASK) if m.group()[0] in "\"'" else m.group(), cmd), posix=True)
        lx.whitespace_split, lx.commenters, lx.whitespace = True, "", " \t\n"   # ⚠the shell does not split at \r
        if nt:   # ⚠`\` is a separator there, not an escape
            lx.escape = ""
        raw = list(lx)
    except ValueError:
        return [], -1, ""
    toks = [t.translate(_UNMASK) for t in raw]
    name, sub = "", False
    for i, t in enumerate(raw):
        first = name in ("", "env")   # a command goes here; after any other interpreter, its script
        if _unsure(t):
            break
        if _ASSIGN.match(t):
            if first:
                continue
            break
        if t.startswith("-"):
            if name.startswith("python") and t in _PY_FLAGS:
                continue
            break
        b = os.path.basename(t)
        if first and t in _KEYWORDS:   # `case "$X" in …`: showing «case» would read as a script of that name
            break
        it = (_interp(t, b) or (own and _path_interp(b, raw[i + 1:]))) if first else ""
        if it:
            name = it
            continue
        if t == "run" and name in ("uv", "deno", "bun") and not sub:
            sub = True
            continue
        if not first and not ("/" in t or (nt and "\\" in t) or b.endswith(_EXTS)):   # `npx pkg`, `bash word`: may be anything
            break
        return toks, i, name
    return toks, -1, name


def _label(cmd, own=False):
    """Basename of the script a hook runs, else the interpreter's name, or "". ⚠Arguments never go out (harness.cmd_name shows this too)."""
    toks, i, name = script_at(cmd, own)
    b = os.path.basename(toks[i]) if i >= 0 else ""
    return b if _NAME.fullmatch(b) and "://" not in toks[i] else name


def managed_groups(cfg):
    """{event: [{"matcher", "hooks": [{"type", "timeout"?, "command"?}]}]} of the managed hooks of config dir `cfg`, settings-shaped.
    ⚠The stripping is here so no consumer ever holds a command, path, url, prompt or env value."""
    out = {}
    for ev, m, hs in _entries(_managed_docs(cfg)):
        rows = []
        for x in hs:
            t, c, to = x.get("type", "command"), x.get("command"), x.get("timeout")
            if t == "command" and not (isinstance(c, str) and c.strip()):
                continue
            r = {"type": t if t in HM_TYPES else ""}
            if isinstance(to, (int, float)) and not isinstance(to, bool) and 0 < to < 1e9:   # NaN / Infinity would break the JSON reply
                r["timeout"] = to
            nm = _label(c) if t == "command" else ""
            if nm:
                r["command"] = nm
            rows.append(r)
        if rows and _EVENT.fullmatch(ev) and len(out.get(ev, ())) < HM_GROUPS_MAX:
            out.setdefault(ev, []).append({"matcher": m if isinstance(m, str) else "", "hooks": rows})
    return out


def _of(cfg):
    hit, now = _hm.get(cfg), time.monotonic()
    if hit and now - hit[0] < HM_TTL_S:
        return hit
    return _hm.put(cfg, (now, _hooks(_managed_docs(cfg)), _hooks([_doc(os.path.join(cfg, "settings.json"), CFG_READ_MAX) or {}])))


def _fit(hooks, ev, sub):
    return len({c for m, c in hooks.get(ev, ()) if hook_fits(m, sub, ev)})


def managed_firing(label, ev, name, num):
    """True when a firing of `num` hooks can only be the managed phase of account `label` ("" primary, None unknown): it ran as many
    hooks as managed settings match and fewer than the user settings alone would. ⚠Anything less certain stays False and the count
    keeps its «at most» mark (otel_hooks.hook_over)."""
    try:
        num = int(num)
    except (TypeError, ValueError):
        return False
    e, sep, sub = str(name or "").partition(":")
    if label is None or num < 1 or e != ev or not sep or sub in OHN_AMBIG:
        return False
    cfg = next((a["dir"] for a in claude_roots.accounts() if (a.get("primary") if label == "" else a.get("label") == label)), None)
    if not cfg:
        return False
    _t, managed, user = _of(cfg)
    return _fit(managed, ev, sub) == num < _fit(user, ev, sub)
