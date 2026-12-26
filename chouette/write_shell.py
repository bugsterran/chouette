"""Shell and tool write detection for `write_repos` (pure: no filesystem, no clock).
Paths returned here never leave the server — `write_repos` keeps git root strings and, in memory, a time per file (AGENTS.md rule 1)."""
import io
import os
import re
import shlex
import tempfile
from chouette import gitinfo   # module access: `_HOME` (for `~`) and `pi_abs_path`; tests patch `gitinfo._HOME`
from chouette.write_shell_vars import WR_NEST_MAX, WR_VARS_MAX, _KEYWORDS, _Vars, _expand  # noqa: F401 (WR_* re-exported)

WR_DEPTH = 2               # `bash -c "..."` nesting followed
_LIT = "\x01"              # stands for a literal `$` (single quotes, `\\$`): this shell must not expand it
_SPENT = "$\x02"           # a `$` this shell expanded to a value we do not know: a nested shell must not expand it again


class _Implicit(str):
    """A cwd fallback target (literal-less script, xargs): never git-ignore checked, never an explicit write."""


class _GitW(str):
    """The work tree of a git write verb (`git -C d commit`): an explicit repo write, never git-ignore checked."""


class _NoFile(str):
    """A target that is named but gets no content: mkdir, touch, rmdir."""


class _Gone(_NoFile):
    """A path the command removes or moves away."""


class _Into(str):
    """A cp/mv destination, a file or a folder; `names` = the source names a folder would take."""
    names = ()


_HD_RE = re.compile(r"(?<!<)<<(-?)[ \t]*(?:'([^'\n]+)'|\"([^\"\n]+)\"|\\?([A-Za-z_][\w.-]*))")
_HD_MARK = re.compile(r"__SDHD(\d+)__")
_PUNCT = "();<>|&"
_OPS = ("&>>", "<<<", "&>", ">>", ">|", ">&", "<&", "<>", "<<", "&&", "||", "|&", ";;",
        ">", "<", "|", "&", ";", "(", ")")
_W_REDIR = (">", ">>", ">|", "&>", "&>>", ">&")
_R_REDIR = ("<", "<&", "<>", "<<", "<<<")
_WRAP_ARG = {"sudo": ("-u", "-g", "-h", "-p", "-C", "-D", "-U", "-T"), "env": ("-u", "-C", "-S"),
             "time": (), "nohup": (), "command": (),
             "xargs": ("-I", "-n", "-P", "-L", "-l", "-d", "-s", "-E", "-a")}
_GIT_W = ("commit", "checkout", "switch", "apply", "stash", "restore", "rm", "mv", "reset", "merge", "rebase",
          "cherry-pick", "pull", "revert", "am")
_GIT_KEEP = ("commit",)      # of _GIT_W: moves no file of the work tree
_GIT_QUIET = {"reset": ("--soft", "--mixed", "-q", "--quiet", "-N", "--"), "restore": ("--staged", "-S", "-q", "--quiet", "--")}
_PY_RE = re.compile(r"python[\d.]*")
_SCRIPT_W = re.compile(
    r"""\bopen\s*\([^\n]{0,200}?,\s*(?:mode\s*=\s*)?['"][wax][bt+]*['"]"""
    r"""|\.write_(?:text|bytes)\s*\(|\b(?:writeFile|appendFile)(?:Sync)?\s*\(|\bFile\.write\s*\("""
    r"""|\bDeno\.write(?:Text)?File|\bBun\.write\s*\(|\bshutil\.(?:copy\w*|move|rmtree)\s*\("""
    r"""|\bos\.(?:remove|unlink|rename|replace|makedirs)\s*\(|\.(?:unlink|mkdir|rename)\s*\(""")
