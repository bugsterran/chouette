"""Session-row strip (40ba sessStrip): «model | thinking | effort:<lvl> | session:Nm | ctx:[####------]N%» from the
present-only row key `rsn` (R1), missing values drop their segment (R2), session/ctx colours and the 10-cell bar (R3).
Pure functions under node with stubs; no live files."""
import json
import os
import re
import shutil
import subprocess
import unittest
from html.parser import HTMLParser

from tests._load import ROOT, js_all, js_fn
from tests._node import node_e

PRE = r"""
const esc = s => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/"/g, '&quot;');
const T = s => s;
const TV = o => o.msg.replace(/\{(\w+)\}/g, (_, k) => o.vars[k]);
"""
FNS = "\n".join(js_fn(n) for n in ("sessStrip", "sstCtx", "ctxCls", "sstBar", "sstSesCls", "sstSesLen")) + "\n"
FULL = {"model": "opus-5", "ctx": 412000, "win": 1000000, "rsn": {"effort": "high", "think": True, "min": 38}}
TAIL = " · as of the last response (cache read + write + input) · drops via auto-compaction shortly before it fills the window"


def run(expr):
    r = subprocess.run(node_e(PRE + FNS + "console.log(JSON.stringify(" + expr + "));"),
                       capture_output=True, text=True, timeout=20, encoding="utf-8")
    if r.returncode != 0:
        raise AssertionError(r.stderr)
    return json.loads(r.stdout)


def strips(rows):
    return run(json.dumps(rows) + ".map(x => sessStrip(x))")


def segs(h):
    """[(classes, title, text)] for each direct child span of the strip (separators included)."""
    out, depth = [], [0]

    class P(HTMLParser):
        def handle_starttag(self, tag, attrs):
            depth[0] += 1
            if depth[0] == 2:
                a = dict(attrs)
                out.append([(a.get("class") or "").split(), a.get("title"), ""])

        def handle_endtag(self, tag):
            depth[0] -= 1

        def handle_data(self, d):
            if depth[0] == 2:
                out[-1][2] += d
    P(convert_charrefs=True).feed(h)
    return out


def text(h, narrow=False):
    return "".join(s[2] for s in segs(h) if not (narrow and "sstx" in s[0]))


