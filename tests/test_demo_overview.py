"""Demo now-line data (row keys `nowl`/`nowa`) for the Overview: same shape and allow-list as now_marks.row_now.

The records are checked against the real validator (now_marks._valid), so a key the real path drops cannot ship in the demo.
tests/test_demo.py keeps the name denylist scan over the whole demo payload.
"""
import json
import unittest

from tests._load import chouette

demo = chouette("demo")
nm = chouette("now_marks")

A = 1_790_000_000
KEYS = {"k", "n", "g", "t0", "t1", "ok"}


def _rows(w):
    return [r for r in w.state()["sessions"] if "nowl" in r or "nowa" in r]


class DemoNowLine(unittest.TestCase):
    def world(self):
        return demo.World(anchor=A, page_build="b", now=A)

    def test_r3_demo_nowl_shape_allowlisted(self):
        rows = _rows(self.world())
        self.assertGreaterEqual(len(rows), 2)
        kinds = set()
        for r in rows:
            self.assertEqual(r["plat"], "cc")           # hook records exist for Claude Code rows only
            if "nowl" in r:
                self.assertIn(r["state"], ("tool", "think", "run"))   # row_now: main line only while busy
            aids = {s["aid"] for s in r["sub"]}
            recs = ([("", r["nowl"])] if "nowl" in r else []) + sorted(r.get("nowa", {}).items())
            for aid, rec in recs:
                self.assertTrue(set(rec) <= KEYS, rec)
                if aid:
                    self.assertIn(aid, aids)            # nowa keyed by a running subagent's aid
                # The real validator returns the same record: nothing outside its allow-list, labels already cut.
                self.assertEqual(nm._out(nm._valid(dict(rec, v=1, sid=r["sid"], aid=aid), r["sid"], aid)), rec)
                self.assertLessEqual(rec["t0"], A)
                kinds.add((rec["k"], bool(aid)))
                if rec["k"] == "edit":
                    self.assertTrue(rec["g"].startswith(r["cwd"] + "/"))
                if rec["k"] == "bash":
                    self.assertTrue(rec["g"] and len(rec["g"]) <= nm.NM_DESC_MAX)
                    self.assertNotIn("npm", rec["g"])   # description, never the command
        self.assertIn(("edit", True), kinds)
        self.assertIn(("bash", True), kinds)
        self.assertTrue(any("nowl" in r for r in rows))

    def test_r3_non_cc_rows_keep_tool_fallback(self):
        rest = [r for r in self.world().state()["sessions"] if r.get("plat") != "cc"]
        self.assertTrue(rest)
        self.assertFalse([r for r in rest if "nowl" in r or "nowa" in r])

    def test_r3_demo_now_deterministic(self):
        dump = lambda: json.dumps([(r["sid"], r.get("nowl"), r.get("nowa")) for r in _rows(self.world())], sort_keys=True)
        self.assertEqual(dump(), dump())


class DemoRepoHead(unittest.TestCase):
    def test_repo_head_demo(self):
        s = demo.World(anchor=A, page_build="b", now=A).state()
        roots = {p for r in s["sessions"] for p, k in r.get("crepos") or [] if k == "w"}
        self.assertTrue(roots)
        for p in roots:
            self.assertTrue(s["repoHead"].get(p), p)
        own = {r["cwd"]: r["branch"] for r in s["sessions"] if r.get("crepos")}
        self.assertEqual({p: s["repoHead"][p] for p in own}, own)      # a chip never contradicts that repo's own card
        self.assertGreater(max(len(r.get("crepos") or []) for r in s["sessions"]), 2)   # the web card has a «Repos» line


if __name__ == "__main__":
    unittest.main()
