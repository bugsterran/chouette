"""Tools «Disable»/«Enable» of one plugin (chouette/plugin_toggle.py, POST /api/plugins/toggle).

⚠Settings, the plugin registry and the backup folder live in a tmp dir: ctxsrc.CLAUDE_DIR / hook_connect.TRASH_DIR patched.
"""
import json
import os
import shutil
import tempfile
import unittest
from unittest import mock

from tests._load import load, chouette
from tests.test_routes_post import post
from tests.test_prefs import ORIGIN

load()
PT = chouette("plugin_toggle")
HC = chouette("hook_connect")
CX = chouette("ctxsrc")
TV = chouette("toolinv")

PID = "browser@mk"
# ⚠4-space indent, odd spacing, raw non-ASCII and an env secret: every byte outside enabledPlugins.<id> must survive.
TEXT = """{
    "model":   "opus",
    "env": {"API_TOKEN": "SECRET-do-not-show"},
    "enabledPlugins": {
        "other@mk": true,
        "browser@mk": true
    },
    "note": "café — 한"
}
"""


def _b(p):
    with open(p, "rb") as f:
        return f.read()


def _plus_minus(diff):
    ls = diff.splitlines()
    return ([x for x in ls if x.startswith("+") and not x.startswith("+++")],
            [x for x in ls if x.startswith("-") and not x.startswith("---")])


