"""chouette/gate_rows.py: which recorded rows are a result of a gate that the project declares now, and since when none can be missing.
Tmp repos and evidence file; no live file, clock or git."""
import importlib.util
import json
import os
import shutil
import sys
import tempfile
import types
import unittest
from unittest import mock

from tests._load import ROOT, chouette, load

load()
GR = chouette("gate_rows")
EV = chouette("harness_evidence")
PL = chouette("pipeline")
HP = chouette("harness_plat")
PE = chouette("pl_eval")
FR = chouette("findings_runs")
SV = chouette("sess_verdict")
T0 = 1_700_000_000
FAST, FULL = "scripts/check.sh --fast", "scripts/check.sh --full"


def _hook(name):
    spec = importlib.util.spec_from_file_location(name + "_gr_t", os.path.join(ROOT, "hooks", name + ".py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


HG = _hook("evf_gate")
GUARD = _hook("pl_guard")


def check(ts, mode="fast", rc=0, **kw):
    return dict({"v": 1, "kind": "check", "ts": ts, "mode": mode, "head": "aaaaaaa", "dirty": False, "rc": rc,
                 "steps": [{"name": "tests", "rc": rc, "n": 9, "failed": int(rc != 0), "secs": 2.0}]}, **kw)


def gate(ts, g, res="pass", **kw):
    return dict({"v": 1, "kind": "gate", "ts": ts, "head": "aaaaaaa", "gk": [GR.gate_key(g)], "res": res}, **kw)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="chouette-gaterows-"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.f = os.path.join(self.tmp, "evidence.jsonl")
        for d in ("code", "data"):
            os.makedirs(os.path.join(self.tmp, d))
        for obj, k, v in ((EV, "EV_FILE", self.f), (PE, "EVAL_EV_FILE", self.f), (GUARD, "EV_FILE", self.f),
                          (PL, "CODE_DIR", os.path.join(self.tmp, "code")), (PL, "DATA_DIR", os.path.join(self.tmp, "data"))):
            p = mock.patch.object(obj, k, v)
            p.start()
            self.addCleanup(p.stop)
        self.repo = os.path.join(self.tmp, "repo")
        os.makedirs(os.path.join(self.repo, ".git"))

    def pipe(self, name, stages, root=None, **kw):
        d = os.path.join(root or self.repo, ".claude", "pipelines")
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, name + ".json"), "w", encoding="utf-8") as f:
            f.write(json.dumps(dict({"v": 1, "name": name, "stages": stages}, **kw)))

    def gates(self, **by):
        self.pipe("p", [{"title": t, "gate": g} for t, g in by.items()])

    def write(self, rows):
        with open(self.f, "w", encoding="utf-8") as f:
            f.write("".join(json.dumps(dict({"repo": self.repo}, **r)) + "\n" for r in rows))

    def view(self):
        return GR.view(self.repo)


class Keys(Base):
    def test_key_matches_hook(self):
        found = []
        for root, _ds, fs in os.walk(os.path.join(ROOT, ".claude", "pipelines")):
            for f in fs:
                if f.endswith(".json"):
                    with open(os.path.join(root, f), encoding="utf-8") as fh:
                        found += [s["gate"] for s in PL.dict_stages(json.load(fh)) if isinstance(s.get("gate"), str)]
        self.assertTrue(found)
        for g in found + ["npm test", "  make  test\n", "echo \uac80\uc99d", "x \ud800 y"]:
            self.assertEqual(GR.gate_key(g), HG.key(g), g)
            self.assertRegex(GR.gate_key(g), GR.GR_KEY.pattern)
        self.assertEqual(GR.GR_KEYS_MAX, HG.MAX_KEYS)

    def test_self_mode_matches_hook(self):
        # A gate that one side takes for a self-recording one and the other does not would never get a result
        r = os.path.join(self.tmp, "self")
        os.makedirs(os.path.join(r, "scripts"))
        open(os.path.join(r, "scripts", "evidence_rec.py"), "w", encoding="utf-8").close()
        hooks = os.path.join(ROOT, "hooks")
        with mock.patch.object(sys, "path", sys.path + [hooks]):
            for g in (FAST, "bash " + FULL, FAST + " && x", FAST + " | tail", "! " + FAST, "(" + FAST + ")", FAST + " > f", FAST + " &", "A=$X " + FAST,
                      FAST + "\nx", "`" + FAST + "`", "npm test", "timeout 600 " + FAST, "scripts/check.sh --faster",
                      "python3 scripts/arch_checks.py --verify --category security"):
                self.assertEqual(GR.self_mode(g) is not None, HG._self_recording(g, r), g)


