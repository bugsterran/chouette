"""JSP plug-in (`.jsp`, `.jspf`): approximate preview render + generated mock data for the Structure «Source» popup.

`jsp_render(src, mock, ctx)` walks the `tpl_jsp_parse` tree with the mock as the EL scope; `jsp_mock(src, ctx)` builds
that mock from the EL paths the page reads. `ctx.rel` = the file, `ctx.read(target, from_rel)` = guarded repo read.
⚠Nothing is executed: scriptlets and declarations leave a note, expressions a small «expr» box, unknown tags a
labelled `.tplph` box; every EL value is html-escaped except `<c:out escapeXml="false">` (the page stays sandboxed;
the envelope is `tpl_html`, not here). Inside an HTML start tag nothing emits a box (it would break the tag):
expressions and unknown tags print "" (noted), value tags (c:out, c:url, fmt:message, spring:message, ...) print text.
The treemap keeps one cell per JSP file (`structure_lang` handles `.jsp` before plug-ins); `.tag` files are left out.
⚠Loaded while `structure_scan` is importing: imports only `structure_plug` and `tpl_*`.
Owns `LOOP_MAX`, `STEPS_MAX`, `OUT_MAX`, `WORK_MAX`, `MOCK_NODES_MAX`, `MOCK_PATHS_MAX`, `MOCK_DEPTH_MAX`, `MOCK_LIST_N`, `MOCK_INDEX_MAX`, `NUM_MAX`.
"""
import html
import json
import re
from urllib.parse import quote_plus
from chouette.structure_plug import lang_register
from chouette.tpl_el import ElError, Safe, el_bool, el_eval, el_parse, el_path, el_paths, el_split, el_str
from chouette.tpl_jsp_parse import jsp_tree

LOOP_MAX = 200                 # iterations per loop
STEPS_MAX = 20000              # node visits per render
OUT_MAX = 1 << 20              # rendered chars
WORK_MAX = 4 << 20            # `_R.charge` units per render: bounds what STEPS_MAX and OUT_MAX do not see
MOCK_PATHS_MAX = 2000
MOCK_NODES_MAX = 20000         # generated values
MOCK_DEPTH_MAX = 16
MOCK_LIST_N = 2                # items generated for a list
MOCK_INDEX_MAX = 10            # `a[n]` grows a list to n+1 only up to this
NUM_MAX = 10 ** 12             # loop bounds are clamped before range()
_MISS = object()
_ITEM = object()               # path segment = list element (loop var)
_LOOPS = ("c:forEach", "c:forTokens")
_PH_KINDS = frozenset(("scriptlet", "expression", "declaration", "tag", "include", "el"))


class _Cut(Exception):
    pass


class _Scope(dict):
    """EL scope that charges every string or collection it hands out: `<c:set>` doubling one is 2^n chars otherwise."""

    def __init__(self, data, charge):
        dict.__init__(self, data)
        self.charge = charge

    def __getitem__(self, k):
        v = dict.__getitem__(self, k)
        if isinstance(v, (str, list, tuple, dict)):
            self.charge(len(v))
        return v

    def get(self, k, dflt=None):
        return self[k] if k in self else dflt

    def items(self):
        return [(k, self[k]) for k in self]    # `${pageScope}` prints every value


def _esc(v):
    return v if isinstance(v, Safe) else html.escape(el_str(v), quote=True)


def _ph(k, label):
    return '<span class="tplph" data-k="%s">%s</span>' % (k if k in _PH_KINDS else "tag", html.escape(label))


def _seq(v):
    if v is None:
        return []
    if isinstance(v, (list, tuple)):
        return list(v)
    if isinstance(v, dict):
        return [{"key": k, "value": x} for k, x in v.items()]
    if isinstance(v, str):
        return [s.strip() for s in v.split(",")] if v else []
    return [v]


