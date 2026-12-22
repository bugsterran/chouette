"""PreToolUse hook hooks/pl_mark.py: untagged Agent/Task in a pipeline project is denied every time until tagged. Tmp dirs only."""
import importlib.util
import io
import json
import os
import shutil
import tempfile
import unittest
from unittest import mock

from tests._plflow import own, siblings

_P = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "hooks", "pl_mark.py")
_spec = importlib.util.spec_from_file_location("pl_mark_hook", _P)
H = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(H)


def _keep_flow_dirs(case):
    """Restore plf_base HOME_DIR/DATA_DIR after `case`.
    ⚠pl_mark._flow() writes them and never restores; plf_base is shared through sys.modules with every other test."""
    base = own(H._flow(), "HOME_DIR")
    for k in ("HOME_DIR", "DATA_DIR"):
        case.addCleanup(setattr, base, k, getattr(base, k))


class Nudge(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)
        _keep_flow_dirs(self)
        self.proj = os.path.join(self.tmp, "proj")
        os.makedirs(os.path.join(self.proj, ".claude", "pipelines"))
        with open(os.path.join(self.proj, ".claude", "pipelines", "db-migration.json"), "w", encoding="utf-8") as f:
            f.write("{}")
        self.cfg = os.path.join(self.tmp, "config.local.json")
        for k, v in (("MARK_DIR", os.path.join(self.tmp, "plmark")),
                     ("CONFIG_PATH", self.cfg), ("HOME_DIR", self.tmp), ("DATA_DIR", self.tmp)):
            p = mock.patch.object(H, k, v)
            p.start()
            self.addCleanup(p.stop)

    def _run(self, desc, tool="Agent", cwd=None, sid="sess-0001"):
        ev = {"tool_name": tool, "session_id": sid, "cwd": cwd or self.proj,
              "tool_input": {"summary" if tool == "SendMessage" else "description": desc}}
        out = io.StringIO()
        with mock.patch("sys.stdin", io.StringIO(json.dumps(ev))), mock.patch("sys.stdout", out):
            H.main()
        v = out.getvalue()
        return json.loads(v)["hookSpecificOutput"] if v else None

    def test_deny_every_untagged(self):
        o = self._run("fix the thing")
        self.assertEqual(o["permissionDecision"], "deny")
        self.assertIn("db-migration", o["permissionDecisionReason"])
        self.assertNotIn("fix the thing", o["permissionDecisionReason"])   # metadata only
        self.assertIsNotNone(self._run("fix the thing"))   # not once per session: mixed tagging lit runs in part
        self.assertIsNotNone(self._run("other", tool="Task", sid="sess-0002"))

    def test_tagged_pass(self):
        self.assertIsNone(self._run("[pl:db-migration/구현] x"))
        self.assertIsNone(self._run("[pl:-] x"))
        self.assertIsNotNone(self._run("x"))

    def test_r1_judge_tag_not_nudged(self):
        """R1: a judge pass carries [pl-judge:...], not a stage tag: it passes the nudge and clears main's mark."""
        self.assertIsNone(self._run("[pl-judge:db-migration/구현=a] judge"))
        self.assertIsNone(self._run("[pl-judge:db-migration/구현=b] judge", tool="Task"))
        mark = os.path.join(self.tmp, "plmark", "sess-0001.json")
        os.makedirs(os.path.dirname(mark), exist_ok=True)
        with open(mark, "w", encoding="utf-8") as f:
            f.write("{}")
        self._run("[pl-judge:db-migration/구현=a] judge")
        self.assertFalse(os.path.exists(mark))
        self.assertIsNotNone(self._run("[pl-judgement] x"))   # only the judge tag counts

    def test_misshapen_tags_are_denied(self):
        # ⚠pl_flow treats these as untagged and leaves the Agent deny to pl_mark: a prefix check let them through both.
        for d in ("[pl-judge:db-migration/구현] judge", "[pl-judge:db-migration/구현=c] judge",
                  "[pl-judge:] judge", "[pl:db-migration] x", "[pl:db-migration/구현 x"):
            o = self._run(d)
            self.assertIsNotNone(o, d)
            self.assertEqual(o["permissionDecision"], "deny")
        self.assertIn("=a|b]", self._run("[pl-judge:x] j")["permissionDecisionReason"])
        self.assertNotIn("=a|b]", self._run("[pl:x] j")["permissionDecisionReason"])

    def test_judge_pattern_same_as_pl_flow(self):
        sp = importlib.util.spec_from_file_location("pl_flow_pin", os.path.join(os.path.dirname(_P), "pl_flow.py"))
        fl = importlib.util.module_from_spec(sp)
        sp.loader.exec_module(fl)
        self.assertEqual((H.TAG.pattern, H.JUDGE_TAG.pattern), (own(fl, "TAG").TAG.pattern, own(fl, "JUDGE_TAG").JUDGE_TAG.pattern))

    def test_other_tools_and_projects_pass(self):
        self.assertIsNone(self._run("x", tool="SendMessage"))
        self.assertIsNone(self._run("x", tool="Bash"))
        self.assertIsNone(self._run("x", cwd=self.tmp))                    # no pipelines
        self.assertIsNone(self._run("x", cwd="relative"))
        with open(self.cfg, "w", encoding="utf-8") as f:
            json.dump({"pipeline_apply": {"mode": "off"}}, f)
        self.assertIsNone(self._run("x"))                                   # «적용» off: no nudge

    def test_lists_known_project_pipelines(self):
        sid = os.path.join(self.tmp, "chouette")
        os.makedirs(os.path.join(sid, ".claude", "pipelines"))
        with open(os.path.join(sid, ".claude", "pipelines", "arch-map.json"), "w", encoding="utf-8") as f:
            f.write("{}")
        cj = os.path.join(self.tmp, "known.json")
        with open(cj, "w", encoding="utf-8") as f:
            json.dump({"projects": {self.proj: {}, sid: {}}}, f)
        with mock.patch.object(own(H._flow(), "CLAUDE_JSON"), "CLAUDE_JSON", cj):
            r = self._run("x")["permissionDecisionReason"]
        self.assertIn("db-migration", r)
        self.assertIn("arch-map (chouette)", r)                              # cross-repo run name reads as valid
        self.assertEqual(r.count("db-migration"), 1)                         # own project not listed twice
        self.assertNotIn("arch-map", self._run("x")["permissionDecisionReason"])   # unknown project: not listed

    def test_no_platform_bytes_identical(self):
        ev = json.dumps({"tool_name": "Agent", "session_id": "sess-0001", "cwd": self.proj,
                         "tool_input": {"description": "x"}})
        want = json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                           "permissionDecisionReason": H.nudge({"cwd": self.proj}, "sess-0001", "x")}})
        for argv in ([], ["--platform", "cc"]):
            out = io.StringIO()
            with mock.patch("sys.stdin", io.StringIO(ev)), mock.patch("sys.stdout", out):
                H.main(argv)
            self.assertEqual(out.getvalue(), want)


