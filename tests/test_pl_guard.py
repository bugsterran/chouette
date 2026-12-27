"""Hook hooks/pl_guard.py (via hooks/pl_flow.py): pipeline guards. Tmp dirs only, fixed clock, no live files."""
import importlib.util
import io
import json
import os
import re
import shutil
import tempfile
import unittest
from unittest import mock

from tests._load import chouette   # noqa: F401  (sets MAILBOX_DIR to a tmp dir before any import)
from tests._plflow import merged, own
from chouette import pipeline_schema

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _mod(name, rel):
    spec = importlib.util.spec_from_file_location(name, os.path.join(_ROOT, rel))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


H = _mod("pl_flow_guard_t", "hooks/pl_flow.py")
G = _mod("pl_guard_t", "hooks/pl_guard.py")

N = "chouette-change"
SID = "sess-0002"
PIPE = {"v": 1, "name": N, "guards": {"requireGates": ["검증"], "maxLoopBacks": 1}, "stages": [
    {"title": "설계", "agent": "chouette-designer"},
    {"title": "구현", "agent": "chouette-implementer", "gate": "scripts/check.sh --fast"},
    {"title": "검증", "agent": "chouette-verifier", "gate": "scripts/check.sh --full", "onFail": {"goto": "구현", "max": 2}},
    {"title": "리뷰", "agent": "chouette-reviewer"}]}


