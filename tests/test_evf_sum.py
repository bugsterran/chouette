"""hooks/evf_sum.py: test summary text -> (res, passed, failed, skipped). Texts are the runners' own output, shortened."""
import importlib.util
import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_spec = importlib.util.spec_from_file_location("evf_sum_t", os.path.join(ROOT, "hooks", "evf_sum.py"))
evf_sum = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(evf_sum)
_spec = importlib.util.spec_from_file_location("evf_cmd_t", os.path.join(ROOT, "hooks", "evf_cmd.py"))
evf_cmd = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(evf_cmd)
read = evf_sum.read
zero = evf_sum.zero
UNKNOWN = ("unknown", None, None, None)
PASS, FAIL = ("pass", None, None, None), ("fail", None, None, None)   # a build line gives no counts

VITEST = " Test Files  1 passed (1)\n      Tests  2 passed | 1 skipped | 1 todo (4)\n   Start at  08:52:58\n   Duration  148ms (tests 11%)\n\n"
VITEST_RED = (" Test Files  1 failed | 1 passed (2)\n      Tests  1 failed | 2 passed | 1 skipped | 1 todo (5)\n"
              "   Start at  08:52:59\n   Duration  149ms\n\n")
VITEST_ANSI = ("\x1b[2m Test Files \x1b[22m \x1b[1m\x1b[31m1 failed\x1b[39m\x1b[22m\x1b[2m | \x1b[22m\x1b[1m\x1b[32m1 passed\x1b[39m\x1b[22m\x1b[90m (2)\x1b[39m\n"
               "\x1b[2m      Tests \x1b[22m \x1b[1m\x1b[31m1 failed\x1b[39m\x1b[22m\x1b[2m | \x1b[22m\x1b[1m\x1b[32m2 passed\x1b[39m\x1b[22m\x1b[2m | "
               "\x1b[22m\x1b[33m1 skipped\x1b[39m\x1b[90m (4)\x1b[39m\n\x1b[2m   Start at \x1b[22m 08:53:00\n")
JEST = "Test Suites: 3 passed, 3 total\nTests:       1 skipped, 1 todo, 12 passed, 14 total\nSnapshots:   0 total\nTime:        0.9 s\nRan all test suites.\n"
JEST_RED = "Test Suites: 1 failed, 1 passed, 2 total\nTests:       2 failed, 5 passed, 7 total\nSnapshots:   0 total\nTime:        1.2 s\n"
NODE = "\u2139 tests 4\n\u2139 suites 1\n\u2139 pass 2\n\u2139 fail 0\n\u2139 cancelled 0\n\u2139 skipped 1\n\u2139 todo 1\n\u2139 duration_ms 71.3\n"
NODE_RED = NODE.replace("tests 4", "tests 5").replace("fail 0", "fail 1") + "\n\u2716 failing tests:\n"
TAP = "ok 1 - ok\nnot ok 2 - bad\n1..2\n" + NODE_RED.replace("\u2139", "#")
PYTEST = "test_a.py ..sx    [100%]\n\n=================== 2 passed, 1 skipped, 1 xfailed in 0.02s ====================\n"
PYTEST_ANSI = ("\x1b[31m========== \x1b[31m\x1b[1m1 failed\x1b[0m, \x1b[32m2 passed\x1b[0m, \x1b[33m1 skipped\x1b[0m, \x1b[31m\x1b[1m1 error\x1b[0m"
               "\x1b[31m in 0.03s\x1b[0m\x1b[31m ==========\x1b[0m\n")
UNITTEST = "...\n----------------------------------------------------------------------\nRan 5 tests in 0.010s\n\nOK (skipped=1, expected failures=1)\n"
UNITTEST_RED = "Ran 7 tests in 0.001s\n\nFAILED (failures=1, errors=1, skipped=1)\n"
GREEN = "BUILD SUCCESSFUL in 3s\n"
GRADLE_RED = "> Task :g1:test FAILED\n\nETest > f() FAILED\n\n6 tests completed, 1 failed, 2 skipped\n\nBUILD FAILED in 3s\n"
MAVEN = ("[INFO] Tests run: 1, Failures: 0, Errors: 0, Skipped: 0, Time elapsed: 0.068 s -- in x.BTest\n"
         "[WARNING] Tests run: 3, Failures: 0, Errors: 0, Skipped: 1\n"
         "[INFO] Tests run: 2, Failures: 0, Errors: 0, Skipped: 0, Time elapsed: 0.057 s - in x.CTest\n"
         "[INFO] Tests run: 2, Failures: 0, Errors: 0, Skipped: 0\n[INFO] BUILD SUCCESS\n")
MAVEN_ANSI = ("[\x1b[1;31mERROR\x1b[m] \x1b[1;31mTests \x1b[0;1mrun: \x1b[0;1m2\x1b[m, \x1b[1;31mFailures: \x1b[0;1;31m1\x1b[m, \x1b[1;31mErrors: "
              "\x1b[0;1;31m1\x1b[m, Skipped: 0, Time elapsed: 0.062 s\x1b[1;31m <<< FAILURE!\x1b[m -- in x.\x1b[1mDTest\x1b[m\n"
              "[\x1b[1;31mERROR\x1b[m] \x1b[1;31mTests run: 2, Failures: 1, Errors: 1, Skipped: 0\x1b[m\n[\x1b[1;34mINFO\x1b[m] \x1b[1;31mBUILD FAILURE\x1b[m\n")
GO_V = ("=== RUN   TestA\n=== RUN   TestA/sub\n--- PASS: TestA (0.00s)\n    --- PASS: TestA/sub (0.00s)\n=== RUN   TestB\n    b_test.go:5: later\n"
        "--- SKIP: TestB (0.00s)\n=== RUN   TestC\n--- FAIL: TestC (0.01s)\nFAIL\nFAIL\texample.com/m/a\t0.012s\nFAIL\n")
CARGO = ("test result: ok. 4 passed; 0 failed; 1 ignored; 0 measured; 0 filtered out; finished in 0.00s\n\n   Doc-tests m\n\n"
         "test result: ok. 0 passed; 0 failed; 0 ignored; 0 measured; 0 filtered out; finished in 0.00s\n")
CARGO_RED = "test result: FAILED. 3 passed; 2 failed; 0 ignored; 0 measured; 0 filtered out; finished in 0.01s\n\nerror: test failed, to rerun pass `--lib`\n"
NEXTEST = "     Summary [   0.123s] %s, 2 skipped\n"