class _R(object):
    """One render: scope, output buffer and the caps."""

    def __init__(self, doc, mock):
        self.doc, self.sc = doc, _Scope(mock if isinstance(mock, dict) else {}, self.charge)
        self.out, self.size, self.steps, self.work, self.cut = [], 0, 0, 0, False
        self.elc, self.incc = {}, {}

    def charge(self, n):
        """Count `n` units of work a step does beyond itself (chars of EL and values, children, iterations)."""
        self.work += n
        if self.work > WORK_MAX:
            raise _Cut("render stopped: too much expression work")

    def emit(self, s):
        self.size += len(s)
        if self.size > OUT_MAX:
            self.out.append(s[:max(0, len(s) - (self.size - OUT_MAX))])
            raise _Cut("output cut at %d chars" % OUT_MAX)
        self.out.append(s)

    def capture(self, kids):
        keep, self.out = self.out, []
        try:
            self.nodes(kids)
            return Safe("".join(self.out))     # template markup + already-escaped values
        finally:
            self.out = keep

    def nodes(self, kids):
        for n in kids:
            self.node(n)

    def node(self, n):
        self.steps += 1
        if self.steps > STEPS_MAX:
            raise _Cut("render stopped after %d steps" % STEPS_MAX)
        t = n["t"]
        if t == "text":
            self.emit(n["s"])
        elif t == "el":
            self.charge(len(n["e"]))
            v = self.ev(n.get("ast"), n.get("err"), n["line"])
            if v is not _MISS:
                self.emit(_esc(v))
            elif not n.get("tag"):
                self.emit(_ph("el", "EL error"))
        elif t == "inc":
            self.nodes(n["kids"])
        elif t == "ph":
            if not n.get("tag"):                        # ⚠a box inside a start tag spills the rest of the tag as text
                self.emit(_ph(n["k"], n["label"]))
        elif t == "act":
            qn = n["p"] + ":" + n["n"]
            f = _ACT.get(qn)
            if n.get("tag") and (f is None or f in _BOXES):
                self.doc.note("tag", "<%s> inside an HTML tag left out" % qn, n["line"])
            elif f is None:
                self.emit(_ph("tag", "<%s>" % qn))
                self.nodes(n["kids"])
            else:
                f(self, n)

    def ev(self, ast, err, line):
        """EL value, or _MISS (noted) on a parse/eval error."""
        if ast is not None:
            try:
                return el_eval(ast, self.sc)
            except ElError as e:
                err = str(e)
        self.doc.note("el", "EL error: %s" % err, line)
        return _MISS

    def _parts(self, raw):
        got = self.elc.get(raw)
        if got is None:
            got = []
            for p in el_split(raw):
                if isinstance(p, str):
                    got.append(p)
                    continue
                try:
                    got.append((el_parse(p[0]), None))
                except ElError as e:
                    got.append((None, str(e)))
            self.elc[raw] = got
        return got

    def val(self, n, k, dflt=None):
        """Attribute value: one `${}` keeps its type; mixed text is a string; errors -> None (noted)."""
        raw = n["a"].get(k)
        if raw is None:
            return dflt
        if "<%" in raw:
            self.doc.note("expression", "request-time expression in %s not run" % k, n["line"])
            return dflt
        self.charge(len(raw))
        parts = self._parts(raw)
        vals = [p if isinstance(p, str) else self.ev(p[0], p[1], n["line"]) for p in parts]
        vals = [None if v is _MISS else v for v in vals]
        if len(vals) == 1 and not isinstance(parts[0], str):
            return vals[0]
        vals = [el_str(v) for v in vals]
        self.charge(sum(map(len, vals)))        # ⚠before the join
        return "".join(vals)

    def text(self, n, k):
        """Attribute value as a string, charged: printing a collection costs its whole size."""
        v = el_str(self.val(n, k))
        self.charge(len(v))
        return v

    def name(self, n, k):
        return self.text(n, k).strip() or None

    def num(self, n, k, dflt):
        v = self.val(n, k)
        if v is None or v == "":
            return dflt
        try:
            f = float(el_str(v).strip())
        except ValueError:
            self.doc.note("loop", "%s is not a number" % k, n["line"])
            return None
        return int(max(-NUM_MAX, min(NUM_MAX, f)))

    def loop(self, n, idx, get, var, vs):
        total = len(idx)
        self.charge(4 * min(total, LOOP_MAX))
        if total > LOOP_MAX:
            self.cut = True
            self.doc.note("loop", "loop cut at %d of %d" % (LOOP_MAX, total), n["line"])
        saved = dict((k, self.sc.get(k, _MISS)) for k in (var, vs) if k)
        try:
            for c, i in enumerate(idx):
                if c >= LOOP_MAX:
                    break
                cur = get(i)
                if var:
                    self.sc[var] = cur
                if vs:
                    st = {"index": i, "count": c + 1, "first": c == 0, "last": c == total - 1,
                          "begin": idx.start, "end": idx.stop - 1, "step": idx.step, "current": cur}
                    self.sc[vs] = _Scope(st, self.charge)
                self.nodes(n["kids"])
        finally:
            for k, v in saved.items():
                if v is _MISS:
                    self.sc.pop(k, None)
                else:
                    self.sc[k] = v


