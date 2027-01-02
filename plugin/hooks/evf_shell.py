"""Finds the test/build/check/lint run in one shell command line, and whose exit code the call's is.

Pure reading: nothing is executed or stored. Stdlib only, Python 3.9, linear time.

HINT              cheap regex; no match = `find` cannot hit, so callers skip loading the rest
segments(cmd)     events in order: ("cmd", words, redirects, negated) · ("op", x) · ("open", kind, negated) · ("phase", word)
                  · ("close", redirects); [] = a shape the reader does not understand (`case`, an open quote ...)
kind_of(words)    "test" | "check" | "build" | "lint" for one simple command, else None
gate_runs(ev, cwd, match)   for evf_gate: the same reading of segments() for commands that `match` names
find(cmd, cwd)    None, or one dict for the call (test > check > build > lint):
  kind      the kind above
  dir       absolute folder the run started in (after `cd`, `--prefix`, `-p` ...)
  own_ok    True: a call that exits 0 means the run passed
  own_fail  True: a failed call's exit code is the run's own
  started   True: the run began · None: it began unless a command `&&`-joined before it failed (so unknown after a
            failed call) · False: it may never have begun (behind `||`, `if`, an earlier `exit`,
            a log folder that is not there)
  alone     True: nothing else in the call takes time, so the call's duration is the run's
  limited   True: a run of this kind is under `timeout`, so it may have been cut off
  runs      how many runs of this kind took place for sure (0 = none), each owes a summary; None: a loop, not countable
  gradle    None unless every run of a `test` call is Gradle's, else (n, pure): n = all Gradle commands of the line, each owes
            a build line (None: not countable) · pure = all of them are test runs
  names     one entry per run of this kind, in order: the test tool its command names (evf_cmd.RUNNERS) or None; a run in a loop
            has two, as it may be several
  cut       True: output of such a run went into a pipe or a file, so the call may show only a part of it
  part      True: that output also passed something that can drop its last lines (`head`, `grep`, a file); `tail`, `tee` and `cat` keep them
  pick      True: a run of this kind is `go test` with `-run` or `-skip`, so its package count says nothing about its size
  sure      True: every run of this kind is a Gradle command naming a task known to run tests, so its build line may say pass or fail
  spots     one dict per run of this kind, in order, for evf_code: i = its index in segments(cmd) · pipefail = it is on for sure ·
            by = the tool its command names or None · clean = its exit code is left in the shell right after it · red = a code other
            than 0 there is the run's own, not that of `timeout`, a redirect, a command joined before it or a run in another folder ·
            joined = a command `&&`-joined before it may have ended the list, so the run may not have started · tests = it is no
            Gradle command that may run no test (`checkstyleTest`)

⚠A wrong own_ok/own_fail is a false PASS/FAIL. Anything not understood must stay False.
⚠The text inside `$(...)`, backticks, heredocs, `bash -c`, `ssh` and quotes is never read as a command.
"""
import os
import re
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.append(_HERE)
from evf_cmd import ASSIGN, is_gradle, kind_of, may_gradle, picks_go, runner, sure_gradle, tool, unwrap  # noqa: E402,F401  (kind_of is part of this module's interface)

HINT = re.compile(r"(?s)\A(?=.*?(?:gradle|mvn|npm|npx|yarn|bun|node|go\b|cargo|test|jest|mocha))"
                  r"(?=.*?(?:[Tt]est|build|check|lint|verify|jest|mocha))")
is_dir = os.path.isdir   # ev_replay.py replaces it: old folders are gone
KINDS = ("test", "check", "build", "lint")   # priority of the one row per call
MAX_CMD = 200000    # longer lines are not read
MAX_DEPTH = 64
MAX_STATE = 64      # shell variables kept
MAX_EXPAND = 65536  # characters `$NAME` may put into the words of one line; past it a name stays unread