class TestSummary(unittest.TestCase):
    def check(self, cases):
        for name, text, want in cases:
            with self.subTest(name):
                self.assertEqual(read(text), want)

    def test_formats(self):
        self.check([
            ("vitest", VITEST, ("pass", 2, 0, 1)), ("vitest red", VITEST_RED, ("fail", 2, 1, 1)), ("vitest ansi", VITEST_ANSI, ("fail", 2, 1, 1)),
            ("jest", JEST, ("pass", 12, 0, 1)), ("jest red", JEST_RED, ("fail", 5, 2, 0)),
            ("node", NODE, ("pass", 2, 0, 1)), ("node red", NODE_RED, ("fail", 2, 1, 1)), ("tap", TAP, ("fail", 2, 1, 1)),
            ("tap green", NODE.replace("\u2139", "#"), ("pass", 2, 0, 1)),
            ("pytest", PYTEST, ("pass", 2, 0, 1)), ("pytest -q", "2 passed, 2 deselected in 0.00s\n", ("pass", 2, 0, 0)),
            ("pytest long", "=== 1 passed, 3 warnings in 75.32s (0:01:15) ===", ("pass", 1, 0, 0)),
            ("pytest ansi", PYTEST_ANSI, ("fail", 2, 2, 1)),
            ("unittest", UNITTEST, ("pass", 3, 0, 1)), ("unittest red", UNITTEST_RED, ("fail", 4, 2, 1)),
            ("gradle", GRADLE_RED, ("fail", 3, 1, 2)), ("gradle none skipped", "2 tests completed, 2 failed\n", ("fail", 0, 2, 0)),
            ("maven", MAVEN, ("pass", 4, 0, 1)), ("maven ansi", MAVEN_ANSI, ("fail", 0, 2, 0)),
            ("go -v", GO_V, ("fail", 0, 1, None)),
            ("go packages", "ok  \tm/a\t0.1s\nok  \tm/b\t(cached)\tcoverage: 50.0% of statements\n?   \tm/c\t[no test files]\n", ("pass", 2, 0, None)),
            ("go build failed", "ok  \tm/a\t0.1s\nFAIL\tm/b [build failed]\nFAIL\n", ("fail", 1, 1, None)),
            ("cargo", CARGO, ("pass", 4, 0, 1)), ("cargo red", CARGO_RED, ("fail", 3, 2, 0)),
        ])

    def test_line_ends(self):
        self.assertEqual(read(PYTEST.replace("\n", "\r\n")), ("pass", 2, 0, 1))
        self.assertEqual(read("collecting...\r2 passed in 0.01s\n"), ("pass", 2, 0, 0))

    def test_tail_of_five(self):
        for text, want in ((VITEST, ("pass", 2, 0, 1)), (VITEST_RED, ("fail", 2, 1, 1)), (JEST, ("pass", 12, 0, 1)), (UNITTEST, ("pass", 3, 0, 1))):
            self.assertEqual(read("".join(text.splitlines(True)[-5:])), want)

    def test_runner_errors_are_never_a_pass(self):
        self.check([
            ("pytest collection", "=== 6 deselected, 1 error in 0.06s ===", ("fail", 0, 1, 0)),
            ("pytest setup errors", "3 passed, 2 errors in 0.06s", ("fail", 3, 2, 0)),
            ("unittest", "Ran 1 test in 0.000s\n\nFAILED (errors=1)\n", ("fail", 0, 1, 0)),
            ("unittest xpass", "Ran 2 tests in 0.000s\n\nFAILED (unexpected successes=1)\n", ("fail", 1, 1, 0)),
            ("maven", "[ERROR] Tests run: 3, Failures: 0, Errors: 1, Skipped: 0\n", ("fail", 2, 1, 0)),
            ("vitest suite", VITEST.replace("1 passed (1)", "1 failed | 1 passed (2)"), UNKNOWN),
            ("vitest suite, no tests", " Test Files  1 failed (1)\n      Tests  no tests\n   Start at  08:53:00\n", UNKNOWN),
            ("vitest unhandled", VITEST.replace("   Start at", "     Errors  1 error\n   Start at"), UNKNOWN),
            ("jest suite", JEST.replace("3 passed, 3 total", "1 failed, 2 passed, 3 total"), UNKNOWN),
            ("node timeout", NODE.replace("tests 4", "tests 5").replace("cancelled 0", "cancelled 1"), UNKNOWN),
        ])

    def test_stopped_early_is_never_a_pass(self):
        jest = "Test Suites: %s total\nTests:       %s total\nSnapshots:   0 total\nTime:        1 s\n"
        vt = " Test Files  %s\n      Tests  %s\n   Start at  09:06:15\n   Duration  1.10s\n"
        self.check([
            ("jest 2 of 5", jest % ("2 passed, 2 of 5", "9 passed, 9"), UNKNOWN),
            ("jest skipped suite, 2 of 5", jest % ("1 skipped, 2 passed, 2 of 5", "9 passed, 9"), UNKNOWN),
            ("jest none ran", jest % ("0 of 1", "9 passed, 9"), UNKNOWN),
            ("jest tests short", jest % ("2 passed, 2", "9 passed, 12"), UNKNOWN),
            ("jest red, 2 of 5", jest % ("1 failed, 1 passed, 2 of 5", "1 failed, 8 passed, 9"), ("fail", 8, 1, 0)),
            ("jest skipped suite", jest % ("1 skipped, 2 passed, 2 of 3", "4 skipped, 9 passed, 13"), ("pass", 9, 0, 4)),
            ("vitest files short", vt % ("2 passed (5)", "9 passed (9)"), UNKNOWN),
            ("vitest tests short", vt % ("2 passed (2)", "9 passed (12)"), UNKNOWN),
            ("vitest --bail", vt % ("1 failed (3)", "1 failed (3)"), ("fail", 0, 1, 0)),
            ("vitest all parts", vt % ("2 passed | 1 skipped (3)", "3 passed | 1 expected fail | 2 skipped | 1 todo (7)"), ("pass", 3, 0, 2)),
            ("one of two runs short", vt % ("2 passed (5)", "9 passed (9)") + VITEST, UNKNOWN),
        ])

    def test_fail_with_part_of_the_numbers(self):
        self.check([
            ("unittest tail -1", "FAILED (failures=2, skipped=1)\n", ("fail", None, 2, 1)),
            ("unittest subtests", "Ran 2 tests in 0.000s\n\nFAILED (failures=4)\n", ("fail", None, 4, 0)),
            ("node grep fail", "\u2139 fail 1\n", ("fail", None, 1, None)),
            ("go without -v", "--- FAIL: TestC (0.01s)\nFAIL\nFAIL\tm/a\t0.1s\nok  \tm/b\t0.1s\nFAIL\n", ("fail", 1, 1, None)),
            ("go without a package line", "--- FAIL: TestC (0.01s)\nok  \tm/b\t0.1s\n", ("fail", None, 1, None)),
        ])

    def test_modules_not_double_counted(self):
        self.check([
            ("maven modules, equal totals", MAVEN.replace("[INFO] BUILD", "[INFO] Tests run: 2, Failures: 0, Errors: 0, Skipped: 0\n[INFO] BUILD"),
             ("pass", 6, 0, 1)),
            ("maven one red module", MAVEN + MAVEN_ANSI, ("fail", 4, 2, 1)),
            ("gradle modules", GRADLE_RED + GRADLE_RED, ("fail", 6, 2, 4)),
            ("cargo crates", CARGO + CARGO, ("pass", 8, 0, 2)),
            ("vitest repeated", VITEST + "      Tests  2 passed | 1 skipped | 1 todo (4)\n", ("pass", 2, 0, 1)),
            ("vitest workspaces", VITEST + VITEST.replace("2 passed", "5 passed").replace("(4)", "(7)"), ("pass", 7, 0, 2)),
            ("pytest repeated", PYTEST + PYTEST, ("pass", 2, 0, 1)),
            ("unittest repeated", UNITTEST_RED + UNITTEST_RED, ("fail", 4, 2, 1)),
            ("node repeated", NODE + NODE, ("pass", 2, 0, 1)),
            ("node next run", NODE + NODE.replace("tests 4", "tests 5").replace("pass 2", "pass 3"), ("pass", 5, 0, 2)),
        ])

    def test_unsure_is_unknown(self):
        self.check([(repr(t[:40]), t, UNKNOWN) for t in (
            "", "\n\n", "done\n", "BUILD SUCCESSFUL in 1s\n", "[INFO] BUILD SUCCESS\n", "OK\n", "PASS\n", "..sx   [100%]\n",
            "Ran 0 tests in 0.000s\n\nOK\n", "Ran 2 tests in 0.000s\n\nOK (skipped=2)\n", "Ran 2 tests in 0.000s\n\nOK (skipped=3)\n",
            "Ran 2 tests in 0.000s\n\nNO TESTS RAN\n", "Ran 2 tests in 0.000s\nother\nOK\n",
            "=== no tests ran in 0.01s ===", "=== 4 deselected in 0.01s ===", "3 skipped in 0.01s",
            "ok  \tm/a\t0.1s [no tests to run]\n", "?   \tm/c\t[no test files]\n", "=== RUN   TestA\n--- PASS: TestA (0.00s)\n", "--- PASS: TestA (0.00s)\n",
            # the line that would show the failure is not in view
            "      Tests  2 passed (2)\n   Start at  08:52:58\n", " Test Files  1 passed (1)\n      Tests  2 passed (2)\n", "Tests:       2 passed, 2 total\n",
            "# pass 2\n# fail 0\n", "# fail 0\n# cancelled 0\n# skipped 0\n", "# tests 3\n# pass 2\n# fail 0\n", MAVEN.replace("BUILD SUCCESS", ""),
            # mentions of a summary inside a sentence
            "the log said 5 passed in 0.10s yesterday\n", "Tests  2 passed (2) as expected\n", "x 6 tests completed, 1 failed\n",
        )])

    def test_tests_total_proves_nothing_was_cancelled(self):
        self.assertEqual(read("# tests 3\n# pass 3\n# fail 0\n"), ("pass", 3, 0, 0))

    def test_fail_marker_blocks_a_pass(self):
        green = "5 passed in 0.10s\n"
        self.assertEqual(read(green), ("pass", 5, 0, 0))
        for bad in ("BUILD FAILED in 3s", "[INFO] BUILD FAILURE", "FAIL", "FAILED tests/x.py::t", "FAILURE: Build failed with an exception.",
                    "npm ERR! code ELIFECYCLE", "npm error code 1", "\u2009ELIFECYCLE\u2009 Test failed.", "error Command failed with exit code 1.",
                    "error: test failed, to rerun pass `--lib`", "error[E0308]: mismatched types", "panic: boom", "make: *** [test] Error 1",
                    "!!!!!!!!!! KeyboardInterrupt !!!!!!!!!!", "FAIL Required test coverage of 80% not reached. Total coverage: 50.00%",
                    'Jest: "global" coverage threshold for lines (80%) not met: 50%', "ERROR: Coverage for lines (50%) does not meet global threshold (80%)",
                    "exit 1", "EXIT=2", "rc=1", "exit code: 1", "not ok 3 - t", "> Task :a:test FAILED", "test result: FAILED. x"):
            with self.subTest(bad):
                self.assertEqual(read(green + bad + "\n"), UNKNOWN)
                self.assertEqual(read(bad + "\n" + green), UNKNOWN)
                self.assertEqual(read(bad + "\n"), UNKNOWN)   # a marker alone is never a fail
        self.assertEqual(read(green + "exit 0\n"), ("pass", 5, 0, 0))

    def test_every_run_owes_a_summary(self):
        """B1 (R2): a run that died without a summary must not hide behind the next one's."""
        two = PYTEST + PYTEST.replace("2 passed", "3 passed")
        go = "ok  \tm/a\t0.1s\nok  \tm/b\t0.1s\n"
        for text, runs, want in ((PYTEST, 1, "pass"), (PYTEST, 0, "pass"), (PYTEST, 2, "unknown"), (two, 2, "pass"), (two, 3, "unknown"),
                                 (PYTEST + PYTEST, 2, "unknown"),      # may be one run printed twice
                                 (go, 2, "unknown"), (go, 3, "unknown"), (MAVEN, 1, "pass"), (MAVEN, 2, "unknown"),   # Maven totals are per module
                                 (MAVEN + MAVEN, 2, "pass"), (two, None, "unknown"), (UNITTEST_RED, 2, "fail"), (UNITTEST_RED, None, "fail")):
            self.assertEqual(read(text, runs=runs)[0], want, (text[:30], runs))
        self.assertEqual(read(go, runs=2, own=True), ("pass", 2, 0, None))

    def test_lines_of_one_run_do_not_prove_two(self):
        """go prints a line per package and cargo one per test binary: they must not stand in for a run that died."""
        go, dead = "ok  \tm/a\t0.12s\nok  \tm/b\t0.10s\n", "ERROR: usage: pytest [options]\npytest: error: unrecognized arguments: --cov=app\n"
        skip = "=== RUN   TestB\n--- SKIP: TestB (0.00s)\n"
        for text in (dead + go, dead + CARGO, go + "go: go.mod file not found in current directory or any parent directory\n", CARGO, go * 2, dead + CARGO * 2):
            self.assertEqual(read(text, runs=2), UNKNOWN, text)
        self.assertEqual(read(PYTEST + skip + go, runs=3)[0], "unknown")
        again = go.replace("0.1", "0.2")   # the same packages at another time: a second run
        for text, runs, want in ((go + again, 2, 2), (go + again, 3, None), (PYTEST + go, 2, 4), (PYTEST + go, 3, None), (PYTEST + CARGO, 2, 6), (PYTEST + CARGO, 3, None)):
            self.assertEqual(read(text, runs=runs)[1], want, (text, runs))
        for text, n in ((go, 2), (CARGO, 4)):
            self.assertEqual((read(text)[:2], read(text, runs=2, own=True)[:2]), (("pass", n),) * 2)
        self.assertEqual(read(go, runs=3, own=True), UNKNOWN)

    def test_marker_of_a_run_that_never_started(self):
        """B1, B3 (R2): lines without a summary that say a run died, and the node:test coverage threshold."""
        green = "5 passed in 0.10s\n"
        for bad in ("ImportError while loading conftest '/x/conftest.py'.", "ERROR: file or directory not found: nodir", "no tests ran in 0.00s",
                    "=== no tests ran in 0.01s ===", "Error: Cannot find module '/x/b.js'", "Node.js v22.11.0", "\u23af\u23af\u23af Startup Error \u23af\u23af\u23af",
                    "bash: line 1: pytest: command not found", "zsh:1: command not found: pytest", "(eval):1: command not found: pytest",
                    "/bin/sh: vitest: command not found", "sh: 1: vitest: not found",
                    "\u2139 Error: 50.00% line coverage does not meet threshold of 99%.", "# Error: 50.00% line coverage does not meet threshold of 99%."):
            with self.subTest(bad):
                self.assertEqual(read(green + bad + "\n"), UNKNOWN)
                self.assertEqual(read(bad + "\n" + green), UNKNOWN)
                self.assertEqual(read(bad + "\n"), UNKNOWN)

    def test_exit_marker_anywhere_in_the_line(self):
        """B8 (R2): a printed non-zero exit code, wherever it stands."""
        green = ("pass", 5, 0, 0)
        for line in ("=== exit 1 ===", "test exit: 1", "unit rc=1", "rc=1 (unit)", "EXIT_CODE=2", "TEST_EXIT=127 done", "exited with code 1", "--- exit code 1"):
            self.assertEqual(read("5 passed in 0.10s\n" + line + "\n"), UNKNOWN, line)
        for line in ("=== exit 0 ===", "test exit: 0", "rc=0", "rc=0 1 file", "arc=1", "exit 1 is not used here", "rc=1.2.3", "src 5", "next: exit"):
            self.assertEqual(read("5 passed in 0.10s\n" + line + "\n"), green, line)

    def test_zero(self):
        """Text that says no test ran. `read` calls the same text unknown."""
        node = "# tests 0\n# suites 0\n# pass 0\n# fail 0\n# cancelled 0\n# skipped 0\n# todo 0\n# duration_ms 2.3\n"
        cargo = "running 0 tests\n\ntest result: ok. 0 passed; 0 failed; 2 ignored; 0 measured; 3 filtered out; finished in 0.00s\n"
        jest = "Test Suites: 1 skipped, 0 of 1 total\nTests:       3 skipped, 3 total\nSnapshots:   0 total\n"
        go = "?   \tm/c\t[no test files]\n"
        for text in ("3 skipped in 0.01s\n", "=== 2 skipped, 1 deselected, 1 warning in 0.01s ===\n", "=== no tests ran in 0.01s ===\n",
                     "No tests found, exiting with code 0\n", "\nNo test files found, exiting with code 0\n",
                     "No tests found related to files changed since last commit.\n", jest,
                     " Test Files  1 skipped (1)\n      Tests  2 skipped | 1 todo (3)\n   Start at  08:52:58\n",
                     node, node.replace("#", "\u2139"), node.replace("tests 0", "tests 2").replace("skipped 0", "skipped 2"),
                     go, go + go.replace("m/c", "m/d"), "testing: warning: no tests to run\nPASS\nok  \tm/a\t0.1s [no tests to run]\n" + go,
                     "=== RUN   TestB\n    b_test.go:5: later\n--- SKIP: TestB (0.00s)\nPASS\nok  \tm/a\t0.1s\n",
                     "Ran 0 tests in 0.000s\n\nOK\n", "Ran 0 tests in 0.000s\n\nNO TESTS RAN\n", "Ran 2 tests in 0.000s\n\nOK (skipped=2)\n",
                     "     Summary [   0.001s] 0 tests run: 0 passed\n", NEXTEST % "0 tests run: 0 passed",
                     cargo, cargo + "\n   Doc-tests m\n\n" + cargo,
                     "[INFO] No tests to run.\n[INFO] BUILD SUCCESS\n", "[WARNING] Tests run: 2, Failures: 0, Errors: 0, Skipped: 2\n[INFO] BUILD SUCCESS\n"):
            self.assertIs(zero(text), True, text)
            self.assertEqual(read(text), UNKNOWN, text)
            self.assertIs(zero(text, cut=True), False, text)
            self.assertIs(zero(text, runs=None), False, text)
            self.assertIs(zero(text + "\n  10 passing (5ms)\n"), False, text)
            self.assertIs(zero("1,000 passed\n" + text), False, text)
            for bad in ("BUILD SUCCESSFUL in 1s", "FAILED tests/x.py::t", "exit 1", "npm error code 1", "Ran 5 tests in 0.1s", "ok  \tm/z\t0.1s", "# tests 5"):
                self.assertIs(zero(text + bad + "\n"), False, (text, bad))

    def test_zero_needs_proof(self):
        for text in ("", "done\n", "OK\n", "PASS\n", "BUILD SUCCESSFUL in 1s\n", "> Task :test NO-SOURCE\nBUILD SUCCESSFUL in 1s\n", "[INFO] BUILD SUCCESS\n",
                     "2 tests completed, 0 failed, 2 skipped\n", "No tests found, exiting with code 1\n", "1 xfailed in 0.02s\n", "2 skipped, 1 xpassed in 0.02s\n",
                     "2 skipped, 3 subtests passed in 0.02s\n", "1 failed, 2 skipped in 0.02s\n", "Ran 3 tests in 0.0s\n\nOK (skipped=2)\n",
                     "Ran 1 test in 0.0s\n\nOK (expected failures=1)\n", "Ran 0 tests in 0.0s\n\nFAILED (errors=1)\n", "# tests 0\n", "# tests 3\n# pass 0\n# fail 0\n",
                     "test result: ok. 0 passed; 0 failed; 0 ignored; 4 measured; 0 filtered out\n", "Tests:       3 skipped, 9 total\n",
                     NEXTEST % "1 test run: 1 passed", NEXTEST % "0/4 tests run: 0 passed", NEXTEST % "0 tests run: 0 passed" + "error: no tests to run\n",
                     "=== RUN   TestB\n--- SKIP: TestB (0.00s)\nok  \tm/a\t0.1s\nok  \tm/b\t0.1s\n", "--- PASS: TestA (0.00s)\nok  \tm/a\t0.1s\n",
                     "the log said 3 skipped in 0.10s yesterday\n", VITEST, JEST, NODE, PYTEST, UNITTEST, MAVEN, CARGO, GO_V, GRADLE_RED,
                     "2 passed in 0.1s\n" + "x\n" * evf_sum.MAX_LINES + "3 skipped in 0.01s\n", None, 5, b"3 skipped in 0.01s"):
            self.assertIs(zero(text), False, repr(text)[:60])

    def test_zero_every_run_owes_one(self):
        two = "3 skipped in 0.01s\n4 skipped in 0.02s\n"
        for text, runs, want in ((two, 2, True), (two, 3, False), ("3 skipped in 0.01s\n" * 2, 2, False), ("3 skipped in 0.01s\n", 2, False),
                                 ("3 skipped in 0.01s\n", 0, True), (two + "5 passed in 0.1s\n", 2, False)):
            self.assertIs(zero(text, runs=runs), want, (text, runs))

    def test_gradle_build_line(self):   # R1
        for text in (GREEN, "BUILD SUCCESSFUL in 1m 3s", "BUILD SUCCESSFUL in 1h 2m 3s\n", "BUILD SUCCESSFUL in 850ms\n", "\x1b[32;1mBUILD SUCCESSFUL\x1b[0;39m in 3s\n",
                     GREEN * 2, GREEN + "5 actionable tasks: 5 executed\ndone\n", "x\n" * 900 + GREEN, "> Task :compileJava UP-TO-DATE\n> Task :test\n\n" + GREEN):
            self.assertEqual(read(text, gradle=(1, True)), PASS, text[-60:])
            self.assertIs(zero(text, gradle=(1, True)), False)
            self.assertEqual(read(text), UNKNOWN)
        for text in ("BUILD SUCCESSFUL\n", "BUILD SUCCESSFUL in \n", "log: " + GREEN, "BUILD SUCCESSFUL in 3s total\n", "BUILD SUCCESS in 3s\n", ""):
            self.assertEqual(read(text, gradle=(1, True)), UNKNOWN, text)
        self.assertEqual(read("> Task :assemble\n" + GREEN + "> Task :test\nBUILD SUCCESSFUL in 9s\n", gradle=(2, False)), PASS)

    def test_gradle_failed(self):   # R2
        red = "BUILD FAILED in 3s\n"
        for n in (1, 2, None):
            self.assertEqual(read(red, gradle=(n, True)), FAIL)
        self.assertEqual(read(red, cut=True, gradle=(1, True)), FAIL)
        self.assertEqual(read(GREEN + red, gradle=(2, True)), FAIL)
        self.assertEqual(read(GRADLE_RED, gradle=(1, True)), ("fail", 3, 1, 2))
        self.assertEqual(read("6 tests completed, 1 failed, 2 skipped\n" + GREEN, gradle=(1, True)), ("fail", 3, 1, 2))
        self.assertEqual(read("There were failing tests. See the report at: file:///x\n" + GREEN, gradle=(1, True)), FAIL)
        self.assertEqual(read("> There were failing tests. See the report at: file:///x\n", gradle=(None, True)), FAIL)
        for text in (red, "There were failing tests. See the report at: x\n" + GREEN):   # it can be the other command's
            self.assertEqual(read(text, gradle=(2, False)), UNKNOWN)
        self.assertEqual(read(GREEN + red, gradle=(1, True)), UNKNOWN)   # one of the two lines is not this run's

    def test_gradle_not_certain(self):   # R3
        self.assertEqual((evf_sum._G_TEST.pattern, evf_sum._G_SURE.pattern), (evf_cmd._GRADLE_TEST.pattern, evf_cmd._GRADLE_SURE.pattern))
        idle, one = "> Task :a:test NO-SOURCE\n", (1, True)
        for text, gradle in (
                (idle + GREEN, one), (idle.replace("NO-SOURCE", "SKIPPED") + GREEN, one), (GREEN + idle, one), (GREEN + idle + GREEN, one),
                ("> Task :testDebugUnitTest NO-SOURCE\n> Task :test UP-TO-DATE\n" + GREEN, one),   # `:test` only groups the others there
                (idle + "> Task :test UP-TO-DATE\n" + GREEN, one), ("> Task :jvmTest SKIPPED\n> Task :allTests\n" + GREEN, one),
                ("> Task :buildSrc:test UP-TO-DATE\n> Task :test NO-SOURCE\n" + GREEN, one),
                (GREEN, (2, False)), (GREEN, (2, True)), (GREEN * 2, (2, True)), (GREEN + "BUILD SUCCESSFUL in 4s\n", one), (GREEN, (None, True)),
                (idle + GREEN + "> Task :b:test\nBUILD SUCCESSFUL in 4s\n", (2, True)), (GREEN + "BUILD SUCCESSFUL in 4s\n" + idle, (2, True)),
                (GREEN + "exit: 1\n", one), ("ATest > b() FAILED\n" + GREEN, one), ("ATest > b() FAILED (1.2s)\n" + GREEN, one),
                ("Test b() FAILED\n" + GREEN, one), ("> Task :a:test FAILED\n" + GREEN, one), (GREEN + "3 skipped in 0.01s\n", one)):
            self.assertEqual(read(text, gradle=gradle), UNKNOWN, (text, gradle))
        self.assertEqual(read(GREEN, cut=True, gradle=one), UNKNOWN)
        self.assertEqual(read(GREEN, runs=None, gradle=one), UNKNOWN)
        for text in (idle + "> Task :b:test\n", idle + "> Task :b:test UP-TO-DATE\n", "> Task :test UP-TO-DATE\n", "> Task :test FROM-CACHE\n",
                     "> Task :processTestResources NO-SOURCE\n> Task :test\n", "> Task :buildSrc:test NO-SOURCE\n> Task :test\n"):
            self.assertEqual(read(text + GREEN, gradle=one), PASS, text)

    def test_gradle_task_that_may_run_no_test(self):   # R3: only a known name proves that tests ran
        for odd in ("javaPreCompileDebugUnitTest", "checkstyleTest", "pmdTest", "codenarcTest", "spotbugsTest", "detektTest", "dexBuilderDebugAndroidTest",
                    "testAggregateTestReport", "testReport", "jsTest", "allTests", "apiTest"):
            line = "> Task :app:%s\n" % odd
            for text in (line, line + "> Task :app:testDebugUnitTest NO-SOURCE\n", "> Task :test NO-SOURCE\n" + line):
                self.assertEqual(read(text + GREEN, gradle=(1, True)), UNKNOWN, text)
            self.assertEqual(read(line + "> Task :app:testDebugUnitTest\n" + GREEN, gradle=(1, True)), PASS, odd)
        for name in ("test", "testDebugUnitTest", "connectedAndroidTest", "connectedDebugAndroidTest", "jvmTest", "integrationTest", "functionalTests"):
            self.assertEqual(read("> Task :a:%s\n" % name + GREEN, gradle=(1, True)), PASS, name)

    def test_gradle_zero(self):   # R3
        idle = "> Task :a:test NO-SOURCE\n> Task :b:test SKIPPED\n"
        self.assertIs(zero(idle + GREEN, gradle=(1, True)), True)
        self.assertIs(zero("> Task :assemble\n" + GREEN + idle + "BUILD SUCCESSFUL in 4s\n", gradle=(2, False)), True)
        for text, kw in ((idle + "> Task :c:test\n" + GREEN, {}), (GREEN, {}), (idle, {}), (idle + GREEN, {"cut": True}), (idle + GREEN, {"runs": None}),
                         (idle + GREEN, {"runs": 2}), (idle + GREEN, {"gradle": (2, True)}), (idle + GREEN, {"gradle": None}), (idle + "BUILD FAILED in 3s\n", {}),
                         (idle + GREEN + "exit 1\n", {}), (idle + "2 tests completed, 0 failed, 2 skipped\n" + GREEN, {}), (idle + "5 passed in 0.1s\n" + GREEN, {}),
                         ("x\n" * evf_sum.MAX_LINES + idle + GREEN, {})):
            self.assertIs(zero(text, **dict({"gradle": (1, True)}, **kw)), False, (text[-80:], kw))

    def test_runner(self):
        """R1: the tool of the call; None unless the command and the output leave one answer."""
        runner = evf_sum.runner
        mocha, pw = "  3 passing (12ms)\n  1 failing\n", "  1 failed\n    a.spec.ts:3:1\n  4 passed (3.2s)\n"
        seen = {"vitest": (VITEST, VITEST_RED, VITEST_ANSI), "jest": (JEST, JEST_RED), "node": (NODE, NODE_RED, TAP), "unittest": (UNITTEST, UNITTEST_RED, "FAILED (failures=2)\n"),
                "pytest": (PYTEST, PYTEST_ANSI, "2 passed in 0.01s\n", "3 skipped in 0.01s\n"), "gradle": (GRADLE_RED,), "maven": (MAVEN, MAVEN_ANSI),
                "go": (GO_V, "ok  \tm/a\t0.1s\n"), "cargo": (CARGO, CARGO_RED), "mocha": (mocha, "3 passing (2s)\n"), "playwright": (pw, "5 passed (450ms)\n")}
        self.assertEqual(set(seen), set(evf_cmd.RUNNERS))
        self.assertLessEqual({w for w, _ in evf_sum._R_FORMATS} - {""}, set(evf_cmd.RUNNERS))
        for word, texts in seen.items():
            for text in texts:
                self.assertEqual(runner(text, [None]), word, text[:40])      # a script: its summary names it
                self.assertEqual(runner(text, [word]), word, text[:40])
                self.assertEqual(runner(text, [word, word]), word, text[:40])
                self.assertIsNone(runner(text, [None, None]), text[:40])     # two unnamed runs
                self.assertIsNone(runner(text, [None, word]), text[:40])
                self.assertIsNone(runner(text, ["go" if word != "go" else "jest"]), text[:40])   # the output is another tool's
                self.assertIsNone(runner(text + (JEST if word != "jest" else VITEST), [None]), text[:40])   # two formats
        self.assertEqual(runner("no summary", ["pytest"]), "pytest")
        self.assertIsNone(runner("no summary", ["pytest", "jest"]))
        for text in ("", "done\n", "OK\n", "BUILD SUCCESSFUL in 1s\n", "12 files changed in 3s\n", "3 packages in 2s\n", "1 error in 0.5s\n",
                     "# tests 3\n# pass 3\n# fail 0\n", "1..3\n# pass 2\n# skip 0\n# todo 0\n# fail 1\n",      # TAP of mocha, QUnit
                     "5 passed (3s)\n", " 5 pass\n 0 fail\nRan 5 tests across 1 file. [9.00ms]\n",               # TestCafe, bun
                     "(Run Starting)\n" + mocha + "(Run Finished)\n", "(Run Finished)\n", "the log said 5 passed in 0.10s yesterday\n"):
            self.assertIsNone(runner(text, [None]), text)
        for text, names in ((None, [None]), (5, ["pytest"]), (PYTEST, None), (PYTEST, []), (PYTEST, 7), (PYTEST, [[]])):   # never raises
            self.assertIsNone(runner(text, names))

    def test_runner_of_a_part(self):
        """R2: a part of the output does not name the tool of a script; the command still does."""
        runner = evf_sum.runner
        for text, word in ((JEST, "jest"), (VITEST_RED, "vitest"), (PYTEST, "pytest")):
            self.assertEqual((runner(text, [None]), runner(text, [None], True), runner(text, [word], True)), (word, None, word))
        long = "log\n" * evf_sum.MAX_LINES + JEST, "x" * evf_sum.MAX_CHARS + "\n" + JEST   # only the end is read
        for text in long:
            self.assertEqual((runner(text, [None]), runner(text, ["jest"])), (None, "jest"))

    def test_runner_second_tool_without_a_clear_summary(self):
        """R1: a line that proves some tool ran, but not which, blocks every word except that of a tool known to print it."""
        runner = evf_sum.runner
        for line in ("  5 failed", "  1 flaky", "  2 did not run", "  5 passed (3s)", "  2/5 failed (3s)", "  3 failing", "# fail 2", "# pass  3", "1 error in 0.3s",
                     "=== 1 error in 0.30s ===", "no tests ran in 0.01s", "Error: No tests found", "No tests found, exiting with code 1", " 1 fail",
                     "Ran 6 tests across 2 files. [9.00ms]", "1 test failed", "5 specs, 1 failure", "5 examples, 0 failures", "FAILED | 3 passed | 1 failed (3ms)",
                     "OK (5 tests, 5 assertions)", "Tests: 5, Assertions: 5, Failures: 1.", "     Summary [   0.1s] 5 tests run: 4 passed, 1 failed, 0 skipped"):
            for text in (VITEST + line + "\n", line + "\n" + VITEST):
                self.assertIsNone(runner(text, [None]), line)
                self.assertIsNone(runner(text, ["vitest"]), line)
        self.assertIsNone(runner(JEST + "No test files found, exiting with code 1\n", [None]))
        for line in ("  5 failed\n", "1 error in 0.3s\n", "  3 failing\n", "# fail 2\n", " 5 pass\n 1 fail\n"):   # alone: not certain
            self.assertIsNone(runner(line, [None]), line)
        for text, word in (("  5 failed\n    a.spec.ts:3:1\n", "playwright"), ("  1 failed\n  2 flaky\n  1 skipped\n  3 did not run\n  4 passed (3.2s)\n", "playwright"),
                           ("1 error in 0.3s\n", "pytest"), ("  3 passing (12ms)\n  1 pending\n  1 failing\n", "mocha"), (TAP, "node"),
                           ("# tests 3\n# pass 3\n# fail 0\n", "node"), ("No tests found, exiting with code 1\n", "jest"),
                           ("No test files found, exiting with code 1\n", "vitest"), ("Error: No tests found\n", "playwright")):
            self.assertEqual(runner(text, [word]), word, text)   # the command names it, and its own lines do not block it
        for text, word in (("  1 failed\n  2 flaky\n  4 passed (3.2s)\n", "playwright"), ("  3 passing (12ms)\n  1 failing\n", "mocha"), (TAP, "node"),
                           ("=========== 1 error in 0.30s ===========\n", "pytest"), ("=== no tests ran in 0.01s ===\n", "pytest"),
                           ("1 failed, 1 error in 0.30s\n", "pytest"), ("     Summary [   0.1s] 5 tests run: 5 passed, 0 skipped\n", "cargo")):
            self.assertEqual(runner(text, [None]), word, text)
        for line in ("5 failed logins", "retry 2 failed", "12 files changed in 3s", "3 packages in 2s"):   # other text is no summary
            self.assertEqual(runner(VITEST + line + "\n", [None]), "vitest", line)

    def test_cut_output(self):
        for text in (VITEST, JEST, NODE, PYTEST, UNITTEST, MAVEN, CARGO):
            self.assertEqual(read(text, cut=True), UNKNOWN)
        self.assertEqual(read(VITEST_RED, cut=True), ("fail", 2, 1, 1))

    def test_part_of_the_lines(self):
        """go and cargo print one line per package: with a line missing they prove no pass, but a failure still counts."""
        go = "ok  \tm/a\t0.1s\nok  \tm/b\t0.1s\n"
        for text in (go, CARGO, "=== RUN   TestA\n--- PASS: TestA (0.00s)\n" + go):
            self.assertEqual((read(text)[0], read(text, part=True)), ("pass", UNKNOWN))
        for text in (GO_V, CARGO_RED, go + "FAIL\tm/c\t0.1s\n"):
            self.assertEqual(read(text, part=True), read(text))
            self.assertEqual(read(text)[0], "fail")
        for text in (VITEST, JEST, NODE, PYTEST, UNITTEST, MAVEN):
            self.assertEqual(read(text, part=True)[0], "pass")

    def test_go_counts_packages_with_and_without_v(self):
        """The same packages give the same size, however many tests -v shows."""
        run = "=== RUN   Test%s\n--- %s: Test%s (0.00s)\n"
        a, b = "".join(run % (x, "PASS", x) for x in "ABC"), run % ("D", "FAIL", "D")
        ok, red, build = "ok  \tm/a\t0.1s\n", "FAIL\nFAIL\tm/b\t0.1s\n", "FAIL\tm/c [build failed]\n"
        for plain, v, want in (
                (ok + ok.replace("m/a", "m/b"), a + "PASS\n" + ok + run % ("D", "PASS", "D") + "PASS\n" + ok.replace("m/a", "m/b"), ("pass", 2, 0, None)),
                (ok + "--- FAIL: TestD (0.00s)\n" + red + "FAIL\n", a + "PASS\n" + ok + b + red + "FAIL\n", ("fail", 1, 1, None)),
                (ok + build + "FAIL\n", a + "PASS\n" + ok + build + "FAIL\n", ("fail", 1, 1, None)),
                (ok + "--- FAIL: TestD (0.00s)\n" + red + build, a + ok + b + red + build, ("fail", 1, 2, None)),
                (ok, run % ("A", "SKIP", "A") + run % ("B", "PASS", "B") + ok, ("pass", 1, 0, None))):
            self.assertEqual((read(plain), read(v)), (want, want), v)
        skipped = run % ("A", "SKIP", "A") + "PASS\n" + ok
        self.assertEqual((read(skipped), zero(skipped)), (UNKNOWN, True))
        self.assertEqual(read(a), UNKNOWN)                                     # no package line
        self.assertEqual(read(skipped + build), ("fail", 1, 1, None))

    def test_go_with_lines_missing_has_no_size(self):
        """go prints one line per package: a package above the visible end can be missing."""
        ok, red = "ok  \tm/a\t0.1s\n", "ok  \tm/a\t0.1s\n--- FAIL: TestD (0.00s)\nFAIL\nFAIL\tm/b\t0.1s\nFAIL\n"
        long = "y" * 300 + "\n"
        for text, kw, want in ((red, {}, 1), (red, {"gap": 1}, None), (red, {"gap": 2}, None), (red, {"cut": True}, None), (long * 250 + red, {}, None)):
            self.assertEqual(read(text, **kw), ("fail", want, 1, None), kw)
        for text, kw, want in ((ok, {"gap": 1}, ("pass", 1, 0, None)), (ok, {"gap": 2}, PASS), (long * 250 + ok, {}, PASS), (ok, {"cut": True}, UNKNOWN)):
            self.assertEqual(read(text, **kw), want, kw)
        for text in (JEST_RED, PYTEST_ANSI, CARGO_RED, CARGO, NEXTEST % "3 tests run: 2 passed, 1 failed"):   # as printed
            self.assertEqual((read(text, gap=1), read(text, gap=2), read("x\n" * evf_sum.MAX_LINES + text)), (read(text),) * 3)

    def test_go_reads_more_lines_than_the_others(self):
        """-v prints lines for every test: the package lines of a full run are not all in the last MAX_LINES."""
        text = "".join("".join("=== RUN   T%d\n    a_test.go:1: log\n--- PASS: T%d (0.00s)\n" % (t, t) for t in range(30)) + "PASS\nok  \tm/p%d\t0.1s\n" % p for p in range(12))
        self.assertGreater(text.count("\n"), evf_sum.MAX_LINES)
        self.assertEqual(read(text), ("pass", 12, 0, None))
        self.assertEqual(read("--- FAIL: TestR (0.00s)\nFAIL\nFAIL\tm/r\t0.1s\n" + text + "FAIL\n"), ("fail", 12, 1, None))
        self.assertEqual(read(text.replace("PASS: T", "SKIP: T")), UNKNOWN)

    def test_go_counts_a_package_once(self):
        """`go test ./... || go test ./...`: twice the packages would never be reached by a pass."""
        ok, red = "ok  \tm/a\t0.%ds\nok  \tm/b\t0.%ds\n", "ok  \tm/a\t0.1s\nFAIL\tm/b\t0.1s\nFAIL\n"
        self.assertEqual(read(red + ok % (3, 4), runs=None), ("fail", 1, 1, None))
        self.assertEqual(read(ok % (1, 2) + ok % (3, 4), runs=2), ("pass", 2, 0, None))

    def test_nextest(self):
        slow = " (1 slow, 1 flaky, 2 leaky)"
        for text, want in (
                ("10 tests run: 10 passed", ("pass", 10, 0, 2)), ("10 tests run: 10 passed" + slow, ("pass", 10, 0, 2)), ("1 test run: 1 passed", ("pass", 1, 0, 2)),
                ("10 tests run: 8 passed, 2 failed", ("fail", 8, 2, 2)), ("1 test run: 0 passed, 1 failed", ("fail", 0, 1, 2)),
                ("10 tests run: 4 passed" + slow + ", 1 failed, 2 exec failed, 3 timed out", ("fail", 4, 6, 2)),
                ("10 tests run: 9 passed, 1 timed out", ("fail", 9, 1, 2)), ("10 tests run: 9 passed, 1 exec failed", ("fail", 9, 1, 2)),
                ("10 tests run: 9 passed, 1 failed (1 due to being leaky)", ("fail", 9, 1, 2)),
                ("4/10 tests run: 3 passed, 1 failed", ("fail", 9, 1, 2)), ("4/10 tests run: 4 passed", UNKNOWN), ("1/1 test run: 1 passed", UNKNOWN),
                ("0 tests run: 0 passed", UNKNOWN), ("10 tests run: 9 passed", UNKNOWN), ("10 tests run: 10 passed, 1 odd", UNKNOWN),
                ("10 tests run: 8 passed, 1 failed", ("fail", None, 1, 2)), ("10 tests run: 8 passed, 1 failed, 1 odd", ("fail", None, 1, 2))):
            self.assertEqual(read(NEXTEST % text), want, text)
            self.assertEqual(read(NEXTEST % text, cut=True), want if want[0] == "fail" else UNKNOWN, text)
        green = NEXTEST % "10 tests run: 10 passed"
        self.assertEqual((read(green + green), read(green + green, runs=2)), (("pass", 10, 0, 2), UNKNOWN))   # printed twice
        self.assertEqual(read(green + "error: test run failed\n"), UNKNOWN)
        self.assertEqual(read("        PASS [   0.004s] m tests::a\n", runs=1), UNKNOWN)   # the summary is not in view

    def test_nextest_prints_the_output_of_a_test(self):
        """Each test is a run of its own there: its `test result` line is not one of `cargo test`."""
        line = "test result: %s. %d passed; %d failed; 0 ignored; 0 measured; %d filtered out; finished in 0.00s\n"
        one, doc = line % ("FAILED", 0, 1, 9), line % ("ok", 5, 0, 0)
        red, green = NEXTEST % "10 tests run: 9 passed, 1 failed", NEXTEST % "10 tests run: 10 passed"
        for text in (one + red, "    " + one + red, red + one + "error: test run failed\n", one + one + red):
            self.assertEqual(read(text), ("fail", 9, 1, 2), text)
        for text in ("    " + line % ("ok", 1, 0, 9), line % ("ok", 1, 0, 9), line % ("ok", 1, 0, 0) * 6):   # --no-capture
            self.assertEqual(read(text + green), ("pass", 10, 0, 2), text)
        self.assertEqual(read(line % ("ok", 1, 0, 9) + green + doc, runs=2), ("pass", 15, 0, 2))
        self.assertEqual(read(line % ("ok", 1, 0, 9) + green, runs=2), UNKNOWN)
        for runs in (1, 2, None):   # a test that passed at the second try: no failure, but not a clear pass
            self.assertEqual((read("    " + one + green, runs=runs), read(one + green, runs=runs)), (UNKNOWN, UNKNOWN))
        self.assertEqual(read(green + doc, runs=2), ("pass", 15, 0, 2))
        self.assertEqual(read(green + line % ("ok", 1, 0, 0), runs=2), UNKNOWN)   # one doctest reads like the output of a test
        docs, again = line % ("FAILED", 4, 1, 0), "error: %s failed, to rerun pass `--doc`\n"
        for runs in (1, 2, None):   # a script can run both
            self.assertEqual(read(green + docs + again % "doctest", runs=runs), ("fail", 14, 1, 2))
            self.assertEqual(read(one + green + docs + again % "doctest", runs=runs), ("fail", 14, 1, 2))   # and a second try
            self.assertEqual(read("    " + one + red + docs, runs=runs), ("fail", 13, 2, 2))
            self.assertEqual(read(one + red + doc, runs=runs), ("fail", 14, 1, 2))
            for word in ("test", "doctest"):   # one red doctest: a failure, the size stays
                self.assertEqual(read(green + line % ("FAILED", 0, 1, 0) + again % word, runs=runs), ("fail", 9, 1, 2))
            self.assertEqual(read(red + one + again % "doctest", runs=runs), ("fail", 9, 1, 2))
        self.assertEqual(read("  " + CARGO_RED.replace("\n", "\n  ")), read(CARGO_RED))   # indented, but not by nextest
        self.assertEqual(read(doc, runs=2), UNKNOWN)
        self.assertEqual(read(green + doc, runs=2, part=True), UNKNOWN)

    def test_mocha_failures(self):
        self.assertEqual(read("  18 passing (12ms)\n  1 pending\n  2 failing\n\n  1) x\n"), ("fail", None, 2, None))
        self.assertEqual(read("\x1b[31m  2 failing\x1b[0m\n5 passed in 0.10s\n", runs=2), ("fail", None, 2, None))
        for text in ("  20 passing (12ms)\n", "the log said 2 failing\n", "2 failing tests\n"):
            self.assertEqual(read(text), UNKNOWN)

    def test_idle_tool_and_code_must_fit(self):
        """The proof is a line of that tool with the exit code it has then."""
        gone, none = "zsh:1: command not found: pytest\n", "No test files found, exiting with code 1\n"
        for text in (gone, "bash: line 3: pytest: command not found\n", "sh: 1: pytest: not found\n", "env: pytest: No such file or directory\n", "zsh:1: no such file or directory: ./.venv/bin/pytest\n"):
            self.assertIs(evf_sum.idle(text, 127, "pytest"), True, text)
            self.assertIs(evf_sum.idle(text, 1, "pytest"), False, text)
        for text, rc, name, want in ((none, 1, "vitest", True), (none, 1, "pytest", False), (none, 2, "vitest", False), (none + "  3 passing (5ms)\n", 1, "vitest", False),
                                     (none + "FAIL x\n", 1, "vitest", False), (gone + "2 failing\n", 127, "pytest", False), (gone, 127, None, False), (None, 127, "pytest", False),
                                     (gone + "y\n" * evf_sum.MAX_LINES, 127, "pytest", False), ("no tests ran in 0.01s\n", 5, "pytest", True),
                                     ("no tests ran in 0.01s\n", 5, "jest", False), ("the test said: command not found: pytest\n", 127, "pytest", False),
                                     ("error: no tests to run\n", 4, "cargo", True), ("error: no tests to run\n", 101, "cargo", False), ("error: no tests to run\n", 4, "go", False),
                                     ("error: no tests to run\nerror: could not compile `m`\n", 4, "cargo", False), (NEXTEST % "3 tests run: 3 passed" + "error: no tests to run\n", 4, "cargo", False)):
            self.assertIs(evf_sum.idle(text, rc, name), want, (text and text[:50], rc, name))

    def test_bounds(self):
        pad = "x" * 80 + "\n"
        self.assertEqual(read(pad * 5000 + PYTEST), ("pass", 2, 0, 1))
        self.assertEqual(read(PYTEST + pad * 5000), UNKNOWN)
        self.assertEqual(read(PYTEST + "\n" * evf_sum.MAX_LINES), UNKNOWN)
        self.assertEqual(read("5 passed in 0.1s" + " x" * evf_sum.MAX_LINE), UNKNOWN)
        tail = "2 passed in 0.10s\n"   # the 64 KiB cut falls inside `12 passed`
        text = "1" + tail + "y\n" * ((evf_sum.MAX_CHARS - len(tail)) // 2)
        self.assertEqual(len(text), evf_sum.MAX_CHARS + 1)
        self.assertEqual(read(text), UNKNOWN)

    def test_returns_numbers_only(self):
        mb = 1 << 20
        secret = "SENTINEL_name"
        hostile = [
            "x" * mb, "\x1b[" * (mb // 2), "\x1b]" * (mb // 2), "\x1b[" + "0" * mb, "1 passed, " * (mb // 10), "9" * mb, "\r" * mb, "\n" * mb, "\t" * mb,
            ("1 failed, " * 39 + "\n") * (mb // 391), ("Tests  " + " " * 390 + "\n") * (mb // 398), ("=" * 399 + "\n") * (mb // 400),
            ("--- FAIL: %s (0.00s)\n" % secret) * (mb // 34), ("FAILED (%s=1)\n" % secret) * (mb // 26), ("ok  \t%s\t1s\n" % secret) * (mb // 21),
            "\u0661 passed in 0.10s\n" * 3, "99999999999 passed in 0.10s\n", "\ud800 5 passed in 1s\n" * 9, "Ran 1 test in 1s\n" * (mb // 17), "\x00" * mb,
        ]
        for text in hostile + [None, 5, b"5 passed in 0.10s", ["5 passed in 0.10s"], {}]:
            for cut in (False, True):
                self.assertIn(read(text, cut, gradle=(1, True))[0], ("pass", "fail", "unknown"))
                r = read(text, cut)
                self.assertIs(type(r), tuple)
                self.assertEqual(len(r), 4)
                self.assertIn(r[0], ("pass", "fail", "unknown"))
                for n in r[1:]:
                    self.assertTrue(n is None or (type(n) is int and n >= 0), type(n))
                if r[0] == "unknown":
                    self.assertEqual(r, UNKNOWN)
        self.assertEqual(read("\u0661 passed in 0.10s\n"), UNKNOWN)
        self.assertEqual(read("99999999999 passed in 0.10s\n"), UNKNOWN)

    def test_no_backtracking(self):
        """Work grows with the line count only: no regex may take more than its share on the longest line it is given."""
        n = evf_sum.MAX_LINE
        rx = [v for v in vars(evf_sum).values() if isinstance(v, re.Pattern)] + [r for _, r in evf_sum._R_HINTS] + [r[3] for r in evf_sum._I_LINES]
        self.assertGreater(len(rx), 15)
        for r in rx:   # no unbounded repeat inside a repeat
            self.assertIsNone(re.search(r"[+*]\)[+*]|\}\)[+*]", r.pattern), r.pattern)
        for line in ("1 passed, " * (n // 10), "1 runs, " + "failures" * (n // 8 - 1), "ok | " + "1 passed" * (n // 8 - 1), "Summary [" + "1" * (n - 9)):
            self.assertIn(evf_sum.runner((line + "\n") * evf_sum.MAX_LINES, ["go"]), ("go", None))
        for line in ("1 a" * (n // 3), "1 passed, " * (n // 10), "Coverage for " + "a" * (n - 13), "sh:" * (n // 3), "exit code" * (n // 9), "Tests run: " + "1" * (n - 11), "a=1, " * (n // 5),
                     "> Task :" + "a:" * (n // 2 - 5), "> Task :" + "testA" * (n // 5 - 2), "BUILD SUCCESSFUL in " + "1s " * (n // 3 - 7)):
            self.assertEqual(read((line + "\n") * evf_sum.MAX_LINES, gradle=(1, True)), UNKNOWN)


if __name__ == "__main__":
    unittest.main()
