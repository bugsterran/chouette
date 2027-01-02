"""Recognises a declared pipeline gate in one Bash call and says whether it passed.

key(gate)   12 hex characters that name a `gate` string. ⚠The viewer computes the same (chouette/gate_rows.py): change both.
judge(...)  [{"repo", "gk": sorted keys, "res": "pass" | "fail" | None, "alone", "at"}]
  res None: the gate ran, but its result is not sure · at: its place in the line · alone: the gate was the whole call, or the only
  command in it that takes time
rows(...)   the rows to write: the one of today with `gk` where it speaks of a gate, and `gate` rows for the rest

Two ways, both word for word:
  whole call    the command, or what follows `cd /abs/dir &&`, is the gate text (any gate, `A && B` too): the call's code is its code
  one command   a gate that is one simple command stands in a longer line: its code is the call's own (evf_shell own_ok, own_fail)
                or was printed right after it (evf_code.gate)

⚠A wrong "pass" is the worst error. A shape that is not understood must give nothing.
⚠Metadata only (AGENTS.md rule 1): only the two words and the hashes leave this module, never the command, output or a code.
Pure but for os.path and the callbacks. Stdlib only, Python 3.9.
"""
import collections
import hashlib
import os
import re
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.append(_HERE)
import evf_code   # noqa: E402
import evf_shell   # noqa: E402

MAX_KEYS = 8   # of one row
# ⚠Stricter than ev_hook._CD: a target the shell may read otherwise than it stands (`"~/a"`, `/a*`, `$X`) is no match.
# `C:/x` is a folder on Windows only: elsewhere it is no absolute path and _Repos drops it.
_CD = re.compile(r"""\s*cd[ \t]+(?:"((?:[A-Za-z]:)?/[^"$`\\]*)"|'((?:[A-Za-z]:)?/[^']*)'|((?:(?:[A-Za-z]:)?/|~/)[^\s"'&|;<>()$`\\*?\[{~]*))\s*&&\s*""")
_QUOTED = re.compile(r"""["'\\\n\r#]""")   # with one of these, spaces may count
_CD_WORD = re.compile(r"\b(?:cd|pushd|popd|chdir)\b")
_NOT_ONE = re.compile(r"[;&|<>()$`\n]")
_MOVES = ("cd", "pushd", "popd")
# Commands that change what the rest of the line does in a way that is not read here.
_SHELL = frozenset(("exec", "alias", "setopt", "unsetopt", "shopt", "emulate", "enable", "disable", "hash", "source", ".", "eval", "chdir",
                    "z", "zi", "j", "logout", "bye"))
_LEAD = ("time", "command", "builtin", "noglob", "nocorrect", "env", "-")
_STATE = _SHELL | frozenset(_MOVES + ("set", "exit", "return", "trap"))   # behind a word of _LEAD evf_shell does not see them
_SET = re.compile(r"[-+][eux]*o?|pipefail|errexit|nounset|xtrace")   # ⚠`-n` runs nothing, `-C` makes `> log` fail
# A syntax error in bash (3.2 is the one of macOS), so nothing ran · a blank that is part of a word for the shell, not for evf_shell.
_UNREAD = re.compile(r"(?<!\S)!\s+!(?!\S)|\|&|&>>|[^\S \t\r\n]")
_STRICT_EXP = re.compile(r"\$\{|\$\(\(|\$\[")   # expansions that can be an error: `${X:?}`, `${a.b}`, `$((1/0))`
_NOUNSET = re.compile(r"[-+][a-z]*u[a-z]*|nounset")
# They run in the shell itself, so a pattern without a match ends the whole line in zsh, not only the command.
_BUILTIN = frozenset(("echo", "print", "printf", "test", "[", "true", "false", ":", "export", "declare", "typeset", "local", "readonly",
                      "read", "set", "unset", "kill", "wait", "type", "which", "cd", "pushd", "popd", "trap", "exit", "return", "ulimit", "umask"))


