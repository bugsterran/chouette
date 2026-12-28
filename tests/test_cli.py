"""chouette_cli.py: first-run config, single spawn, stop guard, service builders — temp DATA_DIR, nothing executed."""
import errno
import importlib.util
import io
import itertools
import json
import os
import plistlib
import re
import shutil
import sys
import tempfile
import time
import unittest

from tests._fs import assert_mode
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
T0 = 1_700_000_000     # start time of a recorded viewer; ⚠never near 1970: Windows localtime() refuses a negative time


def _load_cli():
    spec = importlib.util.spec_from_file_location("chouette_cli_t", os.path.join(ROOT, "chouette_cli.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class _Resp:
    status = 200
    headers = {}

    def close(self):
        pass


class _Proc:
    pid = 43210


class CliBase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="chouette-cli-")
        self.cfg = os.path.join(self.tmp, "config.local.json")
        self.env = mock.patch.dict(os.environ, {"MAILBOX_DIR": self.tmp, "MAILBOX_CONFIG": self.cfg, "CHOUETTE_PORT": "",
                                                 "LC_ALL": "en_US.UTF-8"})
        self.env.start()
        self.cli = _load_cli()
        self.cli.mailbox_config._cache = None
        self.up = False          # does the fake /api/state answer?
        self.foreign = 0         # non-zero: a non-Chouette server on the port answers this HTTP status
        self.ident = None        # X-Chouette-Instance the fake sends; None = this data dir's id
        self.spawned = []
        self.tabs = []
        self.ran = []
        self.killed = []
        c = self.cli
        c._urlopen = self._fake_urlopen
        c._Popen = self._fake_popen
        c._open_tab = self.tabs.append
        self.called = []
        self.call_env = []
        c._call = lambda argv, env=None: self.called.append(argv) or self.call_env.append(env) or 0
        c._run = lambda argv: self.ran.append(argv) or 1
        c._run_out = lambda argv: ""    # never query the real schtasks
        c._sleep = lambda s: None
        c.port_bound = lambda port: False    # never probe a real port
        c._home = lambda p: os.path.join(self.tmp, "home")
        c.pid_alive = lambda pid: True
        self.pid_info = (T0, "python3 /x/chat_server.py --no-open")    # matches a record with started=T0
        c._pid_info = lambda pid: self.pid_info
        c.default_id = lambda: "tester-chouette"
        self._kill = mock.patch.object(c.os, "kill", lambda pid, sig: self.killed.append(pid))
        self._kill.start()
        self._uid = mock.patch.object(c.os, "getuid", lambda: 4242, create=True)   # tests set IS_MAC on Windows too
        self._uid.start()
        self._out = mock.patch("sys.stdout", new=open(os.devnull, "w", encoding="utf-8"))
        self._out.start()

    def tearDown(self):
        sys.stdout.close()
        self._out.stop()
        self._kill.stop()
        self._uid.stop()
        self.env.stop()
        self.cli.mailbox_config._cache = None
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _fake_urlopen(self, url, timeout=None):
        assert url.startswith("http://127.0.0.1:"), url
        if self.foreign:
            err = OSError("http error")
            err.code = self.foreign      # what urllib's HTTPError carries
            raise err
        if not self.up:
            raise OSError("refused")
        r = _Resp()
        r.headers = {"X-Chouette-Instance": self.ident if self.ident is not None
                     else self.cli.mailbox_config.instance_id(self.tmp)}
        return r

    def _fake_popen(self, argv, **kw):
        self.spawned.append((argv, kw))
        self.up = True
        return _Proc()


class FirstRun(CliBase):
    def test_first_run_creates_config_no_tab(self):
        self.assertEqual(self.cli.main(["start"]), 0)
        with open(self.cfg, encoding="utf-8") as f:
            cfg = json.load(f)
        self.assertEqual(cfg["self"]["ids"], ["tester-chouette"])
        self.assertEqual(cfg["self"]["aliases"], ["tester-chouette"])
        assert_mode(self, self.cfg, 0o600)
        self.assertEqual(len(self.spawned), 1)
        self.assertEqual(self.tabs, [])     # a tab only with --open
        argv, kw = self.spawned[0]
        self.assertIn("--no-open", argv)
        self.assertTrue(kw.get("start_new_session") or kw.get("creationflags"))
        with open(os.path.join(self.tmp, "chouette.pid"), encoding="utf-8") as f:
            rec = json.load(f)
        self.assertEqual((rec["pid"], rec["port"]), (43210, 8799))

    def test_second_run_no_tab_config_unchanged(self):
        self.cli.main(["start"])
        with open(self.cfg, "rb") as f:
            before = f.read()
        self.up = False
        self.spawned.clear()
        self.tabs.clear()
        self.cli.pid_alive = lambda pid: False   # previous viewer gone
        self.assertEqual(self.cli.main(["start"]), 0)
        with open(self.cfg, "rb") as f:
            self.assertEqual(f.read(), before)
        self.assertEqual(len(self.spawned), 1)
        self.assertEqual(self.tabs, [])

    def test_generated_config_drops_copy_note_and_default_saver_keys(self):
        self.assertTrue(self.cli.ensure_config())
        with open(self.cfg, encoding="utf-8") as f:
            cfg = json.load(f)
        for k in ("_comment", "saver_view_path", "saver_hook_dir", "_saver_view_comment"):
            self.assertNotIn(k, cfg)
        self.assertEqual(self.cli.mailbox_config.load(reload=True)["saver_hook_dir"], "~/.claude/hooks")

    def test_existing_config_never_overwritten(self):
        with open(self.cfg, "w", encoding="utf-8") as f:
            f.write("{}\n")
        self.assertFalse(self.cli.ensure_config())
        with open(self.cfg, encoding="utf-8") as f:
            self.assertEqual(f.read(), "{}\n")


class OpenAndDemo(CliBase):
    def test_open_flag_opens_one_tab(self):
        self.assertEqual(self.cli.main(["start", "--open"]), 0)
        self.assertEqual(self.tabs, ["http://127.0.0.1:8799/"])
        self.up = True
        self.tabs.clear()
        self.assertEqual(self.cli.main(["start", "--open"]), 0)    # already running: still one tab
        self.assertEqual(self.tabs, ["http://127.0.0.1:8799/"])

    def test_demo_runs_foreground_writes_nothing(self):
        self.assertEqual(self.cli.main(["start", "--demo"]), 0)
        self.assertEqual(len(self.called), 1)
        argv = self.called[0]
        self.assertEqual(argv[0], sys.executable)
        self.assertTrue(argv[1].endswith("chat_server.py"))
        self.assertEqual(argv[2:], ["--demo", "--port", "18799", "--no-open"])
        self.assertFalse(os.path.exists(self.cfg))
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "chouette.pid")))
        self.assertEqual((self.spawned, self.tabs), ([], []))

    def test_demo_points_data_dir_at_removed_temp(self):
        # chouette/config.py mkdirs DATA_DIR at import, so the child must not see the real one.
        seen = []
        def run(argv, env=None):
            seen.append((env["MAILBOX_DIR"], os.path.isdir(env["MAILBOX_DIR"]), "MAILBOX_CONFIG" in env))
            return 0
        self.cli._call = run
        self.assertEqual(self.cli.main(["start", "--demo"]), 0)
        d, existed, has_cfg = seen[0]
        self.assertNotEqual(d, self.tmp)
        self.assertTrue(existed)
        self.assertFalse(has_cfg)
        self.assertFalse(os.path.exists(d))

    def test_missing_config_warning_silent_only_in_demo(self):
        mc = self.cli.mailbox_config
        for argv, want in ((["chat_server.py", "--demo"], False), (["chat_server.py"], True)):
            mc._warned.discard("missing")
            err = io.StringIO()
            with mock.patch.object(sys, "argv", argv), mock.patch("sys.stderr", new=err):
                mc.load(reload=True)
            self.assertEqual("not found" in err.getvalue(), want, argv)
            self.assertFalse(mc.FILE_OK)
        mc._warned.discard("missing")

    def test_run_fg_forwards_sigterm(self):
        import signal as _sig
        import subprocess as _sp
        class P:
            terminated = False
            def __enter__(self): return self
            def __exit__(self, *a): return False
            def terminate(self): P.terminated = True
            def kill(self): pass
            def wait(self):
                _sig.getsignal(_sig.SIGTERM)(_sig.SIGTERM, None)
                return -15
        before = _sig.getsignal(_sig.SIGTERM)
        with mock.patch.object(_sp, "Popen", lambda argv, env=None: P()):
            self.assertEqual(self.cli._run_fg(["x"]), 143)
        self.assertTrue(P.terminated)
        self.assertIs(_sig.getsignal(_sig.SIGTERM), before)

    def test_demo_port_and_open(self):
        self.assertEqual(self.cli.main(["start", "--demo", "--port", "9000", "--open"]), 0)
        self.assertEqual(self.called[0][2:], ["--demo", "--port", "9000"])
        self.assertFalse(os.path.exists(self.cfg))

    def test_demo_ctrl_c_returns_130(self):
        def stop(argv, env=None):
            raise KeyboardInterrupt
        self.cli._call = stop
        self.assertEqual(self.cli.main(["start", "--demo"]), 130)

    def test_demo_with_install_service_rejected(self):
        self.assertEqual(self.cli.main(["start", "--demo", "--install-service"]), 2)
        self.assertEqual((self.called, self.ran, self.spawned), ([], [], []))
        self.assertFalse(os.path.exists(self.cfg))


