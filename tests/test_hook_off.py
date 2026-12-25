"""Hooks that settings keep from running (chouette/hook_managed.py `off_rule`) in Harness, Tools, Session tools and Diagnostics.

`allowManagedHooksOnly` and `disableAllHooks` from managed and own settings. The fixtures are those of the managed-hook list, the
diagnostics and the other-CLI tests: temp dirs only (SYS_DIR included), fixed telemetry days, no live file, clock or network.
"""
import json
import os
import shutil
import unittest
from unittest import mock

from tests import _load
from tests import test_hook_diag as TD
from tests import test_hook_managed_list as TM
from tests import test_toolinv_ext as TE

HM, H, HV, TV, TX, MC = TM.HM, TM.H, TM.HV, TM.TV, TM.TX, TM.MC
HC = _load.chouette("hook_connect")
HR = _load.chouette("hook_remove")
HP = _load.chouette("harness_plat")
_cmd, _grp, LEAK = TM._cmd, TM._grp, TM.LEAK
MO, AO, AM = "managed-only", "all-off", "all-off-managed"
FORCED, PLAIN = "guard@org", "extra@mk"
TWIN = _cmd("python3 /u/guard.py", timeout=90)
_NO = object()


class HookOffTest(unittest.TestCase):
    _w = TM.ManagedListTest._w
    _kinds = TM.ManagedListTest._kinds
    _all = TM.ManagedListTest._all
    _fire = TM.ManagedListTest._fire

    def setUp(self):
        TM.ManagedListTest.setUp(self)
        self.user = {"PreToolUse": [_grp("Bash", TWIN)], "Stop": [_grp("", _cmd("python3 /u/stop.py"))]}
        self._own("claude/settings.json", self.user)
        self._own("claude/settings.local.json", {"UserLocal": [_grp("", _cmd("x.sh"))]})
        self._own("proj/.claude/settings.json", {"PreToolUse": [_grp("Edit", _cmd("p.sh"))]})
        self._own("proj/.claude/settings.local.json", {"ProjLocal": [_grp("", _cmd("pl.sh"))]})
        for d, hooks in (("guard", {"PreToolUse": [_grp("Bash", TWIN)]}), ("extra", {"PlugOnly": [_grp("", _cmd("e.sh"))]})):
            self._w("plug/%s/hooks/hooks.json" % d, {"hooks": hooks})
        self._w("claude/plugins/installed_plugins.json", {"plugins": {
            pid: [{"installPath": os.path.join(self.tmp, "plug", d)}] for pid, d in ((FORCED, "guard"), (PLAIN, "extra"))}})

    def _own(self, rel, hooks, off=_NO):
        self._w(rel, dict({"hooks": hooks}, **({} if off is _NO else {"disableAllHooks": off})))

    def _org(self, rel="claude/remote-settings.json", **keys):
        self._w(rel, dict({"hooks": {"Stop": [_grp("", TM.ORG)]}}, **keys))

    def _offs(self):
        """({harness (src, event): off}, {tools (scope, name): (on, off)}, {node: (off, [file off])}); a missing key reads None."""
        body, tools, kinds = self._all()
        return ({(h["plug"] or h["src"], e["ev"]): h.get("off") for e in body["events"] for h in e["hooks"]},
                {(r["plug"] or r["scope"], r["name"]): (r["on"], r.get("off")) for r in tools if r["kind"] == "hook"},
                {x["name"]: (x.get("off"), [f.get("off") for f in x["files"]]) for x in kinds["hook"]["items"]})

    def _reasons(self, proj=None):
        r = HM.off_rule(self.cd)
        return tuple(r(*a, proj=self.proj if proj is None else proj) for a in (("user",), ("project",), ("plugin", PLAIN), ("plugin", FORCED), ("managed",)))

    def test_managed_only(self):
        """[R1] every hook of the person is «managed-only» on all three screens; managed hooks and a force-enabled plugin's stay on."""
        self._org(allowManagedHooksOnly=True, enabledPlugins={FORCED: True, PLAIN: "true"})
        har, tools, nodes = self._offs()
        self.assertEqual(har, {("user", "PreToolUse"): MO, ("user", "Stop"): MO, ("user-local", "UserLocal"): MO, ("project", "PreToolUse"): MO,
                               ("project-local", "ProjLocal"): MO, ("extra", "PlugOnly"): MO, ("guard", "PreToolUse"): None, ("managed", "Stop"): None})
        on, off = (True, None), (False, MO)
        self.assertEqual(tools, {("user", "PreToolUse Bash"): off, ("user", "Stop"): off, ("user", "UserLocal"): off, ("project", "PreToolUse Edit"): off,
                                 ("project", "ProjLocal"): off, ("extra", "PlugOnly"): off, ("guard", "PreToolUse Bash"): on, ("managed", "Stop"): on})
        self.assertEqual(nodes, {"PreToolUse": (None, [MO, MO, None]), "Stop": (None, [MO, None]), "UserLocal": (MO, [MO]),
                                 "ProjLocal": (MO, [MO]), "PlugOnly": (MO, [MO])})
        self._org()
        self._w("claude/settings.json", {"hooks": self.user, "allowManagedHooksOnly": True, "enabledPlugins": {FORCED: True}})
        self.assertEqual(self._reasons(), ("",) * 5)                         # the key counts in managed settings only

    def test_node_counts_every_entry(self):
        """[R1] a node is off only when every configured entry is, the ones past the listed cap included."""
        self._org(allowManagedHooksOnly=True, enabledPlugins={FORCED: True})
        self._own("claude/settings.json", {"PreToolUse": [_grp("T%d" % i, _cmd("x.sh")) for i in range(MC.MC_FILE_MAX + 2)]})
        off, files = self._offs()[2]["PreToolUse"]
        self.assertEqual((off, files), (None, [MO] * MC.MC_FILE_MAX))        # the hook that runs is not among the listed ones

    def test_disabled_plugin_unchanged(self):
        """[R1] a plugin the person disabled keeps its plain off row: settings are not the reason."""
        self._w("claude/settings.json", {"hooks": self.user, "enabledPlugins": {PLAIN: False}})
        self._org(allowManagedHooksOnly=True)
        self.assertEqual(self._offs()[1][("extra", "PlugOnly")], (False, None))
        self.assertFalse({s["id"]: s["on"] for s in TV.plugin_sums(TV.scan_items(30))}[PLAIN])

    def test_disabled_plugin_in_harness(self):
        """A disabled plugin's hooks read off in Harness and get no verdict; the organization's value for a plugin beats the person's."""
        self._w("claude/settings.json", {"hooks": self.user, "enabledPlugins": {PLAIN: False, FORCED: False}})
        self._org(enabledPlugins={FORCED: True})
        har, tools, _n = self._offs()
        self.assertEqual((har[("extra", "PlugOnly")], har[("guard", "PreToolUse")], har[("user", "Stop")]), ("plugin-off", None, None))
        self.assertEqual((tools[("extra", "PlugOnly")], tools[("guard", "PreToolUse Bash")]), ((False, None), (True, None)))
        self.assertFalse([h for e in self._all()[0]["events"] for h in e["hooks"] if h.get("off") and "vd" in h])
        self._org(enabledPlugins={PLAIN: False})
        self._w("claude/settings.json", {"hooks": self.user})
        self.assertEqual((self._offs()[0][("extra", "PlugOnly")], HM.managed_plugins(self.cd)), ("plugin-off", {PLAIN: False}))
        self._w("claude/remote-settings.json", "{broken")
        self.assertEqual((self._offs()[0][("extra", "PlugOnly")], HM.managed_plugins(self.cd)), (None, {}))

    def test_managed_merge(self):
        """[R1] a later `.d` file overrides the base both ways; the account's remote settings win over the system file."""
        base, d1, d2 = "sys/managed-settings.json", "sys/managed-settings.d/10-a.json", "sys/managed-settings.d/20-b.json"
        self._w(base, {"allowManagedHooksOnly": True, "enabledPlugins": {FORCED: True}})
        self.assertEqual(self._reasons(), (MO, MO, MO, "", ""))
        self._w(d1, {"allowManagedHooksOnly": False})
        self.assertEqual(self._reasons(), ("",) * 5)
        self._w(d2, {"allowManagedHooksOnly": True, "enabledPlugins": {PLAIN: True}})   # plugin ids add up
        self.assertEqual(self._reasons(), (MO, MO, "", "", ""))
        self._w("claude/remote-settings.json", {"model": "x"})
        self.assertEqual(self._reasons(), ("",) * 5)
        self._w("claude/remote-settings.json", {})                           # empty = no remote settings
        self.assertEqual(self._reasons(), (MO, MO, "", "", ""))

    def test_all_off_precedence(self):
        """[R2] the first own file holding the key decides, a managed value beats them all, and managed hooks never follow the person's."""
        us, ps, pl = "claude/settings.json", "proj/.claude/settings.json", "proj/.claude/settings.local.json"
        self._own(us, self.user, off=True)
        self._org(enabledPlugins={FORCED: True})
        self.assertEqual(self._reasons(), (AO, AO, AO, "", ""))
        har, tools, _n = self._offs()
        self.assertEqual((har[("user", "Stop")], har[("managed", "Stop")], tools[("project", "ProjLocal")], tools[("managed", "Stop")]),
                         (AO, None, (False, AO), (True, None)))
        self._own(ps, {}, off=False)
        self.assertEqual(self._reasons(), ("",) * 5)
        self.assertEqual(self._reasons("")[0], AO)                           # no project: the user file alone
        self.assertEqual(self._offs()[1][("user", "Stop")], (False, AO))     # Tools has no project for a user row
        self.assertIsNone(self._offs()[0][("user", "Stop")])                 # Harness judges in the page's project
        self._own(pl, {}, off=True)
        self.assertEqual(self._reasons()[:3], (AO, AO, AO))
        self._org(disableAllHooks=False)
        self.assertEqual(self._reasons(), ("",) * 5)
        self._org(disableAllHooks=False, allowManagedHooksOnly=True)
        self.assertEqual(self._reasons(), (MO, MO, MO, MO, ""))

    def test_all_off_managed(self):
        """[R2] set in managed settings it turns off managed hooks and force-enabled plugins as well, whatever the person's files say."""
        self._own("proj/.claude/settings.local.json", {"ProjLocal": [_grp("", _cmd("pl.sh"))]}, off=False)
        self._org(disableAllHooks=True, allowManagedHooksOnly=True, enabledPlugins={FORCED: True})
        self.assertEqual(self._reasons(), (AM,) * 5)
        har, tools, nodes = self._offs()
        self.assertEqual((set(har.values()), set(tools.values()), set(n[0] for n in nodes.values())), ({AM}, {(False, AM)}, {AM}))

    def test_no_verdict_no_flags(self):
        """[R3] an off hook has no verdict, no telemetry, no flag and no place in the totals; its twin that runs is not a duplicate."""
        self._own("claude/settings.json", dict(self.user, PostToolUse=[_grp("Bash", _cmd("slow.sh", timeout=5))]))
        self._fire("PostToolUse", "Bash", 9, 5000)
        p = mock.patch.object(H, "_ymd", lambda t: "2026-09-30")             # fixed window: harness() starts it from the clock
        p.start()
        self.addCleanup(p.stop)

        def whys(b):
            return {h["vd"]["why"] for e in b["events"] for h in e["hooks"] if "vd" in h}
        body, tools, _k = self._all()
        self.assertIn("hook_missing", whys(body))
        self.assertTrue(any("dup" in r["flags"] for r in tools if r["kind"] == "hook"))
        total = lambda x: sum(x["verdict"].values()) + sum(x["common"].values())   # noqa: E731 -- user/plugin rows count in `common`
        n0 = total(body)
        with mock.patch.object(H, "_resolve", lambda *a: ""):
            self.assertLessEqual({"dup", "slow", "slow_block"}, whys(self._all()[0]))
        self._w("claude/remote-settings.json", {"allowManagedHooksOnly": True, "enabledPlugins": {FORCED: True}})
        with mock.patch.object(H, "_resolve", lambda *a: ""):                # else «missing» would hide a dup on the twin
            body, tools, _k = self._all()
        rows = [h for e in body["events"] for h in e["hooks"]]
        off, on = [h for h in rows if "off" in h], [h for h in rows if "off" not in h]
        self.assertEqual((len(off), [h["plug"] for h in on]), (7, ["guard"]))
        self.assertFalse(any("vd" in h for h in off))
        self.assertEqual({(h["cost"], h["nsrc"], h["n"], h["over"]) for h in off}, {(None, "", None, False)})
        self.assertNotEqual((on[0].get("vd") or {}).get("why"), "dup")
        self.assertEqual(total(body), n0 - 7)
        self.assertEqual({tuple(r["flags"]) for r in tools if r["kind"] == "hook"}, {()})

    def test_transcript_runs_stay(self):
        """[R3] runs a transcript recorded before the switch are still shown on an off row."""
        key = "hookc:PreToolUse:Bash#" + H.hook_hash(TWIN["command"])
        self._own("claude/settings.json", self.user, off=True)
        with mock.patch.object(H, "tool_uses", lambda d: {key: {"n": 4, "last": 7}}):
            code, body = H.harness(self.proj, 30)
        row = next(h for e in body["events"] if e["ev"] == "PreToolUse" for h in e["hooks"] if h["scope"] == "user")
        self.assertEqual((code, row["off"], row["n"], row["last"]), (200, AO, 4, 7))

    def test_org_plugin_rows(self):
        """A hook of a plugin the organization turns on carries `org` in Harness (no «How to turn off»); others have no such key."""
        self._org(enabledPlugins={FORCED: True})
        rows = {h["plug"]: h.get("org") for e in H.harness(self.proj, 30)[1]["events"] for h in e["hooks"] if h["plug"]}
        self.assertEqual(rows, {"guard": 1, "extra": None})

    def test_plugin_sums_and_remove(self):
        """[R1] a hooks-only plugin still reads enabled, so no «Enable» is offered; «Remove» still previews and writes."""
        self._org(allowManagedHooksOnly=True)
        self.assertEqual({s["id"]: s["on"] for s in TV.plugin_sums(TV.scan_items(30))}, {FORCED: True, PLAIN: True})
        rows = {(h["src"], e["ev"]): h for e in H.harness(self.proj, 30)[1]["events"] for h in e["hooks"]}
        row = rows[("user", "Stop")]
        self.assertEqual((row["off"], rows[("managed", "Stop")]["rm"]), (MO, ""))
        with mock.patch.object(HC, "TRASH_DIR", os.path.join(self.tmp, "trash")):
            code, pv = HR.remove({"proj": self.proj, "rm": row["rm"], "dry": True})
            self.assertEqual((code, pv["what"]["cmd"]), (200, "stop.py"))
            self.assertEqual(HR.remove({"proj": self.proj, "rm": row["rm"], "dry": False, "base": pv["base"]})[0], 200)
        self.assertNotIn(("user", "Stop"), self._offs()[0])

    def _plain(self):
        out = self._all()
        for r in out[1]:
            r.pop("sha")                                                     # an own file holding the key has other bytes
        return json.dumps(out)

    def test_unknown_is_unchanged(self):
        """[R4] a broken, oversize or folder file, or a value that is not a boolean, gives exactly the output without the key."""
        both = {"allowManagedHooksOnly": True, "disableAllHooks": True}
        want, rels = self._plain(), ("claude/remote-settings.json", "sys/managed-settings.json", "sys/managed-settings.d/20-b.json")
        self.assertNotIn('"off"', want)
        bad = ["{", "[]", json.dumps(both) + " " * HM.HM_DOC_MAX] + [dict.fromkeys(both, v) for v in ("true", 1, None, [True], {})]
        for rel in rels:
            for doc in bad:
                self._w(rel, doc)
                self.assertEqual(self._plain(), want, (rel, str(doc)[:60]))
            os.remove(os.path.join(self.tmp, rel))
        self._w("sys/managed-settings.d/10-a.json", both)
        self.assertIn('"off"', self._plain())
        for rel in rels:                                                     # one unreadable part makes the whole unknown
            self._w(rel, "{")
            self.assertEqual(self._reasons(), ("",) * 5, rel)
            os.remove(os.path.join(self.tmp, rel))
            os.mkdir(os.path.join(self.tmp, rel))
            self.assertEqual(self._plain(), want, rel + " as a folder")
            os.rmdir(os.path.join(self.tmp, rel))
        with mock.patch.object(HM.os, "listdir", side_effect=PermissionError):
            self.assertEqual(self._reasons(), ("",) * 5)

    def test_unknown_own_file(self):
        """[R4] own files: a wrong-typed value or an unreadable file met on the way never reads as off."""
        us, ps = "claude/settings.json", "proj/.claude/settings.json"
        want = self._plain()
        for v in ("true", 1, None):
            self._own(us, self.user, off=v)
            got = json.loads(self._plain())
            self.assertEqual(got, json.loads(want), v)
        self._own(us, self.user, off=True)
        for doc in ("{", "[]"):
            self._w(ps, doc)
            self.assertEqual(self._reasons(), ("",) * 5)
        self._w(ps, {"disableAllHooks": "true"})                             # it holds the key, so the user file is not asked
        self.assertEqual(self._reasons(), ("",) * 5)
        os.remove(os.path.join(self.tmp, *ps.split("/")))
        self.assertEqual(self._reasons()[0], AO)
        self._w(us, "{")
        self.assertEqual(self._reasons(), ("",) * 5)

    def test_one_read_per_file(self):
        """[R4] one rule object reads each settings file once, however many hooks it judges."""
        real, seen = HM._doc, []
        with mock.patch.object(HM, "_doc", lambda p, *a: seen.append(p) or real(p, *a)):
            r = HM.off_rule(self.cd)
            for _ in range(5):
                r("user"), r("project", "", self.proj), r("plugin", PLAIN, self.proj)
        self.assertEqual(sorted(seen), sorted(set(seen)))

    def test_no_leak(self):
        """[R1] plugin ids and other managed values are compared on the server and appear in no response."""
        ids = {"%s@mk" % LEAK: True, FORCED: True}
        for keys in ({"allowManagedHooksOnly": True}, {"disableAllHooks": True}):
            self._org(enabledPlugins=ids, env={"K": LEAK}, model=LEAK, **keys)
            out = self._all()
            out += [TX.tool_file_all(r["id"]) for r in out[1] if r["kind"] == "hook"]
            self.assertIn('"off"', json.dumps(out))
            self.assertNotIn(LEAK, json.dumps(out))

    def test_demo_row(self):
        """[R2] the demo Tools list has one off project hook in the real row's shape, and the managed row keeps its last place."""
        self._own("claude/settings.json", self.user, off=True)
        real = next(r for r in TV.scan_items(30) if r["scope"] == "project")
        items = TM.DT._demo_tools(1e9, "/api/tools", "")[1]["items"]
        off = [r for r in items if "off" in r]
        self.assertEqual([(r["scope"], r["on"], r["off"], r["flags"]) for r in off], [("project", False, AO, [])])
        self.assertEqual((sorted(off[0]), items[-1]["scope"]), (sorted(real), "managed"))
        self.assertIn("matcher: Edit|Write\n", TM.DT._demo_tools(1e9, "/api/tools/file", off[0]["id"])[1]["text"])


