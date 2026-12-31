"""«Screen style» stylesheets (web/css/97*.css, a new one is covered by itself): shapes only. Every rule is scoped to data-look=bbs,
no colour literal, one font size that --fs cannot scale, and every text/background pair it creates keeps 4.5:1 in the four tones."""
import glob
import os
import re
import shutil
import subprocess
import unittest

from tests._load import ROOT
from tests.test_status_tokens_css import _ratio, _read, _vars

P = "html[data-ui=next][data-ui][data-look=bbs]"
SHEETS = sorted(os.path.basename(p) for p in glob.glob(os.path.join(ROOT, "web", "css", "97*.css")))
# The drawings that keep their font. ⚠Pinned: a wider entry would take a whole screen out of the font rule and out of scripts/look_check.mjs.
KEEP = "svg,canvas,.plcv,.tlb,.archfh,.mcpcst,.wkdb,.rgx,.rgy,.wkrx,.wkry,.tlplk"
BTN = ":is(.wkrgb:not(.on,[aria-pressed]),.atpb:not(.on,[aria-pressed]),.wsb)"
NAMED = ("black white red green blue yellow orange purple pink brown gray grey cyan magenta navy teal lime olive maroon silver aqua fuchsia gold "
         "crimson tomato coral salmon khaki indigo violet beige ivory canvas canvastext").split()


def css(*names):
    return "\n".join(re.sub(r"/\*.*?\*/", "", _read(n), flags=re.S) for n in names or SHEETS)


