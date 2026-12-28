"""hooks/pl_flow.py run ledger: one allow-listed row per ended run in DATA_DIR/eval/<key>/runs.jsonl. Tmp dirs only."""
import hashlib
import json
import os
import unittest
from unittest import mock

from tests._plflow import own
from tests import test_pl_flow as F   # ⚠not `from … import Flow`: its tests would run again here

H = F.H
_Base = type("_Base", (F.Flow,), {k: None for k in dir(F.Flow) if k.startswith("test")})   # helpers only
KEYS = {"name", "t0", "end", "lb", "deny", "dc", "h0", "h1", "ss", "gc", "gr", "sid"}   # gc/gr/sid: findings (#281) — counts, gate exit codes and session id only


class Ledger(_Base):
    def setUp(self):
        super().setUp()
        os.makedirs(os.path.join(self.proj, ".git"))   # the ledger is written for git repos only
        key = hashlib.sha1(os.path.realpath(self.proj).encode("utf-8"), usedforsecurity=False).hexdigest()[:16]
        self.lf = os.path.join(self.tmp, "eval", key, "runs.jsonl")
        p = mock.patch.object(own(H, "_head"), "_head", lambda proj: "abc1234")
        p.start()
        self.addCleanup(p.stop)
        p = mock.patch.dict(os.environ)
        p.start()
        self.addCleanup(p.stop)
        os.environ.pop("CHOUETTE_EVIDENCE", None)   # gate rows come from <DATA_DIR>/evidence.jsonl = self.tmp

    def rows(self):
        if not os.path.exists(self.lf):
            return []
        with open(self.lf, encoding="utf-8") as f:
            return [json.loads(x) for x in f if x.strip()]

    def test_commit_close_row_allow_listed(self):
        self.pre("설계"), self.post("설계"), self.pre("구현")
        self.t += 5
        self._cmd("git commit -m secret-message")
        rows = self.rows()
        self.assertEqual(len(rows), 1)
        self.assertLessEqual(set(rows[0]), KEYS)
        self.assertEqual((rows[0]["name"], rows[0]["t0"], rows[0]["end"], rows[0]["h0"]), (F.N, 1000.0, 1005.0, "abc1234"))
        with open(self.lf, encoding="utf-8") as f:
            raw = f.read()
        self.assertNotIn("secret", raw)
        self._cmd("git commit -m again")   # already ended: no second row
        self.assertEqual(len(self.rows()), 1)

    def test_jump_deny_counted(self):
        self.pre("설계"), self.post("설계")
        self.assertEqual(self.pre("검증")["permissionDecision"], "deny")   # skips 구현
        self._cmd("git commit -m x")
        self.assertEqual(self.rows()[0]["dc"], {"jump": 1})

    def test_last_stage_close(self):
        self.to_review()
        self.pre("리뷰"), self.post("리뷰")
        self.pre("라이브 검증"), self.post("라이브 검증")   # last stage back -> run complete
        rows = self.rows()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["dc"], {})

    def test_denied_commit_writes_no_row(self):
        self.pre("설계"), self.post("설계")
        with mock.patch.object(own(H, "_flow"), "_flow", lambda plat, ev: True):   # a guard denied the commit
            self._cmd("git commit -m x")
        self.assertEqual(self.rows(), [])
        self.assertEqual(self.run_()["end"], 0)

    def test_no_git_no_row(self):
        os.rmdir(os.path.join(self.proj, ".git"))
        self.pre("설계"), self.post("설계")
        self._cmd("git commit -m x")
        self.assertEqual(self.rows(), [])

    def test_same_run_closed_twice_one_row(self):
        r = {"proj": self.proj, "t0": 7.0, "lb": []}
        own(H, "_ledger_add")._ledger_add(r, F.N, 100.0)
        own(H, "_ledger_add")._ledger_add(dict(r), F.N, 119.0)   # the same run closed again from another session's runs file
        own(H, "_ledger_add")._ledger_add(dict(r, t0=8.0), F.N, 120.0)
        self.assertEqual([(x["t0"], x["end"]) for x in self.rows()], [(7.0, 100.0), (8.0, 120.0)])

    def test_cap_keeps_newest(self):
        with mock.patch.object(own(H, "OC_LEDGER_MAX"), "OC_LEDGER_MAX", 3):
            for i in range(5):
                own(H, "_ledger_add")._ledger_add({"proj": self.proj, "t0": i, "lb": [{"f": "a", "g": "b", "n": 1, "x": 1}]}, F.N, 100.0 + i)
        rows = self.rows()
        self.assertEqual([r["end"] for r in rows], [102.0, 103.0, 104.0])
        self.assertEqual(rows[0]["lb"], [{"f": "a", "g": "b", "n": 1}])
        self.assertEqual(sorted(os.listdir(os.path.dirname(self.lf))), ["runs.jsonl"])   # no tmp or lock left behind

    # --- gr: last gate result per gated stage, read from evidence.jsonl at run end ---
    def gate_row(self, ts, mode, rc, repo=None):
        with open(os.path.join(self.tmp, "evidence.jsonl"), "a", encoding="utf-8") as f:
            f.write(json.dumps({"v": 1, "kind": "check", "ts": int(ts), "mode": mode, "rc": rc,
                                "repo": os.path.realpath(repo or self.proj)}) + "\n")

    def to_verify(self):
        for s in ("설계", "구현", "검증"):
            self.t += 10
            self.pre(s), self.post(s)

    def test_gr_newest_gate_row_per_stage(self):
        self.gate_row(1005, "full", 0)             # before the run's stage started
        self.to_verify()                           # 구현 at 1020 (fast), 검증 at 1030 (full)
        self.gate_row(1021, "fast", 0)
        self.gate_row(1031, "full", 0)
        self.gate_row(1035, "full", 1)             # the newest one counts, no loop-back was declared
        self.gate_row(1036, "full", 0, self.tmp)   # another repo
        self.gate_row(1099, "full", 0)             # after the run end
        self.t = 1040.0
        self._cmd("git commit -m x")
        row = self.rows()[0]
        self.assertEqual((row["gc"], row["gr"], row["gt"]), ({}, {"구현": 0, "검증": 1}, {"구현": 1021, "검증": 1035}))

    def test_gr_unknown_leaves_stage_out(self):
        self.to_verify()                           # no evidence file
        self._cmd("git commit -m x")
        self.assertEqual((self.rows()[0]["gr"], "gt" in self.rows()[0]), ({}, False))

    def test_gr_ungraded_gate_and_last_pass(self):
        pipe = json.loads(json.dumps(F.PIPE))
        pipe["stages"][1]["gate"] = "make lint"    # no evidence mode
        self._pipe(pipe)
        self.to_verify()
        self.gate_row(1021, "fast", 0)
        self.gate_row(1031, "full", 1)
        self.t = 1050.0
        self._ev("PreToolUse", "구현", tool="SendMessage"), self._ev("PostToolUse", "구현", tool="SendMessage")
        self.t = 1060.0
        self.pre("검증"), self.post("검증")          # second pass: its own gate has no row yet
        self._cmd("git commit -m x")
        row = self.rows()[0]
        self.assertEqual((row["gc"], row["gr"]), ({"검증": 1}, {}))

    def test_gr_error_keeps_the_row(self):
        self.to_verify()
        with mock.patch.dict("sys.modules", {"pl_guard": None}):   # import fails
            self._cmd("git commit -m x")
        self.assertEqual((len(self.rows()), self.rows()[0]["gr"]), (1, {}))

    # --- an un-ended run replaced by a new one ---
    def idle(self):
        self.t += own(H, "IDLE_S").IDLE_S + 1

    def to_last(self):
        self.to_review()
        self.pre("리뷰"), self.post("리뷰")
        self.t += 10
        self.pre("라이브 검증", tool="Bash")          # main's marker: no Post, the run stays open
        return self.t

    def past(self):
        with open(os.path.join(self.marks, F.SID + ".runs.json"), encoding="utf-8") as f:
            return json.load(f).get("past", {}).get(F.N, [])

    def test_replaced_run_on_last_stage_gets_a_row(self):
        t0, last = self.t, self.to_last()
        self.assertEqual(self.rows(), [])
        self.idle()
        self.pre("설계")
        rows = self.rows()
        self.assertEqual([(r["t0"], r["end"], r["ss"]["라이브 검증"]["s"]) for r in rows], [(t0, last, "done")])
        self.assertIsNone(rows[0]["ss"]["라이브 검증"]["sec"])   # `tail` only: its end was never seen
        self.assertIsInstance(rows[0]["ss"]["리뷰"]["sec"], int)
        self.assertEqual([(p["end"], p["st"]["라이브 검증"]["s"]) for p in self.past()], [(last, "done")])
        self.assertEqual(self.run_()["end"], 0)

    def review_out_rest_skipped(self):
        self.to_review()
        self.t += 10
        self.pre("리뷰")   # still out: the skip below cannot end the run
        self._cmd("true", desc="[pl-skip:%s/라이브 검증] not needed" % F.N)
        self.assertEqual(self.run_()["end"], 0)

    def replace(self):
        """Replace the open run; returns (rows, [archived end])."""
        self.idle()
        self.pre("설계")
        return self.rows(), [p["end"] for p in self.past()]

    def test_replaced_run_rest_skipped_in_flight_gets_no_row(self):
        self.review_out_rest_skipped()
        self.assertEqual(self.replace(), ([], [0]))

    def test_replaced_run_rest_skipped_already_done_keeps_seconds(self):
        self.review_out_rest_skipped()
        self.t += 7
        self.post("리뷰")
        last = self.t
        self.assertEqual(self.run_()["end"], 0)
        rows, ends = self.replace()
        self.assertEqual(([r["end"] for r in rows], ends), ([last], [last]))
        self.assertEqual((rows[0]["ss"]["리뷰"]["s"], rows[0]["ss"]["리뷰"]["sec"]), ("done", 7))

    def test_replaced_run_last_stage_only_dispatched_gets_no_row(self):
        """Pre without a Post: the call was refused or the session was killed."""
        self.to_review()
        self.pre("리뷰"), self.post("리뷰")
        self.t += 10
        self.pre("라이브 검증")
        self.assertEqual(self.replace(), ([], [0]))
        self.assertEqual(self.past()[0]["st"]["라이브 검증"]["s"], "run")

    def bg_last(self):
        self.to_review()
        self.pre("리뷰"), self.post("리뷰")
        self.t += 10
        self.pre("라이브 검증", bg=True), self.post("라이브 검증", bg=True)
        self.assertEqual((self.run_()["fin"], self.run_()["end"]), ("라이브 검증", 0))
        return self.t

    def test_replaced_run_background_last_stage_has_unknown_seconds(self):
        last = self.bg_last()
        rows, ends = self.replace()
        self.assertEqual(([r["end"] for r in rows], ends), ([last], [last]))
        self.assertEqual((rows[0]["ss"]["라이브 검증"]["s"], rows[0]["ss"]["라이브 검증"]["sec"]), ("done", None))

    def test_replaced_run_reached_last_stage_of_an_older_pipeline_file(self):
        """The file got one more stage after the run: `fin` still says the run reached the end it had."""
        last = self.bg_last()
        self._pipe(dict(F.PIPE, stages=F.PIPE["stages"] + [{"title": "배포", "agent": "main"}]))
        self.assertEqual([r["end"] for r in self.replace()[0]], [last])

    def test_replaced_run_last_stage_in_flight_again_gets_no_row(self):
        self.bg_last()
        self.t += 10
        self.pre("라이브 검증")   # sent again, no Post
        self.assertEqual(self.replace(), ([], [0]))

    def test_closed_run_keeps_last_stage_seconds(self):
        self.to_last()
        self.t += 5
        self._cmd("git commit -m x")
        self.assertEqual(self.rows()[0]["ss"]["라이브 검증"]["sec"], 5)

    def test_replaced_run_cut_short_gets_no_row(self):
        self.to_verify()
        self.idle()
        self.pre("설계")
        self.assertEqual(self.rows(), [])
        self.assertEqual([p["end"] for p in self.past()], [0])

    def test_refused_replacement_writes_no_row(self):
        """A dispatch refused for its agent saves nothing, so the old run was not replaced; neither does the dry run of
        bash_denied, and what it queued never reaches the ledger."""
        self.to_last()
        self.idle()
        self.assertEqual(self.pre("설계", sub="wrong-agent")["permissionDecision"], "deny")
        ev = {"hook_event_name": "PreToolUse", "tool_name": "Bash", "session_id": F.SID, "cwd": self.proj,
              "tool_input": {"command": "true"}}
        H.bash_denied(ev, "[pl:%s/설계] x" % F.N, self.marks)
        self.assertEqual(len(own(H, "_REPLACED")._REPLACED), 1)
        self._cmd("true")
        self.assertEqual((self.rows(), self.past(), own(H, "_REPLACED")._REPLACED), ([], [], []))


if __name__ == "__main__":
    unittest.main()