class ModuleEntry(unittest.TestCase):
    def test_python_m_chouette_delegates(self):
        before = list(sys.path)
        with mock.patch.object(sys, "path", list(sys.path)):
            cli = _load_cli()
        seen = []
        cli.main = lambda argv=None: seen.append(argv) or 7
        spec = importlib.util.spec_from_file_location("chouette_main_t", os.path.join(ROOT, "chouette", "__main__.py"))
        mod = importlib.util.module_from_spec(spec)
        with mock.patch.dict(sys.modules, {"chouette_cli": cli}), mock.patch.object(sys, "path", list(sys.path)):
            with self.assertRaises(SystemExit) as cm:
                spec.loader.exec_module(mod)
        self.assertEqual(cm.exception.code, 7)
        self.assertEqual(seen, [None])
        self.assertEqual(sys.path, before)


class SpawnGuard(CliBase):
    def test_port_answering_no_spawn_no_tab(self):
        self.up = True
        self.assertEqual(self.cli.main(["start", "--port", "8811"]), 0)
        self.assertEqual(self.spawned, [])
        self.assertEqual(self.tabs, [])

    def test_other_chouette_on_port_is_not_already_running(self):
        self.up = True
        self.ident = "0123456789abcdef"      # another data dir's viewer
        buf = io.StringIO()
        with mock.patch("sys.stdout", new=buf):
            self.assertEqual(self.cli.main(["start", "--port", "8811"]), 1)
        self.assertIn("another Chouette", buf.getvalue())
        self.assertNotIn("Already running", buf.getvalue())
        self.assertEqual((self.spawned, self.tabs), ([], []))
        with open(self.cfg, encoding="utf-8") as f:
            self.assertEqual(json.load(f).get("port"), 8799)   # 8811 not saved

    def test_no_header_ours_only_with_live_record(self):
        self.up = True
        self.ident = ""                      # an older viewer without the header
        self.assertEqual(self.cli.main(["start", "--port", "8811"]), 1)
        with open(os.path.join(self.tmp, "chouette.pid"), "w", encoding="utf-8") as f:
            json.dump({"pid": 999, "port": 8811, "started": T0}, f)
        self.assertEqual(self.cli.main(["start", "--port", "8811"]), 0)
        self.assertEqual(self.spawned, [])

    def test_recorded_live_pid_is_waited_not_respawned(self):
        with open(self.cfg, "w", encoding="utf-8") as f:
            f.write("{}\n")
        with open(os.path.join(self.tmp, "chouette.pid"), "w", encoding="utf-8") as f:
            json.dump({"pid": 999, "port": 8799, "started": T0}, f)
        calls = []

        def slow(url, timeout=None):
            calls.append(url)
            if len(calls) < 3:
                raise OSError("booting")
            return _Resp()
        self.cli._urlopen = slow
        self.assertEqual(self.cli.main(["start"]), 0)
        self.assertEqual(self.spawned, [])

    def _start_with_record(self, info):
        """`start` with a live recorded pid while nothing answers yet; the third probe is answered."""
        with open(os.path.join(self.tmp, "chouette.pid"), "w", encoding="utf-8") as f:
            json.dump({"pid": 999, "port": 8799, "started": T0}, f)
        self.pid_info = info
        calls, real = [], self._fake_urlopen

        def slow(url, timeout=None):
            calls.append(url)
            self.up = self.up or len(calls) >= 3
            return real(url, timeout)
        self.cli._urlopen = slow
        buf = io.StringIO()
        with mock.patch("sys.stdout", new=buf):
            self.assertEqual(self.cli.main(["start"]), 0)
        return buf.getvalue()

    def test_reused_pid_in_a_stale_record_starts_at_once(self):
        out = self._start_with_record((T0 + 5000, "/usr/sbin/cupsd"))
        self.assertEqual(len(self.spawned), 1)
        self.assertNotIn("Waiting", out)
        with open(os.path.join(self.tmp, "chouette.pid"), encoding="utf-8") as f:
            self.assertEqual(json.load(f)["pid"], _Proc.pid)      # the stale record is replaced

    def test_process_still_starting_is_waited_for(self):
        self.assertIn("Waiting", self._start_with_record((T0, "python3 /x/chat_server.py --no-open")))
        self.assertEqual(self.spawned, [])

    def test_unreadable_pid_is_waited_for(self):
        self.assertIn("Waiting", self._start_with_record(None))
        self.assertEqual(self.spawned, [])

    def test_bad_port_rejected(self):
        for bad in (["x"], ["70000"], ["80"], []):
            buf = io.StringIO()
            with mock.patch("sys.stdout", new=buf):
                self.assertEqual(self.cli.main(["start", "--port"] + bad), 2)
            self.assertEqual(buf.getvalue().strip().count("\n"), 0)
            self.assertIn("1024–65535", buf.getvalue())
        self.assertEqual(self.spawned, [])

    def test_help_exits_zero(self):
        for argv in (["--help"], ["-h"], ["help"], ["start", "--help"]):
            self.assertEqual(self.cli.main(argv), 0)
        self.assertEqual(self.spawned, [])
        self.assertEqual(self.cli.main(["bogus"]), 2)


class MovePort(CliBase):
    """`start --port N` while the recorded viewer runs on another port: stop it first, never a second one."""
    def setUp(self):
        super().setUp()
        self.pid = os.path.join(self.tmp, "chouette.pid")
        with open(self.pid, "w", encoding="utf-8") as f:
            json.dump({"pid": 555, "port": 9100, "started": T0}, f)
        self.live, self.bound = {9100}, set()
        self.cli._urlopen = self._by_port
        self.cli.port_bound = lambda port: port in self.bound
        self.cli.service_installed = lambda: False
        self._kill.stop()
        self._kill = mock.patch.object(self.cli.os, "kill", self._end)
        self._kill.start()

    def _by_port(self, url, timeout=None):
        port = int(url.split(":")[2].split("/")[0])
        self.up = port in self.live
        return self._fake_urlopen(url, timeout)

    def _end(self, pid, sig):
        self.assertEqual(self.spawned, [])      # stopped before the new one starts
        self.killed.append(pid)
        self.live.discard(9100)

    def _start(self, port="9200"):
        def popen(argv, **kw):
            self.live.add(int(port))
            return self._fake_popen(argv, **kw)
        self.cli._Popen = popen
        buf = io.StringIO()
        with mock.patch("sys.stdout", new=buf):
            rc = self.cli.main(["start", "--port", port])
        with open(self.pid, encoding="utf-8") as f:
            return rc, buf.getvalue(), json.load(f)

    def test_running_viewer_is_stopped_then_started_on_the_new_port(self):
        rc, out, rec = self._start()
        self.assertEqual((rc, self.killed, len(self.spawned)), (0, [555], 1), out)
        self.assertEqual((rec["pid"], rec["port"], self.live), (43210, 9200, {9200}))

    def _refused(self, word):
        rc, out, rec = self._start()
        self.assertEqual((rc, self.killed, self.spawned, rec["pid"]), (1, [], [], 555), out)
        self.assertIn(word, out)

    def test_taken_port_leaves_the_running_viewer_alone(self):
        self.bound = {9200}
        self._refused("Port 9200 is taken")

    def test_unconfirmed_or_silent_pid_starts_nothing(self):
        self.pid_info = None
        self._refused("Nothing started")
        self.pid_info = (T0, "python3 /x/chat_server.py --no-open")
        self.live = set()      # ours, still booting: no answer yet
        self._refused("Nothing started")

    def test_still_there_after_the_stop_starts_nothing(self):
        clock = [0.0]
        self.cli._now = lambda: clock.__setitem__(0, clock[0] + 1) or clock[0]
        self._kill.stop()
        self._kill = mock.patch.object(self.cli.os, "kill", lambda pid, sig: None)
        self._kill.start()
        self._refused("has not stopped yet")

    def test_stale_record_starts_at_once(self):
        self.pid_info = (T0, "/usr/bin/other")      # the pid was reused
        rc, out, rec = self._start()
        self.assertEqual((rc, self.killed, rec["port"]), (0, [], 9200), out)