@unittest.skipUnless(shutil.which("node"), "node not installed")
class SessStripJs(unittest.TestCase):
    def test_R1_order_matches_hud(self):
        (h,) = strips([FULL])
        self.assertTrue(h.startswith('<span class="sc sst">'))
        self.assertEqual(text(h), "opus-5 | thinking | effort:high | session:38m | ctx:[####------]41%")
        self.assertEqual([s[0][0] for s in segs(h) if s[0][0] != "sst-sp"], ["sst-md", "sst-th", "sst-ef", "sst-se", "sst-cx"])

    def test_R2_missing_values_drop_segment_and_separator(self):
        rows = [dict(FULL, rsn=None), dict(FULL, model=""), dict(FULL, ctx=0),
                dict(FULL, rsn={"min": 5}), dict(FULL, rsn={"effort": 3, "think": False, "min": None}),
                {"plat": "cx", "ctx": 0, "model": "gpt-5-codex", "rsn": {"effort": "medium", "min": 27}},
                {"ctx": 0}, {"model": "", "ctx": 0, "rsn": {}}]
        got = [text(h) for h in strips(rows)]
        self.assertEqual(got, ["opus-5 | ctx:[####------]41%", "thinking | effort:high | session:38m | ctx:[####------]41%",
                               "opus-5 | thinking | effort:high | session:38m", "opus-5 | session:5m | ctx:[####------]41%",
                               "opus-5 | ctx:[####------]41%", "gpt-5-codex | effort:medium | session:27m", "", ""])
        for h in strips(rows):
            self.assertNotIn("?", h)
            self.assertNotIn("></span>", h.replace("</span></span>", "</span>"))   # no empty cell
            self.assertNotRegex(text(h), r"^ \| | \| $| \|  \| ")

    def test_R2_unknown_window_shows_tokens_without_bar(self):
        (h,) = strips([{"model": "m", "ctx": 150000}])
        self.assertEqual(text(h), "m | ctx:150K")

    def test_percent_uses_the_auto_compact_window(self):
        # Same base as the CLI's status line; the model window stays in the tooltip.
        (h, g) = strips([dict(FULL, ctx=182000, win=1000000, cwin=350000), dict(FULL, ctx=182000, win=1000000)])
        self.assertTrue(text(h).endswith("ctx:[#####-----]52%"))
        self.assertIn("182K / 350K", h)
        self.assertIn("1M", h)
        self.assertTrue(text(g).endswith("18%"))                  # no cwin (auto-compact off): the model window

    def test_R3_session_colour_edges(self):
        rows = [dict(FULL, rsn={"min": m}) for m in (0, 59, 60, 119, 120, 600)]
        cls = [[c for s in segs(h) if "sst-se" in s[0] for c in s[0] if c.startswith("s-")] for h in strips(rows)]
        self.assertEqual(cls, [["s-ok"], ["s-ok"], ["s-mid"], ["s-mid"], ["s-hot"], ["s-hot"]])

    def test_R3_long_session_reads_hours_then_days(self):
        # under 120 min stays «Nm»; a resumed session spanning days reads «XhYm» then «XdYh»
        got = run("[0, 119, 120, 1439, 1440, 7602].map(sstSesLen)")
        self.assertEqual(got, ["0m", "119m", "2h0m", "23h59m", "1d0h", "5d6h"])

    def test_R3_bar_ten_cells(self):
        self.assertEqual(run("[0, 4, 5, 50, 100, 130].map(sstBar)"),
                         ["[----------]", "[----------]", "[#---------]", "[#####-----]", "[##########]", "[##########]"])
        (h,) = strips([dict(FULL, ctx=1000000)])
        self.assertTrue(text(h).endswith("ctx:[##########]100%"))

    def test_R3_ctx_class_thresholds_unchanged(self):
        self.assertEqual(run("[0, 39, 40, 59, 60, 84, 85, 120].map(ctxCls)"),
                         ["", " cool", " ok", " ok", " mid", " mid", " hot", " hot"])
        (h,) = strips([dict(FULL, ctx=850000)])
        self.assertEqual([s[0] for s in segs(h) if "sst-cx" in s[0]], [["sst-cx", "hot"]])

    def test_R3_ctx_tooltip_equals_old_chip(self):
        proven, est, unknown = strips([dict(FULL, winSrc="cc"), dict(FULL, winSrc="model", winN=3), {"ctx": 150000, "win": 0}])
        tip = lambda h: [s[1] for s in segs(h) if "sst-cx" in s[0]][0]
        self.assertEqual(tip(proven), "412K / 1M window · proven by this session — seen over 200K, or its own auto-compaction point" + TAIL)
        self.assertEqual(tip(est), "412K / 1M window · estimate — a 1M window was observed in 3 opus-5 sessions on this machine"
                         " (auto-compaction point or over 200K). This session has not passed 200K yet, so it has not proven it itself" + TAIL)
        self.assertIn("est", [s[0] for s in segs(est) if "sst-cx" in s[0]][0])
        self.assertEqual(tip(unknown), "150K (window unknown — no auto-compaction seen for this model yet, so no %)" + TAIL)

    def test_hook_window_tooltip_solid(self):
        # winSrc 'hook' (CLI Stop hook reported the window) is its own basis text and never dashed.
        hook, obs = strips([dict(FULL, winSrc="hook"), dict(FULL, winSrc="obs")])
        cls = lambda h: [s[0] for s in segs(h) if "sst-cx" in s[0]][0]
        tip = lambda h: [s[1] for s in segs(h) if "sst-cx" in s[0]][0]
        self.assertEqual(tip(hook), "412K / 1M window · window reported by Claude Code for this session" + TAIL)
        self.assertNotIn("est", cls(hook))
        self.assertNotIn("est", cls(obs))
        self.assertNotEqual(tip(hook), tip(obs))

    def test_R1_narrow_keeps_model_and_ctx(self):
        full, nomodel, noctx = strips([FULL, dict(FULL, model=""), dict(FULL, ctx=0)])
        self.assertEqual(text(full, narrow=True), "opus-5 | ctx:[####------]41%")
        self.assertEqual(text(nomodel, narrow=True), "ctx:[####------]41%")
        self.assertEqual(text(noctx, narrow=True), "opus-5")
        drop = json.loads(re.search(r"^const SX_DROP = (\[.*?\]);$", js_all(), re.M).group(1).replace("'", '"'))
        self.assertIn("sstx", drop)
        with open(os.path.join(ROOT, "web", "css", "60-sessions.css"), encoding="utf-8") as fh:
            css = re.sub(r"/\*.*?\*/", "", fh.read(), flags=re.S)
        n = drop.index("sstx") + 1
        self.assertRegex(css, r"\.sxd%d \.sxus \.sstx[,{]" % n)

    def test_values_escaped_and_tokens_untranslated(self):
        (h,) = strips([{"model": "<b>", "ctx": 0, "rsn": {"effort": "<i>"}}])
        self.assertNotIn("<b>", h)
        self.assertNotIn("<i>", h)
        src = js_all()
        for k in ("Extended thinking was on in the latest turn", "Reasoning effort of the latest turn",
                  "Session running for {n} min (green under 60 · yellow 60-119 · red from 120)"):
            self.assertIn("'" + k + "':", src)
        for tok in ("thinking", "effort:", "session:", "ctx:"):
            self.assertNotIn("'" + tok + "':", src)


if __name__ == "__main__":
    unittest.main()
