"""write_repos: shell/tool write detection (pure) and per-session written git roots (tmp transcripts and repos only)."""
import json
import ntpath
import os
import shutil
import subprocess
import tempfile
import time
import types
import unittest
from unittest import mock

from tests._load import chouette

wr = chouette("write_repos")
ws = chouette("write_shell")
wsv = chouette("write_shell_vars")
memo = chouette("memo")
gi = chouette("gitinfo")

NOW = 1790000000.0
A, B = "/U/A", "/U/B"
CWD = os.path.abspath(A)   # ⚠Windows 3.13+: a drive-less "/U/A" is not absolute, so the cwd gets the current drive


def _ts(ago):
    return time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime(NOW - ago))


def _n(paths):
    """Native, drive-less form: Windows keeps a literal "/U/B" drive-less but joins a relative one onto CWD's drive."""
    return sorted(os.path.splitdrive(os.path.normpath(p))[1] for p in paths)


def _sh(p):
    """Path as a shell word: posix shlex (like bash) eats unquoted `\\`, which made a native C:\\ path drive-relative."""
    return p.replace(os.sep, "/")

TRUE = [
    ("sed -i 's/a/b/' app/x.py", ["/U/A/app/x.py"]),
    ("python3 - <<'EOF'\np='app/x.py'\nopen(p,'w').write(s)\nEOF", [A]),
    ("cd /U/B && sed -i s/a/b/ x.py", ["/U/B/x.py"]),
    ("echo x >> ../B/README.md", ["/U/B/README.md"]),
    ("git -C /U/B commit -m x", [B]),
    ("git stash", [A]),
    ("cat a | tee out.txt", ["/U/A/out.txt"]),
    ("perl -pi -e s/x/y/ f", ["/U/A/f"]),
    ("node -e \"fs.writeFileSync('/U/B/x.json','{}')\"", ["/U/B/x.json"]),
    ("mkdir -p /U/B/n && touch /U/B/n/f", ["/U/B/n", "/U/B/n/f"]),
    ("sed -i '' 's/a/b/' x.py", ["/U/A/x.py"]),
    ("git commit -m \"$(cat <<'EOF'\nfix: don't \"x\"\nEOF\n)\"", [A]),
    ("bash -c 'rm -f z'", ["/U/A/z"]),
    ("(cd /U/B && rm x); rm y", ["/U/B/x", "/U/A/y"]),
    ("# don't\nrm q", ["/U/A/q"]),
    ("cp a b /U/C/", ["/U/C"]),
    ("cat > f.txt <<EOF\nhello > x\nEOF", ["/U/A/f.txt"]),
    ("x &> log", ["/U/A/log"]),
    ("echo x > /tmp/o.txt", ["/tmp/o.txt"]),   # pure level; the root mapping drops a non-repo
    ("rm -r build", ["/U/A/build"]), ("rm -d x", ["/U/A/x"]), ("rm -f -r build", ["/U/A/build"]),
    ("touch -d 2020-01-01 t", ["/U/A/t"]),
    # a read path before the write call is not a target; the written relative literal joins the cwd
    ("python3 -c \"import json; d=json.load(open('/U/R/data.json')); open('out.json','w').write('x')\"",
     ["/U/A/out.json"]),
    ("python3 -c \"import sys; sys.path.insert(0,'/U/x'); open('/tmp/o','w').write('x')\"", ["/tmp/o"]),
    ("python3 -c \"import json; d=json.load(open('/U/R/d.json')); f=open(name,'w')\"", [A]),   # no literal: cwd
    ("python3 -c \"import shutil; shutil.copy('/U/R/a', '/U/B/b')\"", ["/U/B/b"]),   # copy destination only
    # variables given one plain value on the same command line
    ("R=/U/B; T=$R/.new.$$; cd $R; mv -f $T hooks/x.py", ["/U/B/hooks/x.py"]),
    ("export R=/U/B && cp a ${R}/b", ["/U/B/b"]), ("D=/U; R=\"$D/B\"; echo x > \"$R/f\"", ["/U/B/f"]),
    ("R=/U/B; (R=/U/C; rm $R/x); rm $R/y", ["/U/C/x", "/U/B/y"]),
]
# The value is certain where the variable is used: the chip stays.
KEPT = [
    ("cd /U/B && R=/U/C; touch $R/x", ["/U/C/x"]),   # `cd` is taken to succeed, as for the cwd
    ("test -d x && R=/U/B && rm $R/x", ["/U/B/x"]),   # certain up to the end of its own list
    ("R=/U/B; if x; then rm $R/a; fi; rm $R/b", ["/U/B/a", "/U/B/b"]),
    ("if x; then R=/U/B; rm $R/a; else R=/U/C; rm $R/b; fi", ["/U/B/a", "/U/C/b"]),
    ("R=/U/B; if x; then R=/U/B; fi; rm $R/a", ["/U/B/a"]),
    ("R=/U/B; for f in a b; do cp $f $R/; done; R=/U/C; rm $R/x", ["/U/B", "/U/C/x"]),
    ("for i in 1 2; do R=/U/B; touch $R/x; done", ["/U/B/x"]),
    ("R=/U/B; f(){ touch $R/x; }; f", ["/U/B/x"]),
    ("R=/U/B; printf '%s R' x; read -r S; touch $R/x", ["/U/B/x"]),
    ("R=/U/B; \"\" R; touch $R/x", ["/U/B/x"]),   # an empty command word
    ("R=/U/B; bash -c 'R=/U/C; cd $R; touch f'", ["/U/C/f"]), ("R=/U/B; bash -c \"R=/U/C; touch $R/f\"", ["/U/B/f"]),
    ("R=/U/B; bash -c \"R=/U/C; touch \\$R/f\"", ["/U/C/f"]), ("bash <<'EOF'\nR=/U/B\ntouch $R/x\nEOF", ["/U/B/x"]),
    ("(cd /U/B; case x in y) touch f;; esac); touch g", ["/U/B/f", "/U/A/g"]),   # a pattern's `)` closes no subshell
]
FALSE = ["cat /U/A/x", "ls /U/B", "grep -rn foo ~/.mailbox-mcp", "head -50 x", "sed -n 1,20p f", 'grep "a>b" f',
         'grep ">" f', "cmd 2>&1 | head", "cmd >/dev/null 2>&1", "echo hi >&2", "git status", "git diff", "git log",
         "git show", "git -C /U/B diff", "git stash list", "git apply --check p", "python3 -m pytest",
         "bash tests/run.sh", "node --check a.js", "cd /U/B && ls", "echo 'unclosed && rm x", "",
         # a variable without one certain plain value resolves nothing
         "rm $R/x", "R=$(pwd)/b; rm $R/x", "R='/U/B c'; rm $R/x", "R=/U/B cmd; rm $R/x", "R=/U/B; unset R; rm $R/x",
         "R=/U/B; test -d x && R=/U/C; rm $R/x", "test -d x || R=/U/B; rm $R/x", "R=/U/B; for R in a b; do rm $R/x; done",
         "R=/U/B; if x; then R=/U/C; fi; rm $R/x", "R=/U/B; read R; rm $R/x",
         "A=/U/aaaaaaaa; " + "A=$A$A; " * 60 + "rm $A/x"]
