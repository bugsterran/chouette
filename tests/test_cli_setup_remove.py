"""`setup-claude --remove` (chouette/setup_remove.py, chouette_cli.py): which hooks go, byte safety, MCP per account, what is only named.

⚠Temp homes only: HOME, CHOUETTE_USER_HOME, CLAUDE_CONFIG_DIR, claude_roots.SCAN_HOME, claude_roots.ACCT_DIR,
hook_connect.TRASH_DIR and hook_connect_pi.PI_FILES all point into a tmp dir, and `claude` is a fake that edits the tmp .claude.json files. `Base.go` refuses to run when an account folder or
another CLI's file resolves outside that dir.
"""
import contextlib
import copy
import io
import json
import ntpath
import os
import shutil
import subprocess
import tempfile
import types
import unittest
from unittest import mock

from tests._cli import fresh
from tests._load import ROOT, chouette

SR = chouette("setup_remove")
HC = chouette("hook_connect")
HP = chouette("hook_connect_pi")
HM = chouette("hook_managed")
CR = chouette("claude_roots")
cli = fresh()

PY = "/x/python3"
OWN = os.path.join(ROOT, "hooks")
KNOWN = SR.names(ROOT)
OURS_MCP = {"command": PY, "args": ["/x/mcp/chouette_mcp.py"]}


def _h(path, py=PY, tail="", **kw):
    return dict({"type": "command", "command": "%s %s%s" % (py, cli._shq(path), tail)}, **kw)


def _w(p, body):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "wb") as f:
        f.write(body if isinstance(body, bytes) else (body if isinstance(body, str) else json.dumps(body, indent=2)).encode("utf-8"))


