"""hooks/evf_code.py: the exit code that a command printed for its own test run, and every shape where it must not be read."""
import importlib.util
import os
import shutil
import tempfile
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _load(name, rel):
    spec = importlib.util.spec_from_file_location(name, os.path.join(ROOT, rel))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


code = _load("evf_code_t", "hooks/evf_code.py")
LOOSE = "PASS a.test.js\nall done\n"   # output without a summary


class Code(unittest.TestCase):
    def setUp(self):
        self.d = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.d, True)
        os.mkdir(os.path.join(self.d, "sub"))

    def say(self, cmd, text, part=False):
        run = code.evf_shell.find(cmd, self.d)
        self.assertIsNotNone(run, cmd)
        return code.verdict(cmd, text, part, run)

    def both(self, cmd, line="exit %d"):
        """Verdicts for a printed 0 and a printed 1."""
        return tuple(self.say(cmd, LOOSE + line % n + "\n") for n in (0, 1))

    def nothing(self, *cmds, line="exit %d"):
        for cmd in cmds:
            self.assertEqual(self.both(cmd, line), (None, None), cmd)

    def test_printed_code_is_read(self):
        for cmd, line in (
                ('npm test; echo "exit $?"', "exit %d"), ("npm test > o.log 2>&1\necho exit ${?}", "exit %d"), ("npm test\n\n# note\necho \"rc=$? end\"", "rc=%d end"),
                ('npm test 2>&1 | tail -5; echo "exit ${PIPESTATUS[0]}"', "exit %d"), ('npm test | tail -5; echo "exit ${pipestatus[1]}"', "exit %d"),
                ('npm test | tail -5; echo "exit $pipestatus[1]"', "exit %d"), ("npm test | grep x; echo exit ${PIPESTATUS[0]}", "exit %d"),
                ("npm test; echo exit ${PIPESTATUS[0]}", "exit %d"), ('set -o pipefail; npm test | tail -5; echo "exit $?"', "exit %d"),
                ('npm test; printf "exit %s\\n" $?', "exit %d"), ("npm test; printf 'exit %d\\n' \"$?\"", "exit %d"), ('npm test; printf "\\nexit $?\\n"', "exit %d"),
                ('(cd sub && npm test); echo "exit $?"', "exit %d"), ('(set -o pipefail; npm test | tail); echo "exit $?"', "exit %d"),
                ("npm test; echo $?", "%d"), ("CI=1 npm test; echo exit $?", "exit %d"), ("time npm test; echo exit $?", "exit %d"),
                ('cd sub && npm test; echo "exit $?"', "exit %d"), ('npm test; echo -e "\\n== exit $? =="; git status | head', "== exit %d =="),
                ('npm test; echo "a\n  exit $?"', "  exit %d"), ('npm run lint | head; npm test; echo "exit $?"; exit 1', "exit %d")):
            self.assertEqual(self.both(cmd, line), ("pass", "fail"), cmd)
        self.assertEqual(self.say('npm test; echo "exit $?"', "\x1b[32mexit 0\x1b[0m\r\n"), "pass")

    def test_not_surely_the_tests_code(self):
        self.nothing('npm test | tail; echo "exit $?"', 'npm test; ls; echo "exit $?"', "npm test; R=$?; echo exit $?", "npm test || true; echo exit $?", "! npm test; echo exit $?",
                     "if npm test; then ls; fi; echo exit $?", "for i in 1 2; do npm test; echo exit $?; done", "set -e; npm test; echo exit $?",
                     "exec 2>&1; npm test; echo exit $?", "npm test && echo exit $?", "npm test || echo exit $?", "npm test; { echo exit $?; }", "(npm test; ls); echo exit $?",
                     "(npm test) | cat; echo exit $?", "yes | npm test; echo exit $?", "yes | (npm test); echo exit $?", "npm test | (tail); echo exit $?",
                     "(npm test | tail); echo exit ${PIPESTATUS[0]}", "trap 'exit 0' EXIT; npm test; echo exit $?", "npm test; X=1 echo exit $?", "npm test; git log exit $?",
                     "[ -d x ] || exit 0; npm test; echo exit $?", ". ./env; npm test; echo exit $?", "ls || npm test; echo exit $?",
                     "pipestatus=(0 0); npm test | tail; echo exit ${pipestatus[1]}", "npm test; echo exit 1", "npm test",
                     "setopt pipefail; npm test | tail; echo exit $?")
        self.assertIsNone(self.say("npm test & pytest; echo exit $?", "exit 0"))   # the first one runs in the background

    def test_template_that_is_not_plain(self):
        self.nothing('npm test; echo "$(tail o.log) exit $?"', "npm test; echo `ls` exit $?", 'npm test; echo "$X exit $?"', 'npm test; echo "exit $? ${PIPESTATUS[0]}"',
                     'npm test; echo -n "exit $?"', 'npm test; echo -ne "exit $?\\n"', 'npm test; printf "exit $?"', 'npm test; printf "exit %s %s\\n" $? a', 'npm test; printf "%5d exit $?\\n"',
                     'npm test; printf "exit %03d\\n" $?', 'npm test; printf "exit %s\\n" "$? "', 'npm test; echo -e "\\texit $?"', 'npm test; echo "exit $?\\nend"',
                     "npm test; echo exit ${?:-0}", "npm test; echo exit ${PIPESTATUS[1]}", "npm test; echo exit $#")
        self.nothing('npm test; echo "exit 1$?"', 'npm test; echo "exit 1$?"', line="exit 1%d")
        self.nothing('npm test; echo "exit $?0"', line="exit %d0")
        self.nothing("npm test | tail; echo ${PIPESTATUS[0]}", line="%d")

    def test_line_must_be_there_once(self):
        cmd = 'npm test; echo "exit $?"'
        for text in ("exit 0\nexit 0", "exit 1\nexit 0", "exit 0\nexit 1", "+ echo exit 0\nexit 0", "x exit 0\nexit 1", "okexit 0", "exit 0 ", "exit 1", "exit 0.", "exit", "", "exit 00",
                     "exit 999", "exit 1234", "exit \u0660"):
            want = {"exit 0 ": "pass", "exit 1": "fail"}.get(text)
            self.assertEqual(self.say(cmd, LOOSE + text), want, text)
            self.assertIsNone(self.say(cmd, LOOSE + text, part=True), text)
        self.assertIsNone(self.say("npm test; echo $?", "total 3\n0"))
        # the shell that does not know the name prints no code, so a line of the test must not stand in for it
        for mark in ("${PIPESTATUS[0]}", "${pipestatus[1]}", "$pipestatus[1]"):
            for own in ("exit", "exit [1]"):
                self.assertIsNone(self.say('npm test | tail; echo "exit %s"' % mark, "exit 0\n" + own), mark)

    def test_echo_that_does_not_reach_the_call(self):
        self.nothing("npm test; echo exit $? > f", "npm test; echo exit $? >> f", "npm test; echo exit $? | grep x", "{ npm test; echo exit $?; } | head -3",
                     "{ npm test; echo exit $?; } > f", "{ { npm test; echo exit $?; }; ls; } 2>/dev/null",
                     "{ npm test; echo exit $?; cat o.log; } | tail -3")   # the tail can keep an older line of the log
        for cmd in ("{ npm test; echo exit $?; } 2>&1 | tail -3", "{ npm test; echo exit $?; } | tee f", "npm test; echo exit $? | cat", "npm test; echo exit $? >&2",
                    "{ npm test; echo exit $?; cat o.log; } | tee f"):
            self.assertEqual(self.both(cmd), ("pass", "fail"), cmd)

    def test_several_runs(self):
        two = 'pytest a; echo "a $?"; npx jest b; echo "b $?"'
        for a, b, want in ((0, 0, "pass"), (0, 1, "fail"), (1, 0, "fail"), (2, 1, "fail")):
            self.assertEqual(self.say(two, "a %d\nb %d\n" % (a, b)), want, (a, b))
        self.assertIsNone(self.say(two, "a 0\n"))
        self.assertIsNone(self.say("pytest a; npx jest b; echo exit $?", "exit 0"))
        self.assertEqual(self.say("pytest a | tail; npx jest b; echo exit $?", "exit 1"), "fail")
        self.assertIsNone(self.say('pytest a; echo "exit $?"; npx jest b; echo "exit $?"', "exit 0\nexit 0"))
        for n, want in ((8, "pass"), (9, None)):
            self.assertEqual(self.say("; ".join('pytest %d; echo "r%d: $?"' % (k, k) for k in range(n)), "".join("r%d: 0\n" % k for k in range(n))), want, n)

    def test_codes_that_are_not_a_failed_test(self):
        def say(cmd, n, more=""):
            return self.say(cmd + "; echo exit $?", more + "exit %d\n" % n)
        pf = "set -o pipefail; "
        for cmd, n in (("timeout 60 npm test", 124), ("npx jest", 127), ("npx jest", 126), ("npm test", 141), (pf + "npm test | grep x", 1), (pf + "npm test | head", 1),
                       (pf + "npm test | LC_ALL=C grep -q x", 1), ("ls && npm test", 1), ("npm test > $X", 1), ("cd gone && npm test", 1)):
            self.assertEqual(say(cmd, n), "red", cmd)
        self.assertIsNone(say("npm test > gone/log", 1))   # it never started
        for cmd in ("npm test | head", "npm test | grep -m1 x", "npm test | grep --quiet x"):
            self.assertEqual(self.say(cmd + "; echo exit ${PIPESTATUS[0]}", "exit 1"), "red", cmd)
        self.assertEqual(say("pytest a", 5, "no tests ran in 0.01s\n"), "red")   # proven by its line: no fail, and still no pass
        self.assertEqual(say("pytest a", 4, "ERROR: file or directory not found: a\n"), "red")
        self.assertEqual(self.say("cd sub && pytest a; echo a $?; cd %s; pytest b; echo b $?" % self.d.replace(os.sep, "/"), "a 0\nb 1"), "red")   # another folder than the row's
        for cmd, n in (("npm test", 130), ("npm test", 143), ("npm test", 127), ("pytest a", 5), (pf + "npm test 2>&1 | tee | tail -n 5", 1), ("timeout 60 npm test; npm test", 1)):
            self.assertEqual(say(cmd, n), "fail", cmd)

    def test_green_code_with_a_fail_marker_or_no_tests(self):
        cmd = "npm test; echo exit $?"
        for line in ("FAIL a.test.js", "a > b FAILED", "make: *** [x] Error 1", "lint rc=2", "There were failing tests", "FAIL a\rdone", "No tests found, exiting with code 0",
                     "Tests:       0 total"):
            self.assertIsNone(self.say(cmd, line + "\nexit 0\n"), line)
        self.assertEqual(self.say(cmd, "FAIL a.test.js\nexit 1\n"), "fail")
        self.assertIsNone(self.say("./gradlew test; echo exit $?", "> Task :test NO-SOURCE\nBUILD SUCCESSFUL in 1s\nexit 0"))
        self.assertEqual(self.say("./gradlew test; echo exit $?", "exit 0"), "pass")

    def test_pipestatus_after_a_joined_command(self):
        """R2: `&&` ends the list before the test, so the marker still holds the code of the earlier pipe."""
        for mark in ("${PIPESTATUS[0]}", "${pipestatus[1]}", "$pipestatus[1]"):
            self.nothing(*(cmd + "; echo exit " + mark for cmd in (
                "cat f | grep -q x && npm test", "ls | grep x && npm test | tail -5", "true && ls | grep x && npm test | tail", "ls && npm test")))
            self.assertEqual(self.both("ls | grep x; cd sub && npm test | tail; echo exit " + mark), ("pass", "fail"))   # the folder is there
        self.assertEqual(self.both("cat f | grep -q x && npm test; echo exit $?"), ("pass", "red"))

    def test_pipestatus_of_a_timed_pipe(self):
        """R1: zsh keeps only the last code of `time a | b` in `pipestatus`, so the marker holds the 0 of the filter."""
        for mark in ("${PIPESTATUS[0]}", "${pipestatus[1]}", "$pipestatus[1]"):
            for cmd in ("time npm test 2>&1 | tail -5", "time CI=1 npm test | tail", "CI=1 time npm test | tail", "time -p npm test | tail", "npm test | time tail -5"):
                self.nothing(cmd + "; echo exit " + mark)
        self.assertEqual(self.both("set -o pipefail; time npm test | tail -5; echo exit $?"), ("pass", "fail"))
        self.assertEqual(self.both("time npm test; echo exit $?"), ("pass", "fail"))

    def test_command_that_cannot_be_read(self):
        """R2: `((a); b)` is read as arithmetic, so a red test inside it is not seen."""
        for head in ("((exit 3); pytest r)", "((pytest r); ls)", "((exit 3); { pytest r | tee log; })", "$(cat cmd)"):
            self.nothing(head + "\nnpx jest > log; echo exit $?")
        self.assertEqual(self.both("(ls); npx jest > log; echo exit $?"), ("pass", "fail"))

    def test_printf_number_of_an_unknown_name(self):
        """R1: `printf %d` prints 0 for a name that the shell does not know."""
        for mark in ("${PIPESTATUS[0]}", "${pipestatus[1]}", "$pipestatus[1]"):
            for cmd in ('npm test | tail; printf "exit %%d\\n" %s', 'npm test | tail; printf "exit %%d\\n" "%s"'):
                self.nothing(cmd % mark)
            self.assertEqual(self.both('npm test | tail; printf "exit %%s\\n" "%s"' % mark), ("pass", "fail"))

    def test_green_code_with_a_count_of_failures(self):
        """R3: a tool that evf_sum does not know says it failed."""
        for cmd, last in (("npx playwright test; echo exit $?", "exit 0"), ("npm test | tail; echo exit ${PIPESTATUS[0]}", "exit 0")):
            for line in ("  1 failed\n    [chromium] > a.spec.ts:3:1 > adds\n  2 passed (3.1s)", "--- FAIL: TestX (0.00s)", "    --- FAIL: TestX/a", "1 passed, 1 failed",
                         "a.test.ts (3 tests | 1 failed)", "2 tests failed", "1 of 5 specs failed", "10 failing", "1,000 failed", "Failures: 2, Errors: 0", "pass 3 fail 1", "failed: 3",
                         "3 Failed Tests", "2 pass 1 fail 0 skip"):
                self.assertIsNone(self.say(cmd, line + "\n" + last), line)
            for line in ("10 passed, 0 failed", "pass: 3, fail: 0", "Tests run: 3, Failures: 0", "failed: 0", "Failures: 0, Errors: 0", "retry 3 failovers", "10.0 failed"):
                self.assertEqual(self.say(cmd, line + "\n" + last), "pass", line)
            self.assertEqual(self.say(cmd, "1 failed\n" + last.replace("0", "1")), "fail")

    def test_unknown_name_glued_to_other_text(self):
        """R2: the test ends without a newline and prints the line of a 0 itself."""
        for mark in ("${PIPESTATUS[0]}", "${pipestatus[1]}", "$pipestatus[1]"):
            for end in ("fooexit", "fooexit [1]", "foo exit"):
                self.assertIsNone(self.say('npm test | tail; echo "exit %s"' % mark, "exit 0\n" + end), end)
            self.assertIsNone(self.say("npm test | tail; echo a %s b" % mark, "a 0 b\nfooa b"), mark)   # unquoted: the empty word is dropped

    def test_echo_that_the_shell_rewrites(self):
        """R2: an unquoted pattern, `~` or leading `=` is not printed as it stands, or ends the line."""
        for args in ("*** exit $? ***", "exit $? [npm]", "== exit $? ==", "exit $? a?", "{a,b} exit $?", "~ exit $?", "=x exit $?", "x*\"y\" exit $?"):
            self.nothing("npm test; echo " + args, line=args.replace('"', "").replace("$?", "%d"))
        for args in ('"*** exit $? ***"', "'==' exit $? '=='", "\\* exit $?", '"{a} ~ [b] ? exit $?"', "a=b exit $?", "exit=$?"):
            line = args.replace('"', "").replace("'", "").replace("\\", "").replace("$?", "%d")
            self.assertEqual(self.both("npm test; echo " + args, line), ("pass", "fail"), args)

    def test_gradle_task_that_may_run_no_test(self):
        """R3: as for its build line, a task name that is not known to run tests gives no pass."""
        for cmd in ("./gradlew checkstyleTest; echo exit $?", "./gradlew pmdTest | tail; echo exit ${PIPESTATUS[0]}", "npm test; echo a $?; ./gradlew apiTest; echo exit $?"):
            self.assertIsNone(self.say(cmd, "a 0\nBUILD SUCCESSFUL in 1s\nexit 0"), cmd)
            self.assertEqual(self.say(cmd, "a 0\nexit 1"), "fail", cmd)
        self.assertEqual(self.say("./gradlew test | tail; echo exit ${PIPESTATUS[0]}", "BUILD SUCCESSFUL in 1s\nexit 0"), "pass")

    def test_echo_into_another_file_or_descriptor(self):
        """R2: an older line of a log stands for the code."""
        self.nothing("npm test; echo exit $? >&3; cat old", "npm test; echo exit $? 2>&3", "npm test; echo exit $? < gone", "npm test; echo exit $? >&$FD", "npm test; echo exit $? | cat old",
                     "npm test; echo exit $? | tail -1 old", "npm test; echo exit $? | tail -n 1 old", "npm test; echo exit $? | tail -n0", "npm test; echo exit $? | tail -n +2",
                     "npm test; echo exit $? | tail -c 2", "npm test; echo exit $? | tail -r", "npm test; echo exit $? | tail $N", "npm test; echo exit $? | cat - old",
                     "{ npm test; echo exit $?; } | tail -2 old", "{ npm test; echo exit $?; } >&3", "{ npm test; echo exit $?; } | tee --bad", "npm test; echo exit $? | (cat)")
        for cmd in ("npm test; echo exit $? 2>&1", "npm test; echo exit $? 1>&2", "npm test; echo exit $? | tee old", 'npm test; echo exit $? | tee -a "$LOG" | tail -n 1', "npm test; echo exit $? | tail",
                    "{ npm test; echo exit $?; } | tail --lines=5", "{ npm test; echo exit $?; } | tail -n5"):
            self.assertEqual(self.both(cmd), ("pass", "fail"), cmd)

    def test_red_of_a_filter_that_cannot_open_its_file(self):
        """R2: under pipefail the 1 is that of `tee nodir/log`, and the tests are green."""
        for f in ("tee nodir/log", "tee -a o.log | tail -3", "tail -3 > nodir/x", "tail -5 gone", "cat gone", "tail --bad", "tail -3 2> nodir/x"):
            self.assertEqual(self.both("set -o pipefail; npm test 2>&1 | %s; echo exit $?" % f), ("pass", "red"), f)
            self.assertEqual(self.both("npm test 2>&1 | %s; echo exit ${PIPESTATUS[0]}" % f), ("pass", "fail"), f)   # the run's own code
        self.assertEqual(self.both("set -o pipefail; npm test | cat | tail -3 2>&1; echo exit $?"), ("pass", "fail"))

    def test_last_run_without_an_echo(self):
        """R1: a run that ends the line has no printed code; the others still count."""
        for cmd in ('npm test > o.log; echo "unit $?"; npx jest', 'npm test > o.log; echo "unit $?"; npx jest | tail', 'npm test > o.log; echo "unit $?"; (npx jest)'):
            self.assertEqual(self.say(cmd, "unit 1"), "fail", cmd)
            self.assertIsNone(self.say(cmd, "unit 0"), cmd)

    def test_shadowed_name(self):
        """R2: a function or an alias stands for the test tool or for echo."""
        self.nothing('npm(){ command npm "$@" | tail; }; npm test; echo exit $?', "npm () { npx jest; }\nnpm test; echo exit $?", "echo() { printf x; }; npm test; echo exit $?",
                     "alias npm=true\nnpm test; echo exit $?")
        self.assertEqual(self.both("log() { date; }; npm test; echo exit $?"), ("pass", "fail"))

    def test_gate_code(self):
        """R3: the contract of a gate is its exit code, whatever its output says."""
        def gate(cmd, text, part=False):
            runs = code.evf_shell.gate_runs(code.evf_shell.segments(cmd), self.d, lambda words, reds, cwd: words == ["npm", "test"])[0]
            return code.gate(cmd, text, part, runs[0]["spot"])
        cmd = 'npm test > o.log; echo "exit $?"; cat o.log'
        for bad in ("3 failed", "--- FAIL: TestA", "FAILED tests/a.py", "Tests:  1 failed, 1 total", "no tests ran in 0.01s"):
            self.assertEqual(gate(cmd, "exit 0\n%s\n" % bad), "pass", bad)
            self.assertIsNone(self.say(cmd, "exit 0\n%s\n" % bad), bad)
        for n, want in ((1, "fail"), (127, "fail"), (143, "fail"), (141, None)):
            self.assertEqual(gate(cmd, "exit %d\n" % n), want, n)
        for cmd2, text, part in ((cmd, "exit 0\nexit 0", False), (cmd, "exit 0", True), (cmd, "", False), ("npm test; ls; echo exit $?", "exit 0", False),
                                 ("npm() { ls; }; npm test; echo exit $?", "exit 0", False), ("alias npm=ls; npm test; echo exit $?", "exit 0", False)):
            self.assertIsNone(gate(cmd2, text, part), cmd2)
        self.assertIsNone(gate("npm i && npm test; echo exit $?", "exit 1"))   # perhaps the code of `npm i`
        self.assertEqual(gate("npm i && npm test; echo exit $?", "exit 0"), "pass")
        for bad in ((None, "", False, {}), ("npm test", None, False, {"i": 0}), ("npm test", "", False, None)):
            self.assertIsNone(code.gate(*bad))

    def test_never_raises(self):
        run = code.evf_shell.find("npm test; echo $?", self.d)
        for args in ((None, "", False, run), ("npm test", None, False, run), ("npm test", "", False, {}), ("npm test", "0", False, run), ("npm test; echo $?", "0", False, None)):
            self.assertIsNone(code.verdict(*args))

    def test_linear_time(self):
        # ⚠A ratio, not a time limit: a quadratic step takes 16 times longer for 4 times the text.
        def cost(cmd, text):
            run, best = code.evf_shell.find(cmd, self.d), 9e9
            for _ in range(2):
                t = time.process_time()
                code.verdict(cmd, text, False, run)
                best = min(best, time.process_time() - t)
            return best
        tick = 1 / 64 if os.name == "nt" else 0
        cmd = "npm test; echo exit $?"
        for make in (lambda n: (cmd, "exit 1 " * (n // 7)), lambda n: (cmd, "exit 1\n" * (n // 7)), lambda n: (cmd, "x" * n + "\nexit 0"), lambda n: (cmd, " " * n + "\nexit 0"),
                     lambda n: (cmd, "\x1b[" * (n // 2) + "\nexit 0"), lambda n: (cmd, "FAIL" * (n // 4) + "\rexit 0\nexit 0"), lambda n: (cmd, "a 1\r" * (n // 4) + "\nexit 0"),
                     lambda n: ("npm test; echo " + "a" * n + "$?", "a" * n + "0"), lambda n: ("npm test; echo " + "a " * (n // 2) + "$?", "a\n" * (n // 2)),
                     lambda n: ("npm test; echo " + "$?" * (n // 2), "0"), lambda n: ("{ npm test; echo exit $?; " + "ls; " * (n // 4) + "}", "exit 0"),
                     lambda n: (cmd + "; ls" * (n // 4), "exit 0"), lambda n: ("npm test; echo " + "-e " * (n // 3) + "$?", "0"),
                     lambda n: ("npm test | grep '-%s\n'; echo exit ${PIPESTATUS[0]}" % ("m" * n), "exit 1"), lambda n: (cmd + " # " + "a" * n, "exit 0"),
                     lambda n: (cmd + "; f" + " " * n + "x", "exit 0"), lambda n: (cmd, "1 " + "a " * (n // 2) + "\n" + "1 a fai" * (n // 7) + "\nexit 0"),
                     lambda n: (cmd, "fail" + " " * n + "fail " * (n // 5) + "\nexit 0"), lambda n: ("npm test | tail; echo exit ${PIPESTATUS[0]}", "a " * n + "\nexit 0")):
            for _ in range(4):   # measured again before it fails: a busy machine can slow one side only
                big, bound = cost(*make(80000)), max(0.02, 9 * (cost(*make(20000)) + tick))
                if big < bound:
                    break
            self.assertLess(big, bound, [x[:30] for x in make(100)])


if __name__ == "__main__":
    unittest.main()