class WindowsSpawn(CliBase):
    def test_windows_hidden_console_and_utf8(self):
        self.cli.IS_WIN = True
        self.cli.spawn(8799)
        _argv, kw = self.spawned[0]
        self.assertEqual(kw["creationflags"], 0x08000000 | 0x00000200)   # CREATE_NO_WINDOW | CREATE_NEW_PROCESS_GROUP
        self.assertFalse(kw["creationflags"] & 0x8)                      # never DETACHED_PROCESS
        self.assertEqual(kw["env"]["PYTHONUTF8"], "1")
        self.assertNotIn("start_new_session", kw)
        self.assertTrue(kw["close_fds"])

    def test_posix_spawn_unchanged(self):
        self.cli.IS_WIN = False
        self.cli.spawn(8799)
        _argv, kw = self.spawned[0]
        self.assertTrue(kw["start_new_session"])
        self.assertNotIn("creationflags", kw)
        self.assertNotIn("env", kw)

    def test_chouette_cmd_launcher(self):
        with open(os.path.join(ROOT, "chouette.cmd"), encoding="utf-8") as f:
            txt = f.read()
        self.assertIn('"%~dp0chouette_cli.py" %*', txt)
        self.assertTrue(txt.lower().startswith("@echo off"))


class PortConfig(CliBase):
    def _cfg_port(self):
        with open(self.cfg, encoding="utf-8") as f:
            return json.load(f).get("port")

    def test_start_port_is_saved_after_it_answers(self):
        self.assertEqual(self.cli.main(["start", "--port", "9123"]), 0)
        self.assertEqual(self._cfg_port(), 9123)
        argv, _kw = self.spawned[0]
        self.assertEqual(argv[-2:], ["--port", "9123"])   # not saved yet at spawn time
        self.assertEqual(self.tabs, [])

    def test_start_port_not_saved_when_it_never_answers(self):
        self.cli._Popen = lambda argv, **kw: self.spawned.append(argv) or _Proc()
        self.cli.pid_alive = lambda pid: False
        tick = iter(range(0, 1000, 5))
        self.cli._now = lambda: next(tick)       # fake clock: the wait times out at once
        self.assertEqual(self.cli.main(["start", "--port", "9123"]), 1)
        self.assertEqual(self._cfg_port(), 8799)    # the example default, not 9123

    def test_foreign_server_on_port_is_an_error(self):
        self.foreign = 404       # e.g. `python3 -m http.server 8799`
        buf = io.StringIO()
        with mock.patch("sys.stdout", new=buf):
            self.assertEqual(self.cli.main(["start", "--port", "9123"]), 1)
        self.assertIn("isn't Chouette", buf.getvalue())
        self.assertEqual((self.spawned, self.tabs), ([], []))
        self.assertEqual(self._cfg_port(), 8799)    # the example default, not 9123
        self.assertEqual(self.cli.main(["start", "--port", "9123", "--install-service"]), 1)

    def test_start_without_flag_uses_config_port(self):
        with open(self.cfg, "w", encoding="utf-8") as f:
            json.dump({"_comment": "x", "port": 9124}, f)
        self.assertEqual(self.cli.main(["start"]), 0)
        with open(os.path.join(self.tmp, "chouette.pid"), encoding="utf-8") as f:
            self.assertEqual(json.load(f)["port"], 9124)
        with open(self.cfg, encoding="utf-8") as f:
            self.assertEqual(json.load(f), {"_comment": "x", "port": 9124})   # untouched

    def test_save_port_keeps_other_keys_and_skips_broken_file(self):
        with open(self.cfg, "w", encoding="utf-8") as f:
            json.dump({"self": {"ids": ["a"]}, "zzz": 1}, f)
        self.assertTrue(self.cli.save_port(9125))
        with open(self.cfg, encoding="utf-8") as f:
            self.assertEqual(json.load(f), {"self": {"ids": ["a"]}, "zzz": 1, "port": 9125})
        with open(self.cfg, "w", encoding="utf-8") as f:
            f.write("{broken")
        self.assertFalse(self.cli.save_port(9126))
        with open(self.cfg, encoding="utf-8") as f:
            self.assertEqual(f.read(), "{broken")

    def test_install_service_plist_follows_config(self):
        self.cli.IS_MAC, self.cli.IS_WIN = True, False
        self.cli.wait_up = lambda port: 200   # nothing really starts
        with mock.patch.object(os, "getuid", lambda: 501, create=True):   # ⚠no os.getuid on Windows (mac branch forced)
            self.cli.main(["start", "--port", "9127", "--install-service"])
        self.assertEqual(self._cfg_port(), 9127)
        path = self.cli.mac_plist_path(self.cli.mac_label())
        with open(path, "rb") as f:
            args = plistlib.load(f)["ProgramArguments"]
        self.assertEqual(args[-1], "--no-open")   # no baked-in --port: a later «포트» change applies after a restart
        self.assertEqual(self.cli.server_argv("py", 9000)[-2:], ["--port", "9000"])   # differs from config -> flag

    def test_env_overrides_config(self):
        with open(self.cfg, "w", encoding="utf-8") as f:
            json.dump({"port": 9128}, f)
        with mock.patch.dict(os.environ, {"CHOUETTE_PORT": "9129"}):
            self.assertEqual(self.cli.configured_port(), 9129)
        self.assertEqual(self.cli.configured_port(), 9128)


