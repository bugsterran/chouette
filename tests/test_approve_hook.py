"""approve.hook_status(): is the approval hook in each account's settings.json, and the entry to paste when it is not.

Accounts are temp folders and ASSET_DIR is patched; no live settings file is read.
"""
import json
import os
import shlex
import shutil
import tempfile
import unittest
from unittest import mock

from tests._load import load, chouette, ROOT

load()
A = chouette("approve")
import chouette_cli_base as CLI_BASE  # noqa: E402  (load() puts the repo root on sys.path)
import chouette_cli_hooks as CLI  # noqa: E402  (the copy approve.py imports, so a patch here reaches it)

PY = "/opt/my py/bin/python3"
HOOK_PYTHON = A._hook_python   # the cached original; setUp replaces it
SID = "11111111-2222-3333-4444-555555555555"
SECRET = "dummy-secret-value"
OTHER_CMD = "sh /opt/other/audit-hook.sh"


def group(cmd, **extra):
    return dict({"hooks": [{"type": "command", "command": cmd}]}, **extra)


def perm(*groups):
    return {"hooks": {"PermissionRequest": list(groups)}}


class _Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="chouette-approve-hook-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.accts = []
        ad = os.path.join(self.tmp, "approve")
        for obj, k, v in ((A, "claude_roots", mock.Mock(accounts=lambda: [dict(a) for a in self.accts])),
                          (A, "_hook_python", lambda: PY),   # the real one starts a probe process
                          (A.sys, "platform", "darwin"), (A, "APPROVE_DIR", ad), (A, "REQ_DIR", os.path.join(ad, "req")),
                          (A, "DEC_DIR", os.path.join(ad, "dec")), (A, "PASSKEY_PATH", os.path.join(ad, "passkey.json")),
                          (A, "ARM_PATH", os.path.join(ad, "arm")), (A, "LOG_PATH", os.path.join(self.tmp, "approve.jsonl"))):
            p = mock.patch.object(obj, k, v)
            p.start()
            self.addCleanup(p.stop)

    def account(self, label, cfg=None, raw=None, projects=False):
        """Add an account folder; `cfg` is dumped, `raw` bytes are written as they are, neither = no settings.json."""
        d = os.path.join(self.tmp, label)
        os.makedirs(os.path.join(d, "projects") if projects else d)
        self.accts.append({"dir": d, "label": label, "primary": not self.accts})
        if raw is None and cfg is not None:
            raw = json.dumps(cfg).encode("utf-8")
        if raw is not None:
            with open(os.path.join(d, "settings.json"), "wb") as f:
                f.write(raw)
        return os.path.join(d, "settings.json")

    def states(self):
        return {a["name"]: a["state"] for a in A.hook_status()["accounts"]}


