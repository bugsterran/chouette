"""hooks/evf_gate.py through ev_hook.handle: the result of a declared pipeline gate, and every shape where it must not be written.
Tmp DATA_DIR and repo, clock and git patched."""
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _load(name, rel):
    spec = importlib.util.spec_from_file_location(name, os.path.join(ROOT, rel))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


ev = _load("ev_hook_gate_t", "hooks/ev_hook.py")
gate = ev._mod("evf_gate")
T, V = "npm test", "make verify"   # a gate that is a test run, and one that is not
JEST = "Test Suites: 3 passed, 3 total\nTests:       9 passed, 9 total\nSnapshots:   0 total\nTime:        0.9 s\nRan all test suites.\n"
SHA = "0123456789abcdef0123456789abcdef01234567"


class Base(unittest.TestCase):
    def setUp(self):
        self.d = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.d, True)
        self.root = self.repo("repo", T, V)
        self.u = self.root.replace(os.sep, "/")
        os.makedirs(os.path.join(self.root, "sub"))
        data = os.path.join(self.d, "data")
        for k, v in (("DATA_DIR", data), ("EV_FILE", os.path.join(data, "evidence.jsonl")), ("START_DIR", os.path.join(data, "evstart")),
                     ("NOW", lambda: 1000.0), ("git_status", lambda repo: "")):
            p = mock.patch.object(ev, k, v)
            p.start()
            self.addCleanup(p.stop)

    def repo(self, name, *gates):
        r = os.path.join(self.d, name)
        os.makedirs(os.path.join(r, ".git", "refs", "heads"))
        os.makedirs(os.path.join(r, ".claude", "pipelines"))
        for rel, text in ((".git/HEAD", "ref: refs/heads/main\n"), (".git/refs/heads/main", SHA + "\n")):
            with open(os.path.join(r, *rel.split("/")), "w", encoding="utf-8") as f:
                f.write(text)
        self.declare(r, *gates)
        return r

    def declare(self, r, *gates):
        with open(os.path.join(r, ".claude", "pipelines", "p.json"), "w", encoding="utf-8") as f:
            json.dump({"stages": [{"title": "s%d" % k, "gate": g} for k, g in enumerate(gates)]}, f)

    def rows(self, cmd, rc=0, out="", cwd=None, old=False, **resp):
        """Rows that one finished call leaves."""
        try:
            os.remove(ev.EV_FILE)
        except OSError:
            pass
        e = {"tool_name": "Bash", "tool_use_id": "t1", "cwd": cwd or self.root, "tool_input": {"command": cmd}}
        if rc:
            e.update(hook_event_name="PostToolUseFailure", error="Exit code %d\n%s" % (rc, out))
        else:
            e.update(hook_event_name="PostToolUse", tool_response=dict({"stdout": out, "stderr": "", "interrupted": False}, **resp))
        with mock.patch.object(ev, "near", (lambda *a: {}) if old else ev.near):   # old: as if no gate were declared for evf_gate
            ev.handle(e)
        try:
            with open(ev.EV_FILE, encoding="utf-8") as f:
                return [json.loads(x) for x in f]
        except OSError:
            return []

    def got(self, *a, **k):
        """{gate key: (kind, "pass" | "fail")} of the rows."""
        return {g: (r["kind"], r["res"] if r["kind"] == "gate" else "fail" if r["rc"] else "pass") for r in self.rows(*a, **k) for g in r.get("gk", ())}

    def nothing(self, cmd, seen=True, **k):
        """No result of a gate, and the rows that are written without it are unchanged. seen: a `run` row that passed or failed may name it."""
        rows = self.rows(cmd, **k)
        self.assertFalse([r for r in rows if r["kind"] == "gate" or "gk" in r and not (seen and r["kind"] == "run" and r["res"] in ("pass", "fail"))], (cmd, k))
        self.assertEqual([{f: v for f, v in r.items() if f != "gk"} for r in rows], self.rows(cmd, old=True, **k), cmd)