class Guard(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)
        self.proj = os.path.join(self.tmp, "proj")
        os.makedirs(os.path.join(self.proj, ".git"))
        os.makedirs(os.path.join(self.proj, ".claude", "pipelines"))
        self.pipe(PIPE)
        self.marks = os.path.join(self.tmp, "plmark")
        os.makedirs(self.marks)
        self.evf = os.path.join(self.tmp, "evidence.jsonl")
        self.t = 1000.0
        for k, v in (("MARK_DIR", self.marks), ("CONFIG_PATH", os.path.join(self.tmp, "cfg.json")), ("_now", lambda: self.t),
                     ("CLAUDE_DIR", os.path.join(self.tmp, "u")), ("HOME_DIR", self.tmp),
                     ("DIRS_DIR", os.path.join(self.tmp, "plbrief")), ("DATA_DIR", self.tmp)):
            p = mock.patch.object(own(H, k), k, v)
            p.start()
            self.addCleanup(p.stop)
        p = mock.patch.object(G, "EV_FILE", self.evf)
        p.start()
        self.addCleanup(p.stop)

    def pipe(self, body):
        with open(os.path.join(self.proj, ".claude", "pipelines", N + ".json"), "w", encoding="utf-8") as f:
            f.write(body if isinstance(body, str) else json.dumps(body, ensure_ascii=False))

    def runs(self, st, cur="리뷰", loops=None, **kw):
        r = dict(own(H, "_new_run")._new_run(self.proj, 900.0), proj=self.proj, cur=cur, st=st, t1=990.0, loops=loops or {}, **kw)
        with open(os.path.join(self.marks, SID + ".runs.json"), "w", encoding="utf-8") as f:
            json.dump({"v": 1, "runs": {N: r}}, f, ensure_ascii=False)

    def ev(self, *rows):
        with open(self.evf, "w", encoding="utf-8") as f:
            for r in rows:
                f.write((r if isinstance(r, str) else json.dumps(dict({"v": 1, "kind": "check", "repo": os.path.realpath(self.proj)}, **r))) + "\n")

    def bash(self, cmd="git commit -m x", desc="commit"):
        return {"hook_event_name": "PreToolUse", "tool_name": "Bash", "session_id": SID, "cwd": self.proj,
                "tool_input": {"command": cmd, "description": desc}}

    def check(self, e):
        return G.check("cc", e, merged(H))

    DONE = {"검증": {"s": "done", "t0": 900.0, "p0": 940.0, "t1": 960.0, "n": 1}}

    def test_commit_denied_without_evidence(self):
        self.runs(self.DONE)
        why = self.check(self.bash())
        self.assertIn("검증", why)
        self.assertIn("no full evidence", why)

    def test_commit_from_powershell_tool_denied(self):
        self.runs(self.DONE)
        e = dict(self.bash(), tool_name="PowerShell")
        self.assertIn("no full evidence", self.check(e))

    def test_commit_allowed_with_rc0_after_pass_start(self):
        self.runs(self.DONE)
        self.ev({"ts": 950, "mode": "full", "rc": 0})
        self.assertIsNone(self.check(self.bash()))
        self.assertIsNone(self.check(self.bash("git -C %s commit -m x" % self.proj)))

    def test_commit_denied_later_failure(self):
        self.runs(self.DONE)
        self.ev({"ts": 950, "mode": "full", "rc": 0}, {"ts": 955, "mode": "full", "rc": 1})
        self.assertIn("rc=1", self.check(self.bash()))

    def test_run_rows_never_allow_commit(self):
        """A pass read from a summary (kind `run`, no rc) is no gate evidence, whatever else the row says."""
        self.runs(self.DONE)
        for extra in ({}, {"rc": 0}):
            self.ev(dict({"kind": "run", "ts": 950, "mode": "full", "res": "pass", "src": "sum", "steps": [{"name": "test", "n": 9, "failed": 0}]}, **extra))
            self.assertIn("no full evidence", self.check(self.bash()))
        self.ev({"kind": "run", "ts": 950, "mode": "full", "res": "pass", "src": "sum", "steps": [{"name": "test", "n": None, "failed": None, "skip": None}]})
        self.assertIn("no full evidence", self.check(self.bash()))   # a pass read from Gradle's build line
        self.ev({"ts": 950, "mode": "full", "rc": 0}, {"kind": "run", "ts": 955, "mode": "full", "res": "fail", "src": "sum"})
        self.assertIsNone(self.check(self.bash()))

    def test_evidence_is_read_whole(self):
        """Other repos may fill the file up to its cap: this repo's row at its start still counts."""
        st = _mod("evf_store_guard_t", "hooks/evf_store.py")
        self.assertGreaterEqual(G.EV_READ_MAX, (st.EV_REPOS_MAX + 1) * st.EV_CAP_BYTES)
        self.runs(self.DONE)
        self.ev({"ts": 950, "mode": "full", "rc": 0}, *[{"ts": 951, "repo": "/other", "pad": "x" * 3000}] * 300)
        self.assertIsNone(self.check(self.bash()))

    def test_commit_denied_evidence_before_pass_or_other_mode_or_repo(self):
        self.runs(self.DONE)
        self.ev({"ts": 930, "mode": "full", "rc": 0}, {"ts": 950, "mode": "fast", "rc": 0},
                {"ts": 951, "mode": "full", "rc": 0, "repo": "/elsewhere"})
        self.assertIn("검증", self.check(self.bash()))

    def test_commit_denied_when_skipped_or_not_run(self):
        self.ev({"ts": 950, "mode": "full", "rc": 0})
        self.runs({"검증": {"s": "skip", "t0": 900.0, "t1": 900.0, "n": 0}})
        self.assertIn("skipped", self.check(self.bash()))
        self.runs({})
        self.assertIn("not run", self.check(self.bash()))

    def test_background_stage_counts_once_its_agent_reported(self):
        tp = os.path.join(self.tmp, "t", SID + ".jsonl")
        sub = os.path.join(tp[:-len(".jsonl")], "subagents")
        os.makedirs(sub)
        self.runs({"검증": {"s": "run", "t0": 900.0, "p0": 940.0, "n": 1}}, cur="검증", vp={"검증": {"n": 1, "a": ["a0123456789abcdef"]}})
        self.ev({"ts": 950, "mode": "full", "rc": 0})
        log = os.path.join(sub, "agent-a0123456789abcdef.jsonl")

        def says(stop):
            with open(log, "w", encoding="utf-8") as f:
                f.write(json.dumps({"type": "assistant", "message": {"role": "assistant", "stop_reason": stop,
                                    "content": [{"type": "text", "text": "PASS"}]}}) + "\n")
        with mock.patch.object(own(H, "_TP"), "_TP", [tp]):
            self.assertIn("not passed (run)", self.check(self.bash()))     # no log yet
            says("tool_use")
            self.assertIn("not passed (run)", self.check(self.bash()))     # still working
            says("end_turn")
            self.assertIsNone(self.check(self.bash()))
            self.ev({"ts": 950, "mode": "full", "rc": 1})
            self.assertIn("rc=1", self.check(self.bash()))                 # ended, but its gate failed

    def test_parallel_stage_waits_for_the_agent_still_running(self):
        """Two agents of one stage, the first back: the commit waits for the second; a refused dispatch is not waited for."""
        tp = os.path.join(self.tmp, "t", SID + ".jsonl")
        sub = os.path.join(tp[:-len(".jsonl")], "subagents")
        os.makedirs(sub)
        self.ev({"ts": 950, "mode": "full", "rc": 0})
        with open(os.path.join(sub, "agent-a0123456789abcdef.jsonl"), "w", encoding="utf-8") as f:
            f.write(json.dumps({"type": "assistant", "message": {"role": "assistant", "stop_reason": "end_turn",
                                "content": [{"type": "text", "text": "PASS"}]}}) + "\n")

        def main(*done):
            with open(tp, "w", encoding="utf-8") as f:
                for x in done:
                    f.write(json.dumps({"type": "user", "message": {"role": "user", "content": [
                        {"type": "tool_result", "tool_use_id": x, "content": "x"}]}}) + "\n")
        self.runs({"검증": {"s": "run", "t0": 900.0, "p0": 940.0, "n": 2}}, cur="검증", inflight={"검증": 1}, pend=[["toolu_b", "검증"]],
                  vp={"검증": {"n": 1, "a": ["a0123456789abcdef"]}})
        with mock.patch.object(own(H, "_TP"), "_TP", [tp]):
            main("toolu_a")
            self.assertIn("not passed (run)", self.check(self.bash()))
            main("toolu_a", "toolu_b")                                     # a result but no Post = refused before it ran
            self.assertIsNone(self.check(self.bash()))

    def test_commit_outside_project_or_no_run_allowed(self):
        self.runs(self.DONE)
        e = self.bash()
        e["cwd"] = self.tmp
        self.assertIsNone(self.check(e))
        self.assertIsNone(self.check(self.bash("git status")))
        self.assertIsNone(self.check(self.bash("git commit --dry-run")))
        self.runs(self.DONE, end=995.0)
        self.assertIsNone(self.check(self.bash()))

    def test_skip_of_required_stage_denied(self):
        self.runs({})
        self.assertIn("required gate", self.check(self.bash("true", "[pl-skip:%s/검증] not needed" % N)))
        self.assertIsNone(self.check(self.bash("true", "[pl-skip:%s/리뷰] not needed" % N)))

    def dispatch(self, stage, event="PreToolUse"):
        return {"hook_event_name": event, "tool_name": "SendMessage", "session_id": SID, "cwd": self.proj,
                "tool_input": {"summary": "[pl:%s/%s] fix" % (N, stage), "to": "a1"}}

    def test_loop_budget_denies_next_loopback(self):
        st = {"검증": {"s": "run", "t0": 950.0, "t1": 950.0, "n": 1}}
        self.runs(st, cur="검증")
        self.assertIsNone(self.check(self.dispatch("구현")))
        self.runs(st, cur="검증", loops={"검증": 1})
        self.assertIn("loop budget 1 reached", self.check(self.dispatch("구현")))
        self.assertIsNone(self.check(self.dispatch("리뷰")))   # moving on is not a loop-back

    def test_loop_budget_rewrites_fail_handoff(self):
        self.runs({"검증": {"s": "run", "t0": 950.0, "t1": 950.0, "n": 1}}, cur="검증", loops={"검증": 1},
                  inflight={"검증": 1})
        out = io.StringIO()
        with mock.patch("sys.stdout", out):
            G.run("cc", self.dispatch("검증", "PostToolUse"), merged(H), H._flow)
        ctx = json.loads(out.getvalue())["hookSpecificOutput"]["additionalContext"]
        self.assertIn("FAIL → loop budget 1 reached: stop and report.", ctx)
        self.assertIn("PASS → next", ctx)
        self.assertNotIn("SendMessage the", ctx)

    def test_fail_open(self):
        self.runs(self.DONE)
        for body in ("{bad", json.dumps(dict(PIPE, guards=["x"])), json.dumps(dict(PIPE, guards={"maxLoopBacks": 99}))):
            self.pipe(body)
            self.assertIsNone(self.check(self.bash()))
        self.pipe(PIPE)
        self.ev("junk", '{"v":1,"kind":"check","repo":"%s","ts":"x","mode":"full","rc":0}' % os.path.realpath(self.proj))
        self.assertIn("검증", self.check(self.bash()))   # junk rows are no evidence, and never raise
        called = []
        with mock.patch.object(G, "check", side_effect=RuntimeError("boom")), mock.patch("sys.stdout", io.StringIO()) as out:
            G.run("cc", self.bash(), merged(H), lambda p, e: called.append(1))
        self.assertEqual((called, out.getvalue()), ([1], ""))
        self.assertIsNone(G.check("codex", self.bash(), merged(H)))

    def stop(self, body):
        os.makedirs(os.path.join(self.tmp, "plstop"), exist_ok=True)
        with open(os.path.join(self.tmp, "plstop", SID + ".json"), "w", encoding="utf-8") as f:
            f.write(body if isinstance(body, str) else json.dumps(body))

    def saved(self):
        with open(os.path.join(self.marks, SID + ".runs.json"), encoding="utf-8") as f:
            return json.load(f)["runs"][N]

    def agent(self, stage):
        return {"hook_event_name": "PreToolUse", "tool_name": "Agent", "session_id": SID, "cwd": self.proj,
                "tool_input": {"description": "[pl:%s/%s] x" % (N, stage), "subagent_type": "chouette-reviewer"}}

    def test_stop_denies_dispatch_and_ends_run(self):
        # R4: a stopped run's next stage dispatch is denied; the run is ended and the deny noted as «stop».
        self.runs({"검증": {"s": "run", "t0": 950.0, "t1": 950.0, "n": 1}}, cur="검증")
        self.stop({N: {"at": 995.0, "mid": "m1", "of": "req-7"}})
        why = self.check(self.agent("리뷰"))
        self.assertIn("Run %s was stopped from Chouette (request req-7)" % N, why)
        r = self.saved()
        self.assertEqual((r["stop"], r["end"], r["st"]["검증"]["s"]), (995.0, 1000.0, "done"))
        self.assertEqual(r["dl"][-1]["c"], "stop")
        self.assertIn("stopped", self.check(self.dispatch("구현")))   # still pending: a new run cannot start
        self.assertIsNone(self.check(self.bash("true", "[pl-skip:%s/리뷰] x" % N)))   # Bash markers are not denied

    def test_stop_before_run_start_or_expired_passes(self):
        # R4: a run started after the stop, or a stale pending stop, is not affected.
        self.runs({}, cur="설계")   # t0 = 900
        self.stop({N: {"at": 800.0, "of": "r"}})
        self.assertIsNone(self.check(self.agent("리뷰")))
        self.runs({}, cur="설계", end=950.0)
        self.t = 800.0 + G.STOP_PENDING_S + 1
        self.assertIsNone(self.check(self.agent("리뷰")))
        self.t = 800.0 + G.STOP_PENDING_S
        self.assertIn("stopped", self.check(self.agent("리뷰")))

    def test_R3_stop_ends_resting_run(self):
        # R3: a run idle past IDLE_S is still un-ended; a stop ends it instead of leaving it «Resting».
        self.runs({"검증": {"s": "run", "t0": 950.0, "t1": 950.0, "n": 1}}, cur="검증")   # t0 900, t1 990
        self.t = 990.0 + own(H, "IDLE_S").IDLE_S + 60
        self.stop({N: {"at": self.t - 30, "of": "req-7"}})
        self.assertIn("stopped", self.check(self.agent("리뷰")))
        r = self.saved()
        self.assertEqual((r["stop"], r["end"], r["st"]["검증"]["s"], r["t0"]), (self.t - 30, self.t, "done", 900.0))

    def test_stop_rewrites_post_handoff(self):
        # R4: the returning dispatch's PASS/FAIL hand-off becomes the stop line.
        self.runs({"검증": {"s": "run", "t0": 950.0, "t1": 950.0, "n": 1}}, cur="검증", inflight={"검증": 1})
        self.stop({N: {"at": 995.0, "of": "req-7"}})
        out = io.StringIO()
        with mock.patch("sys.stdout", out):
            G.run("cc", self.dispatch("검증", "PostToolUse"), merged(H), H._flow)
        ctx = json.loads(out.getvalue())["hookSpecificOutput"]["additionalContext"]
        self.assertEqual(ctx, G._stop_line(N, "req-7"))

    def test_stop_marker_fail_open(self):
        # R4: a missing, broken, oversize or malformed marker never denies.
        self.runs({}, cur="설계")
        self.assertIsNone(self.check(self.agent("리뷰")))
        for body in ("{bad", "[]", json.dumps({N: {"at": "x"}}), json.dumps({N: {"at": True}}),
                     json.dumps({"other": {"at": 950.0}}), json.dumps({N: {"at": 950.0, "pad": "x" * 5000}})):
            self.stop(body)
            self.assertIsNone(self.check(self.agent("리뷰")), body[:40])
        self.stop({N: {"at": 950.0, "of": "<b>"}})
        self.assertIn("(request -)", self.check(self.agent("리뷰")))

    def _main(self, e):
        with mock.patch("sys.stdin", io.StringIO(json.dumps(e))), mock.patch("sys.stdout", io.StringIO()):
            H.main([])

    def _main_stage_skips(self, stopped):
        # main ran stage 1 itself (Bash marker, no agent), then skips the rest one Bash at a time
        self.pipe({k: v for k, v in PIPE.items() if k != "guards"})
        self.runs({"설계": {"s": "run", "t0": 950.0, "t1": 950.0, "n": 0, "m": True}}, cur="설계")
        if stopped:
            self.stop({N: {"at": 995.0, "of": "req-7"}})
        for s in ("구현", "검증", "리뷰"):
            self._main(self.bash("true", "[pl-skip:%s/%s] stopped" % (N, s)))
        return self.saved()

    def test_stop_then_skips_end_main_stage_run(self):
        r = self._main_stage_skips(True)
        self.assertEqual((r["stop"], r["end"], r["st"]["설계"]["s"], r["t0"]), (995.0, 1000.0, "done", 900.0))
        PR, PQ = chouette("pl_runs"), chouette("pl_reqs")
        row = PR.pl_runs_of("", 1000.0, _raw={N: r})[0]
        rec = {"pipeline": N, "at": 900.0, "sid": SID, "repo": "/repo", "stop": {"mid": "m", "at": 995.0}}
        with mock.patch.object(PQ.arch_track, "_closed_by_result", return_value=False):
            self.assertEqual(PQ._state(rec, {"state": "idle", "plrun": [row]}, None)[0], "stopped")

    def test_skips_without_stop_keep_main_stage_open(self):
        r = self._main_stage_skips(False)
        self.assertEqual((r["end"], r["st"]["설계"]["s"]), (0, "run"))   # skips declared up front: main still works stage 1

    def test_flow_main_denies_commit_and_keeps_run_open(self):
        self.runs(self.DONE)
        with mock.patch("sys.stdin", io.StringIO(json.dumps(self.bash()))), mock.patch("sys.stdout", io.StringIO()) as out:
            H.main([])
        d = json.loads(out.getvalue())["hookSpecificOutput"]
        self.assertEqual(d["permissionDecision"], "deny")
        self.assertIn("검증", d["permissionDecisionReason"])
        with open(os.path.join(self.marks, SID + ".runs.json"), encoding="utf-8") as f:
            self.assertFalse(json.load(f)["runs"][N].get("end"))


