"""Shell text of one command for `write_shell`: heredocs, tokens, and the file operands among a command's arguments.
Text only: no path is resolved here (no `os`). Never imports `write_shell`."""
import io
import re
import shlex

_LIT = "\x01"              # stands for a literal `$` (single quotes, `\\$`): this shell must not expand it
_SPENT = "$\x02"           # a `$` this shell expanded to a value we do not know: a nested shell must not expand it again

_HD_RE = re.compile(r"(?<!<)<<(-?)[ \t]*(?:'([^'\n]+)'|\"([^\"\n]+)\"|\\?([A-Za-z_][\w.-]*))")
_HD_MARK = re.compile(r"__SDHD(\d+)__")
_PUNCT = "();<>|&"
_OPS = ("&>>", "<<<", "&>", ">>", ">|", ">&", "<&", "<>", "<<", "&&", "||", "|&", ";;",
        ">", "<", "|", "&", ";", "(", ")")


def _split_heredocs(cmd):
    """(header with each heredoc replaced by a `__SDHDn__` word, [bodies]) — bodies are never shell-parsed."""
    lines, hdr, bodies, i = cmd.split("\n"), [], [], 0
    while i < len(lines):
        ln, pend = lines[i], []
        i += 1

        def rep(m, ln=ln, pend=pend):
            if ln[:m.start()].count("'") % 2:
                return m.group(0)        # inside single quotes: literal `<<`
            pend.append((m.group(2) or m.group(3) or m.group(4), m.group(1) == "-", not m.group(4) or "\\" in m.group(0)))
            return " __SDHD%d__ " % (len(bodies) + len(pend) - 1)
        hdr.append(_HD_RE.sub(rep, ln))
        for delim, dash, _quoted in pend:
            body = []
            while i < len(lines):
                b = lines[i]
                i += 1
                if (b.lstrip("\t") if dash else b) == delim:
                    break
                body.append(b)
            bodies.append("\n".join(body))
        for k, (_d, _t, quoted) in enumerate(pend):
            if not quoted:                   # the outer shell expands this body before a nested shell reads it
                b = len(bodies) - len(pend) + k
                bodies[b] = re.sub(r"\\\$|\$", lambda m: "$" if len(m.group(0)) > 1 else _SPENT, bodies[b])
    return "\n".join(hdr), bodies


def _lex_line(s):
    """[(token, is_op, fd_prefix)] of a flattened header; raises ValueError on an unclosed quote."""
    lx = shlex.shlex(io.StringIO(s), posix=True, punctuation_chars=True)
    lx.whitespace_split = True
    lx.commenters = ""                   # comments are already gone (`_flatten`); an in-word `#` is literal
    out, prev = [], 0
    while True:
        tok = lx.get_token()
        if tok is None:
            break
        pos = lx.instream.tell()
        start, prev = prev, pos
        if tok and not tok.strip(_PUNCT):
            # ⚠The last raw char is shlex's one-char lookahead; a quote/escape before it means the token was quoted.
            raw = s[start:pos - 1]
            if "'" not in raw and '"' not in raw and "\\" not in raw:
                out.extend((op, True, False) for op in _split_ops(tok))
                continue
        out.append((tok, False, tok.isdigit() and s[pos - 1:pos] in ("<", ">")))   # `2>&1`: the 2 is an fd
    return out


def _split_ops(tok):
    out, i = [], 0
    while i < len(tok):
        op = next((o for o in _OPS if tok.startswith(o, i)), tok[i])
        out.append(op)
        i += len(op)
    return out


def _flatten(h):
    """Header with comments dropped, `\\`-newlines joined and unquoted newlines turned into `;` (one pass, O(n))."""
    out, q, i, n, prev = [], "", 0, len(h), " "
    while i < n:
        c = h[i]
        if q == "'":
            q = "" if c == "'" else q
            c = _LIT if c == "$" else c
        elif c == "\\" and h[i + 1:i + 2] == "$":
            i += 1
            c = _LIT
        elif c == "\\" and i + 1 < n:
            if not q and h[i + 1] == "\n":
                i += 2
                continue
            out.append(c)
            i += 1
            c = h[i]
        elif q:
            q = "" if c == '"' else q
        elif c in "'\"":
            q = c
        elif c == "#" and (prev.isspace() or prev in _PUNCT):
            j = h.find("\n", i)
            i = n if j < 0 else j
            continue
        elif c == "\n":
            c = " ; "
        out.append(c)
        prev = c[-1]
        i += 1
    return "".join(out)


def _positionals(args, with_arg=()):
    out, i, end = [], 0, False
    while i < len(args):
        a = args[i]
        if end or a == "-" or not a.startswith("-"):
            out.append(a)
        elif a == "--":
            end = True
        elif a in with_arg:
            i += 1
        i += 1
    return out


def _sed(args):
    """Targets of `sed`, or [] unless it edits in place (`-i*`, `--in-place*`, a short cluster with `i`)."""
    inplace, script, pos, i, end = False, False, [], 0, False
    while i < len(args):
        a = args[i]
        i += 1
        if end or a == "-" or not a.startswith("-"):
            pos.append(a)
        elif a == "--":
            end = True
        elif a.startswith("--in-place"):
            inplace = True
        elif a.startswith(("--expression", "--file")):
            script = True
            i += 0 if "=" in a else 1
        elif a.startswith("--"):
            continue
        elif a.startswith("-i"):
            inplace = True
            if a == "-i" and i < len(args) and re.fullmatch(r"(\.[\w.-]*)?", args[i]):
                i += 1                   # BSD `-i ''` / `-i .bak`
        else:
            inplace = inplace or "i" in a[1:]
            if a[-1] in "ef":
                script = True
                i += 1
    if not inplace:
        return []
    return pos if script else pos[1:]


def _perl(args):
    inplace, script, pos, i = False, False, [], 0
    while i < len(args):
        a = args[i]
        i += 1
        if a == "--":
            pos.extend(args[i:])
            break
        if a.startswith("-") and len(a) > 1 and not a.startswith("--"):
            inplace = inplace or "i" in a[1:]
            if a[-1] in "eE":
                script = True
                i += 1
        elif not a.startswith("-"):
            pos.append(a)
    if not inplace:
        return []
    return pos if script else pos[1:]
