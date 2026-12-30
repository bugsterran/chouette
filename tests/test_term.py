"""«터미널로»: tty/app detection, termApp setting, POST /api/term/focus validation. No real ps/osascript/files."""
import io
import json
import unittest

from tests._load import chouette, load

term = chouette("term")
SID = "aa11aa11-1111-4111-8111-111111111111"
SID2 = "bb22bb22-2222-4222-8222-222222222222"


class _Run:
    def __init__(self, out):
        self.out, self.calls = out, []

    def __call__(self, argv, **kw):
        self.calls.append(argv)
        o = self.out(argv) if callable(self.out) else self.out
        return type("R", (), {"stdout": o, "stderr": ""})()


class Base(unittest.TestCase):
    def patch(self, mod, name, val):
        old = getattr(mod, name)
        setattr(mod, name, val)
        self.addCleanup(setattr, mod, name, old)


class Detect(Base):
    def setUp(self):
        self.patch(term, "IS_MAC", True)
        self.patch(term, "_TTY_CACHE", {})
        self.patch(term, "_TTY_FAIL", [0.0])

    def test_app_of_env(self):
        self.assertEqual(term.app_of_env("claude --x TERM_PROGRAM=iTerm.app HOME=/h"), "iterm")
        self.assertEqual(term.app_of_env("claude TERM_PROGRAM=Apple_Terminal"), "apple")
        self.assertEqual(term.app_of_env("claude TERM_PROGRAM=tmux LC_TERMINAL=iTerm2"), "other")
        self.assertEqual(term.app_of_env("claude LC_TERMINAL=iTerm2"), "iterm")
        self.assertEqual(term.app_of_env("claude TERM_PROGRAM=ghostty TERM_PROGRAM_VERSION=1.4.0"), "ghostty")
        self.assertEqual(term.app_of_env("claude"), "other")

    def test_attach_maps_official_and_argv(self):
        av = {"101": {"sessionId": SID}}
        snap = [("101", "1", "claude"), ("202", "1", "/usr/bin/claude --resume " + SID2), ("303", "1", "vim " + SID2)]
        self.patch(term, "_av_cache", [0.0, av])
        self.patch(term, "_ps_snap_cache", [0.0, snap])
        run = _Run("101 ttys003 claude TERM_PROGRAM=iTerm.app\n202 ?? claude --resume x TERM_PROGRAM=Apple_Terminal\n")
        self.patch(term.subprocess, "run", run)
        rows = [{"sid": SID, "state": "wait"}, {"sid": SID2, "state": "tool"},
                {"sid": SID, "state": "done"}, {"sid": "g", "ext": True}]
        term.term_attach(rows)
        self.assertEqual(rows[0]["term"], {"app": "iterm", "tty": "ttys003"})
        self.assertIsNone(rows[1]["term"])          # "??" = no tty
        self.assertIsNone(rows[2]["term"])          # ended row
        self.assertIsNone(rows[3]["term"])          # external row without a hook pid: no terminal, no extra probe
        self.assertEqual(run.calls, [["ps", "-Ewwo", "pid=,tty=,command=", "-p", "101,202"]])
        term.term_attach(rows)                      # cached: no second fork
        self.assertEqual(len(run.calls), 1)

    def test_noproc_row_offers_attach(self):
        self.patch(term, "_av_cache", [0.0, {}])
        self.patch(term, "_ps_snap_cache", [0.0, []])
        self.patch(term, "waiting_now", lambda: {SID: {"id": "ab12"}, SID2: {"id": "a b"}})
        rows = [{"sid": s, "state": "ask", "noproc": True} for s in (SID, SID2)]
        term.term_attach(rows)
        self.assertEqual([r["term"] for r in rows], [{"app": "bg", "tty": None}] * 2)
        got = [term.term_focus(s, rows, "auto")[1] for s in (SID, SID2)]
        self.assertEqual([(g["how"], g["cmd"]) for g in got], [("bg", "claude attach ab12"), ("bg", "")])   # a bad id gives no command

    def test_attach_marks_background_job(self):
        host = "/x/claude.exe --bg-pty-host /tmp/cc-daemon-501/a/pty/5a49e0bd.sock 140 36 -- /x/claude.exe --session-id " + SID
        snap = [("50", "1", host), ("101", "50", "claude --resume " + SID)]
        self.patch(term, "_av_cache", [0.0, {}])
        self.patch(term, "_ps_snap_cache", [0.0, snap])
        self.patch(term.subprocess, "run", _Run("101 ttys004 claude HOME=/h\n"))   # tty-less host, but a pty for the child
        rows = [{"sid": SID, "state": "wait"}]
        term.term_attach(rows)
        self.assertEqual(rows[0]["term"], {"app": "bg", "tty": None})
        self.patch(term, "_av_cache", [0.0, {101: {"sessionId": SID, "kind": "background", "id": "5a49e0bd"}}])
        self.patch(term, "_ps_snap_cache", [0.0, [("101", "1", "claude")]])
        term.term_attach(rows)                      # official kind alone is enough
        self.assertEqual(rows[0]["term"]["app"], "bg")

    def _bg_snap(self, spawner_alive):
        daemon = '/x/claude.exe daemon run --origin transient --spawned-by {"label":"claude","cwd":"/r","pid":68658}'
        host = "/x/claude.exe --bg-pty-host /tmp/cc-daemon-501/a/pty/5a49e0bd.sock 140 36 -- /x/claude.exe"
        snap = [("64603", "1", daemon), ("64614", "64603", host), ("64636", "64614", "claude --resume " + SID)]
        return snap + ([("68658", "1", "claude --resume " + SID2)] if spawner_alive else [])

    def test_background_job_jumps_to_spawner_terminal(self):
        self.patch(term, "_av_cache", [0.0, {}])
        self.patch(term, "_ps_snap_cache", [0.0, self._bg_snap(True)])
        self.patch(term.subprocess, "run", _Run("64636 ttys006 claude HOME=/h\n"
                                                "68658 ttys002 claude TERM_PROGRAM=iTerm.app LC_TERMINAL=iTerm2\n"))
        rows = [{"sid": SID, "state": "wait"}]
        term.term_attach(rows)
        self.assertEqual(rows[0]["term"], {"app": "iterm", "tty": "ttys002", "bg": True})

    def test_background_job_spawner_gone_or_unknown_stays_bg(self):
        self.patch(term, "_av_cache", [0.0, {}])
        self.patch(term, "_ps_snap_cache", [0.0, self._bg_snap(False)])
        self.patch(term.subprocess, "run", _Run("64636 ttys006 claude HOME=/h\n"))
        rows = [{"sid": SID, "state": "wait"}]
        term.term_attach(rows)
        self.assertEqual(rows[0]["term"], {"app": "bg", "tty": None})
        self.patch(term, "_TTY_CACHE", {})
        self.patch(term, "_ps_snap_cache", [0.0, self._bg_snap(True)])
        self.patch(term.subprocess, "run", _Run("64636 ttys006 claude\n68658 ttys002 claude TERM_PROGRAM=tmux\n"))
        term.term_attach(rows)
        self.assertEqual(rows[0]["term"], {"app": "bg", "tty": None})

    def test_bg_probe_keeps_foreign_expired_entry(self):
        self.patch(term, "_TTY_CACHE", {"777": (1.0, "ttys009", "iterm", None)})   # another row, past TTY_TTL
        self.patch(term.subprocess, "run", _Run("68658 ttys002 claude TERM_PROGRAM=iTerm.app\n"))
        t = term._bg_term(["64636"], {}, self._bg_snap(True))
        self.assertEqual(t, {"app": "iterm", "tty": "ttys002", "bg": True})
        self.assertIn("777", term._TTY_CACHE)

    def test_bg_spawner_pid_reused_by_non_claude_stays_bg(self):
        snap = self._bg_snap(False) + [("68658", "1", "/usr/bin/vim notes.txt")]
        run = _Run("68658 ttys002 vim TERM_PROGRAM=iTerm.app\n")
        self.patch(term.subprocess, "run", run)
        self.assertEqual(term._bg_term(["64636"], {}, snap), {"app": "bg", "tty": None})
        self.assertEqual(run.calls, [])             # no probe of the foreign pid

    def _orphan_snap(self, cwd="/r", acct="/acct", spawner=True):
        daemon = ('/x/claude.exe daemon run --json-path %s/daemon.json --origin transient '
                  '--spawned-by {"label":"claude","cwd":"%s","pid":68658}' % (acct, cwd))
        host = ("/x/claude.exe --bg-pty-host /tmp/cc-daemon-501/a/pty/5a49e0bd.sock 140 36 -- /x/claude.exe "
                "--resume /acct/projects/-r/%s.jsonl" % SID)
        snap = [("70000", "1", daemon), ("64614", "1", host), ("64636", "64614", "claude --resume " + SID)]
        return snap + ([("68658", "1", "claude --resume " + SID2)] if spawner else [])

    def test_orphaned_bg_host_finds_spawner_via_daemon(self):
        self.patch(term.subprocess, "run", _Run("68658 ttys002 claude TERM_PROGRAM=iTerm.app\n"))
        self.assertEqual(term._bg_term(["64636"], {}, self._orphan_snap()),
                         {"app": "iterm", "tty": "ttys002", "bg": True})
        self.assertEqual(term._bg_term(["64636"], {"64636": {"cwd": "/r", "kind": "background"}}, self._orphan_snap()),
                         {"app": "iterm", "tty": "ttys002", "bg": True})

    def test_orphaned_bg_host_mismatch_or_dead_stays_bg(self):
        self.patch(term.subprocess, "run", _Run("68658 ttys002 claude TERM_PROGRAM=iTerm.app\n"))
        bg = {"app": "bg", "tty": None}
        self.assertEqual(term._bg_term(["64636"], {}, self._orphan_snap(cwd="/other")), bg)
        self.assertEqual(term._bg_term(["64636"], {"64636": {"cwd": "/r2"}}, self._orphan_snap()), bg)
        self.assertEqual(term._bg_term(["64636"], {}, self._orphan_snap(acct="/acct2")), bg)
        self.assertEqual(term._bg_term(["64636"], {}, self._orphan_snap(spawner=False)), bg)
        two = self._orphan_snap() + [("70001", "1", self._orphan_snap()[0][2].replace("68658", "68659"))]
        self.assertEqual(term._bg_term(["64636"], {}, two), bg)   # ambiguous daemons

    def test_spawner_pid_strict(self):
        self.assertEqual(term._spawner_pid('d --spawned-by {"pid":68658} --x'), 68658)
        for bad in ('d --spawned-by {"pid":"68658"}', 'd --spawned-by {"pid":true}', 'd --spawned-by {bad',
                    'd --spawned-by [68658]', 'd --spawned-by {"pid":1}', "d"):
            self.assertIsNone(term._spawner_pid(bad))

    def test_sid_pids_int_keys_not_doubled(self):
        out = term._sid_pids({101: {"sessionId": SID}}, [("101", "1", "claude --resume " + SID2)])
        self.assertEqual(out, {SID: ["101"]})       # int av key vs str ps pid: same process, argv not re-added

    def test_probe_failure_is_cached(self):
        self.patch(term, "_av_cache", [0.0, {"101": {"sessionId": SID}}])
        self.patch(term, "_ps_snap_cache", [0.0, []])
        n = []

        def boom(*a, **k):
            n.append(1)
            raise OSError("x")
        self.patch(term.subprocess, "run", boom)
        self.patch(term, "warn_once", lambda *a, **k: None)
        rows = [{"sid": SID, "state": "wait"}]
        term.term_attach(rows)
        term.term_attach(rows)
        self.assertEqual(len(n), 1)
        self.assertIsNone(rows[0]["term"])

    def test_stale_entry_kept_when_reprobe_times_out(self):
        self.patch(term, "_av_cache", [0.0, {"101": {"sessionId": SID}}])
        self.patch(term, "_ps_snap_cache", [0.0, []])
        self.patch(term, "_TTY_CACHE", {"101": (1.0, "ttys003", "iterm", None)})   # long past TTY_TTL

        def slow(*a, **k):
            raise term.subprocess.TimeoutExpired("ps", 3)
        self.patch(term.subprocess, "run", slow)
        self.patch(term, "warn_once", lambda *a, **k: None)
        rows = [{"sid": SID, "state": "wait"}]
        term.term_attach(rows)
        self.assertEqual(rows[0]["term"], {"app": "iterm", "tty": "ttys003"})   # a pid's tty never changes

    def test_gone_pid_dropped_on_answer(self):
        self.patch(term, "_av_cache", [0.0, {"101": {"sessionId": SID}}])
        self.patch(term, "_ps_snap_cache", [0.0, []])
        self.patch(term, "_TTY_CACHE", {"101": (1.0, "ttys003", "iterm", None)})
        self.patch(term.subprocess, "run", _Run(""))          # ps answered without the pid = gone
        rows = [{"sid": SID, "state": "wait"}]
        term.term_attach(rows)
        self.assertIsNone(rows[0]["term"])


