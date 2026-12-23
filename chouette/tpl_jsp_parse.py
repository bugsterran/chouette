"""JSP source -> node tree for the template preview (`structure_lang_jsp`) — pure, stdlib only; I/O only via `read`.

Nodes are dicts (`line` = 1-based line in their own file):
  text {s} · el {e, ast | err} · act {p, n, a, kids[, rel, stk, base]} · ph {k, label} · inc {rel, kids}.
el/act/ph carry `tag: True` when they sit inside an HTML start tag (quote-aware scan of the template text), so the
renderer emits plain text there and never a placeholder box that would break the tag.
`<%-- --%>` is dropped; page/taglib directives are stripped (taglib prefixes collected); static includes are expanded
through `read(target, from_rel) -> (rel, text) | (None, reason)`; scriptlets, expressions and declarations become
notes only (an expression keeps a small «expr» placeholder). Action tags are `p:name` with p in `BASE_PREFIXES` or a declared taglib prefix;
inside an HTML start tag any prefix is a tag (an include fragment has no taglib lines; noted once per prefix).
⚠Nothing is evaluated here. Owns `INC_DEPTH_MAX`, `INC_FILES_MAX`, `PARSE_MAX`, `NEST_MAX`, `NOTES_MAX`, `TAG_HEAD_MAX`, `BASE_PREFIXES`.
"""
import bisect
import re
from chouette.tpl_el import ElEnds, ElError, el_parse

INC_DEPTH_MAX = 8              # include chain below the previewed file
INC_FILES_MAX = 64             # read() calls per document (parse + render-time includes)
PARSE_MAX = 2 << 20            # chars parsed per document; ⚠a file is parsed again for each include of it
NEST_MAX = 100                 # open action tags, include levels counted in — bounds render recursion
NOTES_MAX = 200
TAG_HEAD_MAX = 8000            # chars scanned for one action tag's attributes (bounds a broken tag's rescans)
BASE_PREFIXES = frozenset(("c", "fmt", "jsp"))
_CAND = re.compile(r"<%|</?[A-Za-z][\w-]*:[A-Za-z]|[$#]\{")
_QNAME = re.compile(r"<(/?)([A-Za-z][\w-]*):([A-Za-z][\w.-]*)")
_ANAME = re.compile(r"\s*([A-Za-z_][\w:.-]*)\s*=\s*")
# ⚠The value is optional so that a name without one is consumed: failing there retried every suffix of a long name.
_DATTR = re.compile(r"""([A-Za-z_][\w:.-]*)(?:\s*=\s*(?:"([^"]*)"|'([^']*)'))?""")
_DNAME = re.compile(r"\s*([A-Za-z][\w.]*)")
_PH = {"<%=": ("expression", "expr"), "<%!": ("declaration", "declaration")}
_HTML_CH = re.compile(r"[<>\"']")


def _hstate(src, i, j, st):
    """HTML start-tag state after template text src[i:j]: None = outside a tag, "" = inside, a quote = in a value."""
    for m in _HTML_CH.finditer(src, i, j):
        c = m.group()
        if st is None:
            if c == "<" and src[m.end():m.end() + 1].isalpha():
                st = ""
        elif st == "":
            if c == ">":
                st = None
            elif c != "<":
                st = c
        elif c == st:
            st = ""
    return st


