"""Shell variable tracking for `write_shell`: what `$X` is known to be at each command (pure, `re` only)."""
import re

_KEYWORDS = ("{", "}", "!", "if", "then", "do", "else", "elif", "while", "until", "fi", "done")
_ASG_RE = re.compile(r"([A-Za-z_]\w*)=(.*)", re.S)
_VAR_RE = re.compile(r"\$(?:([A-Za-z_]\w*)|\{([A-Za-z_]\w*)\})")
_DECL = ("export", "local", "declare", "typeset", "readonly")
WR_VAR_MAX = 1024                        # longer values are unknown: `A=$A$A` repeated would double without end
WR_NEST_MAX, WR_VARS_MAX = 32, 200       # more open blocks or names than this: every variable is unknown (cost stays linear)


def _expand(w, env):
    """`$X` / `${X}` replaced where this command line gave X one plain value; anything else keeps its `$` (= unresolved)."""
    return _VAR_RE.sub(lambda m: env.get(m.group(1) or m.group(2)) or m.group(0), w) if "$" in w else w


_SURE = ("cd", "pushd", "mkdir", "set", "echo", "export")   # taken to succeed, as `cd` already is for the cwd
_LOOPS = ("for", "while", "until", "select")
_CLOSE = ("fi", "done", "esac", "}")
_SET_RE = re.compile(r"([A-Za-z_]\w*)(?:\[[^\]]*\])?\+?=")       # `X=` `X+=` `X[0]=`
_NAME_RE = re.compile(_SET_RE.pattern + r"|([A-Za-z_]\w*)$")       # the same, or a bare name (`read X`)