_SETS = frozenset(("export", "declare", "typeset", "local", "readonly", "read", "unset", "integer", "float", "getopts"))
# ★2027-01-02, zsh 5.9 and bash 3.2: an assignment to one of these ends the line. `options=x; <gate>` never starts the gate in zsh.
_OWNED = frozenset("""
    ARGC EGID EUID GID HISTCMD LINENO PPID TTYIDLE UID ZSH_EVAL_CONTEXT ZSH_SUBSHELL status zsh_eval_context zsh_scheduled_events aliases builtins
    commands dis_aliases dis_builtins dis_functions dis_functions_source dis_galiases dis_patchars dis_reswords dis_saliases funcfiletrace
    funcsourcetrace funcstack functions functions_source functrace galiases history historywords jobdirs jobstates jobtexts keymaps modules
    nameddirs options parameters patchars reswords saliases termcap terminfo userdirs usergroups widgets
    BASHOPTS BASH_ARGC BASH_ARGV BASH_LINENO BASH_SOURCE BASH_VERSINFO FUNCNAME GROUPS SHELLOPTS""".split())
_ARRAYS = frozenset("argv cdpath fignore fpath mailpath manpath module_path path pipestatus psvar signals".split())   # `export path=x` only
_USER_DIR = re.compile(r"~[^/]")   # `ls ~nobody`: an error of the whole line in zsh
_MILD = frozenset(("", "cd", "pushd", "mkdir", "export", "true", ":"))   # "": only assignments
_IDENT = re.compile(r"[A-Za-z_]\w*", re.ASCII)


def key(gate):
    return hashlib.sha256(gate.strip().encode("utf-8", "surrogatepass")).hexdigest()[:12]


def _flat(s):
    return re.sub(r"[ \t]+", " ", s.strip(" \t\n\r"))


def _same(cmd, gate):
    """True when two texts are one command line: the same text, or the same but for the number of blanks where no blank can count."""
    a, b = cmd.strip(" \t\n\r"), gate.strip(" \t\n\r")
    return a == b or not (_QUOTED.search(a) or _QUOTED.search(b)) and _flat(a) == _flat(b)


def _eq(a, b):
    # ⚠Loose is a str, so without the type `pytest 'a*'` equals `pytest a*`
    return a == b and [type(w) for w in a] == [type(w) for w in b]


def _one(gate):
    """Words of a gate that is one simple command without redirect, `!` or expansion, else None."""
    ev = evf_shell.segments(gate)
    if len(ev) != 1 or ev[0][0] != "cmd" or ev[0][2] or ev[0][3] or not ev[0][1] or any("\0" in w for w in ev[0][1]):
        return None
    return ev[0][1]


def _detached(gate):
    """True when a gate ends with `&`: its code is not that of the work."""
    ev = evf_shell.segments(gate)
    while ev and ev[-1][0] == "close":
        ev.pop()
    return ev[-1] == ("op", "&") if ev else gate.rstrip().endswith("&")


def _stays(gate, root):
    """True when the folder after the call tells the one it began in. ⚠An event can name the folder that the call itself went to."""
    if not _CD_WORD.search(gate):
        return True
    ev, stack = evf_shell.segments(gate), []
    for e in ev:
        if e[0] == "open":
            stack.append(e[1])
        elif e[0] == "close":
            stack.pop()
        if e[0] == "cmd" and "(" not in stack and _CD_WORD.search(" ".join(e[1][:2])):
            to = e[1][1] if len(e[1]) == 2 and e[1][0] == "cd" and type(e[1][1]) is str else "/"
            if to[:1] in ("/", "-", "") or "\0" in to or {"..", os.path.basename(root)} & set(to.split("/")):
                return False
    return bool(ev)


def _self_recording(gate, repo):
    """True when the gate's own script writes its evidence row (`scripts/check.sh --fast`): a second row would count it twice."""
    if _NOT_ONE.search(gate) or gate.lstrip().startswith("!") or not os.path.isfile(os.path.join(repo, "scripts", "evidence_rec.py")):
        return False
    import pl_guard   # its GATE_MODES is the one list of them; loaded only in a repo that has that script
    return pl_guard.gate_mode(gate) is not None


