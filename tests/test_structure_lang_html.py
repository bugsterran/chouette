"""structure_lang_html: static HTML preview through the plug-in interface and tpl_html.page (R1, R4, R5)."""
import unittest

from tests._load import chouette

PL = chouette("structure_plug")
H = chouette("structure_lang_html")
TH = chouette("tpl_html")


class Ctx(object):
    rel = "a.html"

    def read(self, target, from_rel):
        raise AssertionError("static HTML reads nothing")


class HtmlPreview(unittest.TestCase):
    def test_r1_r4_markup_kept_scripts_dropped_handlers_removed(self):
        sp = PL.plug_preview("docs/A.HTM")
        self.assertIs(sp, PL.plug_preview("a.html"))
        self.assertEqual(sp["mock"]("<p>${x}</p>", Ctx()), {})
        src = '<b>x</b><script>alert(1)</script><p onclick="go()">p</p>'
        r = sp["render"](src, {}, Ctx())
        self.assertEqual(r, {"body": src, "notes": [], "inc": [], "cut": False})   # body is markup, not escaped
        page = TH.page(r["body"])                                                  # the single safety point
        body = page.split("<body>", 1)[1]
        self.assertIn("<b>x</b>", body)
        self.assertNotIn("<script", body)
        d = {}
        TH.page(r["body"], d)
        self.assertEqual(d, {"script": 1})                                         # script dropped, counted in notes
        self.assertNotIn("onclick", body)

    def test_r5_preview_only_stays_out_of_the_walk(self):
        self.assertIsNotNone(PL.lang_for("a.html")["preview"])
        self.assertNotIn(".html", PL.plug_exts())
        self.assertNotIn(".htm", PL.plug_exts())
        self.assertIn(".svelte", PL.plug_exts())


if __name__ == "__main__":
    unittest.main()
