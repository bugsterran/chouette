"""Expression language (EL) for template previews: find, parse and evaluate `${...}` / `#{...}` — pure, stdlib only.

Approximate EL 3: literals, `.`/`[]` access, not/!/-/empty, arithmetic, lt/gt/le/ge/eq/ne, and/or, `? :`, parens and
a few `fn:` functions. ⚠Nothing is executed: method calls, lambdas, assignment and unknown functions raise ElError
(the renderer shows an «EL error» placeholder). A missing property is None and prints as "".
AST nodes are tuples: lit · id · get · not · neg · empty · bin · tern · fn. Owns `EL_LEN_MAX`, `EL_DEPTH_MAX`, `EL_FUNCS`, `SCOPES`,
`SCAN_FAILS`.
"""
import bisect
import html
import json
import math
import re
from array import array

EL_LEN_MAX = 2000              # chars inside one ${...}; a longer run stays template text
EL_DEPTH_MAX = 64              # parser nesting (parens, unary chains, precedence levels) — bounds eval recursion too
SCOPES = frozenset(("pageScope", "requestScope", "sessionScope", "applicationScope"))
_KW = {"and": "&&", "or": "||", "not": "!", "eq": "==", "ne": "!=", "lt": "<", "gt": ">", "le": "<=", "ge": ">=",
       "div": "/", "mod": "%", "empty": "empty"}
_CONST = {"true": True, "false": False, "null": None}
_BIN = {"||": 1, "&&": 2, "==": 3, "!=": 3, "<": 4, ">": 4, "<=": 4, ">=": 4, "+": 5, "-": 5, "*": 6, "/": 6, "%": 6}
_TOK = re.compile(r"""\s*(?:
 (?P<num>\d+\.\d*(?:[eE][+-]?\d+)?|\.\d+(?:[eE][+-]?\d+)?|\d+(?:[eE][+-]?\d+)?)
|(?P<str>'(?:[^'\\]|\\.)*'|"(?:[^"\\]|\\.)*")
|(?P<fn>[A-Za-z_]\w*:[A-Za-z_]\w*(?=\s*\())
|(?P<id>[A-Za-z_$][\w$]*)
|(?P<op>&&|\|\||==|!=|<=|>=|[-+*/%!<>?:.\[\](),])
)""", re.X | re.S)
_OPEN = re.compile(r"[$#]\{")
_SPECIAL = re.compile(r"[{}'\"\\]")
SCAN_FAILS = 8                 # failed el_end scans of one text before ElEnds builds its table
EL_FUNCS = {"fn:length": 1, "fn:escapeXml": 1, "fn:contains": 2, "fn:containsIgnoreCase": 2, "fn:startsWith": 2,
            "fn:endsWith": 2, "fn:toUpperCase": 1, "fn:toLowerCase": 1, "fn:trim": 1}    # name -> argument count
_ESC = re.compile(r"\\(.)", re.S)


class ElError(ValueError):
    """Expression the preview cannot parse or evaluate."""


class Safe(str):
    """Text already HTML-escaped (fn:escapeXml or a captured template body); emitted without a second escape."""


# ── find ────────────────────────────────────────────────────────────────────

def el_end(text, i):
    """Index just past the `}` closing the `${`/`#{` at `i` (brace and quote balanced), or -1 (unclosed or too long)."""
    j, depth, q = i + 2, 1, None
    lim = min(len(text), j + EL_LEN_MAX + 1)
    while j < lim:
        ch = text[j]
        if q:
            if ch == "\\":
                j += 2
                continue
            if ch == q:
                q = None
        elif ch == "'" or ch == '"':
            q = ch
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return j + 1
        j += 1
    return -1


