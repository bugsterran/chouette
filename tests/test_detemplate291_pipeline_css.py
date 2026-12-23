"""#291 de-template slice s1: the pipeline editor rules carry no coloured left stripe (R1); bands keep their tint and
colour the leading icon, the pf-* chip keeps its tint (R2); 1px grey structural lines stay (R3). Reads the shipped CSS only."""
import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PL, VISIT = "43-pipeline.css", "43b-pipeline-visit.css"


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


PSEUDO = re.compile(r"::?(?:before|after)")


def bar(sel, body):
    """A left stripe drawn as a pseudo-element: pinned to left/top/bottom 0, 2-8px wide."""
    if not PSEUDO.search(sel):
        return []
    d = {k.strip(): v.strip() for k, _, v in (x.partition(":") for x in body.split(";"))}
    w = re.fullmatch(r"([\d.]+)px", d.get("width", ""))
    flush = all(d.get(k) in ("0", "0px") for k in ("left", "top", "bottom"))
    return [sel] if flush and w and 2 <= float(w.group(1)) <= 8 else []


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


# R1: the rules this slice de-stripes.
SLICE = (
    (PL, ".plnag"), (PL, ".plnag.plnagrn"), (PL, ".plov"), (PL, ".plmband"), (PL, ".plsugb.pldraftb"),
    (PL, "html[data-ui=next] .plw .plci[class*=pf-]"), (PL, ".plwov>.plov"), (VISIT, ".plvs"),
)


class R1NoLeftStripe(unittest.TestCase):
    def test_detector(self):
        # R1: planted positives must be caught, structural lines must not.
        self.assertTrue(stripes("border:1px solid #000;border-left:3px solid var(--nx-active)"))
        self.assertTrue(stripes("border-left:2px solid transparent"))
        self.assertTrue(stripes("box-shadow:inset 3px 0 0 var(--nx-warn)"))
        self.assertFalse(stripes("border:2px solid red;border-left:2px solid red"))
        self.assertFalse(stripes("border-left:1px solid var(--nx-rule)"))
        self.assertFalse(stripes("box-shadow:inset 0 -2px 0 var(--nx-info)"))
        self.assertTrue(bar(".x::before", "content:'';position:absolute;left:0;top:0;bottom:0;width:5px;background:red"))
        self.assertFalse(bar(".x::before", "content:'';position:absolute;left:0;right:0;top:50%;height:18px"))
        self.assertFalse(bar(".x", "left:0;top:0;bottom:0;width:5px"))

    def test_slice_rules_have_no_stripe(self):
        for f, sel in SLICE:
            self.assertEqual(stripes(rule(f, sel)), [], "R1: stripe in %s %s" % (f, sel))

    def test_no_stripe_anywhere_in_pipeline_files(self):
        for f in (PL, VISIT):
            for s, b in rules(css(f)):
                self.assertEqual(stripes(b) + bar(s, b), [], "R1: stripe in %s %s" % (f, s))

    def test_stage_node_shows_its_family_by_border_and_tint(self):
        b = rule(PL, "html[data-ui=next] .plw .plnd:where([class*=pf-])")
        self.assertIn("var(--pf) 17%", b)
        self.assertIn("var(--pf) 65%", b)

    def test_bands_have_no_inset_shadow(self):
        for sel in (".plmband", ".plsugb.pldraftb"):
            self.assertNotIn("box-shadow", rule(PL, sel), "R1: %s" % sel)

    def test_run_group_keeps_its_tint(self):
        self.assertIn("var(--nx-info,#5899f3) 7%", rule(PL, ".plnag.plnagrn"))


class R2MeaningKept(unittest.TestCase):
    def test_bands_keep_tint(self):
        self.assertIn("var(--nx-info,#5899f3) 14%", rule(PL, ".plmband"))
        self.assertIn("var(--nx-warn) 14%", rule(PL, ".plsugb.pldraftb"))

    def test_band_icon_colours_scoped_to_next_ui(self):
        info = "html[data-ui=next] .plmband>span[aria-hidden]"
        warn = "html[data-ui=next] .plmband.pldraftb>span[aria-hidden]"
        self.assertIn("color:var(--nx-info)", rule(PL, info), "R2: edit band icon")
        self.assertIn("color:var(--nx-warn)", rule(PL, warn), "R2: draft band icon")
        sels = [s for s, _ in rules(css(PL))]
        self.assertLess(sels.index(info), sels.index(warn), "R2: draft icon rule comes after the edit band rule")

    def test_band_markup_has_the_icon_span(self):
        # R2: the colour rules target the aria-hidden glyph; the draft band also carries .plmband.
        for js, mark in (("48k-pipeline-mode.js", "'<div class=plmband><span aria-hidden=true>"),
                         ("48e-pipeline-new.js", "'<div class=\"plsugb plmband pldraftb\"><span aria-hidden=true>")):
            with open(os.path.join(ROOT, "web", "js", js), encoding="utf-8") as fh:
                self.assertIn(mark, fh.read(), js)

    def test_pf_chip_keeps_tint_without_dot(self):
        b = rule(PL, "html[data-ui=next] .plw .plci[class*=pf-]")
        self.assertIn("var(--pf) 45%", b)
        self.assertIn("var(--pf) 8%", b)
        for s, _ in rules(css(PL)):
            if "plci[class*=pf-]" in s:
                self.assertNotIn("::before", s, "R2: no extra dot on the pf chip")

    def test_overview_boxes_keep_1px_rule(self):
        self.assertIn("border:1px solid var(--nx-rule", rule(PL, ".plov"))
        self.assertIn("border:1px solid var(--nx-rule", rule(VISIT, ".plvs"))


class R3StructuralLines(unittest.TestCase):
    def test_grey_1px_lines_stay(self):
        self.assertIn("border-left:1px solid var(--nx-rule", rule(PL, ".wfgrp"))
        self.assertIn("border-left:1px solid var(--nx-rule", rule(PL, ".hidnote.wfnote"))


class R1ScreenCheck(unittest.TestCase):
    def test_r5_selectors_listed(self):
        with open(os.path.join(ROOT, "scripts", "screen_check.mjs"), encoding="utf-8") as fh:
            m = re.search(r"const R5_SEL = '([^']*)'", fh.read())
        self.assertIsNotNone(m)
        have = m.group(1).split(", ")
        for sel in (".bdc", ".brr.on", ".brdf.on", ".brwt.on", ".plmband", ".plov", ".plvs", ".plci", ".plnag",
                    ".dcm.on", ".rvnc", ".fhr"):
            self.assertIn(sel, have, "R1: screen_check R5_SEL lacks %s" % sel)


if __name__ == "__main__":
    unittest.main()