# Cheap superset of every write form below (`_maybe_writes`): a command matching none of it is not shlex-parsed.
# ★Without it a cold sessions() build went 1.6 s -> 4.0 s (6184 Bash commands tokenised on the live set).
_CMD_RE = re.compile(r"(?:^|[\s;&|(`/'\"])(?:tee|rm|rmdir|mkdir|touch|truncate|cp|mv)(?=[\s;&|)'\"]|$)", re.M)
_SED_RE = re.compile(r"\bsed\b[^\n]*?\s-(?:-in-place|[A-Za-z]*i)")
_PERL_RE = re.compile(r"\bperl\b[^\n]*?\s-[A-Za-z0-9]*i")
_GIT_RE = re.compile(r"\bgit\b[^\n]*?\s(?:commit|checkout|switch|apply|stash|restore|rm|mv|reset|merge|rebase|cherry-pick"
                     r"|pull|revert|am)\b")
_SCRIPT_HINT = ("open", "write", "Write", "shutil", "os.", "unlink", "mkdir", "rename")
# Commands that change files they do not name. ⚠For the `blind` list only: they link no repo.
_JS_W = re.compile(r"\b(?:copyFile|cp|rm|unlink|rename)Sync\s*\(")
_BLIND_RE = re.compile(r"\b(?:patch|rsync|black|isort|rustfmt|gofmt|goimports|eslint|stylelint|prettier|biome|ruff)\b"
                       r"|\b(?:cargo|go)\s+(?:fmt|fix)\b|\bgit\b[^\n]*?\sclean\b|\bfind\b[^\n]*?\s-(?:delete|exec|execdir|ok)\b"
                       r"|\b(?:curl|wget|unzip|tar|ln|install|gsed|clang-format)\s|\bgit\b[^\n]*?\s(?:submodule|bisect)\b|" + _JS_W.pattern)
_FMT = {"black": (), "isort": (), "rustfmt": (), "patch": (), "gofmt": ("-w",), "goimports": ("-w",), "eslint": ("--fix",),
        "stylelint": ("--fix",), "prettier": ("--write", "-w"), "biome": ("--write", "--fix"), "ruff": ("--fix", "format"),
        "clang-format": ("-i",), "cargo": ("fmt", "fix"), "go": ("fmt", "fix")}   # name -> the arguments that make it write, () = always
_FMT_DRY = ("--check", "--check-only", "--diff", "--dry-run")
_RUNNER = re.compile(r"npx|bunx|npm|pnpm|yarn|uvx?|poetry|pipx|" + _PY_RE.pattern)
_INPLACE = re.compile(r"-(?:-in-place|[A-Za-z0-9]*i)")
_HARMLESS_REDIR = re.compile(r"\d*>&(?:\d+|-)|&?>>?\s*/dev/\w+")
_WCALLS = tuple(re.compile(p) for p in (   # write calls whose written path argument is a string literal (group 2)
    r"""\bopen\s*\(\s*(['"])([^'"\n]+)\1\s*,\s*(?:mode\s*=\s*)?['"][wax][bt+]*['"]""",
    r"""\bPath\s*\(\s*(['"])([^'"\n]+)\1\s*\)\s*\.(?:write_text|write_bytes|unlink|mkdir|rename)\s*\(""",
    r"""\b(?:writeFile|appendFile)(?:Sync)?\s*\(\s*(['"])([^'"\n]+)\1""",
    r"""\b(?:File\.write|Bun\.write|Deno\.write(?:Text)?File)\s*\(\s*(['"])([^'"\n]+)\1""",
    r"""\bshutil\.(?:copy\w*|move)\s*\([^,\n]+,\s*(['"])([^'"\n]+)\1""",   # destination = second argument
    r"""\b(?:shutil\.rmtree|os\.(?:remove|unlink|rename|replace|makedirs))\s*\(\s*(['"])([^'"\n]+)\1"""))