class ElEnds(object):
    """`el_end` for many openers of one text. ⚠A failed scan costs up to EL_LEN_MAX steps, so a text of unclosed openers
    took a minute: after SCAN_FAILS of them one right-to-left pass answers for every position, with the same results."""

    def __init__(self, text):
        self.text, self.fails, self.sp = text, 0, None

    def end(self, i):
        if self.sp is None:
            j = el_end(self.text, i)
            self.fails += j < 0
            if self.fails >= SCAN_FAILS:
                self._build()
            return j
        k = self.close[bisect.bisect_left(self.sp, i + 2)]
        p = self.sp[k]
        return p + 1 if k < self.none and p <= i + 2 + EL_LEN_MAX else -1

    def _build(self):
        """sp = offsets of the special chars; close[k] = index in sp of the `}` that ends depth 1 when read from k."""
        text = self.text
        sp = array("i", (m.start() for m in _SPECIAL.finditer(text)))
        n = self.none = len(sp)                         # index n = «none»
        sp.append(len(text) + 2)                        # sentinel: past the end and next to no char
        close, sq, dq = (array("i", [n]) * (n + 2) for _ in range(3))    # sq/dq[k]: the quote ending a string read from k
        for k in range(n - 1, -1, -1):
            ch = text[sp[k]]
            nx = k + 1
            close[k], sq[k], dq[k] = close[nx], sq[nx], dq[nx]
            if ch == "\\":                              # skips one char inside a string only
                if sp[nx] == sp[k] + 1:
                    sq[k], dq[k] = sq[k + 2], dq[k + 2]
            elif ch == "}":
                close[k] = k
            elif ch == "{":
                close[k] = close[close[nx] + 1]
            elif ch == "'":
                sq[k], close[k] = k, close[sq[nx] + 1]
            else:
                dq[k], close[k] = k, close[dq[nx] + 1]
        self.sp, self.close = sp, close


def el_find(text):
    """[(start, end, expr)] of every closed `${...}` / `#{...}`; `\\${` is a literal and is skipped."""
    out, pos, ends = [], 0, ElEnds(text)
    while True:
        m = _OPEN.search(text, pos)
        if not m:
            return out
        i = m.start()
        if i and text[i - 1] == "\\":
            pos = i + 2
            continue
        j = ends.end(i)
        if j < 0:
            pos = i + 2
            continue
        out.append((i, j, text[i + 2:j - 1]))
        pos = j


def _unesc(s):
    return s.replace("\\${", "${").replace("\\#{", "#{")


def el_split(text):
    """Template text -> parts: str (literal, `\\${` unescaped) or (expr, offset) for each EL."""
    out, at = [], 0
    for i, j, ex in el_find(text):
        if i > at:
            out.append(_unesc(text[at:i]))
        out.append((ex, i))
        at = j
    if at < len(text):
        out.append(_unesc(text[at:]))
    return out


# ── parse ───────────────────────────────────────────────────────────────────

def _tokens(expr):
    out, pos, n = [], 0, len(expr)
    while pos < n:
        m = _TOK.match(expr, pos)
        if not m or m.end() == pos:
            if not expr[pos:].strip():
                break
            raise ElError("unexpected character at %d" % (pos + 1))
        pos = m.end()
        k = m.lastgroup
        v = m.group(k)
        if k == "num":
            out.append(("lit", float(v) if any(c in v for c in ".eE") else int(v), v))
        elif k == "str":
            out.append(("lit", _ESC.sub(r"\1", v[1:-1]), v))
        elif k == "id" and v in _CONST:
            out.append(("lit", _CONST[v], v))
        elif k == "id" and v in _KW:
            out.append(("op", _KW[v], v))
        elif k == "id" and v == "instanceof":
            raise ElError("instanceof is not supported")
        else:
            out.append((k, v, v))
    return out


