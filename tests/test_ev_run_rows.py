"""Evidence `run` rows (exit code lost, hooks/ev_hook.py): shown by the harness list only, whitelisted, and the per-repo read floor.
`EV_FILE`, clocks and git are patched; no live files."""
import importlib.util
import json
import os
import shutil
import tempfile
import unittest
from unittest import mock

from tests._load import ROOT, load, chouette
from tests import test_pl_outcome as tpo   # module import: its classes must not be collected twice

load()
EV = chouette("harness_evidence")
HP = chouette("harness_plat")
HF = chouette("harness_flow")
HC = chouette("harness_cost")
TR = chouette("harness_trail")
PE = chouette("pl_eval")
OC = chouette("pl_outcome")
ST = chouette("pl_outcome_store")
T = tpo.P
NOW = T + 3600
STORE = os.path.join(ROOT, "hooks", "evf_store.py")


def _check(repo, ts, rc, **kw):
    return dict({"v": 1, "kind": "check", "ts": ts, "mode": "fast", "repo": repo, "head": "aaaaaaa", "dirty": False, "rc": rc,
                 "steps": [{"name": "tests", "rc": rc, "n": 9, "failed": int(rc != 0), "secs": 2.0}]}, **kw)


def _run(repo, ts, res="pass", src="sum", n=9, failed=0, skip=1, **kw):
    return dict({"v": 1, "kind": "run", "ts": ts, "mode": "fast", "repo": repo, "head": "aaaaaaa", "dirty": None, "res": res, "src": src,
                 "steps": [{"name": "test", "n": n, "failed": failed, "skip": skip, "secs": 700}]}, **kw)