class Rows(Base):
    def test_mode_rows(self):
        both = FAST + " && python3 x.py"
        self.gates(A=FAST, B=both, C="! " + FAST, D=FULL, E="bash " + FAST)
        self.write([check(T0), check(T0 + 1, "full", 1)])
        v = self.view()
        self.assertEqual(v["gates"], {"p": {t: GR.gate_key(g) for t, g in (("A", FAST), ("B", both), ("C", "! " + FAST), ("D", FULL), ("E", "bash " + FAST))}})
        self.assertEqual([(r["mode"], r["rc"], set(r["gk"])) for r in v["gate"]],
                         [("full", 1, {GR.gate_key(FULL)}), ("fast", 0, {GR.gate_key(FAST), GR.gate_key("bash " + FAST)})])

    def test_compound_gate_has_only_its_own_result(self):
        both = FAST + " && python3 x.py"
        self.gates(B=both)
        self.write([check(T0)])
        self.assertEqual(self.view()["gate"], [])
        self.write([check(T0), gate(T0 + 1, both, "fail")])
        self.assertEqual([(r["kind"], r["res"]) for r in self.view()["gate"]], [("gate", "fail")])

    def test_only_declared(self):
        self.gates(A="npm test", B=FAST)
        k = GR.gate_key("npm test")
        own = check(T0, "hook-test", gk=[k, "0" * 12, k.upper(), 5])
        self.write([own, check(T0 + 1, "hook-test"), check(T0 + 2, "hook-test", gk=["0" * 12]), check(T0 + 3, "hook-test", gk=k), check(T0 + 4, "hook-test", gk=[k + "0"]),
                    check(T0 + 5, "hook-test", rc=None, gk=[k]), check(T0 + 6, rc="0"), check(T0 + 7, v=2), check(0), check(T0 + 8, "hook-test", gk=["0" * 12] * 8 + [k]),
                    dict(check(T0 + 9, "ci"), kind="ci", gk=[k]), dict(check(T0 + 10, "hook-test"), kind="run", res="pass", src="sum", gk=[k]),
                    gate(T0 + 11, "make lint"), gate(T0 + 12, "npm test", "unknown"), gate(T0 + 13, "npm test", ["pass"]), gate(T0 + 14, "npm test", v=2),
                    gate(T0 + 15, "npm test", gk={}), gate(0, "npm test"), gate(T0 + 16, "npm test", repo="/other"),
                    gate(T0 + 17, "npm test", "fail", cmd="SECRET", rc=3, head="<b>")])
        v = self.view()
        self.assertEqual(v["gate_rerun"], [{"ts": float(T0 + 10), "res": "pass", "gk": [k]}])
        self.assertEqual(v["gate"], [{"kind": "gate", "ts": float(T0 + 17), "res": "fail", "head": "", "gk": [k]}, dict(EV._row(dict(own, repo=self.repo), {self.repo}), gk=[k])])

    def test_stage_list(self):
        self.pipe("odd", [{"title": "A", "gate": 5}, {"title": ["x"], "gate": "g"}, {"title": "B", "gate": "  "}, {"gate": "g"}, "s", {"title": "constructor", "gate": "g"},
                          {"title": "D", "gate": "one"}, {"title": "D", "gate": "two"}])
        sec = "python3 scripts/arch_checks.py --verify --last --category security"
        self.pipe("bi", [{"title": "S", "gate": "ours"}, {"title": "Sec", "gate": sec}], os.path.join(self.tmp, "code"), builtin=True)
        self.pipe("osv", [{"title": "S", "gate": "ours"}], os.path.join(self.tmp, "code"), builtin=True)
        self.pipe("mine", [{"title": "S", "gate": "theirs"}], os.path.join(self.tmp, "code"), builtin=True)
        self.pipe("plain", [{"title": "S", "gate": "not lent"}], os.path.join(self.tmp, "code"))
        self.pipe("mine", [{"title": "S", "gate": "own"}])
        with open(os.path.join(self.repo, ".claude", "pipelines", "broken.json"), "w", encoding="utf-8") as f:
            f.write("{")
        self.assertEqual(GR.stages(self.repo), {"bi": {"Sec": sec}, "mine": {"S": "own"}, "odd": {"constructor": "g", "D": "one"}})
        # In the repo that owns it, every gate of a built-in counts; elsewhere the row of a self-recording one still does (R1)
        self.assertEqual(GR.stages(os.path.join(self.tmp, "code"))["osv"], {"S": "ours"})
        self.write([check(T0, GR.self_mode(sec)), gate(T0 + 1, "ours")])
        self.assertEqual([(r["kind"], r["gk"]) for r in self.view()["gate"]], [("check", [GR.gate_key(sec)])])

    def test_rerun_rows(self):
        # F7: a run whose exit code was lost is no gate result (R1); it travels apart, whitelisted, outside the 60-row cap
        self.gates(A="npm test", B=FAST)
        k = GR.gate_key("npm test")
        run = lambda ts, res="pass", **kw: dict(check(ts, "hook-test", gk=[k]), **dict({"kind": "run", "res": res, "src": "sum"}, **kw))
        self.write([run(T0, cmd="SECRET"), run(T0 + 1, "fail", gk=["0" * 12, k]), run(T0 + 2, "unknown"), run(T0 + 3, src="none"), run(T0 + 4, gk=["0" * 12]), run(T0 + 5, gk=k),
                    run(T0 + 6, v=2), run(0), run(T0 + 7, repo="/other"), run(T0 + 8, mode="fast", gk=None)])
        v = self.view()
        self.assertEqual((v["gate"], v["gate_since"]), ([], 0))
        self.assertEqual(v["gate_rerun"], [{"ts": float(T0 + 1), "res": "fail", "gk": [k]}, {"ts": float(T0), "res": "pass", "gk": [k]}])
        self.write([x for i in range(GR.GR_MAX) for x in (gate(T0 + 2 * i, "npm test"), run(T0 + 2 * i + 1))])
        v = self.view()
        self.assertEqual((len(v["gate"]), len(v["gate_rerun"]), v["gate_since"]), (GR.GR_MAX, GR.GR_MAX, 0))

    def test_broken_file_is_skipped(self):
        # F1: one file that cannot be read or sent must not take the other gates, the evidence or the commits with it
        self.gates(A="npm test")
        self.pipe("sur", [{"title": "\ud800", "gate": "x"}, {"title": "Ok", "gate": "y \ud800"}])
        for root in (self.repo, os.path.join(self.tmp, "data")):
            os.makedirs(os.path.join(root, ".claude", "pipelines"), exist_ok=True)
            with open(os.path.join(root, ".claude", "pipelines", "deep.json"), "w", encoding="utf-8") as f:
                f.write("[" * 50000)
        self.assertEqual(GR.stages(self.repo), {"p": {"A": "npm test"}, "sur": {"Ok": "y \ud800"}})
        self.write([check(T0), gate(T0 + 1, "npm test")])
        with mock.patch.object(HP, "_proj_ok", lambda p: True), mock.patch.object(EV, "_git_log", lambda r: ""):
            b = HP.harness_evidence_only(self.repo)[1]
            self.assertEqual((len(b["evidence"]), len(b["gate"])), (1, 1))
            json.dumps(b, ensure_ascii=False).encode("utf-8")
            with mock.patch.object(GR, "view", side_effect=RecursionError):
                b2 = HP.harness_evidence_only(self.repo)[1]
        self.assertEqual(b2, dict(b, gates={}, gate=[], gate_rerun=[], gate_since=0))

    def test_edited_gate_starts_anew(self):
        self.gates(A="npm test")
        self.write([gate(T0, "npm test")])
        self.assertEqual(len(self.view()["gate"]), 1)
        self.gates(A="npm test -- --ci")
        self.assertEqual(self.view()["gate"], [])

    def test_evidence_reply(self):
        self.gates(A="npm test")
        self.write([check(T0), gate(T0 + 1, "npm test")])
        with mock.patch.object(HP, "_proj_ok", lambda p: True), mock.patch.object(EV, "_git_log", lambda r: ""):
            code, b = HP.harness_evidence_only(self.repo)
        self.assertEqual((code, set(b)), (200, {"ok", "evidence", "commits", "gates", "gate", "gate_rerun", "gate_since"}))
        self.assertEqual([r["kind"] for r in b["evidence"]], ["check"])   # the Timeline «More» summary counts these
        self.assertNotIn("npm test", json.dumps(b))
        with mock.patch.object(HP, "_proj_ok", lambda p: False), mock.patch.object(HP, "_wt_main", lambda p: ""):
            self.assertEqual(HP.harness_evidence_only(self.repo)[0], 400)