class Modes(unittest.TestCase):
    def test_deny_codes_equal(self):
        from chouette import harness_flow, pl_outcome
        self.assertEqual(own(H, "DENY_CODES").DENY_CODES, harness_flow.HF_DENY_CODES)
        self.assertEqual(own(H, "DENY_CODES").DENY_CODES, pl_outcome.OC_DENY_CODES)   # ⚠a code missing here is dropped from ledger dc
        self.assertIn("stop", own(H, "DENY_CODES").DENY_CODES)
        self.assertIn("verdict", own(H, "DENY_CODES").DENY_CODES)

    def test_mirror_equal(self):
        self.assertEqual(G.GATE_MODES, pipeline_schema.GATE_MODES)
        with open(os.path.join(_ROOT, ".claude", "workflows", "pipeline.js"), encoding="utf-8") as f:
            m = re.search(r"^const GATE_MODES = (\[.*\])$", f.read(), re.M)
        self.assertEqual([tuple(x) for x in json.loads(m.group(1))], list(G.GATE_MODES))

    def test_gate_mode(self):
        for g, want in (("scripts/check.sh --fast", "fast"), ("bash scripts/check.sh --full", "full"),
                        ("scripts/check.sh --fastx", None), ("/usr/bin/python3 scripts/arch_checks.py --verify --last", None),
                        ("scripts/arch_checks.py --verify --category quality", None),
                        ("scripts/arch_checks.py --verify --last --category security", "checks-security"),
                        ("scripts/arch_checks.py --verify --category style", None), ("scripts/arch_checks.py --last", None),
                        ("/usr/bin/python3 scripts/arch_verify.py --last", None), (None, None)):
            self.assertEqual(G.gate_mode(g), want, g)
            self.assertEqual(pipeline_schema.gate_mode(g), want, g)


if __name__ == "__main__":
    unittest.main()