class _Base(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="chouette-evrun-"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.repo = os.path.join(self.tmp, "repo")
        os.makedirs(self.repo)
        self.f = os.path.join(self.tmp, "evidence.jsonl")
        self.patch(EV, "EV_FILE", self.f)

    def patch(self, obj, k, v):
        p = mock.patch.object(obj, k, v)
        p.start()
        self.addCleanup(p.stop)

    def write(self, rows):
        with open(self.f, "w", encoding="utf-8") as f:
            f.write("".join((r if isinstance(r, str) else json.dumps(r)) + "\n" for r in rows))


class Readers(_Base):
    def setUp(self):
        super().setUp()
        for obj, k, v in ((HF, "HF_DIR", os.path.join(self.tmp, "plmark")), (HF, "_now", lambda: NOW), (HF, "_diff", lambda *a: ([], 0, 0)),
                          (HC, "_now", lambda: NOW), (HC, "_policy", lambda proj: None), (PE, "EVAL_EV_FILE", self.f),
                          (ST, "OC_EVAL_DIR", os.path.join(self.tmp, "eval")), (ST, "_now", lambda: NOW), (OC, "_now", lambda: NOW),
                          (OC, "_git", tpo.Git([("a" * 40, int(T - 30), ["a.py"])] + tpo.FILL)), (TR, "_git", tpo.TrGit()), (TR, "_now", lambda: NOW),
                          (HP.sec_runtime, "view", lambda d, now: {})):
            self.patch(obj, k, v)
        d = os.path.join(self.tmp, "eval", OC.repo_key(self.repo))
        os.makedirs(d)
        with open(os.path.join(d, "runs.jsonl"), "w", encoding="utf-8") as f:
            f.write(json.dumps(tpo.BASE) + "\n")

    def readings(self):
        for c in (TR._TR_CACHE, OC._OC_MEMO, HF._HF_CACHE):
            c.clear()
        rows, floor = EV.scan(self.repo)
        run = {"sid": "a" * 12, "name": tpo.N, "t0": T - 100, "t1": T + 10, "end": T + 10, "deny": 0, "dl": [], "lb": [],
               "st": {"build": {"s": "done", "t0": T - 100, "t1": T + 10, "n": 1}}}
        pipe = {"stages": [{"title": "gate", "gate": "bash scripts/check.sh --fast"}]}
        res = HP._results(self.repo)
        return {"recent": EV.recent(self.repo), "route": HP.harness_evidence.recent(self.repo, 60), "scan": (rows, floor),
                "flow": HF.flow(self.repo, rows, {}, runs=[run], floor=floor, commits=[]), "trail": TR.trail(rows, self.repo),
                "report": res["report"], "cost": HC.cost(self.repo, runs=[], stops=[], hook={"n": 0, "rows": []}),
                "outcome": OC.outcome(self.repo, tpo.N, ["review"], fix=[]), "flaky": PE.flaky_modes(self.repo, NOW),
                "agree": PE.gate_agreement(pipe, self.repo, NOW, "aaaaaaa")}

    def test_no_reader_counts_run(self):
        checks = [_check(self.repo, T - 50, 1), _check(self.repo, T, 0), _check(self.repo, T + 5, 0, mode="full")]
        self.write(checks)
        want = self.readings()
        self.assertEqual(want["report"]["counts"]["caught"], 1)   # the readings are not empty
        self.assertEqual((want["flaky"], want["outcome"]["result"]["n"], want["cost"]["gate_ms"]), (["fast"], 1, 6000))
        # Same mode and head, older than, between and newer than the checks; a hostile `rc` too.
        runs = [_run(self.repo, T - 900, "fail", failed=2), _run(self.repo, T - 20), _run(self.repo, T + 6, "fail", failed=3, mode="full"),
                _run(self.repo, T + 7, "unknown", "none", None, None, None), _run(self.repo, T + 8, rc=1), _run(self.repo, T + 9, rc=0, dirty=False)]
        self.write(sorted(checks + runs, key=lambda r: r["ts"]))
        self.assertEqual(len(EV.run_rows(self.repo)), 6)
        got = self.readings()
        for k in want:
            self.assertEqual(got[k], want[k], k)

    def test_list_shows_both_kinds_newest_first(self):
        self.write([_check(self.repo, T - 50, 1), _run(self.repo, T - 40), _check(self.repo, T, 0), _run(self.repo, T + 1, "unknown", "none")])
        ev = HP._results(self.repo)["evidence"]
        self.assertEqual([(r["kind"], r["ts"]) for r in ev], [("run", T + 1), ("check", T), ("run", T - 40), ("check", T - 50)])
        self.write([_check(self.repo, T, 0)] + [_run(self.repo, T + i) for i in range(1, 50)])
        self.assertEqual(len(HP._results(self.repo)["evidence"]), 30)


class Whitelist(_Base):
    def test_api_whitelist(self):
        x = "SENTINEL"
        st = {"name": "test", "n": 4, "failed": 1, "skip": 0, "secs": None, "out": x, "rc": 0, "test": x}
        self.write([_run(self.repo, T, "fail", cmd=x, out=x, stdout=[x], steps=[st, {"name": x, "n": 1}, x, None]),
                    _run(self.repo, T + 1, x, x, x, x, x, mode=x, head=x), _check(self.repo, T + 2, 0, cmd=x, steps=[dict(st, rc=0)])])
        self.patch(HP.harness_trail, "report", lambda *a, **k: {"counts": {}})
        self.patch(HP.harness_flow, "guards", lambda proj, runs=None: {})
        self.patch(HP.sec_runtime, "view", lambda d, now: {})
        chk, bad, ok = HP._results(self.repo)["evidence"]
        self.assertNotIn(x, json.dumps([chk, bad, ok]))
        self.assertEqual(ok, {"kind": "run", "ts": T, "mode": "fast", "head": "aaaaaaa", "dirty": None, "src": "sum", "res": "fail",
                              "steps": [{"name": "test", "n": 4, "failed": 1, "skip": 0, "secs": None}]})
        self.assertEqual((bad["res"], bad["src"], bad["mode"], bad["head"]), ("unknown", "none", "", ""))
        self.assertEqual(bad["steps"][0], {"name": "test", "n": None, "failed": None, "skip": None, "secs": 700.0})
        self.assertEqual(chk["steps"], [{"name": "test", "rc": 0, "n": 4, "failed": 1, "secs": 0.0, "skip": 0}])

    def test_zero_mark(self):
        """Only the exact mark of the hook passes, and only on a green step without counts."""
        def step(rc=0, **kw):
            return dict({"name": "test", "rc": rc, "n": 0, "failed": 0, "secs": 1}, **kw)
        steps = [step(zero=True), step(), step(zero=1), step(zero="SENTINEL"), step(1, zero=True), step(zero=True, n=3), step(zero=True, failed=1)]
        self.write([_check(self.repo, T, 0, steps=steps)])
        got = EV.scan(self.repo)[0][0]["steps"]
        self.assertEqual([s.get("zero") for s in got], [True] + [None] * 6)
        self.assertNotIn("SENTINEL", json.dumps(got))

    def test_unknown_stays_unknown(self):
        self.write([_run(self.repo, T, "unknown", "none", None, None, None), _run(self.repo, T + 1, "pass", "none"), _run(self.repo, T + 2, ["pass"])])
        rows = EV.run_rows(self.repo)
        self.assertEqual([r["res"] for r in rows], ["unknown"] * 3)   # no summary read = never a pass
        self.assertTrue(all("rc" not in r for r in rows))
        self.assertEqual((rows[-1]["steps"][0]["n"], rows[-1]["steps"][0]["failed"]), (None, None))


class Floor(_Base):
    """Rows of synthetic repos (/r/…): folders under the temp dir share one cap group."""
    def rows(self, repo, n, t0=1000, **kw):
        return [_run(repo, t0 + i, **kw) for i in range(n)]

    def floor(self, repo):
        self.patch(EV.gitinfo, "_git_root", lambda p: "")
        return EV.scan(repo)[1]

    def path(self, *p):
        return os.path.realpath(os.path.join(os.sep, "r-chouette", *p))

    def test_floor_is_per_repo(self):
        a, b = self.path("a"), self.path("b")
        self.write([_check(b, 10, 0)] + self.rows(a, EV.EV_KEEP) + [_check(b, 9000, 0)])
        self.assertEqual((self.floor(a), self.floor(b)), (1000, 0.0))   # a may have been cut, b was not
        self.assertEqual([r["ts"] for r in EV.scan(b)[0]], [9000, 10])
        self.write(self.rows(a, EV.EV_KEEP - 1))
        self.assertEqual(self.floor(a), 0.0)

    def test_floor_by_bytes(self):
        a = self.path("a")
        big = self.rows(a, 41, pad="x" * 3900)
        self.write(big)
        self.assertGreaterEqual(os.path.getsize(self.f), EV.EV_FULL_BYTES)
        self.assertEqual(self.floor(a), 1000)
        self.write(big[:30])
        self.assertEqual(self.floor(a), 0.0)

    def test_floor_when_repos_were_dropped(self):
        many = [_check(self.path("m%d" % i), 100 + i, 0) for i in range(EV.EV_REPOS_MAX)]
        self.write(many + [_check(self.path("m0"), 900, 0)])
        self.assertEqual(self.floor(self.path("m0")), 100)
        self.assertEqual(self.floor(self.path("gone")), 101)   # no rows left: dropped before the least recent kept repo wrote
        self.write(many[1:])
        self.assertEqual(self.floor(self.path("gone")), 0.0)

    def test_worktree_and_temp_groups(self):
        a, wt = self.path("a"), self.path("a", ".claude", "worktrees", "w1")
        self.write([_check(a, 5, 0)] + self.rows(wt, EV.EV_KEEP))
        self.assertEqual((self.floor(a), self.floor(wt)), (5, 5))   # one group: the worktree's rows can push the main repo's out
        self.assertEqual(EV._group(wt), a)
        self.assertEqual(EV._group(os.path.join(self.tmp, "x")), EV._group(os.path.join(self.tmp, "y")))

    def test_caps_match_reader(self):
        if not os.path.exists(STORE):
            self.skipTest("hooks/evf_store.py is not there yet")
        spec = importlib.util.spec_from_file_location("evf_store_t", STORE)
        st = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(st)
        for k in ("EV_KEEP", "EV_KEEP_BYTES", "EV_LINE_MAX", "EV_REPOS_MAX"):
            self.assertEqual(getattr(st, k), getattr(EV, k), k)
        self.assertLessEqual((EV.EV_REPOS_MAX + 1) * st.EV_CAP_BYTES, EV.EV_READ_MAX)   # the largest file is read whole


class StepWord(unittest.TestCase):
    def test_only_fail_under_exit_0_is_kept(self):
        base = {"name": "test", "rc": 0, "n": 0, "failed": 0, "secs": 1}
        self.assertEqual(EV._step(dict(base, res="fail"))["res"], "fail")
        for d in (dict(base, res="pass"), dict(base, res="x y"), dict(base, res=["fail"]), dict(base, res="fail", rc=1), dict(base, res="fail", rc=None), base):
            self.assertNotIn("res", EV._step(d), d)


class Runner(unittest.TestCase):
    def test_runner_whitelist(self):   # R1
        """One word of the list stays, in both step shapes; the hook that writes it has the same list."""
        chk, run = {"name": "test", "rc": 0, "n": 3, "failed": 0, "secs": 1}, {"name": "test", "n": 3, "failed": 0, "skip": 0, "secs": 1}
        for read, st in ((EV._step, chk), (EV._run_step, run)):
            for w in EV.EV_RUNNERS:
                self.assertEqual(read(dict(st, runner=w)), dict(read(st), runner=w))
            for junk in ("npm test /w/x", "Jest", "", None, 1, True, ["jest"], {"jest": 1}):
                self.assertEqual(read(dict(st, runner=junk)), read(st), junk)
            self.assertNotIn("runner", read(st))
        for steps, want in (([dict(chk, runner="jest")], "jest"), ([chk], ""), ([dict(chk, runner="SENTINEL")], ""), ([], ""), (None, ""), ([None, 3], ""),
                            ([dict(chk, name="lint", runner="jest")], ""), ([dict(chk, name="arch"), dict(chk, name="tests", runner="go")], "go")):
            self.assertEqual(EV.runner_of(steps), want, steps)
        spec = importlib.util.spec_from_file_location("evf_cmd_t", os.path.join(ROOT, "hooks", "evf_cmd.py"))
        m = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(m)
        self.assertEqual(getattr(m, "RUNNERS", None), EV.EV_RUNNERS)

    def test_other_runner(self):   # R2, R3
        got = [(a, b) for a in ("", "jest", "pytest") for b in ("", "jest", "pytest") if EV.other_runner(a, b)]
        self.assertEqual(got, [("jest", "pytest"), ("pytest", "jest")])


class Demo(unittest.TestCase):
    def test_one_row_of_each_result(self):
        DT = chouette("demo_tools")
        runs = [r for r in DT._demo_harness(NOW, "/api/harness")[1]["evidence"] if r["kind"] == "run"]
        self.assertEqual(sorted(r["res"] for r in runs), ["fail", "pass", "pass", "unknown"])
        self.assertTrue(all("rc" not in r for r in runs))
        self.assertEqual({r["kind"] for r in DT._demo_pl_evidence(NOW)["evidence"]}, {"check"})


class Memo(_Base):
    def test_parsed_once_per_change(self):
        calls, real = [], EV._parse
        self.patch(EV, "_parse", lambda raw, cut: calls.append(len(raw)) or real(raw, cut))
        self.patch(PE, "EVAL_EV_FILE", self.f)
        self.write([_check(self.repo, T, 0)])
        EV.scan(self.repo), EV.recent(self.repo), EV.run_rows(self.repo), PE.flaky_modes(self.repo, NOW)
        self.assertEqual(len(calls), 1)
        with open(self.f, "a", encoding="utf-8") as f:
            f.write(json.dumps(_run(self.repo, T + 1)) + "\n")
        self.assertEqual((len(EV.run_rows(self.repo)), len(calls)), (1, 2))
        tmp = self.f + ".tmp"   # a cut replaces the file: new inode
        shutil.copy(self.f, tmp)
        os.replace(tmp, self.f)
        EV.scan(self.repo)
        self.assertEqual(len(calls), 3)
        os.remove(self.f)
        self.assertEqual((EV.scan(self.repo), EV.run_rows(self.repo)), (([], 0.0), []))

    def test_rows_are_copies(self):
        self.write([_check(self.repo, T, 0)])
        EV.scan(self.repo)[0][0]["steps"][0]["rc"] = 9
        self.assertEqual(EV.scan(self.repo)[0][0]["steps"][0]["rc"], 0)


if __name__ == "__main__":
    unittest.main()