class HookOffDiagTest(unittest.TestCase):
    _diag = TD.HookDiag._diag

    def setUp(self):
        TD.HookDiag.setUp(self)
        self.us = os.path.join(self.prim, "settings.json")
        p = mock.patch.object(HM, "SYS_DIR", os.path.join(self.tmp, "sys"))
        p.start()
        self.addCleanup(p.stop)

    def _set(self, d, **keys):
        p = os.path.join(d, "settings.json")
        cur = {}
        if os.path.exists(p):
            with open(p, encoding="utf-8") as f:
                cur = json.load(f)
        TD._w(p, dict(cur, **keys))

    def _second(self):
        """A second account that enables the same plugin and has a hook of its own."""
        d = os.path.join(self.home, ".claude-two")
        os.makedirs(os.path.join(d, "projects"))
        os.makedirs(os.path.join(d, "plugins"))
        shutil.copy(os.path.join(self.prim, "plugins", "installed_plugins.json"), os.path.join(d, "plugins"))
        TD._w(os.path.join(d, "settings.json"), {"hooks": TD._hk("Stop", "bash /x/two.sh")})
        TD.CR.reset()
        return d

    def _seen(self):
        out = self._diag()
        return {(o["src"], o["cmd"]) for o in out["overlaps"]}, len(out["silent"]), out

    def test_diag_lists(self):
        """[R3] off hooks leave the overlaps, the Chouette list and the silent list; the plugin stays enabled but is not checked."""
        over, silent, base = self._seen()
        self.assertEqual((over, silent > 0, base["plugins"][0]["checked"]), ({("plugin", "msg_only.mjs"), ("project", "guard.sh")}, True, True))
        self._set(self.prim, disableAllHooks=True)
        over, silent, out = self._seen()
        self.assertEqual((over, silent, out["chouette"]), (set(), 0, {}))
        self.assertEqual(out["plugins"], [dict(base["plugins"][0], checked=False)])
        self.assertTrue(out["plugins"][0]["on"])
        self._set(self.prim, disableAllHooks="true")                         # [R4] unknown is not off
        self.assertEqual(self._seen()[2], base)

    def test_diag_on_again_in_a_project(self):
        """[R3] a project that sets `disableAllHooks: false` runs the person's and the plugin's hooks, so the lists stay as they were."""
        base = self._seen()[2]
        self._set(self.prim, disableAllHooks=True)
        self._set(os.path.join(self.proj, ".claude"), disableAllHooks=False)
        self.assertEqual(self._seen()[2], base)

    def test_diag_one_of_two_accounts(self):
        """[R3] off in one of two accounts drops that account's own hooks only; what the other still runs stays."""
        two = self._second()
        both = self._seen()
        self.assertIn(("user", "two.sh"), both[0])
        self._set(two, disableAllHooks=True)
        over, silent, out = self._seen()
        self.assertEqual((over, silent), (both[0] - {("user", "two.sh")}, both[1]))
        self.assertTrue(out["plugins"][0]["checked"])
        self._set(self.prim, disableAllHooks=True)
        self.assertEqual(self._seen()[:2], (set(), 0))

    def test_diag_plugin_disabled_in_the_running_account(self):
        """[R3] an account that disabled the plugin does not keep it live."""
        two = self._second()
        self._set(self.prim, disableAllHooks=True)
        self._set(two, enabledPlugins={"omx@mk": False})
        over, silent, out = self._seen()
        self.assertEqual((silent, out["plugins"][0]["on"], out["plugins"][0]["checked"]), (0, True, False))
        self.assertFalse(any(s == "plugin" for s, _c in over))

    def test_diag_forced_plugin(self):
        """[R1] under `allowManagedHooksOnly` a force-enabled plugin is still checked."""
        TD._w(os.path.join(self.tmp, "sys", "managed-settings.json"), {"allowManagedHooksOnly": True, "enabledPlugins": {"omx@mk": True}})
        _o, silent, out = self._seen()
        self.assertEqual((silent > 0, out["plugins"][0]["checked"], out["chouette"], out["overlaps"]), (True, True, {}, []))