# ── tag handlers ────────────────────────────────────────────────────────────

def _set_or_emit(r, n, v):
    var = r.name(n, "var")
    if var:
        r.sc[var] = v
    else:
        r.emit(_esc(v))


def _c_if(r, n):
    ok = el_bool(r.val(n, "test"))
    var = r.name(n, "var")
    if var:
        r.sc[var] = ok
    if ok:
        r.nodes(n["kids"])


def _c_choose(r, n):
    r.charge(len(n["kids"]))
    for k in n["kids"]:
        if k["t"] != "act" or k["p"] != "c":
            continue
        r.steps += 1
        if k["n"] == "when" and el_bool(r.val(k, "test")):
            r.nodes(k["kids"])
            return
        if k["n"] == "otherwise":
            r.nodes(k["kids"])
            return


def _range(r, n, seq):
    b, e, s = r.num(n, "begin", None), r.num(n, "end", None), r.num(n, "step", 1)
    if s is None or s < 1:
        r.doc.note("loop", "loop step must be 1 or more", n["line"])
        return None
    if seq is not None:
        b = max(0, b or 0)
        e = len(seq) - 1 if e is None else min(e, len(seq) - 1)
    elif b is None or e is None:
        r.doc.note("loop", "<c:forEach> needs items or begin and end", n["line"])
        return None
    return range(b, e + 1, s)


def _c_foreach(r, n):
    seq = _seq(r.val(n, "items")) if "items" in n["a"] else None
    idx = _range(r, n, seq)
    if idx is not None:
        get = (lambda i: seq[i]) if seq is not None else (lambda i: i)
        r.loop(n, idx, get, r.name(n, "var"), r.name(n, "varStatus"))


def _c_fortokens(r, n):
    s, d = r.text(n, "items"), r.text(n, "delims")
    seq = [t for t in (re.split("[" + re.escape(d) + "]", s) if d else [s]) if t]
    idx = _range(r, n, seq)
    if idx is not None:
        r.loop(n, idx, lambda i: seq[i], r.name(n, "var"), r.name(n, "varStatus"))


def _c_out(r, n):
    v = r.val(n, "value")
    if v is None:
        if "default" in n["a"]:
            v = r.val(n, "default")
        else:
            r.emit(r.capture(n["kids"]))
            return
    raw = "escapeXml" in n["a"] and r.text(n, "escapeXml").strip().lower() == "false"
    r.emit(el_str(v) if raw else _esc(v))      # ⚠the only unescaped value path (escapeXml="false")


def _c_set(r, n):
    var = r.name(n, "var")
    if not var:
        r.doc.note("tag", "<c:set> without var not applied", n["line"])
        return
    r.sc[var] = r.val(n, "value") if "value" in n["a"] else Safe(r.capture(n["kids"]).strip())


def _c_remove(r, n):
    var = r.name(n, "var")
    if var:
        r.sc.pop(var, None)


def _c_url(r, n):
    u = r.text(n, "value")
    r.charge(len(n["kids"]))
    ps = ["%s=%s" % (quote_plus(r.text(k, "name")), quote_plus(r.text(k, "value")))
          for k in n["kids"] if k["t"] == "act" and k["p"] == n["p"] and k["n"] == "param"]
    if ps:
        u += ("&" if "?" in u else "?") + "&".join(ps)
    _set_or_emit(r, n, u)


def _body(r, n):
    r.nodes(n["kids"])


def _none(r, n):
    return None


def _fmt_message(r, n):
    k = r.val(n, "key")
    _set_or_emit(r, n, el_str(k) if k is not None else r.capture(n["kids"]).strip())