def rules(*names):
    """(selector, body) of every rule, @media opened, @font-face left out."""
    s = re.sub(r"@font-face\{[^}]*\}", "", css(*names))
    s = re.sub(r"@media[^{]*\{((?:[^{}]*\{[^}]*\})*)\s*\}", r"\1", s)
    out = [(a.strip(), b) for a, b in re.findall(r"([^{}]+)\{([^{}]*)\}", s)]
    assert names or len(out) > 40, "parser found too few rules"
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
            self.assertIsNone(re.search(r"#[0-9a-fA-F]{3,8}\b|\b(?:rgba?|hsla?|hwb|lab|lch|oklab|oklch|color)\(", v), sel)   # color-mix() of variables is fine: a literal inside it is still caught here and below
            words = set(re.findall(r"(?<![\w-])[a-z]+(?![\w(-])", " ".join(x.split(":", 1)[1] for x in v.split(";") if ":" in x)))
            self.assertFalse(words & set(NAMED), sel)
            self.assertNotRegex(b, r"var\(--[\w-]+,\s*(?:#|rgb|hsl)", sel)   # no literal as a fallback either

    def test_vars_exist(self):
        known = set(re.findall(r"(--lk-[\w-]+):", css()))
        for f in os.listdir(os.path.join(ROOT, "web", "css")):
            if f.endswith(".css") and f not in SHEETS:
                known |= set(re.findall(r"(--[\w-]+):", _read(f)))
        used = set(re.findall(r"var\((--(?:nx|stat|pop|seg|lk|tl)-[\w-]+)", css()))
        self.assertGreater(len(used), 5)
        self.assertEqual(used - known, set())

    def test_shapes(self):
        self.assertIn("border:3px double var(--stat-need)", self.body(P + " .ovw :is(.ovc.ovc-need,.ovc.ovc-need.ovc-act)"))
        on = self.body(P + " #rail .mvb.on")
        self.assertIn("background:var(--nx-t1)", on)
        self.assertIn("color:var(--nx-bg)", on)
        self.assertIn("overflow:visible", self.body(P + " .ovw .ovc"))   # the head label sits on the border
        self.assertNotRegex(css(), r"[;{]font:")

    def test_base_font_and_keep(self):
        # R1: one rule puts the font on everything but the drawings, one gives the drawings the page font back; nothing else sets a size
        base = [s for s, b in rules() if "font-family:NeoDGM" in b]
        self.assertEqual(len(base), 1)
        el = P + " body :not(" + KEEP + ",:is(" + KEEP + ") *)"
        self.assertEqual(split(base[0]), [el, el + "::before", el + "::after", el + "::placeholder"])   # ⚠never <body>: 82-structure-canvas reads its size
        back = ":where(" + P + ") :where(" + KEEP + ")"   # no weight: each drawing's own sizes win
        self.assertIn("font-family:var(--nx-sans)", self.body(back))
        line = [s for s, b in rules() if re.search(r"line-height:22px", b) and " body :not(" in s]
        self.assertEqual(line, [P + " body :not(#rail,#rail *,#railtip,#sbar,#sbar *," + KEEP + ",:is(" + KEEP + ") *)"])
        sizes = {(s, v) for s, b in rules() for v in re.findall(r"font-size:([^;}]+)", b)}
        # ⚠A plain px or var() size would be rewritten with --fs (00-core fsSize), and a dot font blurs at any size but 16px
        self.assertEqual(sizes, {(base[0], "calc(16px)!important"), (back, "calc(14.5px * var(--fs,1))")})

    @unittest.skipUnless(shutil.which("node"), "node not installed")
    def test_checker_reads_the_same_keep(self):
        r = subprocess.run(["node", os.path.join(ROOT, "scripts", "look_check.mjs"), "--keep"], capture_output=True, text=True, timeout=30, encoding="utf-8")
        self.assertEqual((r.returncode, r.stdout.strip()), (0, KEEP), r.stderr)

    def test_primitives(self):
        # R2: [label] buttons (the bracket is not spoken), an inverted selection, the filled main action, Overview on the tone's own lines
        self.assertIn("content:'[' / ''", self.body(P + " " + BTN + "::before"))
        self.assertIn("content:']' / ''", self.body(P + " " + BTN + "::after"))
        self.assertIn("background:none", self.body(P + " " + BTN))
        tab = self.body(P + " :is(.rm,.tab,.strp,.strseg button,.strpnb button,.th,.wkrgb,.atpb):is(.on,[aria-pressed=true])")
        self.assertIn("background:var(--nx-t1);color:var(--nx-bg)", tab)
        for s, b in rules():   # the plain hover ground under a selected one's text is 1.1:1
            if ":is(.rm,.tab,.strp," in s and ":hover" in s and "background:var(--nx-hover)" in b:
                self.assertIn(":not(.on,[aria-pressed=true]):hover", s)
        self.assertIn("background:var(--nx-info-bg)", self.body(P + " .wkrgb.archok:not(.on,[aria-pressed],[disabled])"))
        save, back = self.body(P), [b for s, b in rules() if "--nx-rule:var(--lk-rule)" in b]
        self.assertEqual(len(back), 1)
        for k in ("rule", "panel", "ok", "err"):
            self.assertIn("--lk-%s:var(--nx-%s)" % (k, k), save)
            self.assertIn("--nx-%s:var(--lk-%s)" % (k, k), back[0])

    def test_easy_green_is_the_one_the_page_writes(self):
        # The sheet finds the inline «Easy» colour by its hex, so a changed green would lose the fix without a sign
        hexes = {h.lower() for h in re.findall(r'\[style\*="([0-9a-fA-F]{6})"\]', css())}
        for f, name in (("20-session-state.js", "B"), ("45-tokens.js", "BAND")):
            with open(os.path.join(ROOT, "web", "js", f), encoding="utf-8") as h:
                got = re.findall(r"const %s = \[\[[\d.]+,thc\('#\w+','#(\w{6})'\),T\('Easy'\)\]" % name, h.read())
            self.assertEqual({x.lower() for x in got}, hexes, f)
            self.assertEqual(len(got), 1, f)

    def test_now_line_two_lines(self):
        # R3: two lines with the style on only; R5: the default style keeps one
        b = self.body(P + " .plw .plnl .plnow")
        for x in ("-webkit-line-clamp:2", "display:-webkit-box", "white-space:normal", "overflow:hidden"):
            self.assertIn(x, b)
        for f in ("43c-now-line.css", "63-overview.css"):
            own = [m for m in re.findall(r"[^{}]*\.plnow\{([^}]*)\}", _read(f)) if "white-space" in m]
            self.assertTrue(own, f)
            self.assertTrue(all("white-space:nowrap" in m and "clamp" not in m for m in own), f)
        # the parts inside the line keep the line's own colour and size there: 20-timeline `.tlnm span` would recolour them
        self.assertRegex(_read("43c-now-line.css"), r"\.tlnm \.plnow>span\{[^}]*font-size:inherit;color:inherit")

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
        strip, fill = P + " " + BTN, P + " .wkrgb.archok:not(.on,[aria-pressed],[disabled])"
        self.assertIn("background:none", self.body(strip))
        self.assertIn("background:var(--nx-info-bg)", self.body(fill))
        self.assertLess(order.index(strip), order.index(fill))
        self.assertRegex(_read("05-controls.css"), r"\.wkrgb\.archok:not\(\[disabled\]\)\{[^}]*color:#fff")   # the text colour the fill is for
        for s in (" #feed :is(.ovtb,.ovdf,.tmgo)", " :is(#feed,body) :is(.rm,.tab,.strp,.strseg button,.strpnb button,.wkrgb,.atpb,.wsb)"):   # ⚠#feed: 05-controls draws a white inset ring at id level
            self.assertIn("outline:2px solid var(--nx-info);outline-offset:1px", self.body(P + s + ":focus-visible"))
        self.assertIn("outline-color:var(--nx-bg)", self.body(P + " #rail .mvb.on:focus-visible"))
        self.assertIn("background:var(--nx-t1)", self.body(strip + ":where(:not([disabled],.archok,.plsv)):hover"))   # a disabled or a filled one does not react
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
        for f in SHEETS:
            got = rules(f)
            self.assertTrue(got, f)
            for sel, _ in got:
                for one in split(sel):
                    self.assertTrue(one.startswith((P, ":where(" + P + ")")), (f, one))

    def test_loads_last(self):
        names = sorted(n for n in os.listdir(os.path.join(ROOT, "web", "css")) if n.endswith(".css"))
        self.assertEqual(names[-len(SHEETS):], SHEETS)   # they win ties with the rules they reshape
        self.assertEqual(SHEETS[0], "97-look-bbs.css")   # the shared shapes, then one sheet per screen group


if __name__ == "__main__":
    unittest.main()
