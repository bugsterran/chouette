"""«Screen style» stylesheet (web/css/97-look-bbs.css): shapes only. Every rule is scoped to data-look=bbs, no colour literal,
one font size that --fs cannot scale, and every text/background pair it creates keeps 4.5:1 in the four tones."""
import os
import re
import unittest

from tests._load import ROOT
from tests.test_status_tokens_css import _ratio, _read, _vars

P = "html[data-ui=next][data-ui][data-look=bbs]"
NAMED = ("black white red green blue yellow orange purple pink brown gray grey cyan magenta navy teal lime olive maroon silver aqua fuchsia gold "
         "crimson tomato coral salmon khaki indigo violet beige ivory canvas canvastext").split()


def css():
    return re.sub(r"/\*.*?\*/", "", _read("97-look-bbs.css"), flags=re.S)


def rules():
    """(selector, body) of every rule, @media opened, @font-face left out."""
    s = re.sub(r"@font-face\{[^}]*\}", "", css())
    s = re.sub(r"@media[^{]*\{((?:[^{}]*\{[^}]*\})*)\s*\}", r"\1", s)
    out = [(a.strip(), b) for a, b in re.findall(r"([^{}]+)\{([^{}]*)\}", s)]
    assert len(out) > 40, "parser found too few rules"
    return out


def split(sel):
    """Top-level selector list (commas inside :is()/:not() do not split)."""
    out, depth, cur = [], 0, ""
    for ch in sel:
        depth += (ch == "(") - (ch == ")")
        if ch == "," and not depth:
            out.append(cur.strip())
            cur = ""
        else:
            cur += ch
    return out + [cur.strip()]


