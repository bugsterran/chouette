"""ident._slug matches the harness folder name (ASCII only); _cwd_from_slug resolves Windows drive slugs."""
import json
import ntpath
import os
import posixpath
import shutil
import tempfile
import types
import unittest
from unittest import mock

from tests._load import chouette

ident = chouette("ident")
parse = chouette("parse")


class Slug(unittest.TestCase):
    def test_non_ascii_becomes_dash(self):
        self.assertEqual(ident._slug("/Users/me/\ud55c\uae00-caf\u00e9"), "-Users-me----caf-")

    def test_ascii_unchanged(self):
        self.assertEqual(ident._slug("/home/me/.mailbox-mcp"), "-home-me--mailbox-mcp")


def _fake_os(name, mod, dirs):
    path = types.SimpleNamespace(join=mod.join, isdir=lambda p: p in dirs, isabs=mod.isabs, dirname=mod.dirname)
    return types.SimpleNamespace(name=name, path=path)


class CwdFromSlug(unittest.TestCase):
    def patch(self, fake):
        old = ident.os
        ident.os = fake
        self.addCleanup(setattr, ident, "os", old)

    def test_windows_drive_slug(self):
        dirs = {"C:\\Users", "C:\\Users\\me", "C:\\Users\\me\\repo-A"}
        self.patch(_fake_os("nt", ntpath, dirs))
        self.assertEqual(ident._cwd_from_slug("C--Users-me-repo-A"), "C:\\Users\\me\\repo-A")

    def test_windows_non_ascii_folder_is_not_its_parent(self):
        self.patch(_fake_os("nt", ntpath, {"C:\\Users", "C:\\Users\\me"}))
        self.assertEqual(ident._cwd_from_slug("C--Users-me---"), "")

    def test_drive_shape_off_windows_is_unknown(self):
        self.patch(_fake_os("posix", posixpath, {"/C", "/C/Users"}))
        self.assertEqual(ident._cwd_from_slug("C--Users"), "")

    def test_lost_parts_are_unknown_not_another_folder(self):
        self.patch(_fake_os("posix", posixpath, {"/home", "/home/me", "/home/me/repo"}))
        self.assertEqual(ident._cwd_from_slug("-home-me----"), "")        # /home/me/<non-ASCII name>
        self.assertEqual(ident._cwd_from_slug("-home-me----repo"), "")    # /home/me/<non-ASCII name>/repo
        self.assertEqual(ident._cwd_from_slug("-home-me--repo"), "")      # /home/me/.repo
        self.assertEqual(ident._cwd_from_slug("-home-me"), "/home/me")

    def test_posix_unchanged(self):
        self.patch(_fake_os("posix", posixpath, {"/home", "/home/me", "/home/me/bot-A"}))
        self.assertEqual(ident._cwd_from_slug("-home-me-bot-A"), "/home/me/bot-A")


class HomeCwd(unittest.TestCase):
    def home(self, dirname, *cwds, dirs=(), name="posix", mod=posixpath):
        with mock.patch.object(ident, "os", _fake_os(name, mod, {"/w"} | set(dirs))):
            return ident._home_cwd(dirname, *cwds)

    def test_subfolder_gives_the_start_folder(self):
        for n in ("my.app", "my_app", "\ud55c\uae00\uc571", "myapp"):
            x = "/w/" + n
            self.assertEqual(self.home(ident._slug(x), x + "/src", dirs={x, x + "/src"}), x)
            self.assertEqual(self.home(ident._slug(x), x + "/src"), x)      # folder gone from disk

    def test_sibling_with_a_dash_is_not_taken(self):
        self.assertEqual(self.home("-w-my-app", "/w/my.app/src", dirs={"/w/my.app", "/w/my-app"}), "/w/my.app")

    def test_cwd_outside_uses_the_slug(self):
        self.assertEqual(self.home("-w-my-app", "/other/x", dirs={"/w/my-app"}), "/w/my-app")

    def test_nothing_restorable(self):
        self.assertEqual(self.home("-w-gone", "", "/other/x", "/z"), "/other/x")
        self.assertEqual(self.home("-w-gone", None), "")
        self.assertEqual(self.home("", "rel/x"), "rel/x")

    def test_windows_paths(self):
        x = "C:\\Users\\me\\my.app"
        self.assertEqual(self.home("C--Users-me-my-app", x + "\\src", name="nt", mod=ntpath), x)
        self.assertEqual(self.home("D--x", x, name="nt", mod=ntpath), x)     # stops at the drive root


class SessionInNonAsciiFolder(unittest.TestCase):
    def test_transcript_cwd_is_used(self):
        self.check("/home/me/\ud55c\uae00", "")

    def test_cd_into_a_subfolder(self):
        for n in ("my.app", "my_app", "\ud55c\uae00\uc571", "myapp"):
            self.check("/home/me/" + n, "/src")

    def check(self, cwd, sub):
        root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, root)
        folder = os.path.join(root, "projects", ident._slug(cwd))
        os.makedirs(folder)
        fp = os.path.join(folder, "s1.jsonl")
        with open(fp, "w", encoding="utf-8") as f:
            f.write(json.dumps({"type": "assistant", "sessionId": "s1", "cwd": cwd + sub,
                                "timestamp": "2026-09-24T00:58:18.937Z",
                                "message": {"content": [{"type": "text", "text": "x"}]}}) + "\n")
        fake = _fake_os("posix", posixpath, {"/home", "/home/me", cwd, cwd + sub})   # the parent exists: the wrong answer is on offer
        with mock.patch.object(ident, "os", fake), mock.patch.object(parse, "_running_bg", lambda fp: ([], [], [])):
            self.assertEqual(parse._parse_transcript(fp)["cwd"], cwd)


if __name__ == "__main__":
    unittest.main()
