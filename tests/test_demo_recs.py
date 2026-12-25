"""Demo `GET /api/pipelines/recs` (chouette/demo_http.py demo_recs): the reply keys of the real route, synthetic values only."""
import re
import unittest
from urllib.parse import quote

from tests._load import chouette

KEYS = {"ok", "now", "ready", "days", "n", "steps", "key", "mode", "ig", "have", "draft"}   # = work_recs reply
KINDS = {"test", "build", "lint", "live", "review", "explore", "agent", "skill"}


class _U:
    def __init__(self, q=""):
        self.query = q


class DemoRecs(unittest.TestCase):
    def setUp(self):
        self.demo = chouette("demo")
        self.w = self.demo.World(anchor=1_790_000_000, page_build="abc123def456", now=1_790_000_000)

    def get(self, proj):
        return self.demo.respond(self.w, "/api/pipelines/recs", _U("proj=" + quote(proj)))

    def test_demo_shape(self):   # R1
        out = {k: self.get(self.w.by[k]["cwd"]) for k in ("web", "bill", "inv")}
        for k, (code, v) in out.items():
            self.assertEqual((code, set(v), v["ready"], v["ig"]), (200, KEYS, True, False), k)
            for s in v["steps"]:
                self.assertEqual(set(s), {"k", "name", "n"})
                self.assertIn(s["k"], KINDS)
                self.assertTrue(5 <= s["n"] <= v["n"] and s["n"] >= 0.4 * v["n"])   # = the server's «frequent» rule
                self.assertEqual(bool(s["name"]), s["k"] in ("agent", "skill"))
            if v["draft"]:
                self.assertTrue(re.fullmatch("[0-9a-f]{16}", v["key"]))
                self.assertEqual(set(v["draft"]), {"name", "stages", "gate"})
                self.assertTrue(re.fullmatch("[a-z0-9-]{1,40}", v["draft"]["name"]) and all(set(s) == {"title", "agent"} for s in v["draft"]["stages"]))
        web, bill, inv = (out[k][1] for k in ("web", "bill", "inv"))
        self.assertEqual([web["mode"], bill["mode"], inv["mode"]], ["link", "new", ""])
        self.assertEqual((len(web["steps"]), len([s for s in web["steps"] if s["name"]])), (3, 1))   # two kinds, one name
        self.assertEqual((inv["steps"], inv["key"], inv["draft"], web["draft"]), ([], "", None, None))
        self.assertLessEqual(web["have"]["stages"], 4)   # change + check = 2 needed; 5 or more would be «light»

    def test_demo_have_matches_the_canvas(self):   # R2: the strip names a pipeline the demo canvas really shows, with its stage count
        web = self.w.by["web"]["cwd"]
        have = self.get(web)[1]["have"]
        _code, d = self.demo.respond(self.w, "/api/pipelines", _U("proj=" + quote(web)))
        p = next(x for x in d["pipelines"] if x["name"] == have["name"])
        self.assertEqual((have["title"], have["stages"]), (p["title"], len(p["stages"])))
        self.assertEqual(self.demo.respond(self.w, "/api/pipelines", _U("proj=" + quote(self.w.by["bill"]["cwd"])))[1]["pipelines"], [])

    def test_unknown_project(self):
        self.assertEqual(self.get("/nowhere")[0], 400)


if __name__ == "__main__":
    unittest.main()