class Focus(Base):
    _real_resolve = staticmethod(term._resolve)
    ROW = {"sid": SID, "state": "wait", "term": {"app": "iterm", "tty": "ttys003"}}

    def setUp(self):
        self.patch(term, "IS_MAC", True)
        self.run = _Run("ok\n")
        self.patch(term.subprocess, "run", self.run)
        self.patch(term, "term_cfg", lambda: "auto")
        self.patch(term, "_resolve", lambda sid: (True, None))
        self.patch(term, "_JUMP_FAILS", {})
        self.warns = []
        self.patch(term, "warn_once", lambda key, msg, **k: self.warns.append((key, k.get("vars"))))

    def test_focus_argv_fixed_script(self):
        code, out = term.term_focus(SID, [dict(self.ROW)])
        self.assertEqual((code, out["how"], out["cmd"]), (200, "focused", "claude --resume " + SID))
        [argv] = self.run.calls
        self.assertEqual(argv[:2], ["osascript", "-e"])
        self.assertEqual(argv[2], term._SCRIPT_ITERM)       # script text is the constant — tty not interpolated
        self.assertNotIn("ttys003", argv[2])
        self.assertEqual(argv[3], "/dev/ttys003")

    def test_override_and_off(self):
        code, out = term.term_focus(SID, [dict(self.ROW)], cfg="apple")
        self.assertEqual(self.run.calls[-1][2], term._SCRIPT_APPLE)
        code, out = term.term_focus(SID, [dict(self.ROW)], cfg="ghostty")
        self.assertEqual(self.run.calls[-1][2], term._SCRIPT_GHOSTTY)
        self.assertEqual(self.run.calls[-1][3], "/dev/ttys003")
        code, out = term.term_focus(SID, [dict(self.ROW)], cfg="off")
        self.assertEqual((code, out["how"], out["cmd"]), (200, "off", "claude --resume " + SID))
        self.assertEqual(len(self.run.calls), 2)

    def test_ghostty_auto_focus_only(self):
        code, out = term.term_focus(SID, [dict(self.ROW, term={"app": "ghostty", "tty": "ttys013"})])
        self.assertEqual((code, out["how"]), (200, "focused"))
        [argv] = self.run.calls
        self.assertEqual(argv[2:], [term._SCRIPT_GHOSTTY, "/dev/ttys013"])
        for verb in ("input text", "send key", "perform action"):   # rule 7: focus only, never type into the tab
            self.assertNotIn(verb, term._SCRIPT_GHOSTTY)
        self.assertIn("ghostty", term.TERM_APPS)

    def test_unsupported_and_notfound(self):
        r = dict(self.ROW, term={"app": "other", "tty": "ttys003"})
        self.assertEqual(term.term_focus(SID, [r])[1]["how"], "unsupported")
        self.assertEqual(term.term_focus(SID, [dict(self.ROW, term=None)])[1]["how"], "unsupported")
        self.run.out = "notrunning\n"
        self.assertEqual(term.term_focus(SID, [dict(self.ROW)])[1]["how"], "notfound")
        self.run.out = ""
        self.assertEqual(term.term_focus(SID, [dict(self.ROW)])[1]["how"], "error")

    def test_rejects_not_visible_and_bad_tty_as_notfound(self):
        # 200 + notfound: the page showed every 400 here as a permission problem
        self.assertEqual(term.term_focus(SID, []), (200, {"ok": False, "how": "notfound", "cmd": "claude --resume " + SID,
                                                          "err": "session not live on screen"}))
        self.assertEqual(term.term_focus(SID, [dict(self.ROW, state="done")])[1]["how"], "notfound")
        for bad in ("../x", "ttys003; rm", "console", "ttys12345"):
            self.assertEqual(term.term_focus(SID, [dict(self.ROW, term={"app": "iterm", "tty": bad})])[1]["how"], "notfound")
        self.assertEqual(self.run.calls, [])

    def test_timeout_is_not_error_and_logged(self):
        def slow(*a, **k):
            raise term.subprocess.TimeoutExpired("osascript", 5)
        self.patch(term.subprocess, "run", slow)
        out = term.term_focus(SID, [dict(self.ROW)])[1]
        self.assertEqual(out["how"], "timeout")
        term.term_focus(SID, [dict(self.ROW)])
        self.assertEqual([w[0] for w in self.warns], ["term-jump-timeout"] * 2)
        self.assertEqual(self.warns[-1][1]["n"], 2)                # count carried in the line

    def test_background_job_never_offers_resume(self):
        bg = dict(self.ROW, term={"app": "bg", "tty": None})
        self.patch(term, "_av_cache", [0.0, {}])
        for cfg in (None, "iterm", "off"):
            out = term.term_focus(SID, [dict(bg)], cfg=cfg)[1]
            self.assertEqual((out["how"], out["cmd"]), ("bg", ""))
        self.patch(term, "_av_cache", [0.0, {"7": {"sessionId": SID, "kind": "background", "id": "5a49e0bd"}}])
        self.assertEqual(term.term_focus(SID, [dict(bg)])[1]["cmd"], "claude attach 5a49e0bd")
        self.patch(term, "_av_cache", [0.0, {"7": {"sessionId": SID, "kind": "background", "id": "-rf x"}}])
        self.assertEqual(term.term_focus(SID, [dict(bg)])[1]["cmd"], "")   # unsafe id: no command
        self.patch(term, "_resolve", lambda sid: (True, {"app": "bg", "tty": None}))
        self.assertEqual(term.term_focus(SID, [dict(self.ROW, term=None)])[1]["how"], "bg")
        self.assertEqual((self.run.calls, self.warns), ([], []))

    def test_command_names_the_account_folder(self):
        bg = dict(self.ROW, term={"app": "bg", "tty": None}, acct="work", acctDir="/h/my acc")
        self.patch(term, "_av_cache", [0.0, {"7": {"sessionId": SID, "kind": "background", "id": "5a49e0bd"}}])
        self.patch(term, "IS_WIN", False)
        self.assertEqual(term.term_focus(SID, [dict(bg)])[1]["cmd"], "CLAUDE_CONFIG_DIR='/h/my acc' claude attach 5a49e0bd")
        out = term.term_focus(SID, [dict(self.ROW, acctDir="/h/w")], cfg="off")[1]      # the resume fallback too
        self.assertEqual(out["cmd"], "CLAUDE_CONFIG_DIR=/h/w claude --resume " + SID)
        self.patch(term, "IS_WIN", True)
        self.assertEqual(term.term_focus(SID, [dict(bg)])[1]["cmd"], "$env:CLAUDE_CONFIG_DIR = '/h/my acc'; claude attach 5a49e0bd")
        self.patch(term, "_av_cache", [0.0, {}])
        self.assertEqual(term.term_focus(SID, [dict(bg)])[1]["cmd"], "")                # no id: still no command

    def test_background_job_in_spawner_tab_never_offers_resume(self):
        tagged = dict(self.ROW, term={"app": "iterm", "tty": "ttys003", "bg": True})

        def slow(*a, **k):
            raise term.subprocess.TimeoutExpired("osascript", 5)
        for av in ({}, {101: {"sessionId": SID, "kind": "background", "id": "5a49e0bd"}}):
            self.patch(term, "_av_cache", [0.0, av])
            self.run.out = "notfound\n"
            self.patch(term.subprocess, "run", self.run)
            out = term.term_focus(SID, [dict(tagged)])[1]
            self.assertEqual(out["how"], "notfound")
            self.assertEqual(out["cmd"], "claude attach 5a49e0bd" if av else "")
            self.patch(term.subprocess, "run", slow)
            out = term.term_focus(SID, [dict(tagged)])[1]
            self.assertEqual(out["how"], "timeout")
            self.assertNotIn("--resume", out["cmd"])
            self.assertTrue(out["cmd"] == "" or out["cmd"].startswith("claude attach "))
        self.patch(term, "_resolve", lambda sid: (True, {"app": "iterm", "tty": "ttys003", "bg": True}))
        out = term.term_focus(SID, [dict(self.ROW, term=None)])[1]   # request-time re-lookup path
        self.assertNotIn("--resume", out["cmd"])

    def test_off_not_logged(self):
        term.term_focus(SID, [dict(self.ROW)], cfg="off")
        self.assertEqual(self.warns, [])

    def test_unresolved_row_reresolves_once(self):
        seen = []
        self.patch(term, "_resolve", lambda sid: seen.append(sid) or (True, {"app": "iterm", "tty": "ttys009"}))
        out = term.term_focus(SID, [dict(self.ROW, term=None)])[1]
        self.assertEqual((out["how"], seen, self.run.calls[-1][3]), ("focused", [SID], "/dev/ttys009"))
        self.patch(term, "_resolve", lambda sid: (False, None))
        self.assertEqual(term.term_focus(SID, [dict(self.ROW, term=None)])[1]["how"], "notfound")

    def test_resolve_forces_probe_past_fail_cache(self):
        self.patch(term, "_resolve", Focus._real_resolve)
        self.patch(term, "agent_view", lambda: {"101": {"sessionId": SID}})
        self.patch(term, "_ps_snap", lambda: [])
        self.patch(term, "_TTY_CACHE", {})
        self.patch(term, "_TTY_FAIL", [9e18])                     # poll path is blocked
        self.run.out = lambda argv: "101 ttys007 claude TERM_PROGRAM=iTerm.app\n" if argv[0] == "ps" else "ok\n"
        self.assertEqual(term.term_focus(SID, [dict(self.ROW, term=None)])[1]["how"], "focused")
        self.assertEqual(self.run.calls[-1][3], "/dev/ttys007")