class _Repos(object):
    """Gates by the folder a run started in. ⚠Only the root of a repo counts: in `packages/a` the same words test one package."""

    def __init__(self, gates_of, repo_of):
        self.gates_of, self.repo_of, self.memo = gates_of, repo_of, {}

    def at(self, d):
        """(repo, [gate]) or ("", [])."""
        if d not in self.memo:
            repo = self.repo_of(d, None) if d and os.path.isabs(d) and os.path.isdir(d) else ""
            found = [g for raw in self.gates_of(d).values() for g in raw] if repo and repo == os.path.realpath(d) else []
            self.memo[d] = repo, [g for g in found if not _self_recording(g, repo)]
        return self.memo[d]


def _whole(cmd, cwd, repos):
    """(repo, [keys]) of the gates that the whole call is."""
    m = _CD.match(cmd)
    if m:
        d = os.path.expanduser(next(g for g in m.groups() if g is not None))
        repo, gates = repos.at(d)
        rest = cmd[m.end():]
        # ⚠`cd /a && x & y` leaves the `cd` in the background with `x`
        hit = [g for g in gates if _same(cmd, g) or _same(rest, g) and ("op", "&") not in (evf_shell.segments(g) or [("op", "&")])]
    else:
        repo, gates = repos.at(cwd)
        hit = [g for g in gates if _same(cmd, g) and _stays(g, repo)]
    return repo, [key(g) for g in hit if not _detached(g)]


def _plain(ev):
    """False when a command of the line can change what the others do (a function, an alias, a sourced file, an unread name), or when
    bash or zsh takes the line for a syntax error: then nothing ran, and its code 1 is no gate's."""
    for i, e in enumerate(ev):
        before = ev[i - 1] if i else ("",)
        if e[:2] == ("open", "func") or e[0] in ("cmd", "open") and e[-1] and before == ("op", "|") \
                or e[0] in ("phase", "close") and before[0] in ("open", "phase"):   # `{ }`, `then fi`
            return False
        if e[0] != "cmd":
            continue
        words = e[1]
        if not words and not e[2] or words == ["time"] or "}" in words \
                or any(evf_shell.ASSIGN.match(a) and b in ("time", "!") for a, b in zip(words, words[1:])):
            return False
        k = next((k for k, w in enumerate(words) if not (w in _LEAD or w.startswith("-") or evf_shell.ASSIGN.match(w))), len(words))
        name = words[k] if k < len(words) else ""
        # ⚠`$X` can be `cd`, and zsh takes `functions[npm]=true` for a definition
        if name in (_STATE if k else _SHELL) and not (name in (".", "source") and not k and len(words) == 2 and words[1].endswith("/bin/activate")) \
                or name.startswith("\0(") or re.fullmatch(r"\0\{\w+\}", name) or "[" in name and name not in ("[", "[["):
            return False
        if name == "set" and not all(_SET.fullmatch(w) for w in words[1:]):
            return False
    return True


def _named(words):
    """The words from the command name on: `X=1 export status=1` and `time export status=1` end the line in zsh too."""
    k = next((k for k, w in enumerate(words) if not (w in _LEAD or evf_shell.ASSIGN.match(w))), len(words))
    return words[k:] or [""]


def _bad_set(words, fixed):
    """True when a command may set a name that it must not, which ends the line; adds the names that it makes read-only to `fixed`."""
    name, *args = _named(words)
    for w in words:   # also `status=1 cmd`; ⚠not any assignment: `LOG=x; <gate>` with code 1 is a real fail
        if not evf_shell.ASSIGN.match(w):
            break
        if w.partition("=")[0].rstrip("+") in _OWNED | fixed:
            return True
    if name == "printf":
        return "-v" in args and bool((_OWNED | _ARRAYS | fixed) & set(args))
    if name not in _SETS:
        return False
    opts = "".join(w[1:] for w in args if w[:1] in ("-", "+"))
    names = [w.partition("=")[0].rstrip("+") for w in args if w[:1] not in ("-", "+")]
    number = name in ("integer", "float") or name != "read" and bool(set(opts) & set("iEF"))   # `n=1/0` is then an error, now or later
    if name == "local" or number and any("=" in w and not w.partition("=")[2].isdigit() for w in args) or not all(_IDENT.fullmatch(n) for n in names) \
            or (_OWNED | _ARRAYS | fixed) & set(names):
        return True
    if number or name == "readonly" or name != "read" and "r" in opts:
        fixed.update(names)
    return False


