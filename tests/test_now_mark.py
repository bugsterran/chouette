"""«now» line hook: hooks/now_mark.py writes {v, sid, aid?, u, k, n, g, t0[, t1, ok]} per session/subagent. Tmp dirs only."""
import ast
import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from tests._fs import assert_mode   # POSIX-only mode check: Windows st_mode reflects only the read-only bit

_P = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "hooks", "now_mark.py")
_spec = importlib.util.spec_from_file_location("now_mark_hook", _P)
H = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(H)

SID = "0123abcd-0000-4000-8000-0123456789ab"
AID = "a1b2c3d4e5f6"
NOW = 1_800_000_000.0
SECRET = "rm -rf /w/private-notes"


def _ev(event, name, ti=None, u="toolu_01", **kw):
    ev = {"hook_event_name": event, "session_id": SID, "tool_name": name, "tool_use_id": u,
          "tool_input": ti if ti is not None else {}}
    ev.update(kw)
    return ev


class NowMark(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)
        self.marks = os.path.join(self.tmp, "nowmark")
        p = mock.patch.object(H, "MARK_DIR", self.marks)
        p.start()
        self.addCleanup(p.stop)

    def _hook(self, ev, raw=None, t=NOW):
        with mock.patch("sys.stdin", io.StringIO(raw if raw is not None else json.dumps(ev))), \
                mock.patch.object(H.time, "time", return_value=t), \
                mock.patch("sys.stdout", io.StringIO()) as out:
            H.main()
        self.assertEqual(out.getvalue(), "")
        if os.path.isdir(self.marks) and not os.path.islink(self.marks):
            for n in os.listdir(self.marks):     # the frozen clock is the write time, so the prune sees a fresh file
                os.utime(os.path.join(self.marks, n), (t, t))

    def _rec(self, name=SID + ".json"):
        with open(os.path.join(self.marks, name), "rb") as f:
            raw = f.read()
        self.assertLess(len(raw), 1024)
        return json.loads(raw.decode("utf-8"))

    def _all_bytes(self):
        out = b""
        for n in os.listdir(self.marks):
            with open(os.path.join(self.marks, n), "rb") as f:
                out += f.read()
        return out

    def test_r1_records_per_kind(self):
        cases = (("Edit", {"file_path": "/r/a.py", "old_string": "x"}, "edit", "/r/a.py"),
                 ("Write", {"file_path": "/r/b.py", "content": "x"}, "edit", "/r/b.py"),
                 ("MultiEdit", {"file_path": "/r/c.py", "edits": []}, "edit", "/r/c.py"),
                 ("NotebookEdit", {"notebook_path": "/r/n.ipynb", "new_source": "x"}, "edit", "/r/n.ipynb"),
                 ("Read", {"file_path": "/r/d.py"}, "read", "/r/d.py"),
                 ("Bash", {"command": "ls", "description": "List files"}, "bash", "List files"),
                 ("Agent", {"description": "d", "prompt": "p"}, "agent", ""),
                 ("Task", {"description": "d", "prompt": "p"}, "agent", ""),
                 ("Grep", {"pattern": "x"}, "tool", ""),
                 ("mcp__chouette__chouette_todo", {"text": "x"}, "tool", ""))
        for name, ti, k, g in cases:
            self._hook(_ev("PreToolUse", name, ti))
            self.assertEqual(self._rec(), {"v": 1, "sid": SID, "u": "toolu_01", "k": k, "n": name, "g": g, "t0": NOW,
                                           "o": ["toolu_01"]},
                             name)
        assert_mode(self, os.path.join(self.marks, SID + ".json"), 0o644)

    def test_r1_subagent_own_file(self):
        self._hook(_ev("PreToolUse", "Read", {"file_path": "/r/a.py"}, agent_id=AID, agent_type="x"))
        self.assertEqual(sorted(os.listdir(self.marks)), [SID + "." + AID + ".json"])
        self.assertEqual(self._rec(SID + "." + AID + ".json")["aid"], AID)
        self._hook(_ev("PreToolUse", "Bash", {"description": "main"}, u="toolu_02"))
        self.assertEqual(self._rec()["g"], "main")
        self.assertEqual(self._rec(SID + "." + AID + ".json")["g"], "/r/a.py")

    def test_r2_post_and_failure_close_open_record(self):
        self._hook(_ev("PreToolUse", "Bash", {"description": "Run tests"}))
        self._hook(_ev("PostToolUse", "Bash", {"description": "Run tests"}, tool_response={"stdout": SECRET}), t=NOW + 3)
        r = self._rec()
        self.assertEqual((r["t0"], r["t1"], r["ok"]), (NOW, NOW + 3, 1))
        self._hook(_ev("PreToolUse", "Bash", {"description": "Run tests"}, u="toolu_02"), t=NOW + 4)
        self._hook(_ev("PostToolUseFailure", "Bash", {}, u="toolu_02", error=SECRET), t=NOW + 9)
        r = self._rec()
        self.assertEqual((r["u"], r["t1"], r["ok"]), ("toolu_02", NOW + 9, 0))
        self.assertNotIn(SECRET.encode(), self._all_bytes())

    def _agents(self, ids, t=NOW):
        for i, u in enumerate(ids):
            self._hook(_ev("PreToolUse", "Agent", {"description": "d", "prompt": "p"}, u=u), t=t + i)

    def test_r1_parallel_agents_stay_open_until_all_done(self):
        self._agents(["A1", "A2", "A3"])
        self._hook(_ev("PostToolUse", "Agent", {}, u="A3"), t=NOW + 10)
        r = self._rec()
        self.assertNotIn("t1", r)
        self.assertEqual((r["u"], r["k"], r["o"]), ("A3", "agent", ["A1", "A2"]))
        self._hook(_ev("PostToolUse", "Agent", {}, u="A1"), t=NOW + 11)
        self.assertNotIn("t1", self._rec())
        self._hook(_ev("PostToolUse", "Agent", {}, u="A2"), t=NOW + 12)
        r = self._rec()
        self.assertEqual((r["t1"], r["ok"]), (NOW + 12, 1))
        self.assertFalse({"o", "p", "bad"} & set(r))

    def test_r1_parallel_one_failure_is_not_ok(self):
        self._agents(["A1", "A2", "A3"])
        self._hook(_ev("PostToolUse", "Agent", {}, u="A3"), t=NOW + 10)
        self._hook(_ev("PostToolUseFailure", "Agent", {}, u="A1"), t=NOW + 11)
        self._hook(_ev("PostToolUse", "Agent", {}, u="A2"), t=NOW + 12)
        self.assertEqual((self._rec()["t1"], self._rec()["ok"]), (NOW + 12, 0))
        self._agents(["B1"], t=NOW + 20)      # next batch starts clean
        self._hook(_ev("PostToolUse", "Agent", {}, u="B1"), t=NOW + 21)
        self.assertEqual(self._rec()["ok"], 1)

    def test_r1_parallel_unknown_id_noop(self):
        self._agents(["A1", "A2"])
        before = self._rec()
        self._hook(_ev("PostToolUse", "Agent", {}, u="Z9"), t=NOW + 10)
        self._hook(_ev("PostToolUseFailure", "Agent", {}, u="Z9"), t=NOW + 11)
        self.assertEqual(self._rec(), before)

    def test_r1_parallel_cap_drops_oldest(self):
        ids = ["A%02d" % i for i in range(20)]
        self._agents(ids)
        self.assertEqual(self._rec()["o"], ids[-H.O_MAX:])
        self._hook(_ev("PostToolUse", "Agent", {}, u="A00"), t=NOW + 30)   # dropped id: no-op
        self.assertEqual(len(self._rec()["o"]), H.O_MAX)

    def test_r1_denied_call_does_not_stick(self):
        # A denied Pre gets no Post: once a later batch has a Post, the next Pre starts a fresh set.
        self._agents(["X1"])
        self._hook(_ev("PreToolUse", "Read", {"file_path": "/r/a.py"}, u="Y1"), t=NOW + 5)
        self._hook(_ev("PostToolUse", "Read", {}, u="Y1"), t=NOW + 6)
        self._hook(_ev("PreToolUse", "Read", {"file_path": "/r/b.py"}, u="Z1"), t=NOW + 8)
        self.assertEqual(self._rec()["o"], ["Z1"])
        self._hook(_ev("PostToolUse", "Read", {}, u="Z1"), t=NOW + 9)
        self.assertEqual((self._rec()["t1"], self._rec()["ok"]), (NOW + 9, 1))

    def _transcript(self, results, name="s.jsonl"):
        tp = os.path.join(self.tmp, name)
        os.makedirs(os.path.dirname(tp), exist_ok=True)
        with open(tp, "w", encoding="utf-8") as f:
            f.write(json.dumps({"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "D1"}]}}) + "\n")
            for u in results:
                f.write(json.dumps({"type": "user", "message": {"content": [
                    {"type": "tool_result", "tool_use_id": u, "is_error": True, "content": SECRET}]}}) + "\n")
        return tp

    def test_r1_denied_call_then_batch_of_two_closes(self):
        # Denied D1 (no Post), then a new batch X1+X2 with no Post in between: D1 has a result in the transcript.
        tp = self._transcript(["D1"])
        self._hook(_ev("PreToolUse", "Agent", {}, u="D1", transcript_path=tp))
        self._hook(_ev("PreToolUse", "Agent", {}, u="X1", transcript_path=tp), t=NOW + 9)
        self._hook(_ev("PreToolUse", "Agent", {}, u="X2", transcript_path=tp), t=NOW + 19)
        self.assertEqual(self._rec()["o"], ["D1", "X1", "X2"])
        self._hook(_ev("PostToolUse", "Agent", {}, u="X2", transcript_path=tp), t=NOW + 30)
        r = self._rec()
        self.assertEqual(r["o"], ["X1"])          # running sibling (no result yet) stays open
        self.assertNotIn("t1", r)
        self._hook(_ev("PostToolUse", "Agent", {}, u="X1", transcript_path=tp), t=NOW + 31)
        r = self._rec()
        self.assertEqual((r["t1"], r["ok"]), (NOW + 31, 1))
        self.assertNotIn(SECRET.encode(), self._all_bytes())

    def test_r1_denied_call_subagent_transcript_and_unreadable(self):
        main = os.path.join(self.tmp, SID + ".jsonl")
        self._transcript(["D1"], name=os.path.join(SID, "subagents", "agent-" + AID + ".jsonl"))
        sub = SID + "." + AID + ".json"
        for u in ("D1", "X1"):
            self._hook(_ev("PreToolUse", "Read", {}, u=u, agent_id=AID, transcript_path=main))
        self._hook(_ev("PostToolUse", "Read", {}, u="X1", agent_id=AID, transcript_path=main), t=NOW + 2)
        self.assertEqual(self._rec(sub)["t1"], NOW + 2)
        # No readable transcript (missing, relative, '..'): the dead id is kept, as before.
        for tp in (os.path.join(self.tmp, "none.jsonl"), "rel.jsonl", self.tmp + "/../x.jsonl", None):
            self._hook(_ev("PreToolUse", "Read", {}, u="D1", transcript_path=tp), t=NOW + 10)
            self._hook(_ev("PreToolUse", "Read", {}, u="X1", transcript_path=tp), t=NOW + 11)
            self._hook(_ev("PostToolUse", "Read", {}, u="X1", transcript_path=tp), t=NOW + 12)
            self.assertEqual(self._rec()["o"], ["D1"], tp)
            self._hook(_ev("PostToolUse", "Read", {}, u="D1"), t=NOW + 13)

    def test_data_dir_matches_config(self):
        # Same expression as chouette/config.py (config itself is not imported: it reads install files at import).
        def expr(path):
            with open(path, encoding="utf-8") as f:
                src = f.read()
            for n in ast.parse(src).body:
                if isinstance(n, ast.Assign) and [getattr(t, "id", None) for t in n.targets] == ["DATA_DIR"]:
                    return ast.dump(n.value)
            return None
        cfg = os.path.join(os.path.dirname(os.path.dirname(_P)), "chouette", "config.py")
        self.assertIsNotNone(expr(_P))
        self.assertEqual(expr(_P), expr(cfg))

    def test_r2_mismatched_or_closed_is_noop(self):
        self._hook(_ev("PreToolUse", "Read", {"file_path": "/r/a.py"}, u="toolu_new"))
        before = self._rec()
        self._hook(_ev("PostToolUse", "Read", {}, u="toolu_old"), t=NOW + 5)
        self.assertEqual(self._rec(), before)
        self._hook(_ev("PostToolUse", "Read", {}, u="toolu_new"), t=NOW + 6)
        self._hook(_ev("PostToolUseFailure", "Read", {}, u="toolu_new"), t=NOW + 7)
        self.assertEqual((self._rec()["t1"], self._rec()["ok"]), (NOW + 6, 1))
        shutil.rmtree(self.marks)
        self._hook(_ev("PostToolUse", "Read", {}, u="toolu_new"))
        self.assertFalse(os.path.exists(self.marks))

    def test_r3_no_tool_input_leak(self):
        self._hook(_ev("PreToolUse", "Bash", {"command": SECRET, "description": "Clean up"}))
        self.assertEqual(self._rec()["g"], "Clean up")
        self.assertNotIn(SECRET.encode(), self._all_bytes())
        self._hook(_ev("PreToolUse", "Bash", {"command": SECRET}))
        self.assertEqual(self._rec()["g"], "")
        self._hook(_ev("PreToolUse", "Grep", {"pattern": SECRET, "path": "/r"}))
        self.assertNotIn(SECRET.encode(), self._all_bytes())
        self._hook(_ev("PreToolUse", "Write", {"file_path": "/r/a.py", "content": SECRET}))
        self._hook(_ev("PreToolUse", "Edit", {"file_path": "/r/a.py", "old_string": SECRET, "new_string": SECRET}),
                   t=NOW + 1)
        self.assertNotIn(SECRET.encode(), self._all_bytes())

    def test_r3_description_one_line_and_cut(self):
        self._hook(_ev("PreToolUse", "Bash", {"description": "Build\nthen\ttest\x1b[31m  now"}))
        self.assertEqual(self._rec()["g"], "Build then test [31m now")
        self._hook(_ev("PreToolUse", "Bash", {"description": "word " * 60}))
        g = self._rec()["g"]
        self.assertLessEqual(len(g), 80)
        self.assertTrue(g.endswith(u"\u2026"))
        self._hook(_ev("PreToolUse", "Read", {"file_path": "/r/" + u"\u4e2d" * 600}))
        self.assertLessEqual(len(self._rec()["g"]), 300)   # _rec also asserts < 1 KB

    def test_guards_write_nothing(self):
        bad = (_ev("PreToolUse", "Read", {"file_path": "/r"}, session_id="../../x"),
               _ev("PreToolUse", "Read", {"file_path": "/r"}, session_id="short"),
               _ev("PreToolUse", "Read", {"file_path": "/r"}, agent_id="../x"),
               _ev("PreToolUse", "Read", {"file_path": "/r"}, agent_id=7),
               _ev("PreToolUse", "bad name!", {}),
               _ev("PreToolUse", "Read", {}, u="../x"),
               _ev("PreToolUse", "Read", {}, u=None),
               _ev("Stop", "Read", {}))
        for ev in bad:
            self._hook(ev)
        for raw in ("not json{", "[1, 2]", "", "null"):
            self._hook(None, raw=raw)
        self.assertFalse(os.path.exists(self.marks))

    def test_guard_symlinked_dir(self):
        real = os.path.join(self.tmp, "elsewhere")
        os.mkdir(real)
        os.symlink(real, self.marks)
        self._hook(_ev("PreToolUse", "Read", {"file_path": "/r/a.py"}))
        self.assertEqual(os.listdir(real), [])

    def test_prune_old_files(self):
        os.makedirs(self.marks)
        old = os.path.join(self.marks, SID[:-1] + "f." + AID + ".json")
        with open(old, "w", encoding="utf-8") as f:
            f.write("{}")
        os.utime(old, (NOW - H.PRUNE_S - 1, NOW - H.PRUNE_S - 1))
        self._hook(_ev("PreToolUse", "Read", {"file_path": "/r/a.py"}))
        self.assertEqual(os.listdir(self.marks), [SID + ".json"])

    def test_garbage_stdin_exits_zero(self):
        r = subprocess.run([sys.executable, _P], input=b"\xff garbage", capture_output=True,
                           env=dict(os.environ, MAILBOX_DIR=self.tmp), timeout=20)
        self.assertEqual((r.returncode, r.stdout), (0, b""))
        self.assertFalse(os.path.exists(self.marks))


if __name__ == "__main__":
    unittest.main()