class ExtFocus(Base):
    """Codex rows: stored hook pid, else the `codex` process in the row's cwd; never `claude --resume`."""
    ROW = {"sid": SID, "state": "wait", "plat": "cx", "cwd": "/w/proj", "pid": 0, "term": None}
    PS = {"4507": "4507 ttys005 codex TERM_PROGRAM=iTerm.app", "4671": "4671 ?? codex app-server",
          "9001": "9001 ttys008 codex TERM_PROGRAM=iTerm.app"}

    def setUp(self):
        self.patch(term, "IS_MAC", True)
        self.patch(term, "_TTY_CACHE", {})
        self.patch(term, "_TTY_FAIL", [0.0])
        self.patch(term, "_CWD_CACHE", {})
        self.patch(term, "_CWD_FAIL", [0.0])
        self.patch(term, "_JUMP_FAILS", {})
        self.patch(term, "warn_once", lambda *a, **k: None)
        self.patch(term, "term_cfg", lambda: "auto")
        self.patch(term, "_resolve", lambda sid: self.fail("claude lookup used for an external row"))
        self.snap = [("4505", "1", "node /opt/homebrew/bin/codex"), ("4507", "4505", "/x/bin/codex"),
                     ("4671", "4507", "/y/bin/codex app-server"), ("777", "1", "claude --resume " + SID)]
        self.patch(term, "_ps_snap", lambda: self.snap)
        self.cwds = {"4507": "/w/proj", "4671": "/w/proj"}
        self.run = _Run(self.answer)
        self.patch(term.subprocess, "run", self.run)

    def answer(self, argv):
        if argv[0] == "ps":
            return "\n".join(self.PS[p] for p in argv[-1].split(",") if p in self.PS) + "\n"
        if argv[0] == "lsof":
            return "".join("p%s\nfcwd\nn%s\n" % (p, self.cwds[p]) for p in argv[-1].split(",") if p in self.cwds)
        return "ok\n"

    def test_stored_pid_reaches_osascript(self):
        code, out = term.term_focus(SID, [dict(self.ROW, pid=4507)])
        self.assertEqual((out["how"], out["cmd"]), ("focused", "codex resume " + SID))
        self.assertEqual(self.run.calls[-1][:2], ["osascript", "-e"])
        self.assertEqual(self.run.calls[-1][3], "/dev/ttys005")
        self.assertFalse([c for c in self.run.calls if c[0] == "lsof"])     # pid had a tty: no cwd scan

    def test_cwd_fallback_skips_ttyless_helper(self):
        out = term.term_focus(SID, [dict(self.ROW, pid=4671)])[1]       # hook pid = tty-less app-server
        self.assertEqual((out["how"], self.run.calls[-1][3]), ("focused", "/dev/ttys005"))
        lsof = [c for c in self.run.calls if c[0] == "lsof"]
        self.assertEqual(lsof[0][-1], "4507,4671")                          # only `codex` argv[0], not node/claude
        out = term.term_focus(SID, [dict(self.ROW)])[1]                     # no pid stored at all
        self.assertEqual((out["how"], self.run.calls[-1][3]), ("focused", "/dev/ttys005"))

    def test_ambiguous_or_missing_refuses(self):
        self.snap.append(("9001", "1", "/x/bin/codex"))
        self.cwds["9001"] = "/w/proj"
        out = term.term_focus(SID, [dict(self.ROW)])[1]
        self.assertEqual((out["how"], out["err"]), ("notfound", "several terminals in this folder"))
        self.assertFalse([c for c in self.run.calls if c[0] == "osascript"])
        self.cwds.clear()
        term._CWD_CACHE.clear()
        out = term.term_focus(SID, [dict(self.ROW)])[1]
        self.assertEqual((out["how"], out["cmd"]), ("notfound", "codex resume " + SID))

    def test_unknown_platform_has_no_command(self):
        out = term.term_focus(SID, [dict(self.ROW, plat="gm")])[1]
        self.assertEqual((out["how"], out["cmd"]), ("notfound", ""))
        self.assertNotIn("claude", json.dumps(out))

    def test_attach_uses_stored_pid(self):
        self.patch(term, "_av_cache", [0.0, {}])
        self.patch(term, "_ps_snap_cache", [0.0, []])
        rows = [dict(self.ROW, pid=4507)]
        term.term_attach(rows)
        self.assertEqual(rows[0]["term"], {"app": "iterm", "tty": "ttys005"})

    def test_attach_cwd_fallback_cached_and_refuses_ambiguous(self):
        self.patch(term, "_av_cache", [0.0, {}])
        self.patch(term, "_ps_snap_cache", [0.0, self.snap])
        self.patch(term, "_ps_snap", lambda: self.fail("poll path forked ps"))
        rows = [dict(self.ROW, pid=4671, state="ask")]                    # live shape: tty-less app-server pid
        term.term_attach(rows)
        self.assertEqual(rows[0]["term"], {"app": "iterm", "tty": "ttys005"})   # button reads «Terminal»
        term.term_attach(rows)
        self.assertEqual(len([c for c in self.run.calls if c[0] == "lsof"]), 1)  # cached: one lsof per TTL
        self.snap.append(("9001", "1", "/x/bin/codex"))
        self.cwds["9001"] = "/w/proj"
        term.term_attach(rows)
        self.assertIsNone(rows[0]["term"])                                  # two tabs in the folder: no guess