_NOFILE_CALL = re.compile(r"\bos\.makedirs|\.mkdir\s*\(")   # in the text of a _WCALLS match
_GONE_CALL = re.compile(r"\bshutil\.rmtree|\bos\.(?:remove|unlink|rename|replace)|\.(?:unlink|rename)\s*\(")
_INTO_CALL = re.compile(r"\bshutil\.(?:copy|move)")
_TWO_CALL = re.compile(r"\brename|\bos\.replace")     # names its source only
_DIR_CALL = re.compile(r"\bos\.makedirs\s*\(|\.mkdir\s*\(")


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


def _abs(p, cwd):
    """Absolute path of a shell word, or "" when it cannot be resolved (variables, `~user`, relative without cwd)."""
    if not p or "$" in p or "`" in p or _LIT in p:
        return ""
    if p == "~" or p.startswith("~/"):
        home = gitinfo._HOME
        return os.path.normpath(home + p[1:]) if home else ""
    if p.startswith("~"):
        return ""
    if os.path.isabs(p) or p.startswith("/"):   # ⚠py3.13+ on Windows: isabs("/tmp/x") is False
        return os.path.normpath(p)
    return os.path.normpath(os.path.join(cwd, p)) if cwd else ""


def _folder(p, cwd):
    """Folder that holds whatever a word with a glob or an unresolved variable stands for; "" = it can be anywhere."""
    if re.match(r"\$\{?TMPDIR\b", p):
        return tempfile.gettempdir()
    lit = re.split(r"[$`*?\[{%s]" % _LIT, p, maxsplit=1)[0]
    cut = max(lit.rfind("/"), lit.rfind(os.sep)) + 1   # ⚠an absolute path from `_abs` has "\\" on Windows
    return _abs(lit[:cut] or ("" if lit != p and p[:1] in "$`" + _LIT else "."), cwd)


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


def _call_kind(call):
    return _NoFile if _NOFILE_CALL.search(call) else _Gone if _GONE_CALL.search(call) else _Into if _INTO_CALL.search(call) else str


def _keep(seen, p):
    """Set seen[p] to what the command line leaves at that path. ⚠An equal str key keeps its first object: `_Implicit` must
    not mask a later write, and `rm f` before or after `> f` must not read the same."""
    old = seen.get(p)
    if old is None or isinstance(old, _Implicit) or not (
            isinstance(old, _GitW) or isinstance(p, (_Implicit, _GitW)) or type(p) is _NoFile):
        seen[p] = p


def _script(base, args, bodies, cwd, blind):
    """Targets of a python/node/ruby/bun/deno segment whose inline code writes, else []."""
    code, pos, mod, i = [], [], False, 0
    flag = ("-c",) if _PY_RE.fullmatch(base) else ("-e", "--eval", "-p", "--print")
    while i < len(args):
        a = args[i]
        i += 1
        if a in flag and i < len(args):
            code.append(args[i])
            i += 1
        elif a == "-m":
            mod = True
            break
        elif base == "deno" and a == "eval" and i < len(args) and not pos:
            code.append(args[i])
            i += 1
        elif a == "-" or not a.startswith("-"):
            pos.append(a)
    if mod:
        return []
    if not pos or pos[0] == "-":
        code.extend(bodies)              # a heredoc is code only when no script file is named
    src = "\n".join(code).replace(_LIT, "$")
    writes = bool(src) and _SCRIPT_W.search(src)
    if writes or _JS_W.search(src):
        rest = _DIR_CALL.sub("", src)
        for rx in _WCALLS:               # a literal path is named below
            rest = rx.sub(lambda m: m.group(0) if _TWO_CALL.search(m.group(0)) or not _abs(m.group(2), cwd) else "", rest)
        if _SCRIPT_W.search(rest) or _JS_W.search(rest):
            blind.append(_Implicit(cwd))
    if not writes:
        return []
    # ⚠Only a literal in the written argument counts: a read path or `sys.path.insert(0, '/x')` is not a target.
    hits = [(m.start(), _call_kind(m.group(0))(p)) for rx in _WCALLS for m in rx.finditer(src)
            if not m.group(2).startswith("/dev/") for p in [_abs(m.group(2), cwd)] if p]
    last = {}
    for _at, p in sorted(hits, key=lambda x: x[0]):   # the last call of the script on a path decides
        _keep(last, p)
    lits = [last[p] for _at, p in hits]
    return lits or ([_Implicit(cwd)] if cwd else [])


