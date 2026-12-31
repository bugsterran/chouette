"""Contrast fixes (WCAG AA) stay in the CSS: the light theme, and two rows that were too faint in every tone."""
import pathlib
import re
import unittest

from tests import test_look_css as look   # ⚠the module: an imported TestCase would run here again
from tests.test_status_tokens_css import _ratio

CSS = pathlib.Path(__file__).resolve().parent.parent / "web" / "css"


class LightContrast(unittest.TestCase):
    def test_values(self):
        s = (CSS / "91-light.css").read_text(encoding="utf-8")
        for v in (".acc0{--acc:#0a666c}", ".acc5{--acc:#5b7414}", ".acc2{--acc:#8a5600}", ".acc3{--acc:#1b7a43}", "#b45309 60%,var(--nx-t1))}"):
            self.assertIn(v, s)
        b = (CSS / "96b-automation-banner.css").read_text(encoding="utf-8")
        self.assertIn("[data-theme=light] #autobar{opacity:1}", b)


def mix(a, b, pct):
    """color-mix(in srgb, a pct%, b)"""
    x, y = ([int(h[i:i + 2], 16) for i in (1, 3, 5)] for h in (a, b))
    return "#" + "".join("%02x" % round(p * pct / 100 + q * (100 - pct) / 100) for p, q in zip(x, y))


class FaintRows(unittest.TestCase):
    """R5, default style: read from the sheets, so a changed fill or text variable is measured again."""
    def one(self, sheet, rx):
        got = re.findall(rx, (CSS / sheet).read_text(encoding="utf-8"))
        self.assertEqual(len(got), 1, rx)
        return got[0]

    def test_quiet_agent_row(self):
        S, row = "43-pipeline.css", r"html\[data-ui\]\[data-ui\] \.plnagr\.quiet"
        self.assertEqual(self.one(S, row + r"\{opacity:([\d.]+)\}"), "1")
        var = self.one(S, row + r" :not\(\.ailg,\.ailg \*\)\{color:var\((--[\w-]+)\)\}")
        self.assertEqual(self.one(S, row + r" \.tlagt\{background:(\w+)\}"), "none")   # the type chip has no fill under this text
        tint = int(self.one(S, r"(?m)^\.plnag\.plnagrn\{background:color-mix\(in srgb,var\(--nx-info,#\w+\) (\d+)%"))
        for t, v in look.LookCss("tones").tones().items():
            for g in (v["--nx-bg"], v["--nx-panel"], v["--nx-hover"], mix(v["--nx-info"], v["--nx-panel"], tint)):
                self.assertGreaterEqual(_ratio(v[var], g), 4.5, (t, g))

    def test_highlighted_file_row(self):
        S = "20-timeline.css"
        pct = int(self.one(S, r"--tl-hi:color-mix\(in srgb,var\(--nx-t2[^)]*\) (\d+)%,var\(--nx-t1"))
        body = self.one(S, r"html\[data-ui\]\[data-ui\] \.tlr\.tlrfh\{([^}]*)\}")
        for k in ("--nx-t2", "--nx-t3"):
            self.assertIn(k + ":var(--tl-hi)", body)
        fill = r"\.tlr\.tlrfh:hover\{background:color-mix\(in srgb,var\(--nx-info,#\w+\) (\d+)%"
        dark, light = int(self.one(S, r"(?m)^\.tlr\.tlrfh," + fill)), int(self.one(S, r"html\[data-ui\]\[data-theme=light\] " + fill))
        for t, v in look.LookCss("tones").tones().items():
            hi = mix(v["--nx-t2"], v["--nx-t1"], pct)
            for g in (v["--nx-bg"], v["--nx-panel"]):
                self.assertGreaterEqual(_ratio(hi, mix(v["--nx-info"], g, light if t == "white" else dark)), 4.5, (t, g))


if __name__ == "__main__":
    unittest.main()
