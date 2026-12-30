"""structure_plug: language plug-in registry, sorted loading and treemap dispatch."""
import importlib.util
import os
import re
import shutil
import tempfile
import unittest
from unittest import mock

from tests._load import chouette

PL = chouette("structure_plug")
LG = chouette("structure_lang")
SC = chouette("structure_scan")


def fresh_scan():
    """structure_scan executed again as a private module: its import-time values are built from the current LANGS."""
    sp = importlib.util.spec_from_file_location("structure_scan_fresh", SC.__file__)
    m = importlib.util.module_from_spec(sp)
    sp.loader.exec_module(m)
    return m


class Registry(unittest.TestCase):
    def test_key_errors(self):
        with mock.patch.dict(PL.LANGS, clear=True):
            with self.assertRaises(ValueError):
                PL.lang_register("x", {"exts": (".x",), "parse": None})
            with self.assertRaises(ValueError):
                PL.lang_register("x", {"lang": "x"})                  # no exts
            with self.assertRaises(ValueError):
                PL.lang_register("x", {"exts": ("x",)})               # ext without the dot
            self.assertEqual(PL.LANGS, {})
            s = PL.lang_register("x", {"exts": (".x", ".xy"), "test": r"_t\.x$", "skip": ("gen*",),
                                       "gen": lambda rel: rel.endswith(".g.x"), "test_dirs": ("Specs",)})
            PL.lang_register("y", {"exts": (".y", ".x")})
            self.assertEqual(PL.plug_exts(), (".x", ".xy", ".y"))
            self.assertIs(PL.lang_for("a/b.xy"), s)
            self.assertTrue(PL.plug_is_test("a/b_t.x"))
            self.assertTrue(PL.plug_is_test("specs/b.x"))              # dir names, case-insensitive
            self.assertFalse(PL.plug_is_test("a/b.y"))
            self.assertTrue(PL.plug_skip("generated/b.x"))
            self.assertTrue(PL.plug_skip("a/b.g.x"))
            self.assertFalse(PL.plug_skip("a/b.x"))
            self.assertFalse(PL.plug_skip("generated/b.py"))           # other exts untouched


class Preview(unittest.TestCase):
    def test_r5_preview_key_validation(self):
        f = lambda *a: None
        with mock.patch.dict(PL.LANGS, clear=True):
            for bad in ({"render": f}, {"render": f, "mock": 1}, {"render": f, "mock": f, "label": 3},
                        {"render": f, "mock": f, "extra": f}, [f, f]):
                with self.assertRaises(ValueError, msg=repr(bad)):
                    PL.lang_register("t", {"exts": (".t",), "preview": bad})
            PL.lang_register("n", {"exts": (".n",)})
            s = PL.lang_register("t", {"exts": (".t",), "preview": {"render": f, "mock": f, "label": "T"}})
            self.assertIs(PL.plug_preview("a/b.t"), s["preview"])
            self.assertIsNone(PL.plug_preview("a/b.n"))
            self.assertIsNone(PL.plug_preview("a/b.py"))


class Load(unittest.TestCase):
    def test_sorted_glob_and_broken_module(self):
        d = tempfile.mkdtemp()
        try:
            for n in ("structure_lang_b.py", "structure_lang_a.py", "structure_lang_bad.py", "structure_lang.py",
                      "other_lang_c.py"):
                open(os.path.join(d, n), "w", encoding="utf-8").close()
            seen, warned = [], []

            def imp(mod):
                seen.append(mod)
                if mod.endswith("_bad"):
                    raise SyntaxError("x")
            with mock.patch.object(PL, "PLUG_DIR", d), mock.patch.object(PL, "_import", imp), \
                    mock.patch.object(PL, "_loaded", []), \
                    mock.patch.object(PL, "warn_once", lambda k, m, **kw: warned.append(k)):
                got = PL.plug_load()
                PL.plug_load()                                         # once each
            want = ["chouette.structure_lang_a", "chouette.structure_lang_b", "chouette.structure_lang_bad"]
            self.assertEqual(seen, want)
            self.assertEqual(got, want)
            self.assertEqual(warned, ["plug:chouette.structure_lang_bad"])
        finally:
            shutil.rmtree(d)


