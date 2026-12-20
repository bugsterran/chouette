"""structure_lang_jsp + tpl_jsp_parse: JSP preview render and mock (R2-R5); fixtures + a fake dict read, no I/O."""
import os
import posixpath
import re
import unittest

from tests._load import chouette

PL = chouette("structure_plug")
LG = chouette("structure_lang")
JP = chouette("tpl_jsp_parse")
J = chouette("structure_lang_jsp")
TH = chouette("tpl_html")

FIX = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "jsp")


def _fixtures():
    out = {}
    for d, _, fs in os.walk(FIX):
        for f in fs:
            p = os.path.join(d, f)
            with open(p, encoding="utf-8") as fh:
                out[os.path.relpath(p, FIX).replace(os.sep, "/")] = fh.read()
    return out


class Ctx(object):
    """Fake ctx: "/x" from the root, else relative; ".." escapes refused like structure_preview."""

    def __init__(self, rel, files):
        self.rel, self.files, self.reads = rel, files, 0

    def read(self, target, from_rel):
        self.reads += 1
        p = target[1:] if target.startswith("/") else posixpath.normpath(
            posixpath.join(posixpath.dirname(from_rel), target))
        if p.startswith(".."):
            return None, "outside repo"
        return (p, self.files[p]) if p in self.files else (None, "not found")


def render(rel, mock=None, files=None):
    files = files or _fixtures()
    return J.jsp_render(files[rel], mock or {}, Ctx(rel, files))


def mock(rel, files=None):
    files = files or _fixtures()
    return J.jsp_mock(files[rel], Ctx(rel, files))


class Render(unittest.TestCase):
    def test_r2_every_tag_on_the_fixture_page(self):
        m = mock("page.jsp")
        r = render("page.jsp", m)
        b = r["body"]
        self.assertNotIn("<%@", b)                                    # page/taglib directives stripped
        self.assertNotIn("JSP comment", b)
        self.assertIn("<header>title</header>", b)                    # static include
        self.assertIn("<nav>sample</nav>", b)                         # not empty -> body
        self.assertIn("<footer>year</footer>", b)                     # <jsp:include page="/WEB-INF/...">
        self.assertEqual(r["inc"], ["inc/header.jspf", "WEB-INF/parts/footer.jsp"])
        self.assertIn('<p class="admin">admin</p>', b)                # c:if
        self.assertIn('class="on"', b)                                # c:choose/when
        self.assertNotIn('class="off"', b)
        self.assertIn('<li data-i="0">title 1 price 1</li>', b)       # forEach var + varStatus + c:out
        self.assertIn('<li data-i="1">title 2 price 2 last</li>', b)
        self.assertIn("<p>Hello</p>", b)                              # c:set
        self.assertIn('href="/search?q=query"', b)                    # c:url + c:param
        self.assertIn("title.home", b)                                # fmt:message = key
        self.assertFalse(r["cut"])

    def test_r2_otherwise_and_ranges(self):
        src = ('<c:choose><c:when test="${x}">W</c:when><c:otherwise>O</c:otherwise></c:choose>'
               '<c:forEach begin="1" end="5" step="2" var="i">[${i}]</c:forEach>'
               '<c:forEach items="${m}" var="e">${e.key}=${e.value};</c:forEach>'
               '<c:forEach items="a, b" var="t">(${t})</c:forEach>'
               '<c:out value="${nope}" default="dflt"/><c:set var="v">body</c:set>${v}<c:remove var="v"/>${v}')
        r = render("x.jsp", {"x": False, "m": {"k": 1}}, {"x.jsp": src})
        self.assertEqual(r["body"], "O[1][3][5]k=1;(a)(b)dfltbody")

    def test_r2_include_refusals(self):
        files = {"a.jsp": '<%@ include file="../out.jsp" %><%@ include file="nope.jsp" %>'
                          '<jsp:include page="${p}"/>', "w.jsp": "W"}
        r = render("a.jsp", {"p": "w.jsp"}, files)
        self.assertIn("include: ../out.jsp (outside repo)", r["body"])
        self.assertIn("include: nope.jsp (not found)", r["body"])
        self.assertTrue(r["body"].endswith("W"))                       # page evaluated, then read
        self.assertEqual(r["inc"], ["w.jsp"])

    def test_r2_cycle_and_depth(self):
        r = render("loop.jsp")
        self.assertIn("include: loop.jsp (cycle)", r["body"])
        files = dict(("f%d.jsp" % i, '%d<%%@ include file="f%d.jsp" %%>' % (i, i + 1)) for i in range(12))
        r = render("f0.jsp", {}, files)
        self.assertEqual(len(r["inc"]), JP.INC_DEPTH_MAX)
        self.assertIn("(too deep)", r["body"])

    def test_r2_unclosed_and_stray(self):
        r = render("u.jsp", {"a": True}, {"u.jsp": '</c:if><c:if test="${a}">open'})
        self.assertEqual(r["body"], "</c:if>open")
        self.assertEqual([n["k"] for n in r["notes"]], ["unclosed"])


