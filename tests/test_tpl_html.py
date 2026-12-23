"""tpl_html: preview page envelope (R1 CSP meta first) and inert() (R4 nothing active, nothing fetched)."""
import random
import re
import subprocess
import sys
import unittest

from tests._load import ROOT, chouette

H = chouette("tpl_html")


class Page(unittest.TestCase):
    def test_r1_csp_meta_first_in_head(self):
        p = H.page("<p>x</p>")
        head = p.split("<head>", 1)[1]
        self.assertTrue(head.startswith('<meta http-equiv="Content-Security-Policy" content="%s">' % H.PREVIEW_CSP))
        self.assertIn("default-src 'none'", H.PREVIEW_CSP)
        self.assertIn("form-action 'none'", H.PREVIEW_CSP)
        self.assertIn("base-uri 'none'", H.PREVIEW_CSP)
        self.assertTrue(p.startswith("<!doctype html>"))
        self.assertIn("<body><p>x</p></body>", p)

    def test_r4_body_goes_through_inert(self):
        self.assertNotIn("<script", H.page("<script>alert(1)</script>").split("</style>", 1)[1])


class Inert(unittest.TestCase):
    def test_r4_dropped_tags_silent_or_boxed_and_counted(self):
        for t in ("iframe", "frame", "object", "embed", "applet", "portal"):      # content the reader expects
            out = H.inert("a<%s x=1>b" % t)
            self.assertNotIn("<" + t, out.lower(), t)
            self.assertIn('class="tplph"', out, t)
            self.assertIn("&lt;%s&gt;" % t, out, t)
        d = {}
        out = H.inert('a<script>x()</script><link rel=stylesheet href=x.css><meta charset=x><base href=/><script src=y>'
                      '</script>b', d)
        self.assertEqual(out, "ab")                                               # head-only tags vanish silently
        self.assertEqual(d, {"script": 2, "link": 1, "meta": 1, "base": 1})
        self.assertEqual(H.dropped_label(d), "script 2 · base 1 · link 1 · meta 1")
        self.assertEqual(H.dropped_label({}), "")

    def test_r4_only_inline_data_images_keep_src(self):
        out = H.inert('<img src="data:image/png;base64,AAA="><img src="x.png"><a src="data:image/png;base64,A">'
                      '<img src="data:text/html,x">')
        self.assertIn('<img src="data:image/png;base64,AAA=">', out)
        self.assertIn('<img data-tpl-src="x.png">', out)
        self.assertIn('<a data-tpl-src=', out)
        self.assertIn('<img data-tpl-src="data:text/html,x">', out)

    def test_r4_script_body_and_case(self):
        out = H.inert("a<SCRIPT type=x>if(a<b){x()}</ScRiPt >c")
        self.assertNotIn("x()", out)
        self.assertEqual(out, "ac")
        self.assertNotIn("alert", H.inert("<script/>alert(1)</script>"))

    def test_r4_unclosed_script_dropped(self):
        out = H.inert("ok<script>alert(1)<p>more")
        self.assertNotIn("alert", out)
        self.assertNotIn("more", out)
        self.assertNotIn("<", H.inert("ok<script src=x").replace("<span", "").replace("</span", ""))

    def test_r4_url_attrs_renamed(self):
        out = H.inert('<a href="http://x/" ping=p><img src=x.png srcset="a 1x"><form action=/s><button formaction=/b>'
                      '<svg><use xlink:href="#i"/></svg><video poster=p.png><table background=b.png>')
        for a in ("href", "src", "srcset", "action", "formaction", "poster", "background", "ping"):
            self.assertIsNone(re.search(r"\s%s=" % a, out), a)
        self.assertIn('data-tpl-href="http://x/"', out)
        self.assertIn('data-tpl-xlink-href="#i"', out)

    def test_r4_on_attrs_removed(self):
        out = H.inert('<div onclick="x()" ONMOUSEOVER=y class=k><img src=x onerror=alert(1)>')
        self.assertNotIn("onclick", out.lower())
        self.assertNotIn("onmouseover", out.lower())
        self.assertNotIn("onerror", out)
        self.assertIn('class="k"', out)

    def test_r4_gt_inside_quotes_survives(self):
        out = H.inert('<div title="a > b" data-x=\'<script>\'>t</div>')
        self.assertEqual(out, '<div title="a > b" data-x="&lt;script>">t</div>')
        self.assertEqual(H.inert("<img src='data:image/svg+xml,<svg/>'>"), '<img src="data:image/svg+xml,&lt;svg/>">')

    def test_attr_value_never_opens_a_tag(self):
        for t in ("style", "textarea", "title"):         # "<style/>" still opens style text in HTML
            out = H.inert('<%s/><p title="</%s><img src=x onerror=alert(1)>">z' % (t, t))
            self.assertEqual(out, '<%s /><p title="&lt;/%s>&lt;img src=x onerror=alert(1)>">z' % (t, t))

    def test_r4_name_starting_with_equals_dropped(self):
        # ` a =b="x onerror=1"` is re-read by a browser as a='b="x' plus a live onerror
        self.assertEqual(H.inert('<img a/=b="x onerror=alert(1) src=http://h/ ">'), "<img a>")

    def test_r4_quote_in_value_requoted(self):
        self.assertEqual(H.inert("<p title='say \"hi\"'>"), '<p title="say &quot;hi&quot;">')

    def test_r4_stray_lt_and_comments(self):
        self.assertEqual(H.inert("a < b <3 </> c"), "a &lt; b &lt;3  c")
        self.assertEqual(H.inert("x<!-- <script>alert(1)</script> -->y<!doctype html>z"), "xyz")
        self.assertEqual(H.inert("x<!-->y"), "xy")