class HookOffOtherCliTest(unittest.TestCase):
    _w = staticmethod(TE.ToolInvExtTest._w)
    tearDown = TE.ToolInvExtTest.tearDown

    def setUp(self):
        TE.ToolInvExtTest.setUp(self)
        p = mock.patch.object(HM, "SYS_DIR", os.path.join(self.tmp, "sys"))
        p.start()
        self.addCleanup(p.stop)

    def _ext(self):
        tools = [r for r in TX.scan_all(30) if r.get("plat")]
        kinds = {p: MC._ext_kinds(TX.session_items(p, self.proj)) for p in ("pi", "cx", "gm")}
        har = {p: HP._hook_rows(m, HP._kind(HP._items(m, self.proj), "hook"), self.proj) for p, m in HP.HP_MODS.items()}
        return json.dumps([tools, kinds, har])

    def test_other_clis_unchanged(self):
        """[R4] the Claude Code settings say nothing about pi, Codex and Gemini hooks."""
        want = self._ext()
        for p in ('"plat": "pi"', '"plat": "cx"', '"plat": "gm"', "BeforeTool"):
            self.assertIn(p, want)
        for keys in ({"allowManagedHooksOnly": True}, {"disableAllHooks": True}):
            self._w(os.path.join(self.home, "remote-settings.json"), json.dumps(keys))
            self.assertTrue(all(r.get("off") for r in TV.scan_items(30) if r["kind"] == "hook"))
            self.assertEqual(self._ext(), want)
            self.assertNotIn('"off"', want)


if __name__ == "__main__":
    unittest.main()
