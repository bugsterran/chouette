"""structure_cache: the disk cache name follows the language plug-in files; structure_file reports a plug-in preview."""
import os
import shutil
import tempfile
import unittest
from unittest import mock

from tests._load import chouette

PL = chouette("structure_plug")
SC = chouette("structure_cache")
T = chouette("structure_tree")


class PlugSig(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="chouette-plugsig-")
        self.addCleanup(shutil.rmtree, self.d, ignore_errors=True)
        self.cache = os.path.join(self.d, "cache")
        for p in (mock.patch.object(PL, "PLUG_DIR", self.d), mock.patch.object(SC, "STRUCT_DISK_DIR", self.cache)):
            p.start()
            self.addCleanup(p.stop)
        self.put("structure_lang_zz.py", "A = 1\n")
        self.put("structure_lex.py", "L = 1\n")

    def put(self, name, text):
        with open(os.path.join(self.d, name), "w", encoding="utf-8") as f:
            f.write(text)

    def restart(self):
        """What a new process computes at import."""
        p = mock.patch.object(SC, "STRUCT_PLUG_SIG", SC._struct_plug_sig())
        p.start()
        self.addCleanup(p.stop)

    def test_plugin_bytes_key_the_disk_cache(self):
        self.restart()
        self.assertTrue(SC._struct_disk_write("out", "k", {"n": 1}))
        self.restart()
        self.assertEqual(SC._struct_disk_read("out", "k"), {"n": 1})               # same bytes: hit
        self.put("other.py", "x\n")
        self.restart()
        self.assertEqual(SC._struct_disk_read("out", "k"), {"n": 1})               # not a plug-in file
        for name, text in (("structure_lang_zz.py", "A = 2\n"), ("structure_lang_new.py", ""),
                           ("structure_lex.py", "L = 2\n"), ("structure_c_util.py", "C = 1\n")):
            self.restart()
            SC._struct_disk_write("out", "k", {"n": 1})
            self.put(name, text)
            self.assertIsNotNone(SC._struct_disk_read("out", "k"), name)           # this process still runs the old code
            self.restart()
            self.assertIsNone(SC._struct_disk_read("out", "k"), name)

    def test_rules_ver_still_keys_and_prune_finds_the_files(self):
        self.restart()
        SC._struct_disk_write("out", "k", 1)
        with mock.patch.object(SC, "STRUCT_RULES_VER", -1):
            self.assertIsNone(SC._struct_disk_read("out", "k"))
        self.assertEqual(len(os.listdir(self.cache)), 1)
        with mock.patch.object(SC, "STRUCT_DISK_MAX_MB", 0):
            SC._struct_disk_prune()
        self.assertEqual(os.listdir(self.cache), [])


class PrevFlag(unittest.TestCase):
    def test_file_reply_says_whether_a_preview_exists(self):
        d = os.path.realpath(tempfile.mkdtemp(prefix="chouette-prevflag-"))
        self.addCleanup(shutil.rmtree, d, ignore_errors=True)
        for n in ("a.zz", "A.ZZ2", "b.py"):
            with open(os.path.join(d, n), "w", encoding="utf-8") as f:
                f.write("x\n")
        fn = lambda *a: None
        with mock.patch.dict(PL.LANGS, clear=True), mock.patch.object(T, "_root_or_err", lambda p: (d, None)), \
                mock.patch.object(T, "_claude_dirs", lambda: set()), mock.patch.dict(T._tree_cache, clear=True):
            PL.lang_register("zz", {"exts": (".zz", ".zz2"), "preview": {"render": fn, "mock": fn}})
            got = [T.structure_file(d, n).get("prev") for n in ("a.zz", "A.ZZ2", "b.py")]
        self.assertEqual(got, [True, True, None])


if __name__ == "__main__":
    unittest.main()
