"""Demo `GET /api/findings` (chouette/demo_http.py demo_findings): the item keys of the real route, synthetic values only."""
import re
import unittest
from urllib.parse import quote

from tests._load import chouette

FD = chouette("findings")
BASE = {"k", "kind", "pipe", "stage", "id", "state", "n", "first", "last", "run", "ig", "req", "af", "rep", "hq"}
RUN = {"why", "nc", "need", "nf"}


class _U:
    def __init__(self, q=""):
        self.query = q


class DemoFindings(unittest.TestCase):
    def setUp(self):
        self.demo = chouette("demo")
        self.w = self.demo.World(anchor=1_790_000_000, page_build="abc123def456", now=1_790_000_000)

    def get(self, key):
        code, out = self.demo.respond(self.w, "/api/findings", _U("proj=" + quote(self.w.by[key]["cwd"])))
        self.assertEqual((code, out["ok"], out["cut"]), (200, True, False))
        return out["items"]

    def test_demo_items(self):   # R3
        web, bill = self.get("web"), self.get("bill")
        self.assertEqual([(x["kind"], x["state"], x["n"], x["rep"]) for x in web + bill],
                         [("run", "recurred", 4, True), ("judge", "unresolved", 1, False), ("gate", "resolved", 3, True), ("run", "unresolved", 1, False)])
        for x in web + bill:
            self.assertEqual(set(x), BASE | (RUN if x["kind"] == "run" else set()))
            self.assertTrue(re.fullmatch("[0-9a-f]{16}", x["k"]) and x["state"] in FD.FD_STATES)   # = web fdItemOk
            self.assertTrue(x["first"] <= x["last"] <= 1_790_000_000)
            self.assertEqual(set(x["run"]), {"t0", "end", "sid"})
        self.assertEqual([(x["why"], x["nc"], x["need"], x["nf"]) for x in (web[0], bill[0])], [("commit", 3, 214, 2), ("quiet", 0, 88, 1)])
        self.assertEqual(len({x["k"] for x in web}), 3)
        self.assertEqual(self.get("inv"), [])


if __name__ == "__main__":
    unittest.main()