def _b(p):
    with open(p, "rb") as f:
        return f.read()


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="chouette-sr-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.home = os.path.join(self.tmp, "home")
        self.main = os.path.join(self.home, ".claude")
        self.trash = os.path.join(self.tmp, "trash")
        self.us = os.path.join(self.main, "settings.json")
        self.gone = os.path.join(self.tmp, "old clone", "hooks")       # never created
        self.pi = {"mcp": os.path.join(self.home, ".pi", "agent", "mcp.json"),
                   "ts": os.path.join(self.home, ".pi", "agent", "extensions", "chouette.ts")}
        os.makedirs(os.path.join(self.main, "projects"))
        env = {"HOME": self.home, "USERPROFILE": self.home, "CHOUETTE_USER_HOME": self.home, "LANG": "en_US.UTF-8",
               "CODEX_HOME": os.path.join(self.home, ".codex")}
        self.calls = []
        for p in (mock.patch.dict(os.environ, env), mock.patch.object(CR, "SCAN_HOME", self.home),
                  mock.patch.object(CR, "ACCT_DIR", os.path.join(self.tmp, "acct")), mock.patch.object(HC, "TRASH_DIR", self.trash),
                  mock.patch.object(HC, "_strftime", lambda fmt: "20261228-120000"), mock.patch.object(HP, "PI_FILES", self.pi)):
            p.start()
            self.addCleanup(p.stop)
        for k in ("CLAUDE_CONFIG_DIR", "GEMINI_CLI_HOME", "COPILOT_HOME"):
            os.environ.pop(k, None)
        CR.reset()
        self.addCleanup(CR.reset)

    def claude(self, argv, **k):
        """Fake `claude mcp remove`: drops the server from the file the real one would read."""
        d = k["env"].get("CLAUDE_CONFIG_DIR")
        self.calls.append((list(argv[1:]), d))
        p = os.path.join(d, ".claude.json") if d else os.path.join(self.home, ".claude.json")
        obj = json.loads(_b(p))
        obj["mcpServers"].pop("chouette")
        _w(p, obj)
        return subprocess.CompletedProcess(argv, 0)

    def go(self, *args, which="/bin/claude", tty=False, answer="n", run=None):
        for p in sum(SR.folders(), []) + list(HC._files().values()):
            self.assertTrue(os.path.realpath(p).startswith(self.tmp + os.sep), "outside the tmp home: " + p)
        out = io.StringIO()
        with mock.patch.object(cli, "_which", lambda n: which), mock.patch.object(cli, "_sub_run", run or self.claude), \
                mock.patch.object(cli, "_isatty", lambda: tty), \
                mock.patch.object(cli, "_input", answer if callable(answer) else lambda p: answer), contextlib.redirect_stdout(out):
            rc = cli.main(["setup-claude"] + list(args or ("--remove", "--yes")))
        return rc, out.getvalue()

    def put(self, hooks, path=None, **other):
        _w(path or self.us, dict(other, hooks=hooks))

    def hooks(self, path=None):
        return json.loads(_b(path or self.us).decode("utf-8-sig"))["hooks"]

    def baks(self):
        return sorted(os.path.join(d, f) for d, _s, fs in os.walk(self.trash) for f in fs)

    def stop(self, *entries):
        return {"Stop": [{"hooks": list(entries)}]}

    def clone(self, name, marker="chouette_cli.py"):
        d = os.path.join(self.tmp, name)
        _w(os.path.join(d, "hooks", "pl_flow.py"), "#\n")
        if marker:
            _w(os.path.join(d, marker), "#\n")
        return os.path.join(d, "hooks", "pl_flow.py")

    def link(self, target, path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        try:
            os.symlink(target, path)
        except (OSError, NotImplementedError):
            self.skipTest("no symlink permission")


class Which(Base):
    def cls(self, cmd, **kw):
        v = SR.classify(dict({"type": "command", "command": cmd}, **kw), KNOWN, OWN)
        return v and v[0]

    def test_names(self):
        self.assertIn("room_auto.py", KNOWN)
        self.assertIn("mailbox_stop.py", KNOWN)
        self.assertNotIn("pl_guard.py", KNOWN)       # a module pl_flow.py loads, never a hook entry

    @unittest.skipIf(os.name == "nt", "POSIX paths")
    def test_where_the_script_is(self):
        """[R1] this install, another clone, a pipx bundle and a missing script are ours; an existing script elsewhere is not."""
        bundle = os.path.join(self.tmp, "site", "chouette", "_bundle", "hooks", "pl_flow.py")
        _w(bundle, "#\n")
        _w(os.path.join(self.tmp, "site", "mailbox_config.py"), "#\n")
        foreign = self.clone("theirs", marker=None)
        link = os.path.join(self.main, "hooks", "pl_flow.py")
        self.link(self.clone("linked"), link)
        for p, want in ((os.path.join(OWN, "pl_flow.py"), "ours"), (self.clone("other clone"), "ours"),
                        (self.clone("cfg", "mailbox_config.py"), "ours"), (bundle, "ours"), (link, "ours"),
                        (os.path.join(self.gone, "pl_flow.py"), "ours"), (foreign, "foreign"),
                        (os.path.join(self.tmp, "gone", "tools", "pl_flow.py"), "foreign")):
            self.assertEqual(self.cls("python3 " + cli._shq(p)), want, p)
        self.assertEqual(self.cls("python3 ~/.claude/hooks/pl_flow.py"), "ours")
        self.assertEqual(self.cls('python3 "$HOME/.claude/hooks/pl_flow.py"'), "ours")

    @unittest.skipIf(os.name == "nt", "POSIX paths")
    def test_command_forms(self):
        """[R1] interpreters, flags and env prefixes are read; what the parser cannot prove is kept and named."""
        s = "/gone/hooks/mailbox_stop.py"
        for cmd, want in (
                ("python3 " + s, "ours"), ("FOO=1 /usr/bin/python3 -u " + s, "ours"), ("/p/.venv/bin/python3.12 " + s, "ours"),
                ("/usr/bin/env python3 " + s, "ours"), (s, "ours"), ("py -3 " + s, "ours"), ("pypy3 " + s, "ours"), ("uv run " + s, "ours"),
                ("/f/python3.13t " + s, "ours"), ("/f/python3.12-dbg " + s, "ours"), ("/f/python3-intel64 -u " + s, "ours"),
                ("/f/python3-mine " + s, "unsure"),
                ("python3 '/gone dir/hooks/mailbox_stop.py' --platform x", "ours"), ("python3 /gone\\ dir/hooks/mailbox_stop.py", "ours"),
                ('sh "/gone/hooks/pyrun.sh" "%s"' % s, "ours"), ("  python3 %s\n" % s, "ours"),
                ("python3 %s && say done" % s, "unsure"), ("python3 %s; true" % s, "unsure"), ("python3 %s | tee x" % s, "unsure"),
                ("python3 %s 2>/dev/null" % s, "unsure"), ("python3 %s\necho hi" % s, "unsure"),
                ("cd /gone && python3 hooks/mailbox_stop.py", "unsure"), ("python3 hooks/mailbox_stop.py", "unsure"),
                ('python3 "$CLAUDE_PROJECT_DIR/hooks/mailbox_stop.py"', "unsure"),
                ("timeout 5 python3 " + s, "unsure"), ("timeout 5 python3 ~/link/mailbox_stop.py", "unsure"),
                ("python3 /me/wrap.py " + s, "unsure"), ("bash " + s, "unsure"), ("python3 -X utf8 " + s, "unsure"),
                ("python3 /gone\0/hooks/mailbox_stop.py", "unsure"),
                ("python3 /Volumes/no-such-disk-x/hooks/mailbox_stop.py", "unsure"),
                ("python3 /me/lint.py mailbox_stop.py", None), ("python3 /gone/hooks/my_mailbox_stop.py", None),
                ("python3 /gone/hooks/mailbox_stop.py.bak", None), ("python3 /me/other.py", None)):
            self.assertEqual(self.cls(cmd), want, cmd)
        self.assertEqual(self.cls("python3", args=[s]), "unsure")
        self.assertIsNone(self.cls("python3 " + s, type="prompt"))
        self.assertEqual(SR.classify({"command": "python3 " + s}, KNOWN, OWN)[0], "ours")      # no type = command

    @unittest.skipIf(os.name == "nt", "POSIX paths")
    def test_plugin_copy_and_letter_case(self):
        """<tree>/plugin/hooks is ours, a plugin/hooks elsewhere is not; …/Hooks/ counts where the disk ignores letter case."""
        for name, marker, want in (("tree", "chouette_cli.py", "ours"), ("other", None, "foreign")):
            self.clone(name, marker)
            p = os.path.join(self.tmp, name, "plugin", "hooks", "pl_flow.py")
            _w(p, "#\n")
            self.assertEqual(self.cls("python3 " + cli._shq(p)), want)
        up = os.path.join(self.tmp, "TREE", "Hooks", "pl_flow.py")
        self.assertEqual(self.cls("python3 " + cli._shq(up)), "ours" if os.path.exists(up) else "foreign")
        # the same on any disk: a folder of another name that samefile calls equal
        same = lambda a, b: os.path.normpath(a).lower() == os.path.normpath(b).lower()   # noqa: E731
        caps = os.path.join(self.tmp, "caps")
        _w(os.path.join(caps, "chouette_cli.py"), "#\n")
        _w(os.path.join(caps, "HOOKS", "pl_flow.py"), "#\n")
        with mock.patch.object(SR.os.path, "samefile", same):
            self.assertEqual(self.cls("python3 " + cli._shq(os.path.join(caps, "HOOKS", "pl_flow.py"))), "ours")

    @unittest.skipIf(os.name == "nt", "POSIX quoting")
    def test_dollar_and_backtick_in_the_path(self):
        """[R1] `--write` single-quotes such a clone path: ours. Bare or in double quotes the shell expands it, so nobody knows the path."""
        for name in ("a$b", "a`id`b", "it's $HOME", "end$"):
            old = os.path.join(self.tmp, name, "hooks", "pl_flow.py")
            self.assertEqual(SR.classify(_h(old), KNOWN, OWN), ("ours", old), name)
            self.assertEqual(self.cls(_h(old, py=cli._shq(os.path.join(self.tmp, name, "venv", "bin", "python3")))["command"]), "ours", name)
            self.assertEqual(self.cls(_h(old, tail=" && say hi")["command"]), "unsure", name)
        self.assertEqual(self.cls("python3 " + cli._shq(self.clone("their$", marker=None))), "foreign")
        for cmd in ('python3 "/gone/a$b/hooks/pl_flow.py"', "python3 /gone/a$b/hooks/pl_flow.py", 'python3 "/gone/`id`/hooks/pl_flow.py"',
                    "python3 $'/gone/a/hooks/pl_flow.py'", "python3 '$HOME/hooks/pl_flow.py'", "python3 \"'/gone/$b'/hooks/pl_flow.py\""):
            self.assertEqual(self.cls(cmd), "unsure", cmd)

    def test_no_permission_is_not_gone(self):
        fake = types.SimpleNamespace(path=os.path, name=os.name, sep=os.sep, stat=mock.Mock(side_effect=PermissionError()))
        with mock.patch.object(SR, "os", fake):
            self.assertEqual(SR._owner(os.path.join(self.gone, "pl_flow.py"), OWN), "unsure")

    def test_windows_command(self):
        """[R1] quoted Windows paths and `py -3`; a Git Bash /c/ path is looked up as C:/ (or a live script would read as gone)."""
        asked = []

        def stat(p):
            asked.append(p)
            raise FileNotFoundError(p)
        fake = types.SimpleNamespace(**{k: getattr(ntpath, k) for k in dir(ntpath) if not k.startswith("__")})
        fake.exists, fake.realpath, fake.expanduser = (lambda p: True), (lambda p: p), (lambda p: p)
        nt = types.SimpleNamespace(name="nt", path=fake, stat=stat, sep="\\")
        with mock.patch.object(HM, "os", types.SimpleNamespace(name="nt", path=ntpath)), mock.patch.object(SR, "os", nt):
            for cmd in (r'"C:\Py 3\python.exe" "C:\a b\hooks\pl_flow.py"', r'py -3 "C:\a b\hooks\pl_flow.py"',
                        r'"C:\Windows\py.exe" -3.12 "C:\a b\hooks\pl_flow.py"', '/usr/bin/python3 "/c/a b/hooks/pl_flow.py"'):
                self.assertEqual(self.cls(cmd), "ours", cmd)
            self.assertEqual(asked[-1], "c:/a b/hooks/pl_flow.py")
            self.assertEqual(self.cls("python3 /home/me/hooks/pl_flow.py"), "unsure")
            fake.exists = lambda p: False       # the drive is not there
            self.assertEqual(self.cls(r'python "E:\x\hooks\pl_flow.py"'), "unsure")


class Remove(Base):
    def test_every_account_and_mixed_groups(self):
        """[R1] primary, a second account and one without projects/; the person's hooks keep their place, a foreign namesake stays."""
        foreign, mine = self.clone("theirs", marker=None), {"type": "command", "command": "mine"}
        work, bare = (os.path.join(self.home, n, "settings.json") for n in (".claude-work", ".claude-bare"))
        os.makedirs(os.path.join(self.home, ".claude-work", "projects"))
        self.put({"Stop": [{"hooks": [_h(os.path.join(OWN, "mailbox_stop.py")), mine, _h(os.path.join(self.gone, "mailbox_wake.py"))]},
                           {"matcher": "x", "hooks": []}],
                  "PreToolUse": [{"matcher": "Bash", "hooks": [_h(os.path.join(self.gone, "pl_flow.py"), onFailure="block")]},
                                 {"matcher": "Bash", "hooks": [_h(foreign)]}],
                  "PreCompact": [{"hooks": [_h(os.path.join(OWN, "compact_mark.py"))]}]})
        self.put(self.stop(_h(self.clone("other clone"))), work)
        self.put(self.stop(_h(os.path.join(self.gone, "pl_flow.py"))), bare)
        rc, out = self.go()
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.hooks(), {"Stop": [{"hooks": [mine]}, {"matcher": "x", "hooks": []}],
                                        "PreToolUse": [{"matcher": "Bash", "hooks": [_h(foreign)]}]})
        self.assertEqual((self.hooks(work), self.hooks(bare)), ({}, {}))
        self.assertIn("not a Chouette hook — PreToolUse: " + foreign, out)
        self.assertEqual(len(self.baks()), 3)
        for p in self.baks():
            self.assertIn(p, out)
        self.assertIn("Restart Claude Code", out)

    def test_subagent_start_is_removed(self):
        """R3"""
        self.assertIn("subagent_brief.py", KNOWN)
        mine = {"type": "command", "command": "mine"}
        self.put({"SubagentStart": [{"hooks": [_h(os.path.join(OWN, "subagent_brief.py"), timeout=5)]}, {"matcher": "Explore", "hooks": [mine]}]})
        rc, out = self.go()
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.hooks(), {"SubagentStart": [{"matcher": "Explore", "hooks": [mine]}]})

    def test_other_bytes_and_backup(self):
        """[R2] odd indentation, CRLF, BOM, key order and non-ASCII outside `hooks` survive byte for byte; the backup is the old file."""
        cmd = json.dumps(_h(os.path.join(self.gone, "pl_flow.py"))["command"])
        head = '{\r\n     "z": "\uac00\\u00e9",\r\n "env" : {"API_TOKEN": "SECRET-x"},\r\n  "hooks": '
        tail = ',\r\n\t"a":[1,\r\n2.50]  }\r\n\r\n'
        for bom in (b"", b"\xef\xbb\xbf"):
            old = bom + (head + '{"Stop": [{"hooks": [{"type": "command", "command": %s}, {"type": "command", "command": "mine"}]}]}'
                         % cmd + tail).encode("utf-8")
            _w(self.us, old)
            n = len(self.baks())
            rc, out = self.go()
            self.assertEqual(rc, 0, out)
            new = _b(self.us)
            self.assertTrue(new.startswith(bom + head.encode("utf-8")) and new.endswith(tail.encode("utf-8")), new)
            self.assertEqual(new.count(b"\n"), new.count(b"\r\n"))
            self.assertEqual(self.hooks(), {"Stop": [{"hooks": [{"type": "command", "command": "mine"}]}]})
            self.assertNotIn("SECRET", out)
            self.assertEqual(len(self.baks()), n + 1)
            self.assertIn(old, [_b(p) for p in self.baks()])

    def test_no_value_outside_hooks_is_printed(self):
        """[R2] one-line, partly minified, lone-CR and U+2028 files: no string or number outside `hooks` reaches the preview."""
        cmd = _h(os.path.join(self.gone, "pl_flow.py"))["command"]
        hooks = json.dumps(self.stop({"type": "command", "command": cmd}, {"type": "command", "command": "mine"}))
        wide = json.dumps(json.loads(hooks), indent=2)
        env = '"env": {"K": "SECRET-1", "N": 424242}'
        layouts = {"one line": '{%s, "hooks": %s, "z": "SECRET-2"}' % (env, hooks), "before": '{%s, "hooks": %s\n}\n' % (env, wide),
                   "after": '{\n"hooks": %s, %s}\n' % (wide, env), "around": '{\n%s,\n"hooks": %s,\n"n": 424242,\n"z": "SECRET-2"}\n' % (env, wide),
                   "cr": '{\r%s,\r"hooks": %s,\r"z": "SECRET-2"\r}\r' % (env, wide.replace("\n", "\r")),
                   "u2028": '{\n"a": "\u2028\u2028",\n%s,\n"hooks": %s,\n"z": "SECRET-2"\n}\n' % (env, wide)}
        for name, text in layouts.items():
            _w(self.us, text)
            rc, out = self.go()
            self.assertEqual((rc, self.hooks()), (0, self.stop({"type": "command", "command": "mine"})), name)
            self.assertNotIn("SECRET", out, name)
            self.assertNotIn("424242", out, name)
            self.assertIn(cmd if name in ("one line", "before", "after") else json.dumps(cmd), out, name)
            self.assertEqual("  - Stop: " in out, name in ("one line", "before", "after"), name)

    def test_recorded_account_folder(self):
        """[R1] a folder only a session record names is cleaned; a record of a missing or empty folder adds nothing; reads are capped."""
        far, empty = os.path.join(self.tmp, "far", "cfg"), os.path.join(self.tmp, "empty")
        os.makedirs(empty)
        self.put(self.stop(_h(os.path.join(self.gone, "pl_flow.py"))), os.path.join(far, "settings.json"))
        _w(os.path.join(far, ".claude.json"), "{}")
        for i, d in enumerate((far, far, empty, os.path.join(self.tmp, "nowhere"), self.main)):
            p = os.path.join(CR.ACCT_DIR, "session-%d" % i)
            _w(p, d + "\n")
            os.utime(p, (1000 - i, 1000 - i))
        self.assertEqual(SR.folders(), ([self.main, far], []))
        rc, out = self.go()
        self.assertEqual((rc, self.hooks(os.path.join(far, "settings.json"))), (0, {}), out)
        self.assertIn("not listed above needs another run with CLAUDE_CONFIG_DIR", out)
        with mock.patch.object(SR, "SR_ACCT_MAX", 3), mock.patch.object(CR, "_acct_rec", side_effect=lambda n: "") as rec:
            SR.folders()
        self.assertEqual(sorted(c.args[0] for c in rec.call_args_list), ["session-0", "session-1", "session-2"])

    def record(self, *dirs):
        for i, d in enumerate(dirs):
            _w(os.path.join(CR.ACCT_DIR, "session-%d" % i), d + "\n")

    def test_recorded_folder_that_is_no_account(self):
        """[R1] a project's .claude (a relative CLAUDE_CONFIG_DIR), a link to one, a folder in a repo and one without its own .claude.json
        are named and never written, `projects/` or not."""
        h = self.stop(_h(os.path.join(self.gone, "pl_flow.py")))
        proj, repo = os.path.join(self.tmp, "proj", ".claude"), os.path.join(self.tmp, "repo")
        gem, link = os.path.join(self.home, ".gemini"), os.path.join(self.tmp, "link")
        os.makedirs(os.path.join(repo, ".git"))
        dirs = [proj, os.path.join(repo, "cfg"), gem]
        for d in dirs:
            self.put(h, os.path.join(d, "settings.json"))
            os.makedirs(os.path.join(d, "projects"))
            if d != gem:
                _w(os.path.join(d, ".claude.json"), {"mcpServers": {"chouette": OURS_MCP}})
        self.link(proj, link)
        self.record(link, *dirs)
        old = [_b(os.path.join(d, "settings.json")) for d in dirs]
        rc, out = self.go()
        self.assertEqual((rc, [_b(os.path.join(d, "settings.json")) for d in dirs], self.baks(), self.calls), (1, old, [], []), out)
        for d in dirs:
            self.assertEqual(out.count("Not an account folder, edit by hand — " + os.path.join(d, "settings.json")), 1, out)
        self.assertIn("  mcpServers: chouette", out)
        self.assertIn("Something is still in place", out)

    def test_other_sources_that_name_a_project(self):
        """[R1] CLAUDE_CONFIG_DIR (relative too), prefs `claude_roots`, the registry and a ~/.claude-* link follow the same rule."""
        proj = os.path.join(self.tmp, "proj", ".claude")
        self.put(self.stop(_h(os.path.join(self.gone, "pl_flow.py"))), os.path.join(proj, "settings.json"))
        _w(os.path.join(proj, ".claude.json"), "{}")
        os.makedirs(os.path.join(proj, "projects"))
        old = _b(os.path.join(proj, "settings.json"))

        def check(why):
            CR.reset()
            rc, out = self.go()
            self.assertEqual((rc, _b(os.path.join(proj, "settings.json")), self.baks()), (1, old, []), why)
            self.assertIn("Not an account folder, edit by hand — ", out, why)
        cwd = os.getcwd()
        self.addCleanup(os.chdir, cwd)
        os.chdir(os.path.dirname(proj))
        for v in (".claude", proj, proj + os.sep):
            os.environ["CLAUDE_CONFIG_DIR"] = v
            check(v)
        del os.environ["CLAUDE_CONFIG_DIR"]
        os.chdir(cwd)
        with mock.patch.object(CR, "effective", lambda k: [{"dir": proj}]):
            check("prefs")
        reg = os.path.join(self.home, ".claude-accounts")
        _w(reg, "account p %s\n" % proj)
        check("registry")
        os.unlink(reg)
        self.link(proj, os.path.join(self.home, ".claude-p"))
        check("link")

    def test_skipped_files_do_not_stop_the_others(self):
        """[R2] broken, symlinked and repeated-key files are named and untouched, rc 1; the next account is still cleaned."""
        h = _h(os.path.join(self.gone, "pl_flow.py"))
        real, link = os.path.join(self.tmp, "dot", "s.json"), os.path.join(self.home, ".claude-link", "settings.json")
        self.put(self.stop(h), real)
        self.link(real, link)
        dup, ok = (os.path.join(self.home, n, "settings.json") for n in (".claude-dup", ".claude-ok"))
        one = json.dumps(self.stop(h)["Stop"])
        _w(self.us, '{"hooks": ')
        _w(dup, '{"hooks": {"Stop": [{"hooks": [{"type": "command", "command": "mine"}]}], "Stop": %s}}' % one)
        self.put(self.stop(h), ok)
        before = [_b(p) for p in (self.us, real, dup)]
        rc, out = self.go()
        self.assertEqual(rc, 1)
        self.assertEqual([_b(p) for p in (self.us, real, dup)], before)
        self.assertTrue(os.path.islink(link))
        for s in (self.us + " is not a valid JSON", link + " is a symlink", dup + " can't be edited safely", "Something is still in place"):
            self.assertIn(s, out)
        self.assertNotIn("Delete the code only after", out)
        self.assertEqual(self.hooks(ok), {})

    def test_link_to_another_account_file(self):
        """The real file is edited even when the primary account only links to it."""
        work = os.path.join(self.home, ".claude-work", "settings.json")
        self.put(self.stop(_h(os.path.join(self.gone, "pl_flow.py"))), work)
        self.link(work, self.us)
        rc, out = self.go()
        self.assertEqual((rc, self.hooks(work), os.path.islink(self.us)), (0, {}, True), out)

    def test_changed_after_the_preview(self):
        """[R2] a file rewritten while the question is open is left alone."""
        self.put(self.stop(_h(os.path.join(self.gone, "pl_flow.py"))))
        new = _b(self.us) + b"\n"

        def answer(_p):
            _w(self.us, new)
            return "y"
        rc, out = self.go("--remove", tty=True, answer=answer)
        self.assertEqual((rc, _b(self.us)), (1, new))
        self.assertIn("changed after the preview", out)

    def test_question(self):
        """[R2] «n», end of input, Ctrl-C and no terminal write nothing; `y` does."""
        self.put(self.stop(_h(os.path.join(self.gone, "pl_flow.py"))))
        _w(os.path.join(self.home, ".claude.json"), {"mcpServers": {"chouette": OURS_MCP}})
        old = _b(self.us)

        def eof(_p):
            raise EOFError

        def ctrl_c(_p):
            raise KeyboardInterrupt
        for kw, msg in (({"tty": True}, "Cancelled"), ({"tty": True, "answer": eof}, "Cancelled"),
                        ({"tty": True, "answer": ctrl_c}, "Cancelled"), ({}, "Add --yes")):
            rc, out = self.go("--remove", **kw)
            self.assertEqual((rc, _b(self.us), self.baks(), self.calls), (1, old, [], []))
            self.assertIn(msg, out)
        self.assertEqual(self.go("--remove", tty=True, answer="y")[0], 0)
        self.assertEqual((self.hooks(), len(self.calls)), ({}, 1))

    def test_usage(self):
        self.put(self.stop(_h(os.path.join(self.gone, "pl_flow.py"))))
        old = _b(self.us)
        for extra in (("--write",), ("--mailbox-mcp", self.tmp), ("--dry-run",)):
            rc, out = self.go("--remove", "--yes", *extra)
            self.assertEqual((rc, _b(self.us)), (2, old))
            self.assertIn("--remove [--yes]", out)

    def test_kept_and_named_by_hand(self):
        """A hook with another command behind it, and one in settings.local.json, stay and make the run incomplete."""
        loc = os.path.join(self.main, "settings.local.json")
        self.put(self.stop(_h(os.path.join(self.gone, "pl_flow.py"), tail=" && say hi")))
        self.put({"PreCompact": [{"hooks": [_h(os.path.join(self.gone, "compact_mark.py"))]}]}, loc)
        old = (_b(self.us), _b(loc))
        rc, out = self.go()
        self.assertEqual((rc, _b(self.us), _b(loc), self.baks()), (1,) + old + ([],))
        self.assertIn("  Stop: pl_flow.py", out)
        self.assertIn("  PreCompact: " + os.path.join(self.gone, "compact_mark.py"), out)
        self.assertIn(loc, out)

    def test_second_run_and_round_trip(self):
        """[R3] a second run has nothing to do; --write -> --remove -> --write gives the first --write's hooks back."""
        _w(self.us, {"model": "x", "hooks": self.stop({"type": "command", "command": "mine"})})
        first = copy.deepcopy(self.hooks())

        def add(argv, **k):
            return subprocess.CompletedProcess(argv, 0)
        with mock.patch.object(cli, "setup_python", lambda: PY), mock.patch.object(cli, "claude_home", lambda: self.main):
            self.assertEqual(self.go("--write", "--yes", run=add)[0], 0)
            wrote = self.hooks()
            self.assertGreater(len(wrote), 5)
            rc, out = self.go()
            self.assertEqual((rc, self.hooks()), (0, first), out)
            n = len(self.baks())
            rc, out = self.go("--remove")       # nothing to do: never a question
            self.assertEqual((rc, len(self.baks())), (0, n))
            self.assertIn("Nothing to remove: ", out)
            self.assertEqual(self.go("--write", "--yes", run=add)[0], 0)
            self.assertEqual(self.hooks(), wrote)