class _P(object):
    def __init__(self, toks):
        self.t, self.i, self.d = toks, 0, 0

    def peek(self):
        return self.t[self.i] if self.i < len(self.t) else (None, None, None)

    def take(self):
        tok = self.peek()
        if tok[0] is None:
            raise ElError("unexpected end of expression")
        self.i += 1
        return tok

    def want(self, v):
        tok = self.take()
        if tok[:2] != ("op", v):
            raise ElError("expected '%s'" % v)

    def enter(self):
        self.d += 1
        if self.d > EL_DEPTH_MAX:
            raise ElError("expression nested too deep")

    def expr(self):
        self.enter()
        c = self.bin(1)
        if self.peek()[:2] == ("op", "?"):
            self.i += 1
            a = self.expr()
            self.want(":")
            c = ("tern", c, a, self.expr())
        self.d -= 1
        return c

    def bin(self, lo):
        self.enter()
        left = self.unary()
        while True:
            k, v, _w = self.peek()
            p = _BIN.get(v) if k == "op" else None
            if p is None or p < lo:
                break
            self.i += 1
            left = ("bin", v, left, self.bin(p + 1))
        self.d -= 1
        return left

    def unary(self):
        k, v, _w = self.peek()
        if k == "op" and v in ("!", "-", "empty"):
            self.enter()
            self.i += 1
            n = ({"!": "not", "-": "neg", "empty": "empty"}[v], self.unary())
            self.d -= 1
            return n
        return self.postfix()

    def postfix(self):
        n = self.primary()
        while True:
            k, v, w = self.peek()
            if (k, v) == ("op", "."):
                self.i += 1
                k2, _v2, w2 = self.take()
                if k2 not in ("id", "lit", "op") or not re.match(r"[A-Za-z_$][\w$]*$", w2 or ""):
                    raise ElError("property name expected after '.'")
                n = ("get", n, ("lit", w2))
            elif (k, v) == ("op", "["):
                self.i += 1
                key = self.expr()
                self.want("]")
                n = ("get", n, key)
            elif (k, v) == ("op", "("):
                raise ElError("method calls are not evaluated")
            else:
                return n

    def primary(self):
        k, v, w = self.take()
        if k == "lit":
            return ("lit", v)
        if k == "id":
            return ("id", v)
        if k == "fn":
            if v not in EL_FUNCS:
                raise ElError("function %s is not supported" % v[:40])
            self.want("(")
            args = []
            if self.peek()[:2] != ("op", ")"):
                args.append(self.expr())
                while self.peek()[:2] == ("op", ","):
                    self.i += 1
                    args.append(self.expr())
            self.want(")")
            return ("fn", v, args)
        if (k, v) == ("op", "("):
            n = self.expr()
            self.want(")")
            return n
        raise ElError("unexpected '%s'" % w)


def el_parse(expr):
    """Expression text (inside `${}`) -> AST tuple; ElError on anything outside the supported grammar."""
    if len(expr) > EL_LEN_MAX:
        raise ElError("expression too long")
    toks = _tokens(expr)
    if not toks:
        raise ElError("empty expression")
    p = _P(toks)
    n = p.expr()
    if p.i != len(toks):
        raise ElError("unexpected '%s'" % toks[p.i][2])
    return n


# ── evaluate ────────────────────────────────────────────────────────────────

def _isnum(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _num(v):
    if v is None:
        return 0
    if isinstance(v, bool):
        raise ElError("boolean used as a number")
    if _isnum(v):
        return v
    if isinstance(v, str):
        s = v.strip()
        if not s:
            return 0
        try:
            return int(s)
        except ValueError:
            try:
                return float(s)
            except ValueError:
                raise ElError("not a number: %s" % s[:40])
    raise ElError("not a number")


def el_bool(v):
    """EL boolean coercion: None false, "true" (any case) true, other strings false."""
    if v is None:
        return False
    if isinstance(v, str):
        return v.lower() == "true"
    return bool(v)


def _empty(v):
    return v is None or (isinstance(v, (str, list, tuple, dict)) and not v)


def _jfloat(f):
    if math.isinf(f):
        return "Infinity" if f > 0 else "-Infinity"
    if math.isnan(f):
        return "NaN"
    if f == int(f) and abs(f) < 1e7:
        return "%d.0" % f
    return repr(f)


def el_str(v):
    """Value as EL prints it (unescaped): None -> "", booleans lower case, floats like Java."""
    if v is None:
        return ""
    if isinstance(v, str):
        return v
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, float):
        return _jfloat(v)
    if isinstance(v, (list, tuple)):
        return "[" + ", ".join(el_str(x) for x in v) + "]"
    if isinstance(v, dict):
        return "{" + ", ".join("%s=%s" % (el_str(k), el_str(x)) for k, x in v.items()) + "}"
    return str(v)