def _git_still(sub, rest):
    """True when this git write verb surely changes no file of the work tree (a new branch here, the index, the stash list).
    ⚠git takes shortened options (`--har`): one that is not listed here counts as a change."""
    if sub in _GIT_KEEP:
        return True
    if sub == "apply":
        return "--apply" not in rest and any(r in ("--check", "--stat", "--numstat") for r in rest)
    if sub == "stash":
        return rest[:1] in (["list"], ["show"], ["drop"])
    if any("$" in r or "`" in r or _LIT in r for r in rest):
        return False
    if sub in ("checkout", "switch"):    # a start point can hold other files
        new = [r for r in rest if r not in ("-q", "--quiet")]
        return len(new) == 2 and new[0] in {"checkout": ("-b",), "switch": ("-c", "--create")}[sub] and not new[1].startswith("-")
    if sub not in _GIT_QUIET or sub == "restore" and not {"--staged", "-S"} & set(rest):
        return False
    return all(r in _GIT_QUIET[sub] or not r.startswith("-") or sub == "restore" and r.startswith("--source=") for r in rest)


def _git(args, cwd, blind):
    g, i = cwd, 0
    while i < len(args):
        a = args[i]
        if a == "-C" and i + 1 < len(args):
            g = _abs(args[i + 1], g) if g or os.path.isabs(args[i + 1]) else ""
            i += 2
        elif a in ("-c", "--git-dir", "--work-tree", "--namespace"):
            i += 2
        elif a.startswith("-"):
            i += 1
        else:
            break
    verb, rest = "".join(args[i:i + 1]), args[i + 1:]
    if (verb == "clean" and not any(re.match(r"-[a-z]*n|--dry-run", a) for a in rest)
            or verb == "submodule" and {"update", "add", "deinit", "foreach"} & set(rest)
            or verb == "bisect" and rest[:1] and rest[0] not in ("log", "view", "visualize", "terms")):
        blind.append(g)
    elif i < len(args) and args[i] in _GIT_W and not _git_still(args[i], args[i + 1:]):
        blind.append(g)
    if i >= len(args) or args[i] not in _GIT_W or not g:
        return []
    sub, rest = args[i], args[i + 1:]
    if sub == "stash" and rest[:1] and rest[0] in ("list", "show"):
        return []
    if sub == "apply" and any(r in ("--check", "--stat", "--numstat") for r in rest):
        return []
    return [_GitW(g)]                    # ⚠explicit: a commit/merge/rebase writes the repo even from an ignored cwd


def _strip_wrappers(words):
    """(argv without leading VAR=x / keywords / sudo env time nohup command xargs, via_xargs)."""
    xargs = False
    while words:
        w = words[0]
        if re.match(r"^[A-Za-z_]\w*=", w) or w in _KEYWORDS:
            words = words[1:]
            continue
        base = os.path.basename(w)
        if base not in _WRAP_ARG:
            break
        xargs = xargs or base == "xargs"
        i, wa = 1, _WRAP_ARG[base]
        while i < len(words) and (words[i].startswith("-") or (base == "env" and "=" in words[i])):
            i += 2 if words[i] in wa else 1
        words = words[i:]
    return words, xargs


_FILE_CMDS = ("tee", "rm", "rmdir", "mkdir", "touch", "truncate", "cp", "mv", "sed", "perl")