class LookCss(unittest.TestCase):
    def body(self, sel):
        got = [b for s, b in rules() if sel in split(s)]
        self.assertTrue(got, sel)
        return ";".join(got)

    def test_no_colour_literal(self):
        for sel, b in rules():
            v = re.sub(r"var\([^()]*(?:\([^()]*\))?[^()]*\)|'[^']*'", "", b)
            self.assertIsNone(re.search(r"#[0-9a-fA-F]{3,8}\b|\b(?:rgba?|hsla?|hwb|lab|lch|oklab|oklch|color|color-mix)\(", v), sel)
            words = set(re.findall(r"(?<![\w-])[a-z]+(?![\w(-])", " ".join(x.split(":", 1)[1] for x in v.split(";") if ":" in x)))
            self.assertFalse(words & set(NAMED), sel)
            self.assertNotRegex(b, r"var\(--[\w-]+,\s*(?:#|rgb|hsl)", sel)   # no literal as a fallback either

    def test_vars_exist(self):
        known = set()
        for f in ("90-main-ui.css", "02-status.css"):
            known |= set(re.findall(r"(--[\w-]+):", _read(f)))
        used = set(re.findall(r"var\((--(?:nx|stat)-[\w-]+)", css()))
        self.assertGreater(len(used), 5)
        self.assertEqual(used - known, set())

    def test_shapes(self):
        self.assertIn("border:3px double var(--stat-need)", self.body(P + " .ovw :is(.ovc.ovc-need,.ovc.ovc-need.ovc-act)"))
        on = self.body(P + " #rail .mvb.on")
        self.assertIn("background:var(--nx-t1)", on)
        self.assertIn("color:var(--nx-bg)", on)
        self.assertIn("overflow:visible", self.body(P + " .ovw .ovc"))   # the head label sits on the border
        # ⚠A plain px or var() size would be rewritten with --fs (00-core fsSize)
        self.assertEqual(set(re.findall(r"font-size:([^;}]+)", css())), {"calc(16px)"})
        self.assertNotRegex(css(), r"[;{]font:")

    def tones(self):
        main, light, stat = _read("90-main-ui.css"), _read("91-light.css"), _read("02-status.css")
        base, h = "html[data-ui=next]", "html[data-ui=next][data-theme=light]"
        dark = {**_vars(main, base), **_vars(stat, base)}
        tones = {"black": dark}
        for t in ("grey", "blue"):
            tones[t] = {**dark, **_vars(main, base + "[data-tone=%s]" % t), **_vars(stat, base + "[data-tone=%s]" % t)}
        tones["white"] = {**dark, **_vars(light, h), **_vars(stat, h)}
        return tones

    def test_new_pairs_contrast(self):
        for t, v in self.tones().items():
            for k in ("--nx-t1", "--nx-t2", "--nx-t3", "--stat-need", "--stat-ok", "--stat-fail", "--stat-idle"):
                self.assertGreaterEqual(_ratio(v[k], v["--nx-bg"]), 4.5, (t, k))

    def test_confirm_button_keeps_its_fill(self):
        # R3: 05-controls sets white text on the primary button, so the rule that strips [label] buttons must give its fill back
        order = [s for s, _ in rules()]
        strip, fill = P + " .ovw :is(.ovdf,.tmgo,.fdr .wkrgb)", P + " .ovw .fdr .wkrgb.archok:where(:not([disabled]))"
        self.assertIn("background:none", self.body(strip))
        self.assertIn("background:var(--nx-info-bg)", self.body(fill))
        self.assertLess(order.index(strip), order.index(fill))
        self.assertRegex(_read("05-controls.css"), r"\.wkrgb\.archok:not\(\[disabled\]\)\{[^}]*color:#fff")   # the text colour the fill is for
        ring = self.body(P + " #feed :is(.ovtb,.ovdf,.tmgo,.fdr .wkrgb):focus-visible")   # ⚠#feed: 05-controls draws a white inset ring at id level
        self.assertIn("outline:2px solid var(--nx-info);outline-offset:1px", ring)
        self.assertIn("outline-color:var(--nx-bg)", self.body(P + " #rail .mvb.on:focus-visible"))
        self.assertTrue([s for s in order if s.endswith(".fdr .wkrgb):where(:not([disabled])):hover")])   # a disabled one does not react
        for t, v in self.tones().items():
            self.assertGreaterEqual(_ratio("#ffffff", v["--nx-info-bg"]), 4.5, t)
            self.assertGreaterEqual(_ratio(v["--nx-info"], v["--nx-bg"]), 3, t)

    def test_tab_badge_shows_its_level(self):
        # R2: border and fill carried the level (--ovbc, 63-overview); without them the text does, on --nx-bg also in the selected tab
        b = self.body(P + " .ovw .ovbg")
        self.assertIn("color:var(--ovbc)", b)
        self.assertIn("background:var(--nx-bg)", b)
        self.assertNotIn("color:", self.body(P + " .ovw .ovtb.on .ovbg"))
        src = _read("63-overview.css")
        for lvl in ("pipe", "warn", "high", "critical", "medium"):
            self.assertRegex(src, r"\.ovbg-%s(?:,[^{}]*)?\{--ovbc:" % lvl)
        rgb = lambda h: [int(h[i:i + 2], 16) for i in (1, 3, 5)]
        for t, v in self.tones().items():
            mid = "#" + "".join("%02x" % round((a + c) / 2) for a, c in zip(rgb(v["--nx-warn"]), rgb(v["--nx-t3"])))   # medium
            for c in (v["--nx-t3"], v["--nx-info"], v["--nx-warn"], v["--nx-err"], mid):
                self.assertGreaterEqual(_ratio(c, v["--nx-bg"]), 4.5, (t, c))

    def test_svg_icons_keep_their_corners(self):
        sel = [s for s, b in rules() if "rx:0" in b]
        self.assertEqual(len(sel), 1)
        for box in ("0 0 16 16", "0 0 24 24"):   # R3: UI icons and CLI logos (55 AILG, the class sits on the <i>, not on the svg)
            self.assertIn("[viewBox='%s']" % box, sel[0])

    def test_every_rule_scoped(self):
        for sel, _ in rules():
            for one in split(sel):
                self.assertTrue(one.startswith(P), one)

    def test_loads_last(self):
        names = sorted(n for n in os.listdir(os.path.join(ROOT, "web", "css")) if n.endswith(".css"))
        self.assertEqual(names[-1], "97-look-bbs.css")   # it wins ties with the rules it reshapes


if __name__ == "__main__":
    unittest.main()
