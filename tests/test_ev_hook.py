"""hooks/ev_hook.py: Bash test/build runs -> evidence rows (tmp DATA_DIR and git fixtures, clock and git patched)."""
import contextlib
import hashlib
import importlib.util
import io
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest import mock

from tests._fs import remove_force, rmtree_force
from tests._load import chouette

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _load(name, rel):
    spec = importlib.util.spec_from_file_location(name, os.path.join(ROOT, rel))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


ev = _load("ev_hook_t", "hooks/ev_hook.py")
SHA = "0123456789abcdef0123456789abcdef01234567"


def jest(failed, passed):
    return "Test Suites: 3 passed, 3 total\nTests:       %s1 skipped, %d passed, %d total\n" % (
        "%d failed, " % failed if failed else "", passed, failed + passed + 1)


VITEST = " Test Files  1 passed (1)\n      Tests  2 passed (2)\n   Start at  08:52:58\n   Duration  148ms\n"


class EvHook(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.data = os.path.join(self.d, "data")
        self.repo = os.path.join(self.d, "repo")
        os.makedirs(os.path.join(self.repo, ".git", "refs", "heads"))
        os.makedirs(os.path.join(self.repo, "sub"))
        with open(os.path.join(self.repo, ".git", "HEAD"), "w", encoding="utf-8") as f:
            f.write("ref: refs/heads/main\n")
        with open(os.path.join(self.repo, ".git", "refs", "heads", "main"), "w", encoding="utf-8") as f:
            f.write(SHA + "\n")
        self.clock = [1000.0]
        self.git = mock.Mock(return_value="")
        for k, v in (("DATA_DIR", self.data), ("EV_FILE", os.path.join(self.data, "evidence.jsonl")),
                     ("START_DIR", os.path.join(self.data, "evstart")), ("NOW", lambda: self.clock[0]),
                     ("git_status", self.git)):
            p = mock.patch.object(ev, k, v)
            p.start()
            self.addCleanup(p.stop)

    def tearDown(self):
        shutil.rmtree(self.d)

    def rows(self):
        try:
            with open(ev.EV_FILE, encoding="utf-8") as f:
                return [json.loads(x) for x in f]
        except OSError:
            return []

    def evt(self, name, cmd, tuid="toolu_01", cwd=None, **extra):
        e = {"hook_event_name": name, "tool_name": "Bash", "tool_use_id": tuid, "cwd": cwd or self.repo,
             "tool_input": {"command": cmd, "description": "run"}}
        e.update(extra)
        return ev.handle(e)

    def test_pattern_table(self):
        hits = {"./gradlew test": "test", "gradle build --info": "build", "./gradlew check": "check",
                "mvn test": "test", "CI=1 npm test": "test", 'FOO="a b" ./gradlew test': "test", "mvn verify -q": "check", "npm test": "test", "npm run build": "build",
                "pnpm lint": "lint", "yarn run test": "test", "pytest -q tests": "test",
                "python -m pytest": "test", "python3 -m pytest -x": "test", "go test ./...": "test",
                "cargo test": "test", "cargo build --release": "build", "cd sub && npm test": "test",
                "npm test 2>&1": "test"}
        for cmd, kind in hits.items():
            got = ev.classify(cmd, self.repo)
            self.assertEqual(got and got[:2], ("hook-" + kind, kind), cmd)
        lost = ("npm test | tail", "npm test; echo", "npm test || true", "npm test\nls")   # the call's rc is not the run's
        for cmd in lost:
            got = ev.classify(cmd, self.repo)
            self.assertEqual((got[:2], got[3]["own_ok"]), (("hook-test", "test"), False), cmd)
        skips = ("npm test &", "npm test --watch", "npm test --watchAll", "gradle test --continuous", "gradle test -t",
                 "scripts/check.sh --fast", "cd x && bash scripts/check.sh", "echo npm test", "ls",
                 "git status", "npm install", "cargo run", "go build", "mvn package")
        for cmd in skips:
            self.assertIsNone(ev.classify(cmd, self.repo), cmd)

    def test_ci_classify(self):
        for cmd in ("gh run watch 123 --exit-status", "gh run view 123 --exit-status", "gh run view --exit-status 123",
                    "gh run watch --exit-status 9 -i 5"):
            self.assertEqual(ev.classify(cmd, self.repo), ("ci", None, os.path.realpath(self.repo), None), cmd)
        for cmd in ("gh run watch 123", "gh run view 123", "gh run watch 1 --exit-status=1", "gh run watch 1 --exit-status -R o/r",
                    "gh run watch 1 --exit-status --repo o/r", "gh run watch 1 --exit-status --repo=o/r",
                    "gh run watch 1 --exit-status | tail", "gh run watch 1 --exit-status && git push",
                    "gh run watch 1 --exit-status &", "gh run list --exit-status", "echo gh run watch 1 --exit-status",
                    "gh run watch --exit-status", "gh run watch --exit-status -i 5", "gh run watch --exit-status --interval=5",
                    "gh run watch 1 --exit-status\nls"):
            self.assertIsNone(ev.classify(cmd, self.repo), cmd)
        other = os.path.join(self.d, "other")
        os.makedirs(os.path.join(other, ".git", "x"))
        got = ev.classify("cd %s && gh run watch 7 --exit-status" % os.path.join(other, ".git", "x"), self.repo)
        self.assertEqual(got, ("ci", None, os.path.realpath(other), None))

    def test_ci_row(self):
        self.assertIsNone(self.evt("PreToolUse", "gh run watch 1 --exit-status"))
        self.assertFalse(os.path.exists(ev.START_DIR))   # no duration for CI
        self.clock[0] = 1050.7
        row = self.evt("PostToolUse", "gh run watch 1 --exit-status", tool_response={"stdout": "SECRET_LOG"})
        self.assertEqual(row, {"v": 1, "kind": "ci", "ts": 1050, "repo": os.path.realpath(self.repo), "head": SHA[:7], "rc": 0})
        row = self.evt("PostToolUseFailure", "gh run view 1 --exit-status", error="Exit code 1\nX build failed")
        self.assertEqual(sorted(row), ["head", "kind", "rc", "repo", "ts", "v"])
        self.assertEqual(row["rc"], 1)
        self.assertEqual(self.rows(), [{"v": 1, "kind": "ci", "ts": 1050, "repo": os.path.realpath(self.repo), "head": SHA[:7], "rc": 0}, row])
        self.git.assert_not_called()
        self.assertIsNone(self.evt("PostToolUse", "gh run watch 1"))
        self.assertIsNone(self.evt("PostToolUseFailure", "gh run watch 1 --exit-status", error="Command timed out after 2m"))
        self.assertEqual(len(self.rows()), 2)   # unknown result: no false red

    def test_plugin_copy_identical(self):
        with open(os.path.join(ROOT, "hooks", "ev_hook.py"), "rb") as a, open(os.path.join(ROOT, "plugin", "hooks", "ev_hook.py"), "rb") as b:
            self.assertEqual(a.read(), b.read())

    def test_cd_target_sets_repo(self):
        other = os.path.join(self.d, "other")
        os.makedirs(os.path.join(other, ".git"))
        self.assertEqual(ev.classify("cd '%s' && cargo test" % other, self.repo)[2], os.path.realpath(other))
        self.assertEqual(ev.classify("npm test", os.path.join(self.repo, "sub"))[2], os.path.realpath(self.repo))

    def test_post_success_row(self):
        self.evt("PreToolUse", "npm test")
        self.clock[0] = 1012.5
        row = self.evt("PostToolUse", "npm test", tool_response={"stdout": "ok", "interrupted": False})
        self.assertEqual(self.rows(), [row])
        self.assertEqual(row, {"v": 1, "kind": "check", "ts": 1012, "mode": "hook-test",
                               "repo": os.path.realpath(self.repo), "head": SHA[:7], "dirty": False, "rc": 0,
                               "steps": [{"name": "test", "rc": 0, "n": 0, "failed": 0, "secs": 12.5}]})
        self.assertEqual(os.listdir(ev.START_DIR), [])   # start file consumed

    def test_failure_exit_code(self):
        self.git.return_value = " M a.py\n"
        row = self.evt("PostToolUseFailure", "./gradlew test", error="Exit code 2\nFAILED: 3 tests")
        self.assertEqual((row["rc"], row["steps"][0]["rc"], row["steps"][0]["secs"], row["dirty"]), (2, 2, 0, True))

    def test_failure_without_exit_code_writes_nothing(self):
        for err in ("Command timed out", "", None):
            self.assertIsNone(self.evt("PostToolUseFailure", "./gradlew test", error=err))
        self.assertEqual(self.rows(), [])   # unknown, not a red

    def test_dirty_unknown_is_null(self):
        self.git.return_value = None   # git timed out or failed
        self.assertIsNone(self.evt("PostToolUse", "npm test", tool_response={})["dirty"])
        self.assertIsNone(self.rows()[0]["dirty"])

    def test_interrupted_and_background_write_nothing(self):
        self.evt("PostToolUseFailure", "npm test", error="Exit code 130", is_interrupt=True)
        self.evt("PostToolUse", "npm test", tool_response={"interrupted": True})
        e = {"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_use_id": "t2", "cwd": self.repo,
             "tool_input": {"command": "npm test", "run_in_background": True}}
        ev.handle(e)
        ev.handle(dict(e, hook_event_name="PostToolUse"))
        self.assertEqual(self.rows(), [])
        self.assertFalse(os.path.exists(ev.START_DIR))

    def test_auto_backgrounded_writes_nothing(self):
        # Foreground command moved to the background mid-run: no run_in_background flag, response has backgroundTaskId.
        self.evt("PostToolUse", "npm test", tool_response={"backgroundTaskId": "b1", "timedOutAfterMs": 180000, "subagentCapApplied": True})
        self.assertEqual(self.rows(), [])

    def test_unmatched_touches_nothing(self):
        self.evt("PreToolUse", "ls -la")
        self.evt("PostToolUse", "ls -la")
        self.git.assert_not_called()
        self.assertFalse(os.path.exists(self.data))

    def test_pipeline_gate(self):
        pd = os.path.join(self.repo, ".claude", "pipelines")
        os.makedirs(pd)
        with open(os.path.join(pd, "p.json"), "w", encoding="utf-8") as f:
            json.dump({"stages": [{"title": "a", "gate": "make  test"}, {"title": "b", "gate": "./verify.sh"},
                                  {"title": "c", "gate": "scripts/check.sh --fast"}]}, f)
        self.assertEqual(self.evt("PostToolUse", "make test")["mode"], "gate-test")
        row = self.evt("PostToolUse", "./verify.sh")
        self.assertEqual((row["mode"], row["steps"][0]["name"]), ("gate-check", "gate"))
        # the row says which gate it was (evf_gate.key) and is the same otherwise
        for cmd, text, old in (("./verify.sh", "./verify.sh", row), ("make test", "make  test", None)):
            new = self.evt("PostToolUse", cmd, tool_response={"stdout": ""})
            self.assertEqual(new, dict(old or self.evt("PostToolUse", cmd), gk=[hashlib.sha256(text.encode()).hexdigest()[:12]]))
        self.assertIsNone(self.evt("PostToolUse", "scripts/check.sh --fast"))
        self.assertIsNone(self.evt("PostToolUse", "./other.sh"))

    def test_no_secret_in_row(self):
        self.evt("PostToolUseFailure", "pytest -k SECRET_TOKEN_abc", error="Exit code 1\nAPI_KEY=sk-live-xyz",
                 tool_response={"stdout": "password=hunter2"})
        with open(ev.EV_FILE, encoding="utf-8") as f:
            raw = f.read()
        for s in ("SECRET_TOKEN", "sk-live", "hunter2", "API_KEY"):
            self.assertNotIn(s, raw)
        self.assertEqual((raw.count("pytest"), json.loads(raw)["steps"][0]["runner"]), (1, "pytest"))   # only as the fixed word

    def run_row(self, cmd, out="", **resp):
        return self.evt("PostToolUse", cmd, tool_response=dict({"stdout": out, "stderr": "", "interrupted": False}, **resp))

    def test_hint_matches_module(self):
        self.assertEqual((ev.HINT.pattern, ev.HINT.flags), (ev._mod("evf_shell").HINT.pattern, ev._mod("evf_shell").HINT.flags))

    def test_piped_run_row(self):
        self.evt("PreToolUse", "npm test | cat")
        self.clock[0] = 1012.5
        row = self.run_row("npm test | cat", jest(0, 9))
        self.assertEqual(row, {"v": 1, "kind": "run", "ts": 1012, "mode": "hook-test", "repo": os.path.realpath(self.repo), "head": SHA[:7],
                               "dirty": None, "res": "pass", "src": "sum",
                               "steps": [{"name": "test", "n": 9, "failed": 0, "skip": 1, "secs": None}]})   # a script behind a pipe: no `runner`
        self.assertEqual(self.rows(), [row])
        self.git.assert_not_called()
        self.assertFalse(os.path.exists(ev.START_DIR))   # another command shares the time: no duration
        row = self.run_row("npm test 2>&1 | tail -5; echo done", jest(1, 9))
        self.assertEqual((row["res"], row["src"], "rc" in row, row["steps"][0]["n"], row["steps"][0]["failed"]), ("fail", "sum", False, 10, 1))
        # unittest prints its summary to stderr; `failed` may be known while the total is not
        row = self.run_row("python3 -m unittest | tail -1", "", stderr="Ran 3 tests in 0.1s\n\nOK\n")
        self.assertEqual((row["res"], row["steps"][0]["n"]), ("pass", 3))
        row = self.run_row("python3 -m unittest 2>&1 | tail -1", "FAILED (failures=2)\n")
        self.assertEqual((row["res"], row["steps"][0]["n"], row["steps"][0]["failed"]), ("fail", None, 2))

    def test_runner_word(self):
        """R1: the step names its test tool when that is certain, else it has no such key."""
        def step(cmd, out="", **kw):
            return self.run_row(cmd, out, **kw)["steps"][0]
        x = "SENTINEL"
        noise = "FAIL src/%s.test.js\n  \u25cf %s \u203a name\n" % (x, x)
        for cmd, out, want in (("npm test", noise + jest(0, 9), "jest"), ("npx jest %s | tail" % x, noise + jest(1, 9), "jest"),
                               ("pytest -q", "", "pytest"), ("cd sub && uv run pytest -k %s" % x, "2 passed in 0.1s\n", "pytest"),
                               ("./gradlew test | tail -3", "BUILD SUCCESSFUL in 3s\n", "gradle"), ("pytest a && pytest b", "", "pytest")):
            self.assertEqual(step(cmd, out).get("runner"), want, cmd)
        self.assertEqual(self.evt("PostToolUseFailure", "npm test", error="Exit code 1\n" + jest(2, 9))["steps"][0]["runner"], "jest")
        for cmd, out in (("pytest; npx jest", jest(0, 9)), ("npm test", "all good"), ("npm test; npm run test:e2e", jest(0, 9)), ("npx jest", "2 passed in 0.1s\n"),
                         ("npm test", jest(0, 9) + "2 passed in 0.1s\n"), ("npm run build | tail", jest(0, 9)), ("for d in a b; do npm test; done", jest(0, 9)),
                         ("npm test -- %s | tail -5" % x, noise + jest(1, 9)), ("npm test > o.log 2>&1; tail o.log", jest(1, 9)),   # R2: may be half of it
                         ("npm test", VITEST + "  5 failed\n    a.spec.ts:3:1\n")):   # R1: Playwright, all red
            self.assertNotIn("runner", step(cmd, out), cmd)
        with open(ev.EV_FILE, encoding="utf-8") as f:
            raw = f.read().replace(json.dumps(os.path.realpath(self.repo))[1:-1], "")   # ⚠a random temp name can hold "npx" (tmpuujnpx1m)
        for s in (x, "npx", "uv run", "tail", "src/", ".test.js"):
            self.assertNotIn(s, raw)
        with mock.patch.object(ev._mod("evf_sum"), "runner", return_value=x):   # a word that is not in the list never reaches the row
            self.assertNotIn("runner", step("npm test", jest(0, 9)))

    def test_script_with_two_tools(self):
        """R1, R2: `jest && vitest run` behind `npm test`. A red and its later pass must not get two different words."""
        red, green = jest(2, 9), jest(0, 9) + VITEST
        for cmd in ("npm test 2>&1 | tail -5", "npm test | grep Tests", "(cd sub; npm test) | head -40"):
            for out in (red, VITEST):   # what a tail leaves of the red and of the green run
                self.assertNotIn("runner", self.run_row(cmd, out)["steps"][0], cmd)
        self.assertNotIn("runner", self.run_row("npm test", green)["steps"][0])   # both are there: a pass without a word closes any red
        for resp in ({"persistedOutputPath": os.path.join(self.d, "gone.txt")}, {"persistedOutputSize": 90000}, {"stdout": "x" * 30000 + "\n" + VITEST}):
            self.assertNotIn("runner", self.run_row("npm test", **dict({"stdout": VITEST}, **resp))["steps"][0], list(resp))
        err = "Exit code 1\nsome text\n\n... [500 characters truncated] ...\n\n" + red
        self.assertNotIn("runner", self.evt("PostToolUseFailure", "npm test", error=err)["steps"][0])
        self.assertEqual(self.evt("PostToolUseFailure", "npx jest", error=err)["steps"][0]["runner"], "jest")   # the command names it

    def test_runner_of_a_pipeline_gate(self):
        """R1: a test command that is a gate keeps its word; `make test` names no tool and its output is not read."""
        pd = os.path.join(self.repo, ".claude", "pipelines")
        os.makedirs(pd)
        with open(os.path.join(pd, "p.json"), "w", encoding="utf-8") as f:
            json.dump({"stages": [{"title": "a", "gate": "make test"}, {"title": "b", "gate": "timeout 600 npm test"}]}, f)
        self.assertNotIn("runner", self.run_row("make test", jest(0, 9))["steps"][0])
        row = self.run_row("timeout 600 npm test", jest(0, 9))
        self.assertEqual((row["kind"], row["steps"][0]["runner"]), ("check", "jest"))

    def test_failed_call_with_a_lost_exit_code(self):
        def fail(cmd, out):
            return self.evt("PostToolUseFailure", cmd, error="Exit code 1\n" + out)
        row = fail("npm test; npm run lint", jest(0, 9))
        self.assertEqual((row["kind"], row["res"], "rc" in row), ("run", "pass", False))
        self.assertIsNone(fail("make x && npm test | tail -3; false", "make: *** [x] Error 1"))   # may not have started
        self.assertEqual(fail("make x && npm test | tail -3; false", jest(1, 1))["res"], "fail")
        self.assertEqual(fail("timeout 60 npm test", jest(0, 9))["res"], "unknown")   # cut off after a green part
        self.assertEqual(len(self.rows()), 3)

    def _started(self, cmd, value):
        """res per call end for a run whose `started` is `value`: (success, failure) without a summary, then with one."""
        self.assertIs(ev.classify(cmd, self.repo)[3]["started"], value, cmd)
        got = []
        for out in ("no summary here", jest(1, 9)):
            for row in (self.run_row(cmd, out), self.evt("PostToolUseFailure", cmd, error="Exit code 1\n" + out)):
                self.assertNotIn("rc", row or {})
                got.append(row and row["res"])
        return got

    def test_started_true_always_leaves_a_row(self):
        self.assertEqual(self._started("npm test | tail -3; echo x", True), ["unknown", "unknown", "fail", "fail"])

    def test_started_none_needs_a_summary_after_a_failed_call(self):
        self.assertEqual(self._started("make x && npm test | tail -3; echo x", None), ["unknown", None, "fail", "fail"])

    def test_started_false_always_needs_a_summary(self):
        self.assertEqual(self._started("make x || npm test | tail -3", False), [None, None, "fail", "fail"])

    def test_two_runs_one_summary(self):
        """B1 (R2)"""
        dead = "ImportError while loading conftest '/x/conftest.py'.\nE   ModuleNotFoundError: No module named 'zz'\n"
        cmd = "pytest -q tests/unit 2>&1 | tail -5; pytest -q tests/int 2>&1 | tail -5"
        for out in (dead + "1 passed in 0.01s\n", "1 passed in 0.01s\n"):
            self.assertEqual(self.run_row(cmd, out)["res"], "unknown")
        self.assertEqual(self.run_row(cmd, "2 passed in 0.02s\n1 passed in 0.01s\n")["res"], "pass")
        self.assertEqual(self.run_row("for d in a b; do pytest $d | tail -3; done", "1 passed in 0.01s\n")["res"], "unknown")

    def test_dead_run_beside_a_green_go_or_cargo(self):
        """The call exits 0, as each `tail` does: that 0 is not the runs' own, and two package lines are not two runs."""
        for d in "ab":
            os.makedirs(os.path.join(self.repo, d))
        dead = "ERROR: usage: pytest [options]\npytest: error: unrecognized arguments: --cov=app\n  inifile: None\n"
        go, cargo = "ok  \tm/a\t0.12s\nok  \tm/b\t0.10s\n", "test result: ok. %d passed; 0 failed; 0 ignored; 0 measured; 0 filtered out; finished in 0.00s\n"
        for end in ("go test ./... | tail -20", "go test ./...", "cargo test | tail -20"):
            out = dead + (go if end[:3] == "go " else cargo % 3 + cargo % 4)
            for cmd in ("cd a && pytest --cov=app -q | tail -20; cd ../b && " + end, "cd a && pytest --cov=app -q | tail -20 && cd ../b && " + end,
                        "set -o pipefail; cd a && pytest --cov=app -q | tail -20; cd ../b && " + end):
                row = self.run_row(cmd, out)
                self.assertEqual((row["kind"], row["res"], "rc" in row, row["steps"][0]["n"]), ("run", "unknown", False, None), cmd)
        self.assertEqual(self.run_row("cd a && pytest -q | tail -20; cd ../b && go test ./... | tail -20", "5 passed in 0.10s\n" + go)["res"], "pass")

    def test_two_green_go_runs_with_their_own_exit_code_close_a_red(self):
        go, two = "ok  \tm/a\t0.12s\n%s\tm/b\t0.10s\n", "go test ./a && go test ./b"
        for cmd in (two, "set -o pipefail; go test ./a | tail -5 && go test ./b | tail -5"):
            e = self.last((two, 1, go % "FAIL" + "FAIL\n"), (cmd, 0, go % "ok  "))
            row = self.rows()[-1]
            self.assertEqual((row["kind"], row["rc"], row["steps"][0]["n"], e["need"], e["end"]), ("check", 0, 2, 2, int(self.clock[0])), cmd)

    def test_script_behind_a_tail_is_never_a_pass(self):
        """`jest; vitest run` or `--workspaces` behind one `npm test`: the red first summary is above the tail."""
        red, green = jest(2, 9), VITEST
        for cmd in ("npm test 2>&1 | tail -10", "npm test --workspaces 2>&1 | tail -10", "npm test | tee o.log | tail -5", "npm test | grep Tests",
                    "(npm test) | tail -5", "npm test > o.log 2>&1; tail o.log", "npm test | tee o.log > /dev/null; tail o.log",
                    "X=test; npm run $X | tail -5", "exec > o.log; npm test; tail o.log", "npx jest | tail -5; npm test | tail -5"):
            row = self.run_row(cmd, (jest(0, 9) if "npx" in cmd else "") + green)
            self.assertEqual((row["res"], row["src"], row["steps"][0]["n"], row["steps"][0]["failed"]), ("unknown", "none", None, None), cmd)
            self.assertEqual(self.run_row(cmd, red)["res"], "fail", cmd)
        for cmd in ("npm test 2>&1 | tee o.log", "npm test | cat", "(npm test) 2>&1 | tee -a o.log | cat", "git log | head -3; npm test | tee o.log",
                    "npm test; echo done"):   # nothing is hidden: a red first tool would be there
            self.assertEqual(self.run_row(cmd, green)["res"], "pass", cmd)
            self.assertEqual(self.run_row(cmd, red + green)["res"], "fail", cmd)
        for cmd in ("npx jest | tail -5", "npx jest > o.log; tail o.log"):   # one tool, named
            self.assertEqual(self.run_row(cmd, jest(0, 9))["res"], "pass", cmd)
        self.assertEqual(self.run_row("pytest | tail -5", "9 passed in 0.10s\n")["res"], "pass")

    def test_tool_run_once_per_package_is_read_as_a_script(self):
        """`-r`, `--workspaces` and a wide `--filter` print one summary per package: a tail leaves only the last one.
        ⚠pnpm keeps the name only with options that are known to give one run."""
        runner = ev._mod("evf_cmd").runner
        for cmd in ("pnpm -r exec vitest run", "pnpm exec --recursive vitest run", "pnpm -r vitest run", "npm exec --workspaces -- vitest run",
                    "npm -ws exec vitest run", "npm exec vitest run --workspaces", "npx --workspaces vitest run",
                    "pnpm --filter '@a/*' exec vitest run", "pnpm --filter='*' exec vitest run", "pnpm -F '*' exec vitest run",
                    "pnpm -F='*' exec vitest run", "pnpm exec --filter '*' vitest run", "pnpm --filter '*' vitest run",
                    "pnpm --filter 'a...' exec vitest run", "pnpm --filter '...a' exec vitest run", "pnpm --filter '!a' exec vitest run",
                    "pnpm --filter '{packages/a}' exec vitest run", "pnpm --filter '[main]' exec vitest run",
                    "pnpm --filter ./packages/a exec vitest run", "pnpm --filter $PKG exec vitest run",
                    "pnpm --filter a --filter b exec vitest run", "pnpm --filter a -F=b exec vitest run",
                    "pnpm --filter-prod '*' exec vitest run", "pnpm --filter-prod='a...' exec vitest run", "pnpm --filter-prod '*' vitest run",
                    "pnpm --filter a --filter-prod b exec vitest run",
                    "pnpm --parallel exec vitest run", "pnpm --parallel --filter a exec vitest run",
                    "pnpm -w --filter='@s/*' exec vitest run", "pnpm -w --filter=a --filter=b exec vitest run", "pnpm -w -F='*' exec vitest run",
                    "pnpm -w --filter '*' vitest run", "pnpm --parallel=true exec vitest run", "pnpm --recursive=true exec vitest run",
                    "npm exec --workspaces=true -- vitest run", "pnpm -rF='*' exec vitest run", "pnpm -rF x exec vitest run",
                    "pnpm -wr exec vitest run", "pnpm -wF '*' exec vitest run",
                    # `-w` adds the root to a filter: two runs. An option that is not known may spread the tool too
                    "pnpm -w --filter=name exec vitest run", "pnpm -w --filter a exec vitest run", "pnpm -wF a exec vitest run",
                    "pnpm --filter a -w exec vitest run", "pnpm --workspace-root -F a vitest run", "pnpm --some-new-flag exec vitest run",
                    "pnpm --recursive=false exec vitest run", "pnpm --reporter --filter='*' exec vitest run", "bun --filter '*' x vitest run"):
            self.assertIsNone(runner(shlex.split(cmd)), cmd)
            for cut in ("tail -5", "grep -E 'Tests|Test Files'"):
                self.assertEqual(self.run_row(cmd + " 2>&1 | " + cut, VITEST)["res"], "unknown", cmd)
            row = self.run_row(cmd + "; echo done", VITEST)   # all of it was read: the summary still names the tool
            self.assertEqual((row["res"], row["steps"][0].get("runner")), ("pass", "vitest"), cmd)
        for cmd in ("pnpm exec vitest run", "pnpm vitest run -r sub", "pnpm exec vitest run -r sub", "npm exec -- vitest run --workspaces",
                    "npm exec -w a -- vitest run", "yarn vitest run", "npx vitest run",
                    "pnpm --filter @scope/name exec vitest run", "pnpm --filter=name exec vitest run", "pnpm -F lib.name exec vitest run",
                    "pnpm -F=. exec vitest run", "pnpm --filter name vitest run", "pnpm --filter-prod name exec vitest run",
                    "pnpm --filter-prod=@scope/name exec vitest run", "pnpm -w exec vitest run", "pnpm -w vitest run",
                    "pnpm --workspace-root exec vitest run", "pnpm -C sub -s exec vitest run", "pnpm --dir=sub --filter a exec vitest run",
                    "pnpm --loglevel error --reporter append-only -F a exec vitest run", "pnpm --fail-if-no-match --filter a exec vitest run",
                    "pnpm --silent exec -- vitest run", "npm -w a exec -- vitest run", "bun --filter a x vitest run",
                    "pnpm exec vitest run --parallel --filter '*'",
                    "npm exec vitest run --parallel"):   # one run, or an option of the tool itself
            self.assertEqual(runner(shlex.split(cmd)), "vitest", cmd)
            for cut in ("tail -5", "grep -E 'Tests|Test Files'"):
                self.assertEqual(self.run_row(cmd + " | " + cut, VITEST)["res"], "pass", cmd)
        for cmd in ("yarn workspaces foreach -A exec vitest run | tail -5", "yarn workspaces run vitest run | tail -5"):
            self.assertIsNone(self.run_row(cmd, VITEST), cmd)   # not read as a run
        self.assertEqual(self.run_row("set -o pipefail; pnpm --filter '*' exec vitest run | tail -5", VITEST)["rc"], 0)   # its own exit code

    def test_pipefail_counts_only_when_the_shell_turns_it_on(self):
        """`set pipefail` sets $1: the 0 is the tail's, and a red `npm test` ends with 0 too."""
        for cmd in ("set pipefail; npm test | tail", "set -e pipefail; npm test | tail", "set -- pipefail; npm test | tail"):
            row = self.run_row(cmd, VITEST)
            self.assertEqual((row["kind"], row.get("rc"), row.get("res")), ("run", None, "unknown"), cmd)
            self.assertEqual(self.run_row(cmd, jest(2, 9))["res"], "fail", cmd)

    def test_pipefail_makes_the_exit_code_the_runs_own(self):
        """⚠A script that hides its own exit code is green here too: the hook cannot tell it from a green run."""
        for cmd in ("set -o pipefail; npm test | tail", "set -euo pipefail; npm test | tail"):
            row = self.run_row(cmd, VITEST)
            self.assertEqual((row["kind"], row.get("rc"), row["steps"][0]["n"]), ("check", 0, 2), cmd)

    # A test command written as the session brief says (hooks/pipelines_brief.py PIPEFAIL): (command, its whole output, filters that keep the
    # summary lines). A filter is (its command, what it lets through).
    FILTERED = (
        ("npx vitest run", " \u2713 a.test.js (2 tests) 3ms\n\n" + VITEST, "Test Files|Tests|Start at|Duration"),
        ("node --test", "\u2714 adds (0.4ms)\n\u2139 tests 2\n\u2139 suites 0\n\u2139 pass 2\n\u2139 fail 0\n\u2139 cancelled 0\n\u2139 skipped 0\n\u2139 todo 0\n\u2139 duration_ms 41.2\n",
         "^. (tests|pass|fail|cancelled|skipped|todo)"),
        ("./gradlew test", "> Task :compileJava\n> Task :test\n\nBUILD SUCCESSFUL in 3s\n5 actionable tasks: 5 executed\n", "BUILD"))

    @staticmethod
    def filters(pat):
        def grep(t):
            return "".join(x for x in t.splitlines(True) if re.search(pat, x))
        return (("grep -E '%s'" % pat, grep), ("tail -12", lambda t: "".join(t.splitlines(True)[-12:])),
                ("head -40", lambda t: "".join(t.splitlines(True)[:40])),
                ("grep -E '%s' | tail -9" % pat, lambda t: "".join(grep(t).splitlines(True)[-9:])),
                ("grep -E '%s' | head -9" % pat, lambda t: "".join(grep(t).splitlines(True)[:9])))

    def test_pipefail_green_filtered_is_passed(self):
        """R4: green, and the row holds its own exit code 0."""
        for tool, out, pat in self.FILTERED:
            for name, f in self.filters(pat):
                cmd = "set -o pipefail; %s 2>&1 | %s" % (tool, name)
                row = self.run_row(cmd, f(out))
                st = row["steps"][0]
                self.assertEqual((row["kind"], row.get("rc"), st["n"], st["failed"]), ("check", 0, 0 if "gradlew" in tool else 2, 0), cmd)
                self.assertFalse({"zero", "res"} & set(st), cmd)

    def test_pipefail_red_filtered_never_passes(self):
        """R4: a red run whose filter leaves only a passing summary. The reason (coverage limit, unhandled error, a crash after the
        summary) stands on a line the filter dropped; the exit code still says red."""
        reason = {"npx vitest run": ("ERROR: Coverage for lines (50%) does not meet global threshold (80%)\n", "     Errors  1 error\n"),
                  "node --test": ("\u2139 Error: 50.00% line coverage does not meet threshold of 80%.\n", "Segmentation fault: 11\n"),
                  "./gradlew test": ("FAILURE: Build failed with an exception.\n", "Killed: 9\n")}
        failed = {"npx vitest run": VITEST.replace("Tests  2 passed (2)", "Tests  1 failed | 1 passed (2)"),
                  "node --test": self.FILTERED[1][1].replace("pass 2", "pass 1").replace("fail 0", "fail 1"),
                  "./gradlew test": "2 tests completed, 1 failed\n\nBUILD FAILED in 3s\n"}
        bad = []
        for tool, out, pat in self.FILTERED:
            for text in [out + r for r in reason[tool]] + [r + out for r in reason[tool]] + [failed[tool]]:
                for name, f in self.filters(pat):
                    cmd = "set -o pipefail; %s 2>&1 | %s" % (tool, name)
                    for row in (self.evt("PostToolUseFailure", cmd, error="Exit code 1\n" + f(text)),
                                self.run_row(cmd, f(text), returnCodeInterpretation="No matches found")):
                        if row["kind"] != "run" or row["res"] not in (("fail",) if text == failed[tool] else ("fail", "unknown")):
                            bad.append((cmd, row["kind"], row.get("res"), row.get("rc")))
        self.assertEqual(bad, [])

    def test_red_that_can_be_a_cut_runs_own_is_no_pass(self):
        """R4: two runs, both summaries green, and the exit code is not 0 (`pytest --cov-fail-under` cut to its last line)."""
        two = "2 passed in 0.02s\n1 passed in 0.01s\n"
        a, b, p = "pytest a | tail -1", "pytest b | tail -1", "set -o pipefail; "

        def res(cmd):
            rows = (self.evt("PostToolUseFailure", cmd, error="Exit code 1\n" + two), self.run_row(cmd, two, returnCodeInterpretation="No matches found"))
            return [r and r.get("res") for r in rows]
        for cmd in (p + a + "; " + b, p.replace("; ", "\n") + a + "\n" + b + "\n", p + a + "; false || " + b, p + a + "; (" + b + ")",
                    p + a + "; { " + b + "; }", p + "(" + a + "; " + b + ")", "(" + p + a + "; " + b + ")", p + a + "; cd . && " + b,
                    p + a + "; for d in b; do pytest $d | tail -1; done", p + a + "; if true; then " + b + "; fi", p + a + "; " + b + " || exit 1",
                    p + a + "; " + b + "; exit $?", "set -eo pipefail; " + a + "; " + b + "; git commit"):
            self.assertNotIn("pass", res(cmd), cmd)
        for cmd in (a + "; " + b, p + a + "; " + b + "; git commit -m x"):   # tail's code, the commit's code
            self.assertEqual(res(cmd), ["pass", "pass"], cmd)
        self.assertEqual(self.run_row(p + a + "; " + b, two)["res"], "pass")   # exit code 0

    def red(self, cmd, out):
        """res of the two ways a call ends with a code that is not 0; None = no row."""
        rows = (self.evt("PostToolUseFailure", cmd, error="Exit code 1\n" + out), self.run_row(cmd, out, returnCodeInterpretation="No matches found"))
        return [r and (r["kind"], r.get("res")) for r in rows]

    def test_red_after_another_command_leaves_a_row(self):
        """R4: the summary was read, so the run did start. Without a row the pass before it stays the newest."""
        for pre in ("set -o pipefail; npm run lint && ", "set -o pipefail; [ -d pkg ] && ", "source x && set -o pipefail && "):
            cmd = pre + "pytest --cov 2>&1 | tail -1"
            with self.subTest(cmd):
                self.assertEqual(self.red(cmd, "9 passed in 0.10s\n"), [("run", "unknown")] * 2)
            self.assertIsNone(self.evt("PostToolUseFailure", cmd, error="Exit code 1\nlint: 3 problems\n"), cmd)   # no summary: it may not have run

    def test_red_under_errexit_that_is_not_known_is_no_pass(self):
        """R4: ⚠a sourced file or an `eval` may turn on `set -e`, and then the red run ends the line, not the `echo`."""
        for pre in ("source ./env.sh; set -o pipefail; ", ". ./env.sh; set -o pipefail; ", "eval 'set -e'; set -o pipefail; ", "[ -d pkg ] && set -e; set -o pipefail; "):
            cmd = pre + "pytest --cov 2>&1 | tail -1; echo done"
            self.assertEqual(self.red(cmd, "9 passed in 0.10s\n"), [("run", "unknown")] * 2, cmd)

    def test_red_with_a_reason_the_reader_does_not_know_is_no_pass(self):
        """R4: ⚠`tee` and `cat` hide nothing, but evf_sum knows no such reason: only the exit code tells."""
        why = "bundle size 312 kB is over the limit of 300 kB\n"
        for cmd, out in (("set -o pipefail; npm test 2>&1 | cat", jest(0, 9)), ("set -o pipefail; pytest 2>&1 | tee o.log", "9 passed in 0.10s\n")):
            for text in (out + why, why + out):
                self.assertEqual(self.red(cmd, text), [("run", "unknown")] * 2, cmd)

    def test_pipefail_green_without_a_match_is_unknown(self):
        """R4: `grep` that finds nothing exits 1 and a closed `head` gives 141: not a red."""
        for tool, _, _ in self.FILTERED:
            cmd = "set -o pipefail; %s 2>&1 | " % tool
            for row in (self.evt("PostToolUseFailure", cmd + "grep nothing", error="Exit code 1"),
                        self.run_row(cmd + "grep nothing", returnCodeInterpretation="No matches found"),
                        self.evt("PostToolUseFailure", cmd + "head -1", error="Exit code 141\nfirst line\n")):
                self.assertEqual((row["kind"], row["res"], row["src"]), ("run", "unknown", "none"), cmd)

    def test_failed_command_after_a_green_test_keeps_its_pass(self):
        """R4: nothing was filtered, so the summary is whole and the red is the commit's."""
        for cmd in ("npm test && git commit -m x", "npm test 2>&1 && git commit -m x", "npx vitest run && git commit -m x"):
            row = self.evt("PostToolUseFailure", cmd, error="Exit code 1\n" + VITEST + "nothing to commit, working tree clean\n")
            self.assertEqual((row["kind"], row["res"], row["steps"][0]["n"]), ("run", "pass", 2), cmd)

    def test_script_whose_output_was_read_in_part_is_never_a_pass(self):
        """A red first tool above the end that is read: a saved file over OUT_TAIL, or more lines than evf_sum reads."""
        red, p = jest(2, 9), os.path.join(self.d, "saved.txt")

        def res(cmd, text, saved):
            if not saved:
                return self.run_row(cmd, text)
            with open(p, "w", encoding="utf-8", newline="") as f:
                f.write(text)
            r = {"stdout": text[:30000], "stderr": "", "persistedOutputPath": p, "persistedOutputSize": os.path.getsize(p)}
            return self.evt("PostToolUse", cmd, tool_response=r, transcript_path=os.path.join(self.d, "s.jsonl"))
        wide, lines = ("y" * 300 + "\n") * 300, "y\n" * ev._mod("evf_sum").MAX_LINES
        for gap, saved in ((wide, True), (lines, False)):
            for cmd in ("npm test; echo done", "npm test | cat", "npm test 2>&1 | tee o.log"):
                row = res(cmd, red + gap + VITEST, saved)
                self.assertEqual((row["res"], row["src"], row["steps"][0]["n"], row["steps"][0]["failed"]), ("unknown", "none", None, None), cmd)
                self.assertEqual(res(cmd, gap + red, saved)["res"], "fail", cmd)
            self.assertEqual(res("npx jest; echo done", gap + jest(0, 9), saved)["res"], "pass")   # one tool, named
            self.assertEqual(res("npm test", gap + jest(0, 9), saved)["rc"], 0)   # its own exit code
        short = ("y" * 300 + "\n") * 120   # saved, but read from its first line on
        self.assertEqual(res("npm test; echo done", short + VITEST, True)["res"], "pass")
        self.assertEqual(res("npm test; echo done", red + short + VITEST, True)["res"], "fail")

    def test_limited_run_is_never_a_summary_pass(self):
        """B2 (R2): `timeout` may have ended the run after a green part."""
        go = "ok  \tex/a\t0.1s\nok  \tex/b\t0.1s\n"
        self.assertEqual(self.run_row("timeout 60 go test ./... 2>&1 | tail -30", go)["res"], "unknown")
        self.assertEqual(self.evt("PostToolUseFailure", "timeout 60 go test ./... && echo done", error="Exit code 124\n" + go)["res"], "unknown")
        self.assertEqual(self.run_row("timeout 60 go test ./... | tail", go + "FAIL\tex/c\t0.1s\n")["res"], "fail")
        self.assertEqual(self.run_row("timeout 60 go test ./...", go)["rc"], 0)   # its own exit code

    def test_gate_string_keeps_its_exit_code(self):
        """B4 (R1): a red pipeline gate is a red `check` row, 124 included, under the mode of the green one."""
        pd = os.path.join(self.repo, ".claude", "pipelines")
        os.makedirs(pd)
        gate = "timeout 600  npm --prefix sub test"
        with open(os.path.join(pd, "p.json"), "w", encoding="utf-8") as f:
            json.dump({"stages": [{"title": "a", "gate": gate}]}, f)
        cmd = "cd %s && timeout 600 npm --prefix sub test" % self.repo.replace(os.sep, "/")
        got = [self.run_row(cmd, jest(0, 9))]
        for rc in (1, 124):
            got.append(self.evt("PostToolUseFailure", cmd, error="Exit code %d\n%s" % (rc, jest(2, 9))))
        self.assertEqual([(r["kind"], r["mode"], r["rc"], r["repo"]) for r in got],
                         [("check", "hook-test", rc, os.path.realpath(self.repo)) for rc in (0, 1, 124)])
        self.assertEqual((got[0]["steps"][0]["n"], got[1]["steps"][0]["failed"]), (9, 2))
        self.assertNotIn("rc", self.evt("PostToolUseFailure", "timeout 60 npm test", error="Exit code 1\nx"))      # no gate string
        self.assertNotIn("rc", self.evt("PostToolUseFailure", cmd + " | tail", error="Exit code 1\nx"))

    def test_folder_that_is_not_there_writes_nothing(self):
        """A1 (R5): the folder of such a run is a piece of the command text."""
        out = tempfile.mkdtemp()   # not in a git repo
        self.addCleanup(shutil.rmtree, out, True)
        for cmd in ("npm --prefix 'my secret words' test", "T=SENT; mvn -f nosuch/$T/pom.xml test", "npm --prefix nosuch/SENT test | tail -5",
                    "cd nosuch/SENT && npm test"):
            self.assertIsNone(self.evt("PostToolUse", cmd, cwd=out, tool_response={"stdout": jest(0, 9)}), cmd)
        with open(os.path.join(out, "file"), "w", encoding="utf-8"):
            self.assertIsNone(self.evt("PostToolUse", "npm --prefix file test", cwd=out, tool_response={}))
        self.assertEqual(self.rows(), [])
        cmd = "mkdir -p made && cd made && npm test | tail"
        self.evt("PreToolUse", cmd, cwd=out)
        os.mkdir(os.path.join(out, "made"))   # by the command itself
        self.assertEqual(self.evt("PostToolUse", cmd, cwd=out, tool_response={"stdout": jest(0, 9)})["repo"], os.path.realpath(os.path.join(out, "made")))
        self.assertEqual(self.run_row("npm --prefix nosuch test")["repo"], os.path.realpath(self.repo))   # its git root is there

    def test_gate_named_test_is_not_read(self):
        """A4 (R5): only the output of a run evf_shell found is read."""
        pd = os.path.join(self.repo, ".claude", "pipelines")
        os.makedirs(pd)
        with open(os.path.join(pd, "p.json"), "w", encoding="utf-8") as f:
            json.dump({"stages": [{"title": "a", "gate": "bash scripts/deploy.sh test"}]}, f)
        with mock.patch.object(ev, "output_of", side_effect=AssertionError("read")):
            row = self.run_row("bash scripts/deploy.sh test", "3 passed in 0.01s\n")
        self.assertEqual((row["mode"], row["rc"], row["steps"][0]["n"]), ("gate-test", 0, 0))

    def test_one_shot_watch_flag(self):
        """B6 (R3)"""
        self.assertEqual(self.run_row("CI=true npm test -- --watchAll=false | tail", jest(0, 9))["res"], "unknown")   # a row, though no pass
        self.assertFalse(ev.skipped("npm test -- --watchAll=false"))
        self.assertTrue(ev.skipped("npm test -- --watchAll") and ev.skipped("npm test --watch=true"))

    def test_owned_rc_keeps_counts(self):
        row = self.run_row("npm test", jest(0, 9))
        self.assertEqual((row["kind"], row["rc"], row["steps"][0]), ("check", 0, {"name": "test", "rc": 0, "n": 9, "failed": 0, "secs": 0, "skip": 1, "runner": "jest"}))
        row = self.run_row("npm test", jest(2, 9))   # told to ignore failures: rc stays, and the counts stay for the readers
        self.assertEqual((row["rc"], row["steps"][0]), (0, {"name": "test", "rc": 0, "n": 11, "failed": 2, "secs": 0, "skip": 1, "runner": "jest"}))
        for cmd, out in (("mvn test", "[ERROR] Tests run: 5, Failures: 1, Errors: 0, Skipped: 0\n[INFO] BUILD SUCCESS\n"),
                         ("./gradlew test", "5 tests completed, 1 failed\n\nBUILD SUCCESSFUL in 3s\n")):
            st = self.run_row(cmd, out)["steps"][0]
            self.assertEqual((st["rc"], st["n"], st["failed"]), (0, 5, 1), cmd)
        self.assertEqual(self.run_row("python3 -m unittest", "FAILED (failures=2)\n")["steps"][0]["failed"], 0)   # no total: another command's
        row = self.evt("PostToolUseFailure", "npm test", error="Exit code 1\n" + jest(2, 9))
        self.assertEqual((row["rc"], row["steps"][0]["n"], row["steps"][0]["failed"]), (1, 11, 2))

    def test_zero_tests_are_marked(self):
        """n 0 alone means «passed, count not known»."""
        plain = {"name": "test", "rc": 0, "n": 0, "failed": 0, "secs": 0}
        node = "\u2139 tests 0\n\u2139 suites 0\n\u2139 pass 0\n\u2139 fail 0\n\u2139 cancelled 0\n\u2139 skipped 0\n\u2139 todo 0\n"
        cargo = "test result: ok. 0 passed; 0 failed; 0 ignored; 0 measured; 0 filtered out; finished in 0.00s\n"
        for cmd, out, by in (("pytest -q", "3 skipped in 0.01s\n", "pytest"), ("npm test", "No tests found, exiting with code 0\n", None), ("node --test", node, "node"),
                             ("go test ./...", "?   \tm/c\t[no test files]\n", "go"), ("cargo test", cargo, "cargo"),
                             ("cargo nextest run", "     Summary [   0.001s] 0 tests run: 0 passed, 3 skipped\n", "cargo")):
            row = self.run_row(cmd, out)
            self.assertEqual((row["kind"], row["rc"], row["steps"]), ("check", 0, [dict(plain, zero=True, **({"runner": by} if by else {}))]), cmd)
        self.assertIs(self.run_row("python3 -m unittest", "", stderr="Ran 0 tests in 0.000s\n\nOK\n")["steps"][0]["zero"], True)
        for cmd, out, by in (("./gradlew test", "BUILD SUCCESSFUL in 3s\n", "gradle"), ("npm test", cargo + "  10 passing (5ms)\n", None), ("npm test", "all good\n", None),
                             ("pytest a && pytest b", "3 skipped in 0.01s\n", "pytest")):
            self.assertEqual(self.run_row(cmd, out)["steps"], [dict(plain, **({"runner": by} if by else {}))], cmd)
        self.assertNotIn("zero", self.run_row("npm test", jest(0, 9))["steps"][0])
        row = self.evt("PostToolUseFailure", "pytest -q", error="Exit code 5\nno tests ran in 0.01s\n")
        self.assertEqual((row["res"], "rc" in row, "zero" in row["steps"][0]), ("unknown", False, False))
        row = self.run_row("pytest -q | tail -3", "3 skipped in 0.01s\n")   # exit code lost: unknown says it already
        self.assertEqual((row["res"], "zero" in row["steps"][0]), ("unknown", False))

    def fail_row(self, cmd, rc, out):
        return self.evt("PostToolUseFailure", cmd, error="Exit code %d\n%s" % (rc, out))

    def test_run_that_never_tested_is_not_a_fail(self):
        """A named tool that is missing or found nothing to run: the same row as the piped form gives, not a red only that tool can clear."""
        for cmd, rc, out, by in (
                ("pytest", 127, "(eval):1: command not found: pytest\n", "pytest"), ("cd sub && pytest -q 2>&1", 127, "bash: line 1: pytest: command not found\n", "pytest"),
                ("python3 -m pytest", 1, "/usr/bin/python3: No module named pytest\n", "pytest"),
                ("pytest -k SENTINEL", 5, "\n=== 50 deselected in 0.10s ===\n", "pytest"), ("pytest", 5, "=== no tests ran in 0.01s ===\n", "pytest"),
                ("pytest SENTINEL.py", 4, "ERROR: file or directory not found: SENTINEL.py\n\n=== no tests ran in 0.00s ===\n", "pytest"),
                ("python3 -m unittest", 5, "\nRan 0 tests in 0.000s\n\nNO TESTS RAN\n", "unittest"),
                ("npx jest", 1, "npm error could not determine executable to run\nnpm error A complete log of this run can be found in: /x.log\n", "jest"),
                ("npx jest SENTINEL", 1, "No tests found, exiting with code 1\nRun with `--passWithNoTests` to exit with code 0\n", "jest"),
                ("npx vitest run SENTINEL", 1, "\nNo test files found, exiting with code 1\n\nfilter: SENTINEL\n", "vitest"),
                ("cargo nextest run SENTINEL", 4, "     Summary [   0.001s] 0 tests run: 0 passed, 3 skipped\nerror: no tests to run\n", "cargo"),
                ("mvn test", 127, "zsh:1: command not found: mvn\n", "maven"), ("./gradlew test", 127, "bash: ./gradlew: No such file or directory\n", "gradle")):
            row = self.fail_row(cmd, rc, out)
            self.assertEqual((row["kind"], row["res"], row["src"], "rc" in row), ("run", "unknown", "none", False), cmd)
            self.assertEqual(row["steps"], [{"name": "test", "n": None, "failed": None, "skip": None, "secs": None, "runner": by}], cmd)
            piped = self.run_row(cmd.replace(" 2>&1", "") + " 2>&1 | tail -3", out)
            self.assertEqual(dict(row, head=None), dict(piped, head=None), cmd)
        with open(ev.EV_FILE, encoding="utf-8") as f:
            self.assertNotIn("SENTINEL", f.read())

    def test_real_failure_stays_a_fail(self):
        """⚠The opposite error: a load error, a crash, a bad config or an unclear text must keep its red exit code."""
        none = "=== no tests ran in 0.01s ===\n"
        for cmd, rc, out in (
                ("pytest", 1, "=== 2 failed, 48 passed in 1.23s ===\n"), ("pytest", 1, ""), ("pytest", 127, ""), ("pytest", 5, ""),
                ("pytest -k x", 2, "E   ModuleNotFoundError: No module named 'pytest'\n!!!! Interrupted: 1 error during collection !!!!\n=== 1 error in 0.06s ===\n"),
                ("pytest -k x", 5, "=== 3 deselected, 1 error in 0.06s ===\n"),
                ("pytest", 4, "ImportError while loading conftest '/x/conftest.py'.\nE   ModuleNotFoundError: No module named 'pytest'\n"),
                ("pytest a nope", 4, "ImportError while loading conftest '/x/conftest.py'.\nERROR: file or directory not found: nope\n" + none),
                ("pytest --zork", 4, "ERROR: usage: pytest [options]\npytest: error: unrecognized arguments: --zork\n"), ("pytest", 4, none),
                ("pytest", 5, "=== test session starts ===\ncollected 2 items\n\ntest_e.py ."),   # os._exit(5) in a test
                ("pytest", 139, "Fatal Python error: Segmentation fault\n"), ("pytest", 3, "INTERNALERROR> x\n" + none), ("pytest", 2, none),
                ("pytest", 1, "=== test session starts ===\ncollected 2 items\n/usr/bin/python3: No module named pytest\n"),   # printed by a test
                ("pytest", 127, "=== test session starts ===\nsh: node: command not found\n"), ("pytest", 127, "sh: foo: command not found\n"),
                ("python3 -m unittest", 1, "ModuleNotFoundError: No module named 'pytest'\nRan 1 test in 0.000s\n\nFAILED (errors=1)\n"),
                ("python3 -m unittest", 1, "/usr/bin/python3: No module named pytest\n"), ("python3 -m unittest", 5, "Ran 3 tests in 0.1s\n"),
                ("npx jest", 1, "Test Suites: 1 failed, 1 total\nTests:       0 total\n"), ("npx jest", 1, "FAIL a.test.js\nNo tests found, exiting with code 1\n"),
                ("npx jest", 1, "npm error code E404\n"), ("npx jest", 1, "\u25cf Validation Error:\n\n  Module x in the config was not found.\n"),
                ("npx vitest run", 1, "\u23af\u23af\u23af Startup Error \u23af\u23af\u23af\nNo test files found, exiting with code 1\n"),
                ("npx vitest run", 1, " FAIL  a.test.ts\nError: No test suite found in file a.test.ts\n"),
                ("npx playwright test", 1, "SyntaxError: a.spec.ts\nError: No tests found\n"),
                ("cargo test", 101, "error[E0425]: cannot find value `x`\nerror: could not compile `m`\n"), ("go test ./...", 1, "FAIL\tm/b [build failed]\nFAIL\n"),
                ("mvn test", 1, "[ERROR] COMPILATION ERROR :\n[INFO] BUILD FAILURE\n"), ("./gradlew test", 1, "> No tests found for given includes: [x]\nBUILD FAILED in 1s\n"),
                ("npx jest", 1, "x" * 9900 + "\nNo tests found, exiting with code 1\n"),   # may be cut
                ("pytest a; pytest -k x", 5, none), ("pytest -k x 2>/dev/null", 5, none),    # another run, or hidden text
                ("npm test", 127, "sh: jest: command not found\n"), ("npm test", 1, "No tests found, exiting with code 1\n")):   # a script can run more than that
            row = self.fail_row(cmd, rc, out)
            self.assertEqual((row["kind"], row.get("rc")), ("check", rc), (cmd, rc, out[:60]))
        self.assertIsNone(self.evt("PostToolUseFailure", "pytest", error="Command timed out after 2m\n" + none))
        self.assertEqual(self.fail_row("timeout 5 pytest", 124, "")["res"], "unknown")

    def test_gate_that_could_not_run_stays_red(self):
        """⚠As a `run` row it would leave the last green of the gate standing."""
        pd = os.path.join(self.repo, ".claude", "pipelines")
        os.makedirs(pd)
        with open(os.path.join(pd, "p.json"), "w", encoding="utf-8") as f:
            json.dump({"stages": [{"title": "a", "gate": "pytest -q"}]}, f)
        self.assertEqual(self.fail_row("pytest -q", 127, "zsh:1: command not found: pytest\n")["rc"], 127)
        self.assertEqual(self.fail_row("pytest", 127, "zsh:1: command not found: pytest\n")["res"], "unknown")

    def test_filtered_go_and_cargo_are_no_pass(self):
        """One line per package: `head` or `grep` can drop the red one. `tail` keeps go's last line, `FAIL`."""
        go, cargo = "ok  \tm/a\t0.01s\nok  \tm/b\t0.01s\n", "test result: ok. 3 passed; 0 failed; 0 ignored; 0 measured; 0 filtered out; finished in 0.00s\n"
        for cmd in ("go test ./... | head -2", "go test ./... 2>&1 | grep ok", "go test ./... > o.log; head -2 o.log", "(go test ./a; go test ./b) | tail -2"):
            self.assertEqual(self.run_row(cmd, go)["res"], "unknown", cmd)
        self.assertEqual(self.run_row("cargo test --no-fail-fast | head -3", cargo)["res"], "unknown")
        red = self.run_row("go test ./... | head -3", go + "FAIL\tm/c\t0.1s\n")
        self.assertEqual((red["res"], red["steps"][0]["failed"]), ("fail", 1))
        for cmd, out, n in (("go test ./... 2>&1 | tail -20", go, 2), ("go test ./... | tee o.log | tail -5", go, 2), ("go test ./...; echo done", go, 2), ("cargo test | tail -5", cargo, 3)):
            row = self.run_row(cmd, out)
            self.assertEqual((row["res"], row["steps"][0]["n"]), ("pass", n), cmd)
        self.assertEqual(self.run_row("go test ./... 2>/dev/null", go)["steps"][0]["n"], 2)   # its own exit code
        self.assertEqual(self.run_row("pytest | grep passed", "=== 5 passed in 0.10s ===\n")["res"], "pass")   # one last line for the whole run

    def last(self, *runs):
        """Newest episode of the runs (command, exit code, output), 40 minutes apart, as Findings folds their rows."""
        fr = chouette("findings_runs")
        for cmd, rc, out in runs:
            self.clock[0] += 2400
            self.assertIsNotNone(self.fail_row(cmd, rc, out) if rc else self.run_row(cmd, out), cmd)
        eps = fr.fold(fr._cells(self.rows()), self.clock[0] + 2400)
        return eps[-1] if eps else None

    def test_go_red_closes_at_the_same_packages(self):
        ok, v = "".join("ok  \tm/p%d\t0.1s\n" % i for i in range(11)), "=== RUN   TestX%d\n--- PASS: TestX%d (0.00s)\n"
        many = "".join(v % (i, i) for i in range(59))
        red_v = many + ok + "=== RUN   TestR\n--- FAIL: TestR (0.00s)\nFAIL\nFAIL\tm/p11\t0.1s\nFAIL\n"
        red = ok + "--- FAIL: TestR (0.00s)\nFAIL\nFAIL\tm/p11\t0.1s\nFAIL\n"
        full, one = ok + "ok  \tm/p11\t0.1s\n", "".join(v % (i, i) for i in range(20)) + "PASS\nok  \tm/p1\t0.1s\n"
        e = self.last(("go test -v ./...", 1, red_v), ("go test ./...", 0, full))
        self.assertEqual((e["need"], e["end"]), (12, int(self.clock[0])))
        e = self.last(("go test ./...", 1, red), ("go test -v ./p1", 0, one))
        self.assertEqual((e["need"], e["end"]), (12, None))
        for cmd in ("go test -v -run Other ./...", "go test -run=Other ./...", "go test -skip TestR ./... 2>&1 | cat"):
            self.assertIsNone(self.last((cmd, 0, full))["end"], cmd)
        self.assertIsNotNone(self.last(("go test -v ./...", 0, many + full))["end"])

    def test_go_red_behind_a_tail_keeps_the_known_size(self):
        full, red = "".join("ok  \tm/p%d\t0.1s\n" % i for i in range(12)), "ok  \tm/p10\t0.1s\n--- FAIL: TestR (0.00s)\nFAIL\nFAIL\tm/p11\t0.1s\nFAIL\n"
        one = "ok  \tm/p1\t0.1s\nok  \tm/p2\t0.1s\n"
        for cmd in ("go test ./... 2>&1 | tail -5", "go test ./... | grep -v x"):
            e = self.last(("go test ./...", 0, full), (cmd, 0, red), ("go test ./p1 ./p2", 0, one))
            self.assertEqual((self.rows()[-2]["steps"][0]["n"], e["need"], e["end"]), (None, 12, None), cmd)
        self.assertEqual(self.run_row("go test ./... 2>&1 | tee o.log", red)["steps"][0]["n"], 2)

    def gate(self, *runs):
        """The session card's gate word for the runs (command, exit code, output)."""
        from tests import test_sess_verdict as t
        he, ages, rows = chouette("harness_evidence"), [800 - 150 * i for i in range(len(runs))], []
        for age, (cmd, rc, out) in zip(ages, runs):
            w = self.fail_row(cmd, rc, out) if rc else self.run_row(cmd, out)
            row = he._row(w, (w["repo"],), he.EV_KINDS + (he.EV_RUN,))
            rows.append(dict(row, ts=t.NOW - age, steps=[dict(s, secs=5) for s in row["steps"]]))
        return t.ask({t.A: t.ed(9000)}, [t.log(t.A, *[a + 5 for a in ages])], rows, runs=[(900, 200)])[1]

    def test_ordinary_red_then_full_pass(self):
        """The full pass after it closes the episode and is a proven gate. ⚠A cargo red without its size broke both."""
        cargo = "test result: %s. %d passed; %d failed; 0 ignored; 0 measured; 0 filtered out; finished in 0.01s\n%s"
        early, all_ = cargo % ("FAILED", 23, 2, "\nerror: test failed, to rerun pass `--lib`\n"), cargo % ("ok", 25, 0, "") + cargo % ("ok", 15, 0, "")
        pkgs = "".join("ok  \tm/p%d\t0.1s\n" % i for i in range(11))
        red, full = pkgs + "--- FAIL: TestR (0.00s)\nFAIL\nFAIL\tm/p11\t0.1s\nFAIL\n", pkgs + "ok  \tm/p11\t0.1s\n"
        v = "".join("=== RUN   T%d\n--- PASS: T%d (0.00s)\n" % (i, i) for i in range(60))
        for need, a, b in ((25, ("cargo test", 101, early), ("cargo test", 0, all_)), (12, ("go test ./...", 1, red), ("go test ./...", 0, full)),
                           (12, ("go test -v ./...", 1, v + red), ("go test -v ./...", 0, v + full)), (12, ("go test -v ./...", 1, v + red), ("go test ./...", 0, full)),
                           (12, ("go test ./...", 1, red), ("go test -v ./...", 0, v * 6 + full))):
            self.assertEqual(self.gate(a, b), ["ok"], a[0])
            e = self.last(a, b)
            self.assertEqual((e["need"], e["end"]), (need, int(self.clock[0])), a[0])
        one = cargo % ("ok", 40, 0, "")   # a narrower command, or a test removed since
        new = self.last(("cargo test --workspace", 0, cargo % ("ok", 180, 0, "")), ("cargo test -p core", 101, cargo % ("FAILED", 39, 1, "")), ("cargo test -p core", 0, one))
        self.assertEqual(new, e)   # no new episode

    def test_go_pass_read_from_the_middle_has_no_count(self):
        p = os.path.join(self.d, "saved.txt")
        with open(p, "w", encoding="utf-8", newline="") as f:
            f.write("ok  \tm/a\t0.1s\n" + ("y" * 300 + "\n") * 300 + "ok  \tm/b\t0.1s\n")
        for cmd in ("go test -v ./...", "go test -v ./...; echo done"):
            row = self.evt("PostToolUse", cmd, transcript_path=os.path.join(self.d, "s.jsonl"),
                           tool_response={"stdout": "", "stderr": "", "persistedOutputPath": p, "persistedOutputSize": os.path.getsize(p)})
            self.assertEqual((row.get("res", "pass"), row["steps"][0]["n"] or None), ("pass", None), cmd)

    def test_go_with_a_test_filter_has_no_count(self):
        ok, red = "ok  \tm/a\t0.1s\nok  \tm/b\t0.1s\n", "ok  \tm/a\t0.1s\n--- FAIL: TestR (0.00s)\nFAIL\nFAIL\tm/b\t0.1s\nFAIL\n"
        for cmd in ("go test -run X ./...", "go test ./... -skip=X"):
            self.assertEqual(self.run_row(cmd, ok)["steps"], [{"name": "test", "rc": 0, "n": 0, "failed": 0, "secs": 0, "runner": "go"}], cmd)
            row = self.fail_row(cmd, 1, red)
            self.assertEqual((row["rc"], row["steps"][0]["n"], row["steps"][0]["failed"]), (1, 0, 1), cmd)
            for text, res, failed in ((ok, "pass", None), (red, "fail", 1)):
                row = self.run_row(cmd + " | tail -20", text)
                self.assertEqual((row["res"], row["steps"]), (res, [{"name": "test", "n": None, "failed": failed, "skip": None, "secs": None, "runner": "go"}]), cmd)
        row = self.run_row("pytest -q; go test -run X ./a; echo", "5 passed in 0.10s\n" + ok)
        self.assertEqual((row["res"], row["steps"][0]["n"]), ("pass", None))
        self.assertEqual(self.run_row("go test -run X ./...", "ok  \tm/a\t0.1s [no tests to run]\n")["steps"][0]["zero"], True)

    def test_exit_code_0_with_a_red_go_or_cargo_is_no_pass(self):
        """A red without a size must not turn into «passed, count not known»."""
        cell = chouette("findings_runs")._cell
        cargo = "test result: FAILED. 3 passed; 2 failed; 0 ignored; 0 measured; 0 filtered out; finished in 0.01s\nerror: test failed, to rerun pass `--lib`\n"
        go = "ok  \tm/a\t0.1s\n--- FAIL: TestR (0.00s)\nFAIL\nFAIL\tm/b\t0.1s\nFAIL\n"
        for cmd, out in (("cargo test", cargo), ("npm test", cargo), ("go test ./...", go), ("go test -run X ./...", go), ("npm test", "--- FAIL: TestR (0.00s)\n"),
                         ("go test -run X ./a && npm test", "ok  \tm/a\t0.1s\n" + jest(2, 9))):
            row = self.run_row(cmd, out)
            self.assertEqual((row["rc"], cell(row)[1]), (0, "u"), (cmd, row["steps"]))

    def test_nextest_red_waits_for_the_whole_run(self):
        out = "test result: FAILED. 0 passed; 1 failed; 0 ignored; 0 measured; 9 filtered out; finished in 0.00s\n     Summary [   0.123s] %s, 0 skipped\n"
        red, ok = out % "4/10 tests run: 3 passed, 1 failed", "     Summary [   0.123s] %d tests run: %d passed, 0 skipped\n"
        e = self.last(("cargo nextest run", 100, red), ("cargo nextest run a", 0, ok % (4, 4)))
        self.assertEqual((e["need"], e["nf"], e["end"]), (10, 1, None))
        self.assertIsNotNone(self.last(("cargo nextest run 2>&1 | tail -3", 0, ok % (10, 10)))["end"])

    def test_nextest_red_beside_red_doctests(self):
        """A pass of nextest alone does not prove the doctests."""
        doc = "test result: %s. %d passed; %d failed; 0 ignored; 0 measured; 0 filtered out; finished in 0.00s\n"
        ok = "     Summary [   0.123s] 10 tests run: 10 passed, 0 skipped\n"
        red = "     Summary [   0.123s] 10 tests run: 9 passed, 1 failed, 0 skipped\n" + doc % ("FAILED", 4, 1) + "error: doctest failed, to rerun pass `--doc`\n"
        both = ("cargo nextest run && cargo test --doc", 0, ok + doc % ("ok", 5, 0))
        e = self.last(("cargo nextest run", 0, ok), ("cargo nextest run --no-fail-fast; cargo test --doc", 101, red), ("cargo nextest run", 0, ok))
        self.assertEqual((e["need"], e["nf"], e["end"]), (15, 2, None))
        self.assertIsNotNone(self.last(both)["end"])

    def test_script_with_nextest_and_red_doctests(self):
        """`npm test` hides both tools: the green summary of nextest must not cover the red one of cargo."""
        doc = "test result: %s. %d passed; %d failed; 0 ignored; 0 measured; 0 filtered out; finished in 0.00s\n"
        ok, cell = "     Summary [   0.123s] 10 tests run: 10 passed, 0 skipped\n", chouette("findings_runs")._cell
        red, green = ok + doc % ("FAILED", 4, 1) + "error: doctest failed, to rerun pass `--doc`\n", ok + doc % ("ok", 5, 0)
        for cmd in ("npm test | cat", "npm test | tail -30", "npm test; echo done"):
            self.assertEqual(cell(self.run_row(cmd, red))[1:4], ("f", 15, 1), cmd)
        self.assertEqual(cell(self.run_row("npm test", red))[1:4], ("u", 15, 1))
        self.assertEqual(cell(self.run_row("npm test", ok + doc % ("FAILED", 0, 1) + "error: doctest failed, to rerun pass `--doc`\n"))[1:4], ("u", 10, 1))
        self.assertEqual(cell(self.fail_row("npm test", 101, red))[1:4], ("f", 15, 1))
        for a, b in ((("npm test", 101, red), ("npm test", 0, green)), (("npm test | cat", 0, red), ("npm test | cat", 0, green))):
            self.assertEqual(self.gate(a, b), ["ok"], a[0])
            e = self.last(a, b)
            self.assertEqual((e["need"], e["end"]), (15, int(self.clock[0])), a[0])

    def test_nextest_output_of_one_test_is_not_counted(self):
        one = "test result: %s. %d passed; %d failed; 0 ignored; 0 measured; %d filtered out; finished in 0.00s\n"
        ok, cell = "     Summary [   0.123s] %d tests run: %d passed%s, 0 skipped\n", chouette("findings_runs")._cell
        row = self.run_row("cargo nextest run --no-capture", one % ("ok", 1, 0, 0) * 6 + ok % (6, 6, ""))
        self.assertEqual(cell(row)[1:4], ("p", 6, None))
        for pad in ("", "    "):   # a test that passed at the second try
            for cmd in ("cargo nextest run", "cargo nextest run | cat", "npm test | cat"):
                row = self.run_row(cmd, pad + one % ("FAILED", 0, 1, 9) + ok % (10, 10, " (1 flaky)"))
                self.assertEqual((row.get("res"), row["steps"][0]["failed"] or 0), ("unknown" if "|" in cmd else None, 0), (pad, cmd))

    def test_mocha_red_beside_a_green_tool(self):
        out = "\n  18 passing (12ms)\n  2 failing\n\n  1) x\n" + "=== 5 passed in 0.10s ===\n"
        for cmd in ("npx mocha & pytest; wait", "npx mocha || pytest"):
            row = self.run_row(cmd, out)
            self.assertEqual((row["res"], row["steps"][0]["failed"]), ("fail", 2), cmd)

    def test_zero_is_not_read_from_part_of_a_saved_output(self):
        p = os.path.join(self.d, "out.txt")
        with open(p, "w", encoding="utf-8") as f:
            f.write("5 passed in 0.1s\n" + ("y" * 300 + "\n") * 300 + "3 skipped in 0.01s\n")
        row = self.run_row("npm test", "", persistedOutputPath=p, persistedOutputSize=os.path.getsize(p))
        self.assertNotIn("zero", row["steps"][0])
        resp = {"stdout": "", "stderr": "", "persistedOutputPath": p, "persistedOutputSize": os.path.getsize(p)}
        row = self.evt("PostToolUse", "npm test", tool_response=resp, transcript_path=os.path.join(self.d, "s.jsonl"))
        self.assertEqual((row["rc"], "zero" in row["steps"][0]), (0, False))

    def test_reinterpreted_exit_code_is_not_zero(self):
        """Claude Code reports exit 1 of a last `grep` as a success «No matches found»; with `&&` that 1 can be the test's."""
        row = self.run_row("npm test && grep x y", returnCodeInterpretation="No matches found")
        self.assertEqual((row["kind"], row["res"], "rc" in row), ("run", "unknown", False))
        self.assertEqual(self.run_row("npm test && grep x y")["rc"], 0)

    def test_unknown_row(self):
        nul = {"name": "test", "n": None, "failed": None, "skip": None, "secs": None, "runner": "gradle"}
        for out in ("", "all good", "BUILD SUCCESSFUL"):
            row = self.run_row("./gradlew test | tail -3", out)
            self.assertEqual((row["res"], row["src"], row["steps"]), ("unknown", "none", [nul]), out)
            self.assertNotIn("rc", row)
        row = self.run_row("npm run build | tail -3", jest(0, 9))   # only a test run's output is read
        self.assertEqual((row["mode"], row["res"], row["src"]), ("hook-build", "unknown", "none"))
        n = len(self.rows())
        self.assertIsNone(self.run_row("npm test | tail -3", jest(1, 9), backgroundTaskId="b1"))
        self.assertIsNone(self.run_row("npm test | tail -3", jest(1, 9), interrupted=True))
        self.assertIsNone(self.evt("PostToolUseFailure", "npm test | tail -3", error="Command timed out"))
        self.assertIsNone(self.run_row("bash scripts/check.sh --fast | tail -3", jest(1, 9)))
        self.assertEqual(len(self.rows()), n)

    def test_gradle_cut_run(self):   # R1, R2
        nul = {"name": "test", "n": None, "failed": None, "skip": None, "secs": None, "runner": "gradle"}
        for cmd in ("./gradlew test 2>&1 | tail -5", "./gradlew test > o.log 2>&1; tail o.log"):
            for out, res in (("BUILD SUCCESSFUL in 3s\n5 actionable tasks: 5 executed\n", "pass"), ("BUILD FAILED in 1m 3s\n", "fail")):
                row = self.run_row(cmd, out)
                self.assertEqual((row["kind"], row["res"], row["src"], row["steps"], "rc" in row), ("run", res, "sum", [nul], False), (cmd, out))
        row = self.run_row("./gradlew test | tail -9", "6 tests completed, 1 failed, 2 skipped\n\nBUILD FAILED in 3s\n")
        self.assertEqual((row["res"], row["steps"][0]["n"], row["steps"][0]["failed"], row["steps"][0]["skip"]), ("fail", 4, 1, 2))
        ok = "BUILD SUCCESSFUL in 3s\n"
        for cmd in ("timeout 60 ./gradlew test | tail -5", "./gradlew assemble; ./gradlew test | tail -1", "./gradlew build | tail -5"):
            self.assertEqual(self.run_row(cmd, ok)["res"], "unknown", cmd)

    def test_gradle_task_that_may_run_no_test(self):   # R3
        ok = "BUILD SUCCESSFUL in 3s\n"
        for cmd, out in (("./gradlew testDebugUnitTest 2>&1 | tail -20", "> Task :app:javaPreCompileDebugUnitTest\n> Task :app:testDebugUnitTest NO-SOURCE\n" + ok),
                         ("./gradlew checkstyleTest | tail -5", ok), ("./gradlew checkstyleTest | tail -5", "BUILD FAILED in 3s\n"),
                         ("./gradlew test checkstyleTest | tail", "> Task :test NO-SOURCE\n> Task :checkstyleTest\n" + ok),
                         ("X=1 bash -c './gradlew assemble'; ./gradlew test | tail -1", ok)):
            self.assertEqual(self.run_row(cmd, out)["res"], "unknown", cmd)
        self.assertIsNone(self.run_row("./gradlew run --args test | tail", ok))
        self.assertEqual(self.run_row("./gradlew apiTest | tail", "5 tests completed, 1 failed\n\nBUILD FAILED in 3s\n")["res"], "fail")   # a count needs no name
        st = self.run_row("./gradlew checkstyleTest", "> Task :checkstyleTest NO-SOURCE\n" + ok)["steps"][0]
        self.assertIs(st["zero"], True)

    def test_gradle_failure_without_count_under_exit_0(self):   # R3: ignoreFailures, the count went to a dropped stderr
        out, st = "There were failing tests. See the report at: file:///x\n\nBUILD SUCCESSFUL in 3s\n", {"name": "test", "rc": 0, "n": 0, "failed": 0, "secs": 0, "runner": "gradle"}
        for cmd in ("./gradlew test 2>/dev/null", "./gradlew apiTest 2>/dev/null", "./gradlew clean 2>/dev/null && ./gradlew test 2>/dev/null"):
            row = self.run_row(cmd, out)
            self.assertEqual((row["kind"], row["rc"], row["steps"]), ("check", 0, [dict(st, res="fail")]), cmd)
        for cmd, text in (("./gradlew test", "5 tests completed, 1 failed\n" + out), ("./gradlew test", "BUILD SUCCESSFUL in 3s\n"), ("npm test", out)):
            self.assertNotIn("res", self.run_row(cmd, text)["steps"][0], (cmd, text))
        self.assertNotIn("res", self.evt("PostToolUseFailure", "./gradlew test", error="Exit code 1\nBUILD FAILED in 3s\n")["steps"][0])

    def test_gradle_zero(self):   # R3
        plain, ok = {"name": "test", "rc": 0, "n": 0, "failed": 0, "secs": 0, "runner": "gradle"}, "BUILD SUCCESSFUL in 3s\n"
        idle = "> Task :a:test NO-SOURCE\n"
        self.assertEqual(self.run_row("./gradlew test", idle + ok)["steps"], [dict(plain, zero=True)])
        self.assertEqual(self.run_row("./gradlew test", idle + "> Task :b:test\n" + ok)["steps"], [plain])
        self.assertEqual(self.run_row("./gradlew test | cat", idle + ok)["res"], "unknown")

    def test_gradle_row_holds_no_text(self):   # R5
        x = "SENTINEL"
        for end in ("BUILD SUCCESSFUL in 3s\n", "BUILD FAILED in 3s\n"):
            out = "> Task :%s:test\n> Task :%s:test NO-SOURCE\n%sTest > %s() PASSED\n" % (x, x, x, x) + end
            for cmd in ("./gradlew :%s:test | tail" % x, "./gradlew :%s:test" % x):
                self.run_row(cmd, out)
        rows = self.rows()
        self.assertEqual(len(rows), 4)
        self.assertNotIn(x, json.dumps(rows))
        for r in rows:
            run = r["kind"] == "run"
            self.assertEqual(set(r), {"v", "kind", "ts", "mode", "repo", "head", "dirty", "steps"} | ({"res", "src"} if run else {"rc"}))
            self.assertLessEqual(set(r["steps"][0]), {"name", "n", "failed", "skip", "secs", "runner"} if run else {"name", "rc", "n", "failed", "secs", "skip", "zero", "res", "runner"})
            self.assertEqual(r["steps"][0]["runner"], "gradle")

    def test_large_output(self):
        tdir = os.path.join(self.d, "proj")
        os.makedirs(os.path.join(tdir, "s1", "tool-results"))
        saved, out = os.path.join(tdir, "s1", "tool-results", "b1.txt"), os.path.join(self.d, "out.txt")
        text = "x" * 40000 + "\n" + jest(0, 9)
        for p in (saved, out):
            with open(p, "w", encoding="utf-8", newline="") as f:   # sizes are compared: no CRLF
                f.write(text)
        link = os.path.join(tdir, "s1", "tool-results", "l.txt")

        def res(path, cmd="npm test 2>&1 | cat", stdout=text[:30000], tp=os.path.join(tdir, "s1.jsonl"), **kw):
            r = dict({"stdout": stdout, "stderr": "", "persistedOutputPath": path, "persistedOutputSize": len(text)}, **kw)
            return self.evt("PostToolUse", cmd, tool_response=r, transcript_path=tp)["res"]
        self.assertEqual(res(saved), "pass")
        self.assertEqual(res(saved, persistedOutputSize=len(text) + 1), "unknown")   # the file is cut too
        for bad in (out, os.path.join(tdir, "s1", "..", "..", "out.txt"), os.path.join(tdir, "s1", "tool-results"), tdir + "-x", "b1.txt", 7,
                    os.path.join(tdir, "no")):
            self.assertEqual(res(bad), "unknown", bad)
        for tp in (None, "", "s1.jsonl", 7):
            self.assertEqual(res(saved, tp=tp), "unknown", tp)
        if os.name == "posix":
            os.symlink(out, link)
            self.assertEqual(res(link), "unknown")   # leaves the transcript folder
            os.remove(link)
            os.mkfifo(link)
            self.assertEqual(res(link), "unknown")
        # Without the path a full-size stdout is taken as cut: a pass in it is not the end, a failure still counts.
        full = jest(0, 9) + "x" * 30000
        for size in (ev.OUT_FULL, 30000):
            self.assertEqual(res(None, stdout=full[:size], persistedOutputSize=None), "unknown")
        self.assertEqual(res(None, stdout=(jest(0, 9)), persistedOutputSize=None), "pass")
        self.assertEqual(res(None, stdout=(jest(3, 9) + "x" * 30000)[:30000], persistedOutputSize=None), "fail")
        # A tail that starts inside a line drops that piece: `12 failed` must not read as `2 failed`.
        big = "x" * 100 + "1" + "2 failed, 3 passed in 4.00s\n" + "y" * (ev.OUT_TAIL - 28)
        with open(saved, "w", encoding="utf-8", newline="") as f:
            f.write(big)
        self.assertEqual(res(saved, cmd="pytest | cat"), "unknown")

    def test_failure_text_with_a_hole(self):
        def res(err):
            return self.evt("PostToolUseFailure", "pytest; false", error="Exit code 1\n" + err)["res"]
        hole = "\n\n... [123 characters truncated] ...\n\n"
        self.assertEqual(res("a\nb" + hole + "c\n3 passed in 4.00s\n"), "unknown")
        self.assertEqual(res("a\nb" + hole + "c\n2 failed, 3 passed in 4.00s\n"), "fail")
        self.assertEqual(res("a\nb" + hole + "2 failed, 3 passed in 4.00s\n"), "unknown")   # may be the rest of `12 failed`
        self.assertEqual(res("3 passed in 4.00s\n"), "pass")
        self.assertEqual(res("3 passed in 4.00s\n" + "x" * ev.ERR_FULL), "unknown")

    def test_no_text_in_row(self):
        x = "SENTINEL"
        out = "FAIL src/%s.test.js\n  \u25cf %s \u203a name\n" % (x, x) + jest(1, 9)
        for cmd in ("npm test -- %s | tail -40", "K=%s npm test", "npm test; echo %s", "npm test --prefix ./%s | cat", 'npm test; echo "%s $?"'):
            self.run_row(cmd % x, out, stderr=x, hiddenRunFailure=x)
            self.evt("PostToolUseFailure", cmd % x, error="Exit code 1\n%s\n" % x + out, transcript_path="/" + x)
        for n in (0, 1, 77):   # the code itself is not stored either
            self.run_row('npm test; echo "%s $?"' % x, "%s %d\n" % (x, n))
        rows = self.rows()
        self.assertEqual(len(rows), 13)
        self.assertEqual([r["res"] for r in rows[-3:]], ["pass", "fail", "fail"])
        self.assertNotIn("77", json.dumps([dict(r, repo="", head="") for r in rows[-3:]]))
        self.assertNotIn(x, json.dumps([dict(r, repo=r["repo"] if x not in r["repo"].rsplit(os.sep, 1)[-1] else "") for r in rows]))
        words = {v for r in rows for v in [r["kind"], r["mode"], r.get("res"), r.get("src")] + [s["name"] for s in r["steps"]]}
        self.assertLessEqual({s.get("runner") for r in rows for s in r["steps"]}, {"jest", None})
        self.assertLessEqual(words, {"check", "run", "hook-test", "pass", "fail", "unknown", "sum", "none", "test", None})

    def test_printed_exit_code_row(self):
        """R1, R3, R5: the code that the command printed gives a `run` row without counts."""
        null = (None, None, None)
        def row(cmd, out, rc=0):
            r = self.run_row(cmd, out) if not rc else self.evt("PostToolUseFailure", cmd, error="Exit code %d\n" % rc + out)
            self.assertEqual((r["kind"], r["src"], "rc" in r, "rc" in r["steps"][0]), ("run", "none" if r["res"] == "unknown" else "sum", False, False), cmd)
            st = r["steps"][0]
            return r["res"], (st["n"], st["failed"], st["skip"])
        log, pipe = 'npm test > o.log 2>&1; echo "exit $?"', 'npx jest 2>&1 | tail -5; echo "exit ${PIPESTATUS[0]}"'
        self.assertEqual(row(log, "exit 0\n"), ("pass", null))
        self.assertEqual(row(log, "exit 2\n"), ("fail", null))
        self.assertEqual(row(log + "; exit 1", "exit 0\n", 1), ("pass", null))   # the call's own code is the last command's
        self.assertEqual(row(pipe, jest(0, 9) + "exit 0\n"), ("pass", (9, 0, 1)))
        self.assertEqual(row(pipe, jest(0, 9) + "exit 1\n"), ("fail", null))   # green summary, red code
        self.assertEqual(row(pipe, jest(1, 9) + "exit 0\n"), ("fail", (10, 1, 1)))   # red summary, green code
        self.assertEqual(row("timeout 60 " + pipe, jest(0, 9) + "exit 0\n"), ("pass", (9, 0, 1)))   # not cut off: its counts come back
        self.assertEqual(row("npm test | tail -5; echo exit $?", "exit 0\n"), ("unknown", null))   # the code of `tail`
        self.assertEqual(row(log, "exit 0\nexit 0\n"), ("unknown", null))
        self.assertEqual(self.run_row(log, "exit 0\n", persistedOutputSize=90000)["res"], "unknown")   # a part of the output

    def test_uncertain_red_code_is_no_pass(self):
        for cmd, n in (("timeout 60 npm test; echo exit $?", 124), ("ls x && npm test; echo exit $?", 1), ("npm test | head -40; echo exit ${PIPESTATUS[0]}", 1)):
            row = self.run_row(cmd, jest(0, 9) + "exit %d\n" % n)
            self.assertEqual((row["res"], row["src"], row["steps"][0]["n"]), ("unknown", "none", None), cmd)
        row = self.run_row("npx jest; echo exit $?", "exit 127\n")
        self.assertEqual((row["res"], row["steps"][0]["n"]), ("unknown", None))

    def test_green_printed_code_is_no_pass(self):
        """R2, R3: rows of the shapes where the 0 is not the tests' result."""
        for cmd, out in (("ls | grep -q x && npm test; echo exit ${PIPESTATUS[0]}", "exit 0\n"), ("npm test | tail -5; printf 'exit %d\\n' ${PIPESTATUS[0]}", "exit 0\n"),
                         ("npx playwright test; echo exit $?", "  1 failed\n  2 passed (3.1s)\nexit 0\n"), ("./gradlew checkstyleTest; echo exit $?", "BUILD SUCCESSFUL in 1s\nexit 0\n")):
            self.assertEqual(self.run_row(cmd, out)["res"], "unknown", cmd)
        row = self.run_row("set -o pipefail; npx jest 2>&1 | tee gone/o.log; echo exit $?", jest(0, 9) + "exit 1\n")   # the 1 of `tee`
        self.assertEqual(row["res"], "unknown")

    def test_build_run_is_not_read_for_a_code(self):
        with mock.patch.object(ev, "output_of", side_effect=AssertionError("read")):
            for cmd in ("npm run build", "npm run lint", "./gradlew check"):
                self.assertEqual(self.run_row(cmd + '; echo "exit $?"', "exit 0\n")["res"], "unknown", cmd)

    def test_missing_module_is_silent(self):
        """A half-updated hooks/ folder: no row, no output, exit 0. Only a command that hits needs the other modules."""
        d = os.path.join(self.d, "hooks")
        os.makedirs(d)
        shutil.copy(os.path.join(ROOT, "hooks", "ev_hook.py"), d)
        env = dict(os.environ, MAILBOX_DIR=self.data, PYTHONDONTWRITEBYTECODE="1")
        env.pop("CHOUETTE_EVIDENCE", None)
        for cmd in ("npm test", "ls"):
            e = {"hook_event_name": "PostToolUse", "tool_name": "Bash", "cwd": self.repo, "tool_input": {"command": cmd}, "tool_response": {}}
            r = subprocess.run([sys.executable, os.path.join(d, "ev_hook.py")], input=json.dumps(e).encode(), env=env, capture_output=True)
            self.assertEqual((r.returncode, r.stdout, r.stderr), (0, b"", b""), cmd)
        self.assertFalse(os.path.exists(self.data))

    def test_malformed_stdin(self):
        for raw in ("", "{", "[1,2]", '{"tool_name":"Bash","hook_event_name":"PostToolUse","tool_input":7}'):
            out = io.StringIO()
            with mock.patch("sys.stdin", io.StringIO(raw)), contextlib.redirect_stdout(out):
                self.assertEqual(ev.main(), 0)
            self.assertEqual(out.getvalue(), "")
        self.assertEqual(self.rows(), [])

    def test_sweep_old_starts(self):
        os.makedirs(ev.START_DIR)
        old = os.path.join(ev.START_DIR, "old")
        open(old, "w", encoding="utf-8").close()
        os.utime(old, (0, 0))
        self.clock[0] = 10000.0
        self.evt("PreToolUse", "npm test", tuid="new")
        self.assertEqual(os.listdir(ev.START_DIR), ["new"])

    def test_git_safe_opts_match_gitinfo(self):
        with open(os.path.join(ROOT, "chouette", "gitinfo.py"), encoding="utf-8") as f:
            src = f.read().replace('"', "'")
        self.assertIn("GIT_SAFE_OPTS = %r" % ev.GIT_SAFE_OPTS, src)

    def test_filter_scan_matches_viewer(self):
        gf = chouette("git_filters")
        self.assertEqual(gf._HEAD.pattern.replace(b"(filter|hook)", b"filter"), ev._HEAD.pattern)
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        raw = b'[filter.Old]\n[FILTER "a b"]\n[filter "q\\"x"]\n[filter.X "y"]\n[filter ""]\n[core]\n[hook "h"]\n'
        with open(os.path.join(d, "config"), "wb") as f:
            f.write(raw)
        self.assertEqual({"filter." + n for n in ev.filter_names([d])}, set(gf.scan(raw)[0]) - {"hook.h"})


class RepoPrograms(unittest.TestCase):
    """Real git in a temp repo: a clean filter or ssh command set by the repo's own config never runs from the hook."""

    def setUp(self):
        self.d = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.d, True)
        self.marker = os.path.join(self.d, "MARKER")
        self.prog = "touch '%s'; cat" % self.marker
        env = {"GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t",
               "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"}
        for p in (mock.patch.dict(os.environ, env), mock.patch.object(ev, "GIT_TIMEOUT", 20)):
            p.start()
            self.addCleanup(p.stop)
        self.repo = self.mk(os.path.join(self.d, "r"))

    def git(self, repo, *a):
        return subprocess.run(["git", "-C", repo] + list(a), check=True, capture_output=True).stdout.decode("utf-8").strip()

    def mk(self, repo):
        os.mkdir(repo)
        self.git(repo, "init", "-q")
        self.write(repo, "f.txt", "a\n")
        os.utime(os.path.join(repo, "f.txt"), (9, 9))   # older than the index: with a filter, a newer file is unknown
        self.git(repo, "add", "f.txt")
        self.git(repo, "commit", "-qm", "i")
        return repo

    def write(self, repo, rel, text):
        with open(os.path.join(repo, rel), "w", encoding="utf-8") as f:
            f.write(text)

    def arm(self, repo, attrs=".gitattributes"):
        self.git(repo, "config", "filter.evil.clean", self.prog)
        self.write(repo, attrs, "* filter=evil\n")
        os.utime(os.path.join(repo, "f.txt"), (1, 1))   # same size, new mtime: git must hash the file

    def refused(self, repo, want=None):
        """The hook answers `want` (None = unknown) and runs nothing; then plain git does run the program (control)."""
        self.assertEqual(ev.git_status(repo), want)
        self.assertFalse(os.path.exists(self.marker))
        subprocess.run(["git", "-C", repo, "status", "--porcelain", "-uno"], capture_output=True,
                       env=dict(os.environ, GIT_OPTIONAL_LOCKS="0"))
        self.assertTrue(os.path.exists(self.marker))
        os.remove(self.marker)

    def test_clean_filter_not_run(self):
        self.arm(self.repo)
        self.write(self.repo, "f.txt", "b\n")
        self.git(self.repo, "config", "hook.x.command", "touch '%s'" % self.marker)   # git 2.54: status fires no hook
        self.git(self.repo, "config", "hook.x.event", "post-index-change")
        self.refused(self.repo)

    def test_row_says_unknown_not_clean(self):
        self.arm(self.repo)
        self.write(self.repo, "f.txt", "b\n")
        with mock.patch.object(ev, "EV_FILE", os.path.join(self.d, "ev.jsonl")), \
                mock.patch.object(ev, "START_DIR", os.path.join(self.d, "st")):
            row = ev.handle({"hook_event_name": "PostToolUse", "tool_name": "Bash", "tool_use_id": "t1", "cwd": self.repo,
                             "tool_input": {"command": "npm test"}, "tool_response": {}})
        self.assertIsNone(row["dirty"])
        self.assertEqual((row["rc"], len(row["head"])), (0, 7))
        self.assertFalse(os.path.exists(self.marker))

    def test_info_attributes_not_run(self):
        self.arm(self.repo, os.path.join(".git", "info", "attributes"))
        self.refused(self.repo)

    def test_included_config_not_run(self):
        self.arm(self.repo)
        cfg = os.path.join(self.repo, ".git", "config")
        shutil.copy(cfg, os.path.join(self.repo, "x.cfg"))
        self.git(self.repo, "config", "--remove-section", "filter.evil")
        self.git(self.repo, "config", "include.path", "../x.cfg")
        self.refused(self.repo)

    def test_linked_worktree_not_run(self):
        wt = os.path.join(self.d, "wt")
        self.git(self.repo, "worktree", "add", "-q", wt)
        self.assertEqual(ev.git_status(wt), "")
        self.arm(wt)
        self.refused(wt)

    def test_root_as_bare_repo_not_run(self):
        self.arm(self.repo)
        self.git(self.repo, "config", "core.worktree", self.repo)
        g = os.path.join(self.repo, ".git")
        for n in os.listdir(g):
            shutil.move(os.path.join(g, n), os.path.join(self.repo, n))
        self.refused(self.repo)

    def test_parent_repo_not_read(self):
        self.arm(self.repo)
        sub = os.path.join(self.repo, "sub")
        os.makedirs(os.path.join(sub, ".git"))   # not a repository: git would go up
        self.refused(sub)

    @unittest.skipIf(os.name == "nt", "no ':' in Windows file names")
    def test_parent_repo_not_read_past_a_colon_or_its_worktree_setting(self):
        sub = os.path.join(self.repo, "a:b", "in")      # ":" splits GIT_CEILING_DIRECTORIES
        os.makedirs(os.path.join(sub, ".git"))
        self.arm(self.repo)
        self.refused(sub)
        self.git(self.repo, "config", "core.worktree", sub)     # the parent's git dir, but `sub` is its work tree top
        self.assertIsNone(ev.git_status(sub))
        self.assertFalse(os.path.exists(self.marker))

    def _submodule(self):
        sub = self.mk(os.path.join(self.repo, "sub"))
        self.git(self.repo, "add", "sub")
        self.git(self.repo, "commit", "-qm", "s")
        return sub

    def test_submodule_filter_not_run(self):
        sub = self._submodule()
        self.arm(sub)
        self.refused(self.repo)
        self.write(self.repo, "f.txt", "changed\n")
        self.assertIn("f.txt", ev.git_status(self.repo))
        self.assertFalse(os.path.exists(self.marker))

    def test_submodule_clean_dirty_unknown(self):
        sub = self._submodule()
        self.assertEqual(ev.git_status(self.repo), "")
        self.write(sub, "f.txt", "b\n")
        self.assertIn("sub", ev.git_status(self.repo))
        self.git(sub, "checkout", "-q", "f.txt")
        self.git(sub, "config", "include.path", "x.cfg")
        self.assertIsNone(ev.git_status(self.repo))
        rmtree_force(sub)
        os.mkdir(sub)                                     # not checked out
        self.assertEqual(ev.git_status(self.repo), "")

    def test_local_filter_clean_is_known(self):
        """`git lfs install --local`: files as committed are clean; an edit seen only without the filter is unknown."""
        self.git(self.repo, "config", "filter.lfs.clean", self.prog)
        self.git(self.repo, "config", "filter.lfs.process", "touch '%s'; exit 1" % self.marker)
        self.git(self.repo, "config", "filter.lfs.required", "true")
        self.write(self.repo, os.path.join(".git", "info", "attributes"), "* filter=lfs\n")
        self.assertEqual(ev.git_status(self.repo), "")
        os.utime(os.path.join(self.repo, "f.txt"), (1, 1))
        self.assertIsNone(ev.git_status(self.repo))       # ⚠a touched file: its filtered content could differ, see below
        self.write(self.repo, "f.txt", "b\n")
        self.assertIsNone(ev.git_status(self.repo))
        self.assertFalse(os.path.exists(self.marker))
        os.remove(os.path.join(self.repo, "f.txt"))
        self.assertIn(" D f.txt", ev.git_status(self.repo))
        self.assertFalse(os.path.exists(self.marker))

    @unittest.skipUnless(shutil.which("tr"), "tr not installed")
    def test_edit_that_equals_the_stored_blob_is_not_clean(self):
        """A filter that changes its own output: the edited file holds the blob's bytes, so without the filter it looks clean."""
        self.git(self.repo, "config", "filter.r.clean", "tr a-z n-za-m")
        self.write(self.repo, os.path.join(".git", "info", "attributes"), "f.txt filter=r\n")
        self.write(self.repo, "f.txt", "hello\n")
        os.utime(os.path.join(self.repo, "f.txt"), (9, 9))   # older than the index, else git compares contents
        self.git(self.repo, "add", "f.txt")
        self.git(self.repo, "commit", "-qm", "r")
        self.assertEqual(ev.git_status(self.repo), "")
        self.write(self.repo, "f.txt", "uryyb\n")
        os.utime(os.path.join(self.repo, "f.txt"), (1, 1))
        self.assertIn("f.txt", self.git(self.repo, "status", "--porcelain", "-uno"))
        self.assertIsNone(ev.git_status(self.repo))
        # Every stat equal and the file as new as the index: git compares contents, so diff-files says nothing either.
        f, ix = os.path.join(self.repo, "f.txt"), os.path.join(self.repo, ".git", "index")
        self.git(self.repo, "config", "core.trustctime", "false")
        self.write(self.repo, "f.txt", "hello\n")
        os.utime(f, (99, 99))
        self.git(self.repo, "add", "f.txt")
        self.write(self.repo, "f.txt", "uryyb\n")
        os.utime(f, (99, 99))
        os.utime(ix, (99, 99))
        self.assertIn("f.txt", self.git(self.repo, "--no-optional-locks", "status", "--porcelain", "-uno"))
        self.assertIsNone(ev.git_status(self.repo))

    def test_work_tree_elsewhere_is_unknown(self):
        other = os.path.join(self.d, "copy")
        shutil.copytree(self.repo, other, ignore=shutil.ignore_patterns(".git"))
        self.git(self.repo, "config", "core.worktree", other)
        self.write(self.repo, "f.txt", "edited\n")
        self.assertIsNone(ev.git_status(self.repo))

    def _partial(self, **cfg):
        """A partial clone whose rename detection wants a missing blob."""
        for k, v in dict({"core.repositoryformatversion": "1", "extensions.partialClone": "origin",
                          "remote.origin.promisor": "true"}, **cfg).items():
            self.git(self.repo, "config", k, v)
        blob = self.git(self.repo, "rev-parse", "HEAD:f.txt")
        self.git(self.repo, "mv", "f.txt", "g.txt")
        self.write(self.repo, "g.txt", "a\nb\n")
        self.git(self.repo, "add", "g.txt")
        remove_force(os.path.join(self.repo, ".git", "objects", blob[:2], blob[2:]))

    def test_partial_clone_ssh_command_not_run(self):
        self._partial(**{"remote.origin.url": "ssh://host.invalid/r", "core.sshCommand": "touch '%s'; false" % self.marker})
        self.refused(self.repo)

    def test_partial_clone_bundle_uri_helper_not_run(self):
        """fetch.bundleURI is handled before the protocol check; a proxy user without a password asks the helper, offline."""
        self._partial(**{"remote.origin.url": "https://127.0.0.1:1/r", "fetch.bundleURI": "https://127.0.0.1:1/b",
                         "http.proxy": "http://u@127.0.0.1:1", "credential.helper": "!touch '%s'; :" % self.marker})
        self.refused(self.repo)

    @unittest.skipUnless(hasattr(os, "mkfifo"), "FIFOs are POSIX only")
    def test_fifo_files_do_not_block(self):
        def timed(fn, *a):
            out = []
            t = threading.Thread(target=lambda: out.append(fn(*a)), daemon=True)
            t.start()
            t.join(10)
            self.assertTrue(out, "blocked on a FIFO")
            return out[0]
        d = os.path.join(self.repo, ".claude", "pipelines")
        os.makedirs(d)
        self.write(d, "ok.json", '{"stages": [{"gate": "make  x"}]}')
        self.write(d, "big.json", " " * (ev.READ_MAX + 1))
        os.mkfifo(os.path.join(d, "x.json"))
        self.assertEqual(timed(ev.gates, self.repo), {"make x": ["make  x"]})
        os.remove(os.path.join(self.repo, ".git", "HEAD"))
        os.mkfifo(os.path.join(self.repo, ".git", "HEAD"))
        self.assertEqual(timed(ev.head_of, self.repo), "")

    def test_ordinary_repo_still_answers(self):
        os.mkdir(os.path.join(self.repo, "config"))   # a folder of that name is not git config
        self.assertEqual(ev.git_status(self.repo), "")
        self.write(self.repo, "f.txt", "b\n")
        self.assertIn("f.txt", ev.git_status(self.repo))


if __name__ == "__main__":
    unittest.main()