# ---- words. In a word, "\0{NAME}" is an unread $NAME and "\0()" an expansion that is never resolved; the three that hold an exit
# code say which: "\0(?)" `$?` · "\0(0)" `${PIPESTATUS[0]}` · "\0(1)" `${pipestatus[1]}` (the same one in zsh).
_CODES = {"${?}": "\0(?)", "${PIPESTATUS[0]}": "\0(0)", "${pipestatus[1]}": "\0(1)"}
_PIECE = re.compile(r"(?P<plain>[^\s'\"\\$`;&|()<>]+)|'(?P<sq>[^']*)'|(?P<tick>`(?:[^`\\]|\\.)*`)|\\(?P<cont>\r?\n)|\\(?P<esc>.)", re.S)
_DQ_PIECE = re.compile(r"(?P<plain>[^\"\\$`]+)|(?P<tick>`(?:[^`\\]|\\.)*`)|\\(?P<cont>\r?\n)|\\(?P<esc>[\"\\$`])|(?P<raw>\\.)", re.S)
_NAME = re.compile(r"\$(?:([A-Za-z_]\w*)|\{([A-Za-z_]\w*)\})")
_BRACE = re.compile(r"\$\{(?:[^{}'\"`\\]|\\.|'[^']*'|\"(?:[^\"\\]|\\.)*\")*\}", re.S)
_ANSI = re.compile(r"\$'((?:[^'\\]|\\.)*)'", re.S)
_OP = re.compile(r"&&|\|\||\|&|[;&|()]")
_REDIR = re.compile(r"&>>|&>|<<<|<<-|<<|<>|<&|>>|>&|>\||<|>")
_VAR = re.compile(r"\0\{(\w+)\}")


_LOOSE = re.compile(r"[*?\[{~]")


class Loose(str):
    """A word the shell may print otherwise than it stands: an unquoted `*`, `?`, `[`, `{`, `~` or a leading `=` (zsh: a command path)."""


class _Bad(Exception):
    """The line is not understood."""


def _dollar(s, i, depth, quoted):
    """(text, next index) of the expansion at `$`."""
    m = _NAME.match(s, i)
    if m:
        return "\0{%s}" % (m.group(1) or m.group(2)), m.end()
    c = s[i + 1:i + 2]
    if c == "(":
        return "\0()", _lex(s, i + 2, depth + 1)[1]
    if c == "{" or c == "'" and not quoted:
        m = (_BRACE if c == "{" else _ANSI).match(s, i)
        if not m:
            raise _Bad
        return _CODES.get(m.group(), "\0()") if c == "{" else m.group(1), m.end()
    if c and c in "0123456789@*#?$!-":
        return "\0(?)" if c == "?" else "\0()", i + 2
    return "" if c == '"' and not quoted else "$", i + 1   # $"..." is a plain quoted string


def _dquote(s, i, depth):
    """(text, next index) of the double-quoted text that starts at `i`."""
    out = []
    while s[i:i + 1] != '"':
        m = _DQ_PIECE.match(s, i)
        if m:
            out.append("\0()" if m.lastgroup == "tick" else "" if m.lastgroup == "cont" else m.group(m.lastgroup))
            i = m.end()
        elif s[i:i + 1] == "$":
            w, i = _dollar(s, i, depth, True)
            out.append(w)
        else:
            raise _Bad
    return "".join(out), i + 1


def _eol(s, i):
    j = s.find("\n", i)
    return len(s) if j < 0 else j


def _heredocs(s, i, here):
    """Index after the bodies of the pending heredocs."""
    for word, dash in here:
        while i < len(s):
            j = _eol(s, i)
            ln, i = s[i:j], j + 1
            if (ln.lstrip("\t") if dash else ln) == word:
                break
    return i


