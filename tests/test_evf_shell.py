"""hooks/evf_shell.py: which run a shell line holds and whose exit code it is · scripts/ev_replay.py on fixture transcripts."""
import contextlib
import importlib.util
import io
import json
import os
import shutil
import tempfile
import time
import tracemalloc
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _load(name, rel):
    spec = importlib.util.spec_from_file_location(name, os.path.join(ROOT, rel))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


sh = _load("evf_shell_t", "hooks/evf_shell.py")
replay = _load("ev_replay_t", "scripts/ev_replay.py")
NOW = 1767312000   # 2026-01-02T00:00:00Z


class Base(unittest.TestCase):
    def setUp(self):
        self.d = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.d, True)
        os.mkdir(os.path.join(self.d, "sub"))
        self.u = self.d.replace(os.sep, "/")   # as typed in a command: `\\` is an escape there

    def find(self, cmd):
        return sh.find(cmd, self.d)

    def flags(self, cmd):
        """"SF": S = owns the code on success, F = on failure."""
        r = self.find(cmd)
        self.assertIsNotNone(r, cmd)
        return ("S" if r["own_ok"] else "") + ("F" if r["own_fail"] else "")


class Kinds(Base):
    def test_named_shapes(self):
        sub, other = os.path.join(self.d, "sub"), os.path.join(self.d, "other")
        usub, uother = self.u + "/sub", self.u + "/other"
        for cmd, kind, where in (
                ("npm run test:unit", "test", self.d), ("npx vitest", "test", self.d), ("./mvnw test", "test", self.d),
                ("./gradlew -q test", "test", self.d), ("git status && npm test", "test", self.d),
                ("ls; npm run build | tail -5", "build", self.d), ("CI=1 FOO='a b' npm test", "test", self.d),
                ("env -u X CI=1 timeout -k 5 60 npm test", "test", self.d), ("time npx -y vitest run a.test.ts", "test", self.d),
                ("JAVA_HOME=$(/usr/libexec/java_home -v 17) ./gradlew :app:testDebugUnitTest", "test", self.d),
                ("cd sub && npm test", "test", sub), ("(cd sub; npm test) 2>&1 | tail", "test", sub),
                ("cd sub\n./gradlew check", "check", sub), ("(cd sub); npm test", "test", self.d),
                ("cd sub | cat; npm test", "test", self.d), ("R=%s; cd \"$R\" && npm test" % usub, "test", sub),
                ("cd %s && cd .. && npm run lint" % usub, "lint", self.d), ("cd $PWD/sub && pytest", "test", sub),
                ("npm --prefix sub test", "test", sub), ("mvn -f other/pom.xml verify", "check", other),
                ("gradle -p sub build", "build", sub), ("go -C sub test ./...", "test", sub),
                ("cargo test --manifest-path=other/Cargo.toml", "test", other),
                ("if npm test; then echo ok; fi", "test", self.d), ("for i in 1 2; do npx jest; done", "test", self.d),
                ("cat > x <<'EOF'\nit's npm run build\nEOF\nnpm test", "test", self.d), ("npm \\\n  test", "test", self.d),
                ("npm run lint && npm run build && npm test", "test", self.d), ("npm test # it's the unit run", "test", self.d),
                ("cd sub && npm run build; cd %s && npm test" % uother, "test", other)):
            r = self.find(cmd)
            self.assertIsNotNone(r, cmd)
            self.assertEqual((r["kind"], r["dir"]), (kind, where), cmd)

    def test_kind_table(self):
        table = {
            "test": "npm t@ npm test|npm run test|yarn test|pnpm -r test|pnpm --filter web test|yarn workspace web test|bun test"
                    "|yarn vitest run|pnpm exec vitest run|npm exec -- vitest run|npm run test:ci|npm test -- --watch=false"
                    "|npx jest -t name|npx playwright test|npx vitest@2 run|node_modules/.bin/vitest run|node --import tsx --test a.js"
                    "|node ./node_modules/vitest/vitest.mjs run|pytest -q|.venv/bin/pytest|python3 -m pytest -x|python3.12 -m unittest a"
                    "|python -W error -m unittest|uv run pytest|uv run --with x python -m pytest|uv run -m pytest|poetry run pytest"
                    "|coverage run -m pytest|python manage.py test|go test ./...|cargo test|cargo +nightly nextest run|bash ./gradlew test"
                    "|gradle clean test --tests X|./gradlew :a:b:test -x lint|gradle integrationTest|mvn -q -pl core test -Dtest=A"
                    "|exec npm test|nohup npm test|command npm test",
            "check": "./gradlew check|mvn verify|./mvnw -B clean verify|npm run check|npm run check:types",
            "build": "npm run build|npm build|yarn build:prod|gradle build|gradle build -x test|cargo build --release",
            "lint": "npm run lint|pnpm lint|npm run lint:fix"}
        for kind, line in table.items():
            for cmd in line.replace("npm t@ ", "").split("|"):
                self.assertEqual(sh.kind_of(cmd.split()), kind, cmd)
                self.assertTrue(sh.HINT.search(cmd), cmd)
                self.assertEqual((self.find(cmd) or {}).get("kind"), kind, cmd)

    def test_runner_names(self):
        """R1: one entry per test run: the tool its command names, None for a script."""
        table = {
            "pytest": "pytest -q|py.test|.venv/bin/pytest|python -m pytest|python3 -m py.test|uv run pytest|uv run -m pytest|poetry run pytest"
                      "|coverage run -m pytest|python -m coverage run -m pytest|timeout 60 pytest -x",
            "unittest": "python3.12 -m unittest a|python -W error -m unittest|python manage.py test|coverage run -m unittest",
            "jest": "npx jest -t name|yarn jest|node node_modules/jest/bin/jest.js", "mocha": "npx mocha|pnpm exec mocha",
            "vitest": "npx vitest@2 run|npm exec -- vitest run|pnpm dlx vitest run|yarn vitest run|node ./node_modules/vitest/vitest.mjs run",
            "playwright": "npx playwright test|pnpm exec playwright test", "node": "node --import tsx --test a.js|tsx --test a.ts",
            "go": "go test ./...|go -C sub test ./...", "cargo": "cargo test|cargo +nightly nextest run",
            "gradle": "./gradlew test|bash ./gradlew :a:test|gradle integrationTest", "maven": "mvn -q test|./mvnw test",
            None: "npm test|npm run test:unit|yarn test|yarn test:unit|pnpm -r test|yarn workspace web test|bun test"}
        self.assertEqual(set(table) - {None}, set(sh.sys.modules["evf_cmd"].RUNNERS))
        for word, line in table.items():
            for cmd in line.split("|"):
                self.assertEqual(self.find(cmd)["names"], [word], cmd)
        for cmd, want in (
                ("pytest a | tail; npx jest | tail", ["pytest", "jest"]), ("pytest a && pytest b", ["pytest", "pytest"]), ("npm test; npx jest", [None, "jest"]),
                ("npm test || npx vitest", [None, "vitest"]), ("npm run build; pytest", ["pytest"]), ("cd sub && go test ./... 2>&1 | tail", ["go"]),
                ("npx jest & pytest", ["jest", "pytest"]), ("cd sub\nnpm test\npytest", [None, "pytest"]),
                ("cat > x <<'EOF'\nnpx jest\nEOF\npytest", ["pytest"]),
                ("for i in 1 2; do npm test; done", [None, None]), ("for i in 1 2; do pytest; done", ["pytest", "pytest"])):
            self.assertEqual(self.find(cmd)["names"], want, cmd)
        for cmd in ("./gradlew build", "./gradlew check", "mvn verify", "cargo build", "npm run lint"):   # not a test run
            self.assertEqual(self.find(cmd)["names"], [None], cmd)

    def test_cut(self):
        """R2: whether the output of the run went into a pipe or a file, so that the call may show a part of it."""
        for cmd, want in (
                ("npm test", False), ("npm test 2>&1", False), ("npm test < in.txt", False), ("yes | npm test", False), ("npm test; tail -5 o.log", False),
                ("ls | wc -l; npm test", False), ("npm run build > o.log; npm test", False), ("npm run build | tail; npm test", False),
                ("npm test || echo x | cat", False), ("npm test | tail -5", True), ("npm test 2>&1 | grep Tests", True), ("npm test |& head", True),
                ("npm test | tee o.log | tail -3", True), ("npm test > o.log 2>&1; tail o.log", True), ("npm test 2>/dev/null", True), ("npm test &> o.log", True),
                ("npm test >& o.log", True), ("(cd sub; npm test) 2>&1 | tail", True), ("{ npm test; } > o.log", True), ("( (cd sub; npm test); ls ) | tail", True),
                ("if npm test | tail; then ls; fi", True), ("exec > o.log; npm test", True), ("(exec > o.log); npm test", False),
                ("npm test; npm run test:unit | tail", True), ("npx jest | tail", True)):
            self.assertIs(self.find(cmd)["cut"], want, cmd)

    def test_red_cut(self):
        """R4: whether a code other than 0 can be that of a run whose output was cut."""
        a, b, p = "pytest a | tail", "pytest b | tail", "set -o pipefail; "
        for cmd, want in (
                (p + a, True), (p + a + "; " + b, True), (p + a + "\n" + b + "\n", True), (p + a + ";", True), (p + a + " && git commit", True),
                (p + "make || " + a, True), (p + a + " || exit 1", True), (p + "(" + a + ")", True), (p + "ls; { ls; " + a + "; }", True),
                (p + "for d in x; do " + a + "; ls; done", True), (p + "if " + a + "; then ls; fi", True), (p + a + "; exit $?", True),
                (p + a + "; rc=$?; echo $rc; exit $rc", True), (p + a + "; [ $? = 0 ] || exit 1", True), ("set -eo pipefail; " + a + "; ls", True),
                (p + a + " & wait $!; " + b, True), ("(" + p + a + ")", True), ("pytest a > o.log", True), ("setopt pipefail; " + a, True),
                # another command ends the line, tail's own code, or nothing was cut
                (p + a + "; git commit", False), (p + a + "\ngit commit", False), (p + a + "; cd .", False), (p + "(" + a + "); git commit", False),
                (p + "if ls; then " + a + "; fi; git commit", False), (a, False), (a + "; " + b, False), (a + " || exit 1", False),
                ("pytest a > o.log; tail o.log", False), ("(pytest a) | tail", False), ("(" + p + "pytest a) | tail", False), ("(" + p + "ls); " + a, False),
                (p + "pytest a && git commit", False), ("pytest a", False), ("pytest a; pytest b", False), (p + "pytest a; npm run lint | tail", False),
                (p + a + "; pytest b", False)):
            self.assertIs(self.find(cmd)["red_cut"], want, cmd)

    def test_part(self):
        """Whether the last lines of the run can be missing: `tail`, `tee` and `cat` keep them, any other reader or a file may not."""
        for cmd, want in (
                ("go test ./...", False), ("go test ./... 2>&1", False), ("go test ./... 2>&1 | tail -5", False), ("go test ./... | tee o.log | tail -3", False),
                ("go test ./... | cat", False), ("(cd sub; go test ./...) | tail", False), ("go test ./... | tail -3; ls | head", False), ("yes | go test ./...", False),
                ("go test ./... | head", True), ("go test ./... | grep ok", True), ("go test ./... | tail -9 | head -2", True), ("go test ./... | (head -2)", True),
                ("go test ./... | tee o.log > /dev/null", True), ("go test ./... > o.log; tail o.log", True), ("exec > o.log; go test ./...", True),
                ("(cd sub; go test ./...) | head", True), ("{ go test ./a; go test ./b; } | tail -2", True), ("go test ./a | tail -1; go test ./b | head -1", True)):
            self.assertIs(self.find(cmd)["part"], want, cmd)

    def test_spots(self):
        """What evf_code needs to know of each run: (index in segments, pipefail, tool, clean, red)."""
        for cmd, want in (
                ("npm test; echo $?", [(0, False, None, True, True)]), ("cd sub && npx jest | tail", [(2, False, "jest", True, True)]),
                ("set -o pipefail; pytest | tail", [(2, True, "pytest", True, True)]), ("set -o PIPE_FAIL; pytest | tail", [(2, False, "pytest", True, True)]),
                ("(set -o pipefail; pytest); pytest b", [(3, True, "pytest", True, True), (6, False, "pytest", True, True)]),
                ("ls && pytest", [(2, False, "pytest", True, False)]), ("timeout 9 pytest", [(0, False, "pytest", True, False)]), ("pytest > $X", [(0, False, "pytest", True, False)]),
                ("(pytest) > $X", [(1, False, "pytest", True, False)]), ("pytest > gone/x; ls", [(0, False, "pytest", False, False)]),
                ("! pytest", [(0, False, "pytest", False, True)]), ("ls || pytest", [(2, False, "pytest", False, True)]), ("set -e; pytest", [(2, False, "pytest", False, True)]),
                ("pytest & pytest b", [(0, False, "pytest", False, True), (2, False, "pytest", True, True)]), ("pytest a; cd sub; pytest b", [(0, False, "pytest", True, True), (4, False, "pytest", True, False)]),
                ("for i in 1; do pytest; done", [(4, False, "pytest", False, True)]), ("npm run lint; npm test", [(2, False, None, True, True)])):
            got = [(s["i"], s["pipefail"], s["by"], s["clean"], s["red"]) for s in self.find(cmd)["spots"]]
            self.assertEqual(got, want, cmd)
            self.assertTrue(all(sh.segments(cmd)[s[0]][0] == "cmd" for s in got), cmd)

    def test_spots_joined_and_tests(self):
        """What may not have started, and what may run no test."""
        for cmd, joined, tests in (("npm test | tail", False, True), ("ls | grep x && npm test | tail", True, True), ("cd sub && npm test", False, True), ("ls && (npm test)", True, True),
                                   ("ls && x; npm test", False, True), ("./gradlew test", False, True), ("./gradlew checkstyleTest", False, False)):
            s, = self.find(cmd)["spots"]
            self.assertEqual((s["joined"], s["tests"]), (joined, tests), cmd)

    def test_find_unchanged_by_gate_mode(self):
        """R3: gate_runs reads the line as find does, and find knows nothing of it."""
        self.assertEqual(self.find("npm i && npm test > o.log 2>&1; echo $?"), {
            "kind": "test", "dir": self.d, "own_ok": False, "own_fail": False, "red_cut": False, "started": None, "alone": False, "limited": False, "runs": 1,
            "names": [None], "cut": True, "part": True, "pick": False, "sure": False, "gradle": None,
            "spots": [{"i": 2, "pipefail": False, "by": None, "clean": True, "red": False, "joined": True, "tests": True}]})
        one = lambda words, reds, cwd: ("K",) if words[-2:] == ["npm", "test"] and cwd else ()
        for cmd, pipe in (("npm test", False), ("git status; npm test", False), ("npm i && npm test && ls", False), ("npm test; echo $?", False), ("(cd sub; npm test) || ls", False),
                          ("npm test | tail", True), ("set -o pipefail; npm test | tail", True), ("(npm test; ls) | tail", True), ("yes | npm test", True), ("yes | { ls; npm test; }", True),
                          ("{ npm test; } < in", True), ("ls | tail; npm test", False), ("npm test; ls | tail", False), ("if npm test; then ls; fi", False)):
            found = self.find(cmd)
            runs, others = sh.gate_runs(sh.segments(cmd), self.d, one)
            self.assertEqual(len(runs), 1, cmd)
            r = runs[0]
            self.assertEqual((r["keys"], r["pipe"], others == 1), (("K",), pipe, found["alone"]), cmd)
            self.assertEqual((r["dir"], r["own_ok"], r["own_fail"], [r["spot"]]), (found["dir"], found["own_ok"], found["own_fail"], found["spots"]), cmd)
            self.assertEqual(self.find(cmd), found, cmd)
        self.assertEqual(sh.gate_runs(sh.segments("timeout 60 npm test"), self.d, one)[0][0]["own_fail"], True)   # the gate names it itself
        self.assertEqual(sh.gate_runs(sh.segments("npm test; npm run lint"), None, one)[0], [])   # an unknown folder

    def test_loose_words(self):
        """A word with an unquoted pattern is marked and equal to its plain text."""
        for w, want in (("a*", True), ("a?", True), ("[x", True), ("{a,b}", True), ("a~", True), ("==", True), ("'a'*", True), ("$X*", True), ("a=b", False), ("'a*'", False), ('"?"', False),
                        ("\\*", False), ("'='=", False), ("$?", False), ("$pipestatus[1]", False), ("$pipestatus[1]*", True), ("$X[1]", True), ("'*'b", False)):
            word = sh.segments("echo %s" % w)[0][1][1]
            self.assertIs(isinstance(word, sh.Loose), want, w)
            self.assertEqual(hash(word), hash(str(word)))
        self.assertEqual([isinstance(x, sh.Loose) for x in sh.segments("a b* c >d* e")[0][1]], [False, True, False, False])

    def test_exit_code_words(self):
        for w, want in (("$?", "\0(?)"), ("${?}", "\0(?)"), ('"a $? b"', "a \0(?) b"), ("${PIPESTATUS[0]}", "\0(0)"), ("${pipestatus[1]}", "\0(1)"), ("$pipestatus[1]", "\0{pipestatus}[1]"),
                        ("${PIPESTATUS[1]}", "\0()"), ("${pipestatus[0]}", "\0()"), ("${?:-0}", "\0()"), ("$#", "\0()"), ("'$?'", "$?"), ("\\$?", "$?")):
            self.assertEqual(sh.segments("echo " + w), [("cmd", ["echo", want], [], False)], w)
        self.assertEqual(self.flags("R=$? && npm test"), self.flags("R=$(x) && npm test"))   # an assignment from it can still fail

    def test_pick(self):
        """`go test` with a test filter, for each run of the call."""
        for cmd in ("go test -run X ./...", "go test ./... -run=X", "go test --run X", "go test --run=X", "go test -test.run X", "go test -test.run=X ./a", "go test -skip X",
                    "go test --skip=X ./...", "go test -test.skip=X", "go test -v -run 'TestA|TestB' ./... 2>&1 | tail -5", "CI=1 timeout 60 go -C sub test -run X", "go test -run=\"$T\" ./...",
                    "go test ./... && go test -run X ./a", "go test -run X ./a; go test ./...", "pytest && go test -run X ./a", "for t in A B; do go test -run $t; done"):
            self.assertIs(self.find(cmd)["pick"], True, cmd)
        for cmd in ("go test ./...", "go test -v -count=1 -race ./...", "go test -runtime ./...", "go test ./run", "npm test -- -run X", "cargo test -- --skip X", "npx vitest --run",
                    "go run ./x -run X; go test ./...", "npx vitest run"):
            self.assertIs(self.find(cmd)["pick"], False, cmd)

    def test_already_recognised(self):
        # What ev_hook recorded before this reader existed.
        for cmd, kind in {
                "./gradlew test": "test", "gradle build --info": "build", "./gradlew check": "check", "mvn test": "test",
                'FOO="a b" ./gradlew test': "test", "mvn verify -q": "check", "npm run build": "build", "pnpm lint": "lint",
                "yarn run test": "test", "pytest -q tests": "test",
                "python -m pytest": "test", "/usr/bin/python3 -m pytest a": "test",
                "go test ./...": "test", "cargo build --release": "build", "cd sub && npm test": "test",
                "npm test 2>&1": "test"}.items():
            r = self.find(cmd)
            self.assertEqual((r["kind"], r["own_ok"], r["own_fail"], r["started"], r["alone"]), (kind, True, True, True, True), cmd)

    def test_one_shot_watch_flags(self):
        """B6 (R3): `--watchAll=false` runs once and ends."""
        for cmd in ("CI=true npm test -- --watchAll=false", "npx vitest --watch=false", "npx jest --watchAll=false a | tail"):
            self.assertEqual((self.find(cmd) or {}).get("kind"), "test", cmd)

    def test_text_is_not_a_run(self):
        for cmd in (
                "grep -rn 'npm test' .", "echo npm test", 'echo "a; npm test"', "echo 'x\nnpm test\n'", 'git commit -m "npm test"',
                "git commit -m \"$(cat <<'EOF'\nfix (it's\nnpm test\nEOF\n)\"", "cat > a.sh <<'EOF'\nnpm test\nEOF",
                "cat <<-X\n\tnpm test\n\tX\n",
                "bash <<EOF\nnpm test\nEOF", "X=$(npm test)", "echo `npm test`", "bash -c 'npm test'", "sh -c \"cd a && npm test\"",
                "ssh host npm test", "ssh host 'npm test'", "docker run x npm test", "# npm test", "ls # ; npm test",
                "ls\n# npm test\n",
                "diff <(npm test) b", "command -v npm test", "which npm; man npm test", "xargs npm test", "f() { npm test; }",
                "A=(npm test)", "[[ $x == a && npm test ]]", "echo a\\; npm test", "echo \\\n npm test", "cat npm test",
                "((npm test))",
                "echo ${X:-; npm test}", "echo $'a\\'; npm test'", "cat <<< 'npm test'", "case $x in npm) npm test;; esac"):
            self.assertIsNone(self.find(cmd), cmd)

    def test_not_a_run(self):
        for cmd in (
                "npm test -- --watch", "npm test -- --watchAll", "npx vitest --watch=true", "npm run test:watch", "npm run test:ui", "npm run build:dev", "npm run test:setup",
                "npm install",
                "npx vitest watch", "npx vitest --ui", "npx vitest list", "npx vitest -w", "npx jest --listTests",
                "npx jest --help", "npx tsc --noEmit",
                "npx eslint .", "npx playwright install", "pytest --collect-only", "pytest --version", "go test -c ./x", "go build",
                "go test -list .", "cargo test --no-run", "cargo run", "./gradlew test --dry-run", "./gradlew test -t",
                "gradle test --continuous",
                "./gradlew assemble -x test", "gradle check -x test", "gradle testClasses", "gradle cleanTest",
                "gradle help --task test",
                "mvn package", "mvn verify -DskipTests", "mvn test -Dmaven.test.skip=true", "python a.py test", "node a.js --test",
                "npm test & sleep 5", "(npm test > log; echo x) &", "nohup npm test > log 2>&1 &"):
            self.assertIsNone(self.find(cmd), cmd)

    def test_unknown_folder(self):
        for cmd in ("cd $NOWHERE && npm test", 'cd "$(git rev-parse --show-toplevel)" && npm test', "cd - && npm test",
                    "cd gone; npm test", "ls | cd sub; npm test", "ls | { cd sub; }; npm test", "ls x && cd sub; npm test",
                    "for d in a b; do cd $d; npm test; done",
                    "if a; then cd sub; fi; npm test", "D=sub; for D in a; do :; done; cd $D && npm test"):
            self.assertIsNone(self.find(cmd), cmd)
        self.assertIsNone(sh.find("npm test", None))
        self.assertIsNone(sh.find("npm test", "relative"))
        self.assertEqual(sh.find("cd %s && npm test" % self.u, None)["dir"], self.d)
        self.assertEqual(self.find("cd $NOWHERE; cd %s; npm test" % self.u)["dir"], self.d)


