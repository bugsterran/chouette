"""SessionStart hook hooks/pipelines_brief.py: one line per pipeline, missing agents, size cap, empty / bad files skipped. Tmp dirs only."""
import importlib.util
import io
import json
import os
import shutil
import tempfile
import unittest
from unittest import mock

from tests import _cli

_P = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "hooks", "pipelines_brief.py")
_spec = importlib.util.spec_from_file_location("pipelines_brief", _P)
H = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(H)


def _pipe(name, title="변경", use=None, agents=("designer", "impl")):
    P = {"v": 1, "name": name, "title": title, "rules": "secret-rules", "defaults": {"model": "inherit", "retry": 0},
         "stages": [{"title": "설계", "agent": agents[0], "task": "secret-task"}, {"title": "구현", "agent": agents[1]}]}
    if use:
        P["use"] = use
    return P


class Brief(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)
        self.dir = os.path.join(self.tmp, ".claude", "pipelines")
        os.makedirs(self.dir)
        self.user = os.path.join(self.tmp, "home-claude")
        self.cfg = os.path.join(self.tmp, "config.local.json")   # ⚠never the live Chouette config
        self.bdir = os.path.join(self.tmp, "plbrief")   # ⚠never the live data dir
        for p in (mock.patch.object(H, "CLAUDE_DIR", self.user), mock.patch.object(H, "CONFIG_PATH", self.cfg),
                  mock.patch.object(H, "BRIEF_DIR", self.bdir)):
            p.start()
            self.addCleanup(p.stop)

    def _w(self, name, P):
        with open(os.path.join(self.dir, name + ".json"), "w", encoding="utf-8") as f:
            f.write(P if isinstance(P, str) else json.dumps(P, ensure_ascii=False))

    def _agent(self, root, name):
        d = os.path.join(root, "agents")
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, name + ".md"), "w", encoding="utf-8") as f:
            f.write("---\nname: %s\n---\n" % name)

    def test_lines_and_instruction(self):
        self._agent(os.path.join(self.tmp, ".claude"), "designer")
        self._agent(self.user, "impl")
        self._w("change", _pipe("change", use="viewer UI or server changes"))
        self._w("solo", _pipe("solo", title="혼자", agents=("Explore", "general-purpose")))
        t = H.brief(self.tmp)
        self.assertIn("- change — 변경 · when: viewer UI or server changes · stages: 설계 → 구현\n", t)
        self.assertIn("- solo — 혼자 · stages: 설계 → 구현\n", t)
        self.assertNotIn("missing", t)   # project, user and builtin agents all count as present
        self.assertIn("[pl:<name>/<stage title>]", t)
        self.assertIn("general-purpose", H.HOW)
        self.assertNotIn("secret", t)   # metadata only

    def test_builtin_hidden_only_in_chouette_repo(self):
        self._w("change", _pipe("change"))
        self._w("security-checks", dict(_pipe("security-checks"), builtin=True))
        os.makedirs(os.path.join(self.tmp, "chouette"))
        open(os.path.join(self.tmp, "chouette", "config.py"), "w", encoding="utf-8").close()
        with mock.patch.object(H, "CODE_DIR", self.tmp):
            t = H.brief(self.tmp)
            self.assertIn("- change —", t)
            self.assertNotIn("security-checks", t)
        other = os.path.join(self.tmp, "code")   # ⚠another repo: the key is ignored, the file is offered
        os.makedirs(os.path.join(other, "chouette"))
        open(os.path.join(other, "chouette", "config.py"), "w", encoding="utf-8").close()
        with mock.patch.object(H, "CODE_DIR", other):
            self.assertIn("security-checks", H.brief(self.tmp))
        with mock.patch.object(H, "CODE_DIR", os.path.join(self.tmp, "nowhere")):   # unresolved = not hidden
            self.assertIn("security-checks", H.brief(self.tmp))

    def test_missing_agents_listed(self):
        self._agent(self.user, "impl")
        self._w("change", _pipe("change", agents=("ghost", "impl")))
        self._w("two", _pipe("two", agents=("x-a", "x-b")))
        t = H.brief(self.tmp)
        self.assertIn("- change — 변경 · stages: 설계 → 구현 · missing agents (run as general-purpose): ghost\n", t)
        self.assertIn("missing agents (run as general-purpose): x-a, x-b", t)
        self.assertNotIn("impl", t.split("\n")[1])

    def test_orchestrator_agents_not_missing(self):
        self._w("change", _pipe("change", agents=("main", "claude")))
        self._w("two", _pipe("two", agents=("main", "ghost")))
        t = H.brief(self.tmp)
        self.assertIn("- change — 변경 · stages: 설계 → 구현\n", t)
        self.assertIn("missing agents (run as general-purpose): ghost", t)
        self.assertNotIn(": main", t)

    def test_stage_skill_shown_by_name(self):
        P = _pipe("ship")
        P["stages"][1]["skill"] = "chouette-ship"
        P["stages"][0]["skill"] = "bad name;x"                  # not a file-stem shape: not echoed
        self._w("ship", P)
        t = H.brief(self.tmp)
        self.assertIn("stages: 설계 → 구현 (skill chouette-ship)", t)
        self.assertNotIn("bad name", t)
        self.assertIn("Follow the <skill> skill.", t)

    def test_six_korean_pipelines_fit(self):
        titles = ["요구사항 정리", "설계와 분할", "구현 조각별", "검증 전체", "리뷰와 보안", "라이브 확인"]
        for k in range(6):
            self._agent(self.user, "agent-%d" % k)
        for i in range(6):
            P = {"v": 1, "name": "pipe-%d" % i, "title": "한국어 파이프라인 제목 %d" % i, "use": "뷰어 화면이나 서버를 바꿀 때 쓰는 흐름입니다",
                 "rules": "SECRET-RULES-%d" % i,
                 "stages": [{"title": t, "agent": "agent-%d" % k, "task": "SECRET-TASK-%d" % k} for k, t in enumerate(titles)]}
            self._w("pipe-%d" % i, P)
        t = H.brief(self.tmp)
        self.assertLessEqual(len(t.encode("utf-8")), H.MAX_BYTES)
        self.assertNotIn("more (see", t)
        for i in range(6):
            self.assertIn("- pipe-%d — " % i, t)
        self.assertNotIn("SECRET", t)

    def test_pick_line_once_and_strict_only_with_policy(self):
        self._w("ok", _pipe("ok"))
        t = H.brief(self.tmp)
        self.assertEqual(t.count(H.PICK), 1)
        self.assertNotIn(H.STRICT, t)
        for bad in ("{bad", json.dumps({"enforce": "off"}), "[1]"):
            self._w("_policy", bad)
            self.assertNotIn(H.STRICT, H.brief(self.tmp), bad)
        self._w("_policy", {"enforce": "writes"})
        t = H.brief(self.tmp)
        self.assertEqual(t.count(H.STRICT), 1)
        self.assertEqual(t.count(H.PICK), 1)
        self.assertNotIn("_policy", t)   # not listed as a pipeline
        self._mode({"mode": "ask"})
        self.assertIn(H.STRICT, H.brief(self.tmp))

    def test_no_pipelines_prints_nothing(self):
        self.assertEqual(H.brief(self.tmp), "")
        self.assertEqual(H.brief(os.path.join(self.tmp, "nope")), "")
        self.assertEqual(H.brief("relative/path"), "")
        out = io.StringIO()
        with mock.patch("sys.stdin", io.StringIO(json.dumps({"cwd": self.tmp}))), mock.patch("sys.stdout", out):
            self.assertEqual(H.main(), 0)
        self.assertEqual(out.getvalue(), "")

    def test_bad_json_and_reserved_names_skipped(self):
        self._w("broken", "{not json")
        self._w("list", "[1, 2]")
        self._w("_defaults", {"설계": "x"})
        self.assertEqual(H.brief(self.tmp), "")
        self._w("ok", _pipe("ok"))
        t = H.brief(self.tmp)
        self.assertIn("- ok — ", t)
        self.assertNotIn("broken", t)

    def test_size_cap(self):
        for i in range(30):
            self._w("p%02d" % i, _pipe("p%02d" % i, title="긴 제목 " * 10, use="u" * 120))
        t = H.brief(self.tmp)
        self.assertLessEqual(len(t.encode("utf-8")), H.MAX_BYTES)
        self.assertIn("more (see .claude/pipelines/)", t)
        self.assertTrue(t.endswith(H.HOW))

    def test_main_json_shape_and_bad_stdin(self):
        self._w("ok", _pipe("ok"))
        out = io.StringIO()
        with mock.patch("sys.stdin", io.StringIO(json.dumps({"cwd": self.tmp}))), mock.patch("sys.stdout", out):
            self.assertEqual(H.main(), 0)
        o = json.loads(out.getvalue())["hookSpecificOutput"]
        self.assertEqual(o["hookEventName"], "SessionStart")
        self.assertIn("- ok — ", o["additionalContext"])
        out = io.StringIO()
        with mock.patch("sys.stdin", io.StringIO("garbage")), mock.patch("sys.stdout", out):
            self.assertEqual(H.main(), 0)
        self.assertEqual(out.getvalue(), "")

    def _mode(self, v):
        with open(self.cfg, "w", encoding="utf-8") as f:
            f.write(v if isinstance(v, str) else json.dumps({"pipeline_apply": v}))

    def test_apply_modes(self):
        self._w("ok", _pipe("ok"))
        self.assertTrue(H.brief(self.tmp).endswith(H.HOW))                  # no config = auto
        self._mode({"mode": "ask"})
        t = H.brief(self.tmp)
        self.assertTrue(t.endswith(H.HOW_ASK) and "AskUserQuestion" in t and "- ok — " in t)
        self._mode({"mode": "off"})
        self.assertEqual(H.brief(self.tmp), "")
        self._mode({"mode": "off", "projects": {self.tmp: "ask"}})         # exact-cwd override wins
        self.assertTrue(H.brief(self.tmp).endswith(H.HOW_ASK))
        self._mode({"mode": "ask", "projects": {self.tmp + "/sub": "off"}})
        self.assertTrue(H.brief(self.tmp).endswith(H.HOW_ASK))

    def test_bad_config_is_auto(self):
        self._w("ok", _pipe("ok"))
        for bad in ("garbage", "[1]", json.dumps({"pipeline_apply": "off"}), json.dumps({"pipeline_apply": {"mode": "loud"}}),
                    json.dumps({"pipeline_apply": {"mode": "off", "projects": "x"}})):
            self._mode(bad)
            self.assertTrue(H.brief(self.tmp).endswith(H.HOW), bad)

    def test_ask_size_cap(self):
        self._mode({"mode": "ask"})
        for i in range(30):
            self._w("p%02d" % i, _pipe("p%02d" % i, title="긴 제목 " * 10, use="u" * 120))
        t = H.brief(self.tmp)
        self.assertLessEqual(len(t.encode("utf-8")), H.MAX_BYTES)
        self.assertTrue(t.endswith(H.HOW_ASK))

    def _run(self, event, sid="sess-0001"):
        out = io.StringIO()
        ev = {"cwd": self.tmp, "session_id": sid, "hook_event_name": event}
        with mock.patch("sys.stdin", io.StringIO(json.dumps(ev))), mock.patch("sys.stdout", out):
            self.assertEqual(H.main(), 0)
        v = out.getvalue()
        return json.loads(v)["hookSpecificOutput"] if v else None

    def test_pi_uses_shell_marker_wording(self):
        self._w("ok", _pipe("ok"))
        out = io.StringIO()
        ev = {"cwd": self.tmp, "session_id": "sess-0009", "hook_event_name": "SessionStart"}
        with mock.patch("sys.stdin", io.StringIO(json.dumps(ev))), mock.patch("sys.stdout", out):
            self.assertEqual(H.main(["--platform", "pi"]), 0)
        t = json.loads(out.getvalue())["hookSpecificOutput"]["additionalContext"]
        self.assertTrue(t.endswith(H.HOW_CODEX + H.PI_SKIP))   # pi has no Agent tool: shell `echo "[pl:...]"` markers
        self.assertIn('echo "[pl-skip:<name>/<stage title>] <reason>"', t)
        self.assertNotIn("pl-skip", H.brief(self.tmp, plat="codex"))   # codex output unchanged
        for w in ("Agent tool", "subagent_type", "SendMessage", "secret"):
            self.assertNotIn(w, t)
        with open(self.cfg, "w", encoding="utf-8") as f:
            json.dump({"pipeline_apply": {"mode": "ask"}}, f)
        self.assertTrue(H.brief(self.tmp, plat="pi").endswith(H.HOW_ASK_CODEX + H.PI_SKIP))

    def test_rebrief_only_on_change(self):
        self._w("ok", _pipe("ok"))
        o = self._run("SessionStart")
        self.assertEqual(o["hookEventName"], "SessionStart")
        self.assertIsNone(self._run("UserPromptSubmit"))                    # unchanged: silent
        self._w("db", _pipe("db"))                                          # created mid-session
        o = self._run("UserPromptSubmit")
        self.assertEqual(o["hookEventName"], "UserPromptSubmit")
        self.assertIn("- db — ", o["additionalContext"])
        self.assertIsNone(self._run("UserPromptSubmit"))                    # once
        P = _pipe("db")
        P["stages"][0]["task"] = "other secret"                             # same names + titles
        self._w("db", P)
        self.assertIsNone(self._run("UserPromptSubmit"))
        P["stages"][1]["title"] = "검증 단계"                                # stage title edited
        self._w("db", P)
        self.assertIn("검증 단계", self._run("UserPromptSubmit")["additionalContext"])
        os.remove(os.path.join(self.dir, "db.json"))                        # removed
        self.assertNotIn("- db — ", self._run("UserPromptSubmit")["additionalContext"])
        with open(os.path.join(self.bdir, "sess-0001"), encoding="utf-8") as f:
            self.assertNotIn("ok", f.read().replace("\"s\"", "").replace("\"c\"", ""))   # hashes only

    def test_prompt_without_record(self):
        self.assertIsNone(self._run("UserPromptSubmit", "sess-0002"))       # no pipelines: silent
        self._w("ok", _pipe("ok"))
        self.assertIn("- ok — ", self._run("UserPromptSubmit", "sess-0003")["additionalContext"])
        self.assertIsNone(self._run("UserPromptSubmit", "sess-0003"))
        self.assertIsNone(self._run("UserPromptSubmit", "../bad"))          # bad sid: prompts stay silent

    # --- the PIPEFAIL line (Claude Code, SessionStart, git repo, evidence hook on) ---
    def _repo(self):
        os.makedirs(os.path.join(self.tmp, ".git"), exist_ok=True)

    def _group(self, cmd=None, matcher="Bash", **kw):
        cmd = '/usr/bin/python3 "%s"' % os.path.join(H.HOOK_DIR, "ev_hook.py") if cmd is None else cmd
        return dict({"hooks": [{"type": "command", "command": cmd}]}, **dict({} if matcher is None else {"matcher": matcher}, **kw))

    def _settings(self, v, root=None, enc="utf-8"):
        d = root or self.user
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, "settings.json"), "w", encoding=enc) as f:
            f.write(v if isinstance(v, str) else json.dumps(v))

    def _hook(self, *groups, **kw):
        self._settings({"hooks": {"PostToolUse": list(groups) or [self._group()]}}, **kw)

    def _start(self, *argv, event="SessionStart", cwd=None, sid="sess-0100"):
        out = io.StringIO()
        ev = {"cwd": cwd or self.tmp, "session_id": sid, "hook_event_name": event}
        with mock.patch("sys.stdin", io.StringIO(json.dumps(ev))), mock.patch("sys.stdout", out):
            self.assertEqual(H.main(list(argv)), 0)
        return json.loads(out.getvalue())["hookSpecificOutput"]["additionalContext"] if out.getvalue() else ""

    def test_pipefail_line_with_and_without_pipelines(self):
        """R1"""
        self._repo()
        self._hook()
        self.assertIn("`set -o pipefail;`", H.PIPEFAIL)
        self.assertEqual(self._start(), H.TODO + "\n" + H.PIPEFAIL)
        self._w("ok", _pipe("ok"))
        self.assertEqual(self._start(), "\n".join((H.brief(self.tmp), H.TODO, H.PIPEFAIL)))
        with open(self.cfg, "w", encoding="utf-8") as f:
            json.dump({"pipeline_apply": {"mode": "off"}, "features": {"todo": False}}, f)
        self.assertEqual(self._start(), H.PIPEFAIL)
        sub = os.path.join(self.tmp, "a", "b")
        os.makedirs(sub)
        self.assertEqual(self._start(cwd=sub), H.PIPEFAIL)

    def test_pipefail_text_once(self):
        """R4: the session text is unchanged by the subagent variant, and stands in the brief exactly once."""
        self.assertEqual(H.PIPEFAIL, "Test runs: start a test command whose output you filter (grep, head, tail) with `set -o pipefail;` and keep "
                                     "its summary lines in the output; tell subagents the same.")
        self._repo()
        self._hook()
        self._w("ok", _pipe("ok"))
        t = self._start()
        self.assertEqual((t.count("set -o pipefail;"), t.count(H.PIPEFAIL)), (1, 1))

    def test_pipefail_line_not_on_prompt_or_other_platform(self):
        """R1"""
        self._repo()
        self._hook()
        self._w("ok", _pipe("ok"))
        t = self._start(event="UserPromptSubmit")
        self.assertIn("- ok — ", t)
        self.assertNotIn("pipefail", t)
        for plat in ("codex", "pi"):
            t = self._start("--platform", plat)
            self.assertIn(H.TODO, t)
            self.assertNotIn("pipefail", t)

    def test_pipefail_line_needs_the_evidence_hook(self):
        """R2: no hook or any doubt = no line, and the rest of the brief still comes."""
        self._repo()
        self._w("ok", _pipe("ok"))
        rest = H.brief(self.tmp) + "\n" + H.TODO
        self.assertEqual(self._start(), rest)   # no settings file
        own = os.path.join(H.HOOK_DIR, "ev_hook.py")
        g = self._group()
        for bad in ("", "{bad", "[1]", "null", "3", {"hooks": []}, {"hooks": {"PostToolUse": {}}}, {"hooks": {"PostToolUse": None}},
                    {"hooks": {"PostToolUse": [None, 1]}}, {"hooks": {"PostToolUse": [{"matcher": 3, "hooks": 3}]}},
                    {"hooks": {"PostToolUse": [{"matcher": "Bash"}]}}, {"hooks": {"PostToolUse": [{"hooks": ["x"]}]}},
                    {"hooks": {"PreToolUse": [g], "PostToolUseFailure": [g]}}, " " * (H.PL_READ_MAX + 1)):
            self._settings(bad)
            self.assertEqual(self._start(), rest, str(bad)[:80])
        inner = self._group()
        inner["hooks"][0]["if"] = "Bash(git *)"
        for bad in (self._group(matcher="Edit"), self._group(matcher="Edit|Write"), self._group(matcher="BashOutput"), self._group(**{"if": "Bash(git *)"}),
                    inner, self._group("python3 /other/clone/hooks/ev_hook.py"), self._group("python3 /x%s" % own), self._group(own + ".bak"),
                    self._group("python3 ev_hook.py"), self._group(own.replace("ev_hook", "my_ev_hook")), self._group("")):
            self._hook(bad)
            self.assertEqual(self._start(), rest, bad)
        proj = os.path.join(self.tmp, ".claude")   # a project's settings do not count
        os.remove(os.path.join(self.user, "settings.json"))
        self._hook(root=proj)
        self.assertEqual(self._start(), rest)

    @unittest.skipUnless(hasattr(os, "mkfifo"), "FIFOs are POSIX only")
    def test_pipefail_line_never_opens_a_fifo(self):
        """R2"""
        self._repo()
        os.makedirs(self.user)
        os.mkfifo(os.path.join(self.user, "settings.json"))
        self.assertEqual(self._start(), H.TODO)

    def test_pipefail_line_install_shapes(self):
        """R2"""
        self._repo()
        cfg = {"features": {"todo": False}}
        with open(self.cfg, "w", encoding="utf-8") as f:
            json.dump(cfg, f)
        for m in (None, "", "*", ".*", "Bash", "Edit|Bash"):
            self._hook(self._group("other"), self._group(matcher=m))
            self.assertEqual(self._start(), H.PIPEFAIL, m)
        own = os.path.join(H.HOOK_DIR, "ev_hook.py")
        for cmd in (own, "python3 '%s'" % own, "python3 %s 2>/dev/null" % own):
            self._hook(self._group(cmd))
            self.assertEqual(self._start(), H.PIPEFAIL, cmd)
        self._hook(enc="utf-8-sig")
        self.assertEqual(self._start(), H.PIPEFAIL)
        second = os.path.join(self.tmp, "home-claude-2")   # another account folder: its own settings decide
        with mock.patch.object(H, "CLAUDE_DIR", second):
            self.assertEqual(self._start(), "")
            self._hook(root=second)
            self.assertEqual(self._start(), H.PIPEFAIL)
        home = os.path.join(self.tmp, "my home")
        with mock.patch.object(H, "HOOK_DIR", os.path.join(home, "code", "hooks")), mock.patch.object(H, "HOME_DIR", home), \
                mock.patch.dict(os.environ, {"HOME": home}):
            for cmd in ('python3 "$HOME/code/hooks/ev_hook.py"', 'python3 "${HOME}/code/hooks/ev_hook.py"', "python3 ~/code/hooks/ev_hook.py",
                        'python3 "%s/code/hooks/ev_hook.py"' % home):
                self._hook(self._group(cmd))
                self.assertEqual(self._start(), H.PIPEFAIL, cmd)
        with mock.patch.object(H, "HOOK_DIR", "C:\\Users\\a b\\code\\hooks"):
            self._hook(self._group('"C:\\Python\\python.exe" "C:\\Users\\a b\\code\\hooks\\ev_hook.py"'))
            self.assertEqual(self._start(), H.PIPEFAIL)
        os.remove(os.path.join(self.user, "settings.json"))
        plug = os.path.join(self.tmp, "cache", "hooks")   # plugin: hooks.json beside the script, nothing in settings.json
        os.makedirs(plug)
        shutil.copy(os.path.join(os.path.dirname(H.HOOK_DIR), "plugin", "hooks", "hooks.json"), plug)
        with mock.patch.object(H, "HOOK_DIR", plug):
            self.assertEqual(self._start(), H.PIPEFAIL)
        self.assertEqual(self._start(), "")

    def test_pipefail_line_as_setup_claude_writes_it(self):
        """R2: the hooks of `setup-claude --write`, also for a code folder with a space or an apostrophe."""
        self._repo()
        cli = _cli.fresh()
        for name in ("code", "my code", "o'brien", "o'brien's code"):
            hooks = os.path.join(self.tmp, name, "hooks")
            os.makedirs(os.path.join(self.tmp, name, "plugin", "hooks"))
            shutil.copy(os.path.join(os.path.dirname(H.HOOK_DIR), "plugin", "hooks", "hooks.json"), os.path.join(self.tmp, name, "plugin", "hooks"))
            self._settings(cli.setup_hooks("/usr/bin/python3", os.path.join(self.tmp, name)))
            self.assertEqual(self._start(), H.TODO, name)   # another folder's hook
            with mock.patch.object(H, "HOOK_DIR", hooks):
                self.assertEqual(self._start(), H.TODO + "\n" + H.PIPEFAIL, name)

    @unittest.skipUnless(os.name == "posix", "a backslash is a separator on Windows")
    def test_pipefail_line_escaped_space(self):
        """R2"""
        self._repo()
        with mock.patch.object(H, "HOOK_DIR", "/a b/hooks"):
            self._hook(self._group("python3 /a\\ b/hooks/ev_hook.py"))
            self.assertIn(H.PIPEFAIL, self._start())

    def test_pipefail_line_needs_a_repo(self):
        """R2"""
        self._hook()
        self._w("ok", _pipe("ok"))
        with mock.patch.object(H, "_git_root", lambda d: ""):   # the tmp folder may itself lie in a repo
            self.assertEqual(self._start(), H.brief(self.tmp))

    def test_pipefail_line_size_and_cap(self):
        """R3"""
        self.assertLessEqual(len(H.PIPEFAIL.encode("utf-8")), 200)
        self.assertNotIn("\n", H.PIPEFAIL)
        self._repo()
        for i in range(30):
            self._w("p%02d" % i, _pipe("p%02d" % i, title="긴 제목 " * 10, use="u" * 120))
        full = H.brief(self.tmp)
        self.assertIn("more (see", full)
        self._hook()
        self.assertEqual(self._start(), "\n".join((full, H.TODO, H.PIPEFAIL)))


if __name__ == "__main__":
    unittest.main()
