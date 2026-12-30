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
    path = types.SimpleNamespace(join=mod.join, isdir=lambda p: p in dirs)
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


class SessionInNonAsciiFolder(unittest.TestCase):
    def test_transcript_cwd_is_used(self):
        root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, root)
        cwd = "/home/me/\ud55c\uae00"
        folder = os.path.join(root, "projects", ident._slug(cwd))
        os.makedirs(folder)
        fp = os.path.join(folder, "s1.jsonl")
        with open(fp, "w", encoding="utf-8") as f:
            f.write(json.dumps({"type": "assistant", "sessionId": "s1", "cwd": cwd,
                                "timestamp": "2026-09-24T00:58:18.937Z",
                                "message": {"content": [{"type": "text", "text": "x"}]}}) + "\n")
        fake = _fake_os("posix", posixpath, {"/home", "/home/me", cwd})   # the parent exists: the wrong answer is on offer
        with mock.patch.object(ident, "os", fake), mock.patch.object(parse, "_running_bg", lambda fp: ([], [], [])):
            self.assertEqual(parse._parse_transcript(fp)["cwd"], cwd)


if __name__ == "__main__":
    unittest.main()
