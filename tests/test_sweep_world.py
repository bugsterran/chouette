"""scripts/sweep_world.py: sandbox world for live sweeps. Temp dirs only, fixed `now`; no live file, clock or network."""
import importlib.util
import json
import ntpath
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from tests._load import js_fn, sidereus
from tests._node import node_e
from tests.test_ident_slug import _fake_os
from tests.test_pl_start_checklist_r1_r2_js import STUBS

ident = sidereus("ident")
parse = sidereus("parse")
pipeline = sidereus("pipeline")
hook_connect = sidereus("hook_connect")
# plat_cursor/plat_copilot.root are stubbed by tests._load; their paths are covered through hook_connect._files
plats = [sidereus(n) for n in ("plat_codex", "plat_gemini")]
demo_data = sidereus("demo_data")
plat_pi = sidereus("plat_pi")
work = sidereus("work")
ctxsrc = sidereus("ctxsrc")
toolinv = sidereus("toolinv")
notes = sidereus("notes")
live_win = sidereus("live_win")
ctx_marks = sidereus("ctx_marks")
attention = sidereus("attention")
bgtasks = sidereus("bgtasks")   # boot_time runs sysctl: stubbed in case h

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_spec = importlib.util.spec_from_file_location("sweep_world", os.path.join(ROOT, "scripts", "sweep_world.py"))
sw = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(sw)

NOW = 1767225600   # 2026-01-01T00:00:00Z
_TOP = {"cwd", "sessionId", "timestamp", "type", "uuid", "message", "permissionMode", "subtype", "data"}
_MSG = {"id", "role", "content", "stop_reason", "usage", "model"}   # usage/model: case h ctx only


def _tree(d):
    out = {}
    for base, _dirs, files in os.walk(d):
        for f in files:
            p = os.path.join(base, f)
            with open(p, "rb") as fh:
                out[os.path.relpath(p, d)] = fh.read()
    return out


