"""hooks/pl_flow.py judge passes: `[pl-judge:<name>/<stage>=a|b]` dispatches are checked (R1), only rubric ids and
y/n reach the ledger (R2), and every unreadable pass gets a JD_WHY code, never a number (R4). Tmp dirs only, fixed clock."""
import hashlib
import io
import json
import os
import unittest
from unittest import mock

from tests import test_pl_flow as F   # ⚠not `from … import Flow`: its tests would run again here
from tests import test_pl_flow_verdict as V
from tests._load import chouette  # noqa: F401  (package bootstrap)
from tests._plflow import own
from chouette import findings

H = F.H
N, SID = F.N, F.SID
_Base = type("_Base", (V.Verdict,), {k: None for k in dir(V.Verdict) if k.startswith("test")})   # helpers only
BODY = "judge-body-marker-7731 never stored"
IDS = ["scope", "slices", "tests", "risks"]
RUBRIC = {"v": 1, "items": [{"id": i, "text": "rubric text %s" % i} for i in IDS]}
JUDGE = {"rubric": ".claude/rubrics/design.json", "agent": "chouette-judge", "model": "sonnet"}
JPIPE = dict(F.PIPE, stages=[dict(s, judge=JUDGE) if s["title"] in ("설계", "리뷰") else s for s in F.PIPE["stages"]])


def _report(line):
    """Final handback with body text before the JUDGE line (line None = no JUDGE line)."""
    return V._handback("%s\nJUDGE: draft=y\n%s" % (BODY, line) if line else BODY)