class PlainText(unittest.TestCase):
    """<title> and <textarea> hold text: a tag name in it opens nothing."""

    def test_tags_in_text_keep_the_page(self):
        self.assertEqual(H.inert("<title>The <style> tag</title><p>one</p>"), "<title>The &lt;style> tag</title><p>one</p>")
        d = {}
        self.assertEqual(H.inert("<textarea rows=2><script>a<b</script><style><!-- </TEXTAREA ><p>x</p>", d),
                         '<textarea rows="2">&lt;script>a&lt;b&lt;/script>&lt;style>&lt;!-- </textarea><p>x</p>')
        self.assertEqual(d, {})

    def test_text_end(self):
        self.assertEqual(H.inert("<textarea>a</textareas><b>"), "<textarea>a&lt;/textareas>&lt;b></textarea>")
        self.assertEqual(H.inert("<svg><title/><p>x</p>"), "<svg><title /><p>x</p>")


class CssClosed(unittest.TestCase):
    """css_closed: an imported sheet never reaches into the CSS after it (each form compared with Chrome, 2026-12-23)."""

    def test_clean_sheet_is_untouched(self):
        for s in ("", "a{b:c}", "@media print{a{b:c}}\n/* }{ */ ", "a{content:'}\\''}", 'a[b="{"]{}', "a{b:url(x{'y.png)}", "a\\{b{}", "a{b:(})}"):
            self.assertEqual(H.css_closed(s), s)

    def test_open_at_the_end(self):
        for s, want in (("a{b:c", "a{b:c}"), ("@media print{a{b:c", "@media print{a{b:c}}"), ("a{}/* x", "a{}/* x*/"), ("a{}/*/", "a{}/*/*/"),
                        ('a{b:"x', 'a{b:"x"}'), ("a{b:'x\\", "a{b:'x'}"), ('a{b:"x\\"', 'a{b:"x\\""}'), ("a{b:url(x", "a{b:url(x)}"),
                        ("a{b:url(x\\)", "a{b:url(x\\))}"), ("a{b:f(1", "a{b:f(1)}"), ("a{b:c\\", "a{b:c\\fffd }")):
            self.assertEqual(H.css_closed(s), want)

    def test_unfinished_rule_does_not_take_the_next_one(self):
        for s in ("a{}b, c", "@media print", "a{}\\7d", "a{}\xa0"):
            self.assertEqual(H.css_closed(s), s + ";{}")
        self.assertEqual(H.css_closed(":not(.b{c:d}"), ":not(.b{c:d});{}")      # `}` closed the inner block only

    def test_stray_brace(self):
        self.assertEqual(H.css_closed("a{}} u,b{c:d}"), "a{}) u,b{c:d}")          # ⚠not "\\7d ": `b` would still match
        self.assertEqual(H.css_closed("a{b:(}"), "a{b:(})}")                      # inside `(` it closes nothing
        self.assertEqual(H.css_closed("<![CDATA[ } u{}"), "  ) u{}")              # _css blanks the opener, so it opens nothing here

    def test_largest_sheet_is_linear(self):
        # 512 KB (structure_tree.FILE_MAX_BYTES) of each: well under a second when linear, many minutes when quadratic.
        run = ("import sys; from chouette.tpl_html import css_closed as c; n = 512 * 1024\n"
               "for x in sys.argv[1:]: s = (x * n)[:n]; assert len(c(s)) <= 2 * n + 8, x\n"
               "k = n // 2; s = '{' * k + ')' * k; assert c(s) == s + '}' * k\n"
               "s = '(' * k + '}' * k; assert c(s) == s + ')' * k + ';{}'")
        r = subprocess.run([sys.executable, "-B", "-c", run, "{", "}", "{}", "([{", "\\", '"', "'\n", "/*/", "url(\\", "x/**/", "<!--"],
                           cwd=ROOT, stderr=subprocess.PIPE, timeout=60)
        self.assertEqual((r.returncode, r.stderr), (0, b""))