class SweepWorld(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="sidereus-sweep-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.out = os.path.join(self.tmp, "w")
        self.lines = sw.build(self.out, 8899, NOW)
        self.p = sw.paths(self.out)

    def test_manifest_paths_exist(self):
        with open(os.path.join(ROOT, "tests", "fixtures", "sweep", "manifest.json"), encoding="utf-8") as f:
            man = json.load(f)
        self.assertEqual([c["id"] for c in man["cases"]], ["a", "b", "c", "e", "f", "g", "h"])   # [R4]
        for c in man["cases"]:
            self.assertTrue(os.path.exists(os.path.join(self.out, c["path"])), c["id"])

    def test_env_and_launch_lines(self):
        o = os.path.realpath(self.out)
        for k, sub in (("HOME", "home"), ("CLAUDE_CONFIG_DIR", "cc"), ("MAILBOX_DIR", "data"), ("SIDEREUS_USER_HOME", "home")):
            self.assertIn("export %s=%s" % (k, shlex.quote(os.path.join(o, sub))), self.lines)   # Windows paths get quoted
        self.assertTrue(self.lines[-1].endswith(" start --port 8899"), self.lines[-1])
        self.assertIn("sidereus_cli.py", self.lines[-1])   # quoted on Windows: ...sidereus_cli.py' start

    def test_env_disables_quota_lookup(self):
        self.assertIn("export SIDEREUS_QUOTA_LOOKUP=0", self.lines)   # sandbox must not read the keychain or call the usage API

    def test_refuses_non_empty_and_tool_dirs(self):
        with self.assertRaises(ValueError):
            sw.build(self.out, 8899, NOW)
        for h in sw._homes():
            for d in (".claude", ".codex", ".cursor", ".gemini", ".copilot"):
                self.assertIn("inside", sw.check_out(os.path.join(h, d, "sweep")))
        self.assertEqual(sw.check_out(os.path.join(self.tmp, "fresh")), "")

    def test_deterministic(self):
        # [R4] covers cases g and h too
        a = _tree(self.out)
        o = os.path.realpath(self.out)
        for fp in [os.path.join(o, "proj", "tools", ".mcp.json")] + [x[3] for x in sw.att_paths(self.out)]:
            self.assertIn(os.path.relpath(fp, o), a)
        shutil.rmtree(self.out)
        sw.build(self.out, 8899, NOW)
        self.assertEqual(a, _tree(self.out))

    def test_transcript_lines_compact_like_real_cli(self):
        # timeline_scan / plat_copilot find timestamps by the raw compact key, so a spaced dump shows 0 bars
        for fp in (self.p["ask"], sw.pi_path(self.out, NOW)[1]):
            with open(fp, encoding="utf-8") as fh:
                ln = fh.readline()
            self.assertIn('"timestamp":"', ln, fp)

    def test_metadata_only(self):
        # [R4] only the interrupt marker as text, and usage/model as the only extra message keys
        sw.append_ask(self.out, NOW)
        n = 0
        for base, _d, files in os.walk(os.path.join(self.out, "cc", "projects")):
            for f in files:
                with open(os.path.join(base, f), encoding="utf-8") as fh:
                    for ln in fh:
                        d = json.loads(ln)
                        n += 1
                        self.assertLessEqual(set(d), _TOP, f)
                        self.assertLessEqual(set(d.get("message") or {}), _MSG, f)
                        self.assertEqual(d.get("data", {}), {})
                        c = (d.get("message") or {}).get("content")
                        if isinstance(c, str):
                            self.assertEqual(c, "")
                        for x in c if isinstance(c, list) else ():
                            for k in ("thinking", "content"):
                                self.assertIn(x.get(k, ""), ("", None), f)
                            self.assertIn(x.get("text", ""), ("", None, sw.INTERRUPT), f)
                            if x.get("type") == "tool_use":
                                self.assertEqual(x["input"], {})
        self.assertGreater(n, 1000)

    def test_a_only_invalid_pipeline_reads_red_false(self):
        proj = os.path.join(self.p["proj"], "onlybad")
        self.assertEqual(pipeline._names(proj), ["broken"])
        row = pipeline._row(proj, "broken")
        self.assertFalse(row["ok"])
        if not shutil.which("node"):
            self.skipTest("node not installed")
        data = {proj: {"ok": True, "pipelines": [row]}}
        code = STUBS + js_fn("plStartSteps") + "\nconsole.log(JSON.stringify(plStartSteps(true, %s, %s).map(s => s.done)));" % (
            json.dumps({"ok": True, "projects": [{"path": proj, "n": 1}]}), json.dumps(data))
        r = subprocess.run(node_e(code), stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=20)
        self.assertEqual(r.returncode, 0, r.stderr.decode())
        self.assertIs(json.loads(r.stdout)[3], False)   # red step: false, not unknown

    def test_b_incremental_equals_fresh_after_answer(self):
        fp = self.p["ask"]
        self.assertGreater(os.path.getsize(fp), 400_000)
        saved = dict(parse._HUMAN_SEEN)
        self.addCleanup(lambda: (parse._HUMAN_SEEN.clear(), parse._HUMAN_SEEN.update(saved)))
        parse._HUMAN_SEEN.pop(fp, None)
        before = parse._human_deep(fp)
        self.assertEqual(parse._HUMAN_SEEN[fp][2], (sw.ASK_ID,))
        sw.append_ask(self.out, NOW)
        inc = parse._human_deep(fp)
        parse._HUMAN_SEEN.pop(fp, None)
        fresh = parse._human_deep(fp)
        self.assertEqual(inc, fresh)
        self.assertEqual(inc, NOW - 30)
        self.assertGreater(inc, before)

    def test_c_slugs(self):
        uni = os.path.join(self.p["proj"], sw.UNICODE_DIR)
        folder = os.path.join(self.p["cc"], "projects", ident._slug(uni))
        self.assertTrue(os.path.isfile(os.path.join(folder, sw.SLUG_SID + ".jsonl")))
        self.assertTrue(ident._slug(uni).isascii())
        self.assertTrue(os.path.isdir(os.path.join(self.p["cc"], "projects", sw.WIN_SLUG)))
        old = ident.os
        ident.os = _fake_os("nt", ntpath, {"C:\\Users", "C:\\Users\\demo", "C:\\Users\\demo\\app"})
        self.addCleanup(setattr, ident, "os", old)
        self.assertEqual(ident._cwd_from_slug(sw.WIN_SLUG), sw.WIN_CWD)

    def test_f_pi_session_parsed_under_sandbox_home(self):
        home = self.p["home"]
        cwd, fp = sw.pi_path(self.out, NOW)
        self.assertTrue(os.path.isfile(fp))
        self.assertTrue(os.path.isdir(cwd))                               # cwd exists in the world
        self.assertTrue(fp.startswith(os.path.realpath(self.out) + os.sep))
        root = os.path.join(home, ".pi", "agent")                          # plat_pi.root() default under SIDEREUS_USER_HOME
        self.assertTrue(fp.startswith(os.path.join(root, "sessions") + os.sep))
        self.assertIn("PI_CODING_AGENT_DIR", self.lines[0])               # unset, so the sandbox home wins
        self.addCleanup(plat_pi._cache.clear)
        with mock.patch.object(plat_pi, "root", lambda: root):          # ⚠tests._load stubs root(); patch, not env
            row = plat_pi.one(sw.PI_SID)
            self.assertIsNotNone(row)
            self.assertEqual((row["path"], row["cwd"]), (fp, cwd))
            self.assertEqual([n for _t, n in row["tools"]], ["bash"])
            self.assertTrue(row["msgs"])
            self.assertEqual(work._pi_file(sw.PI_SID), fp)
            sc, err = work._work_scan(work._pi_lines(fp, cwd, {}), cwd)
        self.assertFalse(err)
        steps, says = sc[0], sc[1]
        self.assertEqual([st["tool"] for st in steps], ["Bash"])
        self.assertEqual([x["text"] for x in says], ["sample step", "sample reply"])

    def test_e_hook_paths_under_sandbox_home(self):
        home = self.p["home"]
        env = {"SIDEREUS_USER_HOME": home}
        with mock.patch.dict(os.environ, env), mock.patch.object(hook_connect, "HC_FILES", None):
            for k in ("CODEX_HOME", "GEMINI_CLI_HOME", "COPILOT_HOME"):
                os.environ.pop(k, None)
            files = hook_connect._files()
            roots = [m.root() for m in plats] + [ident._real_home()]
        self.assertEqual(sorted(files), ["codex", "copilot", "cursor", "gemini"])
        self.assertEqual(roots[-1], home)
        for p in list(files.values()) + roots[:-1]:
            self.assertTrue(p.startswith(home + os.sep), p)
        for p in files.values():
            self.assertTrue(os.path.isfile(p), p)

    def _tools_patches(self):
        cc = self.p["cc"]
        for ctx in (mock.patch.dict(os.environ, {"CLAUDE_CONFIG_DIR": cc}),
                    mock.patch.object(ctxsrc, "CLAUDE_DIR", cc),
                    mock.patch.object(ctxsrc, "CLAUDE_JSON", os.path.join(cc, ".claude.json")),
                    mock.patch.object(toolinv, "_allowed_cwds", lambda *a, **k: {})):   # no live session cwds
            ctx.start()
            self.addCleanup(ctx.stop)

    def test_g_tools_sandbox_only(self):
        # [R1] one hook/skill/agent (user, cc/) + one cmd/MCP server (project proj/tools), all inside the world
        self._tools_patches()
        items = toolinv._raw_items()
        o = os.path.realpath(self.out)
        tools = os.path.join(self.p["proj"], "tools")
        got = sorted((it["kind"], it["scope"], it["name"], it["proj"]) for it in items)
        self.assertEqual(got, [("agent", "user", "sweep-agent", ""), ("cmd", "project", "sweep-cmd", tools),
                               ("hook", "user", "Stop", ""), ("mcp", "project", "sweep-mcp", tools),
                               ("skill", "user", "sweep-skill", "")])
        for it in items:
            self.assertTrue(os.path.realpath(it["file"]).startswith(o + os.sep), it["file"])

    def test_g_mcp_env_masked(self):
        # [R2] the detail popup text carries the env key with MASK, never the value
        self._tools_patches()
        mid = next(it["id"] for it in toolinv._raw_items() if it["kind"] == "mcp")
        code, body = toolinv.tool_file(mid)
        self.assertEqual(code, 200)
        self.assertEqual(json.loads(body["text"])["env"], {k: toolinv.MASK for k in sw.MCP_ENV})
        for v in sw.MCP_ENV.values():
            self.assertNotIn(v, json.dumps(body))

    def _att_rows(self, live):
        """Rows built from case h transcripts by the real parsers; liveness is the only stub."""
        saved = dict(parse._HUMAN_SEEN)
        self.addCleanup(lambda: (parse._HUMAN_SEEN.clear(), parse._HUMAN_SEEN.update(saved)))
        rows = {}
        with mock.patch.object(bgtasks, "boot_time", lambda: 0), \
                mock.patch.object(ctx_marks, "hook_win", lambda sid: 0), mock.patch.object(live_win, "_win_seen", {}), \
                mock.patch.object(live_win, "_win_ev", {}), mock.patch.object(notes, "sid_alive", lambda sid: False), \
                mock.patch.object(notes, "sid_alive_stale", lambda sid: False):
            for kind, sid, _cwd, fp in sw.att_paths(self.out):
                p = parse._parse_transcript(fp)
                self.assertEqual(p["sid"], sid)
                lv = {p["cwd"]: 1} if live else {}
                st = notes._sess_state(p["cwd"], p["shape"], lv, p["ask"], p["abort"], p["err"], sid=p["sid"],
                                       ask_tool=bool(p["askTool"]))
                win, _src = live_win._ctx_window(p["model"], p["ctx"] or 0, fp, p["sid"])
                rows[kind] = {"sid": sid, "cwd": p["cwd"], "state": st, "ageSec": int(NOW - (p["actAt"] or os.path.getmtime(fp))),
                              "ctx": p["ctx"] or 0, "win": win, "rep": p["rep"], "humanAt": int(p["humanAt"] or 0), "wreck": 0}
        return rows

    def test_h_attention_from_transcripts(self):
        # [R3] done / abort / loop / ctx95 from transcript lines, one per sid
        rows = self._att_rows(live=True)
        self.assertEqual({k: r["state"] for k, r in rows.items()},
                         {"done": "wait", "abort": "abort", "loop": "think", "ctx": "think"})
        self.assertGreaterEqual(rows["loop"]["rep"]["n"], attention.ATT_LOOP_N)
        self.assertTrue(attention.ATT_DONE_S[0] <= rows["done"]["ageSec"] <= attention.ATT_DONE_S[1])
        with mock.patch.object(attention, "wreck_of", lambda *a: None):
            ranked = attention._rank(list(rows.values()), {}, NOW)
        top = {r["sid"]: r["sigs"][0]["k"] for r in ranked}
        self.assertEqual(len(ranked), len(top))
        self.assertEqual(top, {rows["done"]["sid"]: "done", rows["abort"]["sid"]: "abort",
                               rows["loop"]["sid"]: "loop", rows["ctx"]["sid"]: "ctx95"})

    def test_h_no_live_process_reads_done(self):
        # [R3] negative: with no live process every case h row is done and nothing ranks
        rows = self._att_rows(live=False)
        self.assertEqual({r["state"] for r in rows.values()}, {"done"})
        with mock.patch.object(attention, "wreck_of", lambda *a: None):
            self.assertEqual(attention._rank(list(rows.values()), {}, NOW), [])


class DemoSlug(unittest.TestCase):
    def test_demo_memory_dir_matches_ident_slug(self):
        cwd = "/home/demo/\ud55c\uae00-caf\u00e9"
        got = demo_data._WorldPanels.session_context(mock.Mock(a=0), cwd)["memory"]["dir"]
        self.assertEqual(got, "/home/demo/.claude/projects/" + ident._slug(cwd) + "/memory")




class SweepWorldNoAttentionImport(unittest.TestCase):
    def test_thresholds_read_without_importing_attention(self):
        # The sweep tool must not import sidereus.attention (its import chain runs git and makes DATA_DIR folders).
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        code = ("import sys, runpy; sys.argv = ['sweep_world.py', '--help'];\n"
                "try:\n runpy.run_path(%r, run_name='not_main')\nexcept SystemExit: pass\n"
                "print('sidereus.attention' in sys.modules)") % os.path.join(root, "scripts", "sweep_world.py")
        r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, encoding="utf-8", timeout=30, cwd=root)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout.strip().splitlines()[-1], "False")

    def test_thresholds_match_attention(self):
        spec = importlib.util.spec_from_file_location("sweep_world_t", os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts", "sweep_world.py"))
        sw = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(sw)
        att = sidereus("attention")
        self.assertEqual((sw.ATT_DONE_S, sw.ATT_LOOP_N), (att.ATT_DONE_S, att.ATT_LOOP_N))

if __name__ == "__main__":
    unittest.main()