class ExitCode(Base):
    def test_exit_code_owner(self):
        for cmd, want in (
                # success: only `&&` after the run
                ("npm test", "SF"), ("npm test 2>&1", "SF"), ("npm test;", "SF"), ("npm test\n", "SF"), ("npm test && ls", "S"),
                ("git pull && npm test", "S"), ("ls; npm test", "SF"), ("{ npm test; }", "SF"), ("(cd sub && npm test)", "SF"),
                ("npm test; echo", ""), ("npm test\nls", ""), ("npm test | tail", ""), ("npm test |& tail", ""),
                ("npm test || true", ""),
                ("(npm test) | tail", ""), ("npm test && ls; true", ""), ("npm test && ls || true", ""), ("ls || npm test", ""),
                ("ls || (cd sub; npm test)", ""), ("! npm test", ""), ("! ls | npm test", ""), ("! (ls) | npm test", ""),
                ("if npm test; then ls; fi", ""), ("if a; then npm test; fi", ""),
                ("while a; do npm test; done", ""), ("for i in 1 2; do npm test; done", ""), ("sleep 9 & npm test", "SF"),
                # pipefail of the shell that owns the pipe
                ("set -o pipefail; npm test | tail", "S"), ("set -euo pipefail; npm test 2>&1 | tail -5", "S"),
                ("set -o pipefail; npm test | tail; ls", ""), ("(set -o pipefail; npm test) | tail", ""),
                ("(set -o pipefail); npm test | tail", ""), ("set -o pipefail; set +o pipefail; npm test | tail", ""),
                ("set -e -o pipefail; npm test | tail", "S"), ("set -o errexit -o pipefail; npm test | tail", "S"),
                # bash takes the name from an `o` anywhere in the word; there zsh ends the line with an error
                ("set -oe pipefail; npm test | tail", "S"), ("set -oeu pipefail; npm test | tail", "S"), ("set -ou pipefail; npm test | tail", "S"),
                ("set -ou pipefail; cat gone | npm test", "S"), ("set -oxtrace pipefail; npm test | tail", ""),   # zsh: `-o xtrace`, then $1
                ("set -ouo pipefail errexit; cat gone | npm test", "S"), ("set -ouo pipefail errexit; npm test | tail", ""),   # two names: not read
                # another spelling is a name in one of the two shells only
                ("set -o PIPE_FAIL; npm test | tail", ""), ("setopt PIPE_FAIL; npm test | tail", "S"), ("set -o PIPE_FAIL; yes | npm test", "S"),
                ("set -o pipefail; setopt no_pipe_fail; npm test | tail", ""), ("set -o pipefail; setopt nopipefail; npm test | tail", ""),
                ("set -o pipefail; set -o nopipefail; npm test | tail", ""), ("set -o pipefail; set -o nopipefail; yes | npm test", "S"),
                ("set pipefail; npm test | tail", ""), ("set -e pipefail; npm test | tail", ""), ("set -- pipefail; npm test | tail", ""),
                ("set -- -o pipefail; npm test | tail", ""), ("set -o errexit pipefail; npm test | tail", ""),   # only $1
                ("set pipefail && npm test | tail", ""), ("setopt pipefail; npm test | tail", "S"),
                ("a && set -o pipefail; npm test | tail", ""), ("cd sub && set -o pipefail && npm test | tail", "S"),
                # failure: the last command, and nothing before it can fail or end the shell
                ("cd sub && npm test", "SF"), ("cd gone && npm test", "S"), ("export A=1 && B=2 && npm test", "SF"),
                ("A=$(x) && npm test", "S"), ("set -e; npm test", "S"), ("set -e; set +e; npm test", "SF"),
                (". ./env.sh; npm test", "S"),
                ("a && (ls; npm test)", "S"), ("a && { cd sub; npm test; }", "S"), ("cd sub || exit 1; npm test", "SF"),
                ("cd gone || cd sub || exit 1; ls; cd %s; npm test" % self.u, ""), ("[ -d x ] || exit 0; npm test", ""),
                ("exit 0; npm test", ""), ("exit 4 || ls & npm test", ""), ("trap 'exit 0' EXIT; npm test", ""),
                ("exec npm test; npm test", ""),
                ("timeout 60 npm test", "S"), ("npm test > sub/log", "SF"), ("npm test > gone/log", ""),
                ("npm test > $X/log", "S"), ("npm test < gone", ""), ("{ npm test; } > gone/log", ""),
                ("(npm test) 2>&1", "SF"), ("exec > sub/log; npm test", "SF"),
                ("npm test > /dev/null 2>&1", "SF"), ("yes | npm test", "SF"), ("set -o pipefail; yes | npm test", "S"),
                # more than one run of the kind
                ("npm test; npm run test:e2e", "F"), ("npm test && npm run test:e2e", "S"), ("npm test & npm run test:e2e", "F"),
                ("npm test; npm run build", ""), ("npm run build; npm test", "SF"), ("npm test; cd sub && npm test", ""),
                ("cd $X && npm test; cd %s && npm test" % self.u, "")):
            self.assertEqual(self.flags(cmd), want, cmd)

    def test_started(self):
        for cmd, want in (
                ("npm test | tail", True), ("ls; npm test; ls", True), ("cd sub && npm test | tail", True),
                ("a && npm test | tail", None),
                ("a && (cd sub; npm test) | tail", None), ("a || npm test", False), ("if a; then npm test; fi", False),
                ("if npm test; then a; fi", True), ("a && exit 1; npm test", False), ("a || true; npm test", True),
                ("cd sub || exit 1; npm test", True), ("for i in 1 2; do npm test; done", True),
                ("while a; do npm test; done", False),
                ("trap 'rm x' EXIT; npm test", True), ("a || npm test; npm test", True), ("npm test > gone/log; ls", False),
                ("npm test > $X/log; ls", True)):
            self.assertIs(self.find(cmd)["started"], want, cmd)
        self.assertIsNone(self.find("cd sub || npm test"))   # the folder is there, so this never runs

    def test_alone(self):
        for cmd, want in (("cd sub && npm test", True), ("export A=1; npm test 2>&1", True), ("npm test | tail", False),
                          ("npm test; echo x", False), ("sleep 5; npm test", False), ("for i in 1 2; do npm test; done", False)):
            self.assertIs(self.find(cmd)["alone"], want, cmd)


    def test_runs_and_limited(self):
        """B1, B2 (R2): how many summaries a pass needs, and whether a run may have been cut off."""
        for cmd, runs, limited in (
                ("npm test | tail", 1, False), ("pytest a | tail; pytest b | tail", 2, False), ("npm test && npm run test:e2e | tail", 2, False),
                ("npm run lint; npm test | tail", 1, False), ("npm test || npx vitest", 1, False), ("a || npm test | tail", 0, False),
                ("if a; then npm test; else npm run test:unit; fi | tail", 0, False), ("npm test & npm run test:e2e | tail", 1, False),
                ("cd $X && npm test | tail; cd %s; npm test" % self.u, 2, False),      # an unknown folder, but it ran
                ("for i in 1 2; do npm test | tail; done", None, False), ("npm test; while a; do npm test; done", None, False),
                ("timeout 60 npm test | tail", 1, True), ("npm test; time gtimeout 9 npm run test:e2e", 2, True), ("timeout 9 npm run lint; npm test", 1, False)):
            r = self.find(cmd)
            self.assertEqual((r["runs"], r["limited"]), (runs, limited), cmd)


    def test_gradle_count(self):   # R3: every Gradle command of the line owes a build line
        for cmd, want in (
                ("./gradlew test | tail", (1, True)), ("./gradlew test > o.log; tail o.log", (1, True)), ("gradle connectedAndroidTest | tail", (1, True)),
                ("./gradlew assemble; ./gradlew test | tail -1", (2, False)), ("./gradlew :a:test; ./gradlew :b:test | tail", (2, True)),
                ("./gradlew test -m; ./gradlew test | tail", (2, False)), ("./gradlew assemble > /dev/null & ./gradlew test | tail", (2, False)),
                ("./gradlew --stop; ./gradlew --version; ./gradlew test | tail; gradle -v; gradle --status; gradle -h", (1, True)),
                ("for i in 1 2; do ./gradlew test | tail; done", (None, True)), ("f() { ./gradlew assemble; }; f; ./gradlew test | tail", (None, False)),
                ("sudo ./gradlew assemble; ./gradlew test | tail", (None, False)), ("env -C sub ./gradlew assemble; ./gradlew test | tail", (None, False)),
                ("bash -c './gradlew assemble'; ./gradlew test | tail", (None, False)), ("X=1 bash -c './gradlew assemble'; ./gradlew test | tail", (None, False)),
                ("time bash -c './gradlew assemble'; ./gradlew test | tail", (None, False)), ("chmod +x gradlew; bash ./gradlew test | tail", (1, True)),
                ("npm test; ./gradlew test | tail", None), ("npm test | tail", None), ("npm run build; ./gradlew test | tail", (1, True)),
                ("./gradlew build | tail", None)):
            self.assertEqual(self.find(cmd)["gradle"], want, cmd)
        for t in ("assembleAndroidTest", "assembleDebugAndroidTest", "installDebugAndroidTest", "bundleTest", "packageTest", "lintTest", "generateTest",
                  "testJar", "testFixturesJar", "testFixturesClasses", "testClasses"):
            self.assertIsNone(self.find("./gradlew %s" % t), t)
        for t in ("connectedAndroidTest", "testDebugUnitTest", "installationTest", "iosTests", "test"):
            self.assertEqual(self.find("./gradlew :a:%s" % t)["kind"], "test", t)


    def test_gradle_sure(self):   # R3: the build line may speak only for a task known to run tests
        for cmd, want in (
                ("./gradlew test", True), ("./gradlew :app:testDebugUnitTest -x lint", True), ("gradle connectedDebugAndroidTest", True), ("gradle jvmTest", True),
                ("./gradlew test checkstyleTest", True), ("./gradlew :a:integrationTest; ./gradlew :b:test", True), ("./gradlew checkstyleTest", False),
                ("./gradlew javaPreCompileDebugUnitTest", False), ("./gradlew apiTest", False), ("./gradlew test; ./gradlew pmdTest", False),
                ("./gradlew checkstyleTest test -x test", False), ("npm test", False), ("./gradlew test; npm test", False)):
            r = self.find(cmd)
            self.assertEqual((r["kind"], r["sure"]), ("test", want), cmd)
        self.assertIsNone(self.find("./gradlew run --args test | tail"))