class Since(Base):
    def test_since(self):
        self.gates(A="npm test")
        self.write([])
        self.assertEqual(self.view()["gate_since"], 0)
        self.write([gate(T0 + i, "npm test") for i in range(GR.GR_MAX)])
        v = self.view()
        self.assertEqual((len(v["gate"]), v["gate_since"]), (GR.GR_MAX, 0))        # exactly the cap: nothing was left out
        self.write([gate(T0 + i, "npm test") for i in range(GR.GR_MAX + 1)])
        v = self.view()
        self.assertEqual((len(v["gate"]), v["gate"][0]["ts"], v["gate_since"]), (GR.GR_MAX, T0 + GR.GR_MAX, T0 + 1))   # the newest stay
        # The writer cut this repo (EV_KEEP rows left): rows of another kind count too, also `gate` rows of a gate no longer declared
        self.write([gate(T0 + i, "old gate") for i in range(EV.EV_KEEP)])
        v = self.view()
        self.assertEqual((v["gate"], v["gate_since"]), ([], T0))


class Blind(Base):
    def test_other_readers_blind(self):
        self.gates(A=FAST, B="npm test")
        base = [check(T0 + 10 * i, rc=i % 2) for i in range(6)] + [check(T0 + 100, "hook-test"), dict(check(T0 + 110, "ci"), kind="ci"),
                                                                   dict(check(T0 + 120, "hook-test"), kind="run", res="fail", src="sum")]
        more = []
        for i, r in enumerate(base):
            more += [dict(r, gk=[GR.gate_key("npm test")]), gate(r["ts"] + 1, "npm test", "fail" if i % 2 else "pass"), gate(r["ts"] + 2, FAST, "fail")]
        flow = types.SimpleNamespace(DATA_DIR=self.tmp)
        bare = lambda d: {k: v for k, v in d.items() if k != "gk"}

        def read():
            p = EV.parsed(self.f)
            return [EV.scan(self.repo), EV.recent(self.repo, 60), EV.run_rows(self.repo), [bare(d) for d in PE._ev_rows(self.repo)], PE.flaky_modes(self.repo, T0 + 200),
                    GUARD._ev_rows(flow, {self.repo}), {k: FR._cells(v) for k, v in FR._by_repo(p).items()}, SV._rows([self.repo], {})]
        self.write(base)
        was = read()
        self.assertTrue(all(was[i] for i in (0, 1, 2, 3, 5, 6, 7)))
        self.write(more)
        self.assertEqual(read(), was)
        v = self.view()
        self.assertEqual((len([r for r in v["gate"] if r["kind"] == "gate"]), len(v["gate_rerun"])), (2 * len(base), 1))   # base's run row now names a gate


if __name__ == "__main__":
    unittest.main()