def _lex(s, i=0, depth=0):
    """([("w", text, bare) | ("o", operator) | ("r", operator, target)], next index); bare = nothing quoted or expanded.
    With `depth`, reads the body of `$(`, `<(` or an array up to its `)`."""
    if depth > MAX_DEPTH:
        raise _Bad
    toks, here, par = [], [], 0
    loose = False
    cur, bare, redir, dbl = [], True, None, False   # dbl: inside [[ ... ]], where operators are plain text
    while True:
        c, m = s[i:i + 1], _PIECE.match(s, i)
        if m and (cur or c != "#"):
            i, kind = m.end(), m.lastgroup
            if kind == "plain":   # the `[1]` of `$pipestatus[1]` is no pattern in zsh
                w = m.group()[3:] if cur[-1:] == ["\0{pipestatus}"] and m.group().startswith("[1]") else m.group()
                loose = loose or bool(_LOOSE.search(w)) or not cur and w[:1] == "="
            if kind != "cont":
                cur.append("\0()" if kind == "tick" else m.group(kind))
                bare = bare and kind == "plain"
            continue
        if c == "$" or c == '"':
            w, i = _dollar(s, i, depth, False) if c == "$" else _dquote(s, i + 1, depth)
            cur.append(w)
            bare = False
            continue
        if dbl and c and c in ";&|()<>":
            cur.append(c)
            i += 1
            continue
        if c and c in "<>" and s.startswith("(", i + 1) or not redir and c == "(" and (
                not s.startswith("()", i) if cur else s.startswith("((", i)):
            # <(command) · ((arithmetic)) · name=(array) · glob(x): text, not a subshell
            cur.append("\0()")
            bare, i = False, _lex(s, i + (1 if c == "(" else 2), depth + 1)[1]
            continue
        if cur:
            w = "".join(cur)
            if redir:
                toks.append(("r", redir, w))
                if redir in ("<<", "<<-"):
                    here.append((w, redir == "<<-"))
                redir = None
            elif not (bare and c and c in "<>" and w.isdigit()):   # the 2 of 2> is no word
                toks.append(("w", Loose(w) if loose else w, bare))
                dbl = not dbl if bare and w == ("]]" if dbl else "[[") else dbl
            cur, bare, loose = [], True, False
        if not c:
            break
        if c == "#":
            i = _eol(s, i)
        elif c == "\n":
            i, here = _heredocs(s, i + 1, here), []
            if not dbl:
                toks.append(("o", "\n"))
        elif c.isspace():
            i += 1
        elif redir or c in "'`\\":   # an operator where a target belongs, or an open quote
            raise _Bad
        elif _REDIR.match(s, i):
            redir = _REDIR.match(s, i).group()
            i += len(redir)
        else:
            op = _OP.match(s, i).group()
            i += len(op)
            par += (op == "(") - (op == ")")
            if par < 0:
                if depth:
                    return toks, i
                raise _Bad
            toks.append(("o", op))
    if redir or dbl or depth:
        raise _Bad
    return toks, i


# ---- structure
_OPEN = {"if": "fi", "while": "done", "until": "done", "for": "done", "select": "done", "{": "}", "(": ")"}
_PHASE = {"then": ("if",), "elif": ("if",), "else": ("if",), "do": ("while", "until", "for", "select")}


def _events(cmd):
    toks = _lex(cmd)[0]
    out, stack, i = [], [], 0
    words, reds, neg = [], [], False
    closed = func = False   # closed: right after `)`, `}`, `fi` or `done` · func: right after `name()`
    while i < len(toks):
        t, w = toks[i], toks[i][1]
        i += 1
        if t[0] == "r":
            (out[-1][1] if closed else reds).append(t[1:])   # after `}` or `done` it belongs to the whole group
            continue
        start = not words and (t[0] == "o" or t[2])
        if w == "(" and t[0] == "o" and words:
            if len(words) > 1 or toks[i:i + 1] != [("o", ")")]:
                raise _Bad
            words, func, i = [], True, i + 1
        elif start and w in _OPEN and not closed:
            if len(stack) >= MAX_DEPTH:
                raise _Bad
            stack.append((w, _OPEN[w]))
            out.append(("open", "func" if func else w, neg))
            neg = func = False
            if w in ("for", "select"):
                out += [("cmd", ["read"] + [x[1] for x in toks[i:i + 1]], [], False), ("op", ";")]   # its value is not read
                while i < len(toks) and toks[i][0] == "w" and toks[i] != ("w", "do", True):
                    i += 1
                i += toks[i:i + 1] == [("o", ";")]
        elif w == ")" and t[0] == "o" or start and t[0] == "w" and w in _OPEN.values():
            if words or reds or neg:
                out.append(("cmd", words, reds, neg))
            if not stack or stack.pop()[1] != w or func:
                raise _Bad
            out.append(("close", []))
            words, reds, neg, closed = [], [], False, True
        elif t[0] == "w":
            if closed or func or start and w in ("case", "function", "coproc", "repeat", "foreach"):
                raise _Bad
            if start and w in _PHASE:
                if not stack or stack[-1][0] not in _PHASE[w]:
                    raise _Bad
                out.append(("phase", w))
            elif start and w == "!":
                neg = not neg
            elif not (start and w == "time" and toks[i:i + 1] in ([("o", "(")], [("w", "{", True)])):
                words.append(w)
        else:
            if words or reds or neg:
                out.append(("cmd", words, reds, neg))
            words, reds, neg, closed = [], [], False, False
            joins = bool(out) and out[-1][0] in ("cmd", "close")
            if joins and not func:
                out.append(("op", {"\n": ";", "|&": "|"}.get(w, w)))
            elif w != "\n":
                raise _Bad
    if words or reds or neg:
        out.append(("cmd", words, reds, neg))
    if stack or func:
        raise _Bad
    return out