def _rewrites(words, cwd, depth):
    """Folder in which a formatter, patch, rsync or `find -exec` changes files it does not name, or None."""
    names = [os.path.basename(w) for w in words[:4]]
    k = next((i for i, n in enumerate(names) if n in _FMT), None)
    if k is not None and (k == 0 or _RUNNER.fullmatch(names[0])):
        args = words[k + 1:]
        if (not _FMT[names[k]] or set(args) & set(_FMT[names[k]])) and not set(args) & set(_FMT_DRY):
            return _Implicit(cwd)
    if names[0] == "rsync" and len(words) > 2 and ":" not in words[-1]:
        return _folder(words[-1].rstrip("/") + "/", cwd)
    if names[0] == "find":
        at = next((i for i, w in enumerate(words) if w in ("-exec", "-execdir", "-ok")), None)
        got = []
        if "-delete" in words or at is not None and (_cmd_targets(words[at + 1:], [], cwd, depth, got) or got):
            return _folder(words[1] + "/", cwd) if len(words) > 1 and not words[1].startswith("-") else _Implicit(cwd)
    return None


def _others(base, args, cwd):
    """`_Into` destinations and folders written by commands that link no repo: downloads, links, install, unpacking, gsed."""
    out, names, dirs = [], [], []
    after = lambda *fl: next((args[k + 1] for k, a in enumerate(args[:-1]) if a in fl), "")
    if base == "gsed":
        out = _sed(args)
    elif base in ("curl", "wget"):
        c, word = ("o", "--output") if base == "curl" else ("O", "--output-document")
        flags = r"-[^\W%s]*" % ("AbcCdDeEFHKmoPQrtTuUwxXyYz" if base == "curl" else "aABDeiIlOoPQRtTUwX")   # up to one with a value: -XPOST
        for k, a in enumerate(args):
            m = re.match(r"(?:%s%s|%s(?:=|\Z))" % (flags, c, word), a)
            if m:
                out += [a[m.end():]] if a[m.end():] else args[k + 1:k + 2]
        if base == "curl" and any(re.match(flags + "O|--remote-name", a) for a in args) or (
                base == "wget" and not out and "--spider" not in args):   # named by the address
            dirs = [after("-P", "--output-dir") or "."]
    elif base in ("ln", "install") and "-d" not in args:
        pos = _positionals(args, ("-m", "-o", "-g", "-S", "-t"))
        pos += [after("-t")] if "-t" in args else ["."] if base == "ln" and len(pos) == 1 else []
        out, names = pos[1:][-1:], pos[:-1]
    elif base == "tar" and (re.match(r"[a-zA-Z]*x", args[0] if args else "") or any(
            re.match(r"-[a-zA-Z]*x|--extract|--get", a) for a in args)):
        dirs = [after("-C", "--directory") or "."]
    elif base == "unzip" and not any(re.match(r"-[a-zA-Z]*[ltpvzZ]", a) for a in args):
        dirs = [after("-d") or "."]
    got = [_folder(d.rstrip("/") + "/", cwd) for d in dirs]
    for w in out:
        p = _Into(_abs(w, cwd))
        p.names = tuple(os.path.basename(x.rstrip("/")) for x in names)
        if w and w != "-" and not p.startswith("/dev/"):
            got.append(p or _folder(w, cwd))
    return got