class PluginToggle(unittest.TestCase):
    def setUp(self):
        t = self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="chouette-pt-"))
        self.addCleanup(shutil.rmtree, t, True)
        self.cd = os.path.join(t, "claude")
        self.us = os.path.join(self.cd, "settings.json")
        self.trash = os.path.join(t, "trash")
        self.plug = os.path.join(t, "plugins", "browser", "1.0.0")
        os.makedirs(os.path.join(self.plug, "skills", "shot"))
        with open(os.path.join(self.plug, "skills", "shot", "SKILL.md"), "w", encoding="utf-8") as f:
            f.write("---\nname: shot\n---\n")
        os.makedirs(os.path.join(self.plug, "hooks"))
        with open(os.path.join(self.plug, "hooks", "hooks.json"), "w", encoding="utf-8") as f:
            json.dump({"hooks": {"Stop": [{"hooks": [{"type": "command", "command": "node b.mjs"}]}]}}, f)
        oth = os.path.join(t, "plugins", "other", "1.0.0")
        os.makedirs(os.path.join(oth, "skills", "o"))
        with open(os.path.join(oth, "skills", "o", "SKILL.md"), "w", encoding="utf-8") as f:
            f.write("x")
        os.makedirs(os.path.join(self.cd, "plugins"))
        with open(os.path.join(self.cd, "plugins", "installed_plugins.json"), "w", encoding="utf-8") as f:
            json.dump({"plugins": {PID: [{"installPath": self.plug}], "other@mk": [{"installPath": oth}]}}, f)
        self._put(TEXT.encode("utf-8"))
        with open(os.path.join(t, "cj.json"), "w", encoding="utf-8") as f:
            f.write("{}")
        for p in (mock.patch.object(CX, "CLAUDE_DIR", self.cd), mock.patch.object(CX, "CLAUDE_JSON", os.path.join(t, "cj.json")),
                  mock.patch.object(HC, "TRASH_DIR", self.trash), mock.patch.object(HC, "_strftime", lambda fmt: "20260101-000000"),
                  mock.patch.object(TV, "known_projects", lambda: []), mock.patch.object(TV, "tool_uses", lambda d: {}),
                  mock.patch.object(TV, "hook_load", lambda d: {}), mock.patch.object(TV, "scanning", lambda days=None: False)):
            p.start()
            self.addCleanup(p.stop)

    def _put(self, raw):
        os.makedirs(self.cd, exist_ok=True)
        with open(self.us, "wb") as f:
            f.write(raw)

    def _call(self, body, origin=ORIGIN):
        code, out, _h = post("/api/plugins/toggle", body, origin=origin)
        return code, out

    def _toggle(self, on, pid=PID):
        code, pv = self._call({"id": pid, "on": on, "dry": True})
        self.assertEqual(code, 200, pv)
        code, out = self._call({"id": pid, "on": on, "dry": False, "base": pv["base"]})
        self.assertEqual(code, 200, out)
        return pv, out

    def _trash_files(self):
        return [os.path.join(r, f) for r, _d, fs in os.walk(self.trash) for f in fs]

    def _refused(self, body, code, origin=ORIGIN):
        before = _b(self.us) if os.path.lexists(self.us) else None
        c, out = self._call(body, origin=origin)
        self.assertEqual(c, code, out)
        self.assertEqual(_b(self.us) if os.path.lexists(self.us) else None, before)
        self.assertEqual(self._trash_files(), [])
        return out

    def test_R1_dry_one_line_diff_nothing_written(self):
        before = _b(self.us)
        code, pv = self._call({"id": PID, "on": False, "dry": True})
        self.assertEqual(code, 200, pv)
        plus, minus = _plus_minus(pv["diff"])
        self.assertEqual(minus, ['-        "browser@mk": true'])
        self.assertEqual(plus, ['+        "browser@mk": false'])
        self.assertNotIn("SECRET-do-not-show", pv["diff"])
        self.assertEqual((pv["id"], pv["on"]), (PID, False))
        self.assertEqual(_b(self.us), before)
        self.assertEqual(self._trash_files(), [])

    def test_R1_absent_key_adds_one_line(self):
        self._put(b'{\n  "enabledPlugins": {\n    "other@mk": true\n  }\n}\n')
        pv, _out = self._toggle(False)
        plus, minus = _plus_minus(pv["diff"])
        self.assertEqual((plus, minus), (['+    "browser@mk": false,'], []))
        self.assertEqual(_b(self.us), b'{\n  "enabledPlugins": {\n    "browser@mk": false,\n    "other@mk": true\n  }\n}\n')

    def test_R1_absent_enabledPlugins_one_line(self):
        self._put(b'{\n  "env": {"K": "SECRET-x"},\n  "model": "opus"\n}\n')
        pv, _out = self._toggle(False)
        plus, minus = _plus_minus(pv["diff"])
        self.assertEqual((plus, minus), (['+  "enabledPlugins": {"browser@mk": false},'], []))
        self.assertNotIn("SECRET-x", pv["diff"])
        self.assertEqual(list(json.loads(_b(self.us))), ["enabledPlugins", "env", "model"])
        for start, want in ((b"{}\n", b'{"enabledPlugins": {"browser@mk": false}}\n'),
                            (b'{"enabledPlugins": {}}', b'{"enabledPlugins": {"browser@mk": false}}')):
            self._put(start)
            pv, _out = self._toggle(False)
            self.assertEqual(_b(self.us), want)

    def test_R2_apply_backup_first_other_bytes_identical(self):
        for bom, nl in ((b"", "\n"), (b"\xef\xbb\xbf", "\r\n")):
            before = bom + TEXT.replace("\n", nl).encode("utf-8")
            self._put(before)
            shutil.rmtree(self.trash, True)
            seen, real = {}, HC.os.replace

            def spy(a, b):
                seen["bak"] = self._trash_files()
                return real(a, b)
            with mock.patch.object(HC.os, "replace", spy):
                _pv, out = self._toggle(False)
            self.assertEqual(len(seen["bak"]), 1)
            self.assertEqual(_b(seen["bak"][0]), before)
            self.assertTrue(out["backup"].endswith(os.path.basename(seen["bak"][0])))
            self.assertEqual((out["changed"], out["on"], out["id"]), (True, False, PID))
            after = _b(self.us)
            old_line = ('"browser@mk": true').encode("utf-8")
            self.assertEqual(after, before.replace(old_line, b'"browser@mk": false'))

    def test_R2_disable_then_enable_restores_bytes(self):
        before = _b(self.us)
        self._toggle(False)
        self.assertNotEqual(_b(self.us), before)
        self._toggle(True)
        self.assertEqual(_b(self.us), before)
        self.assertEqual(len(self._trash_files()), 2)

    def test_R2_enable_writes_true_never_removes(self):
        self._put(b'{"enabledPlugins": {"browser@mk": false}}\n')
        self._toggle(True)
        self.assertEqual(_b(self.us), b'{"enabledPlugins": {"browser@mk": true}}\n')

    def test_R2_rows_off_after_write(self):
        def rows():
            return [r for r in TV.scan_items(30) if r["plugId"] == PID]
        self.assertTrue(rows() and all(r["on"] for r in rows()))
        self._toggle(False)
        rs = rows()
        self.assertEqual({r["kind"] for r in rs}, {"skill", "hook"})
        self.assertFalse(any(r["on"] for r in rs))
        sums = {s["id"]: s for s in TV.plugin_sums(TV.scan_items(30))}
        self.assertFalse(sums[PID]["on"])
        self.assertTrue(sums["other@mk"]["on"])
        self._toggle(True)
        self.assertTrue(all(r["on"] for r in rows()))

    def test_managed_plugin_refused(self):
        """A plugin the organization turns on or off: marked in the list, both write steps refused, the other plugin still toggles."""
        self.assertEqual(TV.org_ids(), set())
        for val in (True, False):
            with open(os.path.join(self.cd, "remote-settings.json"), "w", encoding="utf-8") as f:
                json.dump({"enabledPlugins": {PID: val}}, f)
            sums = {s["id"]: s for s in TV.plugin_sums(TV.scan_items(30), TV.plugin_states(), TV.org_ids())}
            self.assertEqual((sums[PID].get("org"), sums[PID]["on"], "org" in sums["other@mk"]), (True, val, False))
            for on in (True, False):
                self._refused({"id": PID, "on": on, "dry": True}, 400)
                self._refused({"id": PID, "on": on, "dry": False, "base": HC._sha(_b(self.us))}, 400)
            self.assertIn("organization", self._call({"id": PID, "on": not val, "dry": True})[1]["err"])
        self._toggle(False, "other@mk")
        self.assertIn(b'"other@mk": false', _b(self.us))

    def test_R3_no_origin_403(self):
        self._refused({"id": PID, "on": False, "dry": True}, 403, origin=None)
        self._refused({"id": PID, "on": False, "dry": False, "base": "x"}, 403, origin=None)

    def test_R3_foreign_origin_403(self):
        self._refused({"id": PID, "on": False, "dry": False, "base": "x"}, 403, origin="http://evil.example")

    def test_R3_unknown_id_404(self):
        self._refused({"id": "nope@mk", "on": False, "dry": True}, 404)
        self._refused({"id": "../etc/passwd", "on": False, "dry": True}, 404)
        self._refused({"id": PID + "x" * 300, "on": False, "dry": True}, 404)
        self._refused({"id": PID, "on": "false", "dry": True}, 400)
        self._refused([PID], 400)                       # malformed body is 400, not «not installed»
        self._refused({"on": False, "dry": True}, 400)

    def test_R3_symlinked_settings_400(self):
        real = os.path.join(self.tmp, "real-settings.json")
        shutil.move(self.us, real)
        os.symlink(real, self.us)
        out = self._refused({"id": PID, "on": False, "dry": True}, 400)
        self.assertEqual(out["err"], HC.SYMLINK)
        self.assertTrue(os.path.islink(self.us))

    def test_R3_symlinked_claude_dir_resolved(self):
        link = os.path.join(self.tmp, "dot-claude")
        os.symlink(self.cd, link)
        with mock.patch.object(CX, "CLAUDE_DIR", link):
            self._toggle(False)
        self.assertTrue(os.path.islink(link))
        self.assertFalse(os.path.islink(self.us))
        self.assertIn(b'"browser@mk": false', _b(self.us))

    def test_R3_base_mismatch_409(self):
        out = self._refused({"id": PID, "on": False, "dry": False, "base": "0" * 64}, 409)
        self.assertEqual(out["err"], PT.PT_E_BASE)
        code, pv = self._call({"id": PID, "on": False, "dry": True})
        with open(self.us, "a", encoding="utf-8") as f:
            f.write("\n")
        self._refused({"id": PID, "on": False, "dry": False, "base": pv["base"]}, 409)

    def test_R3_broken_json_refused(self):
        for raw in (b'{"enabledPlugins": {"browser@mk": true', b"\xff\xfe{}", b""):
            self._put(raw)
            self._refused({"id": PID, "on": False, "dry": True}, 500)

    def test_R3_duplicate_key_or_non_object_refused(self):
        for raw in (b'{"enabledPlugins": {"browser@mk": true, "browser@mk": true}}',
                    b'{"enabledPlugins": {}, "enabledPlugins": {"browser@mk": true}}',
                    b'{"enabledPlugins": []}', b'{"enabledPlugins": null}', b"[]", b'"x"'):
            self._put(raw)
            self._refused({"id": PID, "on": False, "dry": True}, 500)

    def test_R3_same_state_409(self):
        out = self._refused({"id": PID, "on": True, "dry": True}, 409)
        self.assertEqual(out["err"], PT.PT_E_SAME)
        self._put(b'{"model": "opus"}')   # no key = enabled: «Enable» has nothing to do, no key is written
        self._refused({"id": PID, "on": True, "dry": True}, 409)

    def test_R3_missing_settings_refused(self):
        os.remove(self.us)
        self._refused({"id": PID, "on": False, "dry": True}, 404)
        self.assertFalse(os.path.exists(self.us))


if __name__ == "__main__":
    unittest.main()
