"""Brand mark in web/index.html (the Chouette owl): title, favicon data URI and the header svg; icon.svg uses the same owl;
the FAV_DOT unread variant keeps its anchor."""
import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
        return f.read()


class BrandMark(unittest.TestCase):
    def setUp(self):
        self.html = _read("web/index.html")
        m = re.search(r'<link rel=icon id=fav href="([^"]+)">', self.html)
        self.assertIsNotNone(m)
        self.fav = m.group(1)

    def test_title_starts_with_chouette(self):
        m = re.search(r"<title>([^<]*)</title>", self.html)
        self.assertTrue(m and m.group(1).startswith("Chouette — "), m and m.group(1))
        self.assertNotIn("Sidereus", self.html)

    def _mark(self):
        m = re.search(r"<nav id=rail[^>]*>\s*<div class=rbrand>(<svg class=brandmk[^>]*>)(.*?)</svg><h1>Chouette</h1>(?:<button class=railtg [^>]*>.*?</button>)?</div>", self.html, re.S)
        self.assertIsNotNone(m)
        return m.group(1), m.group(2)

    def test_header_mark_is_owl_and_status_dot(self):
        tag, body = self._mark()
        self.assertIn("id=dot", tag)
        self.assertEqual(self.html.count("id=dot"), 1)   # poll() / statusbar read this one element
        self.assertIn("role=img", tag)
        self.assertIn("aria-label=Chouette", tag)
        self.assertNotIn("aria-hidden", tag)
        self.assertTrue(body.startswith("<title>Chouette</title>"))
        self.assertEqual(body.count("<title>"), 1)
        # no tile: the owl stands alone (a soft outline keeps it visible on light backgrounds)
        self.assertNotIn("<rect", body)
        for part in ("<g class=bmowl ", "<g class=bmeye>", "<path class=bmshut "):
            self.assertEqual(body.count(part), 1, part)
        # no moon left: the phase script and its layers are gone
        for old in ("bmlit", "bmmar", "bmesm", "bmnt", "feTurbulence", "bmmk"):
            self.assertNotIn(old, body)
        self.assertFalse(os.path.exists(os.path.join(ROOT, "web/js/92e-moon.js")))

    def test_offline_dot_on_the_tile_corner(self):
        # offline red dot = last child, on top of the owl, inside the 32-unit viewBox
        _, body = self._mark()
        m = re.search(r'</g><circle class=bmerr cx="([\d.]+)" cy="([\d.]+)" r="([\d.]+)" stroke="#fff"[^>]*/>$', body)
        self.assertIsNotNone(m)
        cx, cy, r = (float(v) for v in m.groups())
        self.assertTrue(0 <= cx - r and cx + r <= 32 and 0 <= cy - r and cy + r <= 32, (cx, cy, r))

    def test_off_rules_close_the_eyes(self):
        css = _read("web/css/93-header-toolbar.css")
        self.assertIn(".brandmk .bmshut{display:none}", css)
        self.assertIn(".brandmk.off .bmshut{display:inline}", css)
        self.assertIn(".brandmk.off .bmeye{display:none}", css)
        self.assertRegex(css, r"\.brandmk \.bmerr\{display:none;fill:var\(--nx-err")
        self.assertIn(".brandmk.off .bmerr{display:inline}", css)
        for old in ("--bm-night", ".bmlitg", ".bmesm", ".bmmar"):
            self.assertNotIn(old, css)

    def test_idle_animation_css_only_and_still_when_asleep(self):
        css = _read("web/css/93-header-toolbar.css")
        _, body = self._mark()
        self.assertEqual(body.count("<path class=bmwr "), 1)   # the waving wing is its own element
        for k in ("bmblink", "bmtilt", "bmwave", "bmwave1"):
            self.assertIn("@keyframes %s{" % k, css)
        # .bmowl has an svg transform attribute: a CSS animation on it would drop the scale
        self.assertNotRegex(css, r"\.bmowl\{[^}]*animation")
        self.assertIn(".brandmk.off,.brandmk.off .bmeye,.brandmk.off .bmwr{animation:none}", css)
        self.assertIn("@media (prefers-reduced-motion:reduce){.brandmk,.brandmk .bmeye,.brandmk .bmwr{animation:none}}", css)

    def test_wordmark_clipped_while_collapsed_visible_when_open(self):
        css = _read("web/css/93b-rail.css")
        self.assertEqual(self.html.count("<h1>"), 1)
        # collapsed: clipped (not display:none, so screen readers keep the name)
        m = re.search(r"#rail:not\(\.open\) :is\(([^)]*)\)\{([^}]*)\}", css)
        self.assertIsNotNone(m)
        self.assertIn(".rbrand > h1", m.group(1))
        self.assertIn("clip-path:inset(50%)", m.group(2))
        self.assertIn("position:absolute", m.group(2))
        # open: no rule clips or hides the wordmark
        base = re.search(r"#rail \.rbrand > h1\{([^}]*)\}", css)
        self.assertIsNotNone(base)
        self.assertNotIn("clip", base.group(1))
        self.assertNotRegex(css, r"#rail\.open[^{]*h1\{[^}]*(clip|display:none)")
        self.assertNotRegex(css, r"h1\{display:none")
        self.assertNotIn("hf4", _read("web/css/93-header-toolbar.css"))

    def test_icons_are_the_same_owl(self):
        # favicon, icon.svg (manifest PNGs are rendered from it) and the rail mark draw one owl
        svg = _read("web/icon.svg")
        _, body = self._mark()
        body_d = "M6.8,19C6.8,13.2 10.8,10.2 16,10.2C21.2,10.2 25.2,13.2 25.2,19C25.2,24.6 21.4,27.4 16,27.4C10.6,27.4 6.8,24.6 6.8,19Z"
        beret = 'transform="rotate(-12 13.4 10.4)" fill="#3f6fd8"'
        for s in (svg, body):
            self.assertIn(body_d, s)
            self.assertIn(beret, s)
        self.assertIn(body_d.replace(" ", "%20") if "%20" in self.fav else body_d, self.fav)
        self.assertIn("fill='%233f6fd8'", self.fav)
        self.assertIn("icon.svg", _read("scripts/make_icons.mjs"))

    def test_fav_dot_anchor_found_once_at_end(self):
        js = _read("web/js/15-alarms.js")
        m = re.search(r'FAV_PLAIN\.replace\("([^"]+)"', js)
        self.assertIsNotNone(m)
        anchor = m.group(1)
        # String.replace hits the first occurrence; it must be the closing tag so the dot is drawn on top
        self.assertEqual(self.fav.find(anchor), len(self.fav) - len(anchor))
        self.assertIn("viewBox='0 0 32 32'", self.fav)
        self.assertEqual(self.fav.count("%3C/svg%3E"), 1)
        # the badge stays inside the icon and carries a white ring (it sits on the pink tile corner)
        b = re.search(r"cx='([\d.]+)' cy='([\d.]+)' r='([\d.]+)' fill='%23e0725f' stroke='%23fff'", js[m.end():])
        self.assertIsNotNone(b)
        bx, by, br = (float(v) for v in b.groups())
        self.assertLessEqual(bx + br, 32.01)
        self.assertGreaterEqual(by - br, -0.01)


if __name__ == "__main__":
    unittest.main()
