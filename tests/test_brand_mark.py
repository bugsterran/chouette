"""Brand mark in web/index.html: title, favicon data URI and the header svg; the FAV_DOT unread variant keeps its anchor."""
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

    def test_title_starts_with_sidereus(self):
        m = re.search(r"<title>([^<]*)</title>", self.html)
        self.assertTrue(m and m.group(1).startswith("Sidereus"), m and m.group(1))

    def test_favicon_ends_with_svg_close(self):
        self.assertTrue(self.fav.startswith("data:image/svg+xml,"))
        self.assertTrue(self.fav.endswith("%3C/svg%3E"))

    def test_header_mark_is_status_dot_with_moon_phase(self):
        m = re.search(r"<nav id=rail[^>]*>\s*<div class=rbrand>(<svg class=brandmk[^>]*>)(.*?)</svg><h1>Sidereus</h1>(?:<button class=railtg [^>]*>.*?</button>)?</div>", self.html, re.S)
        self.assertIsNotNone(m)
        tag, body = m.group(1), m.group(2)
        self.assertIn("id=dot", tag)
        self.assertEqual(self.html.count("id=dot"), 1)   # poll() / statusbar read this one element
        self.assertIn("role=img", tag)
        self.assertIn("aria-label=Sidereus", tag)
        self.assertNotIn("aria-hidden", tag)
        self.assertTrue(body.startswith("<title>Sidereus</title>"))
        self.assertEqual(body.count("<title>"), 1)   # 92e-moon.js rewrites this one as the phase tooltip
        for old in ("bmorb", "bmpl", "bmbd", "bmring", "bmol", "bmpk", "bmclip", "bmdk"):
            self.assertNotIn(old, body)   # [R1] no outline ring, lit peak or rough-terminator clip left

    def _mark(self):
        m = re.search(r"<svg class=brandmk id=dot[^>]*>(.*?)</svg><h1>", self.html, re.S)
        self.assertIsNotNone(m)
        return m.group(1)

    def test_photo_moon_defs_and_layers(self):
        # [R1] def ids are page-global: a duplicate would break every url(#...) reference
        body = self._mark()
        for i in ("bmg", "bmtx", "bmbl", "bmmb", "bmdc", "bmmk"):
            self.assertEqual(self.html.count("id=%s " % i) + self.html.count("id=%s>" % i), 1, i)
        self.assertEqual(self.html.count("id=dot"), 1)
        # [R1] fixed turbulence seed: the texture is identical on every load
        self.assertRegex(body, r'<feTurbulence [^>]*seed="7"')
        # [R1] the lit part is the mask shape, white and softened (soft terminator)
        mk = re.search(r"<mask id=bmmk [^>]*>(.*?)</mask>", body)
        self.assertIsNotNone(mk)
        self.assertRegex(mk.group(1), r'<path class=bmlit fill="#fff" filter="url\(#bmmb\)"')
        self.assertEqual(len(re.findall(r"class=bmlit ", body)), 1)
        # [R1] maria, texture and Tycho live inside the masked lit group, which sits inside the disc clip
        clip = re.search(r'<g clip-path="url\(#bmdc\)">(.*)</g>', body)
        self.assertIsNotNone(clip)
        lit = clip.group(1)[clip.group(1).index('<g class=bmlitg mask="url(#bmmk)">'):]
        for part in ("<g class=bmmar ", "<circle class=bmty ", "<g class=bmrays ", 'filter="url(#bmtx)"', 'fill="url(#bmg)"'):
            self.assertIn(part, lit)
        # [R2] earthshine maria sit on the night side, outside the lit mask
        self.assertIn('<circle class=bmnt ', clip.group(1).split("<g class=bmlitg")[0])
        self.assertIn('<g class=bmesm filter="url(#bmbl)">', clip.group(1).split("<g class=bmlitg")[0])

    def test_offline_dot_clear_of_disc(self):
        # [R3] the red dot is outside the disc clip, clear of the disc and inside the cropped viewBox 2 2 28 28
        body = self._mark()
        m = re.search(r'</g></g><circle class=bmerr cx="([\d.]+)" cy="([\d.]+)" r="([\d.]+)"/>$', body)
        self.assertIsNotNone(m)
        cx, cy, r = (float(v) for v in m.groups())
        self.assertGreaterEqual(((cx - 16) ** 2 + (cy - 16) ** 2) ** .5 - 12 - r, 0.5)
        self.assertTrue(2 <= cx - r and cx + r <= 30 and 2 <= cy - r and cy + r <= 30, (cx, cy, r))

    def test_off_rules_and_no_orbit_left(self):
        css = _read("web/css/93-header-toolbar.css")
        # [R3] offline: lit part dimmed, red dot shown (hidden otherwise)
        self.assertRegex(css, r"\.brandmk\.off \.bmlitg\{opacity:\.4\}")
        self.assertRegex(css, r"\.brandmk \.bmerr\{display:none;fill:var\(--nx-err")
        self.assertRegex(css, r"\.brandmk\.off \.bmerr\{display:inline\}")
        # [R2] earthshine night disc; its maria are hidden on any other day
        self.assertRegex(css, r"\.brandmk\.es \.bmnt\{fill:var\(--bm-es\)\}")
        self.assertRegex(css, r"\.brandmk:not\(\.es\) \.bmesm\{display:none\}")
        self.assertRegex(css, r"html\[data-theme=light\] \.brandmk\{--bm-night:")
        # [R4] light theme sets variables only: a themed .bm* rule would outrank the .off rules
        self.assertNotRegex(css, r"html\[data-theme=light\] \.brandmk \.bm")
        # [R1] the mask shape must stay white: no rule may colour .bmlit
        self.assertNotRegex(re.sub(r"/\*.*?\*/", "", css, flags=re.S), r"\.bmlit[^{]*\{[^}]*fill")
        for old in ("bmol", "bmpk", "bmdk", "--bm-lit"):
            self.assertNotIn(old, css)
        for old in ("bmorb", "bmorbit", "bmpl", "bmring", "prefers-reduced-motion:reduce){.brandmk"):
            self.assertNotIn(old, css)
        self.assertNotIn("Jupiter", _read("web/index.html"))
        self.assertNotIn("Galilean", _read("web/index.html"))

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

    def test_icons_are_the_same_waxing_crescent(self):
        # a static half moon read as flat at icon size; favicon, icon.svg and make_icons.py share one crescent
        svg = _read("web/icon.svg")
        gen = _read("scripts/make_icons.py")
        mask = "d='M16,4A12 12 0 0 1 16,28A7 12 0 0 0 16,4Z'"
        self.assertIn(mask, self.fav)
        self.assertIn(mask, svg)
        self.assertIn("TERM_RX = 7.0", gen)
        self.assertIn("fill-opacity='.35' fill='%233a4253'", self.fav)
        self.assertIn("fill-opacity='.35' fill='#3a4253'", svg)
        self.assertIn("NIGHT_A = .35", gen)

    def test_fav_dot_anchor_found_once_at_end(self):
        js = _read("web/js/15-alarms.js")
        m = re.search(r'FAV_PLAIN\.replace\("([^"]+)"', js)
        self.assertIsNotNone(m)
        anchor = m.group(1)
        # String.replace hits the first occurrence; it must be the closing tag so the dot is drawn on top
        self.assertEqual(self.fav.find(anchor), len(self.fav) - len(anchor))
        self.assertIn("viewBox='0 0 32 32'", self.fav)
        self.assertEqual(self.fav.count("%3C/svg%3E"), 1)
        self.assertIn("%3Cpath d=", self.fav)   # lit half (mask path) and maria
        self.assertIn("seed='7'", self.fav)     # fixed turbulence seed, same texture as the rail mark
        # the badge must not touch the moon disc or anything on it
        b = re.search(r"cx='([\d.]+)' cy='([\d.]+)' r='([\d.]+)'", js[m.end():])
        bx, by, br = (float(v) for v in b.groups())
        self.assertLessEqual(bx + br, 32.01)
        self.assertGreaterEqual(by - br, -0.01)
        for cx, cy, r in re.findall(r"%3Ccircle cx='([\d.]+)' cy='([\d.]+)' r='([\d.]+)'", self.fav):
            gap = ((bx - float(cx)) ** 2 + (by - float(cy)) ** 2) ** .5 - br - float(r)
            self.assertGreater(gap, 0.3, (cx, cy, r))


if __name__ == "__main__":
    unittest.main()