class Escape(unittest.TestCase):
    def test_r4_values_escaped_raw_only_escapexml_false(self):
        src = ('${v}|<c:out value="${v}"/>|<c:out value="${v}" escapeXml="false"/>|<p title="${v}">'
               '|${fn:escapeXml(v)}')
        b = render("e.jsp", {"v": '<b a="1">'}, {"e.jsp": src})["body"]
        esc = "&lt;b a=&quot;1&quot;&gt;"
        self.assertEqual(b, '%s|%s|<b a="1">|<p title="%s">|%s' % (esc, esc, esc, esc))   # escapeXml not doubled

    def test_r4_placeholders_never_run(self):
        src = ('<%@ taglib prefix="my" uri="x" %><% out.println("x"); %><%= 1+1 %><%! int z; %>'
               '<my:widget a="1"><i>in</i></my:widget>${a.b(}')
        r = render("p.jsp", {}, {"p.jsp": src})
        b = r["body"]
        self.assertTrue(b.startswith('<span class="tplph" data-k="expression">expr</span><span'))   # scriptlet,
        self.assertNotIn('data-k="scriptlet"', b)                                         # declaration: notes only
        self.assertNotIn('data-k="declaration"', b)
        self.assertEqual([n["k"] for n in r["notes"]][:3], ["scriptlet", "expression", "declaration"])
        self.assertIn('<span class="tplph" data-k="tag">&lt;my:widget&gt;</span><i>in</i>', b)
        self.assertIn('data-k="el">EL error', b)
        self.assertNotIn("println", b)
        self.assertNotIn("2", b)

    def test_r4_caps(self):
        r = render("c.jsp", {}, {"c.jsp": '<c:forEach begin="0" end="1000000000" var="i">.</c:forEach>'})
        self.assertTrue(r["cut"])
        self.assertEqual(r["body"], "." * J.LOOP_MAX)