class ShellMarker(unittest.TestCase):
    """--platform: a shell command that starts with a marker sets the mark; metadata only."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)
        _keep_flow_dirs(self)
        self.marks = os.path.join(self.tmp, "plmark")
        p = mock.patch.object(H, "MARK_DIR", self.marks)
        p.start()
        self.addCleanup(p.stop)
        self.path = os.path.join(self.marks, "sess-0001.json")

    def _run(self, cmd, argv=("--platform", "gemini"), tool="run_shell_command", event="BeforeTool"):
        ev = {"hook_event_name": event, "tool_name": tool, "session_id": "sess-0001", "cwd": self.tmp,
              "tool_input": {"command": cmd}}
        out = io.StringIO()
        with mock.patch("sys.stdin", io.StringIO(json.dumps(ev))), mock.patch("sys.stdout", out):
            H.main(list(argv))
        return out.getvalue()

    def mark(self):
        with open(self.path, encoding="utf-8") as f:
            return json.load(f)

    def test_gemini_marker_holds(self):
        self.assertEqual(self._run('echo "[pl:chouette-change/구현] secret text"'), "")
        m = self.mark()
        self.assertEqual(sorted(m), ["cwd", "hold", "name", "t", "title"])   # never the command
        self.assertEqual((m["name"], m["title"], m["hold"]), ("chouette-change", "구현", 1))
        self._run("[pl-end:chouette-change/구현|fail]")
        self.assertNotIn("hold", self.mark())
        self._run("# [pl:-]")
        self.assertFalse(os.path.exists(self.path))

    def test_not_a_marker(self):
        self._run('grep "[pl:" -r .')
        self._run('ls | grep "[pl:chouette-change/구현]"')   # `ls; echo "[pl:..]"` counts since mark_match segments
        self._run('echo "[pl:chouette-change/구현]"', event="AfterTool")
        self._run('echo "[pl:chouette-change/구현]"', argv=())                              # cc: command ignored
        self._run('echo "[pl:chouette-change/구현]"', argv=("--platform", "cc"), tool="Bash")
        self._run('echo "[pl:chouette-change/구현]"', argv=("--platform", "nope"))
        self.assertFalse(os.path.exists(self.path))

    def test_codex_bash_and_argv_list(self):
        self._run(["bash", "-lc", ": [pl:chouette-change/검증]"], argv=("--platform", "codex"), tool="shell",
                  event="PreToolUse")
        self.assertEqual(self.mark()["title"], "검증")
        os.remove(self.path)
        self._run("echo [pl:chouette-change/리뷰]", argv=("--platform", "codex"), tool="Bash", event="PreToolUse")
        self.assertEqual(self.mark()["title"], "리뷰")

    def _raw(self, ev, plat="copilot"):
        out = io.StringIO()
        with mock.patch("sys.stdin", io.StringIO(json.dumps(ev))), mock.patch("sys.stdout", out):
            H.main(["--platform", plat])
        return out.getvalue()

    def test_R1_copilot_bash_command_marker(self):
        self.assertEqual(self._run("echo [pl:chouette-change/구현]", argv=("--platform", "copilot"), tool="bash",
                                   event="PreToolUse"), "")
        self.assertEqual(self.mark()["title"], "구현")

    def test_R1_copilot_description_tag(self):
        ev = {"sessionId": "sess-0001", "toolName": "bash", "cwd": self.tmp,
              "toolArgs": json.dumps({"command": "ls secret-cmd", "description": "[pl:chouette-change/검증] secret desc"})}
        self.assertEqual(self._raw(ev), "")
        with open(self.path, encoding="utf-8") as f:
            raw = f.read()
        self.assertNotIn("secret", raw)   # neither the description nor the command is stored
        m = json.loads(raw)
        self.assertEqual(sorted(m), ["cwd", "hold", "name", "t", "title"])
        self.assertEqual(m["title"], "검증")
        # command marker wins over the description
        ev["toolArgs"] = json.dumps({"command": ": [pl:chouette-change/리뷰]", "description": "[pl:-]"})
        self._raw(ev)
        self.assertEqual(self.mark()["title"], "리뷰")
        ev["toolArgs"] = json.dumps({"command": "ls", "description": "[pl:-] cleanup"})
        self._raw(ev)
        self.assertFalse(os.path.exists(self.path))

    def test_R1_copilot_grep_not_marker(self):
        ev = {"sessionId": "sess-0001", "toolName": "bash", "cwd": self.tmp,
              "toolArgs": json.dumps({"command": 'grep "[pl:chouette-change/구현]" x', "description": "search [pl:x/y]"})}
        self._raw(ev)
        ev["toolResult"] = {"resultType": "success"}   # Post: never marks
        ev["toolArgs"] = json.dumps({"command": "ls", "description": "[pl:chouette-change/구현]"})
        self._raw(ev)
        self.assertFalse(os.path.exists(self.path))

    def test_R1_description_ignored_off_copilot(self):
        for plat, tool in (("codex", "Bash"), ("cursor", "Shell"), ("gemini", "run_shell_command")):
            self._raw({"hook_event_name": "PreToolUse", "session_id": "sess-0001", "tool_name": tool, "cwd": self.tmp,
                       "tool_input": {"command": "ls", "description": "[pl:chouette-change/구현]"}}, plat)
        self.assertFalse(os.path.exists(self.path))

    def test_platforms_match_ext_store(self):
        from tests._load import chouette
        self.assertEqual(set(H.PLATFORMS) - {"cc"}, set(chouette("ext_store").EXT_PLAT))


class DeniedBash(unittest.TestCase):
    """A tagged Bash that pl_flow denies (undeclared jump, unknown stage) writes no plmark."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)
        self.proj = os.path.join(self.tmp, "proj")
        os.makedirs(os.path.join(self.proj, ".claude", "pipelines"))
        with open(os.path.join(self.proj, ".claude", "pipelines", "pv.json"), "w", encoding="utf-8") as f:
            json.dump({"stages": [{"title": "fix", "agent": "a"}, {"title": "verify", "agent": "b"},
                                  {"title": "live", "agent": "main"}]}, f)
        self.marks = os.path.join(self.tmp, "plmark")
        _keep_flow_dirs(self)
        fl = H._flow()
        for obj, k, v in ((H, "MARK_DIR", self.marks), (H, "CONFIG_PATH", os.path.join(self.tmp, "c.json")),
                          (H, "HOME_DIR", self.tmp), (H, "DATA_DIR", self.tmp), (fl, "MARK_DIR", self.marks),
                          (fl, "CONFIG_PATH", os.path.join(self.tmp, "c.json")), (fl, "_now", lambda: 1000.0),
                          (fl, "CLAUDE_JSON", os.path.join(self.tmp, "none.json")),
                          (fl, "PROJ_STORE", os.path.join(self.tmp, "none2.json"))):
            p = mock.patch.object(own(obj, k), k, v)
            p.start()
            self.addCleanup(p.stop)
        os.makedirs(self.marks)
        with open(os.path.join(self.marks, "sess-0001.runs.json"), "w", encoding="utf-8") as f:
            json.dump({"v": 1, "runs": {"pv": {"cwd": self.proj, "proj": self.proj, "t0": 990.0, "t1": 990.0,
                                               "cur": "fix", "done": [], "inflight": {}, "ret": "", "loops": {},
                                               "skipok": [], "end": 0, "st": {"fix": {"s": "run", "t0": 990.0,
                                                                                     "t1": 990.0, "n": 1}}}}}, f)
        self.path = os.path.join(self.marks, "sess-0001.json")

    def _bash(self, desc):
        ev = {"tool_name": "Bash", "session_id": "sess-0001", "cwd": self.proj, "tool_input": {"description": desc}}
        with mock.patch("sys.stdin", io.StringIO(json.dumps(ev))), mock.patch("sys.stdout", io.StringIO()):
            H.main([])

    def test_jump_and_unknown_stage_not_marked(self):
        self._bash("[pl:pv/live] restart")          # skips «verify»: pl_flow denies it
        self.assertFalse(os.path.exists(self.path))
        self._bash("[pl:pv/nope] x")                # unknown stage: denied too
        self.assertFalse(os.path.exists(self.path))
        self._bash("[pl:pv/verify] x")              # next stage: allowed, marked
        with open(self.path, encoding="utf-8") as f:
            self.assertEqual(json.load(f)["title"], "verify")

    def test_plugin_copies_byte_identical(self):
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        for n in ["pl_mark.py", "pl_flow.py"] + [os.path.basename(m.__file__) for m in siblings(H._flow())]:
            with open(os.path.join(root, "hooks", n), "rb") as a, open(os.path.join(root, "plugin", "hooks", n), "rb") as b:
                self.assertEqual(a.read(), b.read(), n)


if __name__ == "__main__":
    unittest.main()
