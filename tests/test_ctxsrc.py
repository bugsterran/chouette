"""«컨텍스트 출처» (chouette/ctxsrc.py): discovery, estimates, counts, validation, no content leakage.
Fixtures live in a temp dir; ctxsrc's path/lookup attributes are patched (never the live ~/.claude)."""
import io
import json
import os
import shutil
import tempfile
import unittest
from unittest import mock

from tests._load import load, chouette

load()
cx = chouette("ctxsrc")
cfg = chouette("config")      # owns read_bytes/read_text
cr = chouette("claude_roots")
SECRET = "SECRET-BODY-TEXT-do-not-leak"


class CtxSrcTest(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="chouette-ctx-"))
        t = self.tmp
        self.home = os.path.join(t, "home", ".claude")
        self.repo = os.path.join(t, "work", "repo")
        self.cwd = os.path.join(self.repo, "pkg", "sub")
        os.makedirs(self.cwd)
        os.makedirs(os.path.join(self.repo, ".git"))
        self._w(os.path.join(t, "work", "CLAUDE.md"), "outside git root")      # above the root: not loaded
        self._w(os.path.join(self.home, "CLAUDE.md"), "u" * 700)
        self._w(os.path.join(self.repo, "AGENTS.md"), "a" * 350)
        self._w(os.path.join(self.repo, "pkg", "CLAUDE.local.md"), "l" * 35)
        self._w(os.path.join(self.cwd, "CLAUDE.md"), SECRET)
        self._w(os.path.join(self.repo, ".claude", "rules", "style.md"), SECRET)
        proj = os.path.join(t, "projects")
        mem = os.path.join(proj, cx._slug(self.cwd), "memory")
        self._w(os.path.join(mem, "MEMORY.md"), "m" * 70)
        self._w(os.path.join(mem, "a.md"), SECRET)
        self._w(os.path.join(mem, "b.md"), SECRET)
        cj = os.path.join(t, "home", ".claude.json")
        self._w(cj, json.dumps({"mcpServers": {"ctx7": {"command": SECRET}, "shared": {}},
                                "projects": {self.cwd: {"mcpServers": {"pw": {"env": {"K": SECRET}}}}}}))
        self._w(os.path.join(self.repo, ".mcp.json"), json.dumps({"mcpServers": {"gh": {"args": [SECRET]}, "shared": {}}}))
        self._w(os.path.join(self.home, "settings.json"), json.dumps({"hooks": {
            "Stop": [{"hooks": [{"type": "command", "command": SECRET}, {"type": "command", "command": "x"}]}],
            "PreCompact": [{"matcher": "", "hooks": [{"type": "command", "command": SECRET}]}]}}))
        self._w(os.path.join(self.repo, ".claude", "settings.local.json"),
                json.dumps({"hooks": {"Stop": [{"hooks": [{"command": SECRET}]}], "Bad": "x"}}))
        self._w(os.path.join(self.home, "skills", "one", "SKILL.md"), SECRET)
        os.makedirs(os.path.join(self.home, "skills", "empty"))
        self._w(os.path.join(self.home, "agents", "a.md"), SECRET)
        self._w(os.path.join(self.repo, ".claude", "agents", "b.md"), SECRET)
        self._w(os.path.join(self.repo, ".claude", "agents", "c.md"), SECRET)
        self.saved = {k: getattr(cx, k) for k in ("CLAUDE_DIR", "CLAUDE_JSON", "CLAUDE_PROJECTS", "_git_root",
                                                   "_allowed_cwds", "_past_row", "_sid_path")}
        cx.CLAUDE_DIR, cx.CLAUDE_JSON, cx.CLAUDE_PROJECTS = self.home, cj, proj
        cx._git_root = lambda d: self.repo if d.startswith(self.repo) else ""
        cx._allowed_cwds = lambda: {self.cwd: {"cwd": self.cwd}}
        cx._past_row = lambda cwd, sid: None
        cx._sid_path = lambda cwd, sid: ""
        self.acct = os.path.join(t, "acct")
        for k, v in (("SCAN_HOME", os.path.join(t, "home")), ("ACCT_DIR", self.acct), ("claude_home", lambda: cx.CLAUDE_DIR),
                     ("effective", lambda k: [])):
            p = mock.patch.object(cr, k, v)
            p.start()
            self.addCleanup(p.stop)
        cr.reset()
        self.addCleanup(cr.reset)
        cx._ctx_cache.clear()
        cx._cj_memo.clear()

    def tearDown(self):
        for k, v in self.saved.items():
            setattr(cx, k, v)
        cx._ctx_cache.clear()
        cx._cj_memo.clear()
        shutil.rmtree(self.tmp, ignore_errors=True)

    @staticmethod
    def _w(p, text):
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8") as f:
            f.write(text)

    def test_discovery_up_to_git_root(self):
        code, d = cx.session_context(self.cwd, "")
        self.assertEqual(code, 200)
        paths = [r["path"] for r in d["instr"]]
        self.assertEqual(paths, [os.path.join(self.home, "CLAUDE.md"), os.path.join(self.repo, "AGENTS.md"),
                                 os.path.join(self.repo, ".claude", "rules", "style.md"),
                                 os.path.join(self.repo, "pkg", "CLAUDE.local.md"), os.path.join(self.cwd, "CLAUDE.md")])
        self.assertNotIn(os.path.join(self.tmp, "work", "CLAUDE.md"), paths)
        self.assertEqual(d["root"], self.repo)
        self.assertEqual([r["scope"] for r in d["instr"]], ["user", "project", "rule", "local", "project"])

    def test_no_git_root_is_cwd_only(self):
        cx._git_root = lambda d: ""
        d = cx.context_sources(self.cwd)
        self.assertEqual([r["path"] for r in d["instr"]],
                         [os.path.join(self.home, "CLAUDE.md"), os.path.join(self.cwd, "CLAUDE.md")])

    def test_size_and_token_estimate(self):
        d = cx.context_sources(self.cwd)
        by = {os.path.basename(r["path"]): r for r in d["instr"]}
        self.assertEqual((by["AGENTS.md"]["bytes"], by["AGENTS.md"]["tokens"]), (350, 100))
        self.assertEqual(by["CLAUDE.local.md"]["tokens"], 10)
        self.assertEqual(d["memory"]["bytes"], 70)
        self.assertEqual(d["memory"]["tokens"], 20)
        self.assertEqual(d["memory"]["files"], 3)
        total = sum(r["bytes"] for r in d["instr"]) + 70
        self.assertEqual((d["bytes"], d["tokens"]), (total, int(round(total / 3.5))))

    def test_managed_hooks_counted(self):
        with open(os.path.join(self.home, "remote-settings.json"), "w", encoding="utf-8") as f:
            json.dump({"hooks": {"Stop": [{"hooks": [{"type": "command", "command": SECRET}]}], "Setup": [{"hooks": [{"type": "command", "command": "x"}]}]}}, f)
        d = cx.context_sources(self.cwd)
        self.assertEqual(d["hooks"], [{"event": "PreCompact", "n": 1}, {"event": "Setup", "n": 1}, {"event": "Stop", "n": 4}])
        self.assertNotIn(SECRET, json.dumps(d))

    def test_mcp_hooks_skills_agents(self):
        d = cx.context_sources(self.cwd)
        self.assertEqual(d["mcp"], [{"name": "pw", "scope": "local"}, {"name": "gh", "scope": "project"},
                                    {"name": "shared", "scope": "project"}, {"name": "ctx7", "scope": "user"}])
        self.assertEqual(d["hooks"], [{"event": "PreCompact", "n": 1}, {"event": "Stop", "n": 3}])
        self.assertEqual(d["counts"], {"instr": 5, "memory": 3, "mcp": 4, "hooks": 4})
        self.assertEqual(d["skills"], {"user": 1, "project": 0})
        self.assertEqual(d["agents"], {"user": 1, "project": 2})

    def test_no_content_leak(self):
        code, d = cx.session_context(self.cwd, "")
        blob = json.dumps(d, ensure_ascii=False)
        self.assertNotIn(SECRET, blob)
        for ch in ("uuuu", "aaaa", "mmmm"):
            self.assertNotIn(ch, blob)

    def test_validation(self):
        self.assertEqual(cx.session_context("", "")[0], 400)
        self.assertEqual(cx.session_context("relative/path", "")[0], 400)
        self.assertEqual(cx.session_context(self.cwd, "../../etc")[0], 400)
        self.assertEqual(cx.session_context(os.path.join(self.tmp, "work"), "")[0], 400)   # not a session cwd
        self.assertEqual(cx.session_context(self.cwd, "0123abcd-ef")[0], 200)

    def test_second_account_reads_its_own_files(self):
        a, b, work = "aaaa1111-0000", "bbbb2222-0000", os.path.join(self.tmp, "home", ".claude-work")
        self._w(os.path.join(work, "CLAUDE.md"), "w" * 70)
        self._w(os.path.join(work, "rules", "r.md"), "r" * 7)
        self._w(os.path.join(work, "projects", cx._slug(self.cwd), "memory", "MEMORY.md"), "m" * 14)
        self._w(os.path.join(work, ".claude.json"), json.dumps({"mcpServers": {"wsrv": {"command": SECRET}},
                                                                "projects": {self.cwd: {"mcpServers": {"wloc": {}}}}}))
        self._w(os.path.join(work, "settings.json"), json.dumps({"hooks": {"SessionEnd": [{"hooks": [{"command": SECRET}]}]}}))
        self._w(os.path.join(work, "remote-settings.json"), json.dumps({"hooks": {"Setup": [{"hooks": [{"command": SECRET}]}]}}))
        for n in ("one", "two"):
            self._w(os.path.join(work, "skills", n, "SKILL.md"), SECRET)
        self._w(os.path.join(self.acct, a), self.home + "\n")
        self._w(os.path.join(self.acct, b), work + "\n")
        cr.reset()
        base = cx.context_sources(self.cwd)
        for _ in range(2):                                   # the second round is served from the cache
            da, db = cx.session_context(self.cwd, a)[1], cx.session_context(self.cwd, b)[1]
            self.assertEqual({k: v for k, v in da.items() if k != "at"}, {k: v for k, v in base.items() if k != "at"})
            self.assertEqual([(r["path"], r["bytes"]) for r in db["instr"] if r["scope"].startswith("user")],
                             [(os.path.join(work, "CLAUDE.md"), 70), (os.path.join(work, "rules", "r.md"), 7)])
            self.assertEqual([m["name"] for m in db["mcp"]], ["wloc", "gh", "shared", "wsrv"])
            self.assertEqual((db["memory"]["bytes"], db["memory"]["files"]), (14, 1))
            self.assertEqual([h["event"] for h in db["hooks"]], ["SessionEnd", "Setup", "Stop"])   # Stop = the repo's own
            self.assertEqual((db["skills"]["user"], db["agents"]["user"]), (2, 0))
            self.assertNotIn(SECRET, json.dumps(db))
        self.assertIs(cx.session_context(self.cwd, "")[1], da)   # no sid = the primary, same cache entry

    def test_default_folder_as_extra_account(self):
        # Primary elsewhere, ~/.claude is the extra: its .claude.json sits next to the folder, not inside.
        main, sid = os.path.join(self.tmp, "home", ".claude-main"), "cccc3333-0000"
        os.makedirs(os.path.join(main, "projects"))
        os.makedirs(os.path.join(self.home, "projects"))
        cx.CLAUDE_DIR, cx.CLAUDE_JSON = main, os.path.join(main, ".claude.json")
        self._w(os.path.join(self.acct, sid), self.home + "\n")
        with mock.patch.dict(os.environ, {"CLAUDE_CONFIG_DIR": main}):
            cr.reset()
            d = cx.session_context(self.cwd, sid)[1]
        self.assertEqual([m["name"] for m in d["mcp"]], ["pw", "gh", "shared", "ctx7"])
        self.assertEqual(d["instr"][0]["path"], os.path.join(self.home, "CLAUDE.md"))
        self.assertEqual(cr.claude_json_of(main), os.path.join(main, ".claude.json"))

    def test_cached_per_cwd(self):
        a = cx.session_context(self.cwd, "")[1]
        self._w(os.path.join(self.repo, "CLAUDE.md"), "new")
        self.assertIs(cx.session_context(self.cwd, "")[1], a)
        cx._ctx_cache.clear()
        self.assertEqual(cx.session_context(self.cwd, "")[1]["counts"]["instr"], 6)

    @unittest.skipIf(os.name == "nt", "device links need a POSIX OS")
    def test_special_file_refused_before_open(self):
        # A repo can link its config to an endless device: refused by the stat, so nothing here may be opened.
        def no_open(*a, **k):
            raise AssertionError("opened")
        for name, link in (("null", os.devnull), ("dir", self.repo)):
            p = os.path.join(self.tmp, "ln-" + name)
            os.symlink(link, p)
            with mock.patch.object(cfg, "open", no_open, create=True), mock.patch.object(cfg.os, "open", no_open):
                self.assertRaises(OSError, cx.read_text, p)
                self.assertRaises(OSError, cx.read_text, p, 4096)
                self.assertEqual(cx._json_file(p), {})
        real = os.stat(self.cwd)
        p = os.path.join(self.repo, ".mcp.json")
        with mock.patch.object(cfg.os, "fstat", lambda fd: real):   # swapped for a special file after the stat
            self.assertRaises(OSError, cx.read_text, p)

    @unittest.skipUnless(hasattr(os, "mkfifo"), "no FIFO on this OS")
    def test_fifo_config_does_not_block(self):
        fifo = os.path.join(self.repo, ".mcp.json")
        os.remove(fifo)
        os.mkfifo(fifo)

        def guard(real):                  # fails instead of hanging the run when the stat check is gone
            def f(p, *a, **k):
                self.assertNotEqual(p, fifo)
                return real(p, *a, **k)
            return f
        with mock.patch.object(cfg, "open", guard(open), create=True), mock.patch.object(cfg.os, "open", guard(os.open)):
            code, d = cx.session_context(self.cwd, "")
        self.assertEqual((code, sorted(m["name"] for m in d["mcp"])), (200, ["ctx7", "pw", "shared"]))

    def test_read_cap(self):
        p = os.path.join(self.tmp, "big.json")
        self._w(p, json.dumps({"k": "v" * 90}))
        n = os.path.getsize(p)
        self.assertEqual(len(cx.read_bytes(p, n)), n)
        self.assertRaises(OSError, cx.read_bytes, p, n - 1)
        with mock.patch.object(cfg.os, "fstat", lambda fd, real=os.fstat: os.stat_result(real(fd)[:6] + (0,) + real(fd)[7:])):
            self.assertEqual(len(cx.read_bytes(p, n)), n)          # size reported as 0: still read whole, still capped
            self.assertRaises(OSError, cx.read_bytes, p, n - 1)
        self.assertEqual(cx.read_text(p, 4), '{"k"')               # a head read is bounded by itself
        with open(p, "wb") as f:                                   # BOM + 4-byte chars: the head read must hold n whole chars
            f.write(b"\xef\xbb\xbf" + "\U0001F600".encode() * 9 + b"\r\n")
        self.assertEqual((cx.read_text(p, 8), cx.read_text(p)), ("\U0001F600" * 8, "\U0001F600" * 9 + "\n"))
        with open(p, "wb") as f:                                   # sparse: over the default cap without using disk
            f.truncate(cx.CFG_READ_MAX + 1)
        with mock.patch.object(cx, "warn_once") as w:              # an empty result must be explained in the log
            self.assertEqual(cx._json_file(p), {})
            self.assertEqual(cx._json_file(os.path.join(self.tmp, "none.json")), {})
        (call,) = w.call_args_list
        self.assertEqual((call[0][0][:8], call[1]["vars"]["mb"]), ("cfg-big:", "16.0"))
        self.assertTrue(call[1]["vars"]["name"].endswith(os.sep + "big.json"))
        ln = os.path.join(self.tmp, "ln.json")
        os.symlink(os.path.join(self.repo, ".mcp.json"), ln)       # a link to a regular file keeps working
        self.assertEqual(sorted(cx._json_file(ln)["mcpServers"]), ["gh", "shared"])

    def test_too_large_warning_names_each_file_once(self):
        home = os.path.join(self.tmp, "home")
        files = [os.path.join(home, "work", "deep", nm, ".claude", "settings.local.json") for nm in ("projA", "projB")]
        files.append(os.path.join(home, ".claude", "settings.local.json"))
        for f in files:
            os.makedirs(os.path.dirname(f), exist_ok=True)
            with open(f, "wb") as fh:                              # sparse
                fh.truncate(cx.CFG_READ_MAX + 1)
        link = os.path.join(self.tmp, "ln.json")
        os.symlink(files[0], link)
        warn = chouette("warn")
        with mock.patch.object(warn, "_warned", set()), mock.patch.object(warn, "_wmute", {}), \
                mock.patch.object(warn, "_WARN_LOG", []), mock.patch.object(warn.sys, "stderr", io.StringIO()) as err, \
                mock.patch.object(cx.os.path, "expanduser", lambda p: home):
            for f in files + files + [link]:
                self.assertEqual(cx._json_file(f), {})
            self.assertNotIn(home, json.dumps(warn._WARN_LOG))     # /api/state carries keys and vars
            names = [w["tv"][0]["vars"]["name"].replace(os.sep, "/") for w in warn._WARN_LOG]
        self.assertEqual(names, ["…/deep/projA/.claude/settings.local.json", "…/deep/projB/.claude/settings.local.json",
                                 "~/.claude/settings.local.json"])
        self.assertEqual(err.getvalue().count("too large"), 3)     # one line per file, also through a link
        self.assertNotIn(home, err.getvalue())

    def test_route_registered(self):
        cs = load()
        self.assertEqual(cs.Handler._GET_ROUTES["/api/session/context"].__name__, "_g_session_context")


if __name__ == "__main__":
    unittest.main()