def _get(o, key):
    if o is None or key is None:
        return None
    if isinstance(o, dict):
        return o.get(key if isinstance(key, str) else el_str(key))
    if isinstance(o, (list, tuple)):
        if isinstance(key, bool):
            return None
        try:
            i = int(key) if not isinstance(key, float) or key == int(key) else -1
        except (TypeError, ValueError):
            return None
        return o[i] if 0 <= i < len(o) else None
    return None


def _eq(a, b):
    if a is None or b is None:
        return a is None and b is None
    if _isnum(a) or _isnum(b):
        try:
            return _num(a) == _num(b)
        except ElError:
            return False
    if isinstance(a, bool) or isinstance(b, bool):
        return el_bool(a) == el_bool(b)
    if isinstance(a, str) or isinstance(b, str):
        return el_str(a) == el_str(b)
    return a == b


def _cmp(op, a, b):
    if a is None or b is None:
        return False
    if _isnum(a) or _isnum(b):
        a, b = _num(a), _num(b)
    elif isinstance(a, str) or isinstance(b, str):
        a, b = el_str(a), el_str(b)
    else:
        raise ElError("values cannot be compared")
    return {"<": a < b, ">": a > b, "<=": a <= b, ">=": a >= b}[op]


def _arith(op, a, b):
    a, b = _num(a), _num(b)
    if op == "+":
        return a + b
    if op == "-":
        return a - b
    if op == "*":
        return a * b
    if b == 0:
        raise ElError("division by zero")
    if op == "/":
        return float(a) / b
    if isinstance(a, int) and isinstance(b, int):
        r = abs(a) % abs(b)               # Java remainder: sign of the dividend
        return -r if a < 0 else r
    return math.fmod(a, b)


def _fn(name, args):
    want = EL_FUNCS.get(name)
    if want is None:
        raise ElError("function %s is not supported" % name[:40])
    if len(args) != want:
        raise ElError("%s takes %d argument(s)" % (name, want))
    a = args[0]
    if name == "fn:length":
        if a is None:
            return 0
        if isinstance(a, (str, list, tuple, dict)):
            return len(a)
        raise ElError("fn:length needs a string or a collection")
    s = el_str(a)
    if name == "fn:escapeXml":
        return Safe(html.escape(s, quote=True))
    if name == "fn:toUpperCase":
        return s.upper()
    if name == "fn:toLowerCase":
        return s.lower()
    if name == "fn:trim":
        return s.strip()
    t = el_str(args[1])
    if name == "fn:contains":
        return t in s
    if name == "fn:containsIgnoreCase":
        return t.lower() in s.lower()
    return s.startswith(t) if name == "fn:startsWith" else s.endswith(t)


def _flat(v, sc):
    """A collection as the text it is about to be used as, charged to a scope that counts work; other values as is."""
    if isinstance(v, (list, tuple, dict)):
        v = el_str(v)
        if hasattr(sc, "charge"):
            sc.charge(len(v))
    return v


