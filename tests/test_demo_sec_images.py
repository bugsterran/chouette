"""sidereus/demo_rel.py demo security payload: each scanner row's counts come from its `top` items, so the
security window header equals the listed rows (trivy-image included)."""
import unittest

from tests._load import sidereus

SEVS = ("critical", "high", "medium", "low")


class DemoSecImages(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rel = sidereus("demo_rel")
        cls.sec = cls.rel.demo_arch(1_790_000_000)["checks"]["security"]

    def test_tool_counts_match_top_items(self):
        n = {}
        for t in self.sec["tools"]:   # same id twice (two images): counts add up per id
            row = n.setdefault(t["id"], dict.fromkeys(SEVS, 0))
            for s in SEVS:
                row[s] += t["n"].get(s, 0)
        got = {}
        for x in self.sec["top"]:
            got.setdefault(x["tool"], dict.fromkeys(SEVS, 0))[x["sev"]] += 1
        for tid, row in n.items():
            self.assertEqual(row, got.get(tid, dict.fromkeys(SEVS, 0)), tid)
        self.assertEqual(set(got) - set(n), set())

    def test_image_fixable_waiting_match_items(self):
        hc = [x for x in self.sec["top"] if x["tool"] == "trivy-image" and x["sev"] in ("high", "critical")]
        rows = [t for t in self.sec["tools"] if t["id"] == "trivy-image"]
        self.assertTrue(hc)
        self.assertTrue(all(isinstance(x.get("fix"), bool) and x.get("imgs") == 1 for x in hc))
        self.assertEqual(sum(t["fixable"] for t in rows), sum(1 for x in hc if x["fix"]))
        self.assertEqual(sum(t["waiting"] for t in rows), sum(1 for x in hc if not x["fix"]))
        self.assertTrue(any(x["sev"] == "critical" for x in hc))   # «Critical only» has a row to list

    def test_top_files_exist_in_demo_source(self):
        for x in self.sec["top"]:
            self.assertIn(x["file"], self.rel.REL_SRC, x)
            self.assertLessEqual(x["line"], len(self.rel.REL_SRC[x["file"]].split("\n")), x)

    def test_mods_match_top_items(self):
        got = {}
        for x in self.sec["top"]:
            got.setdefault(x["mod"], dict.fromkeys(SEVS, 0))[x["sev"]] += 1
        self.assertEqual({m: {s: v.get(s, 0) for s in SEVS} for m, v in self.sec["mods"].items()}, got)


if __name__ == "__main__":
    unittest.main()