class States(_Base):
    def test_R1_states_per_account(self):
        # R1: the entry or the plugin = on; anything that would not run this script = missing, under the right label
        own = "sh '/x y/hooks/pyrun.sh' '/x y/hooks/perm_approve.py'"
        want = {}
        for label, cfg, st in (
                ("entry", perm(group(own)), "on"),
                ("narrow", perm(group("python3 /x/perm_approve.py; true", matcher="Bash")), "on"),
                ("second", perm(group(OTHER_CMD), group(own)), "on"),
                ("plugin", {"enabledPlugins": {"chouette@chouette": True}}, "on"),
                ("plugin-odd-hooks", {"enabledPlugins": {"chouette@chouette": True}, "hooks": []}, "on"),
                ("empty", {}, "missing"),
                ("other", perm(group(OTHER_CMD)), "missing"),
                ("bak", perm(group("python3 /x/perm_approve.py.bak")), "missing"),
                ("prefix", perm(group("python3 /x/my_perm_approve.py")), "missing"),
                ("prompt", perm({"hooks": [{"type": "prompt", "command": own}]}), "missing"),
                ("notification", {"hooks": {"Notification": [group(own)]}}, "missing"),
                ("plugin-off", {"enabledPlugins": {"chouette@chouette": False}}, "missing"),
                ("all-off", dict(perm(group(own)), disableAllHooks=True), "off"),
                ("all-off-plugin", {"enabledPlugins": {"chouette@chouette": True}, "disableAllHooks": True}, "off")):
            self.account(label, cfg)
            want[label] = st
        self.assertEqual(self.states(), want)

    def test_off_by_settings(self):
        """Settings that keep the hook from running: «off» with the reason and no line to paste; a plugin the organization forces on still runs."""
        def org(cfg):
            with open(os.path.join(self.tmp, "main", "remote-settings.json"), "w", encoding="utf-8") as f:
                f.write(cfg if isinstance(cfg, str) else json.dumps(cfg))
            return A.hook_status()
        self.account("main", perm(group("sh /x/perm_approve.py")))
        off = {"accounts": [{"name": "main", "state": "off", "off": "managed-only"}], "line": ""}
        on = {"accounts": [{"name": "main", "state": "on"}], "line": ""}
        self.assertEqual(org({"allowManagedHooksOnly": True}), off)
        self.assertEqual(org({"allowManagedHooksOnly": True, "enabledPlugins": {"chouette@chouette": True}}), on)
        self.assertEqual(org("{broken"), on)   # unknown is never off
        self.account("bare", projects=True)
        self.assertEqual(self.states()["bare"], "missing")
        self.account("bad", raw=b"{")
        self.assertEqual(self.states()["bad"], "unknown")

    def test_R1_line_only_when_missing(self):
        # R1/R2: nothing to paste while every account is on or could not be read
        self.account("a", perm(group("sh /x/perm_approve.py")))
        self.account("b", raw=b"{")
        self.assertEqual(A.hook_status()["line"], "")
        self.account("c", {})
        self.assertEqual(A.hook_status()["line"], A._hook_line())

    def test_R1_unused_extra_skipped_primary_listed(self):
        # R1: an extra account with no settings.json and no projects/ was never used; the primary always shows
        self.account("main")
        self.account("unused")
        self.account("used", projects=True)
        self.assertEqual(self.states(), {"main": "missing", "used": "missing"})

    def test_R1_symlinked_settings_is_read(self):
        # R1: dotfile managers link settings.json; the link is followed
        real = os.path.join(self.tmp, "dot.json")
        with open(real, "w", encoding="utf-8") as f:
            json.dump(perm(group("sh /x/perm_approve.py")), f)
        fp = self.account("main")
        try:
            os.symlink(real, fp)
        except (OSError, NotImplementedError):
            self.skipTest("no symlinks here")
        self.assertEqual(self.states(), {"main": "on"})


class Line(_Base):
    def test_R2_line_round_trip(self):
        # R2: the pasted line is one line of valid JSON, survives a path with a space and a quote, and turns the state on
        root = os.path.join(self.tmp, "it's my dir")
        os.makedirs(os.path.join(root, "plugin", "hooks"))
        shutil.copy(os.path.join(ROOT, "plugin", "hooks", "hooks.json"), os.path.join(root, "plugin", "hooks"))
        with mock.patch.object(A.config, "ASSET_DIR", root), mock.patch.object(CLI_BASE, "IS_WIN", False):   # macOS-only feature: sh quoting
            fp = self.account("main", perm(group(OTHER_CMD)))
            before = A.hook_status()
            self.assertEqual(before["accounts"], [{"name": "main", "state": "missing"}])
            self.assertNotIn("\n", before["line"])
            g = json.loads(before["line"])
            self.assertEqual(set(g), {"hooks"})
            (h,) = g["hooks"]
            self.assertEqual((h["type"], h["timeout"]), ("command", 600))
            self.assertEqual(shlex.split(h["command"]), [PY, os.path.join(root, "hooks", "perm_approve.py")])
            with open(fp, "w", encoding="utf-8") as f:
                json.dump(perm(group(OTHER_CMD), g), f)
            self.assertEqual(A.hook_status(), {"accounts": [{"name": "main", "state": "on"}], "line": ""})

    def test_R2_line_matches_setup_claude(self):
        # R2: after a paste, `setup-claude --write` adds the other hooks but never a second perm_approve entry
        want = CLI.setup_hooks(PY)["hooks"]
        pasted = perm(group(OTHER_CMD), json.loads(A._hook_line()))
        out = CLI.merge_hooks(pasted, want)["hooks"]
        self.assertEqual(out["PermissionRequest"], pasted["hooks"]["PermissionRequest"])
        self.assertEqual(set(out), set(want))   # the merge did run
        self.assertEqual(A._hook_state({"hooks": want}), "on")   # setup-claude alone reads as connected too

    def test_R2_script_exists(self):
        # R2: the script the line names is in this install
        with mock.patch.object(CLI_BASE, "IS_WIN", False):
            p = shlex.split(json.loads(A._hook_line())["hooks"][0]["command"])[-1]
        self.assertEqual(p, os.path.join(A.config.ASSET_DIR, "hooks", "perm_approve.py"))
        self.assertTrue(os.path.isfile(p), p)

    def test_R2_interpreter_is_setup_python_once(self):
        # R2: same interpreter choice as setup-claude; its probe process runs once per process, not per status read
        real = HOOK_PYTHON
        real.cache_clear()
        self.addCleanup(real.cache_clear)
        with mock.patch.object(CLI, "setup_python", return_value="/x/py") as sp, mock.patch.object(A, "_hook_python", real):
            self.account("main", {})
            lines = {A.hook_status()["line"] for _ in range(3)}
        self.assertEqual(sp.call_count, 1)
        (line,) = lines
        self.assertIn("/x/py", json.loads(line)["hooks"][0]["command"])

    def test_R4_line_failure_is_empty(self):
        # R4: a missing hook list or a failing probe gives no line, and the states still show
        self.account("main", {})
        want = {"accounts": [{"name": "main", "state": "missing"}], "line": ""}
        with mock.patch.object(A.config, "ASSET_DIR", os.path.join(self.tmp, "nope")):
            self.assertEqual(A.hook_status(), want)
        with mock.patch.object(A, "_hook_python", side_effect=RuntimeError("x")):
            self.assertEqual(A.hook_status(), want)