class Stop(CliBase):
    def _pidfile(self, pid=555, port=8799):
        with open(os.path.join(self.tmp, "chouette.pid"), "w", encoding="utf-8") as f:
            json.dump({"pid": pid, "port": port, "started": T0}, f)

    def test_no_pid_file_is_noop(self):
        self.up = True
        self.assertEqual(self.cli.main(["stop"]), 0)
        self.assertEqual(self.killed, [])

    def test_kills_only_recorded_live_answering_pid(self):
        self._pidfile()
        self.up = True
        self.cli._sleep = lambda s: setattr(self, "up", False)
        self.assertEqual(self.cli.main(["stop"]), 0)
        self.assertEqual(self.killed, [555])
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "chouette.pid")))

    def test_viewer_still_booting_is_stopped(self):
        self._pidfile()      # pid_alive stays True: a killed child of a waiting `start` is a zombie
        self.cli._sleep = lambda s: setattr(self, "pid_info", (T0, "<defunct>"))
        buf = io.StringIO()
        with mock.patch("sys.stdout", new=buf):
            self.assertEqual(self.cli.main(["stop"]), 0)
        self.assertEqual(self.killed, [555])
        self.assertIn("Stopped (pid 555)", buf.getvalue())
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "chouette.pid")))

    def test_silent_port_without_a_start_time_is_never_signalled(self):
        self._pidfile()
        self.pid_info = (None, "vi /x/chat_server.py")      # Linux: a stale record's pid, reused
        buf = io.StringIO()
        with mock.patch("sys.stdout", new=buf):
            self.assertEqual(self.cli.main(["stop"]), 1)
        self.assertEqual(self.killed, [])
        self.assertIn("Cannot confirm", buf.getvalue())
        self.assertTrue(os.path.exists(os.path.join(self.tmp, "chouette.pid")))
        self.up = True                                      # it answers as ours: stopped as before
        self.cli._sleep = lambda s: setattr(self, "up", False)
        self.assertEqual(self.cli.main(["stop"]), 0)
        self.assertEqual(self.killed, [555])

    def test_booting_viewer_that_outlives_the_stop_keeps_its_record(self):
        clock = [0.0]
        self.cli._now = lambda: clock.__setitem__(0, clock[0] + 1) or clock[0]
        self._pidfile()
        self.assertEqual(self.cli.main(["stop"]), 1)      # the port was silent all along: that is not «stopped»
        self.assertTrue(os.path.exists(os.path.join(self.tmp, "chouette.pid")))

    def test_dead_pid_not_killed(self):
        self._pidfile()
        self.up = True
        self.cli.pid_alive = lambda pid: False
        self.cli.main(["stop"])
        self.assertEqual(self.killed, [])

    def test_reused_pid_is_never_killed(self):
        for info in ((T0, "/usr/bin/vim notes"), (T0 + 5000, "python3 /x/chat_server.py --no-open")):   # other program · later start
            self._pidfile()
            self.up, self.pid_info = True, info
            self.assertEqual(self.cli.main(["stop"]), 0)
            self.assertEqual(self.killed, [])
            self.assertFalse(os.path.exists(os.path.join(self.tmp, "chouette.pid")))      # stale record dropped

    def test_windows_start_time_in_the_repeated_hour(self):
        end = 1000000      # the local clock goes back one hour here
        c, rec = self.cli, {"pid": 555, "port": 8799, "started": end + 600}
        local = lambda s: time.gmtime(s - 3600 if s >= end else s)
        with mock.patch.object(c.time, "localtime", local):
            for win, start, want in ((True, end + 600 - 3600, True),      # the first reading of the same wall time
                                     (True, end + 600 - 3600 + 60, False), (False, end + 600 - 3600, False)):
                c.IS_WIN, self.pid_info = win, (start, None)
                self.assertIs(c.rec_running(rec), want, (win, start))
            c.IS_WIN, self.pid_info = True, (end + 7200, None)            # one hour off outside the repeated hour
            self.assertIs(c.rec_running(dict(rec, started=end + 10800)), False)

    def test_unreadable_pid_is_not_killed_and_said(self):
        self._pidfile()
        self.up, self.pid_info = True, None
        buf = io.StringIO()
        with mock.patch("sys.stdout", new=buf):
            self.assertEqual(self.cli.main(["stop"]), 1)
        self.assertEqual(self.killed, [])
        self.assertIn("Cannot confirm", buf.getvalue())
        self.assertTrue(os.path.exists(os.path.join(self.tmp, "chouette.pid")))

    def test_pid_info_reads_a_real_process_shape(self):
        c = _load_cli()
        c.IS_WIN = False
        out = b"Mon Dec 28 01:26:47 2026     /usr/bin/python3 /x/chat_server.py --no-open\n"
        with mock.patch.object(c.os.path, "exists", lambda p: False), \
                mock.patch.object(c.subprocess, "run", lambda *a, **k: mock.Mock(stdout=out)):
            start, cmd = c._pid_info(5)
        self.assertEqual((start, cmd), (1798421207, "/usr/bin/python3 /x/chat_server.py --no-open"))
        with mock.patch.object(c.os.path, "exists", lambda p: False), \
                mock.patch.object(c.subprocess, "run", lambda *a, **k: mock.Mock(stdout=b"")):
            self.assertIsNone(c._pid_info(5))

    def test_service_owned_left_alone(self):
        self._pidfile()
        self.pid_info = (T0 + 5000, "python3 /x/chat_server.py --no-open")    # the service took a stale record's pid
        self.up = True
        self.cli.service_installed = lambda: True
        self.cli.main(["stop"])
        self.assertEqual(self.killed, [])
        self.assertTrue(os.path.exists(os.path.join(self.tmp, "chouette.pid")))

    def test_status_writes_nothing(self):
        before = sorted(os.listdir(self.tmp))
        self.assertEqual(self.cli.main(["status"]), 0)
        self.assertEqual(sorted(os.listdir(self.tmp)), before)

    def _probed_ports(self, argv):
        seen = []
        self.cli.answering = lambda port: seen.append(port) or 0
        self.cli.main(argv)
        return seen

    def test_status_uses_recorded_port_without_flag(self):
        self._pidfile(port=9123)
        self.assertEqual(self._probed_ports(["status"]), [9123])
        self.assertEqual(self._probed_ports(["status", "--port", "9200"]), [9200])   # explicit flag wins

    def test_status_default_port_without_record(self):
        self.assertEqual(self._probed_ports(["status"]), [8799])

    def _status_out(self):
        buf = io.StringIO()
        with mock.patch("sys.stdout", new=buf):
            self.assertEqual(self.cli.main(["status"]), 0)
        return buf.getvalue()

    def test_status_config_path_normalised(self):
        raw = self.tmp + "/sub" + os.sep + "config.local.json"     # Windows: «C:\Users\x/.mailbox-mcp\config.local.json»
        with mock.patch.object(self.cli.mailbox_config, "config_path", lambda: raw):
            self.assertIn(os.path.normpath(raw), self._status_out())

    def test_status_dead_recorded_pid(self):
        self._pidfile()
        self.cli.pid_alive = lambda pid: False
        self.assertIn("555 (port 8799) (not running)", self._status_out())

    def test_status_unowned_answer_without_record(self):
        self.up = True
        self.assertIn("something answers on 8799 (no run record)", self._status_out())
        self.foreign = 404
        self.assertIn("isn't Chouette", self._status_out())

    def _busy(self):
        import socket
        err = OSError("timed out")
        err.reason = socket.timeout("timed out")      # urllib wraps a connect/read timeout in URLError.reason
        clock = [0.0]
        self.cli._now = lambda: clock.__setitem__(0, clock[0] + 1) or clock[0]

        def slow(url, timeout=None):
            raise err
        self.cli._urlopen = slow
        self.cli.port_bound = lambda port: True       # a busy server holds its port; keeps the IS_WIN branch off the real bind

    def test_answering_timeout_is_busy_not_down(self):
        self._busy()
        self.assertEqual(self.cli.answering(8799), self.cli.BUSY)
        self.cli._urlopen = self._fake_urlopen
        self.assertEqual(self.cli.answering(8799), 0)          # refused stays «down»

    def test_answering_probes_light_route_not_full_state(self):
        urls = []
        self.up = True
        self.cli._urlopen = lambda url, timeout=None: urls.append(url) or self._fake_urlopen(url, timeout)
        self.assertEqual(self.cli.answering(8799), 200)
        self.assertEqual(urls, ["http://127.0.0.1:8799/api/hookstate"])   # ⚠/api/state is ~780KB per poll

    def test_windows_timeout_on_free_port_is_down_and_start_spawns(self):
        self._busy()
        self.cli.IS_WIN = True
        self.cli.port_bound = lambda port: False                # Windows: closed port times out instead of refusing
        self.assertEqual(self.cli.answering(8799), 0)
        self.cli._urlopen = self._win_slow_until_up
        self.assertEqual(self.cli.main(["start"]), 0)
        self.assertEqual(len(self.spawned), 1)

    def _win_slow_until_up(self, url, timeout=None):
        if not self.up:
            import socket
            err = OSError("timed out")
            err.reason = socket.timeout("timed out")
            raise err
        return self._fake_urlopen(url, timeout)

    def test_windows_timeout_on_bound_port_stays_busy(self):
        self._busy()
        self.cli.IS_WIN = True
        self.cli.port_bound = lambda port: True
        self.assertEqual(self.cli.answering(8799), self.cli.BUSY)

    def test_stop_busy_live_pid_keeps_record(self):
        self._pidfile()
        self._busy()
        self.assertEqual(self.cli.main(["stop"]), 1)
        self.assertEqual(self.killed, [555])                    # a slow server is still ours to stop
        self.assertTrue(os.path.exists(os.path.join(self.tmp, "chouette.pid")))

    def test_start_busy_port_no_spawn_no_timeout_claim(self):
        self._busy()
        buf = io.StringIO()
        with mock.patch("sys.stdout", new=buf):
            self.assertEqual(self.cli.main(["start"]), 1)
        self.assertEqual(self.spawned, [])
        self.assertIn("busy", buf.getvalue())
        self.assertNotIn("No answer within", buf.getvalue())

    def test_stop_ignores_foreign_answer(self):
        self._pidfile()
        self.foreign = 404
        self.cli.main(["stop"])
        self.assertEqual(self.killed, [])

    def test_stop_uses_recorded_port(self):
        self._pidfile(port=9123)
        self.cli.pid_alive = lambda pid: False
        self.assertEqual(self._probed_ports(["stop"]), [9123])


class Locale(CliBase):
    def _usage(self, env):
        buf = io.StringIO()
        clear = {k: "" for k in ("LC_ALL", "LC_MESSAGES", "LANG")}
        clear.update(env)
        with mock.patch.dict(os.environ, clear), mock.patch("sys.stdout", new=buf):
            self.cli.main([])
        return buf.getvalue()

    def test_korean_locale(self):
        self.assertTrue(self._usage({"LANG": "ko_KR.UTF-8"}).startswith("사용법"))
        self.assertTrue(self._usage({"LC_ALL": "ko_KR.UTF-8", "LANG": "en_US.UTF-8"}).startswith("사용법"))

    def test_english_otherwise(self):
        self.assertTrue(self._usage({"LANG": "en_US.UTF-8"}).startswith("usage"))
        self.assertTrue(self._usage({}).startswith("usage"))
        self.assertTrue(self._usage({"LC_MESSAGES": "C", "LANG": "ko_KR.UTF-8"}).startswith("usage"))

    def test_every_message_has_both_languages(self):
        for key, pair in self.cli.MSG.items():
            self.assertEqual(len(pair), 2, key)
            self.assertEqual(pair[0].count("%"), pair[1].count("%"), key)