def _spring_message(r, n):
    t = r.val(n, "text")
    _set_or_emit(r, n, el_str(t) if t is not None else r.text(n, "code"))


def _fmt_value(r, n):
    _set_or_emit(r, n, r.val(n, "value"))


def _jsp_include(r, n):
    page = r.text(n, "page").strip()
    key = (page, n["rel"])
    if key not in r.incc:                       # a loop re-renders the cached tree instead of re-reading
        r.incc[key] = r.doc.include(page, n["rel"], n["stk"], n["line"], n["base"]) if page else \
            {"t": "ph", "k": "include", "label": "include: (no page)", "line": n["line"]}
    r.node(r.incc[key])


def _ph_body(k, label):
    def f(r, n):
        r.emit(_ph(k, label))
        r.nodes(n["kids"])
    return f


_IMPORT = _ph_body("include", "<c:import> not fetched")


_ACT = {"c:if": _c_if, "c:choose": _c_choose, "c:when": _c_if, "c:otherwise": _body, "c:forEach": _c_foreach,
        "c:forTokens": _c_fortokens, "c:out": _c_out, "c:set": _c_set, "c:remove": _c_remove, "c:url": _c_url,
        "c:param": _none, "c:catch": _body, "c:import": _IMPORT,
        "fmt:message": _fmt_message, "fmt:setBundle": _none, "fmt:setLocale": _none, "fmt:requestEncoding": _none,
        "fmt:setTimeZone": _none, "fmt:param": _none, "fmt:bundle": _body, "fmt:timeZone": _body,
        "fmt:formatNumber": _fmt_value, "fmt:formatDate": _fmt_value, "fmt:parseNumber": _fmt_value,
        "fmt:parseDate": _fmt_value, "jsp:include": _jsp_include, "jsp:param": _none, "jsp:params": _none,
        "jsp:text": _body, "jsp:body": _body, "jsp:attribute": _none, "jsp:element": _body,
        "spring:message": _spring_message, "spring:url": _c_url, "spring:param": _none}
_BOXES = (_IMPORT,)                                 # handlers that draw a box: left out inside a start tag


def jsp_render(src, mock, ctx):
    """{body, notes, inc, cut}: approximate HTML body of the page (no envelope), every value escaped."""
    doc = jsp_tree(src, ctx.rel, ctx.read)
    r = _R(doc, mock)
    try:
        r.nodes(doc.kids)
    except _Cut as e:
        r.cut = True
        doc.note("cut", str(e), 0)
    except RecursionError:                      # ⚠nesting is capped; this only guards a deep mock in el_str
        r.cut = True
        doc.note("cut", "render nested too deep", 0)
    return {"body": "".join(r.out), "notes": doc.notes, "inc": list(doc.inc), "cut": r.cut}


# ── mock data (R3) ──────────────────────────────────────────────────────────

def _set_vars(kids, out):
    """Names the page assigns itself (var of c:set, c:url, fmt:message, ...): never mocked. Loop vars are scoped."""
    for n in kids:
        if n["t"] == "act" and n["p"] + ":" + n["n"] not in _LOOPS:
            v = n["a"].get("var")
            if v and "${" not in v:
                out.add(v.strip())
        if n.get("kids"):
            _set_vars(n["kids"], out)
    return out


def _add(pairs, alias, local, acc):
    for path, role in pairs:
        head = path[0]
        if head in alias:
            if alias[head] is None:
                continue
            path = (alias[head] + path[1:])[:MOCK_DEPTH_MAX + 1]    # ⚠nested loops grow it; mock_from cuts there
        elif head in local:
            continue
        acc.append((path, role))


def _paths_of(raw, role, alias, local, acc):
    for p in el_split(raw):
        if isinstance(p, str):
            continue
        try:
            ast = el_parse(p[0])
        except ElError:
            continue
        _add(el_paths(ast, role), alias, local, acc)