class Recorded(Base):
    def test_whole_call(self):
        """R3: the gate alone: the row written today says which gate it was, and there is no second row."""
        for g in (T, V):
            for cmd in (g, "cd %s && %s" % (self.u, g), "  " + g.replace(" ", "  ") + "\n"):
                for rc, word in ((0, "pass"), (1, "fail"), (127, "fail"), (137, "fail")):
                    rows = self.rows(cmd, rc)
                    self.assertEqual(rows, [dict(self.rows(cmd, rc, old=True)[0], gk=[gate.key(g)])], cmd)
                    self.assertEqual((rows[0]["kind"], rows[0]["rc"]), ("check", rc), cmd)
        self.assertEqual([(r["kind"], r["gk"]) for r in self.rows(T + " > o.log 2>&1", 1)], [("check", [gate.key(T)])])
        self.assertEqual([(r["kind"], r["res"]) for r in self.rows(V + " > o.log 2>&1", 1)], [("gate", "fail")])

    def test_printed_code(self):
        """R3: the code printed right after the gate, also for a gate that is no test."""
        for g in (T, V):
            for cmd, line in ((g + ' > o.log 2>&1; echo "exit $?"; grep FAIL o.log', "exit %d"), ("cd %s && %s > o.log 2>&1; echo exit=$?" % (self.u, g), "exit=%d"),
                              ("(cd %s && %s > o.log 2>&1); echo exit $?" % (self.u, g), "exit %d"), (g + " > o.log\necho $?", "%d"), (g + "; printf 'rc %d\\n' $?", "rc %d"),
                              ("git status; %s > %s/o.log; echo exit $?; cd sub" % (g, self.u), "exit %d")):
                cwd = self.root if "cd sub" not in cmd else None
                for code, word in ((0, "pass"), (1, "fail"), (127, "fail")):
                    want = {} if "cd sub" in cmd else {gate.key(g): ("gate", word)}   # which folder it began in is not known
                    self.assertEqual(self.got(cmd, 0, "On branch main\n" + line % code + "\nx\n", cwd=cwd), want, (cmd, code))
            cmd = g + ' > o.log 2>&1; echo "exit $?"; grep FAIL o.log'
            self.assertEqual(self.got(cmd, 1, "exit 0\n"), {gate.key(g): ("gate", "pass")})   # the 1 is grep's
            self.assertEqual(self.got(cmd, 0, "exit 0\n", returnCodeInterpretation="No matches found"), {gate.key(g): ("gate", "pass")})

    def test_inside_a_longer_call(self):
        """R3: the call's own code, when it can only be the gate's."""
        for g in (T, V):
            k = gate.key(g)
            for cmd in ("npm i && " + g, g + " && git status", "false; " + g, "npm i && %s && echo ok" % g, "R=%s; cd \"$R\" && npm i && %s" % (self.u, g), "{ %s; }" % g,
                        ". venv/bin/activate && " + g, "set -e; " + g, "echo $(date) && " + g):
                self.assertEqual(self.got(cmd)[k][1], "pass", cmd)
            for cmd in ("git status; " + g, "git status\n" + g, "cd %s; ls; %s" % (self.u, g), "rm -rf dist/*; " + g, "echo $(date); " + g, "set -o pipefail; " + g):
                self.assertEqual(self.got(cmd, 1)[k][1], "fail", cmd)
            for cmd in ("npm i && " + g, g + " && git status", g + "; git status", "set -e; npm i; " + g, "echo ${X:?}; " + g, "set -u; echo $X; " + g, "echo *.log; " + g,
                        "echo ${a.b}; " + g, "for f in *.log; do ls; done; " + g, "! ! " + g, "a | ! b; " + g, "CI=1 time a; " + g, "a |& b; " + g):
                self.nothing(cmd, rc=1)
            for cmd in (g + "; git status", "git status; %s; ls" % g):
                self.nothing(cmd)

    def test_compound_gate(self):
        """R3: `A && B` is one gate only as the whole call; its first half is not the gate."""
        both = "npm run lint && make verify"
        self.declare(self.root, both)
        for cmd in (both, "cd %s && %s" % (self.u, both)):
            for rc, word in ((0, "pass"), (1, "fail")):
                self.assertEqual({k: v[1] for k, v in self.got(cmd, rc).items()}, {gate.key(both): word}, cmd)
        for cmd in ("npm run lint", "make verify", both + " > o.log", both + "; echo $?", "(%s); echo $?" % both, both + " && ls", "make verify && npm run lint"):
            self.nothing(cmd, out="0\n")

    def test_windows_folder(self):
        """R3: `cd C:/x && <compound gate>` names its folder on Windows too; a relative or unread target never does."""
        for cmd, want in (("cd C:/a/b && x", "C:/a/b"), ('cd "C:/a b" && x', "C:/a b"), ("cd 'd:/a b' && x", "d:/a b"), ("cd /a && x", "/a"), ("cd ~/a && x", "~/a")):
            self.assertEqual([g for g in gate._CD.match(cmd).groups() if g], [want], cmd)
        for cmd in ("cd C:a && x", "cd a && x", "cd CC:/a && x", "cd C:/$X && x", "cd C:/a* && x", 'cd "~/a" && x'):
            self.assertIsNone(gate._CD.match(cmd), cmd)

    def test_other_gates_that_are_no_plain_command(self):
        pipe, sub, bg = "set -o pipefail; make a | tail", 'gh run watch "$(gh run list)" --exit-status', "make a &"
        self.declare(self.root, pipe, sub, bg, "(make b &)", "timeout 600 npm test", "pytest 'a*'", "cd web && npm test", "cd .. && npm test")
        for g, rc in ((pipe, 1), (sub, 1), ("timeout 600 npm test", 124), ("pytest 'a*'", 2), ("cd web && npm test", 1)):
            self.assertEqual(self.got(g)[gate.key(g)][1], "pass", g)
            self.assertEqual(self.got(g, rc)[gate.key(g)][1], "fail", g)
        for cmd in (bg, "(make b &)", "cd .. && npm test", "pytest a*", "ls; pytest a*", "pytest \"a*\" b"):
            self.nothing(cmd)
        self.assertEqual(self.got("cd %s && timeout 600 npm test > o.log; echo exit $?" % self.u, 0, "exit 124\n"), {gate.key("timeout 600 npm test"): ("gate", "fail")})

    def test_two_gates(self):
        """R3: each gate by its own code."""
        cmd = 'npm test > a.log; echo "unit $?"; make verify > b.log; echo "verify $?"'
        self.assertEqual(self.got(cmd, 0, "unit 0\nverify 2\n"), {gate.key(T): ("gate", "pass"), gate.key(V): ("gate", "fail")})
        self.assertEqual(self.got(cmd.replace("unit", "exit").replace("verify $", "exit $"), 0, "exit 0\nexit 2\n"), {})
        self.assertEqual({k: v[1] for k, v in self.got("npm test && make verify").items()}, {gate.key(T): "pass", gate.key(V): "pass"})
        self.declare(self.root, "make verify", "make  verify ", "make verify && ls", *["make verify" + " " * n for n in range(2, 9)])
        row = self.rows("make verify")[0]
        self.assertEqual(row["gk"], sorted({gate.key("make verify"), gate.key("make  verify")}))   # two texts of one command, each key once

    def test_more_gates_than_one_row_holds(self):
        """R3: no passed gate is dropped: one row per 8 keys, each key once."""
        many = ["make g%d" % n for n in range(12)]
        self.declare(self.root, *many)
        for cmd, out in ((" && ".join(many), ""), ("; ".join("%s > o; echo g%d-$?" % (g, n) for n, g in enumerate(many)), "".join("g%d-0\n" % n for n in range(12)))):
            rows = self.rows(cmd, out=out)
            self.assertEqual([(r["kind"], len(r["gk"]), r["res"]) for r in rows], [("gate", 8, "pass"), ("gate", 4, "pass")], cmd)
            self.assertEqual(sorted(k for r in rows for k in r["gk"]), sorted(map(gate.key, many)))
        same = ["npm" + " " * n + " test" for n in range(10)]   # one command under ten texts: the row of today and one more
        self.declare(self.root, *same)
        for rc, word in ((0, "pass"), (1, "fail")):
            rows = self.rows("npm test", rc)
            self.assertEqual([(r["kind"], len(r["gk"])) for r in rows], [("check", 8), ("gate", 2)])
            self.assertEqual((rows[1]["res"], sorted(k for r in rows for k in r["gk"])), (word, sorted(map(gate.key, same))))

    def test_key(self):
        self.assertEqual(gate.key(" make verify\n"), gate.key("make verify"))
        for g in ("make verify", "\uac80\uc99d", "\ud800"):
            self.assertRegex(gate.key(g), r"\A[0-9a-f]{12}\Z")


