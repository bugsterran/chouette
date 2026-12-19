"""R2: attention rows (web/js/17-attention.js attnRowHTML) show state as a coloured word (no glyph), the account as a
mark next to the name (cc rows only), and the markup change drops no row (zero missed)."""
import json
import re
import shutil
import unittest

from tests._load import js_fn
from tests.test_attention_groups_js import run, row

ACCT = ("var ACCTS = [{label: 'home', primary: true}, {label: 'work'}, {label: '<b>evil'}];\n"
        + "\n".join(js_fn(n) for n in ("acctList", "acctLabel", "acctShort", "acctChip")) + "\n")


def rows_html(h):
    """{data-aid: row markup up to the next row} in render order."""
    parts = re.split(r'(?=<div class="atr)', h)
    return {re.search(r'data-aid="([^"]+)"', p).group(1): p for p in parts if p.startswith('<div class="atr')}


@unittest.skipUnless(shutil.which("node"), "node not installed")
class Gutter(unittest.TestCase):
    def test_r2_word_per_tone_no_glyph(self):
        def r(sid, k, pts, v):
            return {"sid": sid, "cwd": "/w/" + sid, "project": sid, "sigs": [{"k": k, "pts": pts, "since": 1000, "v": v}]}
        o = run([r("n1", "ask", 90, {}), r("f1", "ctx85", 95, {"pct": 87}), r("w1", "loop", 60, {"n": 3}),
                 r("i1", "loop", 20, {"n": 2})], more=True)
        rs = rows_html(o["h"])
        for aid, st, why, lbl in (("n1", "need", "Awaiting answer", "Awaiting answer"), ("f1", "fail", "Context 87%", "Context 85%+"),
                                  ("w1", "warn", "Same action repeated 3×", "Repeated calls"),
                                  ("i1", "info", "Same action repeated 2×", "Repeated calls")):
            self.assertNotIn("stat-g", rs[aid], aid)   # the word carries the state; no glyph before the name
            # the why text is the state word: .atw carries stat-w, no separate attnLbl span
            self.assertIn('<span class="atw stat-w is-%s">%s</span>' % (st, why), rs[aid], aid)
            at1 = rs[aid].split("<div class=at1>")[1].split("<div class=at2>")[0]   # visible line, not the title tooltip
            self.assertEqual(at1.count(why), 1, aid)
            self.assertEqual(at1.count("stat-w"), 1, aid)
            if lbl != why:
                self.assertNotIn(lbl, at1, aid)   # «Context 85%+ Context 87%» read the state twice
            self.assertNotIn("atd", rs[aid])   # the old colour-only dot is gone

    def test_r2_needs_you_beats_score_tone(self):
        # a needs-you row scored low is still is-need: the group, not the score, picks the loudest state
        o = run([row("n1", ("ask", 10))], more=True)
        self.assertIn('class="atw stat-w is-need"', rows_html(o["h"])["n1"])

    def test_r2_account_mark_next_to_name_cc_only(self):
        sess = [{"sid": "c1", "cwd": "/w/c1", "plat": "cc", "acct": "work"},
                {"sid": "p1", "cwd": "/w/p1", "plat": "pi", "acct": "work"},
                {"sid": "e1", "cwd": "/w/e1", "plat": "cc", "acct": "<b>evil"}]
        o = run([row("c1", ("ask", 90)), row("p1", ("ask", 90)), row("e1", ("ask", 90))],
                body=ACCT + "SESS = " + json.dumps(sess) + ";", more=True)
        rs = rows_html(o["h"])
        self.assertRegex(rs["c1"], r'>c1</b><span class="atac" title="[^"]*">work</span>')
        self.assertNotIn("atac", rs["p1"])                 # other CLIs are not Claude accounts: no mark
        self.assertIn(">&lt;b&gt;e</span>", rs["e1"])      # account label is user data: escaped, never raw
        self.assertNotIn("<b>e</span>", rs["e1"])

    def test_r2_r5_zero_missed(self):
        rows = [row("a%d" % i, ("ask", 90)) for i in range(4)] + [row("f%d" % i, ("loop", 40 + i)) for i in range(9)]
        for more in (True, False):
            o = run(rows, more=more)
            ids = list(rows_html(o["h"]))
            self.assertEqual(o["h"].count('class="atw stat-w '), len(ids))   # one state word per row, none extra
            self.assertTrue(set(o["resp"]) <= set(ids))                   # needs-you rows are never folded
            if more:
                self.assertEqual(sorted(ids), sorted(o["resp"] + o["info"]))


if __name__ == "__main__":
    unittest.main()