class Mcp(Base):
    def test_per_account_config_dir(self):
        """[R4] ~/.claude runs with CLAUDE_CONFIG_DIR unset (even when the shell sets it), another account with its folder."""
        work = os.path.join(self.home, ".claude-work")
        os.makedirs(os.path.join(work, "projects"))
        for p in (os.path.join(self.home, ".claude.json"), os.path.join(self.main, ".claude.json"), os.path.join(work, ".claude.json")):
            _w(p, {"secret": "SECRET-y", "mcpServers": {"chouette": OURS_MCP, "mine": {}}})
        os.environ["CLAUDE_CONFIG_DIR"] = work
        CR.reset()
        rc, out = self.go()
        self.assertEqual(rc, 0, out)
        rm = ["mcp", "remove", "chouette", "-s", "user"]
        self.assertEqual(self.calls, [(rm, work), (rm, None), (rm, self.main)])
        self.assertNotIn("SECRET", out)
        self.assertEqual(self.go()[0], 0)
        self.assertEqual(len(self.calls), 3)

    def test_foreign_unread_and_failed(self):
        p = os.path.join(self.home, ".claude.json")
        _w(p, {"mcpServers": {"chouette": {"command": "npx", "args": ["other", "--key=SECRET-z"]}}})
        rc, out = self.go()
        self.assertEqual((rc, self.calls), (0, []))
        self.assertIn("is not this tool's server", out)
        self.assertNotIn("SECRET", out)
        _w(p, "{")
        rc, out = self.go()
        self.assertEqual((rc, self.calls), (1, []))
        self.assertIn("cannot read " + p, out)
        _w(p, {"mcpServers": {"chouette": OURS_MCP}})
        for rcode in (0, 3):      # ⚠a 0 that removed nothing is a failure too
            rc, out = self.go(run=lambda argv, **k: subprocess.CompletedProcess(argv, rcode))
            self.assertEqual(rc, 1)
            self.assertIn("claude mcp remove chouette -s user", out.split("removal failed", 1)[1])

    def test_old_name_is_named_with_the_command(self):
        """[R4] a server left under the project's old name: listed per account with the command, never removed, rc 1; a namesake is not ours."""
        work = os.path.join(self.home, ".claude-work", ".claude.json")
        for args, rc_want in ((["/x/mcp/sidereus_mcp.py"], 1), (["/x/mcp/chouette_mcp.py"], 1), (["/x/other.py"], 0)):
            for p in (os.path.join(self.home, ".claude.json"), work):
                _w(p, {"mcpServers": {"sidereus": {"command": PY, "args": args, "env": {"K": "SECRET-o"}}}})
            with mock.patch.object(cli, "IS_WIN", False):
                rc, out = self.go()
                acct = cli._shq(os.path.dirname(work))     # ⚠quoted under the same IS_WIN as the output
            self.assertEqual((rc, self.calls, "Nothing to remove: " in out), (rc_want, [], not rc_want), out)
            self.assertNotIn("SECRET", out)
            left = out.partition("Not removed automatically")[2]
            for s in (work, "    claude mcp remove sidereus -s user\n",
                      "    CLAUDE_CONFIG_DIR=%s claude mcp remove sidereus -s user\n" % acct):
                self.assertEqual(s in left, bool(rc_want), out)

    def test_no_claude_on_path(self):
        """The command to paste, rc 1; the hooks still go."""
        work = os.path.join(self.home, ".claude-work")
        self.put(self.stop(_h(os.path.join(self.gone, "pl_flow.py"))))
        for d in (self.home, work):
            _w(os.path.join(d, ".claude.json"), {"mcpServers": {"chouette": OURS_MCP}})
        rc, out = self.go(which=None)
        self.assertEqual((rc, self.hooks(), self.calls), (1, {}, []))
        with mock.patch.object(cli, "IS_WIN", False):
            lines = [ln.strip() for ln in self.go(which=None)[1].splitlines()]
            self.assertIn("claude mcp remove chouette -s user", lines)
            self.assertIn("CLAUDE_CONFIG_DIR=%s claude mcp remove chouette -s user" % cli._shq(work), lines)
        with mock.patch.object(cli, "IS_WIN", True):
            out = self.go(which=None)[1]
        self.assertIn("$env:CLAUDE_CONFIG_DIR = $null; claude mcp", out)
        self.assertIn("$env:CLAUDE_CONFIG_DIR = '%s'; claude mcp" % work, out)