def _may_abort(cmd, ev, i):
    """True when the shell may have ended the line before event i ran: `${X:?}`, `$X` under `set -u`, a pattern without a match in zsh,
    a read-only name that is set, a `break` outside of a loop.
    ⚠Of several lines bash then goes on with the next one, so a later `echo $?` shows the code of that error."""
    strict, fixed, loops = bool(_STRICT_EXP.search(cmd)), set(), []
    for k, e in enumerate(ev):
        if e[0] == "close" and any("\0(" in w and strict or evf_shell._LOOSE.search(w) for _, w in e[1]):   # of a group that may hold the gate
            return True
        if k > i or e[0] not in ("cmd", "open", "close"):
            continue
        if e[0] == "close":
            loops.pop()
            continue
        if e[0] == "open":
            loops.append(e[1] in ("while", "until"))
            if e[1] in ("for", "select"):   # its list of values is not in the events
                return True
            continue
        words, name = e[1], _named(e[1])[0]
        if any("\0(" in w and strict or evf_shell._LOOSE.search(w) for _, w in e[2]) or name == "set" and any(_NOUNSET.fullmatch(w) for w in words):
            return True
        shell = name in _BUILTIN or bool(words) and isinstance(words[0], evf_shell.Loose) and name != "[["
        if k < i and words and (any("\0()" in w and strict or isinstance(w, evf_shell.Loose) and (shell and w != "[" or _USER_DIR.match(w)) for w in words)
                                or name in ("break", "continue") and True not in loops or _bad_set(words, fixed)):
            return True
    return False


def _out_only(reds, d):
    """True when the redirects of a gate only send its output away, to files it can write. ⚠With another input it is another command."""
    for op, w in reds:
        p = os.path.join(d, w)
        if op[0] == "<" or "\0" not in w and not (op == ">&" and (w.isdigit() or w == "-")) and os.path.exists(p) and (os.path.isdir(p) or not os.access(p, os.W_OK)):
            return False
    return True


def _fed(ev, i):
    """True when event i may read another input than the shell's: from a pipe, or from a redirect of a group."""
    return any(e[0] == "close" and any(op[0] == "<" for op, _ in e[1]) for e in ev) \
        or any(k and ev[k - 1] == ("op", "|") for k, e in enumerate(ev[:i + 1]) if k == i or e[0] == "open")


def _reached(ev, i):
    """True when event i ran whatever the commands before it did: no `&&`, `||`, condition, loop, `exit` or `set -e` can have left it out.
    A `cd x &&` or `cd x || exit 1` is no such doubt: the gate was found in that folder, so it is there."""
    levels, mild = [""], False   # one per open group: why the next command may be left out
    for e in ev[:i]:
        if e[0] == "open":
            levels.append("" if e[1] in ("(", "{") else "group")
        elif e[0] == "close":
            levels.pop()
            mild = False
        elif e[0] == "phase":
            levels[-1] = "group"
        elif e[0] == "op" and e[1] in ("&&", "||"):
            if not mild or e[1] == "||":
                levels[-1] = levels[-1] or ("mild" if mild else e[1])
        elif e[0] == "op" and e[1] != "|":
            levels[-1] = "" if levels[-1] != "group" else "group"
        elif e[0] == "cmd":
            name = _named(e[1])[0]
            if name in ("exit", "return") and levels[-1] != "mild" or name == "set" and any(re.match(r"-[a-z]*e|errexit", w) for w in e[1]):
                return False
            mild = name in _MILD
    return not any(levels)


