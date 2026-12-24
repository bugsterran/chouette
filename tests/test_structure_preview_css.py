"""structure_preview: a project's picked stylesheets — POST `css`, store record, inlining order and caps
(temp dirs only; the plug-in, the allow list and ~/.claude are patched — R1–R5)."""
import json
import os
import shutil
import tempfile
import unittest
from unittest import mock

from tests._load import chouette

SPV = chouette("structure_preview")
STO = chouette("structure_tplstore")
ST = chouette("structure_tree")
TH = chouette("tpl_html")


def _render(src, data, ctx):
    """The source is the body; `inc <target>` lines are ctx.read includes."""
    out, inc = [], []
    for ln in src.splitlines():
        if ln.startswith("inc "):
            inc.append(ctx.read(ln[4:], ctx.rel)[0])
        else:
            out.append(ln)
    return {"body": "\n".join(out), "notes": [], "inc": [x for x in inc if x], "cut": False}


FAKE = {"render": _render, "mock": lambda src, ctx: {"name": "n"}, "label": "FAKE"}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="chouette-tplcss-"))
        self.roots = {n: os.path.join(self.tmp, n) for n in ("repo", "other")}
        self.root = self.roots["repo"]
        self.store = os.path.join(self.tmp, "data", "tplmock")
        self.keep = {r: set() for r in self.roots.values()}
        for r in self.roots.values():
            os.makedirs(r)
        self.p = [mock.patch.object(SPV, "_root_keep", lambda p: (p, set(self.keep[p]), None)),
                  mock.patch.object(SPV, "_spec_for", lambda rel: FAKE if rel.endswith((".jsp", ".html")) else None),
                  mock.patch.object(STO, "STORE_DIR", self.store),
                  mock.patch.object(STO.time, "time", lambda: 1767225600),
                  mock.patch.object(ST, "_claude_dirs", lambda: {os.path.join(self.tmp, "home", ".claude")})]
        for p in self.p:
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.put("a.jsp", "<p>A</p>")
        self.put("b.html", "<p>B</p>")

    def put(self, rel, data, root=None, listed=True):
        root = root or self.root
        fp = os.path.join(root, rel)
        os.makedirs(os.path.dirname(fp), exist_ok=True)
        with open(fp, "wb") as f:
            f.write(data if isinstance(data, bytes) else data.encode("utf-8"))
        if listed:
            self.keep[root].add(rel)
        return fp

    def post(self, css, file="a.jsp", **kw):
        return SPV.preview_post(dict({"path": self.root, "file": file, "css": css}, **kw))

    def get(self, file="a.jsp", root=None):
        return SPV.preview(root or self.root, file)[1]

    def files(self):
        out = {}
        for n in sorted(os.listdir(self.store)) if os.path.isdir(self.store) else []:
            with open(os.path.join(self.store, n), "rb") as f:
                out[n] = f.read()
        return out

    def body(self, r):
        return r["html"].split("<body>", 1)[1]

    def order(self, html, *marks):
        at = [html.find(m) for m in marks]
        self.assertNotIn(-1, at, html[-400:])
        self.assertEqual(at, sorted(at))