# R is /U/B first; what follows may change it, so the last write names no repo (`%s` = that write).
UNSURE = ["if [ -d /n ]; then echo x; R=/U/C; fi; %s", "case x in y) R=/U/C;; esac; %s", "case x in y) R=/U/C;; z) %s;; esac",
          "case x in y) echo; R=/U/C;; esac; %s", "if x; then R=/U/C; else %s; fi", "(case x in y) R=/U/C; esac; %s)",
          "R+=2; %s", "R[0]=/U/C; %s", "while IFS= read -r R; do echo; done; %s", "echo x | while read -r R; do %s; done",
          ". ./env.sh; %s", "source env.sh; %s", "eval R=/U/C; %s", "printf -v R %%s /U/C; %s", "read -r R <<< /U/C; %s",
          "let R=2; %s", "mapfile R; %s", "declare -u R; %s", "declare -n R=X; %s", "export R+=x; %s", "time R=$(pwd); %s",
          "false && { echo; R=/U/C; }; %s", "false && R=/U/C; %s", "false || R=/U/C; %s", "true && x && R=/U/B && x && R=/U/C; %s",
          "{ R=/U/C; echo; } | cat; %s", "for i in 1; do R=/U/C; done; %s", "until x; do R=/U/C; done; %s",
          "for i in 1 2; do x && %s; R=/U/C; done", "f(){ R=/U/C; }; f; %s", "f(){ R=/U/C; }; R=/U/B; f; %s",
          "function f { R=/U/C; }; R=/U/B; f; %s", "f(){ . ./env; }; R=/U/B; f; %s", "f(){ %s; }; R=/U/C; f",
          "f(){ local R; %s; }; f", "R=/U/C sh -c x & R=/U/C & %s", "R=/U/C && sleep 1 & %s", "R=/U/C | cat; %s",
          "R='$X'; %s", "bash -c '%s'", "bash -c 'R=$X; %s'"]