def _ev(n, sc):
    k = n[0]
    if k == "lit":
        return n[1]
    if k == "id":
        if n[1] in sc:
            return sc[n[1]]
        return sc if n[1] in SCOPES else None
    if k == "get":
        return _get(_ev(n[1], sc), _flat(_ev(n[2], sc), sc))
    if k == "not":
        return not el_bool(_ev(n[1], sc))
    if k == "neg":
        return -_num(_ev(n[1], sc))
    if k == "empty":
        return _empty(_ev(n[1], sc))
    if k == "tern":
        return _ev(n[2], sc) if el_bool(_ev(n[1], sc)) else _ev(n[3], sc)
    if k == "fn":
        args = [_ev(a, sc) for a in n[2]]
        return _fn(n[1], args if n[1] == "fn:length" else [_flat(a, sc) for a in args])
    op = n[1]
    if op == "&&":
        return el_bool(_ev(n[2], sc)) and el_bool(_ev(n[3], sc))
    if op == "||":
        return el_bool(_ev(n[2], sc)) or el_bool(_ev(n[3], sc))
    a, b = _ev(n[2], sc), _ev(n[3], sc)
    if _BIN[op] in (3, 4) and isinstance(a, str) != isinstance(b, str):      # a comparison with a string
        a, b = _flat(a, sc), _flat(b, sc)
    if op == "==":
        return _eq(a, b)
    if op == "!=":
        return not _eq(a, b)
    if op in ("<", ">", "<=", ">="):
        return _cmp(op, a, b)
    return _arith(op, a, b)


def el_eval(node, scope):
    """Value of an AST against `scope` (dict of names); ElError on a type or arithmetic failure."""
    try:
        return _ev(node, scope if isinstance(scope, dict) else {})
    except ElError:
        raise
    except (ArithmeticError, TypeError, ValueError, RecursionError) as e:   # ⚠EL errors must never escape as 500s
        raise ElError(type(e).__name__)


# ── paths (mock data) ───────────────────────────────────────────────────────

def _static(key):
    return key[0] == "lit" and isinstance(key[1], (str, int)) and not isinstance(key[1], bool)


def el_path(node):
    """Static path tuple of an id/get chain (`a.b[0].c` -> ("a", "b", 0, "c"), scope prefix dropped), else None."""
    segs = []
    while node[0] == "get":
        key = node[2]
        if not _static(key):
            return None
        segs.append(key[1])
        node = node[1]
    if node[0] != "id":
        return None
    segs.append(node[1])
    segs.reverse()
    if segs[0] in SCOPES:
        segs = segs[1:]
    return tuple(segs) if segs else None


def _walk(n, role, out):
    k = n[0]
    if k == "lit":
        return
    if k in ("id", "get"):
        p = el_path(n)
        if p is not None:
            out.append((p, role))
        elif k == "get":                  # dynamic key: the object is a list, the key a value
            while n[0] == "get" and _static(n[2]):      # ⚠in one go: el_path per level is quadratic
                n = n[1]
            if n[0] == "get":
                _walk(n[1], "list", out)
                _walk(n[2], "val", out)
            else:
                _walk(n, "list", out)
    elif k == "not":
        _walk(n[1], "bool", out)
    elif k == "empty":
        _walk(n[1], "empty", out)
    elif k == "neg":
        _walk(n[1], "val", out)
    elif k == "tern":
        _walk(n[1], "bool", out)
        _walk(n[2], role, out)
        _walk(n[3], role, out)
    elif k == "fn":
        for a in n[2]:
            _walk(a, "list" if n[1] == "fn:length" else "val", out)
    elif n[1] in ("&&", "||"):
        _walk(n[2], "bool", out)
        _walk(n[3], "bool", out)
    elif n[1] in ("==", "!=") and (n[2][0] == "lit") != (n[3][0] == "lit"):
        lit, other = (n[2], n[3]) if n[2][0] == "lit" else (n[3], n[2])
        _walk(other, "val" if lit[1] is None else "cmp:" + json.dumps(lit[1]), out)
    else:
        _walk(n[2], "val", out)
        _walk(n[3], "val", out)


def el_paths(node, role="val"):
    """[(path tuple, role)] read by an AST; role val · bool · empty · list · cmp:<json literal>."""
    out = []
    _walk(node, role, out)
    return out
