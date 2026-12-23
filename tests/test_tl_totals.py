"""Timeline totals (tokens, peak, subagent count) cover every row; the row caps limit only what is drawn.
Runs on the fixed inputs of test_golden_burn_timeline, so no live file, clock or network."""
import unittest

from tests._load import chouette
from tests import test_golden_burn_timeline as g

tl = chouette("timeline")
TOT = ("n", "ns", "wt", "peak", "tok", "naps", "idle")


class TlTotals(unittest.TestCase):
    def setUp(self):
        self.c = g.AgentsTimelineGolden("test_golden")
        self.c.setUp()
        self.addCleanup(self.c.tearDown)

    def get(self, **caps):
        for k, v in caps.items():
            self.c.p.set(tl, k, v)
        return tl.agents_timeline(12)

    def same_totals(self, full, d):
        self.assertEqual({k: d[k] for k in TOT}, {k: full[k] for k in TOT})
        self.assertEqual(len(d["rows"]) + d["cut"], len(full["rows"]))
        by = {r["tid"]: r for r in full["rows"]}
        self.assertTrue(all(r == by[r["tid"]] for r in d["rows"]))     # a drawn row does not change

    def test_row_cap_keeps_totals(self):
        full = self.get()
        self.assertEqual((full["cut"], full["n"]), (0, 9))
        capped = self.get(TL_ROW_MAX=5)
        self.assertEqual((len(capped["rows"]), capped["cut"]), (5, 7))
        self.same_totals(full, capped)

    def test_session_cap_keeps_totals(self):
        full = self.get()
        capped = self.get(TL_SESS_MAX=1)
        self.assertEqual(capped["cut"], 3)                              # /p/a/s0 and its two agents
        self.same_totals(full, capped)

    def test_duplicate_tid_never_drops_a_drawn_row(self):
        # toolu_00 is also listed by s0 (past the cap) and by s2 (drawn)
        meta = tl._agent_meta
        self.c.p.set(tl, "_agent_meta", lambda sd, ttl=0: dict(meta(sd), **(
            {"toolu_20": meta("/p/b/s2")["toolu_20"]} if sd == "/p/a/s0" else {})))
        d = self.get(TL_SESS_MAX=1)
        self.assertIn("toolu_20", [r["tid"] for r in d["rows"]])
        self.assertEqual(d["n"], 9)

    def test_logs_are_read_for_drawn_rows_only_and_no_private_key_leaves(self):
        seen = []
        self.c.p.set(tl, "_agent_tools", lambda f: seen.append(f) or 1)
        d = self.get(TL_ROW_MAX=5)
        self.assertEqual(len(seen), sum(1 for r in d["rows"] if r.get("kind") != "sess"))
        self.assertFalse([k for r in d["rows"] for k in r if k.startswith("_")])

    def test_account_folds(self):
        self.assertNotIn("accts", self.get())
        self.c.p.set(tl.claude_roots, "acct_of", lambda sid, fp: ("work", "") if sid == "s2" else ("", ""))
        gm = {"tid": "ext:gm|z", "type": "p", "segs": [], "start": int(g.NOW - 100), "end": int(g.NOW - 90),
              "plat": "gm", "cwd": "/w/a", "tk": 9}
        self.c.p.set(tl, "_plat_tl_rows", lambda cut, now, pcwd=None: [dict(gm, _tk=[(g.NOW - 95, 9)])])
        full = self.get()
        for d in (full, self.get(TL_ROW_MAX=5)):
            a = d["accts"]
            self.assertEqual(sorted(a), ["", "work"])
            self.assertEqual([sum(c) for c in zip(a[""]["v"], a["work"]["v"])], d["tok"]["v"])
            self.assertEqual(a[""]["sum"] + a["work"]["sum"], d["tok"]["sum"])
            self.assertEqual(a["work"]["sum"], sum(r["tk"] for r in full["rows"] if r.get("acct") == "work"))
            self.assertEqual((a[""]["n"] - 1) + (a["work"]["n"] - 1), d["n"] - 1)     # the Gemini row is in every fold
            self.assertLess(a["work"]["peak"], d["peak"])
            self.assertEqual((d["ext"]["n"], d["ext"]["peak"]), (1, 1))


if __name__ == "__main__":
    unittest.main()
