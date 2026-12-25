"""«하네스 지도» (chouette/harness.py): event order, matcher/basename/timeout, effect from the script text, secrets kept
out, agent↔stage from a pipeline file, metadata only. Everything lives in a tmp dir (ctxsrc/toolinv/harness patched)."""
import json
import os
import shutil
import tempfile
import unittest
from unittest import mock

from tests._load import load, chouette
from tests.test_pipeline import SAMPLE

load()
H = chouette("harness")
CX = chouette("ctxsrc")
TV = chouette("toolinv")
PL = chouette("pipeline")
SENTINEL = "SENTINEL-transcript-body-do-not-leak"
# (hook command with an argument value in place of %s, its name); the other cmd_name callers' tests use it too.
ARG_CMDS = (('sh -c "cat /a/%s"', "sh"), ("node --require /%s.js a.js", "node"), ("python3 -W %s /p/x.py", "python3"), ("env -u %s x", "env"),
            ("uv run --with %s x.py", "uv"), ("npx %s", "npx"), ("bash %s", "bash"), ("perl -I /o/%s x.pl", "perl"), ("/o/g.sh --key %s", "g.sh"),
            ("if [ -f /%s ]; then x; fi", "command"), ("K=${K:-a %s b} /o/g.sh", "command"))


def _w(p, body):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8", newline="") as f:   # LF fixture on Windows too
        f.write(body if isinstance(body, str) else json.dumps(body))