def _cmd_targets(words, bodies, cwd, depth, blind):
    """Targets of one command; `blind` takes the folder of each write it cannot name."""
    words, xargs = _strip_wrappers(words)
    if not words:
        return []
    base, args = os.path.basename(words[0]), words[1:]
    d = _rewrites(words, cwd, depth)
    if d is not None:
        blind.append(d)
    blind += _others(base, args, cwd)
    if xargs and base in _FILE_CMDS + ("gsed", "ln", "install") and base not in ("mkdir", "touch", "rmdir") and (
            base not in ("sed", "gsed", "perl") or any(_INPLACE.match(a) for a in args)):
        blind.append(_Implicit(cwd))     # names from stdin
    kind = {"rm": _Gone, "rmdir": _NoFile, "mkdir": _NoFile, "touch": _NoFile}.get(base, str)
    if base == "sed":
        rel = _sed(args)
    elif base == "perl":
        rel = _perl(args)
    elif base in ("tee", "rm", "rmdir"):
        rel = _positionals(args)         # ⚠no value-taking flags: `rm -r build` targets build
    elif base == "touch":
        rel = _positionals(args, ("-d", "-r", "-t"))
    elif base == "mkdir":
        rel = _positionals(args, ("-m",))
    elif base == "truncate":
        rel = _positionals(args, ("-s", "-r"))
    elif base in ("cp", "mv"):
        tdir = next((args[k + 1] for k, a in enumerate(args[:-1]) if a == "-t"), "")
        tdir = tdir or next((a.split("=", 1)[1] for a in args if a.startswith("--target-directory=")), "")
        pos = _positionals(args, ("-t", "-S"))
        rel, src = [tdir] if tdir else (pos[-1:] if len(pos) >= 2 else []), pos if tdir else pos[:-1]
        if rel:
            dst = _Into(_abs(rel[0], cwd))
            dst.names = tuple(os.path.basename(x.rstrip("/")) for x in src)
            blind += [_folder(r, cwd) for r in rel + (src if base == "mv" else []) if r and not _abs(r, cwd)]
            return [p for p in [dst] + [_Gone(_abs(r, cwd)) for r in src if base == "mv"] if p and not p.startswith("/dev/")]
    elif base == "git":
        return _git(args + ["$"] if xargs else args, cwd, blind)   # "$": more arguments, not known
    elif _PY_RE.fullmatch(base) or base in ("node", "ruby", "bun", "deno"):
        return _script(base, args, bodies, cwd, blind)
    elif base in ("bash", "sh", "zsh"):
        code = next((args[k + 1] for k, a in enumerate(args[:-1]) if re.fullmatch(r"-[a-z]*c[a-z]*", a)), None)
        if depth >= WR_DEPTH:
            if any(_maybe_writes(x) for x in ([code] if code else bodies)):
                blind.append(_Implicit(cwd))
            return []
        if code is not None:
            return write_targets(code.replace("$", _SPENT).replace(_LIT, "$"), cwd, depth + 1, blind)
        return [t for b in bodies for t in write_targets(b, cwd, depth + 1, blind)]
    else:
        return []
    if not rel and xargs and base in _FILE_CMDS and cwd:
        return [_Implicit(cwd)]          # file names come from stdin: they are under the effective cwd
    blind += [_folder(r, cwd) for r in rel if r and kind is not _NoFile and not _abs(r, cwd)]
    return [kind(p) for p in (_abs(r, cwd) for r in rel) if p and not p.startswith("/dev/")]


def _maybe_writes(flat):
    """Cheap superset of every write form: False means no form below can match (substring gates before each regex)."""
    if ">" in flat and ">" in _HARMLESS_REDIR.sub("", flat):
        return True
    if _CMD_RE.search(flat):
        return True
    if ("sed" in flat and _SED_RE.search(flat)) or ("perl" in flat and _PERL_RE.search(flat)):
        return True
    if "git" in flat and _GIT_RE.search(flat):
        return True
    return any(h in flat for h in _SCRIPT_HINT) and bool(_SCRIPT_W.search(flat))