class Orca(Base):
    ENV = "claude TERM_PROGRAM=Orca ORCA_TERMINAL_HANDLE=term_a1-B2.c3 ORCA_TAB_ID=t1"
    ROW = {"sid": SID, "state": "wait", "term": {"app": "orca", "tty": "ttys004"}}

    def setUp(self):
        self.patch(term, "IS_MAC", True)
        self.patch(term, "term_cfg", lambda: "auto")
        self.patch(term, "_av_cache", [0.0, {"101": {"sessionId": SID}}])
        self.patch(term, "_ps_snap_cache", [0.0, []])
        self.patch(term, "_TTY_CACHE", {"101": (9e18, "ttys004", "orca", "term_a1-B2.c3")})
        self.patch(term, "_TTY_FAIL", [0.0])
        self.patch(term, "_JUMP_FAILS", {})
        self.patch(term, "warn_once", lambda *a, **k: None)
        self.patch(term.shutil, "which", lambda n, path=None: "/opt/homebrew/bin/orca" if n == "orca" else None)

    def fake(self, by_verb):
        calls = []

        def run(argv, **kw):
            calls.append(argv)
            rc, out = by_verb.get(argv[2] if argv[0] != "open" else "open", (0, ""))
            return type("R", (), {"returncode": rc, "stdout": out, "stderr": ""})()
        self.patch(term.subprocess, "run", run)
        return calls

    def test_detect_and_bad_handle(self):
        self.assertEqual(term.app_of_env(self.ENV), "orca")
        self.assertEqual(term.orca_handle_of_env(self.ENV), "term_a1-B2.c3")
        for bad in ("-rf", "a;b", "x" * 200, ""):
            self.assertIsNone(term.orca_handle_of_env("TERM_PROGRAM=Orca ORCA_TERMINAL_HANDLE=" + bad))

    def test_attach_keeps_handle_server_side(self):
        self.patch(term, "_TTY_CACHE", {})
        self.patch(term.subprocess, "run", _Run("101 ttys004 " + self.ENV + "\n"))
        rows = [{"sid": SID, "state": "wait"}]
        term.term_attach(rows)
        self.assertEqual(rows[0]["term"], {"app": "orca", "tty": "ttys004"})
        self.assertNotIn("term_a1", json.dumps(rows))
        self.assertEqual(term._orca_handle(SID), "term_a1-B2.c3")

    def test_switch_argv(self):
        calls = self.fake({})
        code, out = term.term_focus(SID, [dict(self.ROW)])
        self.assertEqual(out["how"], "focused")
        self.assertEqual(calls, [["/opt/homebrew/bin/orca", "terminal", "switch", "--terminal", "term_a1-B2.c3"]])

    def test_old_cli_falls_back_to_focus(self):
        calls = self.fake({"switch": (1, "error: unknown command 'switch'")})
        self.assertEqual(term.term_focus(SID, [dict(self.ROW)])[1]["how"], "focused")
        self.assertEqual([c[2] for c in calls], ["switch", "focus"])

    def test_stale_handle_app_only(self):
        calls = self.fake({"switch": (1, "terminal handle not found")})
        out = term.term_focus(SID, [dict(self.ROW)])[1]
        self.assertEqual((out["how"], out["hint"], out["cmd"]), ("app", "handle", "claude --resume " + SID))
        self.assertEqual(calls[-1], ["open", "-b", "com.stablyai.orca"])

    def test_missing_cli_app_fallback(self):
        self.patch(term.shutil, "which", lambda n, path=None: None)
        calls = self.fake({})
        out = term.term_focus(SID, [dict(self.ROW)])[1]
        self.assertEqual((out["how"], out["hint"]), ("app", "cli"))
        self.assertEqual(calls, [["open", "-b", "com.stablyai.orca"]])

    def test_non_mac_without_cli_unsupported(self):
        self.patch(term, "IS_MAC", False)
        self.patch(term.shutil, "which", lambda n, path=None: None)
        calls = self.fake({})
        self.assertEqual(term.term_focus(SID, [dict(self.ROW)])[1]["how"], "unsupported")
        self.assertEqual(calls, [])

    def test_linux_binary_name(self):
        self.patch(term.shutil, "which", lambda n, path=None: "/usr/bin/orca-ide" if n == "orca-ide" else None)
        calls = self.fake({})
        term.term_focus(SID, [dict(self.ROW)])
        self.assertEqual(calls[0][0], "/usr/bin/orca-ide")