class LinkApplies(unittest.TestCase):
    def test_alternate_and_disabled(self):
        for d, want in (({"rel": "stylesheet"}, True), ({"rel": " Preload STYLESHEET", "title": "x"}, True), ({"rel": "alternate stylesheet", "title": "x"}, False),
                        ({"rel": "Stylesheet Alternate"}, False), ({"rel": "stylesheet", "disabled": None}, False), ({"rel": "stylesheet", "disabled": "false"}, False),
                        ({"rel": "icon"}, False), ({"rel": None}, False), ({}, False)):
            self.assertIs(H.link_applies(dict(d, href="a.css")), want, d)
        self.assertFalse(H.link_applies({"rel": "stylesheet"}) or H.link_applies({"rel": "stylesheet", "href": ""}))


class StyleText(unittest.TestCase):
    """Text inside <style> is CSS: the page after it stays, the CSS keeps its meaning, no '<' can open a tag."""

    def css(self, src, want):
        self.assertEqual(H.inert("<style>%s</style><p>after</p>" % src), "<style>%s</style><p>after</p>" % want, src)

    def test_markup_in_a_comment_keeps_the_page(self):
        self.css("/* <!-- x */ .a{}", r"/* \3c !-- x */ .a{}")
        self.css("/* <script> */ .a{}", r"/* \3c script> */ .a{}")
        self.css('/* <b title=" */ .a{}', r'/* \3c b title=" */ .a{}')
        self.css("/* it's */ .a{content:'<i>'}", r"/* it's */ .a{content:'\3c i>'}")

    def test_media_range(self):
        for q in ("(width < 600px)", "(width <600px)", "(width <= 600px)", "(400px < width <= 9in)"):
            self.css("@media %s{.a{}}" % q, "@media %s{.a{}}" % q)
        self.css("@media (400px<width<600px){.a{}}", "@media (400px< width<600px){.a{}}")

    def test_legacy_wrappers(self):
        self.css("<!-- .a{color:red} -->", "  .a{color:red} -->")
        self.css("<![CDATA[ .a{} ]]>", "  .a{} ]]>")
        self.css("/*<![cdata[*/ .a{} /*]]>*/", r"/*\3c ![cdata[*/ .a{} /*]]>*/")

    def test_strings(self):
        self.css(".a{content:'<i>'}", r".a{content:'\3c i>'}")
        self.css('.a{content:"</b> < 1 \\"<i"}', r'.a{content:"\3c /b> < 1 \"\3c i"}')
        self.css(".a{content:'<\n.b<c{}", ".a{content:'<\n.b< c{}")                # an unescaped newline ends it
        self.css('"\\a\n<b"', '"\\a\n\\3c b"')                                     # a hex escape takes the newline
        self.css('"\\\r\n<b" <c', '"\\\r\n\\3c b" < c')

    def test_escaped_lt(self):
        self.css(r".\<md\:hidden{}", r".\3c md\:hidden{}")
        self.css(r'.a{content:"\<i"}', r'.a{content:"\3c i"}')
        self.css(r'.a{content:"\\<i"}', r'.a{content:"\\\3c i"}')
        self.css(r'.a\"b<c{}', r'.a\"b< c{}')                                      # \" opens no string

    def test_unquoted_url(self):
        self.css(".a{background:URL(data:image/svg+xml,<svg/>)} a<b", r".a{background:URL(data:image/svg+xml,\3c svg/>)} a< b")
        self.css(".a{background:url( '<svg' )} a<b", r".a{background:url( '\3c svg' )} a< b")
        self.css("my-url(a<b)", "my-url(a< b)")

    def test_style_end(self):
        self.assertEqual(H.inert("<style>/* <!-- */ .a<b{}"), r"<style>/* \3c !-- */ .a< b{}</style>")
        self.assertEqual(H.inert("<style>.a{}</STYLE x><p>x</p>"), "<style>.a{}</style><p>x</p>")
        self.assertEqual(H.inert("<style>.a</styles>b</style>c"), "<style>.a< /styles>b</style>c")
        self.assertEqual(H.inert("<svg><style/><p>x</p>"), "<svg><style /><p>x</p>")

    def test_css_text_is_not_counted(self):
        d = {}
        H.inert("<style>/* <script><link><iframe> */</style><script></script>", d)
        self.assertEqual(d, {"script": 1})

    def test_no_live_tag_where_style_is_markup(self):
        for box in ("svg", "math", "textarea", "title"):
            for css in ("<img src=x onerror=alert(1)>", "/*<img src=x>*/", "'<img src=x>'", "url(<img src=x>)", r"\<img src=x>"):
                out = H.inert("<%s><style>%s</style>" % (box, css))
                self.assertIsNone(re.search(r"<(?!/?(?:%s|style)\b)[A-Za-z/!?]" % box, out), out)

    def test_fuzz_no_tag_open(self):
        rnd = random.Random(7)
        abc = ["<", "<", "/", "!", "?", "-", "*", '"', "'", "\\", "(", "url(", ")", "\n", "\r", "a", "3c", " ", ">", "/*", "*/",
               "</style>", "<style>", "<script>", "<svg>", "<!--", "-->", "<![CDATA["]
        for _ in range(8000):
            x = "".join(rnd.choice(abc) for _ in range(rnd.randint(1, 14)))
            self.assertIsNone(re.search(r"<[A-Za-z/!?]", H._css(x)), repr(x))
            x = x.replace("</style>", "</style")          # inside the block: only the three tags inert() wrote
            out = H.inert("<svg><style>a%sa</style>" % x)
            if not re.search(r"</style[\s/>]", x):
                self.assertEqual(re.findall(r"<[A-Za-z/!?]\w*", out), ["<svg", "<style", "</style"], repr(x))

    def test_fuzz_whole_output(self):
        rnd = random.Random(11)
        own = re.compile(r"""</?[a-z][^\s/>]*(?: [^\s"'<`/>]+?(?:="[^"<]*")?)*(?: /)?>""")     # a tag as inert() writes it
        abc = ["<", "<", "/", "!", "?", "-", '"', "'", "\\", "url(", "\n", "a", " ", ">", "/>", "=", "/*", "*/", "<a", "<!--", "-->",
               "<style>", "<style/>", "</style>", "<script>", "</script>", "<svg>", "</svg>", "<title>", "<title/>", "</title>",
               "<textarea>", "<textarea/>", "</textarea>", '<p title="', "<p title='", '">', "<img src=x onerror=a>", "<iframe>"]
        for _ in range(12000):
            x = "".join(rnd.choice(abc) for _ in range(rnd.randint(1, 16)))
            out = H.inert(x)
            self.assertIsNone(re.search(r"<[A-Za-z/!?]", own.sub("\0", out)), repr((x, out)))


if __name__ == "__main__":
    unittest.main()