def write_targets(cmd, cwd, _depth=0, blind=None):
    """Absolute paths a shell command line writes (pure: no filesystem, no clock). [] when it cannot tell.
    `blind` (a list) takes the folder of each write it sees but cannot name, "" = anywhere, and `_others()`; ⚠it never changes
    the result."""
    flat = cmd.replace("\\\n", " ") if isinstance(cmd, str) else ""
    named = _maybe_writes(flat)
    if not named and (blind is None or not _BLIND_RE.search(flat)):
        return []
    blind = [] if blind is None else blind
    cwd = cwd if isinstance(cwd, str) and os.path.isabs(cwd) else ""
    header, bodies = _split_heredocs(cmd)
    try:
        toks = _lex_line(_flatten(header)) + [(";", True, False)]
    except ValueError:
        blind.append(_Implicit(cwd))
        return []                        # unclosed quote: a false link is worse than a missed one
    out, words, redirs, va, op = [], [], [], _Vars(toks), ";"

    def flush(nxt):
        nonlocal cwd
        n = len(va.frames)
        own = va.enter(list(words), i)       # ⚠before `_expand`: `else touch $X` must not see the `then` branch's X
        words[:], redirs[:] = [_expand(x, va.env) for x in words], [_expand(x, va.env) for x in redirs]
        va.assign(own, ";" if len(va.frames) > n else op, nxt)
        marks = [int(m.group(1)) for m in map(_HD_MARK.fullmatch, words) if m]
        w = [x for x in words if not _HD_MARK.fullmatch(x)]
        b = [bodies[n] for n in marks if n < len(bodies)]
        for r in redirs:
            p = _abs(r, cwd)
            if p and not p.startswith("/dev/"):
                out.append(p)
            elif r and not p:
                blind.append(_folder(r, cwd))
        ww, _x = _strip_wrappers(w)
        if ww and ww[0] in ("cd", "pushd"):
            dest = next((a for a in ww[1:] if not a.startswith("-")), "~")
            cwd = _abs(dest, cwd) if dest != "-" else ""
        elif ww and ww[0] == "popd":
            cwd = ""                     # unknown directory: relative targets are dropped
        else:
            out.extend(_cmd_targets(w, b, cwd, _depth, blind))
        del words[:], redirs[:]
        va.end(nxt)
    i = 0
    while i < len(toks):
        tok, is_op, fd = toks[i]
        i += 1
        if not is_op:
            if not (fd and i < len(toks) and toks[i][1] and toks[i][0] in _W_REDIR + _R_REDIR):
                words.append(tok)
            continue
        if tok in _W_REDIR or tok in _R_REDIR:
            nxt = toks[i] if i < len(toks) else None
            if nxt is None or nxt[1]:
                continue                 # `>(cmd)` process substitution or a dangling redirect
            i += 1
            if tok in _W_REDIR and not (tok == ">&" and (nxt[0].isdigit() or nxt[0] == "-")):
                redirs.append(nxt[0])
            continue
        is_fn = tok == "(" and toks[i:i + 1] == [(")", True, False)] and len(words) in (1, 2) and "=" not in words[-1]
        flush(tok)
        op = tok
        if tok == "(":
            va.push("(", i, cwd)
            va.fn = is_fn
        elif tok == ")":
            cwd = va.close_paren(cwd)        # a subshell's cd and variables end with it
    flush(";")
    seen = {}
    for p in out:
        _keep(seen, p)
    return list(seen.values()) if named else []   # ⚠without `blind` this line was never parsed (`xargs sed -n` marks its cwd)


_EDIT_TOOLS = ("Edit", "Write", "MultiEdit", "NotebookEdit")


def tool_write_targets(name, inp, line_cwd, blind=None):
    """Absolute paths one tool call writes: Claude edit tools · pi edit/write · Bash / pi bash. Other tools -> []."""
    if not isinstance(inp, dict):
        return []
    cwd = line_cwd if isinstance(line_cwd, str) and os.path.isabs(line_cwd) else ""
    if name in _EDIT_TOOLS:
        p = inp.get("file_path") or inp.get("notebook_path")
        p = _abs(p, cwd) if isinstance(p, str) else ""
        return [p] if p else []
    if name in ("edit", "write"):
        p = inp.get("path")
        p = gitinfo.pi_abs_path(p, cwd) if isinstance(p, str) else ""
        return [p] if p else []
    if name in ("Bash", "bash"):
        return write_targets(inp.get("command"), cwd, 0, blind)
    return []