class Judge(_Base):
    def setUp(self):
        super().setUp()
        self._pipe(JPIPE)
        self.rub = os.path.join(self.proj, ".claude", "rubrics")
        os.makedirs(self.rub)
        self.rubric(RUBRIC)
        os.makedirs(os.path.join(self.proj, ".git"))   # the ledger is written for git repos only
        key = hashlib.sha1(os.path.realpath(self.proj).encode("utf-8")).hexdigest()[:16]
        self.lf = os.path.join(self.tmp, "eval", key, "runs.jsonl")
        p = mock.patch.object(own(H, "_head"), "_head", lambda proj: "abc1234")
        p.start()
        self.addCleanup(p.stop)

    def rubric(self, body, name="design.json"):
        with open(os.path.join(self.rub, name), "w", encoding="utf-8") as f:
            f.write(body if isinstance(body, str) else json.dumps(body))

    def jev(self, event, stage, side, sub="chouette-judge", model="sonnet", resp=None, desc=None, effort=None):
        ti = {"description": desc or "[pl-judge:%s/%s=%s] judge" % (N, stage, side), "subagent_type": sub}
        if model:
            ti["model"] = model
        if effort:
            ti["effort"] = effort
        ev = {"hook_event_name": event, "tool_name": "Agent", "session_id": SID, "cwd": self.proj, "tool_input": ti,
              "transcript_path": self.tp}
        if event == "PostToolUse":
            ev["tool_response"] = resp if resp is not None else {"content": [{"type": "text", "text": "ok"}]}
        return self._call(ev)

    def _call(self, ev):
        out = io.StringIO()
        with mock.patch("sys.stdin", io.StringIO(json.dumps(ev))), mock.patch("sys.stdout", out):
            H.main()
        v = out.getvalue()
        return json.loads(v)["hookSpecificOutput"] if v else None

    def judge(self, stage, side, aid):
        self.assertIsNone(self.jev("PreToolUse", stage, side))
        self.jev("PostToolUse", stage, side, resp={"agentId": aid} if aid else None)

    def design(self):
        """Run on 설계 with its report back; returns the Post hand-off text."""
        self.assertIsNone(self.ev("PreToolUse", "설계"))
        o = self.ev("PostToolUse", "설계", resp={"agentId": "d1"})
        return o["additionalContext"]

    def close(self):
        self.t += 5
        self._cmd("git commit -m x")
        with open(self.lf, encoding="utf-8") as f:
            return [json.loads(x) for x in f if x.strip()]

    def raw(self):
        out = ""
        for p in (self.lf, os.path.join(self.marks, SID + ".runs.json")):
            if os.path.exists(p):
                with open(p, encoding="utf-8") as f:
                    out += f.read()
        return out

    def _cmd(self, cmd, **kw):   # the closing commit carries the transcript path, so the ledger reads judge passes
        ev = {"hook_event_name": "PreToolUse", "tool_name": "Bash", "session_id": SID, "cwd": self.proj,
              "tool_input": {"command": cmd, "description": "commit"}, "transcript_path": self.tp}
        with mock.patch.object(own(H, "_nudge"), "_nudge", lambda *a: None):
            return self._call(ev)

    def test_contract_literals(self):
        """Shared with chouette/pl_judge.py (slice s3)."""
        self.assertEqual(own(H, "JUDGE_ID").JUDGE_ID.pattern, "[a-z0-9-]{1,32}")
        self.assertEqual(own(H, "JD_WHY").JD_WHY, ("missing", "malformed", "running", "rubric"))
        self.assertEqual(own(H, "JUDGE_TAG").JUDGE_TAG.pattern, r"\[pl-judge:([a-z0-9-]{1,40})/([^\]\n=]{1,40})=(a|b)\]")

    def test_r1_handoff_names_both_tags(self):
        t = self.design()
        line = [x for x in t.split("\n") if x.startswith("JUDGE")]
        self.assertEqual(len(line), 1)
        for s in ("[pl-judge:%s/설계=a]" % N, "[pl-judge:%s/설계=b]" % N, "file order", "reversed", "sonnet",
                  "chouette-judge", ".claude/rubrics/design.json", "score only", "never blocks"):
            self.assertIn(s, line[0])
        self.assertTrue(t.startswith("PASS → next: [pl:%s/구현]" % N))
        self.pre("구현")
        self.assertNotIn("JUDGE", self.post("구현") or "")   # a stage without judge gets no line

    def test_r1_passes_leave_run_state_unchanged(self):
        self.design()
        before = self.run_()
        self.judge("설계", "a", "j1")
        self.judge("설계", "b", "j2")
        r = self.run_()
        for k in ("cur", "st", "inflight", "vp", "done", "pend", "deny", "dl", "t1"):
            self.assertEqual(r.get(k), before.get(k), k)
        self.assertEqual(r["jg"], {"설계": {"a": "j1", "b": "j2"}})
        self.judge("설계", "a", "j3")   # newest dispatch replaces
        self.assertEqual(self.run_()["jg"]["설계"], {"a": "j3", "b": "j2"})

    def test_r1_verdict_loop_back_by_stage_agents_only(self):
        """A passing judge never makes a BLOCKING review a pass; the loop-back stays the stage agents' decision."""
        self.to_review()
        self.agent("a1", V._handback("VERDICT: BLOCKING"))
        self.review(["a1"])
        self.agent("j1", _report("JUDGE: scope=y slices=y tests=y risks=y"))
        self.judge("리뷰", "a", "j1")
        self.assertEqual(self.run_()["vp"]["리뷰"], {"a": ["a1"], "n": 1})
        self.assertIsNone(self.goto())
        self.assertEqual(self.run_()["cur"], "구현")

    def test_r1_round_drops_old_passes(self):
        self.to_review()
        self.agent("a1", V._handback("VERDICT: BLOCKING"))
        self.review(["a1"])
        self.judge("리뷰", "a", "j1")
        self._round2()
        self.t += 1
        self.assertIsNone(self.ev("PreToolUse", "리뷰", tool="SendMessage", to="a1"))
        self.assertNotIn("리뷰", self.run_().get("jg") or {})

    def test_r1_denied_dispatches_write_nothing(self):
        def path_bytes():
            p = os.path.join(self.marks, SID + ".runs.json")
            with open(p, encoding="utf-8") as f:
                return f.read()
        o = self.jev("PreToolUse", "설계", "a")
        self.assertEqual(o["permissionDecision"], "deny")   # no run
        self.assertIn("open", o["permissionDecisionReason"])
        self.design()
        before = path_bytes()
        cases = {"agent": dict(sub="Explore"),
                 "model": dict(model="opus"), "no model": dict(model=None),
                 "both tags": dict(desc="[pl:%s/설계] [pl-judge:%s/설계=a] x" % (N, N)),
                 "stage without judge": dict(desc="[pl-judge:%s/구현=a] x" % N)}
        for name, kw in cases.items():
            with self.subTest(name):
                o = self.jev("PreToolUse", "설계", "a", **kw)
                self.assertEqual((o or {}).get("permissionDecision"), "deny", name)
                self.assertNotIn("judge-body", o["permissionDecisionReason"])
        self.assertEqual(path_bytes(), before)   # no deny count, no dl entry

    def test_r1_not_run_stage_denied(self):
        self.design()
        o = self.jev("PreToolUse", "리뷰", "a")
        self.assertEqual(o["permissionDecision"], "deny")
        self.assertIn("no report", o["permissionDecisionReason"])

    def test_r1_uninstalled_agent_accepts_general_purpose(self):
        self.design()
        self.assertIsNone(self.jev("PreToolUse", "설계", "a", sub="general-purpose"))
        os.makedirs(os.path.join(self.proj, ".claude", "agents"))
        with open(os.path.join(self.proj, ".claude", "agents", "chouette-judge.md"), "w", encoding="utf-8") as f:
            f.write("x")
        self.assertEqual(self.jev("PreToolUse", "설계", "a", sub="general-purpose")["permissionDecision"], "deny")

    def test_r1_effort_checked_when_set(self):
        self._pipe(dict(JPIPE, stages=[dict(s, judge=dict(JUDGE, effort="high")) if s.get("judge") else s
                                       for s in JPIPE["stages"]]))
        self.design()
        self.assertEqual(self.jev("PreToolUse", "설계", "a")["permissionDecision"], "deny")
        self.assertIsNone(self.jev("PreToolUse", "설계", "a", effort="high"))

    def test_r2_ledger_keeps_ids_and_answers_only(self):
        self.agent("j1", _report("JUDGE: scope=y slices=n tests=y risks=y"))
        self.agent("j2", _report("JUDGE: risks=y, tests=y, slices=n, scope=n"))
        self.design()
        self.judge("설계", "a", "j1")
        self.judge("설계", "b", "j2")
        self.assertNotIn(BODY, self.raw())
        rows = self.close()
        self.assertEqual(rows[0]["jd"], {"설계": {"ids": IDS, "a": "ynyy", "b": "nnyy"}})
        raw = self.raw()
        for s in (BODY, "rubric text", "draft", "JUDGE"):
            self.assertNotIn(s, raw)

    def test_r2_no_judge_no_jd(self):
        self.design()
        self.assertNotIn("jd", self.close()[0])

    def test_r4_unscored_codes(self):
        cases = {
            "single pass": (None, "j1", {"a": "ynyy"}),
            "running": (V._handback("x") + V._running(), "j1", {"a": "running"}),
            "unanswered": (V._handback("JUDGE: scope=y slices=y tests=y risks=y") + V._prompt(), "j1", {"a": "running"}),
            "no line": (_report(None), "j1", {"a": "missing"}),
            "extra id": (_report("JUDGE: scope=y slices=y tests=y risks=y more=y"), "j1", {"a": "malformed"}),
            "missing id": (_report("JUDGE: scope=y slices=y tests=y"), "j1", {"a": "malformed"}),
            "repeated id": (_report("JUDGE: scope=y scope=n slices=y tests=y risks=y"), "j1", {"a": "malformed"}),
            "bad answer": (_report("JUDGE: scope=yes slices=y tests=y risks=y"), "j1", {"a": "malformed"}),
            "no transcript": ("skip", "j9", {"a": "missing"}),
        }
        for name, (recs, aid, want) in cases.items():
            with self.subTest(name):
                self._reset()
                if recs is None:
                    self.agent(aid, _report("JUDGE: scope=y slices=n tests=y risks=y"))
                elif recs != "skip":
                    self.agent(aid, recs)
                self.design()
                self.judge("설계", "a", aid)
                jd = self.close()[-1]["jd"]["설계"]
                self.assertEqual({k: v for k, v in jd.items() if k != "ids"}, want, name)
                for v in want.values():
                    self.assertTrue(v in own(H, "JD_WHY").JD_WHY or set(v) <= {"y", "n"})

    def test_r4_unreadable_rubric(self):
        cases = {"bad json": "{", "too big": json.dumps(dict(RUBRIC, pad="x" * (own(H, "RUBRIC_MAX").RUBRIC_MAX + 1))),
                 "bad id": json.dumps({"v": 1, "items": [{"id": "Bad Id", "text": "t"}]}),
                 "dup id": json.dumps({"v": 1, "items": [{"id": "a", "text": "t"}, {"id": "a", "text": "u"}]}),
                 "wrong v": json.dumps(dict(RUBRIC, v=2)), "missing": None, "symlink escape": "link"}
        outside = os.path.join(self.tmp, "outside.json")
        with open(outside, "w", encoding="utf-8") as f:
            json.dump(RUBRIC, f)
        for name, body in cases.items():
            with self.subTest(name):
                self._reset()
                p = os.path.join(self.rub, "design.json")
                if os.path.lexists(p):
                    os.remove(p)
                if body == "link":
                    os.symlink(outside, p)
                elif body is not None:
                    self.rubric(body)
                self.agent("j1", _report("JUDGE: scope=y slices=y tests=y risks=y"))
                self.design()
                self.judge("설계", "a", "j1")
                self.assertEqual(self.close()[-1]["jd"]["설계"], {"ids": [], "a": "rubric"}, name)

    def test_r4_symlinked_rubrics_dir_refused(self):
        """A rubrics folder that is a symlink to outside the repo is refused ("rubric"): following it let the hook
        read any small *.json on the machine."""
        real = os.path.join(self.tmp, "real-rubrics")
        os.rename(self.rub, real)
        os.symlink(real, self.rub)
        self.agent("j1", _report("JUDGE: scope=y slices=y tests=n risks=y"))
        self.design()
        self.judge("설계", "a", "j1")
        self.assertEqual(self.close()[0]["jd"]["설계"], {"ids": [], "a": "rubric"})

    def test_r4_rubric_ids_base_must_be_real(self):
        """_rubric_ids: a normal folder gives the ids; a symlinked `.claude/rubrics` or `.claude` gives None."""
        st = {"judge": JUDGE}
        self.assertEqual(own(H, "_rubric_ids")._rubric_ids(self.proj, st), IDS)
        real = os.path.join(self.tmp, "elsewhere-rubrics")
        os.rename(self.rub, real)
        os.symlink(real, self.rub)
        self.assertIsNone(own(H, "_rubric_ids")._rubric_ids(self.proj, st))
        os.remove(self.rub)
        os.rename(real, self.rub)
        cl, real_cl = os.path.join(self.proj, ".claude"), os.path.join(self.tmp, "elsewhere-claude")
        os.rename(cl, real_cl)
        os.symlink(real_cl, cl)
        self.assertIsNone(own(H, "_rubric_ids")._rubric_ids(self.proj, st))

    def _bg_design(self, aid="d1", recs=None, judges=("j1", "j2")):
        """설계 dispatched in the background (its Post is the launch receipt), with judge passes a/b."""
        if recs is not False:
            self.agent("d1", recs if recs is not None else V._handback("spec"))
        self.assertIsNone(self.ev("PreToolUse", "설계", bg=True))
        self.ev("PostToolUse", "설계", bg=True, resp={"agentId": aid} if aid else None)
        for side, j in zip("ab", judges):
            self.agent(j, _report("JUDGE: scope=y slices=y tests=y risks=y"))
            self.judge("설계", side, j)

    def _skip(self, *titles):
        for x in titles:
            self.t += 1
            self._call({"hook_event_name": "PreToolUse", "tool_name": "Bash", "session_id": SID, "cwd": self.proj,
                        "tool_input": {"command": "true", "description": "[pl-skip:%s/%s] r" % (N, x)},
                        "transcript_path": self.tp})

    def _rows(self):
        if not os.path.exists(self.lf):
            return []
        with open(self.lf, encoding="utf-8") as f:
            return [json.loads(x) for x in f if x.strip()]

    REST = ("구현", "검증", "리뷰", "라이브 검증")

    def test_bg_stage_ended_then_rest_skipped_closes_run(self):
        """The run ends with the stage done and one ledger row carrying `jd`, so an earlier «n» folds to resolved."""
        self._bg_design()
        self.assertEqual(self.run_()["st"]["설계"]["s"], "run")
        self._skip(*self.REST[:-1])
        self.assertEqual((self.run_()["end"], self._rows()), (0, []))
        self._skip(self.REST[-1])
        r = self.run_()
        self.assertEqual((r["end"], r["st"]["설계"]["s"]), (self.t, "done"))
        rows = self._rows()
        self.assertEqual(len(rows), 1)
        self.assertEqual((rows[0]["ss"]["설계"]["s"], rows[0]["jd"]), ("done", {"설계": {"ids": IDS, "a": "yyyy", "b": "yyyy"}}))
        self._skip(self.REST[-1])
        self.assertEqual(len(self._rows()), 1)
        bad = {"v": 1, "name": N, "t0": 500.0, "end": 600.0, "sid": SID, "ss": {}, "gc": {},
               "jd": {"설계": {"ids": IDS, "a": "ynyy", "b": "ynyy"}}}
        with open(self.lf, "w", encoding="utf-8") as f:
            f.writelines(json.dumps(x) + "\n" for x in [bad] + rows)
        with mock.patch.object(findings.pl_outcome_store, "OC_EVAL_DIR", os.path.join(self.tmp, "eval")):
            got = findings.fold(findings._rows(os.path.basename(os.path.dirname(self.lf)), 0), {}, self.t)
        self.assertEqual([(x["id"], x["state"]) for x in got], [("slices", "resolved")])

    def test_bg_stage_without_judge_passes_closes(self):
        self._bg_design(judges=())
        self._skip(*self.REST)
        self.assertEqual((self.run_()["end"], self.run_()["st"]["설계"]["s"]), (self.t, "done"))

    def _continue(self, aid="d1", recs=None):
        """The 설계 agent continued by SendMessage in the same pass; `recs` is appended to its transcript."""
        self.t += 1
        self.assertIsNone(self.ev("PreToolUse", "설계", tool="SendMessage", to=aid))
        self.ev("PostToolUse", "설계", tool="SendMessage", to=aid, resp={"success": True, "resumedAgentId": aid})
        self.agent(aid, recs or [], append=True)

    def test_bg_stage_continued_agent_answered_closes_run(self):
        self._bg_design(judges=())
        for k in (1, 2):   # every continuation of the one agent, not only the first
            self._continue(recs=V._prompt() + V._handback("spec %d" % k))
        self._skip(*self.REST)
        r = self.run_()
        self.assertEqual((r["end"], r["st"]["설계"]["s"], r["st"]["설계"]["n"]), (self.t, "done", 3))
        self.assertEqual(len(self._rows()), 1)
        self.assertEqual(r["vp"]["설계"], {"a": ["d1"], "n": 3, "rep": 2})

    def test_bg_stage_in_doubt_keeps_run_open(self):
        rec = lambda kind, stop: V._handback("old") + [{"type": "assistant", "message": {"role": "assistant",   # noqa: E731
                                 "stop_reason": stop, "content": [{"type": kind, kind: "Let me read the file."}]}}]
        cases = {
            "agent running": lambda: self._bg_design(recs=V._handback("x") + V._running()),
            "agent mid-turn preface": lambda: self._bg_design(recs=rec("text", "tool_use")),
            "agent mid-turn thinking": lambda: self._bg_design(recs=rec("thinking", None)),
            "continuation unanswered": lambda: self._bg_design(recs=V._handback("x") + V._prompt()),
            "same-pass continuation unanswered": lambda: (self._bg_design(judges=()), self._continue(recs=V._prompt())),
            "continued agent ended, second agent running": lambda: (
                self._bg_design(judges=()), self._continue(recs=V._prompt() + V._handback("y")),
                self.agent("d2", V._running()), self.ev("PreToolUse", "설계", bg=True),
                self.ev("PostToolUse", "설계", bg=True, resp={"agentId": "d2"})),
            "continued agent ended, second id unknown": lambda: (
                self._bg_design(judges=()), self._continue(recs=V._prompt() + V._handback("y")),
                self.ev("PreToolUse", "설계", bg=True), self.ev("PostToolUse", "설계", bg=True)),
            "agent id unknown": lambda: self._bg_design(aid=None),
            "one of two ids unknown": lambda: (self._bg_design(), self.ev("PreToolUse", "설계", bg=True),
                                               self.ev("PostToolUse", "설계", bg=True)),
            "transcript missing": lambda: self._bg_design(recs=False),
            "second dispatch not returned": lambda: (self._bg_design(), self.ev("PreToolUse", "설계", bg=True)),
            "judge running": lambda: (self._bg_design(), self.agent("j2", V._running())),
            "judge transcript missing": lambda: (self._bg_design(), os.remove(os.path.join(self.subs, "agent-j2.jsonl"))),
            "judge side unknown": lambda: self._bg_design(judges=("j1",)),
        }
        for name, setup in cases.items():
            with self.subTest(name):
                self._reset()
                setup()
                self._skip(*self.REST)
                r = self.run_()
                self.assertEqual((r["skipok"], r["end"], r["st"]["설계"]["s"], self._rows()), (list(self.REST), 0, "run", []))

    def _bash(self, desc="look", cmd="true", **kw):
        self._call(dict({"hook_event_name": "PreToolUse", "tool_name": "Bash", "session_id": SID, "cwd": self.proj,
                         "tool_input": {"command": cmd, "description": desc}, "transcript_path": self.tp}, **kw))

    IDLE = own(H, "IDLE_S").IDLE_S

    def _ended(self, aid="d1", dt=5):
        """The agent's last write is `dt` s from now; returns that time."""
        at = self.t + dt
        os.utime(os.path.join(self.subs, "agent-%s.jsonl" % aid), (at, at))
        return at

    def _skipped_early(self, recs=None):
        """설계 out in the background, the rest skipped while it ran, then its report; returns its last write."""
        self._bg_design(recs=V._running(), judges=())
        self._skip(*self.REST)
        self.agent("d1", recs or V._handback("spec"), append=True)
        at, self.t = self._ended(), self.t + 600
        return at

    def test_rest_skipped_before_agent_ended_closes_when_idle(self):
        """The skips came first: main's call closes the run only after IDLE_S without the agent, at its last write, once."""
        self._bg_design(recs=V._running(), judges=())
        self._skip(*self.REST)
        self.t += self.IDLE + 60
        self._bash()
        self.assertEqual((self.run_()["end"], self._rows()), (0, []))   # still running
        self.agent("d1", V._handback("spec"), append=True)
        want = self._ended()
        self.t = want + self.IDLE
        self._bash()
        self.assertEqual((self.run_()["end"], self._rows()), (0, []))   # quiet, not idle yet
        self.t += 1
        self._bash(agent_id="d9")                       # a subagent's call never settles
        self.assertEqual((self.run_()["end"], self._rows()), (0, []))
        for _ in range(2):
            self._bash()
            r = self.run_()
            self.assertEqual((r["end"], r["st"]["설계"]["s"]), (want, "done"))
            self.assertEqual([(x["end"], x["ss"]["설계"]["s"]) for x in self._rows()], [(want, "done")])

    def test_continued_agent_closes_when_idle(self):
        self._bg_design(judges=())
        self._continue(recs=V._running())
        self._skip(*self.REST)
        self.agent("d1", V._handback("again"), append=True)
        want = self._ended()
        self.t = want + self.IDLE + 1
        self._bash(), self._bash()
        self.assertEqual([(x["end"], x["ss"]["설계"]["n"]) for x in self._rows()], [(want, 2)])

    def _gate(self, rc, mode="fast", ts=None):
        with open(os.path.join(self.tmp, "evidence.jsonl"), "a", encoding="utf-8") as f:
            f.write(json.dumps({"v": 1, "kind": "check", "ts": int(ts or self.t), "mode": mode, "rc": rc,
                                "repo": os.path.realpath(self.proj)}) + "\n")

    def _gated(self, req=("설계",)):
        """설계 gets a gate, needed before a commit for `req`; evidence comes from the test's own data dir."""
        p = mock.patch.dict(os.environ)
        p.start()
        self.addCleanup(p.stop)
        os.environ.pop("CHOUETTE_EVIDENCE", None)
        self._pipe(dict(JPIPE, guards={"requireGates": list(req)}, stages=[
            dict(s, gate="scripts/check.sh --fast") if s["title"] == "설계" else s for s in JPIPE["stages"]]))

    def test_failed_required_gate_denies_commit_after_an_untagged_call(self):
        self._gated()
        self._skipped_early()
        self._gate(1)
        self._bash(cmd="git status")
        self.assertEqual((self._cmd("git commit -m x") or {}).get("permissionDecision"), "deny")
        self.assertEqual((self.run_()["end"], self._rows()), (0, []))

    def test_commit_after_an_untagged_call_is_stamped_with_mains_gate(self):
        self._gated(())
        self._skipped_early()
        self._bash(cmd="scripts/check.sh --fast")
        self._gate(0)
        self.t += 5
        self._cmd("git commit -m x")
        r = self.run_()
        self.assertEqual((r["end"], r["st"]["설계"]["cm"]), (self.t, [self.t]))
        self.assertEqual([(x["end"], x["gr"]) for x in self._rows()], [(self.t, {"설계": 0})])

    def test_continued_or_judged_after_an_untagged_call(self):
        """Main looks at the result first: the same agent, a second one and a judge are still accepted, no early row."""
        for name, tool in (("same agent", "SendMessage"), ("second agent", "Agent")):
            with self.subTest(name):
                self._reset()
                self._skipped_early()
                self._bash(cmd="git diff")
                self.assertIsNone(self.ev("PreToolUse", "설계", tool=tool, bg=tool == "Agent", to="d1"))
                self.assertEqual((self.run_()["cur"], self.run_()["end"], self._rows()), ("설계", 0, []))
        self._reset()
        self._skipped_early()
        self._bash(cmd="git diff")
        for side, j in (("a", "j1"), ("b", "j2")):
            self.agent(j, _report("JUDGE: scope=y slices=y tests=y risks=y"))
            self.judge("설계", side, j)
            self._ended(j)
        self.t += self.IDLE + 60
        self._bash()
        self.assertEqual([x["jd"] for x in self._rows()], [{"설계": {"ids": IDS, "a": "yyyy", "b": "yyyy"}}])

    def test_resumed_background_agent_edits_and_commits(self):
        """A turn ended as text while its own background task ran: main's untagged call leaves the run open for it."""
        with open(os.path.join(self.proj, ".claude", "pipelines", "_policy.json"), "w", encoding="utf-8") as f:
            f.write('{"enforce": "writes"}')
        self._skipped_early([{"type": "assistant", "message": {"role": "assistant", "stop_reason": "end_turn",
                                                              "content": [{"type": "text", "text": "waiting"}]}}])
        self._bash()
        self.t += 16 * 60
        call = {"hook_event_name": "PreToolUse", "session_id": SID, "cwd": self.proj, "transcript_path": self.tp, "agent_id": "d1"}
        self.assertIsNone(self._call(dict(call, tool_name="Edit", tool_input={
            "file_path": os.path.join(self.proj, "a.py"), "old_string": "a", "new_string": "b"})))
        self._bash(cmd="git commit -m x", agent_id="d1")
        self.assertEqual((self.run_()["end"], self.run_()["st"]["설계"]["cm"], self._rows()), (0, [self.t], []))

    def test_idle_close_counts_the_gate_main_ran_after_the_agent(self):
        """The row's `gr` covers main's gate run after `end`, not one of the session's next run or later than LOST_S.
        A pass and a fail there: evidence names no session, so either may be someone else's = unknown."""
        for name, later, want in (("only main's", None, 0), ("next run's too", 700, 0), ("past idle", self.IDLE + 9, 0),
                                  ("a pass and a fail", 300, None)):
            with self.subTest(name):
                self._reset()
                self._gated()
                for p in ("evidence.jsonl", os.path.relpath(self.lf, self.tmp)):
                    if os.path.exists(os.path.join(self.tmp, p)):
                        os.remove(os.path.join(self.tmp, p))
                end = self._skipped_early()
                self._gate(0, ts=end + 60)
                if later:
                    self._gate(1, ts=end + later)
                p = os.path.join(self.marks, SID + ".runs.json")
                with open(p, encoding="utf-8") as f:
                    d = json.load(f)
                d["runs"]["other"] = {"t0": end + 650, "t1": end + 660, "end": end + 660, "cur": "x", "st": {}}
                with open(p, "w", encoding="utf-8") as f:
                    json.dump(d, f)
                self.t = end + self.IDLE + 60
                self._bash()
                self.assertEqual([(x["end"], x["gr"]) for x in self._rows()], [(end, {} if want is None else {"설계": want})])

    OTHER = "sess-0002"

    def _gr(self, gates, other=None, sid=OTHER):
        """`gr` of an idle-closed run given evidence [(rc, s after its end)] and another run `other` (times relative to
        that end) in session `sid`'s runs file."""
        self._reset()
        for p in (os.path.join(self.marks, self.OTHER + ".runs.json"), os.path.join(self.tmp, "evidence.jsonl"), self.lf):
            if os.path.exists(p):
                os.remove(p)
        self._gated(())
        end = self._skipped_early()
        for rc, dt in gates:
            self._gate(rc, ts=end + dt)
        if other:
            p, d = os.path.join(self.marks, sid + ".runs.json"), {"runs": {}}
            if os.path.exists(p):
                with open(p, encoding="utf-8") as f:
                    d = json.load(f)
            x = {k: end + v if k in ("t0", "t1", "end") and v is not None else v for k, v in other.items()}
            d["runs"]["quick-fix"] = dict({"cur": "x", "st": {}, "end": 0, "proj": self.proj}, **x)
            with open(p, "w", encoding="utf-8") as f:
                json.dump(d, f)
            os.utime(p, (end + 1, end + 1))
        self.t = end + self.IDLE + 60
        self._bash()
        rows = self._rows()
        self.assertEqual([x["end"] for x in rows], [end])
        return rows[0]["gr"]

    def test_gate_before_the_end_beats_any_later_row(self):
        self.assertEqual(self._gr([(0, -1), (1, 3 * 3600)]), {"설계": 0})
        self.assertEqual(self._gr([(1, -1), (0, 60)]), {"설계": 1})

    def test_gate_of_a_run_open_at_the_end_is_not_this_runs(self):
        """A second pipeline of this session opened 3 s before `end` and failed 10 min later."""
        other = {"t0": -3, "t1": 900, "end": 900}
        self.assertEqual(self._gr([(0, -1), (1, 600)], other, SID), {"설계": 0})
        for sid in (SID, self.OTHER):
            self.assertEqual(self._gr([(1, 600)], other, sid), {})
        self.assertEqual(self._gr([(1, 600)], {"t0": -900, "t1": -60}), {})       # un-ended, active before `end`

    def test_gate_of_another_sessions_later_run_is_not_this_runs(self):
        later = {"t0": 2 * 3600, "t1": 3 * 3600}
        self.assertEqual(self._gr([(0, 60), (1, 3 * 3600)], later), {"설계": 0})
        self.assertEqual(self._gr([(0, 60), (1, 3 * 3600)]), {"설계": 0})          # that session has no run at all
        self.assertEqual(self._gr([(1, 3 * 3600)]), {})
        self.assertEqual(self._gr([(1, 600)], {"t0": 300, "t1": 700}), {})

    def test_gate_after_the_end_ignores_runs_that_cannot_own_it(self):
        elsewhere = os.path.join(self.tmp, "elsewhere")
        os.makedirs(os.path.join(elsewhere, ".git"))
        for name, other in (("another repo", {"t0": -3, "t1": 900, "proj": elsewhere}),
                            ("ended before", {"t0": -900, "t1": -60, "end": -60}),
                            ("left open long ago", {"t0": -9 * 3600, "t1": -8 * 3600})):
            with self.subTest(name):
                self.assertEqual(self._gr([(1, 600)], other), {"설계": 1})

    def test_unreadable_runs_file_leaves_the_later_gate_out(self):
        os.makedirs(self.marks, exist_ok=True)
        bad = os.path.join(self.marks, "sess-0003.runs.json")
        with open(bad, "w", encoding="utf-8") as f:
            f.write("{")
        self.assertEqual(self._gr([(1, 600)]), {})
        self.assertEqual(self._gr([(0, -1)]), {"설계": 0})

    def test_next_request_ends_the_old_run_at_its_agents_end(self):
        """No untagged call in between: the same pipeline's next request writes the old run's row, soon or after IDLE_S."""
        for name, wait in (("soon", 3600), ("idle", self.IDLE + 3600)):
            for how in ("dispatch", "skip"):
                with self.subTest("%s %s" % (name, how)):
                    self._reset()
                    if os.path.exists(self.lf):
                        os.remove(self.lf)
                    self._skip("설계")
                    self.agent("d1", V._handback("done"))
                    self.assertIsNone(self.ev("PreToolUse", "구현", bg=True))
                    self.ev("PostToolUse", "구현", bg=True, resp={"agentId": "d1"})
                    self.agent("d1", V._running(), append=True)
                    self._skip(*self.REST[1:])
                    self.agent("d1", V._handback("fixed"), append=True)
                    end = self._ended()
                    self.t += wait
                    if how == "skip":
                        self._skip("설계")
                    else:
                        self.assertIsNone(self.ev("PreToolUse", "설계"))
                    self.assertEqual([(x["end"], x["ss"]["구현"]["s"]) for x in self._rows()], [(end, "done")])
                    self.assertLess(self._rows()[0]["ss"]["구현"]["sec"], 60)
                    self.assertEqual((self.run_()["cur"] or "설계", self.run_()["end"]), ("설계", 0))

    def _refused(self, result=True):
        """A SendMessage to 설계's agent refused before it ran: Pre, no Post, and its result in the transcript."""
        self.t += 1
        self.assertIsNone(self._call({
            "hook_event_name": "PreToolUse", "tool_name": "SendMessage", "session_id": SID, "cwd": self.proj, "tool_use_id": "toolu_R1",
            "tool_input": {"summary": "[pl:%s/설계] more" % N, "to": "d1", "message": "m"}, "transcript_path": self.tp}))
        self.assertEqual((self.run_()["inflight"]["설계"], self.run_()["st"]["설계"]["n"]), (1, 2))
        with open(self.tp, "a", encoding="utf-8") as f:
            f.write(json.dumps({"type": "user", "message": {"role": "user", "content": [
                {"type": "tool_result", "tool_use_id": "toolu_R1" if result else "toolu_X", "is_error": True, "content": "no"}]}}) + "\n")

    def test_refused_continuation_does_not_keep_the_run_open(self):
        with self.subTest("skips after it"):
            self._bg_design(judges=())
            self._refused()
            self._skip(*self.REST)
            self.assertEqual((self.run_()["end"], [x["ss"]["설계"]["n"] for x in self._rows()]), (self.t, [1]))
        for name, seen in (("skips first", True), ("skips first, result past the read tail", False)):
            with self.subTest(name):
                self._reset()
                os.remove(self.lf)
                self._skipped_early()
                self._refused(seen)
                self._bash()
                self.assertEqual(self.run_()["end"], 0)
                self.t += self.IDLE + 60
                self._bash()
                self.assertEqual([x["ss"]["설계"]["n"] for x in self._rows()], [1])
                self.assertTrue(self.run_()["end"])

    def test_last_stage_agent_ended_waits_for_the_commit(self):
        """cur = the last stage: an ended agent settles nothing, main's commit closes the run and is stamped."""
        self._skip(*("설계",) + self.REST[:-1])
        self.agent("d1", V._handback("live ok"))
        self.assertIsNone(self.ev("PreToolUse", self.REST[-1], bg=True))
        self.ev("PostToolUse", self.REST[-1], bg=True, resp={"agentId": "d1"})
        self._ended()
        self.t += self.IDLE - 60
        self._bash()
        self.assertEqual((self.run_()["cur"], self.run_()["end"], self._rows()), (self.REST[-1], 0, []))
        self._bash(cmd="git commit -m x")
        self.assertEqual((self.run_()["end"], self.run_()["st"][self.REST[-1]]["cm"]), (self.t, [self.t]))

    def test_unsettled_run_stays_open_on_next_call(self):
        cases = {"continuation unanswered": (V._handback("x") + V._prompt(), self.REST),
                 "a stage left": (V._handback("x"), self.REST[:-1]), "nothing skipped": (V._handback("x"), ())}
        for name, (recs, skips) in cases.items():
            with self.subTest(name):
                self._reset()
                self._bg_design(recs=recs, judges=())
                self._skip(*skips)
                self._ended()
                self.t += self.IDLE + 60
                self._bash()
                self.assertEqual((self.run_()["end"], self.run_()["st"]["설계"]["s"], self._rows()), (0, "run", []))

    def test_bg_stage_later_stage_not_skipped_keeps_run_open(self):
        self._bg_design()
        self._skip("구현", "검증", "라이브 검증")   # 리뷰 neither run nor skipped
        self.assertEqual((self.run_()["end"], self._rows()), (0, []))

    def test_bg_stage_pending_return_keeps_run_open(self):
        self.to_review()
        self.agent("a1", V._handback("VERDICT: BLOCKING"))
        self.review(["a1"])
        self.agent("impl1", V._handback("fixed"))
        self.t += 1
        self.assertIsNone(self.ev("PreToolUse", "구현", bg=True))
        self.ev("PostToolUse", "구현", bg=True, resp={"agentId": "impl1"})
        self.assertEqual(self.run_()["ret"], "재검증")
        self._skip("검증", "리뷰", "라이브 검증")
        self.assertEqual((self.run_()["end"], self._rows()), (0, []))

    def test_main_run_stage_keeps_run_open(self):
        self.ev("PreToolUse", "설계", tool="Bash")
        self._skip(*self.REST)
        r = self.run_()
        self.assertEqual((r["st"]["설계"]["m"], r["st"]["설계"]["s"], r["end"], self._rows()), (True, "run", 0, []))

    def _reset(self):
        for fn in os.listdir(self.subs):
            os.remove(os.path.join(self.subs, fn))
        p = os.path.join(self.marks, SID + ".runs.json")
        if os.path.exists(p):
            os.remove(p)
        self.t += 10


if __name__ == "__main__":
    unittest.main()
