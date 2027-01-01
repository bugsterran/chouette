"""«Changes» layer, file row under the pointer: the +/- counts read at 4.5:1 on the hover fill in every tone, and a picked row keeps its own pair.
Colours come from the sheets, so a changed fill, variable or percentage is measured again."""
import os
import re
import unittest

from tests._load import ROOT
from tests import test_look_css as look   # ⚠the module: an imported TestCase would run here again
from tests.test_light_contrast_css import mix
from tests.test_status_tokens_css import _ratio

with open(os.path.join(ROOT, "web", "css", "63b-overview-changes.css"), encoding="utf-8") as _f:
    CSS = re.sub(r"/\*.*?\*/", "", _f.read(), flags=re.S)


def pair(state, cls):
    """(offset, colour variable, percent mixed into --nx-t1) of the one rule for this row state and count."""
    got = [(m.start(), m[1], int(m[2])) for m in re.finditer(
        r"(?m)^html\[data-ui\] \.ovcpi" + re.escape(state) + r" \." + cls + r"\{color:color-mix\(in srgb,var\((--nx-\w+),#\w+\) (\d+)%,var\(--nx-t1,#\w+\)\)\}", CSS)]
    if len(got) != 1:
        raise AssertionError("%d rules for .ovcpi%s .%s" % (len(got), state, cls))
    return got[0]


class HoverCounts(unittest.TestCase):
    def test_counts_read_on_the_hover_fill(self):
        self.assertIn("html[data-ui] .ovcpi:hover{background:var(--nx-hover,", CSS)
        tones = look.LookCss("tones").tones()
        self.assertEqual(len(tones), 4)
        for cls in ("ovcpa", "ovcpd"):
            _, var, pct = pair(":hover", cls)
            for t, v in tones.items():
                self.assertGreaterEqual(_ratio(mix(v[var], v["--nx-t1"], pct), v["--nx-hover"]), 4.5, (cls, t))

    def test_a_picked_row_keeps_its_pair_under_the_pointer(self):
        for cls in ("ovcpa", "ovcpd"):   # same weight: the later rule wins
            self.assertLess(pair(":hover", cls)[0], pair(".on", cls)[0], cls)


if __name__ == "__main__":
    unittest.main()