class NotRecorded(Base):
    def test_not_the_gate(self):
        """R3 (negative): another command, however close."""
        for g in (T, V):
            for cmd in (g + " -- one.file", g + " x", "CI=1 " + g, "time " + g, "timeout 60 " + g, "env " + g, 'bash -c "%s"' % g, "echo '%s'" % g, g + " < in.txt", g + " <<< y",
                        "%s <<EOF\nx\nEOF" % g, "x=$(%s)" % g, "{ %s; } < in.txt" % g, g.replace(" ", "' ") + "'", "./" + g, g.replace(" ", "\u00a0")):
                for tail, out in (("", ""), ("; echo exit $?", "exit 0\n")):
                    if "EOF" not in cmd or not tail:
                        for text in (out, out + JEST, out + JEST.replace("3 passed", "1 failed, 2 passed").replace("9 passed", "1 failed, 8 passed")):
                            self.nothing(cmd + tail, out=text, seen=False)
            self.nothing("cat > f <<'EOF'\n%s\nexit 0\nEOF" % g, seen=False)
        self.declare(self.root, "pytest a*", "make verify # all")
        self.nothing("pytest 'a*'")

    def test_unsure_code(self):
        """R3 (negative): the gate ran, but the code is not surely its own."""
        for g in (T, V):
            for cmd, out in (("%s | tail -5", ""), ("set -o pipefail; %s | tail -5", ""), ("set -o pipefail; %s | tail; echo exit $?", "exit 0"), ("%s | tail; echo exit ${PIPESTATUS[0]}", "exit 0"),
                             ("(%s) | tail", ""), ("(%s; echo exit $?) | cat", "exit 0"), ("yes | %s", ""), ("yes | { %s; }; echo exit $?", "exit 0"), ("%s 2>&1 | tee o.log", ""),
                             ("%s || true", ""), ("%s || true; echo exit $?", "exit 0"), ("set -e; %s; echo exit $?", "exit 0"), ("if %s; then ls; fi", ""), ("for i in 1 2; do %s; done", ""),
                             ("for i in 1; do %s; echo exit $?; done", "exit 0"), ("! %s", ""), ("! %s; echo exit $?", "exit 0"), ("%s &", ""), ("%s & wait $!", ""), ("%s > o.log & echo exit $?", "exit 0"),
                             ("%s; R=$?; echo exit $R", "exit 0"), ("%s; echo exit $? >> o.log", ""), ("%s; echo exit $? | grep x", "exit 0"), ("%s && ls; echo exit $?", "exit 0"),
                             ("%s; echo exit $?", "exit 0\nexit 0"), ("%s; echo exit $?", "ok, exit 0"), ("%s; echo exit $?", ""), ("%s; ls; echo exit $?", "exit 0"),
                             ("%s; echo exit $?; {0}; echo two $?", "exit 0\ntwo 0"), ("time %s; echo exit $?; {0}", "exit 0"), ("trap 'exit 0' EXIT; %s", ""), ("exit 0; %s", ""),
                             ("[ -d x ] || exit 0; %s", ""), ("true || %s", ""), ("set -n; %s", ""), ("bogus() { %s; }", ""),
                             ("npm() { true; }; make() { true; }; %s; echo exit $?", "exit 0"), ("alias npm=true make=true\n%s", ""), ("f() { exit 0; }; f; %s; echo exit $?", "exit 0"),
                             ("echo exit 0; echo ${X:?}; %s; echo exit $?", "exit 0"), ("exec > o.log; %s; echo exit $?", "exit 0"), ("((%s))", ""), ("eval 'cd sub'; %s", ""), (". ./env.sh; %s", ""),
                             ("command cd sub; %s", ""), ("$CD sub; %s", ""), ("%s; echo exit $?; {1}", "exit 0\nexit 0")):
                self.nothing((cmd % g).replace("{0}", g).replace("{1}", "cat o.log"), out=out + "\n")
            for cmd in ("%s > gone/o.log", "%s > sub", "ls; %s > gone/o.log", "{ %s; } > gone/o.log", "%s > *.log"):   # the redirect can be the one that failed
                self.nothing(cmd % g, rc=1)
            self.nothing(g + " > gone/o.log; echo exit $?", out="exit 1\n")
            self.nothing("npm i && %s > o.log; echo exit $?" % g, out="exit 1\n")
            self.nothing(g + "; echo exit $?; kill -9 $$", rc=137, out="exit 0\n")   # the gate's own line, its echo never ran
            self.nothing(g + "; echo exit $?", out="exit 0\n", persistedOutputPath="/gone", persistedOutputSize=99999)

    def test_line_that_ended_before_the_gate(self):
        """R3 (negative): a read-only name, a bad name or a `break` ends the line with code 1, and the gate never ran."""
        early = ["status=$?", "status+=1", "status=1 ls", "options=x", "UID=0", "EUID=0", "GID=1", "EGID=1", "PPID=1", "LINENO=1", "HISTCMD=1", "TTYIDLE=1", "ARGC=1",
                 "SHELLOPTS=x", "export status=1", "typeset status=1", "unset status", "read status", "printf -v status x", "export path=/x", "readonly Q=1; Q=2",
                 "declare -r Q=1; Q=2", "typeset -xr Q=1; Q+=2", "readonly Q; export Q=2", "readonly Q=1; unset Q", "readonly Q=1\nQ=2 ls", "export 1a=3", "unset 1a",
                 "export a-b=3", "export $X=3", "break", "continue", "true && break", "local x=1", "typeset -i n; n=1/0", "typeset -i n=1/0", "integer n=1; n=a.b", "ls ~nobody",
                 "X=1 export status=1", "time export 1a=3", "builtin unset status", "! export 1a=3", "A=1 break", "{ status=1; }", "X=1 echo *.zzz"]
        for g in (T, V):
            for c in early:
                for cmd in ("false; %s; %s" % (c, g), "%s\n%s" % (c, g)):
                    self.nothing(cmd, rc=1, seen=False)
                self.nothing("echo exit 1; %s; %s; echo exit $?" % (c, g), rc=1, out="exit 1\n")
                self.nothing("echo exit 0; %s; %s; echo exit $?" % (c, g), rc=1, out="exit 0\n")
                self.assertEqual(self.got("%s; %s" % (c, g), 2)[gate.key(g)][1], "fail", c)   # no such end has the code 2
            # an ordinary assignment is no reason to lose a real fail
            for c in ("LOG=x", "LOG=x; LOG=y", "export CI=1", "export CI", "A=1 ls", "unset CI", "readonly Q=1", "readonly Q=1; P=2", "echo status", "echo status=1", "ls status", "path=x",
                      "while a; do break; done", "MY_UID=1", "declare -a L", "typeset -i n=1", "typeset -x A=1", "git show HEAD~1", "ls ~/x", "N=$(date)", "export PATH=$PATH:/x", "echo $status"):
                for cmd in ("%s; %s" % (c, g), "%s\n%s" % (c, g)):
                    self.assertEqual(self.got(cmd, 1)[gate.key(g)][1], "fail", cmd)
                self.assertEqual(self.got("%s; %s > o.log; echo exit $?" % (c, g), 0, "exit 1\n"), {gate.key(g): ("gate", "fail")}, c)
            self.assertEqual(self.got("%s; status=$?" % g, 1), {})
            self.assertEqual(self.got("%s > o.log; echo exit $?; status=1" % g, 1, "exit 3\n"), {gate.key(g): ("gate", "fail")})   # after the gate it does not matter

    def test_seen_again_without_a_result(self):
        """R3: a gate whose result is not sure names itself on the `run` row, when the output says pass or fail. It is no gate result."""
        red = JEST.replace("3 passed", "1 failed, 2 passed").replace("9 passed", "1 failed, 8 passed")
        for cmd in ("%s | tail -5", "%s 2>&1 | cat", "%s > o.log 2>&1; cat o.log", "set -o pipefail; %s | grep Tests; ls", "ls; %s || true", "npm i; %s | tail", "(%s) | tail"):
            for out, word in ((JEST, "pass"), (red, "fail")):
                rows = self.rows(cmd % T, out=out)
                if out == JEST and cmd not in ("%s 2>&1 | cat", "ls; %s || true"):   # a filter or a log can hide a failure: the row says unknown
                    self.assertEqual([(r["kind"], r["res"], "gk" in r) for r in rows], [("run", "unknown", False)], cmd)
                    continue
                self.assertEqual([(r["kind"], r["res"], r["gk"]) for r in rows], [("run", word, [gate.key(T)])], cmd)
                self.assertEqual(rows, [dict(self.rows(cmd % T, out=out, old=True)[0], gk=[gate.key(T)])], cmd)
            self.assertFalse([r for r in self.rows(cmd % T, out="hello\n") if "gk" in r], cmd)   # unknown: nothing is added
        self.assertEqual(self.rows("npm test && git commit", 1, JEST)[0].get("gk"), [gate.key(T)])   # the 1 can be that of the commit
        # a partial run, another test run in the line, another folder, another input, a gate that is no test, a gate with a sure result
        for cmd in ("npm test -- a | tail", "CI=1 npm test | tail", "timeout 9 npm test | tail", "npm test | tail; npx jest | tail", "npm test | tail; npm test | tail", "cd sub && npm test | tail",
                    "yes | npm test | tail", "(npm test) < in | tail", "npm test < in | tail", "make verify | tail", "make verify | tail; npx jest | tail", "npm() { ls; }; npm test | tail",
                    "false || npm test | tail", "status=1; npm test | tail", "npx jest | tail; echo 'npm test'"):
            for out in (JEST, red):
                self.nothing(cmd, out=out, seen=False)
        # the summary can be that of the first command, and the gate may never have started
        for cmd in ("make verify && %s | cat", "make verify || %s | cat", "make verify || exit 1; %s | cat", "set -e; make verify; %s | cat", "if make verify; then %s | cat; fi",
                    "make verify && { ls; %s | cat; }", "while make verify; do %s | cat; break; done", "[ -d gone ] && %s | cat; cat o.log", "make verify && cd {u} && %s | cat", "make verify && cd {u} || exit 1; %s | cat", "cd {u} || %s | cat"):
            self.nothing(cmd.replace("{u}", self.u) % T, out=red, seen=False)
        for cmd in ("make verify; %s | cat", "make verify && ls; %s | cat", "(make verify && ls); %s | cat", "cd {u} && %s | cat", "cd {u} || exit 1; %s | cat", "mkdir -p l && export A=1 && %s | cat", "make a | cat; %s | cat", "{ make a; %s | cat; }"):
            self.assertEqual([r.get("gk") for r in self.rows(cmd.replace("{u}", self.u) % T, out=red) if r["kind"] == "run"], [[gate.key(T)]], cmd)
        self.assertTrue(self.rows("npm test -- a | tail", out=red)[0]["res"] == self.rows("npm test | tail; npx jest | tail", out=red)[0]["res"] == "fail")   # so those say something
        self.assertEqual([("gk" in r, r["kind"]) for r in self.rows("npm test > o.log; echo exit $?; cat o.log", 0, "exit 0\n" + JEST)], [(False, "run"), (True, "gate")])

    def test_background_and_interrupted(self):
        """R3 (negative): no exit code of a finished run."""
        for g in (T, V):
            for cmd in (g, g + "; echo exit $?"):
                for resp in ({"backgroundTaskId": "b1"}, {"interrupted": True}):
                    self.assertEqual(self.rows(cmd, out="exit 0\n", **resp), [])
            e = {"tool_name": "Bash", "tool_use_id": "t1", "cwd": self.root, "tool_input": {"command": g}}
            for more in ({"hook_event_name": "PostToolUseFailure", "error": "Command timed out after 2m"}, {"hook_event_name": "PostToolUseFailure", "error": "Exit code 1", "is_interrupt": True},
                         {"hook_event_name": "PostToolUse", "tool_response": {}, "tool_input": {"command": g, "run_in_background": True}}, {"hook_event_name": "PreToolUse"}):
                self.assertIsNone(ev.handle(dict(e, **more)))
            self.nothing(g, rc=143, out="Command timed out after 2m 0s\n")
            self.nothing(g, returnCodeInterpretation="No matches found")
            self.assertNotIn("gk", ev.handle(dict(e, hook_event_name="PostToolUse")))   # no response: not known

    def test_folder(self):
        """R3: only the root of the repo that declares the gate, and only when the folder is sure."""
        sub, other = self.u + "/sub", self.repo("other").replace(os.sep, "/")
        for g in (T, V):
            self.nothing(g, cwd=sub)
            for cmd in ("cd sub && " + g, "cd %s && %s" % (sub, g), "cd sub; %s" % g, "cd %s && %s" % (other, g), "cd .. && " + g, "(cd sub && %s)" % g, "npm i; cd sub && " + g,
                        "pushd sub; " + g, "cd '~/x' && " + g, "%s; echo exit $?; cd sub" % g, "time cd sub; " + g):
                self.nothing(cmd, out="exit 0\n", seen=False)
            for cmd in ("cd %s/gone && %s" % (self.u, g), "cd %s/gone; %s" % (self.u, g), "cd gone && " + g):   # the 1 is that of `cd`
                self.nothing(cmd, rc=1)
            for cmd in ("cd %s && %s" % (self.u, g), "cd '%s' && ls && %s" % (self.u, g), "(cd %s; %s)" % (self.u, g)):
                self.assertEqual({r["repo"] for r in self.rows(cmd, cwd=other) if "gk" in r}, {self.root}, cmd)
        wt = self.repo("wt", "make wt")
        shutil.rmtree(os.path.join(wt, ".git"))
        with open(os.path.join(wt, ".git"), "w", encoding="utf-8") as f:
            f.write("gitdir: %s/.git/worktrees/wt\n" % self.root)
        self.assertEqual([(r["repo"], r["gk"]) for r in self.rows("make wt", cwd=wt)], [(wt, [gate.key("make wt")])])
        self.nothing(V, cwd=wt)   # the worktree has its own files

    @unittest.skipIf(os.name == "nt", "symlink")
    def test_symlink_to_the_root(self):
        link = os.path.join(self.d, "link")
        os.symlink(self.root, link)
        for cmd, cwd in ((V, link), ("cd %s && %s" % (link, V), self.d), ("cd %s && ls && %s" % (link, V), self.d)):
            self.assertEqual([r["repo"] for r in self.rows(cmd, cwd=cwd) if "gk" in r], [self.root], cmd)

    def test_self_recording_gate(self):
        """R3: check.sh writes its own row; the same gate in a repo without that script is an ordinary one."""
        g = "scripts/check.sh --fast"
        both = g + " && make verify"
        self.declare(self.root, g, both)
        self.assertEqual(self.got(g), {gate.key(g): ("gate", "pass")})
        os.makedirs(os.path.join(self.root, "scripts"))
        open(os.path.join(self.root, "scripts", "evidence_rec.py"), "w", encoding="utf-8").close()
        for rc in (0, 1):
            self.assertEqual(self.rows(g, rc), [])
            self.assertEqual(self.rows(g + " > o.log; echo exit $?", rc, "exit 0\n"), [])
        self.assertEqual(self.got(both, 1), {gate.key(both): ("gate", "fail")})   # its row says nothing about the second half


