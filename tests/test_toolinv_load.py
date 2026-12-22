"""«Tools» Load column (chouette/toolinv_load.py, re-exported by toolinv): R1 frontmatter-only Load, R2 hook Load from hook_load + loadPart,
R4 plugin_sums / load_total. Temp dirs only; toolinv's tool_uses/hook_load/scanning are patched (no live index, no clock)."""
import json
import os
import shutil
import tempfile
import unittest

from tests._load import load, chouette
from tests.test_toolidx import NOW, _iso

load()
cx = chouette("ctxsrc")
tv = chouette("toolinv")
ti = chouette("toolidx")
MARK = "LOAD-MARKER-91c2"


class ToolLoadTest(unittest.TestCase):
    def setUp(self):
        t = self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="chouette-tvl-"))
        self.home = os.path.join(t, "home", ".claude")
        self.cj = os.path.join(t, "home", ".claude.json")
        w = self._w
        # R1: 10 KB body, 100 B description
        w(os.path.join(self.home, "skills", "big", "SKILL.md"),
          "---\nname: big\ndescription: " + "d" * 100 + "\n---\n" + "b" * 10240)
        w(os.path.join(self.home, "commands", "bare.md"), "just a body " * 50)
        w(os.path.join(self.home, "settings.json"), json.dumps({
            "hooks": {"SessionStart": [{"hooks": [{"type": "command", "command": "a"}]},
                                       {"matcher": "startup", "hooks": [{"type": "command", "command": "b"}]}],
                      "PreToolUse": [{"matcher": "Edit|Write", "hooks": [{"type": "command", "command": "c"}]},
                                     {"matcher": "(", "hooks": [{"type": "command", "command": "d"}]}]},
            "enabledPlugins": {"on@mk": True, "off@mk": False}}))
        w(self.cj, json.dumps({"mcpServers": {"docs": {"command": "npx"}}}))
        regs = {}
        for name in ("on", "off"):
            d = os.path.join(self.home, "plugins", "cache", "mk", name, "1.0")
            w(os.path.join(d, "skills", "s", "SKILL.md"), "---\nname: s\ndescription: " + "x" * 35 + "\n---\nbody")
            w(os.path.join(d, "hooks", "hooks.json"), json.dumps({"hooks": {"Stop": [{"hooks": [{"command": "z"}]}]}}))
            regs[name + "@mk"] = [{"installPath": d}]
        w(os.path.join(self.home, "plugins", "installed_plugins.json"), json.dumps({"plugins": regs}))
        self.saved = (cx.CLAUDE_DIR, cx.CLAUDE_JSON, tv._allowed_cwds, tv.tool_uses, tv.hook_load, tv.scanning)
        cx.CLAUDE_DIR, cx.CLAUDE_JSON = self.home, self.cj
        tv._allowed_cwds = lambda **k: {}
        tv.tool_uses = lambda days: {"skill:on:s": {"n": 3, "last": 1}, "skill:off:s": {"n": 1, "last": 1}}
        tv.hook_load = lambda days: {"hookctx:SessionStart:startup": {"n": 2, "bytes": 700},
                                     "hookctx:SessionStart:resume": {"n": 2, "bytes": 0},
                                     "hookctx:PreToolUse:Edit": {"n": 1, "bytes": 35},
                                     "hookctx:Stop": {"n": 1, "bytes": 70}}
        tv.scanning = lambda days=None: False
        tv._LOAD_MEMO.clear()

    def tearDown(self):
        (cx.CLAUDE_DIR, cx.CLAUDE_JSON, tv._allowed_cwds, tv.tool_uses, tv.hook_load, tv.scanning) = self.saved
        shutil.rmtree(self.tmp, ignore_errors=True)

    @staticmethod
    def _w(p, text):
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8") as f:
            f.write(text)

    def _by(self):
        return {(r["kind"], r["scope"], r["name"]): r for r in tv.scan_items(30)}

    def test_R1_frontmatter_only(self):
        r = self._by()[("skill", "user", "big")]
        self.assertLess(r["load"], 50)
        self.assertEqual(r["loadB"], len("big") + 100)
        self.assertGreater(r["tok"], 2900)            # file size stays in bytes/tok

    def test_R1_command_without_description_is_name_only(self):
        r = self._by()[("cmd", "user", "bare")]
        self.assertEqual((r["loadB"], r["load"]), (len("bare"), cx._tok(len("bare"))))

    def test_R2_hook_load_is_average_and_shared(self):
        by = self._by()
        a, b = by[("hook", "user", "SessionStart")], by[("hook", "user", "SessionStart startup")]
        self.assertEqual(a["loadB"], 175)             # no matcher: startup + resume = 700 bytes / 4 runs
        self.assertEqual(b["loadB"], 350)             # startup only: 700 / 2
        # display stays the per-run average; loadPart splits the startup key between both claimants (350 / 2 bytes each)
        self.assertEqual((a["loadPart"], b["loadPart"]), (50.0, 50.0))
        self.assertNotIn("share", a)
        self.assertEqual(by[("hook", "user", "PreToolUse Edit|Write")]["loadB"], 35)
        self.assertEqual(by[("hook", "user", "PreToolUse (")]["loadB"], 0)   # does not compile: fits no known record
        self.assertIsNone(by[("mcp", "user", "docs")]["load"])

    def test_hook_keys_use_the_shared_matcher_rule(self):
        hl = {"hookctx:PreToolUse:Edit": {}, "hookctx:PreToolUse:NotebookEdit": {}, "hookctx:PreToolUse:Write": {}}
        names = lambda m: sorted(k.rpartition(":")[2] for k in tv.hook_keys("PreToolUse", m, hl))
        self.assertEqual(names("Edit, Write"), ["Edit", "Write"])
        self.assertEqual(names("Edit.*"), ["Edit", "NotebookEdit"])
        self.assertEqual(names("("), [])

    def test_R2_two_on_rows_one_event_share(self):
        settings = os.path.join(self.home, "settings.json")
        self._w(settings, json.dumps({"hooks": {"Stop": [{"hooks": [{"command": "a"}]}, {"hooks": [{"command": "b"}]}]}}))
        os.remove(os.path.join(self.home, "plugins", "installed_plugins.json"))   # user rows only
        rows = [r for r in tv.scan_items(30) if r["kind"] == "hook" and r["scope"] == "user"]
        self.assertEqual([(r["loadB"], r["loadPart"]) for r in rows], [(70, 10.0), (70, 10.0)])
        self.assertEqual(tv.load_total(rows), cx._tok(70))   # one injection counted once

    def test_R4_overlapping_keys_counted_once(self):
        # no-matcher SessionStart claims {startup, resume}, the `startup` row claims {startup}: different key sets, one record
        rows = [r for r in tv.scan_items(30) if r["kind"] == "hook" and r["scope"] == "user"]
        key_avg = 700 / 2 + 0 / 2 + 35 / 1                   # each key's average per run, once
        self.assertEqual(tv.load_total(rows), int(round(key_avg / cx.CTX_BYTES_PER_TOK)))
        self.assertEqual(tv.load_total(rows), 110)

    def test_R2_scanning_is_unknown_not_zero(self):
        tv.scanning = lambda days=None: True
        by = self._by()
        self.assertIsNone(by[("hook", "user", "SessionStart")]["load"])
        self.assertIsNone(by[("hook", "user", "SessionStart")]["loadPart"])
        self.assertIsNotNone(by[("skill", "user", "big")]["load"])
        tv.scanning, tv.hook_load = (lambda days=None: False), (lambda days: 1 / 0)
        self.assertIsNone(self._by()[("hook", "user", "SessionStart")]["load"])

    def test_R4_plugin_sums_and_total(self):
        rows = tv.scan_items(30)
        sums = {p["name"]: p for p in tv.plugin_sums(rows)}
        sk = cx._tok(len("s") + 35)
        hk = cx._tok(70)
        self.assertEqual(sums["on"], {"name": "on", "id": "on@mk", "on": True, "n": 2, "load": sk + hk, "uses": 3})
        # the off plugin's Stop hook shares the record with the on one: on rows count 1, plus itself
        self.assertEqual(sums["off"]["on"], False)
        self.assertEqual((sums["off"]["n"], sums["off"]["uses"]), (2, 1))
        self.assertEqual(sums["off"]["load"], int(round(sk + hk / 2)))
        on_total = tv.load_total([r for r in rows if r["plug"] != "off"])
        self.assertEqual(tv.load_total(rows), on_total)    # the off plugin is excluded
        self.assertLess(tv.load_total(rows), tv._load_sum(rows))
        self.assertIsNone(tv.load_total([r for r in rows if r["kind"] == "mcp"]))

    def test_R2_end_to_end_marker_never_leaves(self):
        proj = os.path.join(self.tmp, "projects")
        p = os.path.join(proj, "-repo", "s.jsonl")
        os.makedirs(os.path.dirname(p))
        rec = {"type": "attachment", "uuid": "u-1", "timestamp": _iso(NOW - 3600),
               "attachment": {"type": "hook_additional_context", "hookName": "SessionStart:startup",
                              "hookEvent": "SessionStart", "toolUseID": "t1", "content": ["ctx " + MARK]}}
        with open(p, "w", encoding="utf-8") as f:
            f.write(json.dumps(rec) + "\n")
        os.utime(p, (NOW - 60, NOW - 60))
        saved = (ti.CLAUDE_PROJECTS, ti._TI_ROOT, ti.TI_CACHE, ti.TI_BG)
        ti.CLAUDE_PROJECTS = ti._TI_ROOT = proj
        ti.TI_CACHE, ti.TI_BG = os.path.join(self.tmp, "cache.json"), False
        ti.reset()
        rg = chouette("routes_get")
        rsaved = (rg.scan_items, rg.tools_scanning)
        tv.tool_uses = lambda days: ti.tool_uses(days, now=NOW)
        tv.hook_load = lambda days: ti.hook_load(days, now=NOW)
        tv.scanning = ti.scanning
        rg.scan_items, rg.tools_scanning = tv.scan_items, (lambda days=None: False)
        got = {}
        h = rg._GetRoutes()
        h._raw_json = lambda code, out: got.update(code=code, out=out)
        try:
            rows = tv.scan_items(30)
            h._g_tools(_U("days=30"))
        finally:
            (ti.CLAUDE_PROJECTS, ti._TI_ROOT, ti.TI_CACHE, ti.TI_BG) = saved
            rg.scan_items, rg.tools_scanning = rsaved
            ti.reset()
        r = next(x for x in rows if x["name"] == "SessionStart startup")
        self.assertEqual(r["loadB"], len(("ctx " + MARK).encode("utf-8")))
        self.assertNotIn(MARK, json.dumps(rows, ensure_ascii=False))
        self.assertEqual(got["code"], 200)
        self.assertNotIn(MARK, json.dumps(got["out"], ensure_ascii=False))
        self.assertIn("plugins", got["out"])
        self.assertIsInstance(got["out"]["loadTotal"], int)

    def test_demo_tools_plugin_block(self):
        code, d = chouette("demo_tools")._demo_tools(1e9, "/api/tools", "")
        self.assertEqual(code, 200)
        self.assertEqual([p["name"] for p in d["plugins"]], ["browser"])
        self.assertTrue(d["plugins"][0]["on"])
        self.assertTrue(all(r["load"] is None for r in d["items"] if r["kind"] == "mcp" or r.get("plat")))
        self.assertIsInstance(d["loadTotal"], int)

    def test_reexport_identity(self):
        # toolinv_load owns the Load helpers; toolinv re-exports the same objects (memo too, so a clear() reaches both)
        tl = chouette("toolinv_load")
        for n in ("load_total", "plugin_sums", "_load_sum", "_parts", "md_load_bytes", "hook_keys", "agent_name",
                  "agent_desc", "_front", "_LOAD_MEMO", "AGENT_DESC_MAX", "_SHA_MAX"):
            self.assertIs(getattr(tv, n), getattr(tl, n), n)


class _U(object):
    def __init__(self, q):
        self.query = q


if __name__ == "__main__":
    unittest.main()
