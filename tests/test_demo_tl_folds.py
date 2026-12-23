"""The demo timeline sends the window totals the real server sends (timeline._tl_counts): same keys, same numbers."""
import unittest

from tests._load import chouette

tl = chouette("timeline")
demo = chouette("demo")


class DemoTlFolds(unittest.TestCase):
    def test_totals_match_the_server_rule(self):
        d = demo.World().timeline(48)
        rows = d["rows"]
        self.assertEqual({k: d[k] for k in ("n", "ns", "wt", "peak", "cut")}, tl._tl_counts(rows, set()))
        self.assertEqual(sorted(d["accts"]), ["", "work"])
        for k, f in d["accts"].items():
            want = tl._tl_counts([r for r in rows if r.get("plat") or (r.get("acct") or "") == k], set())
            self.assertEqual({x: f[x] for x in want}, want)
            self.assertEqual(f["sum"], sum(f["v"]))
        self.assertEqual([sum(c) for c in zip(*(f["v"] for f in d["accts"].values()))], d["tok"]["v"])
        self.assertEqual(d["ext"], tl._tl_counts([r for r in rows if r.get("plat")], set()))
        self.assertNotEqual(d["accts"]["work"]["sum"], d["tok"]["sum"])      # a pick changes something to see


if __name__ == "__main__":
    unittest.main()