def _loop_base(raw, alias):
    """Mock path of a forEach `items` that is one plain path (through outer loop vars), else None."""
    parts = el_split(raw or "")
    if len(parts) != 1 or isinstance(parts[0], str):
        return None
    try:
        p = el_path(el_parse(parts[0][0]))
    except ElError:
        return None
    if p is None or p[0] not in alias:
        return p
    return None if alias[p[0]] is None else (alias[p[0]] + p[1:])[:MOCK_DEPTH_MAX + 1]


def _mwalk(doc, kids, alias, local, acc):
    for n in kids:
        if len(acc) >= MOCK_PATHS_MAX:
            return
        t = n["t"]
        if t == "el" and n.get("ast") is not None:
            _add(el_paths(n["ast"]), alias, local, acc)
        elif t == "inc":
            _mwalk(doc, n["kids"], alias, local, acc)
        elif t == "act":
            qn = n["p"] + ":" + n["n"]
            for k, raw in n["a"].items():
                if k not in ("var", "varStatus"):
                    role = "bool" if k == "test" else "list" if (k, qn) == ("items", "c:forEach") else "val"
                    _paths_of(raw, role, alias, local, acc)
            inner = alias
            if qn in _LOOPS:
                inner = dict(alias)
                var, vs = (n["a"].get("var") or "").strip(), (n["a"].get("varStatus") or "").strip()
                base = _loop_base(n["a"].get("items"), alias) if qn == "c:forEach" else None
                if var:
                    inner[var] = base + (_ITEM,) if base else None
                if vs:
                    inner[vs] = None
            _mwalk(doc, n["kids"], inner, local, acc)
            page = (n["a"].get("page") or "").strip()
            if qn == "jsp:include" and page and "${" not in page and "#{" not in page:
                _mwalk(doc, [doc.include(page, n["rel"], n["stk"], n["line"], n["base"])], alias, local, acc)


class _Shape(object):
    __slots__ = ("kids", "elem", "n", "roles")

    def __init__(self):
        self.kids, self.elem, self.n, self.roles = {}, None, 0, set()

    def child(self, seg):
        if seg is _ITEM or isinstance(seg, int):
            if isinstance(seg, int):
                self.n = max(self.n, min(seg + 1, MOCK_INDEX_MAX))
            if self.elem is None:
                self.elem = _Shape()
            return self.elem
        c = self.kids.get(seg)
        if c is None:
            c = self.kids[seg] = _Shape()
        return c

    def value(self, name, sfx, left):
        """Sample value; `left` = [nodes still allowed]. ⚠`a[9][9]...` is 10^depth nodes: past the cap every value is ""."""
        left[0] -= 1
        if left[0] < 0:
            return ""
        if self.elem is not None or "list" in self.roles or self.n:
            el = self.elem
            return [el.value(name, " %d" % (i + 1), left) if el else "%s %d" % (name, i + 1)
                    for i in range(max(MOCK_LIST_N, self.n))]
        if self.kids:                               # object wins over a leaf at the same path
            return dict((k, c.value(k, sfx, left)) for k, c in self.kids.items())
        cmp = sorted(r for r in self.roles if r.startswith("cmp:"))
        if cmp:
            return json.loads(cmp[0][4:])
        if "bool" in self.roles:
            return True
        if "empty" in self.roles:
            return "sample"
        return "" if name == "contextPath" else name + sfx


def mock_from(pairs):
    """Mock dict from [(path, role)]: loops -> lists of 2, test paths -> true, eq/ne -> the literal, leaf -> its name."""
    root = _Shape()
    for path, role in pairs[:MOCK_PATHS_MAX]:
        if len(path) > MOCK_DEPTH_MAX:
            path, role = path[:MOCK_DEPTH_MAX], "val"
        node = root
        for seg in path:
            node = node.child(seg)
        node.roles.add(role)
    left = [MOCK_NODES_MAX]
    return dict((k, c.value(k, "", left)) for k, c in root.kids.items())


def jsp_mock(src, ctx):
    """Generated mock (R3) of the page and its includes; the page's own variables are left out."""
    doc = jsp_tree(src, ctx.rel, ctx.read)
    acc = []
    _mwalk(doc, doc.kids, {}, _set_vars(doc.kids, set()), acc)
    return mock_from(acc)


lang_register("jsp", {"exts": (".jsp", ".jspf"), "preview": {"render": jsp_render, "mock": jsp_mock, "label": "JSP"}})