class Row(Base):
    def test_row_holds_no_text(self):
        self.declare(self.root, "make SENTINEL_G")
        out = "SENTINEL_OUT\nmark-77 3\n"
        for cmd, rc in (("make SENTINEL_G > SENTINEL_F; echo mark-77 $?", 0), ("make SENTINEL_G", 3)):
            row = self.rows(cmd, rc, out)[0]
            with open(ev.EV_FILE, encoding="utf-8") as f:
                raw = f.read()
            for s in ("SENTINEL", "make", "mark-77"):
                self.assertNotIn(s, raw)
        row = self.rows("make SENTINEL_G > SENTINEL_F; echo mark-77 $?", 0, out)[0]
        self.assertEqual(row, {"v": 1, "kind": "gate", "ts": 1000, "repo": self.root, "head": SHA[:7], "gk": [gate.key("make SENTINEL_G")], "res": "fail"})

    def test_rows_of_today_come_first_and_stay(self):
        """A test run inside a longer line keeps its `run` row; the gate row is one more."""
        cmd = 'npm test > o.log 2>&1; echo "exit $?"'
        rows = self.rows(cmd, 0, "exit 1\n")
        self.assertEqual([r["kind"] for r in rows], ["run", "gate"])
        self.assertEqual(rows[:1], self.rows(cmd, 0, "exit 1\n", old=True))

    def test_non_gate_loads_nothing(self):
        code = ("import sys; sys.path.insert(0, %r); import ev_hook as e; e.EV_FILE = e.START_DIR = %r\n"
                "e.handle({'hook_event_name': 'PostToolUse', 'tool_name': 'Bash', 'cwd': %r, 'tool_input': {'command': sys.argv[1]}, 'tool_response': {}})\n"
                "print([m for m in sys.modules if m.startswith('evf_')])") % (os.path.join(ROOT, "hooks"), os.path.join(self.d, "none", "x"), self.root)
        for cmd, want in (("ls; echo x", "[]"), ("cd %s && ls" % self.u, "[]"), ("make verifx", "[]")):
            self.assertEqual(subprocess.run([sys.executable, "-c", code, cmd], stdout=subprocess.PIPE, encoding="utf-8", check=True).stdout.strip(), want, cmd)
        for bad in (mock.Mock(side_effect=RuntimeError), None):   # None: the module is not there
            with mock.patch.dict(sys.modules, {"evf_gate": None}) if bad is None else mock.patch.object(gate, "judge", bad):
                self.assertEqual(self.rows(T), self.rows(T, old=True))
                self.assertEqual(len(self.rows(T)), 1)

    def test_near(self):
        """Only the folder of the call and a few it goes to are looked up; a broken file costs no row."""
        self.assertEqual(list(ev.near("cd /a; cd /b; R=/c; pushd '/d'; cd /e; %s" % V, self.root)), [os.path.normpath(p) for p in (self.root, "/a", "/b", "/c", "/d")])
        for cmd in ("ls", "make", "verify", ""):
            self.assertEqual(ev.near(cmd, self.root), {}, cmd)
        self.assertEqual(ev.near(V, None), {})
        for text in ('{"stages": 5}', "[" * 100000, '{"stages": [{"gate": ["x"]}, 7, {"gate": "  "}]}', "no json"):
            with open(os.path.join(self.root, ".claude", "pipelines", "p.json"), "w", encoding="utf-8") as f:
                f.write(text)
            self.assertEqual(ev.near(V, self.root), {}, text[:20])
            self.assertEqual(len(self.rows("npm test | tail", out="Tests:  1 passed, 1 total\n")), 1)

    def test_broken_file_beside_a_good_one(self):
        """R3: only the bad file is skipped; its neighbour's gates and the rows of today stay."""
        d = os.path.join(self.root, ".claude", "pipelines")
        for text in ('{"stages": 5}', '{"stages": {"gate": "x"}}', '{"stages": "abc"}', "[" * 100000, '{"a":' * 100000, "[1]", "7", "null", "no json", "\udcff", ""):
            with open(os.path.join(d, "a.json"), "w", encoding="utf-8", errors="surrogateescape") as f:
                f.write(text)
            self.assertEqual(ev.gates(self.root), {T: [T], V: [V]}, text[:20])
            self.assertEqual(self.got(V + " > o.log; echo exit $?", 0, "exit 0\n"), {gate.key(V): ("gate", "pass")}, text[:20])
            self.assertEqual(self.rows(V)[0]["mode"], "gate-check", text[:20])
            self.assertEqual([r["kind"] for r in self.rows("npx jest")], ["check"], text[:20])

    def test_never_raises(self):
        for a in ((V, self.root, lambda d: {}, lambda *a: "", 0, False, lambda: ("", False)), (V, None, ev.gates, ev.repo_of, 1, False, lambda: ("", True)),
                  ("case x in x) make verify;; esac", self.root, ev.gates, ev.repo_of, 0, False, lambda: ("", False))):
            self.assertEqual(gate.judge(*a), [])


    def test_linear_time(self):
        # ⚠A ratio, not a time limit: a quadratic step takes 16 times longer for 4 times the text.
        def cost(piece, n):
            cmd, best = piece * (n // len(piece)) + "\nmake verify; echo exit $?", 9e9
            for _ in range(2):
                t = time.process_time()
                ev.near(cmd, self.root)
                gate.judge(cmd, self.root, ev.gates, ev.repo_of, 0, False, lambda: ("exit 0", False))
                best = min(best, time.process_time() - t)
            return best
        tick = 1 / 64 if os.name == "nt" else 0
        for piece in ("make verify;", "make verify; echo exit $?;", "a;", "cd a;", "cd /a;", "R=/a;", "! ", "time a;", "echo *;", "make verify && ", "x" * 50, "(a);", "set -e;", "a=b "):
            for _ in range(4):   # measured again before it fails: a busy machine can slow one side only
                big, bound = cost(piece, 40000), max(0.02, 9 * (cost(piece, 10000) + tick))
                if big < bound:
                    break
            self.assertLess(big, bound, repr(piece))


if __name__ == "__main__":
    unittest.main()