class TestPattern(unittest.TestCase):
    def test_pattern_stays_in_its_own_language(self):
        for pat in (r"(?i)test\.zz$", r"(?i)spec", r"late", re.compile("LATE", re.I)):      # inline flag · no extension
            with mock.patch.dict(PL.LANGS, clear=True):
                PL.lang_register("zz", {"exts": (".zz",), "test": pat})
                m = fresh_scan()
                self.assertFalse(m._struct_is_test("src/latest.java"), pat)
                self.assertFalse(m._struct_is_test("src/inspect.py"), pat)
                self.assertTrue(m._struct_is_test("src/AppTest.java"), pat)
                self.assertTrue(m._struct_is_test("src/latespec_test.zz"), pat)

    def test_invalid_pattern_skips_only_that_plugin(self):
        d = tempfile.mkdtemp()
        try:
            for n in ("structure_lang_bad.py", "structure_lang_ok.py"):
                open(os.path.join(d, n), "w", encoding="utf-8").close()
            warned = []

            def imp(mod):
                x = mod.rsplit("_", 1)[1]
                PL.lang_register(x, {"exts": ("." + x,), "test": "(" if x == "bad" else r"_t\.ok$"})
            with mock.patch.dict(PL.LANGS, clear=True), mock.patch.object(PL, "PLUG_DIR", d), \
                    mock.patch.object(PL, "_import", imp), mock.patch.object(PL, "_loaded", []), \
                    mock.patch.object(PL, "warn_once", lambda k, m, **kw: warned.append(k)):
                m = fresh_scan()                                       # runs plug_load() at import, as the viewer does
                self.assertEqual(list(PL.LANGS), ["ok"])
                self.assertTrue(m._struct_is_test("a_t.ok"))
            self.assertEqual(warned, ["plug:chouette.structure_lang_bad"])
        finally:
            shutil.rmtree(d)


class Dispatch(unittest.TestCase):
    def test_bad_rows_skip_only_their_file(self):
        row = {"name": "f", "line": 1, "lines": 1, "h": "x"}
        no_h = dict((k, v) for k, v in row.items() if k != "h")
        bads = [[row, no_h], ["f", "g"], [dict(row, lines="3")], [dict(row, name=None)], {"f": 1}, 5]
        for i, bad in enumerate(bads):
            warned = []
            with mock.patch.dict(PL.LANGS, clear=True), mock.patch.dict(SC._struct_file_cache, clear=True), \
                    mock.patch.object(PL, "warn_once", lambda k, m, **kw: warned.append((k, kw["vars"]["mod"]))):
                PL.lang_register("zz", {"exts": (".zz",), "scan": lambda src: bad})
                PL.lang_register("yy", {"exts": (".yy",), "scan": lambda src: iter([dict(row)])})     # any iterable
                got = SC._struct_build([("a.zz", b"x\n"), ("b.yy", b"x\n"), ("c.py", b"def g():\n    pass\n")])
                self.assertEqual([(f["file"], f["name"]) for f in got[1]], [("b.yy", "f"), ("c.py", "g")], bad)
                self.assertEqual((got[3], got[4]), (3, 1), bad)        # 3 files, 1 skipped
                self.assertTrue(SC._struct_group(got[0], got[1], False, {})["areas"])
            self.assertEqual(warned, [("plug:row:zz", "zz")], bad)

    def test_scan(self):
        with mock.patch.dict(PL.LANGS, clear=True):
            PL.lang_register("zz", {"exts": (".zz",), "lang": lambda rel, src: "zz",
                                    "scan": lambda src: [{"name": "f", "line": 2, "lines": 1, "h": "x"}]})
            n, fns, skip = LG._struct_one_file("a.zz", "ns n\nclass A\n")
            self.assertEqual((n, skip), (3, 0))
            self.assertEqual(fns, [{"name": "f", "line": 2, "lines": 1, "h": "x", "lang": "zz", "file": "a.zz"}])
            PL.LANGS["zz"]["scan"] = lambda src: None              # parse failure counts as skipped
            self.assertEqual(LG._struct_one_file("a.zz", "")[1:], ([], 1))
            for k in ("fam", "rel", "calls", "index", "resolve", "imp", "pair"):   # Relations-era keys are refused
                with self.assertRaises(ValueError):
                    PL.lang_register("zz", {"exts": (".zz",), k: None})


if __name__ == "__main__":
    unittest.main()