class Picks(Base):
    def test_r1_order_kept_and_deduped(self):
        for n in ("a", "b", "c"):
            self.put("css/%s.css" % n, ".%s1{}" % n)
        code, r = self.post(["css/c.css", "css/a.css", "./css//c.css", "css/b.css"])
        self.assertEqual((code, r["ok"], r["cssMax"]), (200, True, SPV.PICKS_MAX))
        self.assertEqual(r["css"], [{"p": "css/%s.css" % n, "st": "in"} for n in "cab"])
        self.order(self.body(r), ".c1{}", ".a1{}", ".b1{}", "<p>A</p>")
        self.assertEqual(r["html"].count(".c1{}"), 1)
        self.assertEqual(SPV.picks_load(self.root), ["css/c.css", "css/a.css", "css/b.css"])

    def test_r2_other_file_and_reload(self):
        self.put("m.css", ".m1{}")
        self.put("m.css", ".m1{}", self.roots["other"])
        self.put("b.html", "<p>B</p>", self.roots["other"])
        self.assertTrue(SPV.preview_post({"path": self.root, "file": "a.jsp", "mock": {"name": "mine"}})[1]["saved"])
        r = self.post(["m.css"])[1]
        self.assertTrue(r["saved"])                             # the css save left the mock alone
        self.assertEqual(r["mock"], {"name": "mine"})
        rec = [json.loads(v.decode("utf-8")) for v in self.files().values()]
        self.assertIn(("", {"css": ["m.css"]}), [(j["file"], j["mock"]) for j in rec])
        self.assertIn(".m1{}", self.get("b.html")["html"])
        o = self.get("b.html", self.roots["other"])
        self.assertNotIn(".m1{}", o["html"])
        self.assertEqual(o["css"], [])
        self.assertTrue(self.post([])[1]["saved"])
        self.assertEqual(len(self.files()), 1)                  # [] removes the picks record only

    def test_r3_picks_before_page(self):
        self.put("own.css", ".own{}")
        self.put("p.css", ".p1{}</style><b>out</b>")
        self.put("tail.css", ".t1{}/* <!-- <script> never closed */")
        self.put("cdo.css", "<!-- .cdo{} -->")
        link = '<link rel="stylesheet" href="own.css"><p>X</p>'
        self.put("a.jsp", "<html><head>" + link + "</head></html>")
        self.put("b.html", link)
        self.post(["p.css", "tail.css", "cdo.css"])
        for f in ("a.jsp", "b.html"):
            r = self.get(f)
            self.order(self.body(r), ".p1{}", ".t1{}", ".own{}", "<p>X</p>")
            self.assertTrue(self.body(r).startswith("<style>"))
            self.assertEqual(self.body(r).count("</style>"), 4)     # one per sheet: "</style" in a pick closes nothing
            self.assertNotIn("<b>", r["html"])
            self.assertIn("<style>  .cdo{}", r["html"])             # legacy "<!--" wrapper dropped, rule kept

    def test_r3_end_tag_never_joined_in_a_pick(self):
        self.put("p.css", '.p1{}</st</styleyle><b>one</b></st@import "gone.css";yle><b>two</b>')
        r = self.post(["p.css"])[1]
        self.order(self.body(r), ".p1{}", "one", "two", "</style>", "<p>A</p>")
        self.assertEqual(self.body(r).count("</style>"), 1)
        self.assertNotIn("<b>", r["html"])

    def test_r3_same_file_once(self):
        self.put("x.css", ".x1{}")
        self.put("y.css", ".y1{}")
        self.put("top.css", '@import "x.css"; .top{}')
        self.put("a.jsp", '<i>1</i><link rel="stylesheet" href="x.css">')
        r = self.post(["x.css", "y.css"])[1]
        self.assertEqual([c["st"] for c in r["css"]], ["page", "in"])
        self.assertEqual(r["html"].count(".x1{}"), 1)
        self.order(self.body(r), ".y1{}", "<i>1</i>", ".x1{}")      # the page's copy keeps its place
        self.put("a.jsp", '<i>1</i><style>@import url("x.css");</style>')
        r = self.get()
        self.assertEqual(r["html"].count(".x1{}"), 1)
        self.order(self.body(r), ".y1{}", "<i>1</i>", ".x1{}")
        self.put("a.jsp", '<link rel="stylesheet" href="x.css">')
        self.assertEqual(self.post(["top.css"])[1]["html"].count(".x1{}"), 1)     # pick @imports a page file
        self.put("a.jsp", "<p>A</p>")
        r = self.post(["top.css", "x.css"])[1]                      # pick @imports a later pick
        self.assertEqual(r["html"].count(".x1{}"), 1)
        self.order(self.body(r), ".top{}", ".x1{}")
        self.put("two.css", '@import "x.css"; .two{}')
        r = self.post(["top.css", "two.css"])[1]                    # two picks @import the same file
        self.assertEqual(r["html"].count(".x1{}"), 1)
        self.assertEqual([c["st"] for c in r["css"]], ["in", "in"])

    def test_r3_dead_link_does_not_hide_the_pick(self):
        self.put("x.css", ".x1{}")
        self.post(["x.css"])
        link = '<link rel="stylesheet" href="x.css">'
        for name, src in (("comment", "<p>A</p><!-- %s -->" % link),
                          ("conditional comment", "<p>A</p><!--[if lt IE 9]>%s<![endif]-->" % link),
                          ("script string", "<p>A</p><script>document.write('%s')</script>" % link),
                          ("style in a comment", '<p>A</p><!-- <style>@import "x.css";</style> -->'),
                          ("style in a script", """<p>A</p><script>w('<style>@import "x.css";</style>')</script>"""),
                          ("unclosed comment", "<p>A</p><!-- " + link),
                          ("unclosed script", "<p>A</p><script>" + link)):
            with self.subTest(name):
                self.put("a.jsp", src)
                r = self.get()
                self.assertEqual(r["css"], [{"p": "x.css", "st": "in"}])
                self.assertEqual(r["html"].count(".x1{}"), 1)
                self.order(self.body(r), ".x1{}", "<p>A</p>")
        self.put("a.jsp", "<p>A</p><!x " + link)                    # a declaration swallows the tag too
        self.assertEqual(self.get()["css"], [{"p": "x.css", "st": "in"}])
        for name, src in (("after a comment", "<!-- a --><p>A</p>" + link),
                          ("dead and live", "<!-- %s --><p>A</p>%s" % (link, link)),
                          ("after a script", "<script>x()</script><p>A</p>" + link),
                          ("before a comment", "<p>A</p>%s<!-- b -->" % link),
                          ("legacy wrapped @import", '<p>A</p><style><!-- @import "x.css"; --></style>'),
                          ("comment open in CSS", "<style>/* <!-- */</style><p>A</p>" + link),
                          ("script open in CSS", "<style title='a>b'>/* <script> */</style ><p>A</p>" + link),
                          ("live @import",'<!-- a --><p>A</p><style>@import "x.css";</style><!-- b -->')):
            with self.subTest(name):
                self.put("a.jsp", src)
                r = self.get()
                self.assertEqual(r["css"], [{"p": "x.css", "st": "page"}])
                self.assertEqual(r["html"].count(".x1{}"), 1)
                self.order(self.body(r), "<p>A</p>", ".x1{}")

    def test_media_condition_kept(self):
        # A print-only sheet must not style the preview, nor hide the pick of the same file.
        self.put("x.css", ".x1{}")
        self.post(["x.css"])
        L = '<link rel=stylesheet href=x.css%s><p>A</p>'
        for name, src, want, st in (
                ("link print", L % ' media="print"', '<style media="print">.x1{}</style>', "in"),
                ("link query", L % ' media="(width < 9px)"', '<style media="(width &lt; 9px)">.x1{}</style>', "in"),
                ("link all", L % ' media="all"', '<style media="all">.x1{}</style>', "page"),
                ("link empty", L % ' media=""', "<style>.x1{}</style>", "page"),
                ("import print", '<style>@import "x.css" print;.k{}</style>', "<style>@media print{.x1{}}.k{}</style>", "in"),
                ("import url", "<style>@import url(x.css) screen and (color);</style>",
                 "<style>@media screen and (color){.x1{}}</style>", "in"),
                ("import plain", '<style>@import "x.css";</style>', "<style>.x1{}</style>", "page"),
                ("import layer", '<style>@import "x.css" layer(base);</style>', "<style>.x1{}</style>", "page"),
                ("import gone", '<style>@import "no.css" print;.k{}</style>', "<style>.k{}</style>", "in")):
            with self.subTest(name):
                self.put("a.jsp", src)
                r = self.get()
                self.assertIn(want, self.body(r))
                self.assertEqual(r["css"], [{"p": "x.css", "st": st}])
        self.put("top.css", '@import "x.css" print;.top{}')          # the same rule inside a pick
        self.put("a.jsp", "<p>A</p>")
        r = self.post(["top.css"])[1]
        self.assertIn("<style>@media print{.x1{}}.top{}</style>", r["html"])
        r = self.post(["top.css", "x.css"])[1]
        self.assertIn("<style>.x1{}</style>", r["html"])

    def test_import_that_does_not_end_cleanly(self):
        # The importing sheet keeps its rules, and a stray `}` never ends the `@media print{` around the import.
        for css, got in (("#u{color:red", "#u{color:red}"), ("#u{}/* x", "#u{}/* x*/"), ('#u{content:"x', '#u{content:"x"}'),
                         ("#v{}} #u{color:red}", "#v{}) #u{color:red}"), ("#u{}#v, .x", "#u{}#v, .x;{}")):
            self.put("x.css", css)
            for cond, want in (("", got), (" print", "@media print{%s}" % got), (" layer(a)", got)):
                self.put("a.jsp", '<style>@import "x.css"%s;#t{color:green}</style>' % cond)
                self.assertIn("<style>%s#t{color:green}</style>" % want, self.body(self.get()), css + cond)
        self.put("top.css", '@import "x.css" print;.top{}')          # the same inside a pick
        self.put("a.jsp", "<p>A</p>")
        self.assertIn("@media print{#u{}#v, .x;{}}.top{}</style>", self.post(["top.css"])[1]["html"])

    def test_import_cut_at_the_limit(self):
        with mock.patch.object(ST, "FILE_MAX_BYTES", 40):
            self.put("x.css", "#u{color:red}\n@media screen{\n#v{color:red}\n#w{color:red}\n}")
            self.put("a.jsp", '<style>@import "x.css";#t{}</style>')
            self.assertIn("<style>#u{color:red}\n@media screen{}#t{}</style>", self.body(self.get()))
            self.assertIn({"k": "assets", "label": "css 1 first 0 KB only", "line": 0}, self.get()["notes"])

    def test_alternate_and_disabled_links(self):
        # A browser applies neither; a pick of the same file is not hidden by them.
        self.put("x.css", ".x1{}")
        self.post(["x.css"])
        for at in ('rel="alternate stylesheet" title=x', "rel=stylesheet disabled", 'rel="stylesheet" DISABLED=""'):
            self.put("a.jsp", "<link %s href=x.css><p>A</p>" % at)
            r = self.get()
            self.assertEqual((r["css"], r["html"].count(".x1{}")), ([{"p": "x.css", "st": "in"}], 1), at)
            self.assertLess(r["html"].find(".x1{}"), r["html"].find("<p>A</p>"))

    def test_all_inlined_label(self):
        # The page reads this label (81j strTplNotes): only «inlined» = nothing missing. Same strings as its JS test.
        self.put("x.css", ".x1{}")
        self.put("y.png", b"\x89PNG")
        note = lambda src: (self.put("a.jsp", src), [n["label"] for n in self.get()["notes"] if n["k"] == "assets"])[1]
        self.assertEqual(note("<link rel=stylesheet href=x.css><img src=y.png>"), ["css 1 inlined · img 1 inlined"])
        self.assertEqual(note("<link rel=stylesheet href=x.css><link rel=stylesheet href=no.css>"), ["css 1 inlined · 1 not found"])

    def test_tag_written_as_text_is_not_an_asset(self):
        # inline_assets reads tags by inert()'s rules: text of a form field, a title or an attribute is no stylesheet.
        self.put("x.css", ".x1{}")
        self.post(["x.css"])
        link = '<link rel=stylesheet href=x.css>'
        for name, src in (("textarea", "<p>A</p><textarea>%s</textarea>" % link),
                          ("title", "<title>%s</title><p>A</p>" % link),
                          ("attribute", "<p>A</p><b title='%s'>B</b>" % link),
                          ("script end tag", "<p>A</p><script>1</script a='%s'>" % link.replace(">", "")),
                          ("unclosed textarea", "<p>A</p><textarea>" + link)):
            with self.subTest(name):
                self.put("a.jsp", src)
                r = self.get()
                self.assertEqual(r["css"], [{"p": "x.css", "st": "in"}])
                self.assertEqual(r["html"].count(".x1{}"), 1)
                self.order(self.body(r), ".x1{}", "<p>A</p>")
        for name, src in (("comment open in a textarea", "<textarea><!-- </textarea><p>A</p>" + link),
                          ("script open in an attribute", "<p title='<script>'>A</p>" + link),
                          ("after an empty svg style", "<svg><style/></svg><p>A</p>" + link)):
            with self.subTest(name):
                self.put("a.jsp", src)
                r = self.get()
                self.assertEqual(r["css"], [{"p": "x.css", "st": "page"}])
                self.assertIn("<style>.x1{}</style>", self.body(r))
                self.assertEqual(r["html"].count(".x1{}"), 1)

    def test_import_and_url_as_css_text(self):
        self.put("x.css", ".x1{}")
        self.put("i.png", "PNG")
        uri = 'url("data:image/png;base64,UE5H")'
        for name, css, want in (
                ("comment", '/* @import "x.css"; */.k{}', '/* @import "x.css"; */.k{}'),
                ("comment then live", '/* @import "x.css"; */@import "x.css";.k{}', '/* @import "x.css"; */.x1{}.k{}'),
                ("unclosed comment", '.k{}/* @import "x.css";', '.k{}/* @import "x.css";'),
                ("string", ".k{content:'@import \\'x.css;'}", ".k{content:'@import \\'x.css;'}"),
                ("image in a comment", "/* url(i.png) */.k{background:url(i.png)}", "/* url(i.png) */.k{background:%s}" % uri),
                ("last import without a semicolon", '@import "x.css"', ".x1{}"),
                ("after a rule", '.k{}@import "x.css";', '.k{}@import "x.css";'),
                ("inside a rule", '.k{@import "x.css";}', '.k{@import "x.css";}'),
                ("after another at-rule", '@namespace url(n);@import "x.css";', '@namespace url(n);@import "x.css";'),
                ("after charset, layer and an import", '@charset "utf-8";@layer a, b;@import "no.css"; /* c */ @import "x.css";.k{}',
                 '@charset "utf-8";@layer a, b; /* c */ .x1{}.k{}'),
                ("a block is no import", '@import "x.css" {}.k{background:url(i.png)}', '@import "x.css" {}.k{background:%s}' % uri),
                ("quoted name", "@import url('x.css');.k{background:url( 'i.png' )}", ".x1{}.k{background:%s}" % uri)):
            with self.subTest(name):
                self.put("a.jsp", "<style>%s</style>" % css)
                self.assertIn("<style>%s</style>" % want, self.body(self.get()))

    def test_r3_seen_never_changes_the_page(self):
        self.put("x.css", ".x1{}")
        src = '<!-- <link rel="stylesheet" href="x.css"> --><style>@import "x.css";</style><link rel=stylesheet href=x.css><p>'
        ctx, seen = SPV._Ctx(self.root, self.keep[self.root], "a.jsp"), set()
        self.assertEqual(SPV.inline_assets(src, ctx), SPV.inline_assets(src, ctx, "", seen))
        self.assertEqual(seen, {"x.css"})

    def test_r3_caps_separate(self):
        for n in ("p1", "p2", "g1", "g2"):
            self.put(n + ".css", ".%s{}" % n)
        self.put("a.jsp", '<link rel="stylesheet" href="g1.css"><link rel="stylesheet" href="g2.css">')
        with mock.patch.object(SPV, "INLINE_FILES_MAX", 2):
            self.put("p3.css", ".p3{}")
            r = self.post(["p1.css", "p2.css", "p3.css"])[1]
        self.assertEqual([c["st"] for c in r["css"]], ["in", "in", "cap"])
        self.order(self.body(r), ".p1{}", ".p2{}", ".g1{}", ".g2{}")
        self.assertNotIn(".p3{}", r["html"])
        self.put("imp.css", '@import "g1.css"; @import "g2.css"; .imp{}')
        self.put("b.html", "<p>B</p>")
        with mock.patch.object(SPV, "INLINE_FILES_MAX", 2):
            r = self.post(["imp.css"], "b.html")[1]
        self.assertEqual(r["css"], [{"p": "imp.css", "st": "cap"}])     # a part over the cap is said too
        self.assertIn(".imp{}", r["html"])
        for i in range(SPV.READS_MAX):
            self.put("i%d.txt" % i, "x")
        self.put("a.jsp", "\n".join("inc i%d.txt" % i for i in range(SPV.READS_MAX)))
        r = self.post(["p1.css"])[1]
        self.assertEqual(len(r["inc"]), SPV.READS_MAX)
        self.assertEqual(r["css"], [{"p": "p1.css", "st": "in"}])
        with mock.patch.object(ST, "FILE_MAX_BYTES", 12):
            self.put("a.jsp", "<p>A</p>")
            self.put("p1.css", ".p1{}\n.p1b{color:red}\n")
            r = self.get()
        self.assertEqual(r["css"], [{"p": "p1.css", "st": "cut"}])
        self.assertIn(".p1{}", r["html"])
        self.assertNotIn(".p1b", r["html"])

    def imgs(self, name, n, size=20):
        """Sheet `name` with n background images of its own."""
        for i in range(n):
            self.put("i/%s%d.png" % (name, i), b"P" * size)
        self.put(name + ".css", ".%s{}" % name + "".join(".b{background:url(i/%s%d.png)}" % (name, i) for i in range(n)))

    def sts(self, r):
        return [c["st"] for c in r["css"]]

    def test_r2_images_do_not_push_out_a_pick(self):
        self.imgs("one", 45)
        self.imgs("two", 45)
        r = self.post(["one.css", "two.css"])[1]
        self.assertEqual(self.sts(r), ["in", "in"])
        self.order(self.body(r), ".one{}", ".two{}", "<p>A</p>")
        self.assertEqual(r["html"].count("data:image/png"), 90)

    def test_r3_image_caps_leave_the_css(self):
        self.imgs("one", 6)
        self.imgs("two", 1)
        self.put("tri.css", ".tri{}")
        picks, reads, orig = ["one.css", "two.css", "tri.css"], [], SPV._bytes

        def spy(root, keep, rel, cap):
            reads.append(rel)
            return orig(root, keep, rel, cap)
        with mock.patch.object(SPV, "PICK_IMGS_MAX", 4), mock.patch.object(SPV, "_bytes", spy):
            r = self.post(picks)[1]
        self.assertEqual(self.sts(r), ["img", "img", "in"])
        self.order(self.body(r), ".one{}", ".two{}", ".tri{}")
        self.assertEqual(r["html"].count("data:image/png"), 4)
        self.assertEqual(sum(p.endswith(".png") for p in reads), 4)     # nothing read past the cap
        one = len(SPV.base64.b64encode(b"P" * 20)) + len("data:image/png;base64,")
        with mock.patch.object(SPV, "INLINE_BUDGET", 5 * one):          # chars: sheet two still fits, its image does not
            self.put("one.css", ".one{}" + "".join(".b{background:url(i/one%d.png)}" % (i % 2) for i in range(6)))
            r = self.post(picks)[1]
        self.assertEqual(self.sts(r)[1:], ["img", "in"])
        self.assertIn(".two{}", r["html"])
        self.put("big.css", ".big{background:url(i/big.png)}")
        self.put("big2.css", ".big2{background:url(i/big.png)}")
        self.put("i/big.png", b"P" * 50)
        self.put("miss.css", ".miss{background:url(i/none.png)}")
        with mock.patch.object(SPV, "ASSET_MAX", 40):
            r = self.post(["big.css", "big2.css", "miss.css"])[1]
        self.assertEqual(self.sts(r), ["img", "img", "in"])             # a missing image is not a cap

    def test_r3_css_cap_wins_over_images(self):
        self.imgs("one", 3)
        self.put("x.css", ".x1{}")
        self.put("one.css", '@import "x.css"; .one{background:url(i/one0.png)} .o{background:url(i/one1.png)}')
        self.put("two.css", ".two{}")
        with mock.patch.object(SPV, "INLINE_FILES_MAX", 1), mock.patch.object(SPV, "PICK_IMGS_MAX", 1):
            r = self.post(["one.css", "two.css"])[1]
        self.assertEqual(self.sts(r), ["cap", "cap"])
        self.assertNotIn(".two{}", r["html"])
        self.put("one.css", ".one{background:url(i/one0.png)}\n.tail{}\n")
        with mock.patch.object(ST, "FILE_MAX_BYTES", 40), mock.patch.object(SPV, "PICK_IMGS_MAX", 0):
            self.assertEqual(self.sts(self.get()), ["cut", "in"])   # cut wins over img

    def test_images_over_a_cap_are_counted_but_not_read(self):
        body = "".join('<img src="i/one%d.png">' % i for i in range(9)) + '<img src="i/none.png">'
        self.imgs("one", 9)
        self.put("i/one8.png", b"P" * 50)
        uri = len(SPV.base64.b64encode(b"P" * 20)) + len("data:image/png;base64,")
        reads, orig = [], SPV._bytes

        def spy(root, keep, rel, cap):
            reads.append(rel)
            return orig(root, keep, rel, cap)
        for caps in ({"INLINE_FILES_MAX": 2}, {"INLINE_BUDGET": 2 * uri}):
            del reads[:]
            a = SPV._Inline(SPV._Ctx(self.root, self.keep[self.root], "a.jsp"))
            with mock.patch.multiple(SPV, _bytes=spy, ASSET_MAX=40, **caps), \
                    mock.patch.object(SPV, "_Inline", lambda *_a: a):
                out, label = SPV.inline_assets(body, a.ctx)
            self.assertEqual(out.count("data:image/png"), 2)
            self.assertEqual(label, "img 2 inlined · 1 not found · 6 over the inline cap · 1 too large")
            self.assertEqual(reads, ["i/one0.png", "i/one1.png"])
            self.assertEqual(sum(isinstance(u, str) for u in a.uri.values()), 2)    # nothing kept for the rest

    def test_r3_page_caps_stay_shared(self):
        self.imgs("own", 2)
        self.put("own2.css", ".own2{}")
        self.put("a.jsp", '<link rel="stylesheet" href="own.css"><link rel="stylesheet" href="own2.css">')
        self.imgs("one", 5)
        with mock.patch.object(SPV, "INLINE_FILES_MAX", 3):
            a, b = self.get(), self.post(["one.css"])[1]
        self.assertEqual(self.sts(b), ["in"])
        for r in (a, b):                                                # sheet + 2 images fill the page's 3 files
            self.assertEqual(r["notes"], [{"k": "assets", "label": "css 1 inlined · 1 over the inline cap · img 2 inlined",
                                           "line": 0}, {"k": "dropped", "label": "link 1", "line": 0}])
            self.assertNotIn(".own2{}", r["html"])

    def test_r4_refused_and_store_unchanged(self):
        self.put("ok.css", ".ok{}")
        self.put("n.txt", "x")
        self.put("un.css", ".un{}", listed=False)
        self.put("key.css", ".key{}")
        self.put("bin.css", b"a\x00b")
        out = os.path.join(self.tmp, "out.css")
        with open(out, "w", encoding="utf-8") as f:
            f.write(".out{}")
        os.symlink(out, os.path.join(self.root, "ln.css"))
        self.keep[self.root].add("ln.css")
        self.post(["ok.css"])
        before = self.files()
        with mock.patch.object(ST, "SECRET_PATS", ("key*",)):
            for bad in ("../out.css", out, "ln.css", "un.css", "n.txt", "key.css", "bin.css", "", "gone.css", "\ud800.css"):
                code, r = self.post(["ok.css", bad])
                self.assertEqual((code, r["ok"], r["msg"]), (200, False, "This stylesheet cannot be used: {file}"), bad)
                json.dumps(r, ensure_ascii=False).encode("utf-8")
                self.assertEqual(self.files(), before, bad)
        for bad in (["ok.css"] * (SPV.PICKS_MAX + 1), "ok.css", None, {"0": "ok.css"}, [1], [None], ["a" * 1025]):
            self.assertEqual(self.post(bad)[0], 400)
        self.assertEqual(self.post(["ok.css"], mock={"a": 1})[0], 400)
        self.assertEqual(self.post(["ok.css"], mock=None)[0], 400)
        self.assertEqual(self.post(["ok.css"], file=3)[0], 400)
        self.assertEqual(self.files(), before)
        with mock.patch.object(STO.tempfile, "mkstemp", side_effect=OSError):
            self.assertEqual(self.post(["ok.css"])[1], {"ok": False, "msg": "Could not save the stylesheets."})

    def test_r4_render_checks_again(self):
        self.put("a.css", ".a1{}")
        self.post(["a.css"])
        self.put("a.css", b".a1{}\x00")
        r = self.get()
        self.assertEqual(r["css"], [{"p": "a.css", "st": "no"}])
        self.assertNotIn(".a1{}", r["html"])
        SPV.store_save(self.root, "", {"css": ["../x.css", 7, "n.txt", "a.css", "a.css"]})     # hand-edited record
        self.assertEqual(SPV.picks_load(self.root), ["a.css"])

    def test_r4_deleted_css_is_gone(self):
        self.put("a.css", ".a1{}")
        fp = self.put("b.css", ".b1{}")
        self.post(["b.css", "a.css"])
        os.remove(fp)
        for listed in (True, False):                                # a stale listing and a fresh one
            if not listed:
                self.keep[self.root].discard("b.css")
            r = self.get()
            self.assertTrue(r["ok"])
            self.assertEqual(r["css"], [{"p": "b.css", "st": "gone"}, {"p": "a.css", "st": "in"}])
            self.assertIn(".a1{}", r["html"])
        r = self.post(["a.css", "b.css"])[1]
        self.assertEqual(r["css"], [{"p": "a.css", "st": "in"}, {"p": "b.css", "st": "gone"}])

    def test_r5_no_picks_same_html(self):
        self.put("own.css", ".own{}")
        self.put("a.jsp", '<link rel="stylesheet" href="own.css"><style>.s{}</style><script>x()</script><p>A</p>')
        with open(os.path.join(self.root, "a.jsp"), encoding="utf-8") as f:
            src = f.read()
        body, label = SPV.inline_assets(src, SPV._Ctx(self.root, self.keep[self.root], "a.jsp"))
        want = TH.page(body)
        notes = [{"k": "assets", "label": label, "line": 0}, {"k": "dropped", "label": "script 1", "line": 0}]

        def same(r):
            self.assertEqual((r["html"], r["notes"], r["css"]), (want, notes, []))
        same(self.get())
        self.post(["own.css"])
        self.put("p.css", ".p1{}")
        self.assertNotEqual(self.post(["p.css"])[1]["html"], want)
        same(self.post([])[1])
        same(self.get())


if __name__ == "__main__":
    unittest.main()