class Spring(unittest.TestCase):
    def test_r2_r4_tags_stay_intact_and_spring_values(self):
        r = render("spring.jsp", mock("spring.jsp"))
        b = r["body"]
        self.assertIn('<link href="/css/app.css" rel="stylesheet" />', b)      # <%= %> in a value -> ""
        self.assertIn('<img src="/images/ico.gif" width="5" height="7" class="icon">', b)
        self.assertIn("label.title</h2>", b)                                    # spring:message code
        self.assertIn('<p title="Tip text">', b)                                # text wins, inside an attribute
        self.assertIn('<a href="/list"', b)                                     # c:url inside an attribute
        self.assertIn('<span class="lv">label.var</span>', b)                   # var
        self.assertIn('<a href="/item?id=id">', b)                              # spring:url + spring:param
        self.assertIn("total | when", b)                                        # fmt:formatNumber / formatDate
        self.assertIn('<p class="expr"><span class="tplph" data-k="expression">expr</span></p>', b)
        self.assertIn('<span class="tplph" data-k="tag">&lt;html:button&gt;</span>', b)
        self.assertNotIn('data-k="scriptlet"', b)
        page = TH.page(b, {}).split("<body>", 1)[1]
        self.assertIsNone(re.search(r'>[^<]*"\s*/?>', re.sub(r'"[^"]*"', '""', page)))   # no `" />` leaks as text

    def test_r4_inside_a_start_tag(self):
        src = ('<%@ taglib prefix="x" uri="u" %><a class="<x:cls/>" title="<%= t %>" href="${u}">a</a>'
               '<option <c:if test="${s}">selected</c:if>>o</option><i title="${a.b(}">i</i>')
        r = render("t.jsp", {"u": "/p", "s": True}, {"t.jsp": src})
        self.assertEqual(r["body"], '<a class="" title="" href="/p">a</a><option selected>o</option><i title="">i</i>')
        self.assertIn("<x:cls> inside an HTML tag left out", [n["label"] for n in r["notes"]])

    FRAG = ('<font title="<my:message key="a.b" />" onclick="f(event);" style="color:<ui:label id="${x}" />;">'
            ' X</font>\n<input value="<fmt:formatDate value="${t}" pattern="yyyy.MM.dd"/>"><b>ok</b>')

    def test_fragment_undeclared_prefix_in_attribute_keeps_the_tag(self):
        r = render("f.jsp", {"x": "1", "t": "d"}, {"f.jsp": self.FRAG})     # include fragment: no taglib lines
        b = r["body"]
        self.assertTrue(b.startswith('<font title="" onclick="f(event);" style="color:;"> X</font>\n'))
        self.assertNotIn("<my:", b)
        self.assertNotIn("<ui:", b)
        labs = [n["label"] for n in r["notes"]]
        self.assertEqual(sum("undeclared taglib prefix" in x for x in labs), 2)   # once per prefix

    def test_fragment_later_fmt_tag_in_attribute_still_parses(self):
        b = render("f.jsp", {"x": "1", "t": "d"}, {"f.jsp": self.FRAG})["body"]
        self.assertTrue(b.endswith('\n<input value="d"><b>ok</b>'))

    def test_undeclared_prefix_outside_a_tag_stays_text(self):
        r = render("o.jsp", {}, {"o.jsp": '<p>a</p><my:x a="1"/><my:y>b</my:y>'})
        self.assertEqual(r["body"], '<p>a</p><my:x a="1"/><my:y>b</my:y>')
        self.assertEqual(r["notes"], [])


class Mock(unittest.TestCase):
    def test_r3_generated_from_paths(self):
        m = mock("page.jsp")
        self.assertEqual(m["orders"], [{"title": "title 1", "price": "price 1"},
                                       {"title": "title 2", "price": "price 2"}])   # loop -> 2 objects
        self.assertIs(m["user"]["admin"], True)                         # test path -> true
        self.assertEqual(m["user"]["name"], "name")                     # leaf -> segment name
        self.assertEqual(m["status"], "ACTIVE")                         # eq vs literal
        self.assertEqual(m["menu"], "sample")                           # empty
        self.assertEqual(m["footer"], {"year": "year"})                 # jsp:include page read
        for local in ("o", "st", "greet", "u"):
            self.assertNotIn(local, m)

    def test_r3_conflicts_and_index(self):
        m = J.mock_from([(("a",), "val"), (("a", "b"), "val"), (("l", 1, "x"), "val"), (("t",), "bool")])
        self.assertEqual(m["a"], {"b": "b"})                            # object wins over a leaf
        self.assertEqual(len(m["l"]), 2)
        self.assertEqual(m["l"][1], {"x": "x 2"})
        self.assertIs(m["t"], True)


class Plugin(unittest.TestCase):
    def test_r5_registered_behind_the_plugin_interface(self):
        sp = PL.lang_for("a/x.jsp")
        self.assertIs(PL.plug_preview("a/x.jspf"), sp["preview"])
        self.assertTrue(callable(sp["preview"]["render"]) and callable(sp["preview"]["mock"]))
        self.assertEqual(sp["preview"]["label"], "JSP")
        n, fns, skip = LG._struct_one_file("a/x.jsp", "<p>${a}</p>\n")
        self.assertEqual((n, skip, len(fns), fns[0]["lang"]), (2, 0, 1, "jsp"))   # still one jsp cell


if __name__ == "__main__":
    unittest.main()