class ServiceBuilders(CliBase):
    def test_plist_text(self):
        txt = self.cli.build_plist("io.chouette.viewer", 8799, "/d", code="/c")
        d = plistlib.loads(txt.encode("utf-8"))
        self.assertEqual(d["Label"], "io.chouette.viewer")
        self.assertEqual(d["ProgramArguments"], ["/usr/bin/python3", os.path.join("/c", "chat_server.py"), "--no-open"])
        self.assertTrue(d["RunAtLoad"] and d["KeepAlive"])
        self.assertEqual(d["ProcessType"], "Interactive")   # unset = launchd throttles the viewer when the machine is busy
        self.assertEqual(d["StandardErrorPath"], os.path.join("/d", "viewer.err"))
        self.assertEqual(d["WorkingDirectory"], "/c")
        self.assertIn("--port", plistlib.loads(self.cli.build_plist("x", 9000, "/d").encode())["ProgramArguments"])

    def test_schtasks_argv(self):
        argv = self.cli.schtasks_argv(r"C:\Py\pythonw.exe", 8799, code=r"C:\chouette")
        self.assertEqual(argv[:7], ["schtasks", "/Create", "/SC", "ONLOGON", "/TN", "Chouette", "/TR"])
        self.assertTrue(argv[7].startswith('"C:\\Py\\pythonw.exe" "C:\\chouette'))
        self.assertTrue(argv[7].endswith("chat_server.py\" --no-open"))
        self.assertEqual(self.ran, [])
        self.assertEqual(self.spawned, [])



class InstallAgain(CliBase):
    """--install-service with the plist already there: bootstrap again, and the answer decides the exit code."""
    def _install(self, up, boot_rc, plist_port=8799, foreign=0, flags=()):
        c = self.cli
        c.IS_MAC, c.IS_WIN = True, False
        clock = iter(range(0, 10000, 5))
        c._now = lambda: next(clock)
        path = c.mac_plist_path(c.mac_label())
        os.makedirs(os.path.dirname(path), exist_ok=True)
        text = c.build_plist(c.mac_label(), plist_port, self.tmp)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        asked = []

        def boot(argv):
            self.ran.append(argv)
            self.up, self.foreign = up, foreign
            return boot_rc
        c._run = boot
        real = self._fake_urlopen
        c._urlopen = lambda url, timeout=None: asked.append(url) or real(url, timeout)
        buf = io.StringIO()
        with mock.patch.object(os, "getuid", lambda: 4242, create=True), mock.patch("sys.stdout", new=buf):
            rc = c.main(["start", "--install-service"] + list(flags))
        self.out = buf.getvalue()
        with open(path, encoding="utf-8") as f:
            self.assertEqual(f.read(), text)       # the plist is never rewritten
        self.assertEqual([a for a in self.ran if a[1] != "print"], [["launchctl", "bootstrap", "gui/4242", path]])
        self.assertIn("Service already installed", buf.getvalue())
        return rc, asked

    def test_loaded_again_after_bootout(self):
        self.assertEqual(self._install(up=True, boot_rc=0)[0], 0)

    def test_already_loaded_and_answering_is_a_success(self):
        self.assertEqual(self._install(up=True, boot_rc=5)[0], 0)      # bootstrap refuses a loaded service

    def test_no_answer_is_a_failure(self):
        for boot_rc in (0, 5):
            self.ran.clear()
            self.assertEqual(self._install(up=False, boot_rc=boot_rc)[0], 1)

    def test_foreign_answer_is_a_failure(self):
        self.assertEqual(self._install(up=True, boot_rc=0, foreign=404)[0], 1)

    def test_waits_on_the_port_the_plist_names(self):
        rc, asked = self._install(up=True, boot_rc=5, plist_port=9000)
        self.assertEqual(rc, 0)
        self.assertIn(":9000/", asked[-1])

    def test_new_port_not_answering_prints_the_restart_command(self):
        rc, _ = self._install(up=False, boot_rc=5, flags=("--port", "9127"))     # flagless plist: a restart applies 9127
        self.assertEqual(rc, 1)
        self.assertIn("launchctl kickstart -k gui/$(id -u)/io.chouette.viewer", self.out)

    def test_new_port_with_a_plist_naming_the_old_one_needs_a_reinstall(self):
        rc, _ = self._install(up=True, boot_rc=5, plist_port=9000, flags=("--port", "9127"))
        self.assertEqual(rc, 1)                    # 9000 answers, but 9127 was asked for
        self.assertIn("set to port 9000", self.out)
        self.assertNotIn("kickstart", self.out)
        self.assertRegex(self.out, r"launchctl bootout gui/\$\(id -u\)/io.chouette.viewer\n  rm .*\.plist.*\n"
                                   r"  .* start --port 9127 --install-service")

    def test_windows_existing_task_prints_the_restart_commands(self):
        c = self.cli
        c.IS_MAC, c.IS_WIN = False, True
        c._run = lambda argv: self.ran.append(argv) or (0 if argv[1] == "/Query" else 1)
        c._run_out = lambda argv: "<Arguments>chat_server.py --no-open</Arguments>"
        buf = io.StringIO()
        with mock.patch("sys.stdout", new=buf):
            self.assertEqual(c.main(["start", "--install-service", "--port", "9127"]), 1)
        self.assertIn("schtasks /End /TN Chouette\n  schtasks /Run /TN Chouette", buf.getvalue())


class InstallWhileRunning(CliBase):
    """--install-service while a viewer answers: the service's own = success, a plain start = `stop` first."""
    def _install(self, mac, installed, ident=None, rec=False):
        c = self.cli
        c.IS_MAC, c.IS_WIN = mac, not mac
        self.up, self.ident = True, ident
        if rec:
            with open(os.path.join(self.tmp, "chouette.pid"), "w", encoding="utf-8") as f:
                json.dump({"pid": 777, "port": 8799, "started": T0}, f)
        if mac and installed:
            path = c.mac_plist_path(c.mac_label())
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as f:
                f.write(c.build_plist(c.mac_label(), 8799, self.tmp))
        c._run = lambda argv: self.ran.append(argv) or (0 if installed else 1)
        c._run_out = lambda argv: "<Arguments>chat_server.py --no-open</Arguments>" if installed else ""
        buf = io.StringIO()
        with mock.patch("sys.stdout", new=buf):
            rc = c.main(["start", "--install-service"])
        self.assertEqual([a for a in self.ran if a[:2] not in (["schtasks", "/Query"], ["launchctl", "print"])], [])   # nothing created or started
        return rc, buf.getvalue()

    def test_service_managed_is_a_success_with_the_restart_command(self):
        rc, out = self._install(mac=True, installed=True)
        self.assertEqual(rc, 0)
        self.assertIn("already installed and running", out)
        self.assertIn("launchctl kickstart -k gui/$(id -u)/io.chouette.viewer", out)
        self.assertNotIn(" stop`", out)

    def test_windows_task_is_a_success_with_the_restart_commands(self):
        rc, out = self._install(mac=False, installed=True)
        self.assertEqual(rc, 0)
        self.assertIn("schtasks /End /TN Chouette\n  schtasks /Run /TN Chouette", out)

    def test_plain_start_is_told_to_stop_first(self):
        for mac in (True, False):
            rc, out = self._install(mac=mac, installed=False)
            self.assertEqual(rc, 1)
            self.assertIn(" stop` first", out)

    def test_plain_start_on_a_booted_out_service_port_is_told_to_stop_first(self):
        for mac in (True, False):
            rc, out = self._install(mac=mac, installed=True, rec=True)
            self.assertEqual(rc, 1)
            self.assertIn(" stop` first", out)
        self.pid_info = (T0 + 5000, "python3 /x/chat_server.py --no-open")     # stale record: the service answers
        self.assertEqual(self._install(mac=True, installed=True, rec=True)[0], 0)

    def test_other_data_dir_viewer_is_still_refused(self):
        for mac in (True, False):
            rc, out = self._install(mac=mac, installed=True, ident="0123456789abcdef")
            self.assertEqual(rc, 1)
            self.assertIn("pick another: --port N", out)
            self.assertNotIn(" stop`", out)


