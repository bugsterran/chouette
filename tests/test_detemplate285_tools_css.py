"""#285 de-template slice s1: Tools · Harness · Settings · Diagnostics · hook notice · room list carry no coloured left stripe
(R1); the state stays a var(--stat-*) coloured word and a selection stays background + weight 600 (R2). Reads the shipped CSS only."""
import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FILES = ("41-tools.css", "41b-harness.css", "41d-mcpconn-hooks.css", "85-palette-settings.css",
         "85c-diag.css", "85d-hookconn.css", "90-main-ui.css")
P = "html[data-ui=next][data-ui] #cfgbox "


def css(name):
    with open(os.path.join(ROOT, "web", "css", name), encoding="utf-8") as f:
        return re.sub(r"/\*.*?\*/", "", f.read(), flags=re.S)


def rules(src):
    """[(selector, body)] for every innermost rule (inside @media too)."""
    return [(re.sub(r"\s+", " ", s).strip(), b) for s, b in re.findall(r"([^{}]+)\{([^{}]*)\}", src)]


def rule(name, sel):
    """Body of the first rule with exactly this selector (a later @media copy is ignored)."""
    hit = [b for s, b in rules(css(name)) if s == sel]
    assert hit, (name, sel)
    return hit[0]


LEFT = re.compile(r"border-left(?:-width)?\s*:\s*([\d.]+)px")
SIDE = re.compile(r"border(?:-width)?\s*:\s*([\d.]+)px")
SHADOW = re.compile(r"box-shadow\s*:([^;]+)")
INSET = re.compile(r"inset\s+(-?[\d.]+)(?:px)?\s+0(?:px)?\s")


def stripes(body):
    out = []
    for m in LEFT.finditer(body):
        n = float(m.group(1))
        side = SIDE.search(body)
        if n >= 2 and not (side and float(side.group(1)) == n):
            out.append(m.group(0))
    for m in SHADOW.finditer(body):
        for v in m.group(1).split(","):
            i = INSET.search(v + " ")
            if i and abs(float(i.group(1))) >= 2:
                out.append(v.strip())
    return out


class R1NoLeftStripe(unittest.TestCase):
    def test_detector(self):
        self.assertTrue(stripes("border:1px solid #000;border-left-width:3px"))
        self.assertTrue(stripes("border-left:2px solid red"))
        self.assertTrue(stripes("box-shadow:inset 3px 0 0 var(--nx-info)"))
        self.assertFalse(stripes("border:2px solid red;border-left:2px solid red"))
        self.assertFalse(stripes("border-left:1px solid var(--nx-rule)"))
        self.assertFalse(stripes("box-shadow:inset 0 0 0 1px #5a3530"))
        self.assertFalse(stripes("box-shadow:inset 0 -2px 0 var(--nx-info)"))   # bottom underline, not a side stripe

    def test_no_stripe_in_slice_files(self):
        for f in FILES:
            for s, b in rules(css(f)):
                self.assertEqual(stripes(b), [], "R1: coloured left stripe in %s %s" % (f, s))

    def test_structural_lines_stay_1px_grey(self):
        # R4: the branch connector is a tree guide, so it stays as a 1px grey rule.
        self.assertIn("border-left:1px solid var(--nx-rule)", rule("41d-mcpconn-hooks.css", "html[data-ui=next] .mcpchb"))

    def test_harness_cards_have_no_kind_border(self):
        for s, b in rules(css("41b-harness.css")):
            if ".hnc" in s and "hne-" in s:
                self.assertNotIn("border-left", b, s)


class R2StateWord(unittest.TestCase):
    STATE = (
        ("41b-harness.css", "html[data-ui=next] .hnvdr.hnvd-bad", "fail"),
        ("41b-harness.css", "html[data-ui=next] .hnvdr.hnvd-check", "warn"),
        ("85-palette-settings.css", P + ".cfgsum b.err", "fail"),
        ("85c-diag.css", P + ".dxl > li.dxw > b", "warn"),
        ("85d-hookconn.css", "html[data-ui=next] .hcr:not(.off) .hcl", "warn"),
    )

    def test_state_is_a_stat_coloured_word(self):
        for f, sel, st in self.STATE:
            b = rule(f, sel)
            self.assertIn("color:var(--stat-%s)" % st, b, "R2: %s %s" % (f, sel))
            self.assertNotRegex(b, r"#[0-9a-fA-F]{3,8}\b", "R2: no hex in %s" % sel)
        self.assertIn("color:var(--stat-warn)", rule("85c-diag.css", P + ".dxmiss"))

    def test_reason_line_has_no_unscoped_hex(self):
        # An unscoped hex rule would get a #nxcss twin of equal specificity that comes later and wins.
        for s, b in rules(css("41b-harness.css")):
            if ".hnvdr" in s and "color" in b:
                self.assertTrue(s.startswith("html[data-ui=next] "), s)
                self.assertNotIn(".hnvdc", s)

    def test_no_stat_w_class_added(self):
        # .stat-w forces nowrap: a long reason or hook label would overflow at 900px, so these are recoloured only.
        for f, sel, _ in self.STATE:
            self.assertNotIn("stat-w", sel)
        for js, mark in (("47b-harness.js", "'<span class=\"hnvdr hnvd-' + v.lvl + '\">'"), ("90f-hookconn.js", "'<span class=hcl>'")):
            with open(os.path.join(ROOT, "web", "js", js), encoding="utf-8") as fh:
                self.assertIn(mark, fh.read(), js)

    def test_tokens_consumed_not_declared(self):
        for f in FILES:
            self.assertNotRegex(css(f), r"--(stat|seg)-[\w-]+\s*:", f)


class R2Selection(unittest.TestCase):
    SEL = (
        ("85-palette-settings.css", P + ".cfgnv.on", P + ".cfgnv.on"),
        ("85-palette-settings.css", P + ".svlvt tr.on td", P + ".svlvt tr.on td"),
        ("90-main-ui.css", "html[data-ui=next] .nxr.nxrm.on", "html[data-ui=next] .nxr.nxrm.on .nxn b"),
    )

    def test_selection_is_background_and_weight(self):
        for f, bg_sel, w_sel in self.SEL:
            self.assertIn("background:", rule(f, bg_sel), "R2: %s" % bg_sel)
            self.assertIn("font-weight:600", rule(f, w_sel), "R2: %s" % w_sel)
            self.assertNotIn("box-shadow", rule(f, bg_sel), "R1: %s" % bg_sel)

    def test_level_row_not_on_solid_fill(self):
        # t1 on the solid --nx-info-bg fill is under 4.5:1 in both themes.
        self.assertNotIn("--nx-info-bg", rule("85-palette-settings.css", P + ".svlvt tr.on td"))


if __name__ == "__main__":
    unittest.main()