def segments(cmd):
    try:
        return _events(cmd) if isinstance(cmd, str) and len(cmd) <= MAX_CMD and "\0" not in cmd else []
    except _Bad:
        return []


# ---- the whole line. Shell state is a dict: cwd, pipefail, errexit, left (an `exit` was seen), "$NAME"; None = not known.


class _Frame(object):
    """One list of commands: the line itself, a group, a subshell, an if/loop body."""

    def __init__(self, kind, up, state, runs, neg=False):
        self.kind, self.saved = kind, dict(state)
        self.dead = kind == "func" or bool(up and (up.dead or up.skip))   # a function body does not run here
        self.ctl = neg or kind == "if" or kind in _PHASE["do"] or bool(up and up.ctl)
        self.loop = kind in _PHASE["do"] or bool(up and up.loop)
        self.maybe = bool(up and (up.maybe or up.ors))
        self.up_ands = bool(up and (up.ands or up.up_ands))
        self.touched, self.first, self.done = set(), len(runs), len(runs)   # done: runs before it are not in the last list
        self.start(state, runs)

    def start(self, state, runs):
        """A new `&&`/`||` list begins."""
        self.ands = self.ors = self.piped = self.skip = self.ok = self.neg = False
        self.pend = set()   # set only if an earlier command of this list succeeded: unknown once the list ends
        self.at, self.run0 = dict(state), len(runs)


def _expand(w, state):
    def value(m):
        v = state.get("$" + m.group(1)) or (state["cwd"] if m.group(1) == "PWD" else "")
        # ⚠`A=$A$A` repeated doubles the text each time; `room` is one list shared by every copy of the state
        if not v or len(v) > state["room"][0]:
            return m.group()
        state["room"][0] -= len(v)
        return v
    return _VAR.sub(value, w)


def _join(cwd, p):
    """Absolute folder for `p`, None when it cannot be known."""
    if p is None:
        return cwd
    p = os.path.expanduser(p)
    if "\0" in p or p[:1] in ("-", "~") or len(cwd or "") + len(p) > 4096 or not (cwd or os.path.isabs(p)):
        return None
    return os.path.normpath(os.path.join(cwd or "", p))


def _redirects_ok(reds, state):
    """False when a redirect fails: the shell then exits 1 without starting the command. None when that is not known."""
    known = True
    for op, w in reds:
        if op in ("<<", "<<-", "<<<") or op in (">&", "<&") and (w.isdigit() or w == "-") or w == "/dev/null":
            continue
        p = _join(state["cwd"], _expand(w, state))
        if p and not (os.path.exists(p) if op in ("<", "<>", "<&") else is_dir(os.path.dirname(p))):
            return False
        known = known and p and True
    return known


def _diverts(reds):
    """True when a redirect sends output away (`2>&1` does not). ⚠The descriptor is not known here: `2> x` counts too."""
    return any(op in (">", ">>", ">|", "&>", "&>>") or op == ">&" and not w.isdigit() for op, w in reds)


def _drops(ev, i, reds, runs=1):
    """True when the output of event i can lose its last lines on the way. ⚠Of two runs, `tail` can hide the first one's last lines."""
    while not _diverts(reds):
        if ev[i + 1:i + 2] != [("op", "|")]:
            return False
        e = ev[i + 2] if i + 2 < len(ev) else ("",)
        name = os.path.basename((e[1] or [""])[0]) if e[0] == "cmd" else ""
        if name not in ("tee", "cat") and not (name == "tail" and runs == 1):
            return True
        i, reds = i + 2, e[2]
    return True


