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
        p = mock.patch.object(H, "_head", lambda proj: "abc1234")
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
        with mock.patch.object(H, "_nudge", lambda *a: None):
            return self._call(ev)

    def test_contract_literals(self):
        """Shared with chouette/pl_judge.py (slice s3)."""
        self.assertEqual(H.JUDGE_ID.pattern, "[a-z0-9-]{1,32}")
        self.assertEqual(H.JD_WHY, ("missing", "malformed", "running", "rubric"))
        self.assertEqual(H.JUDGE_TAG.pattern, r"\[pl-judge:([a-z0-9-]{1,40})/([^\]\n=]{1,40})=(a|b)\]")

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
                    self.assertTrue(v in H.JD_WHY or set(v) <= {"y", "n"})

    def test_r4_unreadable_rubric(self):
        cases = {"bad json": "{", "too big": json.dumps(dict(RUBRIC, pad="x" * (H.RUBRIC_MAX + 1))),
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
        self.assertEqual(H._rubric_ids(self.proj, st), IDS)
        real = os.path.join(self.tmp, "elsewhere-rubrics")
        os.rename(self.rub, real)
        os.symlink(real, self.rub)
        self.assertIsNone(H._rubric_ids(self.proj, st))
        os.remove(self.rub)
        os.rename(real, self.rub)
        cl, real_cl = os.path.join(self.proj, ".claude"), os.path.join(self.tmp, "elsewhere-claude")
        os.rename(cl, real_cl)
        os.symlink(real_cl, cl)
        self.assertIsNone(H._rubric_ids(self.proj, st))

    def _reset(self):
        for fn in os.listdir(self.subs):
            os.remove(os.path.join(self.subs, fn))
        p = os.path.join(self.marks, SID + ".runs.json")
        if os.path.exists(p):
            os.remove(p)
        self.t += 10


if __name__ == "__main__":
    unittest.main()
