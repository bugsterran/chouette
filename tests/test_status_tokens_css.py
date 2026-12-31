"""R2 shared status tokens (web/css/02-status.css): one definer, state = coloured word only (no glyph), WCAG contrast per theme/tone, only «need» bold.
Reads the shipped CSS files only (no live data); the surfaces come from 90-main-ui.css (dark tones) and 91-light.css."""
import glob
import os
import re
import unittest

from tests._load import ROOT

CSS_DIR = os.path.join(ROOT, "web", "css")
STATES = ("need", "work", "idle", "ok", "fail", "warn", "info")
JS_DIR = os.path.join(ROOT, "web", "js")


def _read(name):
    with open(os.path.join(CSS_DIR, name), encoding="utf-8") as f:
        return f.read()


def _vars(css, sel):
    """Custom properties declared in the rule whose selector is exactly `sel` (all such rules, in order)."""
    out = {}
    for s, body in re.findall(r"(?m)^([^{}/]+)\{([^}]*)\}", css):
        if s.strip() == sel:
            out.update(dict(re.findall(r"(--[\w-]+):([^;}]+)", body)))
    return {k: v.strip() for k, v in out.items()}


def _lum(h):
    h = h.lstrip("#")
    c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    c = [x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c]
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]


def _ratio(a, b):
    la, lb = _lum(a), _lum(b)
    return (max(la, lb) + 0.05) / (min(la, lb) + 0.05)


def _split(sel):
    """Top-level selector list (commas inside :is() stay)."""
    out, depth, cur = [], 0, ""
    for ch in sel:
        depth += ch == "("
        depth -= ch == ")"
        if ch == "," and not depth:
            out.append(cur.strip())
            cur = ""
        else:
            cur += ch
    return out + [cur.strip()]


# The one other definer: a colour set of the Dial-up BBS style replaces the tone. Its values are held to 4.5:1 by test_look_css test_ink_pairs_contrast.
INK_SHEET = "97a-look-ink.css"
INK_ROOT = r"html\[data-ui=next\]\[data-ui\]\[data-look=bbs\]\[data-ink=(?:blue|grey)\](?![^\s{]*:not)"


def _second_definers(name, src):
    """What another sheet may not do: declare --stat-* (97a only under a colour set) or restyle .stat-w/.stat-rows themselves."""
    src, bad = re.sub(r"/\*.*?\*/", "", src, flags=re.S), []
    for sel, body in re.findall(r"([^{}]+)\{([^}]*)\}", src):
        decl = re.search(r"--stat-[\w-]+\s*:", sel + "{" + body)   # sel: inside @media the pair is shifted by one brace
        for one in _split(sel):
            if decl and not (name == INK_SHEET and re.match(INK_ROOT, one)):
                bad.append(one)
            # consumers may place the classes inside their rows; a bare redefinition is a second definer
            elif re.search(r"^(html\[data-ui=next\](\[[^\]]*\]|:is\([^()]*\))*\s+)?(:is\([^)]*\))?\.stat-(w|rows)(\.is-\w+)?(::before)?$", one):
                bad.append(one)
    return bad


BASE = "html[data-ui=next]"
TONES = {"default": BASE, "grey": BASE + "[data-tone=grey]", "blue": BASE + "[data-tone=blue]", "light": BASE + "[data-theme=light]"}