class ServiceWorld(CliBase):
    """Two viewers on one data dir, or a config that names a port nobody serves: a fake launchd / schtasks and a port table."""
    def setUp(self):
        super().setUp()
        c = self.cli
        c.IS_MAC, c.IS_WIN = True, False
        self.live, self.held = {}, {}          # port -> who serves it; port -> HTTP status of another app (0 = silent)
        self.loaded = False
        self.gone = self.dead = False          # its code folder is missing; launchd refuses to load it
        self.task = None                       # Windows: the task's argument text
        clock = iter(range(0, 100000, 5))
        c._now = lambda: next(clock)
        c._urlopen = self._ask
        c.port_bound = lambda port: port in self.live or port in self.held
        c._run, c._run_out = self._tool, lambda argv: self._xml()
        c._Popen = self._popen
        self._kill.stop()
        self._kill = mock.patch.object(c.os, "kill", self._end)
        self._kill.start()
        self._config(9000)

    def _config(self, port):
        with open(self.cfg, "w", encoding="utf-8") as f:
            json.dump({"port": port}, f)

    def _cfg_port(self):
        with open(self.cfg, encoding="utf-8") as f:
            return json.load(f)["port"]

    def _ask(self, url, timeout=None):
        port = int(url.split(":")[2].split("/")[0])
        self.up, self.foreign = port in self.live, self.held.get(port, 0)
        return self._fake_urlopen(url, timeout)

    def _popen(self, argv, **kw):
        self.spawned.append(argv)
        port = int(argv[argv.index("--port") + 1]) if "--port" in argv else self.cli.configured_port()
        self.live[port] = "plain"
        return _Proc()

    def _end(self, pid, sig):
        self.killed.append(pid)
        self.live = {p: w for p, w in self.live.items() if w != "plain"}

    def _serve(self):
        """The service comes up as the real one does: its own argv, then the config file; no shell variable."""
        args = " ".join(self.cli._service_args())
        if self.gone or self.dead:
            return
        port = int(args.split("--port ")[1].split()[0]) if "--port " in args else self._cfg_port()
        if port not in self.held:
            self.live.setdefault(port, "service")

    def _tool(self, argv):
        self.ran.append(argv)
        if argv[:2] == ["launchctl", "print"]:
            return 0 if self.loaded else 113
        if argv[:2] == ["launchctl", "bootstrap"]:
            if self.loaded or self.dead:
                return 5
            self.loaded = True
            self._serve()
            return 0
        if argv[1] == "/Query":
            return 0 if self.task else 1
        if argv[1] == "/Create":
            if self.task:
                return 1
            self.task = argv[-1].split('" ', 1)[1]
            return 0
        self._serve()                          # schtasks /Run
        return 0

    def _xml(self):
        return "<Arguments>%s</Arguments>" % self.task.replace('"', "&quot;") if self.task else ""

    def _windows(self):
        c = self.cli
        c.IS_MAC, c.IS_WIN = False, True
        c._home = lambda p: self.tmp if p.endswith(".mailbox-mcp") else os.path.join(self.tmp, "home")    # our data dir is the default one

    def _plist(self):
        return self.cli.mac_plist_path(self.cli.mac_label())

    def _service(self, code=ROOT, port=9000, loaded=True, data=None):
        """An installed service; `loaded` = running on `port`, unless its code is gone."""
        os.makedirs(os.path.dirname(self._plist()), exist_ok=True)
        with open(self._plist(), "w", encoding="utf-8") as f:
            f.write(self.cli.build_plist(self.cli.mac_label(), port, data or self.tmp, code=code))
        self.loaded = loaded
        self.gone = not os.path.exists(os.path.join(code, "chat_server.py"))
        if loaded and not self.gone:
            self.live[port] = "service"

    def _plain(self, port):
        with open(os.path.join(self.tmp, "chouette.pid"), "w", encoding="utf-8") as f:
            json.dump({"pid": 555, "port": port, "started": T0}, f)
        self.live[port] = "plain"

    def _clone(self, there=True):
        d = os.path.join(self.tmp, "clone-a")
        if there:
            os.makedirs(d, exist_ok=True)
            open(os.path.join(d, "chat_server.py"), "w", encoding="utf-8").close()
        return d

    def _main(self, *argv, **env):
        buf = io.StringIO()
        with mock.patch("sys.stdout", new=buf), mock.patch.dict(os.environ, env):
            rc = self.cli.main(list(argv))
        return rc, buf.getvalue()

    def _install(self, *flags, **env):
        return self._main("start", "--install-service", *flags, **env)

    def test_install_on_another_port_moves_the_plain_viewer(self):
        for windows in (False, True):
            if windows:
                self._windows()
                self.live, self.killed = {}, []
                self._config(9000)
            self._plain(9000)
            rc, out = self._install("--port", "9100")
            self.assertEqual((rc, self.killed, self.live, self._cfg_port()), (0, [555], {9100: "service"}, 9100), out)
            self.assertFalse(os.path.exists(os.path.join(self.tmp, "chouette.pid")))

    def test_install_never_stops_a_viewer_it_cannot_prove(self):
        self._plain(9000)
        self.pid_info = None
        rc, out = self._install("--port", "9100")
        self.assertEqual((rc, self.killed, self.live, self._cfg_port()), (1, [], {9000: "plain"}, 9000), out)
        self.assertIn("Nothing started", out)
        self.assertFalse(os.path.exists(self._plist()))

    def test_install_leaves_the_plain_viewer_when_the_kept_plist_names_another_port(self):
        self._service(port=9300, loaded=False)
        self._plain(9000)
        rc, out = self._install("--port", "9100")
        self.assertEqual((rc, self.killed, self.live, self._cfg_port()), (1, [], {9000: "plain"}, 9000), out)
        self.assertIn(" stop` first", out)

    def test_install_over_a_stopped_service_moves_the_plain_viewer_too(self):
        self._service(loaded=False)
        self._plain(9000)
        rc, out = self._install("--port", "9100")
        self.assertEqual((rc, self.killed, self.live), (0, [555], {9100: "service"}), out)

    def test_refused_install_leaves_the_config_unchanged(self):
        for status in (404, 0):                # another app that answers, and one that only holds the port
            self.held = {9100: status}
            for installed in (False, True):
                if installed:
                    self._service()
                rc, out = self._install("--port", "9100")
                self.assertEqual((rc, self._cfg_port()), (1, 9000), out)
                self.assertIn("ort 9100 is ", out)
                self.assertNotIn("bootstrap", str(self.ran))
            os.remove(self._plist())
            self.live = {}

    def test_kept_plist_naming_another_port_leaves_the_config_unchanged(self):
        self._service(port=9300)
        rc, out = self._install("--port", "9100")
        self.assertEqual((rc, self._cfg_port()), (1, 9000))
        self.assertIn("set to port 9300", out)

    def test_windows_create_failure_leaves_the_config_unchanged(self):
        self._windows()
        self._plain(9000)
        self.cli._run = lambda argv: 1         # access denied, and no task exists
        rc, out = self._install("--port", "9100")
        self.assertEqual((rc, self._cfg_port(), self.killed), (1, 9000, []), out)

    def test_unsupported_platform_leaves_the_config_unchanged(self):
        self.cli.IS_MAC = False
        self._plain(9000)
        rc, out = self._install("--port", "9100")
        self.assertEqual((rc, self._cfg_port(), self.killed), (2, 9000, []), out)

    def test_install_waits_on_the_port_the_service_really_uses(self):
        rc, out = self._install(CHOUETTE_PORT="9200")
        self.assertEqual((rc, self.live), (0, {9000: "service"}), out)
        self.assertIn("CHOUETTE_PORT=9200 in this shell does not reach the service", out)
        with open(self._plist(), "rb") as f:
            self.assertEqual(plistlib.load(f)["ProgramArguments"][-1], "--no-open")
        with mock.patch.dict(os.environ, {"CHOUETTE_PORT": "9200"}):
            self.assertEqual(self.cli.service_port(), 9000)

    def test_windows_install_names_the_shell_variable_when_nothing_answers(self):
        self._windows()
        rc, out = self._install(CHOUETTE_PORT="9200")
        self.assertEqual(rc, 1)
        self.assertIn("check port 9000 from the config file too", out)

    def test_plain_start_beside_the_running_service_starts_nothing(self):
        self._service()
        rc, out = self._main("start", "--port", "9100")
        self.assertEqual((rc, self.spawned, self.live, self._cfg_port()), (1, [], {9000: "service"}, 9000), out)
        self.assertIn("already runs on port 9000", out)
        self.assertIn(self.cli.service_reinstall_cmd(9100), out)

    def test_windows_plain_start_beside_the_running_service_starts_nothing(self):
        self._windows()
        self.task = '"%s" --no-open' % os.path.join(ROOT, "chat_server.py")
        self.live = {9000: "service"}
        rc, out = self._main("start", "--port", "9100")
        self.assertEqual((rc, self.spawned), (1, []), out)
        self.assertIn(self.cli.service_reinstall_cmd(9100), out)
        self._plain(9000)                      # the recorded viewer answers there, not the task: it moves as before
        self.assertEqual(self._main("start", "--port", "9100")[0], 0)
        self.assertEqual((self.killed, self.live), ([555], {9100: "plain"}))

    def test_plain_start_while_the_service_still_runs_on_its_old_port(self):
        self._service()
        self._config(9100)                     # saved, but the service was not restarted yet
        rc, out = self._main("start")
        self.assertEqual((rc, self.spawned), (1, []), out)
        self.assertIn(self.cli.service_restart_cmd(), out)

    def test_plain_start_beside_a_service_that_cannot_be_this_viewer(self):
        for kw in ({"loaded": False}, {"code": self._clone(there=False)}, {"data": os.path.join(self.tmp, "other")}):
            self.live, self.spawned = {}, []
            self._config(9000)
            self._service(**kw)
            rc, out = self._main("start", "--port", "9100")
            self.assertEqual((rc, len(self.spawned)), (0, 1), (kw, out))
            os.remove(os.path.join(self.tmp, "chouette.pid"))

    def test_install_names_the_other_clone_the_service_runs(self):
        for loaded, port in ((True, "9000"), (True, "9100"), (False, "9000")):
            self.live = {}
            self._service(code=self._clone(), loaded=loaded)
            with open(self._plist(), "rb") as f:
                before = f.read()
            rc, out = self._install("--port", port)
            self.assertEqual((rc, self._cfg_port()), (1, 9000), out)
            self.assertIn("runs the code in %s," % self._clone(), out)
            self.assertIn(self.cli.service_reinstall_cmd(int(port)), out)
            self.assertNotIn("already installed and running", out)
            with open(self._plist(), "rb") as f:
                self.assertEqual(f.read(), before)

    def test_windows_install_names_the_other_clone_the_task_runs(self):
        self._windows()
        self.live = {9000: "service"}
        self.task = '"%s" --no-open' % os.path.join(self._clone(), "chat_server.py")
        rc, out = self._install()
        self.assertEqual(rc, 1)
        self.assertIn("runs the code in %s," % self._clone(), out)
        self.assertIn(self.cli.service_reinstall_cmd(9000), out)
        for text in ("chat_server.py --no-open", '"%s" --no-open' % os.path.join(self.tmp, "a?b", "chat_server.py")):
            self.task = text                   # no folder, or a garbled one: unknown, so as before
            self.assertEqual(self._install()[0], 0)

    def test_same_folder_by_another_name_is_not_another_clone(self):
        link = os.path.join(self.tmp, "link")
        try:
            os.symlink(ROOT, link)
        except (OSError, NotImplementedError):
            self.skipTest("no symlinks here")
        self._service(code=link)
        rc, out = self._install()
        self.assertEqual(rc, 0)
        self.assertIn("already installed and running", out)

    def test_install_over_a_service_whose_folder_is_gone(self):
        gone = self._clone(there=False)
        for loaded in (True, False):
            self._service(code=gone, loaded=loaded)
            rc, out = self._install()
            self.assertEqual(rc, 1)
            self.assertIn("missing or has no viewer code: " + gone, out)
            self.assertIn(self.cli.service_reinstall_cmd(9000), out)
            self.assertNotIn("kickstart", out)

    def test_doctor_advice_for_an_installed_service(self):
        self.assertIsNone(self.cli.service_fix(9000))
        self._service()
        self._config(9100)
        self.assertEqual(self.cli.service_fix(9100), self.cli.service_restart_cmd())
        self.assertIn(self.cli.service_reinstall_cmd(9200), self.cli.service_fix(9200))
        self.loaded = False
        self.assertEqual(self.cli.service_fix(9100), "launchctl bootstrap gui/$(id -u) " + self.cli._shq(self._plist()))
        self._service(code=self._clone(there=False))
        self.assertIn(self.cli.service_reinstall_cmd(9100), self.cli.service_fix(9100))
        self._service(data=os.path.join(self.tmp, "other"))
        self.assertIsNone(self.cli.service_fix(9100))


    def test_doctor_keeps_start_while_a_recorded_viewer_runs(self):
        self._service(port=9100, loaded=False)
        self._config(9100)
        self._plain(9000)
        self.assertIsNone(self.cli.service_fix(9100))       # `bootstrap` would add a second viewer; `start` moves this one
        self.pid_info = None                                # cannot tell: the same
        self.assertIsNone(self.cli.service_fix(9100))
        self.pid_info = (T0, "/usr/bin/other")              # the pid was reused: no viewer
        self.assertIn("launchctl bootstrap", self.cli.service_fix(9100))

    def test_pipx_install_is_not_told_to_install_a_service(self):
        self.assertTrue(self.cli.service_reinstall_cmd(9100).endswith(" start --port 9100 --install-service"))
        self.cli.IS_CLONE = False
        self.assertTrue(self.cli.service_reinstall_cmd(9100).endswith(" start --port 9100"))
        self._service()
        rc, out = self._main("start", "--port", "9100")
        self.assertEqual((rc, self.spawned), (1, []))
        self.assertNotIn("--install-service", out)

    def test_failed_bootstrap_after_a_stop_brings_the_viewer_back(self):
        for kept in (False, True):
            self.live, self.killed, self.spawned, self.dead = {}, [], [], True
            self._config(9000)
            if kept:
                self._service(loaded=False)
            self._plain(9000)
            rc, out = self._install("--port", "9100")
            self.assertEqual((rc, self.killed, self.live), (1, [555], {9100: "plain"}), out)
            self.assertNotIn("kickstart", out)

    def test_failed_bootstrap_without_a_stop_names_the_next_step(self):
        self.dead = True
        rc, out = self._install()
        self.assertEqual((rc, self.live), (1, {}))
        self.assertIn(self.cli.start_cmd(9000), out)

    def test_windows_second_data_dir_never_touches_the_default_task(self):
        self._windows()
        self.task = '"%s" --no-open' % os.path.join(ROOT, "chat_server.py")
        self.assertEqual(self.cli.service_fix(9000), self.cli.service_restart_cmd())
        self.cli._home = lambda p: os.path.join(self.tmp, "home")       # MAILBOX_DIR is no longer the default folder
        self.assertIsNone(self.cli.service_fix(9000))
        self.live = {9000: "by hand"}                                   # this dir's own viewer, not the task's
        rc, out = self._main("start", "--port", "9100")
        self.assertEqual((rc, len(self.spawned)), (0, 1), out)
        self.assertNotIn("schtasks", out)

    def test_a_shell_command_in_the_plist_is_not_a_path(self):
        self._service()
        with open(self._plist(), "rb") as f:
            pl = plistlib.load(f)
        pl["ProgramArguments"] = ["/bin/sh", "-c", "/usr/bin/python3 " + os.path.join(self._clone(), "chat_server.py")]
        with open(self._plist(), "wb") as f:
            plistlib.dump(pl, f)
        self.assertIsNone(self.cli.service_script())
        rc, out = self._install()
        self.assertEqual(rc, 0)
        self.assertIn("already installed and running", out)

    def _follow(self, text, again, depth=0):
        """Do what the printed lines say, as a person would, and go on with what those commands print."""
        self.assertLess(depth, 5, "advice loops: " + text)
        c = self.cli
        if " stop` first" in text:
            self._main("stop")
            return self._follow(self._main(*again)[1], again, depth + 1)
        for line in [ln.split(" — fix: ")[-1].strip() for ln in text.splitlines()]:
            if line.startswith(c.cli_cmd() + " "):
                argv = line[len(c.cli_cmd()) + 1:].split()
                rc, out = self._main(*argv)
                if rc:
                    self._follow(out, argv, depth + 1)
            elif re.match(r"launchctl (kickstart|bootout)|schtasks /(End|Run)", line):
                self.assertTrue(self.loaded or "kickstart" not in line, line)
                self.live = {p: w for p, w in self.live.items() if w != "service"}
                self.loaded = self.loaded and "bootout" not in line
                if "kickstart" in line or "/Run" in line:
                    self._serve()
            elif line.startswith("launchctl bootstrap"):
                self.assertEqual(self._tool(["launchctl", "bootstrap"]), 0)
            elif line.startswith("rm "):
                os.remove(self._plist())
                self.gone = False
            elif line.startswith("schtasks /Delete"):
                self.task, self.gone = None, False

    def test_following_the_advice_ends_with_one_viewer(self):
        """Config says 9100, nothing answers there; a loaded service still runs on 9000, a recorded viewer on 9200."""
        for state, rec, clone, code, ask in itertools.product(("loaded", "booted out", "windows task"), (True, False), (True, False),
                                                              ("own", "other", "missing"), ("doctor", "start", "install")):
            if ask == "install" and not clone:
                continue                       # refused with its own text
            with self.subTest(state=state, rec=rec, clone=clone, code=code, ask=ask):
                self.tearDown()
                self.setUp()
                self.cli.IS_CLONE = clone
                folder = ROOT if code == "own" else self._clone(there=code == "other")
                if state == "windows task":
                    self._windows()
                    self.task, self.gone = '"%s" --no-open' % os.path.join(folder, "chat_server.py"), code == "missing"
                else:
                    self._service(code=folder, loaded=state == "loaded")
                self._config(9100)
                if rec:
                    self._plain(9200)
                if ask == "doctor":
                    argv, text = ["start"], self.cli.service_fix(9100) or self.cli.cli_cmd() + " start"
                else:
                    argv = ["start"] + (["--install-service"] if ask == "install" else [])
                    rc, text = self._main(*argv)
                    text = text if rc else ""
                self._follow(text, argv)
                self.assertEqual(list(self.live), [9100], text)


