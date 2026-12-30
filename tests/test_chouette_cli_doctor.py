"""chouette_cli.py doctor: one OK/FAIL line per check, fix on FAIL, exit code, Windows-only lines, Korean output."""
import contextlib
import io
import json
import os
import re
import shutil
import tempfile
import unittest
from unittest import mock

from tests._cli import fresh

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
cli = fresh()

PY = "/x/python3"
EN = {"LANG": "en_US.UTF-8", "LC_ALL": "", "LC_MESSAGES": ""}
KO = {"LANG": "ko_KR.UTF-8", "LC_ALL": "", "LC_MESSAGES": ""}
KEEP = {"MAILBOX_DIR": os.environ["MAILBOX_DIR"]}   # ⚠survives clear=True: without it a first import of chouette.config binds the live data folder


class Doctor(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.mkdtemp()
        self.pyexe = os.path.join(self.home, "python.exe")
        open(self.pyexe, "w", encoding="utf-8").close()

    def tearDown(self):
        shutil.rmtree(self.home, ignore_errors=True)

    def run_doctor(self, tools=("git", "claude"), code=200, plugin=False, win=False, env=None, lang=EN, py3=None,
                   argv0="/repo/chouette_cli.py", ours=True, service=False, port=None):
        def which(n):
            if n == "python3":
                return py3
            return "/bin/" + n if n in tools else None
        out = io.StringIO()
        with mock.patch.object(cli, "claude_home", lambda: self.home), \
                mock.patch.object(cli, "_which", which), \
                mock.patch.object(cli, "answering", lambda p: code), \
                mock.patch.object(cli, "is_ours", lambda p: ours), \
                mock.patch.object(cli, "plugin_installed", lambda h: plugin), \
                mock.patch.object(cli, "configured_port", lambda: 8799), \
                mock.patch.object(cli, "setup_python", lambda: PY), \
                mock.patch.object(cli, "service_installed", lambda: service), \
                mock.patch.object(cli, "service_loaded", lambda: True), \
                mock.patch.object(cli, "service_port", lambda saved=None: 8799), \
                mock.patch.object(cli, "service_script", lambda: None), \
                mock.patch.object(cli, "_service_not_mine", lambda: False), \
                mock.patch.object(cli, "read_pid", lambda: None), \
                mock.patch.object(cli, "service_restart_cmd", lambda: "RESTART-THE-SERVICE"), \
                mock.patch.object(cli, "IS_WIN", win), \
                mock.patch.object(cli.sys, "argv", [argv0]), \
                mock.patch.dict(os.environ, dict(lang, **dict(KEEP, **(env or {}))), clear=True), \
                contextlib.redirect_stdout(out):
            rc = cli.main(["doctor"] + (["--port", str(port)] if port else []))
        return rc, out.getvalue().splitlines()

    def test_all_ok(self):
        rc, lines = self.run_doctor(plugin=True)
        self.assertEqual(rc, 0)
        self.assertEqual(len(lines), 5)
        self.assertTrue(all(ln.startswith("OK ") for ln in lines), lines)
        self.assertNotIn("fix:", "\n".join(lines))

    def test_failures_carry_fix_and_exit_1(self):
        rc, lines = self.run_doctor(tools=("git",), code=0)
        self.assertEqual(rc, 1)
        self.assertEqual(len(lines), 5)
        bad = [ln for ln in lines if ln.startswith("FAIL")]
        self.assertEqual(len(bad), 3, lines)    # claude, hooks, viewer
        self.assertTrue(all(" — fix: " in ln for ln in bad))
        self.assertIn("python3 /repo/chouette_cli.py start", lines[4])
        self.assertIn("setup-claude --write", lines[3])

    def test_manual_hooks_count(self):
        hooks = cli.setup_hooks(PY)["hooks"]
        with open(os.path.join(self.home, "settings.json"), "w", encoding="utf-8") as f:
            json.dump({"hooks": hooks}, f)
        rc, lines = self.run_doctor()
        self.assertEqual(rc, 0)
        self.assertTrue(lines[3].startswith("OK"), lines[3])

    def test_hooks_elsewhere_count_by_basename(self):
        hooks = cli.setup_hooks(PY)["hooks"]
        # ⚠Script name by regex, not rsplit("/"): on Windows the command is `"py" "D:\...\hooks\x.py"`.
        os.mkdir(os.path.join(self.home, "hooks"))
        open(os.path.join(self.home, "mailbox_config.py"), "w", encoding="utf-8").close()      # what makes the folder a Chouette copy
        base = "python3 " + self.home.replace(os.sep, "/") + "/hooks/"
        for n in cli.missing_hook_scripts({}, hooks):      # the scripts exist there: a hook whose file is gone is a FAIL of its own
            open(os.path.join(self.home, "hooks", n), "w", encoding="utf-8").close()
        moved = {ev: [dict(g, hooks=[dict(h, command=base +
                                          re.search(r"([\w.-]+\.py)['\"]?$", h["command"]).group(1))
                                     for h in g["hooks"]]) for g in gs] for ev, gs in hooks.items()}
        self.assertIn(base + "pl_mark.py", [h["command"] for gs in moved.values()
                                                              for g in gs for h in g["hooks"]])
        with open(os.path.join(self.home, "settings.json"), "w", encoding="utf-8") as f:
            json.dump({"hooks": moved}, f)
        self.assertTrue(self.run_doctor()[1][3].startswith("OK"))
        for gs in moved.values():     # drop one script everywhere -> FAIL naming it
            for g in gs:
                g["hooks"] = [h for h in g["hooks"] if not h["command"].endswith("/pl_mark.py")]
        with open(os.path.join(self.home, "settings.json"), "w", encoding="utf-8") as f:
            json.dump({"hooks": moved}, f)
        line = self.run_doctor()[1][3]
        self.assertTrue(line.startswith("FAIL") and "(pl_mark.py)" in line, line)

    def test_someone_elses_script_of_the_same_name_does_not_count(self):
        """Another program's pl_mark.py, live or gone, is not our hook; a path only the shell can read stays counted."""
        hooks = cli.setup_hooks(PY)["hooks"]
        other = os.path.join(self.home, "tools", "pl_mark.py")
        os.mkdir(os.path.dirname(other))
        open(other, "w", encoding="utf-8").close()

        def line(command):
            self.put_settings({"hooks": {ev: [dict(g, hooks=[dict(h, command=command) if "pl_mark.py" in h["command"] else h
                                                             for h in g["hooks"]]) for g in gs] for ev, gs in hooks.items()}})
            return self.run_doctor()[1][3]
        for cmd in ("python3 " + cli._shq(other), "python3 " + cli._shq(os.path.join(self.home, "gone", "pl_mark.py"))):
            got = line(cmd)
            self.assertTrue(got.startswith("FAIL") and "(pl_mark.py)" in got and "setup-claude --write" in got, got)
        self.assertTrue(line("python3 $CHOUETTE_DIR/hooks/pl_mark.py").startswith("OK"))

    def put_settings(self, d, name="settings.json"):
        with open(os.path.join(self.home, name), "w", encoding="utf-8") as f:
            json.dump(d, f)

    def test_script_missing_under_one_matcher_fails(self):
        hooks = cli.setup_hooks(PY)["hooks"]
        hooks["PreToolUse"] = [g for g in hooks["PreToolUse"] if g.get("matcher") != "Task|Agent|SendMessage"]
        self.put_settings({"hooks": hooks})
        line = self.run_doctor()[1][3]
        self.assertTrue(line.startswith("FAIL") and "(pl_flow.py, pl_mark.py)" in line, line)

    def test_missing_subagent_start_is_named(self):
        """R3: a manual setup from before the hook existed."""
        self.put_settings({"hooks": {ev: gs for ev, gs in cli.setup_hooks(PY)["hooks"].items() if ev != "SubagentStart"}})
        rc, lines = self.run_doctor()
        self.assertEqual(rc, 1)
        self.assertTrue(lines[3].startswith("FAIL") and "(subagent_brief.py)" in lines[3] and "setup-claude --write" in lines[3], lines[3])

    def test_hooks_of_a_deleted_clone_fail_and_name_remove(self):
        def moved(code):
            return {ev: [dict(g, hooks=[dict(h, command=h["command"].replace(ROOT, code)) for h in g["hooks"]]) for g in gs]
                    for ev, gs in cli.setup_hooks(PY)["hooks"].items()}
        self.put_settings({"hooks": moved(os.path.join(self.home, "gone-clone"))})
        for plugin in (False, True):      # those entries block prompts with the plugin on as well
            rc, lines = self.run_doctor(plugin=plugin)
            self.assertEqual((rc, len(lines)), (1, 5))
            self.assertTrue(lines[3].startswith("FAIL") and "no longer exist" in lines[3] and "gone-clone" in lines[3], lines[3])
            self.assertIn("setup-claude --remove", lines[3])

    def test_hooks_that_run_twice_fail(self):
        """R4: two Pythons or two copies of one script, or the plugin beside manual hooks; one script under distinct matchers is OK."""
        pys = []
        for n in ("a", "b", "c"):
            os.mkdir(os.path.join(self.home, n))
            pys.append(os.path.join(self.home, n, "python3"))
            open(pys[-1], "w", encoding="utf-8").close()
        sets = [cli.setup_hooks(p)["hooks"] for p in pys]
        n = len(cli._hook_rows(sets[0]))
        for k in (2, 3):
            self.put_settings({"hooks": {ev: [g for s in sets[:k] for g in s[ev]] for ev in sets[0]}})
            rc, lines = self.run_doctor()
            self.assertEqual((rc, len(lines)), (1, 5))
            self.assertTrue(lines[3].startswith("FAIL") and "%d Chouette hook(s) run twice" % n in lines[3], lines[3])
            self.assertIn("setup-claude --remove, then python3 /repo/chouette_cli.py setup-claude --write", lines[3])
        self.put_settings({"hooks": sets[0]})
        self.assertTrue(self.run_doctor()[1][3].startswith("OK"))
        rc, lines = self.run_doctor(plugin=True)
        self.assertTrue(rc == 1 and lines[3].startswith("FAIL") and "%d run twice" % n in lines[3], lines[3])
        self.assertIn("setup-claude --remove", lines[3])
        self.assertNotIn("--write", lines[3])      # the plugin stays, so there is nothing to write

    def test_only_overlapping_matchers_of_one_event_count(self):
        py = os.path.join(self.home, "python3")
        open(py, "w", encoding="utf-8").close()
        cmd = {"command": "%s %s" % (cli._shq(py), cli._shq(os.path.join(ROOT, "hooks", "ev_hook.py")))}
        alt = {"command": "python3 " + cli._shq(os.path.join(ROOT, "hooks", "ev_hook.py"))}
        for ma, mb, second, want in (("Bash", "Edit", alt, 0), ("Bash|Edit", "Edit|Write", alt, 1), ("Bash", None, alt, 1),
                                     ("Ed.*", "Edit", alt, 0), ("Bash", "Bash|Edit", cmd, 0)):
            d = {"hooks": {"PreToolUse": [{"matcher": ma, "hooks": [cmd]}, {"matcher": mb, "hooks": [second]}]}}
            self.assertEqual(cli.doubled_hooks(d), want, (ma, mb))
        self.assertEqual(cli.doubled_hooks({"hooks": {"PreToolUse": [{"hooks": [cmd]}], "PostToolUse": [{"hooks": [alt]}]}}), 0)
        for bad in (None, [], {"hooks": []}, {"hooks": {"Stop": {"a": 1}}}):
            self.assertEqual(cli.doubled_hooks(bad), 0)

    def test_mcp_server_of_a_deleted_clone(self):
        def entry(p):
            return {"mcpServers": {"chouette": {"command": "python3", "args": [p]}}}
        self.put_settings(entry(os.path.join(self.home, "gone-clone", "mcp", "chouette_mcp.py")), ".claude.json")
        rc, lines = self.run_doctor(plugin=True)
        self.assertEqual((rc, len(lines)), (1, 6))
        self.assertTrue(lines[4].startswith("FAIL") and "gone-clone" in lines[4] and "setup-claude --remove" in lines[4], lines[4])
        old = {"mcpServers": {"sidereus": {"command": "python3", "args": [os.path.join(ROOT, "mcp", "sidereus_mcp.py")]}}}
        self.put_settings(old, ".claude.json")      # registered before the project was renamed: that file is gone in every new clone
        rc, lines = self.run_doctor(plugin=True)
        self.assertTrue(rc == 1 and lines[4].startswith("FAIL") and "sidereus_mcp.py" in lines[4], lines)
        other = {"mcpServers": {"sidereus": {"command": "python3", "args": ["/x/gone/server.py"]}}}
        for d in (other, entry(os.path.join(ROOT, "mcp", "chouette_mcp.py")), entry("$X/chouette_mcp.py"), entry("/x/other.py"), [], {"mcpServers": 1}):
            self.put_settings(d, ".claude.json")      # present, not readable as a path, not ours, broken: nothing said
            self.assertEqual(self.run_doctor(plugin=True)[0], 0, d)

    def test_windows_quoted_hook_commands_match(self):
        import ntpath
        import types
        with open(os.path.join(ROOT, "plugin", "hooks", "hooks.json"), encoding="utf-8") as f:
            src = f.read()
        # ⚠ntpath + fake open: on macOS os.path.join would emit `/`, never the `\` a real Windows build writes.
        for code in (r"D:\src\chouette", r"C:\My Repos\side reus"):
            with mock.patch.object(cli, "IS_WIN", True), \
                    mock.patch.object(cli.owner("setup_hooks"), "os", types.SimpleNamespace(path=ntpath)), \
                    mock.patch.object(cli.owner("setup_hooks"), "open", mock.mock_open(read_data=src), create=True):
                h = cli.setup_hooks(r"C:\Py 3\python.exe", code=code)["hooks"]
            cmds = [x["command"] for gs in h.values() for g in gs for x in g["hooks"]]
            self.assertIn('"C:\\Py 3\\python.exe" "%s\\hooks\\pl_mark.py"' % code, cmds)
            self.assertEqual(cli.missing_hook_scripts({"hooks": h}, h), [])
            drop = {ev: [dict(g, hooks=[x for x in g["hooks"] if "pl_mark.py" not in x["command"]])
                         for g in gs] for ev, gs in h.items()}
            self.assertEqual(cli.missing_hook_scripts({"hooks": drop}, h), ["pl_mark.py"])

    def test_foreign_server_fails_busy_passes(self):
        line = self.run_doctor(plugin=True, code=404)[1][4]
        self.assertTrue(line.startswith("FAIL"))
        self.assertIn("start --port N", line)      # a plain `start` would only refuse
        self.assertNotIn("--port N", self.run_doctor(plugin=True, code=0)[1][4])
        self.assertTrue(self.run_doctor(plugin=True, code=cli.BUSY)[1][4].startswith("OK"))

    def test_silent_viewer_with_a_service_names_the_service_restart(self):
        line = self.run_doctor(plugin=True, code=0, service=True)[1][4]
        self.assertTrue(line.startswith("FAIL"))
        self.assertIn("fix: RESTART-THE-SERVICE", line)     # `start` would add a second viewer
        self.assertNotIn(" start", line)
        self.assertIn("start --port N", self.run_doctor(plugin=True, code=404, service=True)[1][4])

    def test_other_data_dir_viewer_fails(self):
        rc, lines = self.run_doctor(plugin=True, ours=False)
        self.assertEqual(rc, 1)
        self.assertTrue(lines[4].startswith("FAIL"), lines[4])
        self.assertIn("another Chouette (different data dir)", lines[4])
        self.assertIn("start --port N", lines[4])
        self.assertTrue(self.run_doctor(plugin=True, ours=False, code=cli.BUSY)[1][4].startswith("OK"))
        self.assertIn("no answer", self.run_doctor(plugin=True, ours=False, code=0)[1][4])

    def test_windows_lines_only_on_windows(self):
        rc, lines = self.run_doctor(plugin=True, win=True, env={"CHOUETTE_PYTHON": self.pyexe},
                                    py3="C:\\Python39\\python3.exe")
        self.assertEqual((rc, len(lines)), (0, 7))
        rc, lines = self.run_doctor(plugin=True, win=True,
                                    py3="C:\\Users\\a\\AppData\\Local\\Microsoft\\WindowsApps\\python3.exe")
        self.assertEqual(rc, 1)
        self.assertTrue(lines[5].startswith("FAIL") and "setx CHOUETTE_PYTHON" in lines[5], lines[5])
        self.assertTrue(lines[6].startswith("FAIL") and "App execution aliases" in lines[6], lines[6])
        rc, lines = self.run_doctor(plugin=True, win=True, env={"CHOUETTE_PYTHON": self.pyexe + ".gone"})
        self.assertTrue(lines[5].startswith("FAIL"), lines[5])
        self.assertTrue(lines[6].startswith("OK"), lines[6])     # no python3 on PATH is not an alias

    def test_windows_command_name_and_alias_with_override(self):
        alias = "C:\\Users\\a\\AppData\\Local\\Microsoft\\WindowsApps\\python3.exe"
        rc, lines = self.run_doctor(tools=("git", "claude", "py"), plugin=True, win=True,
                                    env={"CHOUETTE_PYTHON": "py"}, py3=alias)
        self.assertEqual(rc, 0, lines)     # documented `setx CHOUETTE_PYTHON py`; alias unused when it is set
        self.assertIn("unused", lines[6])
        rc, lines = self.run_doctor(plugin=True, win=True, env={"CHOUETTE_PYTHON": "nopy"}, py3=alias)
        self.assertEqual(rc, 1)
        self.assertTrue(lines[5].startswith("FAIL") and lines[6].startswith("FAIL"), lines)

    def test_korean(self):
        rc, lines = self.run_doctor(tools=(), plugin=True, lang=KO)
        self.assertEqual(rc, 1)
        self.assertIn("훅 연결", lines[3])
        self.assertIn(" — 해결: ", lines[1])

    def test_writes_nothing(self):
        self.run_doctor(tools=(), code=0)
        self.assertEqual(sorted(os.listdir(self.home)), ["python.exe"])

    def test_cli_cmd_console_script(self):
        self.assertEqual(cli.cli_cmd("/home/u/.local/bin/chouette", False), "chouette")
        self.assertEqual(cli.cli_cmd("C:\\Users\\u\\.local\\bin\\chouette.exe", True), "chouette")

    def test_cli_cmd_windows_module(self):
        self.assertEqual(cli.cli_cmd("C:\\src\\chouette\\__main__.py", True), "py -m chouette")

    def test_cli_cmd_posix_module(self):
        self.assertEqual(cli.cli_cmd("/src/chouette/__main__.py", False), "python3 -m chouette")

    def test_cli_cmd_script_path_as_typed(self):
        """`-m chouette` finds the package only from inside the clone; the typed path works where it was typed."""
        for argv0, win, want in (("/src/chouette/chouette_cli.py", False, "python3 /src/chouette/chouette_cli.py"),
                                 ("../repo/chouette_cli.py", False, "python3 ../repo/chouette_cli.py"),
                                 ("chouette_cli.py", False, "python3 chouette_cli.py"),
                                 ("/my src/chouette_cli.py", False, "python3 '/my src/chouette_cli.py'"),
                                 ("C:\\my src\\chouette_cli.py", True, 'py "C:\\my src\\chouette_cli.py"')):
            with self.subTest(argv0=argv0):
                self.assertEqual(cli.cli_cmd(argv0, win), want)

    def test_percent_in_the_script_path_is_not_a_format(self):
        with mock.patch.object(cli.sys, "argv", ["/a%d/chouette_cli.py"]), mock.patch.object(cli, "IS_WIN", False), \
                mock.patch.dict(os.environ, EN):
            self.assertIn("run `python3 /a%d/chouette_cli.py stop` first", cli.t("running_on", 8851))      # a text with arguments
            self.assertEqual(cli.t("dr_viewer_fix"), "python3 /a%d/chouette_cli.py start")                  # and one without

    def test_viewer_fix_names_a_port_other_than_the_configured_one(self):
        """A plain `start` serves the configured port (8799 here), so the asked one would still be silent."""
        for port, end in ((None, "chouette_cli.py start"), (8799, "chouette_cli.py start"), (8852, "chouette_cli.py start --port 8852")):
            with self.subTest(port=port):
                line = self.run_doctor(code=0, port=port)[1][4]
                self.assertTrue(line.startswith("FAIL") and line.endswith(end), line)

    def test_viewer_fix_names_install_command(self):
        _, lines = self.run_doctor(code=0, argv0="/home/u/.local/bin/chouette")
        self.assertIn("fix: chouette start", lines[4])
        _, lines = self.run_doctor(code=0, win=True, argv0="C:\\src\\chouette\\__main__.py")
        self.assertIn("fix: py -m chouette start", "\n".join(lines))

    def test_usage_lists_doctor(self):
        self.assertIn("doctor", cli.MSG["usage"][1])


if __name__ == "__main__":
    unittest.main()