class Leftovers(Base):
    def test_last_line_waits_for_other_clis(self):
        """[R4] while another CLI's file still runs this code the end says to clean that up first, also when nothing else was found."""
        _w(os.path.join(self.home, ".cursor", "hooks.json"), {"version": 1, "hooks": {"stop": [{"command": "python3 /x/ext-hooks/ext_hook.py cursor"}]}})
        self.put(self.stop(_h(os.path.join(self.gone, "pl_flow.py"))))
        for _run in range(2):
            rc, out = self.go()
            self.assertEqual(rc, 0)
            self.assertTrue(out.splitlines()[-1].startswith("Clean up the other CLIs' files listed above first"), out)
            self.assertNotIn("Delete the code only after that.", out)

    def test_unparsable_pi_config_is_named(self):
        """[R4] a broken pi mcp.json that names our server still holds the end line back."""
        _w(self.pi["mcp"], '{"mcpServers": {"chouette": {"args": ["/x/mcp/chouette_mcp.py"]},}')
        out = self.go()[1]
        self.assertIn("another CLI's file: " + self.pi["mcp"], out)
        self.assertTrue(out.splitlines()[-1].startswith("Clean up the other CLIs' files"), out)
        _w(self.pi["mcp"], "{")
        self.assertNotIn(self.pi["mcp"], self.go()[1])

    def test_mcp_only_entries_of_other_clis_are_named(self):
        """[R4] a hand-added MCP server in the Gemini settings or ~/.cursor/mcp.json, no hooks beside it; another server is not named."""
        gem, cur = os.path.join(self.home, ".gemini", "settings.json"), os.path.join(self.home, ".cursor", "mcp.json")
        for p in (gem, cur):
            _w(p, {"mcpServers": {"x": {"command": "npx", "args": ["SECRET-m"]}}})
        out = self.go()[1]
        self.assertFalse(gem in out or cur in out, out)
        for p in (gem, cur):
            _w(p, {"mcpServers": {"mine": dict(OURS_MCP, env={"K": "SECRET-m"})}})
        old = [_b(p) for p in (gem, cur)]
        rc, out = self.go()
        self.assertEqual((rc, [_b(p) for p in (gem, cur)]), (0, old))
        self.assertTrue(gem in out and cur in out, out)
        self.assertNotIn("SECRET", out)
        self.assertTrue(out.splitlines()[-1].startswith("Clean up the other CLIs' files"), out)

    def test_disabled_plugin_is_named(self):
        ip = os.path.join(self.home, "plug")
        os.makedirs(ip)
        _w(os.path.join(self.main, "plugins", "installed_plugins.json"), {"plugins": {"chouette@chouette": [{"installPath": ip, "scope": "user"}]}})
        self.put({}, enabledPlugins={"chouette@chouette": False})
        self.assertIn("claude plugin uninstall chouette@chouette", self.go()[1])
        self.assertEqual(cli.plugin_scopes(self.main), [])       # doctor and --write still read it as off

    def test_named_and_untouched(self):
        """[R4] plugin, `env` lines and other CLIs' files are named, none is written."""
        ip = os.path.join(self.home, "plug")
        os.makedirs(ip)
        _w(os.path.join(self.main, "plugins", "installed_plugins.json"),
           {"plugins": {"chouette@chouette": [{"installPath": ip, "scope": "user"}, {"installPath": ip, "scope": "project"}]}})
        env = {"MAILBOX_DIR": "/secret/dir", "OTEL_EXPORTER_OTLP_ENDPOINT": "http://127.0.0.1:8799", "OTHER": "SECRET-e"}
        self.put({}, env=env)
        far = os.path.join(self.home, ".claude-far", "settings.json")
        self.put({}, far, env={"OTEL_EXPORTER_OTLP_ENDPOINT": "https://collector.example:4317"})
        cur, cod = os.path.join(self.home, ".cursor", "hooks.json"), os.path.join(self.home, ".codex", "hooks.json")
        _w(cur, {"version": 1, "hooks": {"stop": [{"command": "python3 /x/ext-hooks/ext_hook.py cursor"}]}})
        _w(cod, {"hooks": self.stop({"type": "command", "command": "mine"})})
        _w(self.pi["mcp"], {"mcpServers": {"chouette": OURS_MCP}})
        _w(self.pi["ts"], "//\n")
        files = [self.us, far, cur, cod, self.pi["mcp"], self.pi["ts"]]
        before = [_b(p) for p in files]
        rc, out = self.go()
        self.assertEqual((rc, [_b(p) for p in files], self.calls), (0, before, []), out)
        left = out.split("Not removed automatically", 1)[1]
        for s in ("    claude plugin uninstall chouette@chouette\n", "    claude plugin uninstall chouette@chouette --scope project\n",
                  "    claude plugin marketplace remove chouette\n", "MAILBOX_DIR in " + self.us,
                  "OTEL_EXPORTER_OTLP_ENDPOINT in " + self.us, cur, self.pi["mcp"], self.pi["ts"]):
            self.assertIn(s, left.replace("$env:CLAUDE_CONFIG_DIR = $null; ", ""))
        for s in ("SECRET", "/secret/dir", far, cod):
            self.assertNotIn(s, left)


if __name__ == "__main__":
    unittest.main()