# A `set` word that takes an option name from the next one. ⚠Not every letter behind the `o`: zsh reads `-oxtrace` as `-o xtrace`.
_SET_O = re.compile(r"[-+][abefhkmnptuvxBCEHPT]*o[eufvxET]*")


def _builtin(words, state):
    """(state keys it sets, cannot fail) for a command that only changes shell state, else None. Applies the change."""
    name, args = words[0], words[1:]
    if all(ASSIGN.match(w) for w in words) or name in ("export", "declare", "typeset", "readonly", "local"):
        names = set()
        for k, v in (w.split("=", 1) for w in words if ASSIGN.match(w)):
            known = "\0" not in v and k[-1] != "+" and len(state) < MAX_STATE
            state["$" + k.rstrip("+")] = v if known else None
            names.add("$" + k.rstrip("+"))
        return names, not any("\0(" in w for w in words)
    if name in ("cd", "pushd", "popd"):
        pos = [a for a in args if a == "-" or not a.startswith("-")]
        state["cwd"] = _join(state["cwd"], pos[0] if pos else "~") if len(pos) == 1 or name == "cd" and not pos else None
        return {"cwd"}, bool(state["cwd"] and is_dir(state["cwd"]))
    if name in ("unset", "read"):
        for a in args:
            state["$" + a] = None
        return {"$" + a for a in args}, False
    if name in ("set", "setopt", "unsetopt"):
        names, on, named = set(), name != "unsetopt", name != "set"
        for a in args:
            opt = a.replace("_", "").lower()
            if a[:1] in ("+", "-") and name == "set" and a not in ("-", "--"):
                on, named, opt = a[0] == "-", bool(_SET_O.fullmatch(a)), "errexit" if "e" in a else ""
                if "o" in a and not named:   # `-ouo pipefail errexit`: which names it takes is not read
                    state.update(pipefail=None, errexit=None)
                    names, opt = names | {"pipefail", "errexit"}, ""
            elif not named:   # ⚠`set pipefail` and `set -- pipefail` only set $1
                break
            else:
                named = name != "set"   # one name per `-o`
            sure = opt == a or name != "set"   # `PIPE_FAIL`, `nopipefail`: a name in zsh, an error in bash
            if opt == "nopipefail":
                opt, sure = "pipefail", False
            if opt in ("pipefail", "errexit"):
                state[opt] = on if sure or opt == "errexit" else None
                names.add(opt)
        return names, True
    if name in ("source", ".", "eval"):   # may turn on `set -e`
        state["errexit"] = None
        return {"errexit"}, False
    if name in ("exit", "return", "trap"):
        # what follows may not run (a trap: runs, but may replace the exit code)
        state["left"] = "trap" if name == "trap" and state["left"] is not True else True
        return set(), False
    return None