class PortInUse(unittest.TestCase):
    """chat_server.run(): a taken port is one line and exit 1; any other OSError still raises."""
    def _run(self, err, argv=()):
        from tests import _load
        srv = _load.load()
        demo = _load.chouette("demo")
        import http.server

        def refuse(*a, **k):
            raise OSError(err, "bind")
        out = io.StringIO()
        with mock.patch.object(srv, "ThreadingHTTPServer", refuse), \
                mock.patch.object(http.server, "ThreadingHTTPServer", refuse), \
                mock.patch.object(demo, "install", lambda *a: None), \
                mock.patch.object(srv, "ui_prefs_memory_only", lambda p: None), \
                mock.patch.object(srv, "pl_reqs_memory_only", lambda: None), \
                mock.patch.object(srv, "argv", list(argv)), mock.patch("sys.stderr", new=out):
            return srv.run(), out.getvalue(), srv.PORT

    def test_port_in_use_is_one_line(self):
        for argv in ((), ("--demo",)):
            rc, err, port = self._run(errno.EADDRINUSE, argv)
            self.assertEqual((rc, err), (1, "Port %d is in use — pick another: --port N\n" % port), argv)

    def test_other_os_error_still_raises(self):
        with self.assertRaises(OSError):
            self._run(errno.EACCES)