class _Vars:
    """Shell variables while one command line is walked. ⚠None = unknown: a wrong value would link a repo nobody wrote in.
    A block (`if` `case` loop `{` function `(`) is a frame [kind, env before, names it may change, (cur, sure) before, cwd]."""

    def __init__(self, toks):
        self.toks, self.env, self.frames, self.last = toks, {}, [], None
        self.cur, self.sure = {}, True       # this list: {name: (value before, conditional)} · only `_SURE` commands so far
        self.off, self.parens, self.scan = False, 0, len(toks) + 500   # gave up · open `(` · tokens loops may still look at
        self.fn, self.dead = False, set()    # next block is a function body · names a later function call may set

    def give_up(self):
        self.off, self.env, self.cur = True, {}, {}

    def set(self, n, v):
        if self.off or len(self.env) >= WR_VARS_MAX:
            return self.give_up()
        self.env[n] = v
        for f in reversed(self.frames):
            if f[0] == "(":
                break                        # a subshell's variables end with it
            if f[0] == "fn" or f[1].get(n) != v:
                f[2].add(n)

    def forget(self):
        for n in [*self.env, ""]:            # "" in `dead` = a function that may set any name
            self.set(n, None)

    def push(self, kind, i, cwd=""):
        fn, self.fn = self.fn, False
        self.parens += kind == "("
        if len(self.frames) >= WR_NEST_MAX:
            self.give_up()
        loop = not self.off and kind == "loop" and not any(f[0] == "loop" for f in self.frames)
        self.frames.append(["fn" if fn and kind == "{" else kind, dict(self.env), set(), (self.cur, self.sure), cwd])
        self.cur, self.sure = {}, True
        # ⚠A body also runs after the assignments below it: a loop's next round, a function's later call.
        if fn and self.env:
            if self.last is None:            # name -> last place it is assigned (once per command line, so O(n))
                self.last = {n: k for k, t in enumerate(self.toks) for n in self.named(t)}
            self.env = {n: None if self.last.get(n, -1) >= i else v for n, v in self.env.items()}
        depth = 0
        while loop and self.env and i < len(self.toks) and depth >= 0:
            t, i, self.scan = self.toks[i], i + 1, self.scan - 1
            depth += (t[0] in _LOOPS) - (t[0] == "done")
            self.env.update((n, None) for n in self.named(t) if n in self.env)
            if self.scan < 0:
                self.give_up()               # loops without their `done`

    @staticmethod
    def named(t):
        """[name] when a token assigns it or is the bare name (`read X`), else []."""
        m = None if t[1] else _NAME_RE.match(t[0])
        return [m[m.lastindex]] if m else []

    def branch(self):
        """`else` / `elif` / `;;`: what an earlier branch may have changed is unknown."""
        if self.frames and self.frames[-1][0] != "(" and not self.off:
            f = self.frames[-1]
            self.env = {**f[1], **dict.fromkeys(f[2])}

    def pop(self):
        self.branch()
        f = self.frames.pop()
        self.parens -= f[0] == "("
        if self.off:
            return f[4]
        self.cur, self.sure = f[3][0], False
        if f[0] == "(":
            self.env = f[1]
        for n in f[2]:
            self.set(n, None)
        if f[0] == "fn":
            self.dead |= f[2]
        return f[4]

    def close_paren(self, cwd):
        """cwd after `)`. ⚠A case pattern (`x)`) closes no subshell."""
        if self.frames and self.frames[-1][0] == "case" or not self.parens:
            return cwd
        while self.frames[-1][0] != "(":
            self.pop()
        return self.pop()

    def enter(self, words, i):
        """Open and close the blocks named by the leading keywords -> the simple command's own words."""
        while words:
            w = words[0]
            if w == "function":
                self.fn, words = True, words[2:]
                continue
            if w in ("else", "elif"):
                self.branch()
            elif w in _CLOSE:
                if self.frames and self.frames[-1][0] != "(":
                    self.pop()
            elif w in _LOOPS or w in ("if", "case", "{"):
                self.push("loop" if w in _LOOPS else w, i)
                if w in ("for", "select", "case"):
                    if w != "case" and words[1:]:
                        self.set(words[1], None)
                    return []
            elif w not in _KEYWORDS:
                self.fn = False
                break
            words = words[1:]
        return words

    def assign(self, words, op, nxt):
        """Track one simple command between the operators `op` and `nxt`."""
        while words and words[0] in ("time", "command", "builtin"):
            words = words[1:]
        k = next((j for j, w in enumerate(words) if not _SET_RE.match(w)), len(words))
        cmd, args = words[k] if words[k:] else None, words[k + 1:]   # ⚠None = no command; `""` is one
        if self.off or cmd in ("eval", ".", "source"):
            return self.forget()
        lost = []
        if cmd in ("read", "mapfile", "readarray", "getopts", "unset", "let"):
            lost = [n for w in args if not w.startswith("-") for n in re.findall(r"[A-Za-z_]\w*", w)]
        elif cmd == "printf":
            lost = [n for f, n in zip(args, args[1:]) if f == "-v"]
        elif cmd in _DECL:
            keep = all(re.fullmatch(r"-[grx]+", w) for w in args if w.startswith("-"))   # `-i` `-u` `-n` change the value
            lost = [re.split(r"\W", w)[0] for w in args if not keep or ("=" not in w and cmd not in ("export", "readonly"))]
            words, cmd = [w for w in args if keep and _SET_RE.match(w)], None
        for n in lost:
            self.set(n, None)
        self.sure = self.sure and (cmd is None or cmd in _SURE)
        for w in words if cmd is None else ():   # `X=1 cmd` sets X for cmd only
            m = _ASG_RE.fullmatch(w)
            n, v = _SET_RE.match(w).group(1), _expand(m.group(2), self.env) if m else ""
            plain = v and len(v) <= WR_VAR_MAX and not re.search(r"[\s$`*?\[\x01]", v)
            known = plain and op not in ("||", "|", "|&") and nxt not in ("|", "|&") and not self.dead & {n, ""}
            cond = op == "&&" and not self.sure
            if n not in self.cur or cond and not self.cur[n][1]:
                self.cur[n] = (self.env.get(n), cond)      # the value before the first conditional one
            self.set(n, v if known else None)

    def end(self, tok):
        """The operator after a command. ⚠`a && X=1` is certain only up to the end of that list, `X=1 &` never after it."""
        if tok in ("&&", "(", ")"):
            return
        for n, (old, cond) in self.cur.items():
            if tok == "&" or cond and self.env.get(n) != old:
                self.set(n, None)
        if tok not in ("||", "|", "|&"):
            self.cur, self.sure = {}, True
        if tok.startswith(";;"):
            self.branch()
