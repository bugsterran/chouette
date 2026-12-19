"""R4/R5 de-template (slice s3): pipeline progress is one solid colour with no flowing gradient, breathing halo, flash or neon
glow (43-pipeline.css); Harness KPI tiles and gate/incident/person rows (41b-harness.css) and the header run (#todo .td, #sesb)
carry no left/top stripe >=2px, no inset side shadow and no pill box. Reads the shipped CSS only."""
import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def css(name):
    with open(os.path.join(ROOT, "web", "css", name), encoding="utf-8") as f:
        return re.sub(r"/\*.*?\*/", "", f.read(), flags=re.S)


def rules(src):
    """[(selector, body)] for every innermost rule (inside @media too)."""
    return [(s.strip(), b) for s, b in re.findall(r"([^{}]+)\{([^{}]*)\}", src)]


STRIPE = re.compile(r"border-(left|top)(-width)?:\s*([2-9]|\d{2,})(\.\d+)?px|inset\s+[2-9]px\s+0\s+0")


class Pipeline(unittest.TestCase):
    def test_r4_no_rainbow_or_glow_animation(self):
        for f in os.listdir(os.path.join(ROOT, "web", "css")):
            if f.endswith(".css"):
                for k in ("plgrad", "plbreath", "plflash"):
                    self.assertNotIn(k, css(f), f)

    def test_r4_progress_solid(self):
        rs = rules(css("43-pipeline.css"))
        prog = [(s, b) for s, b in rs if ".plprog" in s]
        self.assertTrue(prog)
        for s, b in prog:
            self.assertNotIn("gradient", b, s)
            self.assertNotIn("animation", b, s)
            self.assertNotIn("::before", s)   # the flowing layer is gone
        bar = dict(prog)
        self.assertIn("background:var(--nx-info)", bar["html[data-ui=next] .plw .plprog>i"])
        self.assertIn("var(--stat-ok", bar["html[data-ui=next] .plw .plrunst.fin .plprog>i"])
        with open(os.path.join(ROOT, "web", "js", "48b-pipeline-run.js"), encoding="utf-8") as f:
            js = f.read()
        self.assertIn("'{n}/{m} done'", js)   # the number stays in the run line next to the bar

    def test_r4_no_running_glow(self):
        for s, b in rules(css("43-pipeline.css")):
            if "pl-run" in s:
                self.assertNotIn("box-shadow", b, s)
                self.assertNotRegex(s, r"pl-run::before", s)


class Harness(unittest.TestCase):
    ROW = re.compile(r"\.(hnrun|hninc|hnperson|hnquiet|hnrepn|hnrept|hntrs)(?![\w-])")

    def test_r5_rows_and_tiles_have_no_stripes(self):
        hits = [(s, b) for s, b in rules(css("41b-harness.css")) if self.ROW.search(s)]
        self.assertTrue(hits)
        for s, b in hits:
            self.assertIsNone(STRIPE.search(b), s)
            self.assertNotIn("border-radius:", b.replace("border-radius:0", ""), s)   # no pill or card corners
            self.assertNotRegex(b, r"box-shadow:\s*0 0 0 [1-9]", s)   # no halo

    def test_r4_rows_are_hairlines(self):
        b = dict(rules(css("41b-harness.css")))["html[data-ui=next] .hnrun"]
        self.assertIn("border:0", b)
        self.assertIn("border-bottom:1px solid var(--stat-rule", b)


class Header(unittest.TestCase):
    def test_r5_header_run_has_no_stripes_or_box(self):
        for f in ("50-layout-feed.css", "93-header-toolbar.css", "92-sessions-drawer.css", "82-review.css"):
            for s, b in rules(css(f)):
                if re.search(r"\.td(?![\w-])|\.sesb[naf]?(?![\w-])", s):
                    self.assertIsNone(STRIPE.search(b), (f, s))
                    if re.search(r"\.td(?![\w-])|\.sesb (b|\.sesb[naf])", s):
                        self.assertNotIn("background", b, (f, s))

    def test_r5_blocked_drawer_row_has_no_inset_bar(self):
        # R5: a blocked row (.sxw:has(.sl.sblk)) shows its state by glyph + word, never an inset side bar
        for s, b in rules(css("50-layout-feed.css")):
            if ".sxw" in s:
                self.assertIsNone(STRIPE.search(b), s)
                self.assertNotRegex(b, r"inset\s+[1-9]", s)


if __name__ == "__main__":
    unittest.main()
