"""sessions_health.perm_hook_check: one warning per signed-in account whose settings.json lacks perm_mark. Tmp dirs only."""
import json
import os
import re
import shlex
import shutil
import subprocess
import tempfile
import unittest
from unittest import mock

from tests._i18n_js import i18n_prelude
from tests._load import chouette
from tests._node import node_e

SH = chouette("sessions_health")
NOW = 1_800_000_000.0
HOOKED = {"hooks": {"Notification": [{"matcher": "permission_prompt|elicitation_dialog",
                                      "hooks": [{"type": "command", "command": "python3 /x/hooks/perm_mark.py"}]}]},
          "env": {"API_KEY": "SECRET"}}


class PermHookCheck(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)
        self.accts = []
        for lab in ("main", "work"):
            d = os.path.join(self.tmp, lab)
            os.makedirs(d)
            self.accts.append({"dir": d, "label": lab, "primary": lab == "main"})
        self.warns, self.gone = [], []
        for obj, k, v in ((SH.claude_roots, "accounts", lambda: [dict(a) for a in self.accts]),
                          (SH, "warn_once", lambda key, msg, **kw: self.warns.append((key, msg, kw))),
                          (SH, "warn_resolved", self.gone.append),
                          (SH, "_perm_chk", {"at": 0.0, "mt": {}})):
            p = mock.patch.object(obj, k, v)
            p.start()
            self.addCleanup(p.stop)

    def _write(self, lab, cfg):
        with open(os.path.join(self.tmp, lab, "settings.json"), "w", encoding="utf-8") as f:
            json.dump(cfg, f)

    def test_one_account_missing(self):
        self._write("main", HOOKED)
        self._write("work", {"hooks": {"Stop": [{"hooks": [{"command": "python3 /x/hooks/perm_mark.py"}]}]}})
        self.assertEqual(SH.perm_hook_check(NOW), ["work"])
        self.assertEqual([w[0] for w in self.warns], ["hooks:perm_mark:work"])
        self.assertNotIn("SECRET", repr(self.warns))

    def test_both_hooked_no_warning(self):
        self._write("main", HOOKED)
        self._write("work", {"enabledPlugins": {"chouette@chouette": True}})
        self.assertEqual(SH.perm_hook_check(NOW), [])
        self.assertEqual(self.warns, [])

    def test_hooked_but_off_warns(self):
        """A hook that settings keep from running gets its own warning, without the «run setup-claude» advice; a managed change is seen at once."""
        self._write("main", dict(HOOKED, disableAllHooks=True))
        self._write("work", HOOKED)
        self.assertEqual(SH.perm_hook_check(NOW), ["main"])
        with open(os.path.join(self.tmp, "work", "remote-settings.json"), "w", encoding="utf-8") as f:
            json.dump({"allowManagedHooksOnly": True}, f)
        self.assertEqual(SH.perm_hook_check(NOW + SH.PERM_HOOK_CHECK_S), ["main", "work"])
        self.assertEqual({w[0] for w in self.warns}, {"hooks:off:main", "hooks:off:work"})
        self.assertNotIn("setup-claude", repr(self.warns))
        with open(os.path.join(self.tmp, "work", "remote-settings.json"), "w", encoding="utf-8") as f:
            json.dump({"allowManagedHooksOnly": True, "enabledPlugins": {"chouette@chouette": True}}, f)
        self.assertEqual(SH.perm_hook_check(NOW + 2 * SH.PERM_HOOK_CHECK_S), ["main"])

    def test_fixed_warning_is_dropped(self):
        """Each warning goes away at the first check that finds it untrue, and only then."""
        def keys():
            del self.gone[:]
            _perm = SH._perm_chk
            _perm["at"] = 0.0
            SH.perm_hook_check(NOW)
            return sorted(k for k in self.gone if k.endswith(":main"))
        self._write("work", HOOKED)
        self._write("main", {"disableAllHooks": True})
        self.assertEqual(keys(), ["hooks:perm_mark:main"])
        self._write("main", {"hooks": {}})
        os.utime(os.path.join(self.tmp, "main", "settings.json"), (NOW, NOW))
        self.assertEqual(keys(), ["hooks:off:main"])
        self._write("main", HOOKED)
        os.utime(os.path.join(self.tmp, "main", "settings.json"), (NOW + 5, NOW + 5))
        self.assertEqual(keys(), ["hooks:off:main", "hooks:perm_mark:main"])

    def test_unused_account_skipped(self):
        self.assertEqual(SH.perm_hook_check(NOW), [])     # no settings.json, no projects/ = fresh install
        self.assertEqual(self.warns, [])

    def test_used_account_without_settings_warns(self):
        os.makedirs(os.path.join(self.tmp, "work", "projects"))
        self.assertEqual(SH.perm_hook_check(NOW), ["work"])
        v = self.warns[0][2]["vars"]
        self.assertTrue(v["cmd"].endswith(" -m chouette setup-claude --write"), v)
        self.assertTrue(v["pipx"].endswith("chouette setup-claude --write"), v)   # a package install has no Chouette folder

    def test_hook_present_with_projects_no_warning(self):
        for lab in ("main", "work"):
            os.makedirs(os.path.join(self.tmp, lab, "projects"))
            self._write(lab, HOOKED)
        self.assertEqual(SH.perm_hook_check(NOW), [])
        self.assertEqual(self.warns, [])

    def _text(self, d, several=True, win=False, home="/home/me"):
        with mock.patch.object(SH, "IS_WIN", win), mock.patch.object(SH.claude_roots, "SCAN_HOME", home):
            tpl, v = SH._hook_missing({"dir": d, "label": "work"}, several)
        return tpl, v, re.sub(r"\{(\w+)\}", lambda m: v[m.group(1)], tpl)

    def _cmds(self, *a, **kw):
        return re.findall("`([^`]+)`", self._text(*a, **kw)[2])

    def test_single_default_account_has_the_short_command(self):
        for win, py in ((False, "python3"), (True, "py")):   # `python3` on Windows is the Store alias
            self.assertEqual(self._cmds("/home/me/.claude", several=False, win=win),
                             [py + " -m chouette setup-claude --write", "chouette setup-claude --write"])
            self.assertNotIn("CLAUDE_CONFIG_DIR", self._text("/home/me/.claude", several=False, win=win)[2])

    def test_command_names_the_account_folder(self):
        pre = "CLAUDE_CONFIG_DIR=~/.claude-work "
        for several in (True, False):   # not the default folder: named even when it is the only account
            self.assertEqual(self._cmds("/home/me/.claude-work", several=several),
                             [pre + "python3 -m chouette setup-claude --write", pre + "chouette setup-claude --write"])
        self.assertNotIn(".claude-work", self._text("/home/me/.claude-work")[0])   # a value, never part of the dictionary key
        for d, want in (("/home/me/my dir", "~/'my dir'"), ("/srv/a;b", "'/srv/a;b'"), ("/home/meg/x", "/home/meg/x")):
            cmd = self._text(d)[1]["cmd"]
            self.assertTrue(cmd.startswith("CLAUDE_CONFIG_DIR=" + want + " python3 "), cmd)
            self.assertEqual(shlex.split(cmd)[0], "CLAUDE_CONFIG_DIR=" + (d if want[0] != "~" else "~/my dir"))
        self.assertTrue(all(c.startswith("env -u CLAUDE_CONFIG_DIR ") for c in self._cmds("/home/me/.claude")))

    def test_windows_names_the_folder_in_words(self):
        d = "C:\\Users\\me\\.claude-work"
        for several in (True, False):
            out = self._text(d, several=several, win=True)[2]
            self.assertIn("with CLAUDE_CONFIG_DIR set to " + d + ", run `py -m chouette", out)
            self.assertNotIn("CLAUDE_CONFIG_DIR=", out)
        self.assertIn("with CLAUDE_CONFIG_DIR not set, run `py -m chouette", self._text("/home/me/.claude", win=True)[2])

    def _primary_cmd(self, *accts):
        for a in accts:
            os.makedirs(os.path.join(a["dir"], "projects"), exist_ok=True)
        self.accts[:], self.warns[:] = accts, []
        with mock.patch.object(SH.claude_roots, "SCAN_HOME", self.tmp), mock.patch.object(SH, "IS_WIN", False):
            SH._perm_chk["at"] = 0.0
            SH.perm_hook_check(NOW)
        return self.warns[0][2]["vars"]["cmd"]

    def test_primary_account_is_named_unless_it_is_the_only_default_one(self):
        prim = {"dir": os.path.join(self.tmp, ".claude"), "label": "main", "primary": True}
        work = {"dir": os.path.join(self.tmp, ".claude-work"), "label": "work", "primary": False}
        run = "python3 -m chouette setup-claude --write"
        self.assertEqual(self._primary_cmd(prim), run)
        self.assertEqual(self._primary_cmd(prim, work), "env -u CLAUDE_CONFIG_DIR " + run)
        self.assertTrue(self._primary_cmd(dict(work, primary=True)).startswith("CLAUDE_CONFIG_DIR="))

    @unittest.skipUnless(shutil.which("node"), "node not installed")
    def test_every_form_has_a_korean_entry(self):
        forms = [self._text(d, several=sv, win=w) for w in (False, True) for sv in (False, True)
                 for d in ("/home/me/.claude", "/home/me/.claude-work")]
        self.assertEqual(len({t for t, _v, _o in forms}), 3)
        src = i18n_prelude("'ko'") + "process.stdout.write(JSON.stringify(%s.map(TV)));" % json.dumps(
            [{"msg": t, "vars": v} for t, v, _o in forms])
        r = subprocess.run(node_e(src), capture_output=True, text=True, timeout=20, encoding="utf-8")
        self.assertEqual(r.returncode, 0, r.stderr)
        for (_t, v, en), ko in zip(forms, json.loads(r.stdout)):
            self.assertRegex(ko, "계정: .*훅이 연결되지 않았습니다")
            self.assertNotRegex(ko, r"\{\w+\}")
            for val in v.values():
                self.assertEqual(ko.count(val), en.count(val))

    def test_changed_settings_checked_at_once(self):
        """Inside the throttle a written settings.json is checked by the next call; an unchanged one is not."""
        for lab in ("main", "work"):
            self._write(lab, {"hooks": {}})
        self.assertEqual(SH.perm_hook_check(NOW), ["main", "work"])
        self._write("main", HOOKED)
        os.utime(os.path.join(self.tmp, "main", "settings.json"), (NOW + 1, NOW + 1))
        self.assertEqual(SH.perm_hook_check(NOW + 2), ["work"])
        self.assertIn("hooks:perm_mark:main", self.gone)
        with mock.patch.object(SH.hook_managed, "own_off", side_effect=AssertionError("full pass")):
            self.assertIsNone(SH.perm_hook_check(NOW + 4))

    def test_throttled(self):
        for lab in ("main", "work"):
            os.makedirs(os.path.join(self.tmp, lab, "projects"))
        self.assertEqual(SH.perm_hook_check(NOW), ["main", "work"])     # used account, no settings file = no hook
        self.assertIsNone(SH.perm_hook_check(NOW + 10))
        self.assertEqual(len(self.warns), 2)


if __name__ == "__main__":
    unittest.main()