class Shape(Base):
    def test_expansion_is_bounded(self):
        """A2 (R3): `A=$A$A` repeated doubled the text each time. ⚠A long value alone is fine."""
        for body in ("A=$A$A;" * 22, "A=${A}${A};" * 22):
            tracemalloc.start()
            self.assertEqual(self.find("if false; then A=xxxxxxxx;" + body + " fi; npm test")["kind"], "test")
            peak = tracemalloc.get_traced_memory()[1]
            tracemalloc.stop()
            self.assertLess(peak, 2 << 20)
        self.assertEqual(self.find("X='%s' npm test" % ("x" * 100000))["kind"], "test")
        self.assertEqual(self.find("X='%s'; Y=$X npm test" % ("x" * 5000))["kind"], "test")
        self.assertEqual(self.find("P=%s; cd $P; npm test" % self.u)["dir"], self.d)
        self.assertIsNone(self.find("P=%s; X=%s; echo $X; cd $P; npm test" % (self.u, "x" * (sh.MAX_EXPAND - 5))))   # past the budget: not known

    def test_not_understood(self):
        for cmd in ("npm test 'open", 'npm test "open', "npm test `open", "npm test $(open", "(npm test", "npm test)", "npm test; }", "fi; npm test",
                    "npm test >", "npm test && && ls", "npm test;; ls", "do npm test", "npm test ${open", "[[ npm test",
                    "npm test \0",
                    "(" * 100 + "npm test" + ")" * 100, "npm test;" * 40000):
            self.assertEqual(sh.segments(cmd), [], cmd[:40])
            self.assertIsNone(self.find(cmd), cmd[:40])
        for bad in (None, 5, "", "ls -la", b"npm test"):
            self.assertIsNone(sh.find(bad, self.d))

    def test_segments(self):
        self.assertEqual(sh.segments("cd 'a b' && ! x $Y >o 2>&1 | z\n(w) >o"), [
            ("cmd", ["cd", "a b"], [], False), ("op", "&&"), ("cmd", ["x", "\0{Y}"], [(">", "o"), (">&", "1")], True), ("op", "|"),
            ("cmd", ["z"], [], False), ("op", ";"), ("open", "(", False), ("cmd", ["w"], [], False), ("close", [(">", "o")])])

    def test_linear_time(self):
        # ⚠A ratio, not a time limit: a quadratic step takes 16 times longer for 4 times the text.
        def cost(piece, n):
            s, best = "npm test;" + piece * (n // len(piece)) + "\nnpm test", 9e9
            for _ in range(2):
                t = time.process_time()
                sh.find(s, self.d)
                best = min(best, time.process_time() - t)
            return best
        # ⚠process_time ticks every 15.6 ms on Windows: a short run can read one tick too low, so the bound counts that tick
        # (★2026-12-30: 0.015625 against 0.140625, exactly 9 times, failed a linear run).
        tick = 1 / 64 if os.name == "nt" else 0
        for piece in ("(", "$(", '"$(', "{ ", "a;", "a|", "a||b;", "\\", "`", '"', "'", "$'", "${", "<<A\n", "<<A;\n", "A=1;", "a\\b", "npm test;",
                      "npm test && ", "npm test &", "cd a;", "[[ ", "x()", "#", "((a", "< a ", "if a;then ",
                      "for i in a;do npm test;done;"):
            # ⚠Measured again before it fails: a busy machine can slow one side only (★2027-01-02, macOS CI: 12 times, 3.8 when idle).
            # A quadratic step is over the bound every time.
            for _ in range(4):
                big, bound = cost(piece, 20000), max(0.02, 9 * (cost(piece, 5000) + tick))
                if big < bound:
                    break
            self.assertLess(big, bound, repr(piece))

    def test_long_path_is_unknown(self):
        self.assertIsNone(self.find("cd a&&" * 3000 + "npm test"))


class Replay(Base):
    def line(self, uid, cmd, cwd="app", ts="2026-01-02T00:00:00", result=None, **inp):
        use = {"timestamp": ts, "cwd": os.path.join(self.d, cwd), "message": {"content": [
            {"type": "tool_use", "name": "Bash", "id": uid, "input": dict(inp, command=cmd)}]}}
        res = {"timestamp": ts, "toolUseResult": result or {}, "message": {"content": [{"type": "tool_result", "tool_use_id": uid}]}}
        return json.dumps(use) + "\n" + json.dumps(res) + "\n"

    def run_on(self, *lines, reader=None):
        p = os.path.join(self.d, "projects", "p")
        os.makedirs(p, exist_ok=True)
        for name in ("a.jsonl", "b.jsonl", "old.jsonl"):   # a resumed session repeats the lines: each call counts once
            with open(os.path.join(p, name), "w", encoding="utf-8") as f:
                f.write("not json\n" + ("".join(lines) if name != "old.jsonl" else self.line("0", "npm test")))
            os.utime(os.path.join(p, name), (NOW, NOW) if name != "old.jsonl" else (NOW - 20 * 86400,) * 2)
        return replay.replay([self.d], 14, [os.path.join(self.d, "own")], NOW, reader or replay.load_reader())

    def test_counts(self):
        c = self.run_on(self.line("1", "npm test"), self.line("2", "npm test | tail"), self.line("3", "cd $X && npm test"),
                        self.line("4", "npm test", run_in_background=True), self.line("5", "npx vitest", result={"backgroundTaskId": "b"}),
                        self.line("6", "npm run build; ls"), self.line("6b", "./gradlew integrationTest"), self.line("7", "echo 'npm test'"), self.line("8", "npm test", cwd=os.path.join("own", "x")),
                        self.line("9", "cd ~/own && npm test"), self.line("old", "npm test", ts="2025-12-01T00:00:00"))
        self.assertEqual((c["calls"], c["test", "runs"], c["test", "recorded"], c["test", "own_ok"], c["all", "runs"], c["all", "false"]),
                         (8, 6, 3, 2, 7, 0))
        self.assertEqual((c["test", "missed", "background", "npm"], c["test", "missed", "not found", "npm"]), (1, 1))

    def test_unconfirmed_is_counted(self):
        reader = replay.load_reader()
        find, reader.find = reader.find, lambda cmd, cwd: find("npm test", self.d)   # a reader that takes any text for a run
        c = self.run_on(self.line("1", "grep 'npm test' a"), self.line("2", "npm run build"), reader=reader)
        self.assertEqual(c["all", "false"], 2)

    def test_prints_no_text(self):
        self.run_on(self.line("1", "SENTINEL=1 npm test SENTINEL", cwd="SENTINEL"), self.line("2", "cd $SENTINEL && npm test"))
        out = io.StringIO()
        with contextlib.redirect_stdout(out), mock.patch.object(replay.time, "time", lambda: NOW):
            rc = replay.main(["--root", self.d])
        self.assertIn("test runs: 1 of 2 recorded", out.getvalue())
        self.assertNotIn("SENTINEL", out.getvalue())
        self.assertEqual(rc, 1)


if __name__ == "__main__":
    unittest.main()