class WriteTargets(unittest.TestCase):
    def setUp(self):
        old = gi._HOME
        gi._HOME = "/U"
        self.addCleanup(setattr, gi, "_HOME", old)

    def test_true_table(self):
        for cmd, want in TRUE:
            self.assertEqual(_n(wr.write_targets(cmd, CWD)), _n(want), cmd)

    def test_false_table(self):
        for cmd in FALSE:
            self.assertEqual(wr.write_targets(cmd, CWD), [], cmd)

    def test_certain_variable_keeps_its_repo(self):
        for cmd, want in KEPT:
            self.assertEqual(_n(wr.write_targets(cmd, CWD)), _n(want), cmd)

    def test_uncertain_variable_names_no_repo(self):
        for t in UNSURE:
            cmd = "R=/U/B; " + t % "touch $R/x"
            self.assertEqual(wr.write_targets(cmd, CWD), [], cmd)

    def test_outer_shell_expands_once(self):
        # the outer shell already replaced `$R` (unknown there), so the inner `R=` must not fill it in
        for cmd in ('bash -c "R=/U/C; touch $R/x"', "bash <<EOF\nR=/U/C\ntouch $R/x\nEOF", "R=/U/B; touch \\$R/x", "R=/U/B; touch '$R/x'"):
            self.assertEqual(wr.write_targets(cmd, CWD), [], cmd)

    def test_long_command_stays_linear(self):
        for part in ("f(){ touch $R/x; }; ", "for i in a; do touch $R/x; done; ", "while x; do "):
            with mock.patch.object(ws._Vars, "named", side_effect=ws._Vars.named) as named:
                wr.write_targets("R=/U/B; " + part * 300 + "touch $R/x", CWD)
            self.assertLess(named.call_count, 300 * 20, part)
        for cmd in ("A0=/U/B; " + "".join("{ A%d=/U/B; " % k for k in range(1600)) + "touch $A0/x; " + "}; " * 1600,
                    "A=/U/B; " + "(for i in 1; do touch $A/x; ) ; " * 1600,        # loops without `done`
                    "".join("A%d=/U/B; " % k for k in range(1600)) + "touch $A0/x"):
            size = []                     # work = variables copied per block + tokens looked at, never clock time

            class Counted(dict):
                def __init__(self, *a):
                    super().__init__(*a)
                    size.append(len(self))
            with mock.patch.object(ws._Vars, "named", side_effect=ws._Vars.named) as named, \
                    mock.patch.object(wsv, "dict", Counted, create=True):
                got = wr.write_targets(cmd + "; touch $A0/x; touch /U/C/y", CWD)
            self.assertEqual(bool(size), "{" in cmd or "(" in cmd, cmd[:40])   # ⚠a patch on the wrong module counts nothing
            self.assertLess(named.call_count + sum(size), 100000, cmd[:40])
            self.assertEqual(_n(got)[-1:], _n(["/U/C/y"]))   # a literal path still counts after the limit
            self.assertNotIn("$", "".join(got))

    def test_over_the_limit_every_variable_is_unknown(self):
        deep = ws.WR_NEST_MAX + 1
        for cmd in ("R=/U/B; " + "{ " * deep + "touch $R/x; " + "}; " * deep + "R=/U/B; touch $R/y",
                    "R=/U/B; " + "(" * deep + "touch $R/x" + ")" * deep + "; touch $R/y",
                    "".join("A%d=/U/B; " % k for k in range(ws.WR_VARS_MAX + 1)) + "touch $A0/x"):
            self.assertEqual(wr.write_targets(cmd, CWD), [], cmd[:40])
        ok = "{ " * (deep - 1) + "touch $R/x; " + "}; " * (deep - 1)
        self.assertEqual(_n(wr.write_targets("R=/U/B; " + ok, CWD)), _n(["/U/B/x"]))
        self.assertEqual(_n(wr.write_targets("(" * deep + "cd /U/B; touch a" + ")" * deep + "; touch b", CWD)), _n(["/U/B/a", "/U/A/b"]))

    def test_tool_write_targets(self):
        def t(name, inp):
            return _n(wr.tool_write_targets(name, inp, CWD))
        self.assertEqual(t("Edit", {"file_path": "/U/B/x.py"}), _n(["/U/B/x.py"]))
        self.assertEqual(t("Write", {"file_path": "rel/y.py"}), _n(["/U/A/rel/y.py"]))
        self.assertEqual(t("MultiEdit", {"file_path": "/U/A/z"}), _n(["/U/A/z"]))
        self.assertEqual(t("NotebookEdit", {"notebook_path": "/U/B/n.ipynb"}), _n(["/U/B/n.ipynb"]))
        self.assertEqual(t("edit", {"path": "../B/p.py"}), _n(["/U/B/p.py"]))
        self.assertEqual(t("write", {"path": "/U/B/w.py", "content": "x"}), _n(["/U/B/w.py"]))
        self.assertEqual(t("Bash", {"command": "sed -i s/a/b/ q"}), _n(["/U/A/q"]))
        self.assertEqual(t("bash", {"command": "rm /U/B/r"}), _n(["/U/B/r"]))
        for name, inp in (("Read", {"file_path": "/U/B/x"}), ("Grep", {"path": "/U/B"}), ("Glob", {"path": "/U/B"}),
                          ("read", {"path": "/U/B/x"}), ("Bash", {"command": "cat /U/B/x"})):
            self.assertEqual(t(name, inp), [], name)

    def test_windows_command_path_outside_repo_is_home(self):
        # ntpath on any OS: a slash-form C:/ word stays absolute; the unquoted native form turns drive-relative.
        fake = types.SimpleNamespace(isabs=ntpath.isabs, normpath=ntpath.normpath, join=ntpath.join,
                                     basename=ntpath.basename, dirname=ntpath.dirname, isdir=lambda p: False)
        home, ra = "C:\\Users\\me", "C:\\Users\\me\\ra"
        for mod, name, val in ((ws, "os", types.SimpleNamespace(path=fake)), (wr, "os", types.SimpleNamespace(path=fake)),
                               (gi, "_HOME", home), (gi, "_PATH_RE", gi._path_re("C:\\Users", win=True)),
                               (gi, "_git_root", {home: home, ra: ra}.get)):
            self.addCleanup(setattr, mod, name, getattr(mod, name))
            setattr(mod, name, val)
        self.assertEqual(wr.write_targets("touch %s/f" % home.replace("\\", "/"), ra), [home + "\\f"])
        self.assertEqual(wr._root_of(home + "\\f"), "")                      # the home repo is dropped
        native = wr.write_targets("touch %s\\f" % home, ra)
        self.assertEqual([wr._root_of(p) for p in native], [ra])             # the trap: it landed inside ra

    def test_ignore_check_keys_use_slash_on_windows(self):
        # ntpath relpath gives 'arch\\n.json'; git check-ignore prints 'arch/n.json' on Windows, so the key must match it.
        root, p = "C:\\r", "C:\\r\\arch\\n.json"
        self.addCleanup(setattr, wr, "os", wr.os)
        wr.os = types.SimpleNamespace(sep="\\", path=types.SimpleNamespace(relpath=ntpath.relpath, isdir=lambda q: False))
        asked = []

        def run(cwd, argv, *a, **k):
            asked.append(argv[2:])
            return types.SimpleNamespace(returncode=0, stdout="arch/n.json\n")
        self.addCleanup(setattr, gi, "_git_run", gi._git_run)
        gi._git_run = run
        self.addCleanup(setattr, wr, "_WR_IGN", wr._WR_IGN)
        wr._WR_IGN = wr.BoundedMemo(64)
        self.assertEqual(wr._ignored(root, [p]), {p})
        self.assertEqual(asked, [["arch/n.json"]])