def _inside(cmd, cwd, repos, rc, odd, output, skip):
    """[(repo, keys, res, alone, index in the line)] of the gates that stand in the line as one simple command."""
    ev = evf_shell.segments(cmd)
    if not ev or _UNREAD.search(cmd) or not _plain(ev):
        return []
    memo = {}

    def match(words, reds, d):
        if d not in memo:
            memo[d] = [(_one(g), key(g)) for g in repos.at(d)[1]]
        keys = tuple(k for w, k in memo[d] if w and _eq(words, w) and k not in skip)
        return keys if keys and _out_only(reds, d) else ()

    # ⚠The folder of the event may be the one that a `cd` of this very call went to: then only an absolute target is known.
    moved = any(e[0] == "cmd" and e[1][:1] and e[1][0] in _MOVES for e in ev)
    runs, others = evf_shell.gate_runs(ev, None if moved else cwd, match)
    times = collections.Counter(tuple(evf_shell.unwrap(e[1])[0]) for e in ev if e[0] == "cmd") if runs else {}
    out = []
    for r in runs:
        i = r["spot"]["i"]
        # ⚠Twice in one call (also as `time <gate>`) has no one result
        if times[tuple(evf_shell.unwrap(ev[i][1])[0])] != 1:
            continue
        aborted = _may_abort(cmd, ev, i)
        if r["pipe"]:
            res = None
        elif not odd and rc == 0 and r["own_ok"]:
            res = "pass"
        elif not odd and rc and r["own_fail"]:
            res = None if aborted and rc in (1, 127) else "fail"   # the codes of such an end
        # ⚠128 and more: the call was killed, perhaps before its echo, and the gate can print the same line
        elif rc < 128 and not aborted:
            res = evf_code.gate(cmd, *output(), spot=r["spot"])
        else:
            res = None
        # ⚠`make verify && npm test | cat`: the summary can be that of the first command, and the gate never started
        if res or not aborted and _reached(ev, i) and not _fed(ev, i):
            out.append((repos.at(r["dir"])[0], r["keys"], res, others == 1, i))
    return out


def judge(cmd, cwd, gates_of, repo_of, rc, odd, output):
    """gates_of(dir) -> {normalised gate: [gate as declared]} · repo_of(dir, None) -> root · rc: exit code of the call, 0 only when it
    is known · odd: a success that Claude Code explained, so the code was not 0 · output() -> (text, True when a part is missing)."""
    repos = _Repos(gates_of, repo_of)
    repo, keys = _whole(cmd, cwd, repos)
    got = [(repo, keys, "fail" if rc else "pass", True, None)] if keys and not odd else []
    got += _inside(cmd, cwd, repos, rc, odd, output, set(keys) if got else ())
    found = {}
    for repo, keys, res, alone, at in got:
        found.setdefault((repo, res, alone, None if res else at), set()).update(keys)
    return [{"repo": p, "gk": sorted(k)[n:n + MAX_KEYS], "res": r, "alone": a, "at": at} for (p, r, a, at), k in found.items() for n in range(0, len(k), MAX_KEYS)]


def rows(row, run, mark, head_of, found):
    """Rows to write. row: the one of today or None · run: evf_shell.find() of the call or None · mark: the fixed fields of a `gate` row ·
    found: judge(). `row` itself is not changed."""
    row, more = row and dict(row), []
    for g in found:
        mine = row and "gk" not in row and row["repo"] == g["repo"]
        if g["res"] is None:
            # ⚠Not a result of the gate: it ran again and its output says so much. Only when the row speaks of this very run.
            if mine and row["kind"] == "run" and run["kind"] == "test" and [s["i"] for s in run["spots"]] == [g["at"]] and run["started"] is not False \
                    and row["res"] in ("pass", "fail"):
                row["gk"] = g["gk"]
        elif mine and g["alone"] and row["kind"] == "check" and (row["rc"] == 0) == (g["res"] == "pass"):
            row["gk"] = g["gk"]
        else:   # ⚠a kind of its own: the readers of check, ci and run rows (commit gates, findings) must not count it
            more.append(dict(mark, repo=g["repo"], head=head_of(g["repo"]), gk=g["gk"], res=g["res"]))
    return ([row] if row else []) + more