def _runs(ev, cwd, gate=None):
    """(every run in the line, commands that take time, Gradle commands as (countable, test run))
    With `gate`, a run is a command for which gate(words as typed, redirects, folder) gives keys, not one of a known tool."""
    state = {"cwd": cwd, "pipefail": False, "errexit": False, "left": False, "cut": False, "room": [MAX_EXPAND],
             "$HOME": os.path.expanduser("~")}
    runs, conns, others, stack, sep, gradle, left = [], [], 0, [], False, [], 0   # left: runs before the last `exit`
    f = _Frame("top", None, state, runs)
    for i, e in enumerate(ev):
        to_pipe = ev[i + 1:i + 2] == [("op", "|")]
        if e[0] == "op":
            op = e[1]
            if op == "|":
                # ⚠pipefail of the shell that owns this pipe, not of a subshell on its left
                conns.append("&&" if state["pipefail"] else "|")
                f.piped = True
                continue
            f.ands = f.ands or op == "&&" and not f.ok
            f.ors = f.ors or op == "||" and not f.ok
            f.skip, f.piped, f.neg = op == "||" and f.ok, False, False   # `cd <existing> || x`: x never runs
            sep = op == ";"   # a trailing `;` joins nothing, so it counts only once another command follows
            if not sep:
                conns.append(op)
            if op in (";", "&"):
                state.update(dict.fromkeys(f.pend))
                if op == "&":   # the whole list ran in a background subshell
                    for r in runs[f.run0:]:
                        r["bg"] = r["any"] = True   # `wait $!` can hand its code on
                    state = dict(f.at, left=state["left"])   # zsh: `exit 4 || x & y` ends the shell too
                f.start(state, runs)
            continue
        if e[0] == "phase":
            f.maybe = f.maybe or e[1] != "do" or f.kind in ("while", "until")
            continue
        if e[0] == "close":
            g, f, sep = f, stack.pop(), False
            state.update(dict.fromkeys(g.pend))
            opened = _redirects_ok(e[1], g.saved)
            for r in runs[g.first:] if to_pipe or f.piped or any(op[0] == "<" for op, _ in e[1]) else ():
                r["pipe"] = True
            for r in runs[g.first:] if not opened else ():
                r.update(fail=False, red=False, maybe=r["maybe"] or opened is False)
            for r in runs[g.first:] if to_pipe or _diverts(e[1]) else ():
                r["cut"] = True
                r["code"] = r["code"] and (not to_pipe or g.saved["pipefail"] is not False)
                r["part"] = r["part"] or _drops(ev, i, e[1], len(runs) - g.first)
            if g.dead or g.kind == "(" or f.piped or to_pipe:
                state = g.saved
                if g.kind != "(" and not to_pipe:   # zsh runs the last part of a pipe in the shell itself
                    state.update(dict.fromkeys(g.touched))
            else:
                f.touched |= g.touched
                if g.kind != "{":
                    state.update(dict.fromkeys(g.touched))
                elif f.ands or f.ors:
                    f.pend |= g.touched
            f.ok = f.skip
            continue
        if sep:
            conns.append(";")
            sep = False
            for r in runs[f.done:] if not f.ctl else ():   # ⚠not in an `if` or a loop: which of its lists ends the line is not read
                r["last"] = False
            f.done = len(runs)
        f.neg = f.neg or e[-1]   # `! a | b` turns the code of the whole pipe
        if e[0] == "open":
            stack.append(f)
            f = _Frame(e[1], f, state, runs, f.neg)
            continue
        if f.dead or f.skip:
            rest = unwrap(e[1])[0]
            if is_gradle(rest):   # a function body: it may run later, any number of times
                gradle.append((False, tool(rest)[0] == "test"))
            continue
        words, opened = [_expand(w, state) for w in e[1]], _redirects_ok(e[2], state)
        inner = dict(state) if f.piped or to_pipe else state   # a pipe's commands run in subshells
        done = _builtin(words, inner) if words else (set(), True)
        if done:
            f.ok = bool(done[1] and not f.neg and inner is state and opened)
            if inner is state:
                f.touched |= done[0]
                if f.ands or f.ors or done[0] == {"cwd"} and not f.ok:
                    f.pend |= done[0]
            elif not to_pipe:
                state.update(dict.fromkeys(done[0]))
            state["left"] = inner["left"]
            if words[:1] in (["exit"], ["return"]):   # `exit $?`, `[ $rc = 0 ] || exit 1`: any run before it may be the reason
                left = len(runs)
            continue
        f.ok = False
        others += 1
        rest, limited = unwrap(words)
        kind, folder = tool(rest)
        keys = gate(e[1], e[2], state["cwd"]) if gate else ()
        if gate:   # ⚠a gate may say `timeout 600 npm test` itself: 124 is then its own code
            kind, folder, limited = "gate" if keys else None, None, False
        if is_gradle(rest):
            gradle.append((not f.loop, kind == "test"))
        elif may_gradle(words) or may_gradle(rest):
            gradle.append((False, False))
        if kind:
            runs.append({
                "kind": kind, "dir": _join(state["cwd"], folder), "bg": False, "at": len(conns), "limited": limited,
                "keys": keys, "pipe": to_pipe or f.piped,   # pipe: one touches the run or a group around it
                "i": i, "pipefail": state["pipefail"] is True, "red": bool(opened) and not limited,
                "runner": runner(rest), "gradle": is_gradle(rest), "sure": sure_gradle(rest), "pick": picks_go(rest), "loop": f.loop,
                "cut": to_pipe or state["cut"] or _diverts(e[2]), "part": state["cut"] or _drops(ev, i, e[2]), "ctl": f.ctl or f.neg or bool(state["left"]),
                # last: in the last list of the line · code: its exit code gets through its pipe · any: it may end the line from anywhere
                "last": True, "code": not to_pipe or state["pipefail"] is not False, "any": state["errexit"] is not False,
                "maybe": f.maybe or f.ors or state["left"] is True or opened is False, "ands": f.ands or f.up_ands,
                # ⚠`timeout` replaces the code (124), and a failed redirect exits 1 before the run starts
                "fail": opened and not limited and state["errexit"] is False
                and not (f.piped and state["pipefail"] is not False)})
        state["cut"] = state["cut"] or words == ["exec"] and _diverts(e[2])   # `exec > log`: for the rest of the line
        state["left"] = words[0] == "exec" and len(words) > 1 or state["left"]
    bad = max([k for k, c in enumerate(conns) if c != "&&"] or [-1])
    for k, r in enumerate(runs):
        r["last"] = r["last"] or r["any"] or k < left
        clean = not (r["ctl"] or r["maybe"] or r["bg"])
        r["ok"] = clean and r["at"] > bad
        r["fail"] = clean and r["fail"] and not r["ands"] and r["at"] == len(conns)
    return runs, others, gradle