class StatusTokens(unittest.TestCase):
    def setUp(self):
        self.css = _read("02-status.css")

    def test_r2_one_definer(self):
        # Only 02-status.css declares --stat-* or styles .stat-w/.stat-rows; the others only use the classes.
        for p in sorted(glob.glob(os.path.join(CSS_DIR, "*.css"))):
            if os.path.basename(p) == "02-status.css":
                continue
            self.assertEqual(_second_definers(os.path.basename(p), _read(os.path.basename(p))), [], p)

    def test_r2_the_exception_is_narrow(self):
        root, tok = "html[data-ui=next][data-ui][data-look=bbs]", "{--stat-need:#fcfc54}"
        blue = root + "[data-ink=blue]"
        self.assertEqual(_second_definers(INK_SHEET, blue + "," + root + "[data-ink=grey] header:not(#tbar) .hrow" + tok), [])
        self.assertEqual(_second_definers("97-look-bbs.css", blue + tok), [blue])
        for sel in (root, root + "[data-ink]", root + "[data-ink=none]", root + ":not([data-ink=blue])", blue + ":not([data-ink=blue])", "html[data-ui=next][data-ui][data-ink=blue]", ".ovw"):
            self.assertEqual(_second_definers(INK_SHEET, blue + "," + sel + tok), [sel])   # one selector of a list is enough
        self.assertTrue(_second_definers(INK_SHEET, "@media print{" + blue + tok + "}"))
        for sel in (blue + " .stat-w.is-need", root + ":is([data-ink=blue],[data-ink=grey]) .stat-rows"):
            self.assertEqual(_second_definers(INK_SHEET, sel + "{color:var(--nx-t1)}"), [sel])

    def test_no_state_glyph_anywhere(self):
        # The state word carries the state; a shape glyph beside it only repeated it, so no CSS or JS emits .stat-g.
        self.assertNotIn("stat-g", self.css)
        for d, ext in ((CSS_DIR, "*.css"), (JS_DIR, "*.js")):
            for p in sorted(glob.glob(os.path.join(d, ext))):
                with open(p, encoding="utf-8") as f:
                    self.assertNotIn("stat-g", f.read(), p)

    def test_r2_every_state_has_a_colour_rule(self):
        for s in STATES:
            self.assertRegex(self.css, r"\.stat-w\.is-" + s + r"\{color:var\(--stat-" + s + r"\)\}", s)

    def test_r2_contrast_per_theme_tone(self):
        # ★Each --stat-* >= 4.5:1 on that theme's --nx-bg, --nx-panel and --nx-hover (dark need was 4.08 with --nx-err on grey hover).
        main, light = _read("90-main-ui.css"), _read("91-light.css")
        base = _vars(self.css, BASE)
        for tone, sel in TONES.items():
            stat = dict(base)
            if tone != "default":
                stat.update(_vars(self.css, sel))
            surf_src = light if tone == "light" else main
            surf = dict(_vars(main, BASE))
            if tone != "default":
                surf.update(_vars(surf_src, sel))
            for s in STATES:
                v = stat["--stat-" + s]
                self.assertRegex(v, r"^#[0-9a-f]{6}$", (tone, s))
                for bg in ("--nx-bg", "--nx-panel", "--nx-hover"):
                    r = _ratio(v, surf[bg])
                    self.assertGreaterEqual(r, 4.5, "%s %s %s on %s %s = %.2f" % (tone, s, v, bg, surf[bg], r))

    def test_r2_work_card_tint_and_ring_contrast(self):
        # R2 working card: text (--nx-t1..t3, every --stat-*) >= 4.5 on the strongest tint stop over --nx-panel; the ring edge >= 3 (non-text).
        main, light = _read("90-main-ui.css"), _read("91-light.css")
        base = _vars(self.css, BASE)
        for tone, sel in TONES.items():
            stat = dict(base)
            if tone != "default":
                stat.update(_vars(self.css, sel))
            surf = dict(_vars(main, BASE))
            if tone != "default":
                surf.update(_vars(light if tone == "light" else main, sel))
            for k in ("--stat-work-bg", "--stat-work-edge", "--stat-work-dim"):
                self.assertIn(k, stat, (tone, k))
            self.assertEqual(stat["--stat-work-edge"], stat["--stat-work"], tone)
            stops = re.findall(r"rgba\((\d+),(\d+),(\d+),([\d.]+)\)", stat["--stat-work-bg"])
            self.assertGreaterEqual(len(stops), 2, tone)
            r, g, b, a = max(stops, key=lambda s: float(s[3]))                    # strongest stop (top-left)
            self.assertGreater(float(a), 0, tone)
            pan = surf["--nx-panel"].lstrip("#")
            mix = "#" + "".join("%02x" % round(int(c) * float(a) + int(pan[i:i + 2], 16) * (1 - float(a))) for i, c in zip((0, 2, 4), (r, g, b)))
            for t in ["--nx-t1", "--nx-t2", "--nx-t3"] + ["--stat-" + s for s in STATES]:
                v = surf.get(t) or stat.get(t)
                self.assertGreaterEqual(_ratio(v, mix), 4.5, "%s %s %s on tint %s = %.2f" % (tone, t, v, mix, _ratio(v, mix)))
            self.assertGreaterEqual(_ratio(stat["--stat-work-edge"], surf["--nx-panel"]), 3, tone)

    def test_r2_light_rule_after_tone_rules(self):
        # Same specificity: light must come last so it wins when a tone attribute is also set.
        i = self.css.index(TONES["light"] + "{")
        for t in ("grey", "blue"):
            self.assertLess(self.css.index(TONES[t] + "{"), i)

    def test_r2_only_need_is_bold(self):
        heavy = []
        for sel, body in re.findall(r"([^{}]+)\{([^}]*)\}", self.css):
            m = re.search(r"font-weight:(\d+)", body)
            if m and int(m.group(1)) >= 600:
                heavy.append(sel.strip())
        self.assertEqual(heavy, [BASE + " .stat-w.is-need"])

    def test_r2_rule_and_rows_helper(self):
        self.assertIn("--stat-rule:var(--nx-rule)", self.css)
        self.assertRegex(self.css, r"\.stat-rows>\*\+\*\{border-top:1px solid var\(--stat-rule\)\}")

    def test_r5_scoped_no_stripes_no_hex_outside_tokens(self):
        # Every rule is data-ui scoped (the #nxcss twin generator skips it); hex only inside token declarations.
        for sel, body in re.findall(r"(?m)^([^{}/]+)\{([^}]*)\}", self.css):
            self.assertTrue(all(s.startswith("html[data-ui=next]") for s in _split(sel)), sel)
            if "--stat-" not in body:
                self.assertNotRegex(body, r"#[0-9a-fA-F]{3,6}\b", sel)
            self.assertNotRegex(body, r"border-left(-width)?:\s*[2-9]", sel)
            self.assertNotRegex(body, r"inset\s+[2-9]\d*px\s+0", sel)


if __name__ == "__main__":
    unittest.main()