class HarnessTest(unittest.TestCase):
    def setUp(self):
        t = self.tmp = tempfile.mkdtemp(prefix="chouette-hn-")
        cd, self.proj = os.path.join(t, "claude"), os.path.join(t, "proj")
        hk = os.path.join(cd, "hooks")
        _w(os.path.join(hk, "inject.py"), 'print(json.dumps({"hookSpecificOutput": {"additionalContext": "x"}}))\n')
        _w(os.path.join(hk, "block.py"), 'import sys\nsys.exit(2)\n')
        _w(os.path.join(hk, "log.py"), 'open("/dev/null", "a").write("x")\n')
        _w(os.path.join(cd, "settings.json"), {"hooks": {
            "Stop": [{"hooks": [{"type": "command", "command": "python3 " + os.path.join(hk, "log.py")}]}],
            "PreToolUse": [{"matcher": "Bash|Edit", "hooks": [
                {"type": "command", "command": "/usr/bin/python3 -u " + os.path.join(hk, "block.py") + " --token=xyzzy", "timeout": 5}]}],
            "UserPromptSubmit": [{"hooks": [{"type": "command", "command": "FOO=secret node " + os.path.join(hk, "inject.py")}]}],
            "SessionStart": [{"hooks": [{"type": "command", "command": "/nowhere/missing.sh --key=xyzzy"}]}],
            "Zeta": [{"hooks": [{"type": "command", "command": "--token=xyzzy"}]}]}})
        _w(os.path.join(cd, "CLAUDE.md"), "rules\n")
        _w(os.path.join(self.proj, "AGENTS.md"), "proj rules\n")
        _w(os.path.join(self.proj, ".claude", "agents", "designer.md"), "---\nname: designer\n---\n")
        _w(os.path.join(self.proj, ".claude", "pipelines", "demo.json"), SAMPLE)
        _w(os.path.join(t, "cj.json"), {})
        self.saved = [(CX, "CLAUDE_DIR", CX.CLAUDE_DIR), (CX, "CLAUDE_JSON", CX.CLAUDE_JSON),
                      (CX, "CLAUDE_PROJECTS", CX.CLAUDE_PROJECTS), (CX, "_git_root", CX._git_root),
                      (TV, "known_projects", TV.known_projects), (PL, "_proj_ok", PL._proj_ok),
                      (H, "_proj_ok", H._proj_ok), (H, "tool_uses", H.tool_uses), (H, "scanning", H.scanning), (H, "mcp_status", H.mcp_status),
                      (H, "DATA_DIR", H.DATA_DIR), (TV, "tool_uses", TV.tool_uses),
                      (TV, "hook_load", TV.hook_load), (TV, "scanning", TV.scanning)]
        CX.CLAUDE_DIR, CX.CLAUDE_JSON, CX.CLAUDE_PROJECTS = cd, os.path.join(t, "cj.json"), os.path.join(t, "projects")
        CX._git_root = lambda c: ""
        TV.known_projects = lambda: [self.proj]
        PL._proj_ok = H._proj_ok = lambda p: p == self.proj
        H.tool_uses = lambda d: {"hook:PreToolUse:Bash": {"n": 3, "last": 10}, "hook:PreToolUse:Read": {"n": 9, "last": 20},
                                 "hook:Stop": {"n": 2, "last": 5}, "agent:designer": {"n": 4, "last": 1}}
        H.scanning = lambda days=None: False
        TV.tool_uses = lambda d: {}   # scan_items() must not read live usage
        TV.hook_load, TV.scanning = (lambda d: {}), (lambda days=None: False)   # nor start the toolidx scan thread
        H.mcp_status = lambda d: {}
        H.DATA_DIR = os.path.join(t, "data")
        H._EFF_CACHE.clear()

    def tearDown(self):
        for mod, k, v in self.saved:
            setattr(mod, k, v)
        H._EFF_CACHE.clear()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _body(self):
        code, b = H.harness(self.proj, 30)
        self.assertEqual(code, 200)
        return b

    def _hook(self, b, ev):
        return next(e for e in b["events"] if e["ev"] == ev)["hooks"][0]

    def test_event_order_and_fields(self):
        hk, hh = os.path.join(self.tmp, "claude", "hooks"), chouette("toolidx").hook_hash
        blk, log = "/usr/bin/python3 -u " + os.path.join(hk, "block.py") + " --token=xyzzy", "python3 " + os.path.join(hk, "log.py")
        H.tool_uses = lambda d: {"hookc:PreToolUse:Bash#" + hh(blk): {"n": 3, "last": 10}, "hookc:PreToolUse:Read#" + hh(blk): {"n": 9, "last": 20},
                                 "hookc:Stop#" + hh(log): {"n": 2, "last": 5}}
        b = self._body()
        self.assertEqual([e["ev"] for e in b["events"]], list(H.EVENTS) + ["Zeta"])
        h = self._hook(b, "PreToolUse")
        self.assertEqual((h["matcher"], h["cmd"], h["timeout"], h["src"], h["n"], h["last"]), ("Bash|Edit", "block.py", 5, "user", 3, 10))
        self.assertEqual((self._hook(b, "Stop")["n"], self._hook(b, "Stop")["timeout"]), (2, None))

    def test_runs_per_hook_or_group(self):
        hk = os.path.join(self.tmp, "claude", "hooks")
        a, c = "python3 " + os.path.join(hk, "log.py"), "python3 " + os.path.join(hk, "inject.py")
        _w(os.path.join(self.tmp, "claude", "settings.json"), {"hooks": {
            "Stop": [{"hooks": [{"type": "command", "command": a}, {"type": "command", "command": c}]}],
            "PreCompact": [{"hooks": [{"type": "command", "command": a}, {"type": "command", "command": c}]}]}})
        tid = chouette("toolidx")
        H.tool_uses = lambda d: {"hook:Stop": {"n": 5, "last": 9}, "hookc:Stop#" + tid.hook_hash(a): {"n": 5, "last": 9},
                                 "hook:PreCompact": {"n": 4, "last": 8}}
        b = self._body()
        st = next(e for e in b["events"] if e["ev"] == "Stop")["hooks"]
        self.assertEqual([(h["n"], h["quiet"]) for h in st], [(5, 0), (None, 1)])   # no record = unknown, not 0
        pc = next(e for e in b["events"] if e["ev"] == "PreCompact")["hooks"]
        self.assertEqual([(h["n"], h["quiet"]) for h in pc], [(None, 1), (None, 1)])   # event total never borrowed

    def test_other_project_stop_hook_marks_shared_time(self):
        oth = os.path.join(self.tmp, "other")
        _w(os.path.join(oth, ".claude", "settings.json"), {"hooks": {"Stop": [{"hooks": [{"type": "command", "command": "python3 /o/secret-slow.py"}]}]}})
        cost = {"mruns": 60, "ms": 240000, "blk": 1, "out": 1, "subs": [""], "amb": False, "full": True}
        with mock.patch.object(H, "hook_fires", lambda ev, m, s: (60, "2026-10-01", False)), mock.patch.object(H, "hook_cost", lambda ev, m, s: dict(cost)), \
                mock.patch.object(H, "hook_over", lambda *a: False):
            alone = self._hook(self._body(), "Stop")["cost"]
            TV.known_projects = lambda: [self.proj, oth]
            b = self._body()
        self.assertNotIn("x", alone)
        self.assertEqual(self._hook(b, "Stop")["cost"]["x"], 1)
        self.assertNotIn("x", self._hook(b, "PreToolUse")["cost"])
        self.assertNotIn("secret-slow", json.dumps(b))   # only the flag goes out
        self.assertNotIn(oth, json.dumps(b))

    def test_effects(self):
        b = self._body()
        self.assertEqual([self._hook(b, e)["eff"] for e in ("UserPromptSubmit", "PreToolUse", "Stop", "SessionStart")],
                         ["inject", "block", "log", "unknown"])

    def test_binary_and_outside_roots(self):
        cd = os.path.join(self.tmp, "claude", "hooks")
        with open(os.path.join(cd, "bin"), "wb") as f:
            f.write(b"\xca\xfe\xba\xbe\0\0\0\2additionalContext")
        out = os.path.join(self.tmp, "elsewhere.py")   # outside ~/.claude · data dir · project
        _w(out, 'print("additionalContext")\n')
        self.assertEqual(H.effect(os.path.join(cd, "bin"), self.proj), "bin")
        self.assertEqual(H.effect(out, self.proj), "ext")
        self.assertEqual(H.effect(os.path.join(self.tmp, "nope.py"), self.proj), "unknown")

    def test_secrets_basename_only(self):
        b = self._body()
        self.assertEqual(self._hook(b, "UserPromptSubmit")["cmd"], "inject.py")
        self.assertEqual(self._hook(b, "SessionStart")["cmd"], "missing.sh")
        self.assertEqual(self._hook(b, "Zeta")["cmd"], "command")
        blob = json.dumps(b["events"])   # rule paths and proj carry the tmp dir by design; hook rows never do
        for bad in ("xyzzy", "secret", "FOO", "/usr/bin", self.tmp):   # ⚠fixture secret must not be hex: rows carry hex "ch" hashes
            self.assertNotIn(bad, blob)

    def test_cmd_name_masks_inline_code(self):
        for c, want in (('node -e "if(/x/.test(cmd)){console.error(\'SENTINEL_X\')}"', "node"), ('bash -c "jq -r .x | grep SENTINEL_X"', "bash")):
            self.assertEqual(H.cmd_name(c), want)
            self.assertNotIn("SENTINEL_X", H.cmd_name(c))
        self.assertEqual(H.cmd_name("python3 /a/b/hook.py --x"), "hook.py")

    @unittest.skipIf(os.name == "nt", "POSIX quoting")
    def test_cmd_name_table(self):
        for c, want in ARG_CMDS + (
                ('sh -c "cat /a/b"', "sh"), ("node --require /x.js a.js", "node"), ("python3 -W ignore /p/x.py", "python3"), ("env -u TOKEN x", "env"),
                ("uv run --with s x.py", "uv"), ("/p/x.sh --token abc/def", "x.sh"), ("uv run x.py", "x.py"), ("$CLAUDE_PROJECT_DIR/.claude/hooks/x.sh", "x.sh"),
                ('python3 "$HOME/a b/x.py" arg', "x.py"), ("env A=1 /p/x.sh arg", "x.sh"), ("if [ -f /a/b ]; then /p/x.sh; fi", "command"),
                (None, ""), (5, ""), ("", ""), (" \n", "")):
            self.assertEqual(H.cmd_name(c), want, c)

    @unittest.skipIf(os.name == "nt", "POSIX quoting")
    def test_flag_value_is_not_the_script(self):
        for c, _n in ARG_CMDS:
            self.assertNotIn(SENTINEL, H._script_tok(c % SENTINEL), c)
        for c, want in (("node --require /x.js a.js", ""), ("bash -c '/p/x.sh --k v'", ""), ("cd /p && python3 x.py", ""), (None, ""),
                        ("python3 -u /p/x.py a", "/p/x.py"), ("A=1 bash '/a b/my hook.sh'", "/a b/my hook.sh"), ("~/h/x.sh || true", "~/h/x.sh"),
                        ("node $CLAUDE_PLUGIN_ROOT/run.cjs $CLAUDE_PLUGIN_ROOT/a.mjs", "$CLAUDE_PLUGIN_ROOT/run.cjs")):
            self.assertEqual(H._script_tok(c), want, c)
        pre = os.path.join(self.proj, "pre.py")
        _w(pre, '"""Not the hook."""\nprint("additionalContext")\n')
        _w(os.path.join(self.proj, ".claude", "settings.json"), {"hooks": {"Stop": [{"hooks": [
            {"type": "command", "command": "node --require %s main.js" % pre}, {"type": "command", "command": "bash -c '/no/x.sh --k v'"},
            {"type": "command", "command": "bash /no/x.sh"}]}]}})
        rows = [h for e in self._body()["events"] for h in e["hooks"] if h["src"] == "project"]
        self.assertEqual([(h["cmd"], h["open"] != "", h["desc"], h["miss"]) for h in rows],
                         [("node", False, "", 0), ("bash", False, "", 0), ("x.sh", False, "", 1)])

    def test_agents_rules_counts(self):
        b = self._body()
        ag = {a["name"]: a for a in b["agents"]}
        self.assertEqual((ag["designer"]["scope"], ag["designer"]["n"], ag["designer"]["pipes"]),
                         ("project", 4, [{"pipe": "demo", "stage": "설계"}]))
        self.assertEqual(ag["verifier"]["scope"], "")
        self.assertEqual(sorted(s["stage"] for s in ag["verifier"]["pipes"]), ["검증", "재검증"])
        self.assertEqual([r["order"] for r in b["rules"]], [1, 2])
        self.assertEqual([r["scope"] for r in b["rules"]], ["user", "project"])   # R4: only the files of the Claude folder are shared
        self.assertEqual(sorted(b["counts"]), ["cmd", "mcp", "skill"])
        self.assertFalse(b["scanning"])

    def test_metadata_only(self):
        tp = os.path.join(self.tmp, "projects", "-p", "s.jsonl")
        _w(tp, json.dumps({"type": "attachment", "uuid": "u", "attachment": {"type": "hook_success", "hookName": "Stop",
                           "content": SENTINEL, "stdout": SENTINEL}}) + "\n")
        blob = json.dumps(self._body(), ensure_ascii=False)
        self.assertNotIn(SENTINEL, blob)
        self.assertNotIn("secret-task-text", blob)
        self.assertNotIn("additionalContext", blob)

    def test_header_desc(self):
        hk = os.path.join(self.tmp, "claude", "hooks")
        cases = {
            "doc.py": ('#!/usr/bin/env python3\n# -*- coding: utf-8 -*-\n"""**Inject** the `quota` line.\n\nMore.\n"""\n', "Inject the quota line."),
            "doc2.py": ('"""\n  Second   line  starts here\n"""\n', "Second line starts here"),
            "hash.sh": ("#!/bin/bash\n#\n#   'Log every stop'\n# more\necho x\n", "Log every stop"),
            "slash.js": ("#!/usr/bin/env node\n//\n// Guard the edit tool\nconsole.log(1)\n", "Guard the edit tool"),
            "code.py": ("import os  # not a header\n", ""),
            "sec.sh": ("# API_TOKEN=abcdef0123456789abcdef0123\n", ""),  # gitleaks:allow
            "long.py": ("# " + "x" * 300 + "\n", "x" * (H.HN_DESC_MAX - 1) + "…"),
        }
        for nm, (src, want) in cases.items():
            _w(os.path.join(hk, nm), src)
            self.assertEqual(H._scan(os.path.join(hk, nm), self.proj)[1], want, nm)
        out = os.path.join(self.tmp, "elsewhere.py")   # outside the readable roots: never opened
        _w(out, "# Outside header\n")
        self.assertEqual(H._scan(out, self.proj), ("ext", ""))
        b = self._body()
        self.assertTrue(all(h["desc"] == "" for e in b["events"] for h in e["hooks"]))

    def test_plugin_desc_fallback(self):
        cd = os.path.join(self.tmp, "claude")
        root = os.path.join(cd, "plugins", "cache", "mk", "demo", "1.0.0")
        _w(os.path.join(root, ".claude-plugin", "plugin.json"), {"description": "Demo `plugin` " + "y" * 200})
        _w(os.path.join(root, "hooks", "run.py"), "print(1)\n")
        _w(os.path.join(root, "hooks", "hdr.py"), "# Own header\n")
        hf = os.path.join(root, "hooks", "hooks.json")
        g = lambda s: {"hooks": [{"type": "command", "command": "python3 ${CLAUDE_PLUGIN_ROOT}/hooks/" + s}]}
        items = [{"scope": "plugin", "file": hf, "key": ("hook", "Stop"), "entry": g("run.py")},
                 {"scope": "plugin", "file": hf, "key": ("hook", "Stop"), "entry": g("hdr.py")}]
        rows = next(e for e in H._hook_rows(items, self.proj, {}) if e["ev"] == "Stop")["hooks"]
        self.assertEqual(rows[0]["desc"], ("Demo plugin " + "y" * 200)[:H.HN_DESC_MAX - 1] + "…")
        self.assertEqual(rows[1]["desc"], "Own header")
        self.assertEqual(rows[0]["plug"], "demo")

    def test_open_refs(self):
        b = self._body()
        refs = {e["ev"]: e["hooks"][0]["open"] for e in b["events"] if e["hooks"]}
        self.assertEqual(refs["PreToolUse"], "h:PreToolUse:0")
        self.assertEqual((refs["SessionStart"], refs["Zeta"]), ("", ""))   # unknown effect: not clickable
        code, f = H.harness_file(self.proj, refs["PreToolUse"])
        self.assertEqual((code, f["name"], f["lang"]), (200, "block.py", "python"))
        self.assertIn("sys.exit(2)", f["text"])
        self.assertNotIn(self.tmp, json.dumps(b["events"]))
        r = H.harness_file(self.proj, b["rules"][1]["open"])
        self.assertEqual((r[0], r[1]["text"]), (200, "proj rules\n"))
        ag = next(a for a in b["agents"] if a["name"] == "designer")
        self.assertEqual(H.harness_file(self.proj, ag["open"])[1]["name"], "designer.md")
        self.assertEqual(next(a for a in b["agents"] if a["name"] == "verifier")["open"], "")

    def test_hook_script_redacted(self):
        gh, sk = "ghp_" + "A1b2C3d4E5f6G7h8", "sk-ant-api03-" + "Zz9Yy8Xx7Ww6Vv5"
        with open(os.path.join(self.tmp, "claude", "hooks", "block.py"), "a", encoding="utf-8") as f:
            f.write("TOK = '%s'\nK = '%s'\nsys.exit(2)\n" % (gh, sk))
        code, f = H.harness_file(self.proj, "h:PreToolUse:0")
        self.assertEqual(code, 200)
        self.assertNotIn(gh, f["text"])
        self.assertNotIn(sk, f["text"])
        self.assertIn("ghp_", f["text"])

    def test_open_refused(self):
        hk = os.path.join(self.tmp, "claude", "hooks")
        out = os.path.join(self.tmp, "elsewhere.py")
        _w(out, "print(1)\n")
        with open(os.path.join(hk, "bin"), "wb") as f:
            f.write(b"\xca\xfe\xba\xbe\0\0")
        cfg = os.path.join(self.tmp, "claude", "settings.json")
        _w(cfg, {"hooks": {"Stop": [{"hooks": [{"type": "command", "command": "python3 " + out},
                                               {"type": "command", "command": os.path.join(hk, "bin")}]}]}})
        b = self._body()
        st = next(e for e in b["events"] if e["ev"] == "Stop")["hooks"]
        self.assertEqual([(h["eff"], h["open"]) for h in st], [("ext", ""), ("bin", "")])
        self.assertEqual(H.harness_file(self.proj, "h:Stop:0")[0], 404)   # outside the roots even when asked directly
        self.assertEqual(H.harness_file(self.proj, "h:Stop:1")[0], 404)
        for bad in ("", "x", "h:Stop", "r:-1", "a:../x", "/etc/passwd", "h:Stop:0/../1"):
            self.assertEqual(H.harness_file(self.proj, bad)[0], 400, bad)
        self.assertEqual(H.harness_file(self.proj, "r:99")[0], 404)
        self.assertEqual(H.harness_file(self.proj, "a:nobody")[0], 404)
        self.assertEqual(H.harness_file("/elsewhere", "r:0")[0], 400)
        big = os.path.join(self.proj, ".claude", "agents", "big.md")
        _w(big, "x" * (H.HN_FILE_MAX + 1))
        self.assertEqual(H.harness_file(self.proj, "a:big")[0], 413)
        _w(big, "a\0b")
        self.assertEqual(H.harness_file(self.proj, "a:big")[0], 415)
        out = os.path.join(self.tmp, "outside.md")   # symlinked agent pointing outside the roots
        _w(out, "secret\n")
        os.symlink(out, os.path.join(self.proj, ".claude", "agents", "link.md"))
        self.assertEqual(H.harness_file(self.proj, "a:link")[0], 404)

    def _mcp_fixture(self):
        cd = os.path.join(self.tmp, "claude")
        sec = {"env": {"API_KEY": SENTINEL}, "headers": {"Authorization": SENTINEL}}
        _w(os.path.join(self.tmp, "cj.json"), {"mcpServers": {"web": dict(sec, type="http", url="https://x/?token=" + SENTINEL)}})
        _w(os.path.join(self.proj, ".mcp.json"), {"mcpServers": {
            "local": dict(sec, command="node", args=["--api-key", SENTINEL]), "off": {"command": "x"}}})
        _w(os.path.join(self.proj, ".claude", "settings.local.json"), {"disabledMcpjsonServers": ["off"]})
        root = os.path.join(cd, "plugins", "cache", "mk", "demo", "1.0.0")
        _w(os.path.join(root, ".mcp.json"), {"mcpServers": {"pm": dict(sec, type="sse", url="https://y/" + SENTINEL)}})
        _w(os.path.join(root, "skills", "pk", "SKILL.md"), "---\nname: pk\n---\nplugin skill\n")
        _w(os.path.join(cd, "plugins", "installed_plugins.json"), {"plugins": {"demo@mk": [{"installPath": root}]}})
        _w(os.path.join(cd, "skills", "us", "SKILL.md"), "---\nname: us\n---\nuser skill\n")
        _w(os.path.join(self.proj, ".claude", "skills", "ps", "SKILL.md"), "project skill\n")
        H.tool_uses = lambda d: {"mcp:local": {"n": 2, "last": 7}, "mcp:web": {"n": 5, "last": 3},
                                 "mcp:pm": {"n": 1, "last": 4}, "mcp:plugin_demo_pm": {"n": 3, "last": 9},
                                 "skill:us": {"n": 6, "last": 11}, "skill:demo:pk": {"n": 1, "last": 2}}

    def test_mcps_fields_and_no_secret(self):
        self._mcp_fixture()
        b = self._body()
        self.assertEqual([m["name"] for m in b["mcps"]], ["web", "pm", "local", "off"])   # on first, then n desc
        m = {x["name"]: x for x in b["mcps"]}
        self.assertEqual({k: v for k, v in m["web"].items() if k != "tid"},
                         {"name": "web", "scope": "user", "plug": "", "transport": "http", "on": True, "n": 5, "last": 3,
                          "status": "none", "err": "", "fail_at": 0, "ok_at": 0})
        self.assertEqual((m["pm"]["scope"], m["pm"]["plug"], m["pm"]["transport"], m["pm"]["n"], m["pm"]["last"]),
                         ("plugin", "demo", "sse", 4, 9))   # summed across both key forms
        self.assertEqual((m["local"]["transport"], m["local"]["n"], m["off"]["on"], m["off"]["n"]), ("stdio", 2, False, 0))
        self.assertEqual(b["counts"]["mcp"], 3)
        blob = json.dumps(b, ensure_ascii=False)
        for bad in (SENTINEL, "API_KEY", "Authorization", "https://", "--api-key"):
            self.assertNotIn(bad, blob)

    def test_mcp_status_rows(self):
        self._mcp_fixture()
        H.mcp_status = lambda d: {"mcp:local": {"status": "fail", "err": "CONNECT_TIMEOUT", "fail_at": 8, "ok_at": 7},
                                  "mcp:plugin_demo_pm": {"status": "ok", "err": "", "fail_at": 2, "ok_at": 9}}
        b = self._body()
        self.assertEqual([m["name"] for m in b["mcps"]], ["local", "web", "pm", "off"])   # failed first
        m = {x["name"]: x for x in b["mcps"]}
        self.assertEqual((m["local"]["status"], m["local"]["err"], m["local"]["fail_at"]), ("fail", "CONNECT_TIMEOUT", 8))
        self.assertEqual((m["pm"]["status"], m["web"]["status"]), ("ok", "none"))

    def test_skills_and_open(self):
        self._mcp_fixture()
        b = self._body()
        sk = {s["name"]: s for s in b["skills"]}
        self.assertEqual(b["skills"][0]["name"], "us")
        self.assertEqual((sk["us"]["scope"], sk["us"]["n"], sk["us"]["last"], sk["us"]["plug"]), ("user", 6, 11, ""))
        self.assertEqual((sk["demo:pk"]["scope"], sk["demo:pk"]["plug"], sk["demo:pk"]["n"]), ("plugin", "demo", 1))
        self.assertEqual(sk["ps"]["scope"], "project")
        self.assertNotIn(self.tmp, json.dumps(b["skills"]))
        for nm, want in (("us", "user skill"), ("demo:pk", "plugin skill"), ("ps", "project skill")):
            code, f = H.harness_file(self.proj, sk[nm]["open"])
            self.assertEqual((code, f["name"]), (200, "SKILL.md"), nm)
            self.assertIn(want, f["text"])
        self.assertEqual(H.harness_file(self.proj, "s:999")[0], 404)
        for bad in ("s:", "s:us", "s:-1", "s:0/../1"):
            self.assertEqual(H.harness_file(self.proj, bad)[0], 400, bad)

    def test_skill_stage_refs(self):
        self._mcp_fixture()
        _w(os.path.join(self.proj, ".claude", "pipelines", "sk.json"), {"v": 1, "name": "sk", "title": "t", "defaults": {"model": "inherit", "retry": 0}, "stages": [
            {"title": "만들기", "agent": "impl", "task": "x", "skill": "us"}, {"title": "유령", "agent": "impl", "task": "x", "skill": "ghost"}]})
        H.tool_uses = lambda d: {"skill:us": {"n": 6, "last": 11}, "skill:ghost": {"n": 2, "last": 3}}
        b = self._body()
        sk = {s["name"]: s for s in b["skills"]}
        self.assertEqual(sk["us"]["pipes"], [{"pipe": "sk", "stage": "만들기"}])
        self.assertEqual((sk["ps"]["pipes"], sk["demo:pk"]["pipes"]), ([], []))
        g = sk["ghost"]
        self.assertEqual((g["open"], g["scope"], g["plug"], g["on"], g["n"], g["last"], g["pipes"]),
                         ("", "", "", True, 2, 3, [{"pipe": "sk", "stage": "유령"}]))
        code, f = H.harness_file(self.proj, sk["us"]["open"])   # open index still the pre-sort one
        self.assertEqual(code, 200)
        self.assertIn("user skill", f["text"])
        ag = {a["name"]: a for a in b["agents"]}
        self.assertIn({"pipe": "sk", "stage": "만들기"}, ag["impl"]["pipes"])
        self.assertEqual(H._stage_refs({"pipelines": [{"name": "p", "stages": [{"title": "a"}, {"title": "b", "skill": ""}]}]}, "skill"), {})

    def test_stage_skill_that_is_a_command_is_not_missing(self):
        _w(os.path.join(self.tmp, "claude", "commands", "ship.md"), "ship it\n")
        _w(os.path.join(self.proj, ".claude", "pipelines", "sk.json"), {"v": 1, "name": "sk", "title": "t", "defaults": {"model": "inherit", "retry": 0}, "stages": [
            {"title": "a", "agent": "impl", "task": "x", "skill": "ship"}, {"title": "b", "agent": "impl", "task": "x", "skill": "ghost"}]})
        H.tool_uses = lambda d: {"cmd:ship": {"n": 3, "last": 5}}
        b = chouette("harness_verdict").verdict(self._body(), 30)
        sk = {s["name"]: s for s in b["skills"]}
        self.assertEqual((sk["ship"]["scope"], sk["ship"]["n"], sk["ship"].get("vd")), ("user", 3, None))
        self.assertEqual((sk["ghost"]["scope"], sk["ghost"]["vd"]["why"]), ("", "ref_missing"))

    def test_skill_uses_match_the_tools_list(self):
        self._mcp_fixture()
        TV.tool_uses = H.tool_uses = lambda d: {"skill:us": {"n": 6, "last": 11}, "cmd:us": {"n": 4, "last": 20}, "cmd:ps": {"n": 1, "last": 2}}
        both = lambda: ({s["name"]: (s["n"], s["last"]) for s in self._body()["skills"]},
                        {r["name"]: (r["uses"], r["last"]) for r in TV.scan_items(30) if r["kind"] == "skill"})
        hn, tl = both()
        self.assertEqual((hn["us"], hn["ps"]), ((10, 20), (1, 2)))
        self.assertEqual(hn, tl)
        _w(os.path.join(self.tmp, "claude", "commands", "us.md"), "same name\n")   # a command row owns those calls now
        hn, tl = both()
        self.assertEqual(hn["us"], (6, 11))
        self.assertEqual(hn, tl)

    def test_rule_chars_read_only_past_the_limit(self):
        p = os.path.join(self.proj, "AGENTS.md")
        _w(p, "\uac00" * 20000)                                    # 60,000 bytes, 20,000 characters
        self.assertEqual([r["chars"] for r in self._body()["rules"]], [None, 20000])
        real = CX.read_text
        try:
            CX.read_text = lambda *a, **k: (_ for _ in ()).throw(OSError())
            self.assertIsNone(H._rule_chars(p, 60000))
        finally:
            CX.read_text = real

    def test_R3_mcp_tid_matches_tools_list_id(self):
        self._mcp_fixture()
        b = self._body()
        ids = {(it["name"], it["scope"]): it["id"] for it in TV._raw_items() if it["kind"] == "mcp"}
        listed = set(r["id"] for r in TV.scan_items(30) if r["kind"] == "mcp")
        for m in b["mcps"]:
            self.assertEqual(m["tid"], ids[(m["name"], m["scope"])], m["name"])
            self.assertIn(m["tid"], listed, m["name"])   # reachable in the Tools list
        self.assertNotIn(self.tmp, json.dumps(b["mcps"]))

    def test_R2_R3_skill_tid_matches_tools_list_id(self):
        self._mcp_fixture()
        _w(os.path.join(self.proj, ".claude", "pipelines", "sk.json"), {"v": 1, "name": "sk", "title": "t", "defaults": {"model": "inherit", "retry": 0}, "stages": [
            {"title": "build", "agent": "impl", "task": "x", "skill": "us"}, {"title": "ghost", "agent": "impl", "task": "x", "skill": "ghost"}]})
        b = self._body()
        ids = {it["name"]: it["id"] for it in TV._raw_items() if it["kind"] == "skill"}
        listed = set(r["id"] for r in TV.scan_items(30) if r["kind"] == "skill")
        sk = {s["name"]: s for s in b["skills"]}
        for nm in ("us", "ps", "demo:pk"):
            self.assertEqual(sk[nm]["tid"], ids[nm], nm)
            self.assertIn(sk[nm]["tid"], listed, nm)
        self.assertEqual(sk["us"]["pipes"], [{"pipe": "sk", "stage": "build"}])
        self.assertEqual(sk["ghost"]["tid"], "")   # named by a stage, not installed: no Tools row to join
        self.assertNotIn(self.tmp, json.dumps(b["skills"]))

    def test_skill_open_outside_roots_refused(self):
        out = os.path.join(self.tmp, "outside", "SKILL.md")
        _w(out, SENTINEL + "\n")
        d = os.path.join(self.tmp, "claude", "skills", "ln")
        os.makedirs(d)
        os.symlink(out, os.path.join(d, "SKILL.md"))
        b = self._body()
        s = next(x for x in b["skills"] if x["name"] == "ln")
        self.assertEqual(s["open"], "")
        i = [it["name"] for it in H._skill_list(self.proj)].index("ln")
        self.assertEqual(H.harness_file(self.proj, "s:%d" % i)[0], 404)   # refused even when asked directly
        self.assertNotIn(SENTINEL, json.dumps(b))

    def test_unknown_project(self):
        self.assertEqual(H.harness("/elsewhere", 30)[0], 400)
        self.assertEqual(H.harness(self.proj, "x")[0], 400)

    def test_rm_ids_stable_unique_and_only_on_allowed_sources(self):
        dup = {"type": "command", "command": "x.sh"}
        cd = os.path.join(self.tmp, "claude")
        _w(os.path.join(self.proj, ".claude", "settings.local.json"),
           {"hooks": {"Stop": [{"hooks": [dup]}, {"hooks": [dup]}]}})
        _w(os.path.join(cd, "settings.local.json"), {"hooks": {"Stop": [{"hooks": [{"type": "command", "command": "y.sh"}]}]}})
        rows = [h for e in self._body()["events"] for h in e["hooks"]]
        loc = [h["rm"] for h in rows if h["src"] == "project-local"]
        self.assertEqual(len(loc), 2)
        self.assertNotEqual(loc[0], loc[1])                       # k-th duplicate gets its own id
        self.assertTrue(all(h["rm"].startswith("r") and len(h["rm"]) == 17 for h in rows if h["src"] in ("user", "project-local")))
        self.assertEqual([h["rm"] for h in rows if h["src"] == "user-local"], [""])
        self.assertEqual([h["rm"] for e in self._body()["events"] for h in e["hooks"]], [h["rm"] for h in rows])   # stable across calls
        self.assertFalse(any(cd in h["rm"] or "x.sh" in h["rm"] for h in rows))


class WindowsArgv(unittest.TestCase):
    """POSIX shlex eats `\\`; on Windows hook commands keep their drive paths (simulated via os.name)."""

    def test_backslash_paths_kept(self):
        from unittest import mock
        hf = chouette("hook_fields")
        cmd = 'python "C:\\a b\\hooks\\inject.py" --x C:\\h\\y.py'
        with mock.patch.object(H.os, "name", "nt"):
            self.assertEqual(hf.split_cmd(cmd), ["python", "C:\\a b\\hooks\\inject.py", "--x", "C:\\h\\y.py"])
            self.assertEqual(H._script_tok(cmd), "C:\\a b\\hooks\\inject.py")
        self.assertEqual(H._script_tok("python '/a b/x.py'"), "/a b/x.py")


if __name__ == "__main__":
    unittest.main()