class ServicePort(CliBase):
    """A service on one port does not own a --demo / second instance on another (Refs #11)."""
    def setUp(self):
        super().setUp()
        c = self.cli
        c.IS_MAC, c.IS_WIN = True, False
        self.plist = c.mac_plist_path(c.mac_label())
        os.makedirs(os.path.dirname(self.plist), exist_ok=True)
        with open(self.plist, "w", encoding="utf-8") as f:
            f.write(c.build_plist(c.mac_label(), 8799, self.tmp))     # config port 8799: no --port flag in the argv
        self.up = True

    def _pidfile(self, pid, port):
        with open(os.path.join(self.tmp, "chouette.pid"), "w", encoding="utf-8") as f:
            json.dump({"pid": pid, "port": port, "started": T0}, f)

    def _main(self, argv):
        buf = io.StringIO()
        with mock.patch("sys.stdout", new=buf):
            rc = self.cli.main(argv)
        return rc, buf.getvalue()

    def test_service_port_from_plist(self):
        self.assertEqual(self.cli.service_port(), 8799)
        with open(self.plist, "w", encoding="utf-8") as f:
            f.write(self.cli.build_plist(self.cli.mac_label(), 9000, self.tmp))
        self.assertEqual(self.cli.service_port(), 9000)
        self.assertFalse(self.cli.svc_owns(8799))

    def test_flagless_service_of_other_data_dir_uses_its_own_config(self):
        other = os.path.join(self.tmp, "svcdata")
        os.makedirs(other)
        with open(self.plist, "w", encoding="utf-8") as f:
            f.write(self.cli.build_plist(self.cli.mac_label(), 8799, other))
        self.cli.save_port(8899)                                   # caller's data dir says 8899
        self.assertEqual(self.cli.service_port(), 8799)           # service dir has no config: default port
        self.assertFalse(self.cli.svc_owns(8899))
        with open(os.path.join(other, "config.local.json"), "w", encoding="utf-8") as f:
            json.dump({"port": 9100}, f)
        self.assertEqual(self.cli.service_port(), 9100)

    def test_stop_other_port_kills_recorded_pid(self):
        self._pidfile(777, 18799)
        self.cli._sleep = lambda s: setattr(self, "up", False)
        rc, out = self._main(["stop", "--port", "18799"])
        self.assertEqual(rc, 0)
        self.assertEqual(self.killed, [777])
        self.assertNotIn("Managed by a service", out)

    def test_stop_plain_start_while_the_service_is_booted_out(self):
        self._pidfile(777, 8799)
        self.cli._sleep = lambda s: setattr(self, "up", False)
        rc, out = self._main(["stop"])
        self.assertEqual((rc, self.killed), (0, [777]))
        self.assertNotIn("Managed by a service", out)

    def test_stop_service_port_still_refused(self):
        self._pidfile(777, 8799)
        self.pid_info = (T0 + 5000, "python3 /x/chat_server.py --no-open")    # stale record, pid reused
        rc, out = self._main(["stop"])
        self.assertEqual(rc, 0)
        self.assertEqual(self.killed, [])
        self.assertIn("Managed by a service", out)

    def test_stop_unrecorded_answering_port_hints(self):
        rc, out = self._main(["stop", "--port", "18799"])
        self.assertEqual(rc, 0)
        self.assertEqual(self.killed, [])
        self.assertIn("was not started with", out)

    def _hand_started_while_booted_out(self):
        self.cli._run = lambda argv: self.ran.append(argv) or (113 if argv[:2] == ["launchctl", "print"] else 1)

    def test_hand_started_viewer_is_not_the_booted_out_service(self):
        self._hand_started_while_booted_out()
        rc, out = self._main(["status"])
        self.assertEqual(rc, 0)
        self.assertIn("something answers on 8799 (no run record)", out)
        self.assertIn("installed (port 8799), not loaded", out)
        rc, out = self._main(["stop"])
        self.assertEqual((rc, self.killed), (0, []))
        self.assertNotIn("Managed by a service", out)
        self.assertIn("Ctrl+C", out)
        rc, out = self._main(["start", "--install-service"])
        self.assertEqual(rc, 1)
        self.assertNotIn("already installed and running", out)
        self.assertEqual({tuple(a) for a in self.ran}, {("launchctl", "print", "gui/4242/io.chouette.viewer")})   # read-only

    def test_only_a_clear_answer_reads_as_not_loaded(self):
        for rc, want in ((0, True), (113, False), (1, None), (None, None)):
            self.cli._run = lambda argv, rc=rc: rc
            self.assertIs(self.cli.service_loaded(), want)
            self.assertEqual(self.cli.svc_owns(8799), want is not False)
            self.assertEqual("not loaded" in self._main(["status"])[1], want is False)

    def test_status_other_port_not_owned_by_service(self):
        rc, out = self._main(["status", "--port", "18799"])
        self.assertEqual(rc, 0)
        self.assertIn("something answers on 18799 (no run record)", out)
        self.assertIn("installed (port 8799)", out)
        rc, out = self._main(["status", "--port", "8799"])
        self.assertNotIn("no run record", out)


if __name__ == "__main__":
    unittest.main()


class RedcheckHelp(CliBase):
    def test_help_is_own_usage_exit_0(self):
        buf = io.StringIO()
        with mock.patch("sys.stdout", new=buf):
            self.assertEqual(self.cli.cmd_redcheck(["--help"]), 0)
            self.assertEqual(self.cli.cmd_redcheck([]), 2)
        out = buf.getvalue()
        self.assertIn("usage: chouette redcheck", out)
        self.assertNotIn("seeds", out)
        self.assertEqual(self.spawned, [])
