"""Demo `GET /api/findings` (chouette/demo_http.py demo_findings): the item keys of the real route, synthetic values only."""
import re
import unittest
from urllib.parse import quote

from tests._load import chouette

FD = chouette("findings")
BASE = {"k", "kind", "pipe", "stage", "id", "state", "n", "first", "last", "run", "ig", "req", "af", "hf", "rep", "hq", "ck", "tr"}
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
        self.assertEqual([(x["why"], x["nc"], x["need"], x["nf"]) for x in (web[0], bill[0])], [("commit", 3, 231, 2), ("quiet", 0, 88, 1)])
        self.assertEqual(len({x["k"] for x in web}), 3)
        self.assertEqual(self.get("inv"), [])

    def test_demo_requests(self):   # R1, R2, R4: one item per step state, in the shapes of findings._track and findings.fold
        a, ids = 1_790_000_000, {s["mbox"] for s in self.w.sess}
        web, bill = self.get("web"), self.get("bill")
        self.assertEqual([(list(x["tr"]), [t["cs"] for t in x["tr"].values()]) for x in web + bill], [(["hq"], [2]), (["req"], [3]), (["req"], [4]), (["req"], [1])])
        for x in web + bill:
            self.assertEqual({q for q in FD.FD_THREADS if x[q]}, set(x["tr"]))
            for q, f in (("req", "af"), ("hq", "hf")):
                self.assertEqual(x[f] is not None, x[q] is not None)
                if x[q]:
                    self.assertEqual((set(x[q]), set(x[f]), set(x["tr"][q])), ({"at", "to"}, {"p", "f", "last", "part", "ok"}, {"got", "cs", "more"}))
                    self.assertTrue(x["first"] < x[q]["at"] < x["tr"][q]["got"] < a and x[q]["to"] in ids)
        self.assertEqual([(x["af"]["p"], x["af"]["f"], x["af"]["ok"]) for x in web[1:] + bill], [(0, 0, 0), (1, 0, a - 3 * 3600), (0, 1, 0)])
        self.assertEqual((web[0]["hf"]["p"], web[0]["hf"]["f"]), (0, 0))


if __name__ == "__main__":
    unittest.main()
