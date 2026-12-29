"""chouette_cli.py setup-claude --write: confirm, backup, idempotent hook merge, plugin skip, symlink refusal, MCP argv."""
import contextlib
import glob
import io
import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from unittest import mock

from tests._cli import fresh

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
cli = fresh()

PY = "/x/python3"


class SetupWrite(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.mkdtemp()
        self.path = os.path.join(self.home, "settings.json")
        self.calls = []
        self.registered = False

    def tearDown(self):
        shutil.rmtree(self.home, ignore_errors=True)

    def fake_run(self, argv, **k):
        self.calls.append(list(argv))
        rc = 0 if argv[1:3] != ["mcp", "get"] or self.registered else 1
        return subprocess.CompletedProcess(argv, rc)

    def run_write(self, yes=True, tty=False, answer="n", claude="/bin/claude", python=PY):
        out = io.StringIO()
        with mock.patch.object(cli, "claude_home", lambda: self.home), \
                mock.patch.object(cli, "_which", lambda n: claude), \
                mock.patch.object(cli, "_sub_run", self.fake_run), \
                mock.patch.object(cli, "_isatty", lambda: tty), \
                mock.patch.object(cli, "_input", mock.Mock(side_effect=[answer])), \
                mock.patch.object(cli, "_now", lambda: 0), \
                mock.patch.dict(os.environ, {"LANG": "en_US.UTF-8"}), \
                contextlib.redirect_stdout(out):
            rc = cli.cmd_setup_write(python, yes)
        return rc, out.getvalue()

    def put(self, text):
        with open(self.path, "w", encoding="utf-8") as f:
            f.write(text)

    def read(self):
        with open(self.path, encoding="utf-8") as f:
            return f.read()

    def baks(self):
        return glob.glob(self.path + ".bak-*")

    def adds(self):
        return [c for c in self.calls if c[1:3] == ["mcp", "add"]]

    def test_merge_backup_keeps_other_keys_and_is_idempotent(self):
        self.put('{\n    "model": "x",\n    "hooks": {"Stop": [{"hooks": [{"type": "command", "command": "mine"}]}]},\n'
                 '    "zeta": [1, 2]\n}\n')
        rc, out = self.run_write()
        self.assertEqual(rc, 0, out)
        self.assertNotIn("runs twice", out)                              # no plugin row, no note
        self.assertIn("+++", out)
        text = self.read()
        obj = json.loads(text)
        self.assertEqual(list(obj), ["model", "hooks", "zeta"])          # key order kept
        self.assertEqual((obj["model"], obj["zeta"]), ("x", [1, 2]))
        self.assertTrue(text.startswith('{\n    "model"'))               # file's indent kept
        self.assertEqual(obj["hooks"]["Stop"][0], {"hooks": [{"type": "command", "command": "mine"}]})
        rows = cli._hook_rows(obj["hooks"])
        for row in cli._hook_rows(cli.setup_hooks(PY)["hooks"]):
            self.assertEqual(rows.count(row), 1, row)
        self.assertEqual(len(self.baks()), 1)
        self.assertEqual(len(self.adds()), 1)
        # re-run: nothing changes, no new backup, MCP already registered
        self.registered = True
        self.calls = []
        rc, out = self.run_write()
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.read(), text)
        self.assertEqual(len(self.baks()), 1)
        self.assertEqual(self.adds(), [])
        self.assertIn("Nothing to change", out)

    def rows(self):
        return sorted(cli._hook_rows(json.loads(self.read())["hooks"]), key=str)

    def want(self):
        return sorted(cli._hook_rows(cli.setup_hooks(PY)["hooks"]), key=str)

    def test_fresh_home_gets_the_plugin_set_per_matcher(self):
        self.assertEqual(self.run_write()[0], 0)
        self.assertEqual(self.rows(), self.want())
        with open(os.path.join(ROOT, "plugin", "hooks", "hooks.json"), encoding="utf-8") as f:
            plug = cli._hook_rows(json.load(f)["hooks"])
        name = re.compile(r"([\w.-]+\.py)\W*$")
        self.assertEqual(sorted((e, str(m), name.search(c).group(1)) for e, m, c in self.rows()),
                         sorted((e, str(m), name.search(c).group(1)) for e, m, c in plug))

    def test_file_of_the_old_version_gets_the_missing_entries_once(self):
        old = {}
        for ev, groups in cli.setup_hooks(PY)["hooks"].items():      # the old rule: a command once per event, whatever the matcher
            seen = set()
            for g in groups:
                new = [h for h in g["hooks"] if h["command"] not in seen]
                seen |= {h["command"] for h in new}
                old.setdefault(ev, []).extend([dict(g, hooks=new)] if new else [])
        want = cli.setup_hooks(PY)["hooks"]
        self.assertEqual(len(self.want()) - len(cli._hook_rows(old)), 3)
        self.assertEqual(cli.missing_hook_scripts({"hooks": old}, want), ["pl_flow.py", "pl_mark.py"])
        self.put(json.dumps({"hooks": old}, indent=2) + "\n")
        self.assertEqual(self.run_write()[0], 0)
        self.assertEqual(self.rows(), self.want())
        self.assertEqual(cli.missing_hook_scripts(json.loads(self.read()), want), [])
        text = self.read()
        self.run_write()
        self.assertEqual(self.read(), text)

    def test_older_file_gets_subagent_start_once(self):
        """R3: a second `--write` after the update adds that one entry, a third adds nothing."""
        want = cli.setup_hooks(PY)["hooks"]
        old = {ev: gs for ev, gs in want.items() if ev != "SubagentStart"}
        self.assertEqual(cli.missing_hook_scripts({"hooks": old}, want), ["subagent_brief.py"])
        self.put(json.dumps({"hooks": old}, indent=2) + "\n")
        self.assertEqual(self.run_write()[0], 0)
        new = json.loads(self.read())["hooks"]
        self.assertEqual(new.pop("SubagentStart"), want["SubagentStart"])
        self.assertEqual(new, old)
        text = self.read()
        self.assertEqual(self.run_write()[0], 0)
        self.assertEqual(self.read(), text)

    def test_our_command_under_a_wider_matcher_is_not_added_again(self):
        mine = [h for g in cli.setup_hooks(PY)["hooks"]["PreToolUse"] for h in g["hooks"] if "pl_flow.py" in h["command"]][:1]
        for group in ({}, {"matcher": ""}, {"matcher": "*"}):
            self.put(json.dumps({"hooks": {"PreToolUse": [dict(group, hooks=mine)]}}))
            self.assertEqual(self.run_write()[0], 0)
            self.assertEqual([r for r in self.rows() if r[0] == "PreToolUse" and r[2] == mine[0]["command"]],
                             [("PreToolUse", group.get("matcher"), mine[0]["command"])])
            self.assertEqual(cli.missing_hook_scripts(json.loads(self.read()), cli.setup_hooks(PY)["hooks"]), [])
        for have, want, ok in (("Bash|Edit", "Edit", True), ("Edit", "Edit|Write", False), ("Bash", None, False), (["x"], "Bash", False),
                               ("Ed.*", "Edit", False)):
            self.assertEqual(cli._covers(have, want), ok, (have, want))

    def file(self, *parts):
        p = os.path.join(self.home, *parts)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        open(p, "w", encoding="utf-8").close()
        return p

    def clone(self, name="clone b", tree=True):
        """Another copy with every hook script; without `tree` just a folder of files with the same names."""
        d = os.path.join(self.home, name)
        for n in {cli._script_name(c) for _e, _m, c in cli._hook_rows(cli.setup_hooks(PY)["hooks"])}:
            self.file(name, "hooks", n)
        self.file(name, "plugin", "hooks", "hooks.json")
        shutil.copy(os.path.join(ROOT, "plugin", "hooks", "hooks.json"), os.path.join(d, "plugin", "hooks"))
        if tree:
            self.file(name, "chouette_cli.py")
        return d

    def held(self, out):
        return [ln for ln in out.splitlines() if "already run from the Chouette in" in ln]

    def test_hooks_of_another_clone_or_python_are_not_added_again(self):
        """R1: 24 entries stay 24, whichever of clone and Python differs; the folder, the Python and the switch are named."""
        py1, py2 = self.file("py one", "python3"), self.file("py2", "python3")
        for code, py in ((self.clone(), py1), (self.clone(), py2), (ROOT, py1)):
            text = json.dumps({"hooks": cli.setup_hooks(py, code)["hooks"]}, indent=2) + "\n"
            self.put(text)
            rc, out = self.run_write(python=py2)
            self.assertEqual((rc, self.read(), self.baks()), (0, text, []), out)
            line, = self.held(out)
            for s in ("Hooks: %d " % len(self.want()), code, py, py2, "setup-claude --remove`, then", "setup-claude --write`"):
                self.assertIn(s, line)

    def test_hooks_an_older_clone_lacks_are_still_added(self):
        """R3: only what the other copy runs under a covering matcher is left out."""
        py, code = self.file("py", "python3"), self.clone()
        old = cli.setup_hooks(py, code)["hooks"]
        for ev in ("PreCompact", "PostCompact"):
            del old[ev]
        old["PreToolUse"] = [g for g in old["PreToolUse"] if g.get("matcher") != "Bash"]
        self.put(json.dumps({"hooks": old}))
        self.assertEqual(self.run_write()[0], 0)
        new = [(e, m, cli._script_name(c)) for e, m, c in self.rows() if c.startswith(cli._shq(PY))]
        self.assertEqual(new, [("PostCompact", None, "compact_mark.py"), ("PreCompact", None, "compact_mark.py")] +
                         [("PreToolUse", "Bash", n) for n in ("ev_hook.py", "pl_flow.py", "pl_mark.py")])

    def test_entry_that_is_not_surely_a_running_chouette_hook_keeps_nothing_out(self):
        """R2, R3: another tool's file of the same name, an unreadable command, an `if`, a deleted clone, a deleted Python."""
        py, code = self.file("py", "python3"), self.clone()
        ours = os.path.join(code, "hooks", "ev_hook.py")
        q = cli._shq
        for h in ({"command": "%s %s" % (q(py), q(os.path.join(self.clone("other tool", tree=False), "hooks", "ev_hook.py")))},
                  {"command": "%s $X/hooks/ev_hook.py" % q(py)},
                  {"command": "%s %s && other" % (q(py), q(ours))},
                  {"command": "%s %s" % (q(py), q(ours)), "if": "Bash(git *)"},
                  {"command": "%s %s" % (q(py), q(os.path.join(self.home, "gone", "hooks", "ev_hook.py")))},
                  {"command": "%s %s" % (q(os.path.join(self.home, "gone", "python3")), q(ours))}):
            entry = {"matcher": "Bash", "hooks": [dict(h, type="command")]}
            self.put(json.dumps({"hooks": {"PreToolUse": [entry]}}))
            rc, out = self.run_write()
            self.assertEqual((rc, self.held(out)), (0, []), h)
            self.assertEqual(json.loads(self.read())["hooks"]["PreToolUse"][0], entry)      # never edited
            self.assertEqual(self.rows().count(next(r for r in self.want() if r[:2] == ("PreToolUse", "Bash") and "ev_hook" in r[2])), 1, h)

    def test_held_line_prints_no_env_value(self):
        py, code = self.file("py", "python3"), self.clone()
        cmd = "K=s3cret %s %s" % (cli._shq(py), cli._shq(os.path.join(code, "hooks", "ev_hook.py")))
        self.put(json.dumps({"hooks": {"PostToolUse": [{"hooks": [{"type": "command", "command": cmd}]}]}}))
        line, = self.held(self.run_write()[1])
        self.assertIn(py, line)
        self.assertNotIn("s3cret", line)

    def test_mcp_line_names_another_clone(self):
        self.registered = True
        for code, other in ((self.clone(), True), (ROOT, False)):
            p = os.path.join(code, "mcp", "chouette_mcp.py")
            if other:
                self.file(os.path.relpath(p, self.home))
            with open(os.path.join(self.home, ".claude.json"), "w", encoding="utf-8") as f:
                json.dump({"mcpServers": {"chouette": {"command": "python3", "args": [p]}}}, f)
            line, = [ln for ln in self.run_write()[1].splitlines() if ln.startswith("MCP:")]
            self.assertEqual((p in line, "already registered" in line), (other, True), line)

    def test_bytes_outside_hooks_stay_identical(self):
        mine = b'"hooks": {"Stop": [{"hooks": [{"type": "command", "command": "mine"}]}]}'
        for raw, keep in ((b'{ "a":1,\r\n   "b" : "\\u00e9\\/x",\r\n\t' + mine + b',\r\n "z": [1,2 , 3] }', mine),
                          (b'\xef\xbb\xbf{\n "b": "\\u00e9",\n "z": 1e3\n}\n\n', None),
                          (b'{"z":1.0}', None)):
            with open(self.path, "wb") as f:
                f.write(raw)
            rc, out = self.run_write()
            self.assertEqual(rc, 0, out)
            with open(self.path, "rb") as f:
                new = f.read()
            head, tail = raw.split(keep) if keep else (raw[:raw.rindex(b"\n}")] if b"\n}" in raw else raw[:-1], raw[raw.index(b"}") - (b"\n}" in raw):])
            self.assertTrue(new.startswith(head) and new.endswith(tail), new[:80])
            self.assertIn("pl_flow.py", json.loads(new.decode("utf-8-sig"))["hooks"]["PreToolUse"][0]["hooks"][1]["command"])
            if b"\r\n" in raw:
                self.assertEqual(new.count(b"\n"), new.count(b"\r\n"))
            with open(self.baks()[0], "rb") as f:
                self.assertEqual(f.read(), raw)
            os.remove(self.baks()[0])

    def refused(self, text, word):
        self.calls = []
        self.put(text)
        rc, out = self.run_write()
        self.assertEqual((rc, self.read(), self.baks(), self.calls), (1, text, [], []), out)
        self.assertIn(word, out)
        self.assertEqual(len(out.strip().splitlines()), 1, out)

    def test_repeated_keys_are_refused(self):
        self.refused('{"hooks": {"Stop": [], "Stop": []}}', "repeated key")
        self.refused('{"hooks": {}, "a": 1, "hooks": {}}', "repeated key")

    def test_wrong_hooks_shape_is_refused(self):
        for text in ('{"hooks": []}', '{"hooks": "x"}', '{"hooks": null}', '{"hooks": {"Stop": {"a": 1}}}', '{"hooks": {"Stop": null}}'):
            self.refused(text, "must be an object whose events are all lists")

    def test_lone_surrogate_is_refused(self):
        self.refused('{"a": "\\ud800"}', "edited safely")
        self.refused('{"hooks": {"Stop": [{"matcher": "\\ud800", "hooks": []}]}}', "edited safely")

    def test_ctrl_d_and_ctrl_c_cancel(self):
        for exc in (EOFError, KeyboardInterrupt):
            self.put('{"a": 1}\n')
            rc, out = self.run_write(yes=False, tty=True, answer=exc)
            self.assertEqual((rc, self.read(), self.baks(), self.adds()), (1, '{"a": 1}\n', [], []))
            self.assertIn("Cancelled", out)

    def test_file_changed_while_asking_is_left_alone(self):
        for before, after in (('{"a": 1}\n', '{"a": 2}\n'), (None, '{"a": 2}\n')):
            if before:
                self.put(before)
            else:
                os.remove(self.path)
            with mock.patch.object(cli, "_hooks_diff", lambda *a: self.put(after) or ""):     # another program writes after the preview read
                rc, out = self.run_write()
            self.assertEqual((rc, self.read(), self.baks(), self.adds()), (1, after, [], []))
            self.assertIn("changed after the preview", out)

    def test_write_error_is_one_line_and_registers_nothing(self):
        def deny(*a, **k):
            raise PermissionError(13, "Permission denied")
        for text, name in (('{"a": 1}\n', "copy2"), (None, "mkstemp")):
            if text:
                self.put(text)
            else:
                os.remove(self.path)
            with mock.patch.object(cli.shutil if name == "copy2" else cli.tempfile, name, deny):
                rc, out = self.run_write()
            self.assertEqual((rc, self.baks(), self.adds()), (1, [], []))
            self.assertIn("Could not write %s: Permission denied" % self.path, out)
            self.assertEqual(self.read() if text else os.path.exists(self.path), text or False)

    def test_deleted_clone_is_said_before_asking(self):
        gone = os.path.join(self.home, "old clone", "hooks", "pl_flow.py")
        self.put(json.dumps({"hooks": {"UserPromptSubmit": [{"hooks": [{"type": "command", "command": 'python3 "%s"' % gone}]}]}}))
        with open(os.path.join(self.home, ".claude.json"), "w", encoding="utf-8") as f:
            json.dump({"mcpServers": {"chouette": {"command": "python3", "args": [os.path.join(self.home, "old", "mcp", "chouette_mcp.py")]}}}, f)
        rc, out = self.run_write(yes=False, tty=True, answer="n")
        self.assertEqual(rc, 1)
        warn = [ln for ln in out.splitlines() if ln.startswith("Warning:")]
        self.assertEqual(len(warn), 2, out)
        self.assertTrue(all("setup-claude --remove" in ln for ln in warn))
        self.assertIn(gone, warn[0])
        self.assertIn("chouette_mcp.py", warn[1])

    def test_preview_hides_values_outside_hooks(self):
        """Any layout: `env` strings never reach the terminal; the added hooks do."""
        d = {"env": {"K": "s3cret-value"}, "hooks": {"Stop": [{"hooks": [{"type": "command", "command": "mine"}]}]}, "z": "s3cret-too"}
        half = '{"env": {"K": "s3cret-value"}, "hooks": {\n  "Stop": []\n}, "z": "s3cret-too"}\n'
        for text in (json.dumps(d), json.dumps(d, indent=2) + "\n", json.dumps(d, indent="\t").replace("\n", "\r\n"), half):
            self.put(text)
            rc, out = self.run_write()
            self.assertEqual(rc, 0, out)
            self.assertNotIn("s3cret", out)
            self.assertIn("mailbox_stop.py", out)
            self.assertEqual(json.loads(self.read())["env"], d["env"])

    def test_plugin_installed_adds_no_hooks(self):
        ip = os.path.join(self.home, "plugins", "cache", "chouette")
        os.makedirs(ip)
        with open(os.path.join(self.home, "plugins", "installed_plugins.json"), "w", encoding="utf-8") as f:
            json.dump({"plugins": {"chouette@chouette": [{"installPath": ip}]}}, f)
        self.put('{"a": 1}\n')
        rc, out = self.run_write()
        self.assertEqual(rc, 0, out)
        self.assertEqual(self.read(), '{"a": 1}\n')
        self.assertEqual(self.baks(), [])
        self.assertIn("plugin is installed", out)
        self.assertIn("claude mcp remove chouette -s user", out)
        self.assertEqual(self.calls, [])                     # the plugin ships the MCP server: no second one

    def test_plugin_scope(self):
        ip = os.path.join(self.home, "plug")
        os.makedirs(ip)
        os.makedirs(os.path.join(self.home, "plugins"))
        for scopes, want in ((("user",), True), (("managed",), True), ((None,), True), (("other",), True),
                             (("project",), False), (("local",), False), (("project", "user"), True)):
            insts = [dict({"installPath": ip}, **({"scope": s} if s else {})) for s in scopes]
            with open(os.path.join(self.home, "plugins", "installed_plugins.json"), "w", encoding="utf-8") as f:
                json.dump({"version": 2, "plugins": {"chouette@m": insts}}, f)
            self.assertEqual(cli.plugin_installed(self.home), want, scopes)

    def test_plugin_of_one_project_still_writes_hooks(self):
        ip = os.path.join(self.home, "plug")
        os.makedirs(ip)
        os.makedirs(os.path.join(self.home, "plugins"))
        with open(os.path.join(self.home, "plugins", "installed_plugins.json"), "w", encoding="utf-8") as f:
            json.dump({"plugins": {"chouette@m": [{"installPath": ip, "scope": "project"}]}}, f)
        self.put('{"a": 1}\n')
        asked = []
        with mock.patch("builtins.print", side_effect=lambda *a, **k: asked.append(" ".join(map(str, a)))):
            self.assertEqual(self.run_write(yes=False, tty=True, answer="n")[0], 1)
        note = [i for i, s in enumerate(asked) if "every hook runs twice there" in s]
        self.assertEqual(len(note), 1)
        self.assertLess(note[0], [i for i, s in enumerate(asked) if "Cancelled" in s][0])    # said before the answer
        self.assertEqual(self.run_write()[0], 0)
        self.assertIn("hooks", json.loads(self.read()))

    def test_plugin_disabled_still_adds_hooks(self):
        ip = os.path.join(self.home, "plug")
        os.makedirs(ip)
        os.makedirs(os.path.join(self.home, "plugins"))
        with open(os.path.join(self.home, "plugins", "installed_plugins.json"), "w", encoding="utf-8") as f:
            json.dump({"plugins": {"chouette@m": [{"installPath": ip}]}}, f)
        self.put('{"enabledPlugins": {"chouette@m": false}}\n')
        self.assertFalse(cli.plugin_installed(self.home))

    def test_non_tty_without_yes_writes_nothing(self):
        self.put('{"a": 1}\n')
        rc, out = self.run_write(yes=False, tty=False)
        self.assertNotEqual(rc, 0)
        self.assertEqual(self.read(), '{"a": 1}\n')
        self.assertEqual(self.baks(), [])
        self.assertEqual(self.adds(), [])
        self.assertIn("--yes", out)

    def test_tty_answer_no_cancels(self):
        self.put('{"a": 1}\n')
        rc, _ = self.run_write(yes=False, tty=True, answer="n")
        self.assertNotEqual(rc, 0)
        self.assertEqual(self.read(), '{"a": 1}\n')
        self.assertEqual(self.adds(), [])
        rc, _ = self.run_write(yes=False, tty=True, answer="y")
        self.assertEqual(rc, 0)
        self.assertIn("hooks", json.loads(self.read()))

    @unittest.skipUnless(hasattr(os, "symlink"), "symlinks")
    def test_symlink_refused(self):
        real = os.path.join(self.home, "real.json")
        with open(real, "w", encoding="utf-8") as f:
            f.write("{}\n")
        try:
            os.symlink(real, self.path)
        except OSError:
            self.skipTest("no symlink permission")
        rc, out = self.run_write()
        self.assertEqual(rc, 1)
        self.assertIn("symlink", out)
        with open(real, encoding="utf-8") as f:
            self.assertEqual(f.read(), "{}\n")
        self.assertEqual(self.calls, [])

    def test_invalid_json_refused(self):
        for bad in ('{"a": ', "[1, 2]\n"):
            self.put(bad)
            rc, out = self.run_write()
            self.assertEqual(rc, 1)
            self.assertIn("not a valid JSON object", out)
            self.assertEqual(self.read(), bad)
        self.assertEqual(self.calls, [])

    def test_missing_settings_created_without_backup(self):
        rc, _ = self.run_write()
        self.assertEqual(rc, 0)
        self.assertIn("hooks", json.loads(self.read()))
        self.assertEqual(self.baks(), [])

    def test_no_claude_on_path_prints_command(self):
        self.put('{"a": 1}\n')
        rc, out = self.run_write(claude=None)
        self.assertEqual(rc, 1)
        self.assertIn("not on PATH", out)
        line = out.split("not on PATH", 1)[1].splitlines()[1].strip()
        # Windows quotes every arg ("claude" "mcp" ...); compare unquoted tokens so both OSes check the same argv
        self.assertEqual([a.strip("\"'") for a in line.split()][:6], ["claude", "mcp", "add", "--scope", "user", "chouette"])
        self.assertEqual(line, cli._argv_text(cli.mcp_add_argv("claude", PY)))
        self.assertEqual(self.calls, [])
        self.assertIn("hooks", json.loads(self.read()))      # hooks still written

    def test_mcp_argv(self):
        mcp = os.path.join(cli.CODE_DIR, "mcp", "chouette_mcp.py")
        self.assertEqual(cli.mcp_add_argv("claude", PY, win=False),
                         ["claude", "mcp", "add", "--scope", "user", "chouette", "--", PY, mcp])
        w = cli.mcp_add_argv("claude", PY, win=True)
        self.assertEqual(w[5], "chouette")                    # name before the variadic -e
        self.assertEqual(w[6:10], ["-e", "PYTHONUTF8=1", "-e", "PYTHONIOENCODING=utf-8"])
        self.assertEqual(w[-3:], ["--", PY, mcp])

    def test_main_routes_write(self):
        with mock.patch.object(cli, "cmd_setup_write", lambda py, yes: 7 if yes else 8):
            self.assertEqual(cli.main(["setup-claude", "--write", "--yes"]), 7)
            self.assertEqual(cli.main(["setup-claude", "--write"]), 8)


if __name__ == "__main__":
    unittest.main()
