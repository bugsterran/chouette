"""tpl_html: preview page envelope (R1 CSP meta first) and inert() (R4 nothing active, nothing fetched)."""
import re
import unittest

from tests._load import chouette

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
    def test_r4_dropped_tags_become_placeholders(self):
        for t in ("script", "link", "iframe", "frame", "object", "embed", "applet", "portal", "base", "meta"):
            out = H.inert("a<%s x=1>b" % t)
            self.assertNotIn("<" + t, out.lower(), t)
            self.assertIn('class="tplph"', out, t)
            self.assertIn("&lt;%s&gt;" % t, out, t)

    def test_r4_script_body_and_case(self):
        out = H.inert("a<SCRIPT type=x>if(a<b){x()}</ScRiPt >c")
        self.assertNotIn("x()", out)
        self.assertTrue(out.startswith("a<span") and out.endswith("c"))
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
        self.assertEqual(out, '<div title="a > b" data-x="<script>">t</div>')

    def test_r4_quote_in_value_requoted(self):
        self.assertEqual(H.inert("<p title='say \"hi\"'>"), '<p title="say &quot;hi&quot;">')

    def test_r4_stray_lt_and_comments(self):
        self.assertEqual(H.inert("a < b <3 </> c"), "a &lt; b &lt;3  c")
        self.assertEqual(H.inert("x<!-- <script>alert(1)</script> -->y<!doctype html>z"), "xyz")
        self.assertEqual(H.inert("x<!-->y"), "xy")


if __name__ == "__main__":
    unittest.main()