class JspDoc(object):
    """One preview document: parse state shared by the file, its static includes and render-time `<jsp:include>`."""

    def __init__(self, read):
        self.read, self.notes, self.inc, self.reads = read, [], [], 0
        self.prefixes, self.undecl = set(BASE_PREFIXES), set()
        self.kids, self.hs, self.ends, self.no_gt, self.chars = [], None, None, False, 0

    def note(self, k, label, line):
        if len(self.notes) < NOTES_MAX:
            self.notes.append({"k": k, "label": label[:200], "line": line})

    def _inc_ph(self, target, why, line):
        lab = "include: %s (%s)" % (target[:200], why)
        self.note("include", lab, line)
        return {"t": "ph", "k": "include", "label": lab, "line": line}

    def include(self, target, from_rel, stk, line, base):
        """Parsed include node of `target` seen from `from_rel` (`stk` = include chain ending in it), or a placeholder."""
        if len(stk) > INC_DEPTH_MAX:
            return self._inc_ph(target, "too deep", line)
        if self.reads >= INC_FILES_MAX:
            return self._inc_ph(target, "too many includes", line)
        self.reads += 1
        try:
            rel, text = self.read(target, from_rel)
        except (OSError, ValueError) as e:
            rel, text = None, "unreadable: " + type(e).__name__
        if rel is None:
            return self._inc_ph(target, str(text or "not found"), line)
        if rel in stk:
            return self._inc_ph(target, "cycle", line)
        if self.chars + len(text) > PARSE_MAX:
            return self._inc_ph(target, "too much text", line)
        if rel not in self.inc:
            self.inc.append(rel)
        return {"t": "inc", "rel": rel, "line": line, "kids": self.parse(text, rel, stk + (rel,), base)}

    def _directive(self, body, rel, stk, line, base):
        """Node for `<%@ name attrs %>` (or `<jsp:directive.name>`): include -> inc/ph, others -> None (stripped)."""
        m = _DNAME.match(body)
        name = m.group(1) if m else ""
        attrs = dict((x.group(1), x.group(x.lastindex)) for x in _DATTR.finditer(body) if x.lastindex > 1)
        return self._dir_node(name, attrs, rel, stk, line, base)

    def _dir_node(self, name, attrs, rel, stk, line, base):
        if name == "taglib" and attrs.get("prefix"):
            self.prefixes.add(attrs["prefix"])
        if name == "include":
            f = (attrs.get("file") or "").strip()
            return self.include(f, rel, stk, line, base) if f else self._inc_ph("", "no file", line)
        return None

    def parse(self, src, rel, stk, base=0):
        """Nodes of one file; `base` = nesting already used by the includer."""
        self.chars += len(src)
        nl = [m.start() for m in re.finditer("\n", src)]

        def ln(i):
            return bisect.bisect_left(nl, i) + 1
        root = {"t": "root", "kids": []}
        stack, buf, at = [root], [], [0]
        outer = self.hs, self.ends, self.no_gt         # per-file state; an include starts outside any HTML tag
        self.hs, self.ends, self.no_gt = None, ElEnds(src), False

        def flush():
            if buf:
                stack[-1]["kids"].append({"t": "text", "s": "".join(buf), "line": ln(at[0])})
                del buf[:]

        def text(s, i):
            if not buf:
                at[0] = i
            buf.append(s)
            self.hs = _hstate(src, i, i + len(s), self.hs)
        i, n = 0, len(src)
        while i < n:
            m = _CAND.search(src, i)
            if not m:
                text(src[i:], i)
                break
            j, tok = m.start(), m.group()
            if j > i:
                text(src[i:j], i)
            if tok in ("${", "#{"):
                i = self._el(src, j, buf, text, flush, stack, ln)
            elif tok == "<%":
                flush()
                i = self._script(src, j, rel, stk, stack, ln, base)
            else:
                i = self._tag(src, j, rel, stk, stack, ln, base, text, flush)
        flush()
        for nd in stack[1:]:
            self.note("unclosed", "<%s:%s> not closed; closed at end of file" % (nd["p"], nd["n"]), nd["line"])
        self.hs, self.ends, self.no_gt = outer
        return root["kids"]

    def _el(self, src, j, buf, text, flush, stack, ln):
        if j and src[j - 1] == "\\":                  # \${ is a literal: drop the backslash
            if buf and buf[-1].endswith("\\"):
                buf[-1] = buf[-1][:-1]
            text(src[j:j + 2], j)
            return j + 2
        e = self.ends.end(j)
        if e < 0:
            text(src[j:j + 2], j)
            return j + 2
        flush()
        node = self._mark({"t": "el", "e": src[j + 2:e - 1], "line": ln(j)})
        try:
            node["ast"] = el_parse(node["e"])
        except ElError as x:
            node["err"] = str(x)
        stack[-1]["kids"].append(node)
        return e

    def _script(self, src, j, rel, stk, stack, ln, base):
        """`<%-- --%>` · `<%@ %>` · `<%= %>` · `<%! %>` · `<% %>` at `j` -> index after it."""
        line, kids = ln(j), stack[-1]["kids"]
        if src.startswith("<%--", j):
            e = src.find("--%>", j + 4)
            if e < 0:
                self.note("unclosed", "JSP comment not closed", line)
                return len(src)
            return e + 4
        e = src.find("%>", j + 2)
        end = len(src) if e < 0 else e + 2
        if e < 0:
            self.note("unclosed", "JSP block not closed", line)
        if src.startswith("<%@", j):
            node = self._directive(src[j + 3:end - 2 if e >= 0 else end], rel, stk, line, base + len(stack) - 1)
            if node is not None:
                kids.append(node)
            return end
        k, lab = _PH.get(src[j:j + 3], ("scriptlet", "scriptlet"))
        self.note(k, k + " not run", line)
        if k == "expression":                           # scriptlets and declarations leave a note only
            kids.append(self._mark({"t": "ph", "k": k, "label": lab, "line": line}))
        return end

    def _mark(self, node):
        if self.hs is not None:
            node["tag"] = True
        return node

    def _attrs(self, src, k):
        """(attrs, end, self_closing) of an action tag whose attributes start at `k`, or None when malformed."""
        attrs, lim = {}, min(len(src), k + TAG_HEAD_MAX)
        while k < lim:
            while k < lim and src[k].isspace():
                k += 1
            if src.startswith("/>", k):
                return attrs, k + 2, True
            if src.startswith(">", k):
                return attrs, k + 1, False
            m = _ANAME.match(src, k)
            if not m or m.end() >= lim or src[m.end()] not in "\"'":
                return None
            q, v0 = src[m.end()], m.end() + 1
            v = v0
            while v < lim and src[v] != q:
                if src[v] in "$#" and src.startswith("{", v + 1) and src[v - 1] != "\\":
                    e = self.ends.end(v)
                    if e > 0:
                        v = e
                        continue
                v += 1
            if v >= lim:
                return None
            attrs[m.group(1)] = src[v0:v]
            k = v + 1
        return None

    def _tag(self, src, j, rel, stk, stack, ln, base, text, flush):
        m = _QNAME.match(src, j)
        close, p, nm = m.group(1), m.group(2), m.group(3)
        if p not in self.prefixes:
            # ⚠fragments lack taglib lines; as text a `<p:x` in a start tag's value flips the quote state for the file
            if self.hs is None and not (close and any(nd["p"] == p for nd in stack[1:])):
                text("<", j)
                return j + 1
            if not close and p not in self.undecl:
                self.undecl.add(p)
                self.note("tag", "<%s:...> undeclared taglib prefix (fragment?) treated as a tag" % p, ln(j))
        qn = p + ":" + nm
        if close:
            gt = -1 if self.no_gt else src.find(">", m.end())
            self.no_gt = gt < 0                         # tags come left to right: no later one finds a ">" either
            at = next((x for x in range(len(stack) - 1, 0, -1)
                       if stack[x]["p"] + ":" + stack[x]["n"] == qn), 0) if gt >= 0 else 0
            if not at:                                  # stray close tag stays text
                text(src[j:gt + 1] if gt >= 0 else "<", j)
                return gt + 1 if gt >= 0 else j + 1
            flush()
            for nd in stack[at + 1:]:
                self.note("unclosed", "<%s:%s> closed by </%s>" % (nd["p"], nd["n"], qn), nd["line"])
            del stack[at:]
            return gt + 1
        r = self._attrs(src, m.end())
        if r is None:
            text("<", j)
            return j + 1
        attrs, end, selfc = r
        flush()
        line, depth = ln(j), base + len(stack) - 1
        if p == "jsp" and nm.startswith("directive."):
            node = self._dir_node(nm[10:], attrs, rel, stk, line, depth)
            if node is not None:
                stack[-1]["kids"].append(node)
            return end
        node = self._mark({"t": "act", "p": p, "n": nm, "a": attrs, "kids": [], "line": line})
        if qn == "jsp:include":
            node.update(rel=rel, stk=stk, base=depth)
        if depth >= NEST_MAX:
            self.note("tag", "<%s> nested too deep" % qn, line)
            node = self._mark({"t": "ph", "k": "tag", "label": "<%s>" % qn, "line": line})
            selfc = True
        stack[-1]["kids"].append(node)
        if not selfc:
            stack.append(node)
        return end


def jsp_tree(src, rel, read):
    """Parsed document of `src` (file `rel`); `.kids` = nodes, `.notes`, `.inc` (included rels), `.include(...)`."""
    doc = JspDoc(read)
    doc.kids = doc.parse(src, rel, (rel,), 0)
    return doc