def _spot(r, here=True, by=None):
    """The `spots` entry of a run; here: it took place in the folder of the row."""
    return {"i": r["i"], "pipefail": r["pipefail"], "by": by,
            "clean": not (r["ctl"] or r["maybe"] or r["any"] or r["bg"] or r["loop"]),
            "red": r["red"] and not r["ands"] and here, "joined": r["ands"], "tests": r["sure"] or not r["gradle"]}


def gate_runs(ev, cwd, match):
    """([one dict per command that `match` names], commands that take time). dir, own_ok, own_fail as in `find`, for this run alone ·
    keys = what `match` gave · pipe = a pipe or an input redirect of a group touches it · spot = its entry for evf_code."""
    runs, others, _ = _runs(ev, os.path.normpath(cwd) if isinstance(cwd, str) and os.path.isabs(cwd) else None, match)
    return [{"dir": r["dir"], "keys": r["keys"], "own_ok": r["ok"], "own_fail": r["fail"], "pipe": r["pipe"], "spot": _spot(r)} for r in runs], others


def find(cmd, cwd):
    if not isinstance(cmd, str) or not HINT.search(cmd):
        return None
    runs, others, gradle = _runs(segments(cmd), os.path.normpath(cwd) if isinstance(cwd, str) and os.path.isabs(cwd) else None)
    seen = [r for r in runs if r["dir"] and not r["bg"]]
    if not seen:
        return None
    top = min(seen, key=lambda r: KINDS.index(r["kind"]))   # the first one of the best kind
    same = [r for r in runs if r["kind"] == top["kind"]]
    began = [None if r["ands"] else True for r in seen if r["kind"] == top["kind"] and r["dir"] == top["dir"] and not r["maybe"]]
    return {"kind": top["kind"], "dir": top["dir"],
            # ⚠`npm test; npm run test:e2e`: 0 says nothing about the first run
            "own_ok": all(r["ok"] for r in same),
            "own_fail": any(r["fail"] for r in same) and all(r["dir"] == top["dir"] for r in same),
            # ⚠A code other than 0 may come from such a run while its summary, read from cut output, is green. In doubt True.
            "red_cut": any(r["last"] and r["code"] and r["cut"] for r in same),
            "started": True if True in began else None if began else False,
            "alone": others == 1 and not top["loop"],
            "limited": any(r["limited"] for r in same),
            "runs": None if any(r["loop"] for r in same) else sum(1 for r in same if not (r["maybe"] or r["bg"])),
            "names": [r["runner"] for r in same for _ in range(2 if r["loop"] else 1)],
            "cut": any(r["cut"] for r in same),
            "part": any(r["part"] for r in same),
            "pick": any(r["pick"] for r in same),
            "sure": all(r["sure"] for r in same),
            "spots": [_spot(r, r["dir"] == top["dir"], r["runner"]) for r in same],
            "gradle": (len(gradle) if all(c for c, _ in gradle) else None, all(t for _, t in gradle))
            if top["kind"] == "test" and all(r["gradle"] for r in same) else None}
