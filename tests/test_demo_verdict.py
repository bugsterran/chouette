"""Demo `GET /api/session/verdict` (chouette/demo_http.py demo_verdict): the reply keys of the real route, and only states the
server rule could give for the rest of the demo data (file history, evidence rows, shells, pipeline runs)."""
import unittest
from urllib.parse import quote

from tests._load import chouette

A = 1_790_000_000
STATES = {"pass", "fail", "unk", "none", "gate", "gfail"}


class _U:
    def __init__(self, q=""):
        self.query = q


class DemoVerdict(unittest.TestCase):
    def setUp(self):
        self.demo = chouette("demo")
        self.w = self.demo.World(anchor=A, page_build="abc123def456", now=A)
        code, self.d = self.demo.respond(self.w, "/api/session/verdict", _U())
        self.assertEqual(code, 200)
        self.row = {k: self.d["rows"].get(s["sid"]) for k, s in self.w.by.items()}

    def get(self, path, q=""):
        return self.demo.respond(self.w, path, _U(q))[1]

    def edits(self, k, newest=max):
        """Newest edit time per file of session `k`, read from the demo file history; `newest=list` = all of them."""
        sid, out = self.w.by[k]["sid"], {}
        for f in self.get("/api/filehist")["files"]:
            ts = [e["t"] for e in self.get("/api/filehist/file", "path=" + quote(f["p"]))["edits"] if e["sid"] == sid]
            if ts:
                out[f["rel"]] = newest(ts)
        return out

    def test_demo_shape_matches_server(self):   # R1
        self.assertEqual((set(self.d), self.d["ok"], self.d["ready"]), ({"ok", "ready", "rows", "runs"}, True, True))
        cc = {s["sid"] for s in self.w.state()["sessions"] if s["plat"] in ("", "cc")}
        self.assertLessEqual(set(self.d["rows"]) | set(self.d["runs"]), cc)
        for v in self.d["rows"].values():
            self.assertEqual(set(v), {"st", "n", "nf", "at", "after", "tfiles", "tmore", "tfrom"})
            self.assertIn(v["st"], STATES)
            self.assertIs(type(v["tmore"]), bool)
            for key in ("n", "nf", "at", "after", "tfiles", "tfrom"):
                self.assertIn(type(v[key]), (int, type(None)), key)
            self.assertEqual((v["at"] is None, v["after"] is None), (v["st"] == "none",) * 2)
            if v["st"] in ("unk", "none"):
                self.assertEqual((v["n"], v["nf"]), (None, None))
        self.assertEqual({k: v and (v["st"], v["n"], v["nf"], v["after"]) for k, v in self.row.items()},
                         {"web": ("pass", 214, 0, 2), "cart": ("fail", 87, 2, 1), "inv": ("unk", None, None, 0),
                          "bill": ("none", None, None, None), "docs": None, "search": None})
        self.assertEqual({k: (v["tfiles"], v["tmore"], v["tfrom"]) for k, v in self.row.items() if v},
                         {"web": (1, False, 231), "cart": (None, False, None), "inv": (None, False, None), "bill": (None, False, None)})

    def test_edits_match_the_file_history(self):   # R1: `after` is recounted from the file history of the same demo
        for k, v in self.row.items():
            ed = self.edits(k)
            if v is None:
                self.assertTrue(all(p.endswith(".md") for p in ed), k)   # documents only, or nothing
                continue
            self.assertTrue(ed, k)
            if v["at"] is not None:
                self.assertEqual(v["after"], sum(t > v["at"] for t in ed.values()), k)

    def test_results_fit_the_evidence(self):   # R2
        ev = self.get("/api/harness", "proj=" + quote(self.w.by["web"]["cwd"]))["evidence"]
        r = max((x for x in ev if x["kind"] in ("check", "run")), key=lambda x: x["ts"])
        self.assertEqual((r["kind"], r["res"], r["ts"], r["steps"][0]["n"]), ("run", "pass", self.row["web"]["at"], self.row["web"]["n"]))
        st = {s["sid"]: s for s in self.w.state()["sessions"]}
        shell = st[self.w.by["inv"]["sid"]]["bgs"][0]   # a test still running in the background: no result past the grace time
        self.assertIn("pytest", shell["lab"])
        self.assertEqual(self.row["inv"]["at"], A - shell["min"] * 60)
        self.assertGreater(A - self.row["inv"]["at"], chouette("sess_verdict").SV_LATE_S)

    def test_finished_run_without_a_gate(self):   # R3
        sid = self.w.by["web"]["sid"]
        ended = [q for r in self.w.pl_runs("web") for q in [r] + r.get("past", []) if q["end"]]
        self.assertEqual(self.d["runs"], {sid: [[q["rid"], "none", sum(t > q["end"] + 60 for t in self.edits("web").values())] for q in ended]})
        self.assertTrue(ended[0]["name"] == "release-check" and len(ended) == 2)
        # A gate row inside a window reads «none» only if another session owns it: here the cart worktree session that ended just after
        ev = self.get("/api/harness/evidence")["evidence"]
        inside = [x["ts"] for x in ev for q in ended if q["t0"] - 5 <= x["ts"] <= q["end"] + 60]
        other = next(r for r in self.get("/api/sessions/recent")["rows"] if "cart-rounding" in r["cwd"])
        self.assertNotIn(other["sid"], {s["sid"] for s in self.w.sess})
        self.assertTrue(all(0 <= other["endedAt"] - t <= 900 for t in inside), inside)

    def test_server_rule_gives_the_demo_reply(self):   # R1 R2 R3: sess_verdict.verdicts() over the same demo data
        repo = {k: self.demo.REPOS[s["repo"]][0] for k, s in self.w.by.items()}
        sid, m = {k: s["sid"] for k, s in self.w.by.items()}, 60
        fail = lambda ago, n, nf: {"kind": "run", "ts": A - ago * m, "mode": "hook-test", "res": "fail",
                                   "steps": [{"name": "test", "n": n, "failed": nf, "secs": None}]}
        acme = [r for r in self.get("/api/harness", "proj=" + quote(repo["web"]))["evidence"] if r["kind"] in ("check", "run")]
        cart, bill = fail(46, 87, 2), fail(156, 88, 1)   # bill = the failure in the demo «Findings», run by the invoice session
        start = lambda r: r["ts"] - sum(x["secs"] or 0 for x in r["steps"]) - 5
        old = [r for r in acme if A - r["ts"] > 155 * m]   # before the web session's own runs: the ended cart session
        log = [(sid["web"], [r for r in acme if r not in old], []), (sid["cart"], [cart], [A - 21]),   # its interrupted test call
               (sid["inv"], [bill], [A - 16 * m]), ("ended", old, [])]
        log = [{"sid": x, "steps": sorted([start(r), "t"] for r in rs) + [[t, "t"] for t in more],
                "commits": [(A - 180 * m, repo["web"])] if x == "ended" else []} for x, rs, more in log]
        sess = {sid[k]: {"repos": {repo[k]}, "runs": [(q["rid"], q["t0"], q["end"], repo[k]) for r in self.w.pl_runs(k)
                                                     for q in [r] + r.get("past", []) if q["end"]]} for k in sid}
        for k in sid:
            sess[sid[k]]["tests"] = [(repo[k], p, "", t, t, True) for p, ts in self.edits(k, list).items() for t in ts if chouette("sess_verdict").is_test(p)]
        rows, runs = chouette("sess_verdict").verdicts({sid[k]: {(repo[k], p): t for p, t in self.edits(k).items()} for k in sid}, log,
                                                       {repo["web"]: (acme + [cart], 0), repo["bill"]: ([bill], 0)}, sess, A)
        self.assertEqual((rows, runs), (self.d["rows"], self.d["runs"]))


if __name__ == "__main__":
    unittest.main()