class SessionWrepos(unittest.TestCase):
    def patch(self, mod, name, val):
        old = getattr(mod, name)
        setattr(mod, name, val)
        self.addCleanup(setattr, mod, name, old)

    def setUp(self):
        self.base = os.path.realpath(tempfile.mkdtemp(prefix="chouette-wr-"))
        self.addCleanup(shutil.rmtree, self.base, True)
        self.ra, self.rb, self.rc = (os.path.join(self.base, "u", n) for n in ("ra", "rb", "rc"))
        for r in (self.ra, self.rb, self.rc):
            os.makedirs(os.path.join(r, ".git"))
        self.patch(gi, "_HOME", os.path.join(self.base, "u"))
        self.patch(gi, "_PATH_RE", gi._path_re(self.base))   # home parent = the tmp base, never the real one
        self.patch(gi, "_GITROOT", {})
        self.patch(gi, "_GITROOT_MISS", gi.BoundedMemo(gi.GITROOT_MAX))
        self.patch(gi, "_mono", lambda: 100.0)
        self.patch(wr, "_now", lambda: NOW)
        for n in ("_WR_FILE", "_WR_SUBS", "_WR_OUT", "_WR_RP", "_WR_IGN"):
            self.patch(wr, n, wr.BoundedMemo(64))
        self.patch(wr, "_WR_PENDING", {})
        self.patch(wr._WR_BG, "spawn", memo.run_inline)   # the cold scan runs in the caller
        # ⚠a test whose spawn never runs leaves its key in `_on`; later kicks in this process would then skip spawn
        self.patch(wr._WR_BG, "_on", set())
        proj = os.path.join(self.base, "proj")
        os.makedirs(proj)
        self.fp = os.path.join(proj, "s1.jsonl")

    def _line(self, name, inp, cwd=None):
        d = {"type": "assistant", "message": {"content": [{"type": "tool_use", "name": name, "input": inp}]}}
        if cwd:
            d["cwd"] = cwd
        return json.dumps(d) + "\n"

    def _write(self, fp, lines, mt=NOW):
        os.makedirs(os.path.dirname(fp), exist_ok=True)
        with open(fp, "a", encoding="utf-8") as f:
            f.write("".join(lines))
        os.utime(fp, (mt, mt))

    def test_subagent_and_workflow(self):
        self._write(self.fp, [self._line("Read", {"file_path": os.path.join(self.rc, "x")}, self.ra)])
        sub = os.path.join(self.fp[:-6], "subagents", "agent-1.jsonl")
        self._write(sub, [self._line("Bash", {"command": "sed -i s/a/b/ app/x.py"}, self.rb)])
        wf = os.path.join(self.fp[:-6], "subagents", "workflows", "w1", "agent-2.jsonl")
        self._write(wf, [self._line("Edit", {"file_path": os.path.join(self.rc, "y.py")}, self.ra)], NOW - 5)
        got = wr.session_wrepos(self.fp, NOW, self.ra)
        self.assertEqual(got, [self.rb, self.rc])
        self.assertTrue(set(got) <= {self.ra, self.rb, self.rc})

    def test_read_only_session(self):
        self._write(self.fp, [self._line("Read", {"file_path": os.path.join(self.rb, "x")}, self.ra),
                              self._line("Bash", {"command": "git -C %s diff" % self.rb}, self.ra),
                              self._line("Bash", {"command": "echo x > /dev/null; ls"}, self.ra)])
        self.assertEqual(wr.session_wrepos(self.fp, NOW, self.ra), [])

    def test_incremental_append(self):
        self._write(self.fp, [self._line("Bash", {"command": "touch a"}, self.ra)])
        self.assertEqual(wr.session_wrepos(self.fp, NOW, self.ra), [self.ra])
        self._write(self.fp, [self._line("Write", {"file_path": os.path.join(self.rb, "n.py")})], NOW + 1)
        self.assertEqual(wr.session_wrepos(self.fp, NOW + 1, self.ra), [self.rb, self.ra])
        self.assertEqual(wr._WR_FILE.get(self.fp)[1], os.path.getsize(self.fp))   # offset reached the end

    def _call(self, k, ago, cmd, **top):
        return json.dumps(dict({"type": "assistant", "timestamp": _ts(ago), "cwd": self.ra, "message": {"usage": {}, "content": [
            {"type": "tool_use", "id": k, "name": "Bash", "input": {"command": cmd}}]}}, **top)) + "\n"

    def _res(self, k, ago, d, **top):
        return json.dumps(dict({"type": "user", "timestamp": _ts(ago), "message": {"content": [
            {"type": "tool_result", "tool_use_id": k, "content": "ok"}]}, "toolUseResult": {"stdout": "", "bashEditDiff": d}}, **top)) + "\n"

    def _d(self, *rels, **kw):
        ps = [os.path.join(self.ra, r) for r in rels]
        return dict({"files": [{"filePath": p, "hunks": [{"lines": ["+secret"]}]} for p in ps[:5]], "changedFiles": ps, "moreFiles": max(0, len(ps) - 5)}, **kw)

    def _tests(self, mt=NOW):
        for m in (wr._WR_SUBS, wr._WR_OUT):
            m.clear()
        return [(t0 and t0 - NOW, t1 - NOW, p and os.path.relpath(p, self.ra).replace(os.sep, "/"), s)
                for t0, t1, p, s in wr.session_tests(self.fp, self.ra)]

    def test_diff_records_incremental(self):
        self._write(self.fp, [self._call("a", 900, "python3 fix.py")])
        self.assertEqual(self._tests(), [])
        # its result comes in a later scan; a file that is no test, and text that only mentions the key, leave nothing
        self._write(self.fp, [self._res("a", 890, self._d("tests/test_a.py", "src/a.py")),
                              json.dumps({"type": "user", "timestamp": _ts(880), "message": {"content": 'x "bashEditDiff" y'}}) + "\n",
                              self._call("f", 870, "echo 1 > tests/test_f.py", forkedFrom={"sessionId": "p"}),
                              self._res("f", 860, self._d("tests/test_f.py"), forkedFrom={"sessionId": "p"})], NOW + 1)
        want = [(-900, -890, "tests/test_a.py", True)]
        self.assertEqual(self._tests(), want)
        self.assertEqual(wr._WR_FILE.get(self.fp)[1], os.path.getsize(self.fp))
        self.assertEqual(self._tests(), want)                 # read once
        with mock.patch.object(wr, "WR_TD_MAX", 3):
            self._write(self.fp, [x for i in range(4) for x in (self._call("c%d" % i, 800 - i, "x"), self._res("c%d" % i, 700 - i, self._d("tests/t%d.py" % i)))], NOW + 2)
            self.assertEqual(self._tests(), [(0.0, -699, "", False), (-798, -698, "tests/t2.py", True), (-797, -697, "tests/t3.py", True)])
        self.assertNotIn("secret", repr(wr._WR_FILE.get(self.fp)))
        with open(self.fp, "w", encoding="utf-8"):
            pass
        self._write(self.fp, [], NOW + 3)
        self.assertEqual(self._tests(), [])                   # rewritten file: read again from the start

    def test_diff_that_is_not_sure(self):
        T = "tests/test_a.py"
        one, blank = (-500, -490, T, False), (-500, -490, "", False)
        for cmd, d, want in (
                ("x", self._d(T, shared=True), [one]), ("x", self._d(T, unavailable=True), [one, blank]), ("x", {"unavailable": True}, [blank]),
                ("x", dict(self._d(T), moreFiles=3), [one[:3] + (True,), blank]), ("x", self._d("src/a.py", shared=True), []),
                ("x", {"paths": [T]}, [blank]), ("x", "?", [blank]), ("x", {"files": "?", "changedFiles": []}, [blank]), ("x", {"files": [], "changedFiles": [T]}, [blank]),
                ("x", dict(self._d(T), moreFiles="2"), [one[:3] + (True,), blank]), ("x", {"files": [], "changedFiles": [], "moreFiles": 0}, []),
                ("git checkout x -- .", self._d(T), [one]), ("cd /x && git -C '/a b' -c k=v stash pop", self._d(T), [one]), ("git --no-pager pull", self._d(T), [one]),
                ("gh pr checkout 12", self._d(T), [one]), ("gh -R o/r pr co 12", self._d(T), [one]), ("cd x && gh pr merge 12 --squash", self._d(T), [one]),
                ("git bisect start", self._d(T), [one]), ("gh pr view 12; echo pr checkout", self._d(T), [one[:3] + (True,)]),
                ("bash <<'EOF'\ngit merge x\nEOF", self._d(T), [one]), ("git add -A && git commit -m 'merge clean'", self._d(T), [one[:3] + (True,)]),
                ("python3 - <<'EOF'\nx = 'git checkout x'\nEOF", self._d(T), [one[:3] + (True,)])):
            wr._WR_FILE.clear()
            if os.path.exists(self.fp):
                os.unlink(self.fp)
            self._write(self.fp, [self._call("a", 500, cmd), self._res("a", 490, d)])
            self.assertEqual(self._tests(), want, (cmd, d))
        self._write(self.fp, [self._res("gone", 400, self._d(T))], NOW + 1)      # when it began is not known
        self.assertEqual(self._tests()[-1], (0.0, -400, T, False))

    def test_diff_changes_lists_every_path(self):
        pend = {}
        call, res = json.loads(self._call("a", 500, "x")), json.loads(self._res("a", 490, self._d("tests/test_a.py", "src/a.py")))
        wr._wait(([], pend), call["message"]["content"][0], NOW - 500, False)
        got = wr.diff_changes(res, res["message"], pend)
        self.assertEqual(got, ("a", NOW - 500, NOW - 490, [os.path.join(self.ra, *p) for p in (("src", "a.py"), ("tests", "test_a.py"))], True, True))
        self.assertEqual(pend, {})
        self.assertEqual(wr.diff_changes(res, res["message"], pend)[1:5:3], (0.0, False))    # its call is not known: not sure
        self.assertIsNone(wr.diff_changes(dict(res, forkedFrom={"sessionId": "p"}), res["message"], pend))
        self.assertIsNone(wr.diff_changes({"toolUseResult": {"stdout": ""}}, {}, pend))
        self._write(self.fp, [self._call("a", 500, "x"), self._res("a", 490, self._d("tests/test_a.py", "src/a.py"))])
        self.assertEqual(self._tests(), [(-500, -490, "tests/test_a.py", True)])            # `session_tests` keeps test files only

    def test_edit_clash(self):
        for edits, want in (((), False), (((100, "b"),), True), (((100, "a"),), False), (((98, "b"),), False), (((99.5, "b"),), True), (((121, "b"),), True), (((121.1, "b"),), False)):
            self.assertIs(wr.edit_clash("a", 100, 120, edits), want, edits)

    def test_named_writes_and_calls_without_a_diff(self):
        self._write(self.fp, [self._call("a", 900, "echo 1 > tests/test_a.py"), self._call("b", 800, "echo 1 > tests/test_a.py; rm -r tests/unit; echo 1 > src/a.py"),
                              self._call("c", 700, "sed -i s/a/b/ src/*.py"), self._call("d", 600, "ls")])
        named = [(-900, -900, "tests/test_a.py", True), (-800, -800, "tests/test_a.py", True), (-800, -800, "tests/unit", False)]
        self.assertEqual(self._tests(), named + [(-700, -700, "", False)])   # still waiting for its result
        self._write(self.fp, [self._call("e%d" % i, 500, "ls") for i in range(wr.WR_PEND_MAX)], NOW + 1)
        self.assertEqual(self._tests(), named + [(-700, -700, "", False)])   # no longer waiting
        self.assertEqual(len(wr._WR_FILE.get(self.fp)[7][1]), wr.WR_PEND_MAX)
        # a result with a diff says which files the glob stood for
        self._write(self.fp, [self._call("g", 400, "sed -i s/a/b/ src/*.py"), self._res("g", 390, self._d("src/a.py"))], NOW + 2)
        self.assertEqual(self._tests(), named + [(-700, -700, "", False)])
        self.assertIsNone(wr.session_tests(self.fp + "x", self.ra))

    def test_git_option_match_stays_linear(self):
        self.assertFalse(wr._moves("gh pr " * 5000))
        for part in ("-C ", "-C -a ", "--git-dir ", "'a' ", "-c 'a' "):
            self.assertFalse(wr._moves("git " + part * 5000 + ";"), part)   # an ambiguous pattern never comes back from this

    def test_cold_scan_pending_is_unknown(self):
        self._write(self.fp, [self._line("Bash", {"command": "touch a"}, self.ra)])
        started = []
        self.patch(wr._WR_BG, "spawn", started.append)   # background thread never runs
        self.patch(wr, "WR_INLINE_MAX", 10)              # the file is above the inline budget
        self.assertIsNone(wr.session_wrepos(self.fp, NOW, self.ra))
        self.assertEqual(wr.merge_written([self.ra], None), ([self.ra], None))
        started[0]()                                      # the scan finishes: the next poll knows
        self.assertEqual(wr.session_wrepos(self.fp, NOW, self.ra), [self.ra])

    def test_hold_queues_until_release(self):
        self._write(self.fp, [self._line("Bash", {"command": "touch a"}, self.ra)])
        self.patch(wr, "WR_INLINE_MAX", 10)
        self.addCleanup(wr._WR_HOLD.clear)
        wr.hold()
        self.assertIsNone(wr.session_wrepos(self.fp, NOW, self.ra))   # queued, not started (spawn is inline here)
        self.assertIn(self.fp, wr._WR_PENDING)
        wr.release()
        self.assertEqual(wr.session_wrepos(self.fp, NOW, self.ra), [self.ra])

    def test_old_subagent_skipped(self):
        self._write(self.fp, [])
        sub = os.path.join(self.fp[:-6], "subagents", "agent-old.jsonl")
        self._write(sub, [self._line("Edit", {"file_path": os.path.join(self.rb, "z")})], NOW - wr.WR_KEEP_S - 10)
        self.assertEqual(wr.session_wrepos(self.fp, NOW, self.ra), [])

    def test_home_and_non_repo_dropped(self):
        os.makedirs(os.path.join(self.base, "u", ".git"))   # dotfiles repo at the user's home
        self._write(self.fp, [self._line("Bash", {"command": "touch %s/f && echo x > /tmp/o.txt" % _sh(gi._HOME)}, self.ra)])
        self.assertEqual(wr.session_wrepos(self.fp, NOW, self.ra), [])

    def test_outside_home_parent_dropped(self):
        other = os.path.realpath(tempfile.mkdtemp(prefix="chouette-wr-out-"))   # a repo outside the home parent
        self.addCleanup(shutil.rmtree, other, True)
        os.makedirs(os.path.join(other, ".git"))
        self._write(self.fp, [self._line("Edit", {"file_path": os.path.join(other, "f.py")}, self.ra),
                              self._line("Bash", {"command": "mkdir -p /tmp/x && echo y > /tmp/x/f"}, self.ra)])
        self.assertEqual(wr.session_wrepos(self.fp, NOW, self.ra), [])

    def _ignore_repo(self):
        ri = os.path.join(self.base, "u", "ri")
        os.makedirs(os.path.join(ri, "arch"))
        subprocess.run(["git", "init", "-q", ri], check=True, capture_output=True)   # local only
        with open(os.path.join(ri, ".gitignore"), "w", encoding="utf-8") as f:
            f.write("arch/\n")
        return ri

    @unittest.skipUnless(shutil.which("git"), "git not installed")
    def test_ignored_targets_do_not_link(self):
        ri = self._ignore_repo()
        cmd = "mkdir -p {0}/arch/m && cat > {0}/arch/m/brief.json <<'EOF'\n{{}}\nEOF".format(_sh(ri))
        self._write(self.fp, [self._line("Bash", {"command": cmd}, self.ra),
                              self._line("Write", {"file_path": os.path.join(ri, "arch", "n.json")}, self.ra)])
        self.assertEqual(wr.session_wrepos(self.fp, NOW, self.ra), [])          # ignored-only writes
        self._write(self.fp, [self._line("Bash", {"command": "touch %s/src.py" % _sh(ri)}, self.ra)], NOW + 1)
        self.assertEqual(wr.session_wrepos(self.fp, NOW + 1, self.ra), [ri])    # one tracked write links it
        fp2 = os.path.join(os.path.dirname(self.fp), "s2.jsonl")
        self._write(fp2, [self._line("Bash", {"command": "git stash"}, os.path.join(ri, "arch"))])
        self.assertEqual(wr.session_wrepos(fp2, NOW, self.ra), [ri])            # git write in cwd: never checked

    def test_failed_ignore_check_links(self):
        def boom(*a, **k):
            raise subprocess.TimeoutExpired("git", 3)
        self.patch(gi, "_git_run", boom)
        self._write(self.fp, [self._line("Write", {"file_path": os.path.join(self.rb, "arch", "x")}, self.ra)])
        self.assertEqual(wr.session_wrepos(self.fp, NOW, self.ra), [self.rb])


class MergeWritten(unittest.TestCase):
    def setUp(self):
        self.base = os.path.realpath(tempfile.mkdtemp(prefix="chouette-wrm-"))
        self.addCleanup(shutil.rmtree, self.base, True)
        for n, v in (("_WR_RP", wr.BoundedMemo(64)), ("_now", lambda: NOW)):
            self.addCleanup(setattr, wr, n, getattr(wr, n))
            setattr(wr, n, v)

    def test_symlink_keeps_repos_string_and_no_mutation(self):
        real, other = os.path.join(self.base, "real"), os.path.join(self.base, "other")
        os.makedirs(real)
        os.makedirs(other)
        link = os.path.join(self.base, "link")
        os.symlink(real, link)
        repos = [link]
        out, w = wr.merge_written(repos, [real, other])
        self.assertEqual(out, [link, other])
        self.assertEqual(w, [link, other])
        self.assertEqual(repos, [link])                 # input list untouched
        self.assertIs(wr.merge_written(repos, [])[0], repos)
        self.assertEqual(wr.merge_written(repos, [])[1], [])


if __name__ == "__main__":
    unittest.main()
