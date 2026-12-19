"""R5 Overview cards (63-overview.css) and the shared tokens (02-status.css): no left stripe >= 2px, no inset left shadow >= 2px;
the R2 working ring is the same width on all four sides. Reads the shipped CSS only."""
import os
import re
import unittest

from tests._load import ROOT

FILES = ("63-overview.css", "02-status.css")


def _css(name):
    with open(os.path.join(ROOT, "web", "css", name), encoding="utf-8") as f:
        return re.sub(r"/\*.*?\*/", "", f.read(), flags=re.S)


def _px(v):
    m = re.match(r"\s*(\d+(?:\.\d+)?)px", v)
    return float(m.group(1)) if m else 0.0


class DetemplateOvCss(unittest.TestCase):
    def test_r5_no_left_stripe(self):
        for name in FILES:
            for sel, body in re.findall(r"([^{}]+)\{([^{}]*)\}", _css(name)):
                for prop, val in re.findall(r"(border-left(?:-width)?|border-inline-start(?:-width)?)\s*:\s*([^;]+)", body):
                    self.assertLess(_px(val), 2, "%s %s{%s:%s}" % (name, sel.strip(), prop, val))
                # a 4-value border-width whose left (4th) part is >= 2px is a stripe too
                for val in re.findall(r"border-width\s*:\s*([^;]+)", body):
                    parts = val.split()
                    if len(parts) == 4:
                        self.assertLess(_px(parts[3]), 2, "%s %s" % (name, sel.strip()))

    def test_r5_no_inset_left_shadow(self):
        for name in FILES:
            for sel, body in re.findall(r"([^{}]+)\{([^{}]*)\}", _css(name)):
                for val in re.findall(r"box-shadow\s*:\s*([^;]+)", body):
                    for m in re.finditer(r"inset\s+(-?\d+(?:\.\d+)?)px\s+0(?:px)?\s+0", val):
                        self.assertLess(abs(float(m.group(1))), 2, "%s %s{box-shadow:%s}" % (name, sel.strip(), val))

    def test_r5_cards_kept_without_state_bars(self):
        # R1: the card box and its shared height stay; only the state bars and the dot pulse are gone.
        css = _css("63-overview.css")
        self.assertIn("--ovch:var(--ovfit,", css)
        for dead in (".ovc.ovc-work{", "ovstpulse"):
            self.assertNotIn(dead, css, dead)
        # R2: a needs-you card may style its box only with the border shorthand (red on all four sides), never one side.
        need = re.findall(r"\.ovc\.ovc-need\{([^{}]*)\}", css)
        self.assertEqual(len(need), 1)
        self.assertRegex(need[0], r"^border:1\.5px solid var\(--stat-need\)$")

    def test_r2_ring_four_equal_sides(self):
        # R2: every rule that styles the working card's own box sets the border shorthand (all four sides), never one side.
        css = _css("63-overview.css")
        rules = [(sel, body) for sel, body in re.findall(r"([^{}]+)\{([^{}]*)\}", css) if sel.strip().endswith("ovc-act")]
        self.assertGreaterEqual(len(rules), 3)                                   # ring · needs-you red · reduced-motion static
        for sel, body in rules:
            self.assertNotRegex(body, r"border-(left|right|top|bottom|inline|block)", sel)
            self.assertRegex(body, r"border:1\.5px solid ", sel)

    def test_r5_pipeline_run_group_is_a_tone(self):
        # 43 .plnag.plnagrn: the open run's subagent group is a faint tone, not a coloured left border.
        with open(os.path.join(ROOT, "web", "css", "43-pipeline.css"), encoding="utf-8") as f:
            body = re.search(r"(?m)^\.plnag\.plnagrn\{([^}]*)\}", f.read()).group(1)
        self.assertNotIn("border-left", body)
        self.assertIn("background:", body)

    def test_r5_scan_catches_a_stripe(self):
        # the scan itself: a planted stripe and inset bar are found (guards against a regex that matches nothing)
        planted = ".x{border-left:3px solid red}.y{box-shadow:inset 3px 0 0 red}"
        self.assertTrue(any(_px(v) >= 2 for _, v in re.findall(r"(border-left)\s*:\s*([^;}]+)", planted)))
        self.assertTrue(re.search(r"inset\s+(-?\d+(?:\.\d+)?)px\s+0(?:px)?\s+0", planted))


if __name__ == "__main__":
    unittest.main()
