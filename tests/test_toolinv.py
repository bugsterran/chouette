"""«도구» inventory (chouette/toolinv.py): kinds, scopes, flags, masking, plugin ro, stable ids, demo.
Fixtures live in a temp dir; ctxsrc.CLAUDE_DIR/CLAUDE_JSON and toolinv's lookups are patched (never the live ~/.claude)."""
import json
import os
import shutil
import tempfile
import unittest
from unittest import mock

from tests._load import load, chouette

load()
cx = chouette("ctxsrc")
tv = chouette("toolinv")
SECRET = "SECRET-ENV-do-not-leak"
HOOKSECRET = "API_TOKEN=abcdef0123456789abcdef"


class ToolInvTest(unittest.TestCase):
    def setUp(self):
        t = self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="chouette-tv-"))
        self.home = os.path.join(t, "home", ".claude")
        self.proj = os.path.join(t, "work", "repo")
        self.gone = os.path.join(t, "work", "gone")
        self.cj = os.path.join(t, "home", ".claude.json")
        w = self._w
        w(os.path.join(self.home, "skills", "ship", "SKILL.md"), "---\nname: ship\n---\nbody")
        w(os.path.join(self.home, "skills", "shipp", "SKILL.md"), "x")
        w(os.path.join(self.home, "skills", "quiet", "SKILL.md"), "x")
        w(os.path.join(self.home, "agents", "rev.md"), "---\nname: reviewer\ndescription: d\n---\n")
        w(os.path.join(self.home, "chouette-off", "agents", "parked.md"), "x")
        w(os.path.join(self.home, "commands", "git", "push.md"), "x")
        w(os.path.join(self.home, "settings.json"), json.dumps({
            "skillOverrides": {"quiet": "off"},
            "hooks": {"Stop": [{"hooks": [{"type": "command", "command": "run " + HOOKSECRET}]}]},
            "enabledPlugins": {"pl@mk": True}}))
        w(os.path.join(self.proj, ".claude", "skills", "ship", "SKILL.md"), "p" * 70)
        w(os.path.join(self.proj, ".claude", "settings.local.json"),
          json.dumps({"disabledMcpjsonServers": ["gh"]}))
        w(os.path.join(self.proj, ".mcp.json"), json.dumps({"mcpServers": {
            "gh": {"command": "gh", "env": {"GH_TOKEN": SECRET}}, "ok": {"url": "u", "headers": {"Auth": SECRET}}}}))
        w(self.cj, json.dumps({"mcpServers": {"docs": {"command": "npx", "env": {"K": SECRET}}},
                               "projects": {self.proj: {"mcpServers": {"loc": {"command": "c"}}},
                                            self.gone: {"mcpServers": {"x": {}}}}}))
        plug = os.path.join(self.home, "plugins", "cache", "mk", "pl", "1.0")
        w(os.path.join(plug, "skills", "lint", "SKILL.md"), "x")
        w(os.path.join(plug, ".mcp.json"), json.dumps({"mcpServers": {"pw": {"env": {"T": SECRET}}}}))
        w(os.path.join(self.home, "plugins", "installed_plugins.json"),
          json.dumps({"plugins": {"pl@mk": [{"installPath": plug}]}}))
        self.saved = (cx.CLAUDE_DIR, cx.CLAUDE_JSON, tv._allowed_cwds, tv.tool_uses, tv.hook_load, tv.scanning)
        cx.CLAUDE_DIR, cx.CLAUDE_JSON = self.home, self.cj
        tv._allowed_cwds = lambda **k: {}
        tv.tool_uses = lambda days: {"skill:ship": {"n": 4, "last": 100}, "mcp:docs": {"n": 2, "last": 50}}
        tv.hook_load, tv.scanning = (lambda days: {}), (lambda days=None: False)   # no live index, no scan thread

    def tearDown(self):
        cx.CLAUDE_DIR, cx.CLAUDE_JSON, tv._allowed_cwds, tv.tool_uses, tv.hook_load, tv.scanning = self.saved
        shutil.rmtree(self.tmp, ignore_errors=True)

    @staticmethod
    def _w(p, text):
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8") as f:
            f.write(text)

    def _by(self):
        return {(r["kind"], r["scope"], r["name"]): r for r in tv.scan_items(30)}

    def test_known_projects(self):
        self.assertEqual(tv.known_projects(), [self.proj])          # missing dir dropped
        extra = os.path.join(self.tmp, "work")
        tv._allowed_cwds = lambda **k: {extra: {}, "relative": {}}
        self.assertEqual(tv.known_projects(), sorted([self.proj, extra]))

    def test_known_projects_never_waits_for_sessions(self):
        # with no snapshot yet each wait>0 call blocked 0.5 s and the empty result was not cached (1.0 s per /api/tools)
        S, wk = chouette("sessions"), chouette("work")
        waits = []
        saved = (dict(S._SNAP), S._REFRESH["on"], S.sessions_snapshot_wait, list(wk._ALLOW))

        def restore():
            S._SNAP.update(saved[0])
            S._REFRESH["on"], S.sessions_snapshot_wait = saved[1], saved[2]
            wk._ALLOW[:] = saved[3]
        self.addCleanup(restore)
        S._SNAP.update({"at": 0, "rows": []})
        S._REFRESH["on"] = True                      # refresh "in flight": no background sessions() is started
        S.sessions_snapshot_wait = lambda timeout=8.0, max_age=60: waits.append(timeout)
        wk._ALLOW[:] = [0, {}]
        tv._allowed_cwds = wk._allowed_cwds
        self.assertEqual(tv.known_projects(), [self.proj])
        self.assertEqual(tv.known_projects(), [self.proj])
        self.assertTrue(waits)
        self.assertEqual([w for w in waits if w > 0], [])

    def test_kinds_scopes(self):
        by = self._by()
        self.assertEqual(set(by), {
            ("skill", "user", "ship"), ("skill", "user", "shipp"), ("skill", "user", "quiet"),
            ("skill", "project", "ship"), ("skill", "plugin", "pl:lint"),
            ("agent", "user", "reviewer"), ("agent", "user", "parked"), ("cmd", "user", "git:push"),
            ("mcp", "user", "docs"), ("mcp", "project", "loc"), ("mcp", "project", "gh"), ("mcp", "project", "ok"),
            ("mcp", "plugin", "pw"), ("hook", "user", "Stop")})
        self.assertFalse(by[("skill", "user", "quiet")]["on"])
        self.assertFalse(by[("agent", "user", "parked")]["on"])
        self.assertFalse(by[("mcp", "project", "gh")]["on"])
        self.assertTrue(by[("mcp", "project", "ok")]["on"])
        r = by[("skill", "project", "ship")]
        self.assertEqual((r["bytes"], r["tok"], r["proj"]), (70, 20, tv._abbrev(self.proj)))   # Windows temp is under ~
        self.assertEqual((by[("skill", "user", "ship")]["uses"], by[("skill", "user", "ship")]["last"]), (4, 100))

    def test_flags(self):
        by = self._by()
        self.assertIn("dup", by[("skill", "user", "ship")]["flags"])
        self.assertIn("near", by[("skill", "user", "shipp")]["flags"])
        self.assertIn("unused", by[("skill", "user", "shipp")]["flags"])
        self.assertNotIn("unused", by[("skill", "user", "ship")]["flags"])
        self.assertNotIn("unused", by[("skill", "user", "quiet")]["flags"])   # off items are not «unused»
        self.assertEqual(by[("hook", "user", "Stop")]["flags"], [])

    def test_flags_near_matches_ratio_in_sorted_order(self):
        """The pre-filtered «near» pass equals ratio(a, b) over sorted names, a first (ratio() is not symmetric)."""
        import difflib
        import random
        rnd = random.Random(7)
        names = ["aa-ca-c-caa", "aac-ca-ac-aa",      # ratio(sorted) 0.87 near, reversed 0.61
                 "ccaba-abcc", "ccba-babacc"]        # ratio(sorted) 0.67 not near, reversed 0.86
        names += ["".join(rnd.choice("abc-") for _ in range(rnd.randint(4, 12))) for _ in range(60)]
        names = sorted(set(names))
        rows = [{"kind": "skill", "name": n, "on": True, "uses": 1, "scope": "user", "proj": ""} for n in names]
        calls, real = [], difflib.SequenceMatcher.ratio
        difflib.SequenceMatcher.ratio = lambda s: calls.append(1) or real(s)
        try:
            tv._flags(rows)
        finally:
            difflib.SequenceMatcher.ratio = real
        pairs = len(names) * (len(names) - 1) // 2
        self.assertLess(len(calls), pairs // 4)      # upper bounds skip most full ratio() runs (once per pair before)
        want = set()
        for i, a in enumerate(names):
            for b in names[i + 1:]:
                if difflib.SequenceMatcher(None, a.lower(), b.lower()).ratio() >= tv.NEAR_RATIO:
                    want.update((a, b))
        got = set(r["name"] for r in rows if "near" in r["flags"])
        self.assertEqual(got, want)
        self.assertTrue({"aa-ca-c-caa", "aac-ca-ac-aa"} <= got)
        self.assertFalse({"ccaba-abcc", "ccba-babacc"} & got)

    def test_user_agent_shadowed_by_project(self):
        w = self._w
        w(os.path.join(self.proj, ".claude", "agents", "r.md"), "---\nname: reviewer\n---\n")   # same frontmatter name, other file name
        w(os.path.join(self.proj, ".claude", "agents", "solo.md"), "---\nname: solo\n---\n")
        w(os.path.join(self.proj, ".claude", "chouette-off", "agents", "parked.md"), "x")    # off project agent shadows nothing
        by = self._by()
        u = by[("agent", "user", "reviewer")]
        self.assertIn("shadow", u["flags"])
        self.assertEqual(u["shadowBy"], [tv._abbrev(self.proj)])
        self.assertNotIn("shadow", by[("agent", "project", "reviewer")]["flags"])   # the project row is the one used
        self.assertNotIn("shadow", by[("agent", "project", "solo")]["flags"])
        self.assertNotIn("shadow", by[("agent", "user", "parked")]["flags"])        # user row off, and the project one off too
        self.assertNotIn("shadow", by[("skill", "user", "ship")]["flags"])          # skills: personal wins, not marked

    def test_plugin_read_only(self):
        by = self._by()
        self.assertTrue(by[("skill", "plugin", "pl:lint")]["ro"])
        self.assertTrue(by[("mcp", "plugin", "pw")]["ro"])
        self.assertFalse(by[("skill", "user", "ship")]["ro"])

    def test_disabled_plugin_hooks_off(self):
        plug = os.path.join(self.home, "plugins", "cache", "mk", "pl", "1.0")
        self._w(os.path.join(plug, "hooks", "hooks.json"),
                json.dumps({"hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": []}]}}))
        self.assertTrue(self._by()[("hook", "plugin", "PreToolUse Bash")]["on"])
        self._w(os.path.join(self.home, "settings.json"), json.dumps({"enabledPlugins": {"pl@mk": False}}))
        by = self._by()
        self.assertFalse(by[("hook", "plugin", "PreToolUse Bash")]["on"])
        self.assertFalse(by[("mcp", "plugin", "pw")]["on"])

    def test_plugins_three_tuple_kept_and_plug_id(self):
        # R1: mcp_conn unpacks _plugins as (label, dir, on); the toggle id travels as plugId / plugin_sums id
        us = {"enabledPlugins": {"pl@mk": False}}
        plug = os.path.join(self.home, "plugins", "cache", "mk", "pl", "1.0")
        self.assertEqual(tv._plugins(us), [("pl", plug, False)])
        self.assertEqual(tv._plugin_list({}), [("pl@mk", "pl", plug, True)])
        self.assertEqual(tv.installed_ids(), {"pl@mk"})
        self.assertTrue(tv.plugin_on({}, "x@y"))
        self.assertFalse(tv.plugin_on({"x@y": False}, "x@y"))
        rows = tv.scan_items(30)
        self.assertEqual({r["plugId"] for r in rows if r["scope"] == "plugin"}, {"pl@mk"})
        self.assertEqual({r["plugId"] for r in rows if r["scope"] != "plugin"}, {""})
        sums = tv.plugin_sums(rows)
        self.assertEqual([(s["name"], s["id"], s["on"]) for s in sums], [("pl", "pl@mk", True)])

    def test_plugin_without_items_is_listed(self):
        # an LSP-only plugin has no skill/agent/command/MCP/hook file; without a row it could never be turned on again
        lsp = os.path.join(self.home, "plugins", "cache", "mk", "lsp", "1.0")
        self._w(os.path.join(lsp, "README.md"), "x")
        rp = os.path.join(self.home, "plugins", "installed_plugins.json")
        with open(rp, encoding="utf-8") as f:
            reg = json.load(f)
        reg["plugins"]["lsp@mk"] = [{"scope": "user", "installPath": lsp}]
        self._w(rp, json.dumps(reg))
        self._w(os.path.join(self.home, "settings.json"), json.dumps({"enabledPlugins": {"lsp@mk": False}}))
        rows = tv.scan_items(30)
        sums = tv.plugin_sums(rows, tv.plugin_states())
        self.assertEqual([(s["id"], s["on"], s["n"] > 0) for s in sums], [("lsp@mk", False, False), ("pl@mk", True, True)])
        self.assertEqual(sums[0], {"name": "lsp", "id": "lsp@mk", "on": False, "n": 0, "load": None, "uses": 0})
        self.assertEqual(len(tv.plugin_sums(rows)), 1)   # without the installed list: only plugins with items

    def test_plugin_agent_templates_and_cmd_skill_fold(self):
        plug = os.path.join(self.home, "plugins", "cache", "mk", "pl", "1.0")
        self._w(os.path.join(plug, "agents", "real.md"), "---\nname: real\n---\n")
        self._w(os.path.join(plug, "agents", "templates", "base.md"), "# template")
        self._w(os.path.join(plug, "commands", "lint.md"), "x")
        self._w(os.path.join(plug, "commands", "solo.md"), "x")
        self._w(os.path.join(self.home, "commands", "ship.md"), "x")   # user scope pair stays two rows
        tv.tool_uses = lambda days: {"skill:pl:lint": {"n": 2, "last": 10}, "cmd:pl:lint": {"n": 3, "last": 40},
                                     "skill:ship": {"n": 1, "last": 5}, "cmd:ship": {"n": 7, "last": 6}}
        rows = tv.scan_items(30)
        plugin = [(r["kind"], r["name"]) for r in rows if r["scope"] == "plugin" and r["kind"] in ("skill", "agent", "cmd")]
        self.assertEqual(sorted(plugin), [("agent", "pl:real"), ("cmd", "pl:solo"), ("skill", "pl:lint")])
        by = self._by()
        self.assertEqual((by[("skill", "plugin", "pl:lint")]["uses"], by[("skill", "plugin", "pl:lint")]["last"]), (5, 40))
        self.assertEqual(by[("skill", "user", "ship")]["uses"], 1)
        self.assertEqual(by[("cmd", "user", "ship")]["uses"], 7)

    def test_B11_skill_and_command_calls_mirror_once(self):
        self._w(os.path.join(self.home, "commands", "push.md"), "x")     # command only: called through the Skill tool
        self._w(os.path.join(self.home, "commands", "ship.md"), "x")     # both kinds listed: each keeps its own calls
        tv.tool_uses = lambda days: {"skill:push": {"n": 10, "last": 90}, "cmd:push": {"n": 2, "last": 70},
                                     "skill:ship": {"n": 4, "last": 100}}
        by = self._by()
        self.assertEqual((by[("cmd", "user", "push")]["uses"], by[("cmd", "user", "push")]["last"]), (12, 90))
        self.assertNotIn("unused", by[("cmd", "user", "push")]["flags"])
        self.assertEqual((by[("skill", "user", "ship")]["uses"], by[("cmd", "user", "ship")]["uses"]), (4, 0))
        self.assertEqual(tv._mirror(["skill:a", "mcp:b"]), ["skill:a", "mcp:b", "cmd:a"])

    def test_B11_slash_call_counts_on_a_skill_only_row(self):
        tv.tool_uses = lambda days: {"cmd:ship": {"n": 3, "last": 8}}
        self.assertEqual(self._by()[("skill", "user", "ship")]["uses"], 3)

    def test_masked_everywhere(self):
        blob = json.dumps(tv.scan_items(30), ensure_ascii=False)
        self.assertNotIn(SECRET, blob)
        self.assertNotIn(HOOKSECRET, blob)
        for r in tv.scan_items(30):
            code, d = tv.tool_file(r["id"])
            self.assertEqual(code, 200)
            self.assertNotIn(SECRET, d["text"])
            self.assertNotIn("abcdef0123456789abcdef", d["text"])
        gh = self._by()[("mcp", "project", "gh")]
        d = json.loads(tv.tool_file(gh["id"])[1]["text"])
        self.assertEqual(d, {"command": "gh", "env": {"GH_TOKEN": "••••"}})
        self.assertEqual(tv.mask_mcp({"headers": {"A": "b"}, "args": ["a"]}), {"headers": {"A": "••••"}, "args": ["a"]})

    def test_mcp_args_url_masked(self):
        m = tv.mask_mcp({"args": ["-y", "srv", "--api-key", SECRET, "--token=" + SECRET, "--port", "80"],
                         "url": "https://h/x?token=%s&v=1" % SECRET})
        self.assertNotIn(SECRET, json.dumps(m, ensure_ascii=False))
        self.assertEqual(m["args"][:4] + m["args"][5:], ["-y", "srv", "--api-key", "••••", "--port", "80"])
        self.assertTrue(m["url"].startswith("https://h/x?token=") and m["url"].endswith("&v=1"))

    def test_mcp_dsn_password_masked(self):
        # A connection string in args carries no keyword hint; the userinfo password must still go.
        pw = "FakePw0rdNotReal123"
        m = tv.mask_mcp({"command": "srv postgresql://u:%s@db.example:5432/x" % pw,
                         "args": ["-y", "@x/server-postgres", "postgresql://postgres:%s@h.example:31506/railway" % pw],
                         "url": "https://bot:%s@api.example/v1" % pw})
        blob = json.dumps(m, ensure_ascii=False)
        self.assertNotIn(pw, blob)
        self.assertEqual(m["args"][2], "postgresql://postgres:•••@h.example:31506/railway")
        self.assertIn("db.example:5432/x", m["command"])
        self.assertEqual(m["args"][:2], ["-y", "@x/server-postgres"])

    def test_mcp_nested_secrets_masked(self):
        m = tv.mask_mcp({"type": "http", "url": "https://h/x", "headersHelper": "/bin/echo X-Api-Key: HELPERSECRET888",
                         "oauth": {"clientId": "cid", "clientSecret": "OAUTHSECRET999"},
                         "extra": [{"Password": "PWSECRET777", "name": "n"}]})
        blob = json.dumps(m, ensure_ascii=False)
        for s in ("HELPERSECRET888", "OAUTHSECRET999", "PWSECRET777"):
            self.assertNotIn(s, blob)
        self.assertEqual((m["type"], m["url"], m["extra"][0]["name"]), ("http", "https://h/x", "n"))

    def test_file_symlink_out_refused(self):
        out = os.path.join(self.tmp, "outside.md")
        tr = os.path.join(self.home, "projects", "x", "abc.jsonl")
        self._w(out, "OUTSIDE-BODY")
        self._w(tr, '{"message": "TRANSCRIPT-BODY"}')
        os.makedirs(os.path.join(self.home, "skills", "lnk"))
        os.symlink(out, os.path.join(self.home, "skills", "lnk", "SKILL.md"))
        os.symlink(tr, os.path.join(self.home, "agents", "tr.md"))
        by = self._by()
        for key in (("skill", "user", "lnk"), ("agent", "user", "tr")):
            code, d = tv.tool_file(by[key]["id"])
            self.assertEqual(code, 404, key)
            self.assertNotIn("BODY", json.dumps(d))

    def test_file_payload(self):
        r = self._by()[("skill", "project", "ship")]
        code, d = tv.tool_file(r["id"])
        self.assertEqual((code, d["text"], d["kind"]), (200, "p" * 70, "skill"))
        self.assertEqual(d["sha"], r["sha"])
        self.assertEqual(len(d["sha"]), 64)
        self.assertEqual(tv.tool_file("skill:000000000000")[0], 404)
        self.assertEqual(tv.tool_file("../etc/passwd")[0], 404)

    def test_list_sha_reuses_hash_until_stat_changes(self):
        # Rows must not re-read every config file per GET /api/tools; a changed file must still re-hash.
        f = os.path.join(self.home, "skills", "ship", "SKILL.md")
        tv._SHA_MEMO.clear()
        calls = []
        real = tv._sha
        tv._sha = lambda p: (calls.append(p), real(p))[1]
        try:
            first = self._by()[("skill", "user", "ship")]["sha"]
            n = len(calls)
            self.assertGreater(n, 0)
            self.assertEqual(self._by()[("skill", "user", "ship")]["sha"], first)
            self.assertEqual(len(calls), n)                       # second scan: no file re-hashed
            self._w(f, "---\nname: ship\n---\nchanged body")
            st = os.stat(f)
            os.utime(f, ns=(st.st_atime_ns, st.st_mtime_ns + 10 ** 9))
            again = self._by()[("skill", "user", "ship")]["sha"]
            self.assertNotEqual(again, first)
            self.assertEqual(again, real(f))
        finally:
            tv._sha = real
            tv._SHA_MEMO.clear()

    @unittest.skipIf(os.name == "nt", "device links need a POSIX OS")
    def test_special_and_over_cap_files_keep_their_row(self):
        # A repo agent linked to a device or a huge file: listed like an unreadable file, never read.
        d = os.path.join(self.proj, ".claude", "agents")
        self._w(os.path.join(self.tmp, "mine.md"), "---\nname: linked\n---\n")
        os.makedirs(d)
        os.symlink(os.devnull, os.path.join(d, "dev.md"))
        os.symlink(os.path.join(self.tmp, "mine.md"), os.path.join(d, "ln.md"))
        with open(os.path.join(d, "huge.md"), "wb") as f:          # sparse
            f.truncate(cx.CFG_READ_MAX + 1)
        opened, real = [], os.open
        with mock.patch.object(cx.os, "open", lambda p, *a, **k: (opened.append(p), real(p, *a, **k))[1]):
            by = self._by()
            code = tv.tool_file(by[("agent", "project", "dev")]["id"])[0]
            huge = tv.tool_file(by[("agent", "project", "huge")]["id"])[0]
        self.assertEqual([by[("agent", "project", n)]["sha"] for n in ("dev", "huge")], ["", ""])
        self.assertEqual(len(by[("agent", "project", "linked")]["sha"]), 64)
        self.assertNotIn(os.path.join(d, "dev.md"), opened)
        self.assertIn(os.path.join(d, "ln.md"), opened)
        self.assertEqual((code, huge), (404, 413))

    def test_stable_ids_and_lookup(self):
        a = [r["id"] for r in tv.scan_items(30)]
        self.assertEqual(a, [r["id"] for r in tv.scan_items(30)])
        self.assertEqual(len(a), len(set(a)))
        gh = self._by()[("mcp", "project", "gh")]
        it = tv.item_by_id(gh["id"])
        self.assertEqual((it["file"], it["key"], it["proj"]), (os.path.join(self.proj, ".mcp.json"), ["mcpServers", "gh"], self.proj))
        loc = tv.item_by_id(self._by()[("mcp", "project", "loc")]["id"])
        self.assertEqual(loc["key"], ["projects", self.proj, "mcpServers", "loc"])
        self.assertIsNone(tv.item_by_id("nope"))

    def test_mcp_uses_under_sanitized_and_plugin_keys(self):
        # tool names carry `claude.ai Demo` as `claude_ai_Demo`; a plain name must not be summed twice
        self._w(self.cj, json.dumps({"mcpServers": {"docs": {}, "claude.ai Demo": {}, "a.b": {}}}))
        tv.tool_uses = lambda days: {"mcp:docs": {"n": 2, "last": 50}, "mcp:claude_ai_Demo": {"n": 3, "last": 70},
                                     "mcp:a_b": {"n": 1, "last": 10}, "mcp:plugin_pl_pw": {"n": 5, "last": 90}}
        by = self._by()
        self.assertEqual((by[("mcp", "user", "claude.ai Demo")]["uses"], by[("mcp", "user", "claude.ai Demo")]["last"]), (3, 70))
        self.assertEqual(by[("mcp", "user", "a.b")]["uses"], 1)
        self.assertEqual(by[("mcp", "user", "docs")]["uses"], 2)
        self.assertEqual(by[("mcp", "plugin", "pw")]["uses"], 5)
        self.assertNotIn("unused", by[("mcp", "user", "claude.ai Demo")].get("flags", []))

    def test_mcp_keys_forms(self):
        self.assertEqual(tv.mcp_keys("docs", ""), ["mcp:docs"])
        self.assertEqual(tv.mcp_keys("claude.ai Demo", ""), ["mcp:claude.ai Demo", "mcp:claude_ai_Demo"])
        self.assertEqual(tv.mcp_keys("a.b", "pl"), ["mcp:a.b", "mcp:plugin_pl_a.b", "mcp:a_b"])
        self.assertEqual(tv.mcp_keys("pw", "pl"), ["mcp:pw", "mcp:plugin_pl_pw"])
        self.assertEqual(tv.mcp_keys("docs"), ["mcp:docs"])

    def test_demo_tools(self):
        demo = chouette("demo")
        w = demo.World(page_build="x")
        code, d = demo.respond(w, "/api/tools", _U(""))
        self.assertEqual((code, d["ok"]), (200, True))
        mcp = [r for r in d["items"] if r["kind"] == "mcp"][0]
        code, f = demo.respond(w, "/api/tools/file", _U("id=" + mcp["id"]))
        self.assertIn("••••", f["text"])


class _U(object):
    def __init__(self, q):
        self.query = q


if __name__ == "__main__":
    unittest.main()
