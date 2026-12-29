"""SubagentStart hook hooks/subagent_brief.py: the test-run line for subagents, under the conditions of pipelines_brief.py. Tmp dirs only."""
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

HOOKS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "hooks")


def _load(name):
    spec = importlib.util.spec_from_file_location(name, os.path.join(HOOKS, name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


B, S = _load("pipelines_brief"), _load("subagent_brief")
OUT = {"hookSpecificOutput": {"hookEventName": "SubagentStart", "additionalContext": B.PIPEFAIL_SUB}}


class SubagentBrief(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.repo, self.data, self.acct = (os.path.join(self.tmp, n) for n in ("repo", "data", "acct"))
        os.makedirs(os.path.join(self.repo, ".git"))
        os.makedirs(self.data)
        self.settings(HOOKS)

    def settings(self, hooks):
        """The account's settings.json with the evidence hook of the folder `hooks`; None = no hook."""
        os.makedirs(self.acct, exist_ok=True)
        g = [{"matcher": "Bash", "hooks": [{"type": "command", "command": 'python3 "%s"' % os.path.join(hooks, "ev_hook.py")}]}] if hooks else []
        with open(os.path.join(self.acct, "settings.json"), "w", encoding="utf-8") as f:
            json.dump({"hooks": {"PostToolUse": g}}, f)

    def event(self, **kw):
        return json.dumps(dict({"hook_event_name": "SubagentStart", "session_id": "sess-0100", "agent_id": "agent-1", "agent_type": "SENTINEL",
                                "cwd": self.repo}, **kw))

    def run_hook(self, stdin, hooks=HOOKS, **kw):
        """(rc, stdout, stderr) of the script as Claude Code runs it."""
        # ⚠Never the live account or data folder
        env = dict({k: v for k, v in os.environ.items() if k not in ("MAILBOX_CONFIG", "PYTHONPATH")}, HOME=self.tmp, USERPROFILE=self.tmp,
                   CLAUDE_CONFIG_DIR=self.acct, MAILBOX_DIR=self.data, PYTHONDONTWRITEBYTECODE="1")
        r = subprocess.run([sys.executable, os.path.join(hooks, "subagent_brief.py")], env=env, timeout=30, stderr=subprocess.PIPE,
                           input=stdin if isinstance(stdin, bytes) else stdin.encode("utf-8"), **dict({"stdout": subprocess.PIPE}, **kw))
        return r.returncode, r.stdout, r.stderr

    def copy(self, sibling):
        """A folder that holds the hook and, unless None, a pipelines_brief.py with the text `sibling`."""
        d = tempfile.mkdtemp(dir=self.tmp)
        shutil.copy(os.path.join(HOOKS, "subagent_brief.py"), d)
        if sibling is not None:
            with open(os.path.join(d, "pipelines_brief.py"), "w", encoding="utf-8") as f:
                f.write(sibling)
        return d

    def test_line_in_a_repo(self):
        """R1"""
        sub = os.path.join(self.repo, "a", "b")
        os.makedirs(sub)
        for cwd in (self.repo, sub):
            rc, out, err = self.run_hook(self.event(cwd=cwd))
            self.assertEqual((rc, json.loads(out.decode("utf-8")), err), (0, OUT, b""))
        self.assertIn("`set -o pipefail;`", B.PIPEFAIL_SUB)
        self.assertNotIn("\n", B.PIPEFAIL_SUB)
        self.assertNotIn("subagent", B.PIPEFAIL_SUB)      # «tell subagents» is for the main session
        self.assertLessEqual(len(B.PIPEFAIL_SUB.encode("utf-8")), 200)

    def test_line_from_the_plugin_folder(self):
        """R1: the plugin has nothing in settings.json; its hooks.json beside the script counts."""
        self.settings(None)
        plug = os.path.join(self.tmp, "cache", "hooks")
        shutil.copytree(os.path.join(os.path.dirname(HOOKS), "plugin", "hooks"), plug, ignore=shutil.ignore_patterns("__pycache__"))
        rc, out, err = self.run_hook(self.event(), hooks=plug)
        self.assertEqual((rc, json.loads(out.decode("utf-8")), err), (0, OUT, b""))

    def test_silent_without_hook_or_repo(self):
        """R2"""
        self.settings(None)
        self.assertEqual(self.run_hook(self.event()), (0, b"", b""))
        self.settings(os.path.join(self.tmp, "other clone", "hooks"))
        self.assertEqual(self.run_hook(self.event()), (0, b"", b""))
        os.remove(os.path.join(self.acct, "settings.json"))
        self.assertEqual(self.run_hook(self.event()), (0, b"", b""))
        self.settings(HOOKS)
        for root, want in (("", False), (self.repo, True)):      # ⚠patched: the tmp folder may itself lie in a repo
            out = io.StringIO()
            with mock.patch.dict(sys.modules, {"pipelines_brief": B}), mock.patch.object(B, "CLAUDE_DIR", self.acct), \
                    mock.patch.object(B, "_git_root", lambda d, r=root: r), mock.patch.object(sys, "path", list(sys.path)), \
                    mock.patch("sys.stdin", io.StringIO(self.event())), mock.patch("sys.stdout", out):
                self.assertEqual(S.main(), 0)
            self.assertEqual(bool(out.getvalue()), want)

    def test_odd_input_and_broken_sibling(self):
        """R2: the subagent starts normally whatever the hook gets or lacks."""
        no_cwd = json.dumps({"hook_event_name": "SubagentStart"})
        for bad in ("", " ", "{bad", "[]", "null", "3", '"x"', "{}", b"\xff\xfe{", "[" * 100000, no_cwd, self.event(cwd="repo"), self.event(cwd=""),
                    self.event(cwd=None), self.event(cwd=3), self.event(cwd=[self.repo]), self.event(cwd=self.repo + "\0"),
                    self.event(cwd=os.path.join(self.tmp, "gone")), self.event(hook_event_name=["SubagentStart"])):
            self.assertEqual(self.run_hook(bad), (0, b"", b""), str(bad)[:80])
        for text in (None, "", "def broken(:\n", "raise RuntimeError('x')\n", "import no_such_module_x\n", "import sys\nsys.exit(3)\n",
                     "PIPEFAIL_SUB = 'x'\ndef _pipefail_line(c):\n    raise OSError(c)\n", "def _pipefail_line(c):\n    return 'x'\n"):
            self.assertEqual(self.run_hook(self.event(), hooks=self.copy(text)), (0, b"", b""), text)

    @unittest.skipIf(os.name == "nt", "POSIX pipes")
    def test_closed_stdout_is_silent(self):
        """R2"""
        r, w = os.pipe()
        os.close(r)
        try:
            self.assertEqual(self.run_hook(self.event(), stdout=w), (0, None, b""))
        finally:
            os.close(w)

    def test_no_brief_no_todo_no_state(self):
        """R4: no pipeline list, no to-do line, and the main session's brief fingerprint stays as it is."""
        d = os.path.join(self.repo, ".claude", "pipelines")
        os.makedirs(d)
        with open(os.path.join(d, "ok.json"), "w", encoding="utf-8") as f:
            json.dump({"v": 1, "name": "ok", "title": "ok", "stages": [{"title": "Fix", "agent": "main"}]}, f)
        mark = os.path.join(self.data, "plbrief", "sess-0100")
        os.makedirs(os.path.dirname(mark))
        with open(mark, "w", encoding="utf-8") as f:
            f.write("parent")
        _rc, out, _err = self.run_hook(self.event())
        self.assertEqual(json.loads(out.decode("utf-8")), OUT)
        for ev in ("SessionStart", "UserPromptSubmit", "SubagentStop", None):
            self.assertEqual(self.run_hook(self.event(hook_event_name=ev)), (0, b"", b""), ev)
        got = {os.path.relpath(os.path.join(p, f), self.data) for p, _d, fs in os.walk(self.data) for f in fs}
        self.assertEqual(got, {os.path.join("plbrief", "sess-0100")})
        with open(mark, encoding="utf-8") as f:
            self.assertEqual(f.read(), "parent")


if __name__ == "__main__":
    unittest.main()