class Unknown(_Base):
    def test_R4_broken_is_unknown(self):
        # R4: a file that cannot be read or understood is unknown, never missing
        own = json.dumps(perm(group("sh /x/perm_approve.py"))).encode("utf-8")
        for label, raw in (("bad-json", b'{"hooks": '), ("empty-file", b""), ("not-utf8", b'{"a": "\xff"}'), ("list-top", b"[]"),
                           ("null-top", b"null"), ("hooks-list", b'{"hooks": []}'), ("hooks-null", b'{"hooks": null}'),
                           ("event-dict", b'{"hooks": {"PermissionRequest": {}}}'), ("deep", b"[" * 200000),
                           ("oversize", own + b" " * A.SETTINGS_READ_MAX)):
            self.account(label, raw=raw)
        self.account("bom", raw=b"\xef\xbb\xbf" + own)
        got = self.states()
        self.assertEqual(got.pop("bom"), "on")
        self.assertEqual(set(got.values()), {"unknown"}, got)
        self.assertEqual(len(got), 10)
        self.assertEqual(A.hook_status()["line"], "")

    def test_R4_unreadable_is_unknown(self):
        # R4: no permission, or a folder in its place, is unknown; the folder case leaves no descriptor open
        fp = self.account("main", {})
        with mock.patch.object(A.os, "open", side_effect=PermissionError(13, "denied")):
            self.assertEqual(self.states(), {"main": "unknown"})
        os.unlink(fp)
        os.mkdir(fp)
        with mock.patch.object(A.os, "close", wraps=os.close) as closed:
            self.assertEqual(self.states(), {"main": "unknown"})
        if os.name == "posix":
            self.assertEqual(closed.call_count, 1)

    def test_R4_accounts_failure_is_empty(self):
        # R4: the status read never raises
        with mock.patch.object(A, "claude_roots", mock.Mock(accounts=mock.Mock(side_effect=RuntimeError("x")))):
            self.assertEqual(A.hook_status(), {"accounts": [], "line": ""})

    def test_R4_reply_has_no_file_values(self):
        # R4: only the state, the label and our own line leave; nothing from the file, parsed or broken
        cfg = dict(perm(group(OTHER_CMD)), env={"DUMMY_KEY": SECRET}, model=SECRET)
        self.account("main", cfg)
        self.account("broken", raw=json.dumps(cfg).encode("utf-8")[:-1] + b' "' + SECRET.encode("ascii"))
        code, out = A.pending("")
        self.assertEqual(code, 200)
        self.assertEqual(set(out["hook"]), {"accounts", "line"})
        self.assertEqual(out["hook"]["accounts"], [{"name": "main", "state": "missing"}, {"name": "broken", "state": "unknown"}])
        self.assertEqual(out["hook"]["line"], A._hook_line())
        blob = json.dumps(out)
        for v in (SECRET, "DUMMY_KEY", OTHER_CMD, "audit-hook"):
            self.assertNotIn(v, blob)
        self.assertFalse(os.path.exists(A.LOG_PATH))
        self.assertNotIn("hook", A.pending(SID)[1])
        with mock.patch.object(A.sys, "platform", "linux"):
            self.assertNotIn("hook", A.pending("")[1])


if __name__ == "__main__":
    unittest.main()