class Setting(Base):
    def test_orca_accepted(self):
        store = {}
        self.patch(term, "_save_json", lambda n, d: store.__setitem__(n, d))
        self.patch(term, "_load", lambda n, d: store.get(n, d))
        self.assertEqual(term.term_set({"termApp": "orca"}), (200, {"ok": True, "termApp": "orca"}))
        self.assertEqual(term.term_cfg(), "orca")

    def test_cfg_roundtrip(self):
        store = {}
        self.patch(term, "_save_json", lambda n, d: store.__setitem__(n, d))
        self.patch(term, "_load", lambda n, d: store.get(n, d))
        self.assertEqual(term.term_cfg(), "auto")
        self.assertEqual(term.term_set({"termApp": "iterm"}), (200, {"ok": True, "termApp": "iterm"}))
        self.assertEqual(term.term_cfg(), "iterm")
        self.assertEqual(term.term_set({"termApp": "bash"})[0], 400)
        self.assertEqual(term.term_set(["iterm"])[0], 400)
        store[term.TERM_CFG_FILE] = {"termApp": "zzz"}
        self.assertEqual(term.term_cfg(), "auto")


class Route(Base):
    def post(self, path, body):
        cs = load()
        h = cs.Handler.__new__(cs.Handler)
        raw = body if isinstance(body, bytes) else json.dumps(body).encode()
        h.headers = {"Content-Length": str(len(raw)), "Origin": "http://127.0.0.1:%d" % cs.PORT}
        h.rfile = io.BytesIO(raw)
        got = {}
        h._send = lambda code, b, ct: got.update(code=code, body=json.loads(b))
        cs.Handler._POST_ROUTES[path](h, None)
        return got["code"], got["body"]

    def test_bad_sid_400(self):
        rp = chouette("routes_post")
        self.patch(rp, "term_focus", lambda *a: self.fail("must not reach focus"))
        for b in ({"sid": "../../x"}, {"sid": 5}, {}, ["x"], b"x" * 600):
            self.assertEqual(self.post("/api/term/focus", b)[0], 400)

    def test_focus_uses_server_rows(self):
        rp = chouette("routes_post")
        seen = []
        self.patch(rp, "sessions_rows", lambda **k: [{"sid": SID}])
        self.patch(rp, "term_focus", lambda sid, rows: seen.append((sid, rows)) or (200, {"ok": True}))
        self.assertEqual(self.post("/api/term/focus", {"sid": SID, "tty": "ttys001"})[0], 200)
        self.assertEqual(seen, [(SID, [{"sid": SID}])])

    def test_set_route(self):
        rp = chouette("routes_post")
        self.patch(rp, "term_set", lambda req: (200, {"ok": True, "termApp": req["termApp"]}))
        self.assertEqual(self.post("/api/term/set", {"termApp": "off"}), (200, {"ok": True, "termApp": "off"}))


if __name__ == "__main__":
    unittest.main()
