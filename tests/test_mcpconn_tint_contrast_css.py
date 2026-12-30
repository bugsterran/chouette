"""Session tools text on a tinted state (picked session, kind chip, action, open connectors, error badge, used hook) clears 4.5:1 in every tone.
Colours are read from the real rules, so a rule that goes back to t3 or the accent fails here."""
import math
import os
import re
import unittest

from tests._load import ROOT
from tests.test_mcpconn_unused_contrast_css import _ratio

_P = r"html\[data-ui=next\]"


def _css(n):
    with open(os.path.join(ROOT, "web", "css", n), encoding="utf-8") as f:
        return re.sub(r"/\*.*?\*/", "", f.read(), flags=re.S)


_C, _D, _MAIN, _LIGHT = (_css(n) for n in ("41c-mcpconn.css", "41d-mcpconn-hooks.css", "90-main-ui.css", "91-light.css"))


def _decl(css, sel, prop):
    """Last value of `prop` in the rules whose whole selector is `html[data-ui=next] <sel>`."""
    v = [m for body in re.findall("(?m)^" + _P + " " + re.escape(sel) + r"\{([^}]*)\}", css)
         for m in re.findall(r"(?:^|;|\s)" + prop + r":([^;}]+)", body)]
    if not v:
        raise AssertionError("no %s in %s" % (prop, sel))
    return v[-1].strip()


def _vars(css, attr=""):
    out = {}
    for body in re.findall("(?m)^" + _P + re.escape(attr) + r"\{([^}]*)\}", css):
        out.update(re.findall(r"(--nx-[\w-]+):([^;}]+)", body))
    return out


def _tones():
    base = dict(_vars(_MAIN), **_vars(_C))
    return {"black": base, "grey": dict(base, **_vars(_MAIN, "[data-tone=grey]")), "blue": dict(base, **_vars(_MAIN, "[data-tone=blue]")),
            "light": dict(base, **dict(_vars(_LIGHT, "[data-theme=light]"), **_vars(_C, "[data-theme=light]")))}


def _oklch(l, c, h):
    a, b = c * math.cos(math.radians(h)), c * math.sin(math.radians(h))
    r, g, u = [x ** 3 for x in (l + .3963377774 * a + .2158037573 * b, l - .1055613458 * a - .0638541728 * b, l - .0894841775 * a - 1.2914855480 * b)]
    lin = (4.0767416621 * r - 3.3077115913 * g + .2309699292 * u, -1.2684380046 * r + 2.6097574011 * g - .3413193965 * u,
           -.0041960863 * r - .7034186147 * g + 1.7076147010 * u)
    return [min(1, max(0, 12.92 * x if x <= .0031308 else 1.055 * x ** (1 / 2.4) - .055)) * 255 for x in lin]


def _rgb(v, tone, back=None):
    """An sRGB triple of a hex, oklch(), var(--nx-*) or two-colour color-mix() value; `transparent` = the colour behind."""
    v = v.strip()
    if v == "transparent":
        return back
    m = re.fullmatch(r"var\((--[\w-]+)\)", v)
    if m:
        return _rgb(tone["--nx-k-hook" if m.group(1) == "--mcpc-kc" else m.group(1)], tone, back)
    m = re.fullmatch(r"oklch\(([\d.]+) ([\d.]+) ([\d.]+)\)", v)
    if m:
        return _oklch(*map(float, m.groups()))
    m = re.fullmatch(r"color-mix\(in srgb,(\S+) (\d+)%,(\S+)\)", v)
    if m:
        a, p, b = _rgb(m.group(1), tone, back), int(m.group(2)) / 100, _rgb(m.group(3), tone, back)
        return [x * p + y * (1 - p) for x, y in zip(a, b)]
    if not re.fullmatch(r"#[0-9a-f]{6}", v):
        raise AssertionError("unread colour " + v)
    return [int(v[i:i + 2], 16) for i in (1, 3, 5)]


def _hex(c):
    return "#%02x%02x%02x" % tuple(int(round(x)) for x in c)


# name, text rule, tinted background rule
_CASES = (("picked session, sub line", (_C, ".mcpcss.on .mcpcsm"), (_C, ".mcpcss.on")),
          ("picked kind, label", (_C, ".mcpck.on"), (_C, ".mcpck.on")),
          ("picked kind, count", (_C, ".mcpck.on b"), (_C, ".mcpck.on")),
          ("picked action", (_C, ".mcpcbtn.on"), (_C, ".mcpcbtn.on")),
          ("open connectors", (_C, ".mcpccl.open .mcpcb"), (_C, ".mcpccl.open .mcpcb")),
          ("error badge", (_C, ".mcpcbad"), (_C, ".mcpcbad")),
          ("used hook, meta", (_D, ".mcpchev.st-used .mcpchmt"), (_D, ".mcpchev.st-used")),
          ("used hook, meta under the pointer", (_D, ".mcpchev.st-used .mcpchmt"), (_D, ".mcpchev.st-used:hover")))


class TintedStateContrast(unittest.TestCase):
    def test_text_on_tint_clears_aa_in_every_tone(self):
        for tn, tone in _tones().items():
            for name, (fc, fs), (bc, bs) in _CASES:
                for back in ("--nx-panel", "--nx-bg"):   # the badge tint is see-through: node label or stage behind it
                    with self.subTest(tone=tn, case=name, back=back):
                        bg = _rgb(_decl(bc, bs, "background"), tone, _rgb(tone[back], tone))
                        self.assertGreaterEqual(_ratio(_hex(_rgb(_decl(fc, fs, "color"), tone)), _hex(bg)), 4.5)

    def test_tones_differ(self):
        # An unread theme block would silently test the same colours four times.
        self.assertEqual(len({t["--nx-panel"] for t in _tones().values()}), 4)

    def test_count_rule_beats_the_plain_chip_count(self):
        # `.mcpck b` names its own colour: without a later `.on b` rule the count keeps t3 on the tint.
        self.assertLess(_C.index(".mcpck b{"), _C.index(".mcpck.on b{"))


if __name__ == "__main__":
    unittest.main()
