"""Evidence line of an older map (chouette/structure_evline.py, GET /api/structure/src?…&base=): the line is followed to the current
file, shown as of the map's commit when it was changed or removed, and said to be unchecked when nothing is certain.
Temp git repos only."""
import difflib
import inspect
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from unittest import mock
from urllib.parse import quote, urlparse

from tests._load import chouette

E = chouette("structure_evline")
S = chouette("structure")
GENV = dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1", GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.invalid",
            GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.invalid")
SRC = ["import os", "", "", "def first(a):", "    if a:", "        return 1", "    return 2", "", "",
       "def second(b):", "    for x in b:", "        use(x)", "    return b", "", "", "def third():", "    go()", "    return 0"]


def text(ls, nl="\n", end=True):
    return (nl.join(ls) + (nl if end else "")).encode("utf-8")


class Repo(unittest.TestCase):
    def setUp(self):
        self.top = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.top, True)
        self.d = os.path.join(self.top, "r")
        os.makedirs(self.d)
        p = mock.patch.object(S, "_struct_src_root", lambda p: self.d if p == "/r" else "")
        p.start()
        self.addCleanup(p.stop)

    def w(self, rel, data):
        fp = os.path.join(self.d, rel)
        os.makedirs(os.path.dirname(fp), exist_ok=True)
        with open(fp, "wb") as f:
            f.write(data if isinstance(data, bytes) else text(data))

    def git(self, *a, **k):
        return subprocess.run(["git"] + list(a), cwd=k.get("cwd", self.d), env=GENV, check=True, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE).stdout.decode().strip()

    def commit(self, files, cwd=None):
        for rel, data in files.items():
            self.w(rel, data)
        cwd = cwd or self.d
        for a in (["init", "-q"], ["add", "-A"], ["commit", "-q", "-m", "fixture"]):
            self.git(*a, cwd=cwd)
        return self.git("rev-parse", "HEAD", cwd=cwd)

    def ev(self, line, base, file="a.py", lines=80):
        r = E.evline_src("/r", file, line, lines, base)
        self.assertTrue(r["ok"], r)
        return r

    def check(self, r, st, line, first):
        self.assertEqual((r["ev"]["st"], r["line"], r["code"].split("\n")[0]), (st, line, first))


class Moved(Repo):
    def test_moved(self):
        c = self.commit({"a.py": SRC})
        r = self.ev(10, c)
        self.check(r, "same", 10, "def second(b):")
        self.assertEqual(r["ev"], {"st": "same", "from": 10, "c": c[:7]})
        self.w("a.py", ["# n%d" % k for k in range(27)] + SRC)
        r = self.ev(10, c)
        self.check(r, "moved", 37, "def second(b):")
        self.assertEqual((r["ev"]["from"], r["file"], r["path"], r["truncated"]), (10, "a.py", self.d, False))
        self.assertEqual((r["total"], r["n"]), (len(SRC) + 28, len(SRC) - 9 + 1))     # as structure_src counts: the piece after the last newline

    def test_block_moved_past_others(self):
        c = self.commit({"a.py": SRC})
        self.w("a.py", SRC[:3] + SRC[9:] + ["", ""] + SRC[3:9])      # first() now stands below third()
        for k in range(4, 8):
            r = self.ev(k, c)
            self.check(r, "moved", k + 11, SRC[k - 1])
        self.w("a.py", ["new()"] + SRC[3:4] + ["other()"] + SRC[9:])   # the def line alone, between new neighbours
        self.check(self.ev(4, c), "unsure", 4, SRC[9])

    def test_crlf_and_final_newline(self):
        c = self.commit({"a.py": SRC})
        self.w("a.py", text(SRC, "\r\n", False))
        self.check(self.ev(12, c), "same", 12, SRC[11] + "\r")

    def test_dirty_tree_at_head(self):
        c = self.commit({"a.py": SRC})
        self.w("a.py", SRC[:3] + ["X = 1", ""] + SRC[3:])
        self.assertEqual(self.git("rev-parse", "HEAD"), c)
        self.check(self.ev(4, c), "moved", 6, SRC[3])
        self.check(self.ev(5, c), "moved", 7, SRC[4])

    def test_second_edit_not_stale(self):
        c = self.commit({"a.py": SRC})
        for n in (1, 5):
            self.w("a.py", ["# n%d" % k for k in range(n)] + SRC)
            self.check(self.ev(16, c), "moved", 16 + n, SRC[15])


class Changed(Repo):
    def test_changed_and_removed(self):
        c = self.commit({"a.py": SRC})
        new = list(SRC)
        new[9] = "def second(b, c):"              # edited
        new += ["", "second(1)", "# def second"]   # the name elsewhere is not an answer
        self.w("a.py", new)
        r = self.ev(10, c)
        self.check(r, "changed", 10, "def second(b):")
        self.assertEqual(r["total"], len(SRC) + 1)
        self.w("a.py", SRC[:9] + SRC[13:])          # removed
        r = self.ev(11, c)
        self.check(r, "changed", 11, "    for x in b:")
        self.assertNotIn("moved", json.dumps(r["ev"]))

    def test_file_gone_and_renamed(self):
        c = self.commit({"a.py": SRC, "b.py": ["x = 1", "y = 2"]})
        os.unlink(os.path.join(self.d, "b.py"))
        r = self.ev(2, c, "b.py")
        self.check(r, "gone", 2, "y = 2")
        os.rename(os.path.join(self.d, "a.py"), os.path.join(self.d, "z.py"))
        r = self.ev(4, c)
        self.check(r, "gone", 4, SRC[3])
        for line, base in ((99, c), (4, "none"), (4, "f" * 40)):      # nothing to show: today's error, never an empty «gone»
            r = E.evline_src("/r", "a.py", line, 80, base)
            self.assertEqual(r, {"ok": False, "msg": "Could not read the file at that point in time."})


class Unsure(Repo):
    def test_repeated_lines_never_guessed(self):
        old = ["int a() {", "  x();", "}", "int b() {", "  y();", "}"]
        c = self.commit({"a.c": old})
        self.w("a.c", old[:3] + ["}"] + old[3:])
        r = self.ev(3, c, "a.c")
        self.check(r, "unsure", 3, "}")
        self.w("a.c", ["int z;", "int y;"] + old)
        self.check(self.ev(3, c, "a.c"), "moved", 5, "}")
        self.assertEqual(E.map_line([b"}"] * 4, [b"}"] * 5, 2)[0], "unsure")

    def test_cannot_compare(self):
        c = self.commit({"a.py": SRC, "n.py": b"a\0b\nc\n", "r.py": b"a\rb\nc\nd\n", "big.py": b"v = 1\n" * (E.EV_LINES_MAX + 1)})
        self.w("a.py", ["# top"] + SRC)
        for base in (c[:12], "none", "", "HEAD", "-" + c[1:], "f" * 40):
            r = self.ev(4, base)
            self.check(r, "unsure", 4, "")
            self.assertEqual(r["ev"]["c"], "f" * 7 if base == "f" * 40 else "")
        self.assertEqual(self.ev(99, c)["ev"]["st"], "unsure")
        for f in ("n.py", "r.py", "big.py"):
            self.w(f, b"new = 1\n" + S._struct_cur_bytes(self.d, f))
            self.assertEqual((self.ev(2, c, f)["ev"]["st"], self.ev(2, c, f)["line"]), ("unsure", 2), f)
        os.rename(os.path.join(self.d, ".git"), os.path.join(self.d, "git-away"))
        self.check(self.ev(4, c), "unsure", 4, "")

    def test_subfolder_project_reads_no_top_file(self):
        with open(os.path.join(self.top, "a.py"), "wb") as f:      # same name one level up, where the repository is
            f.write(text(["other = 1", "other = 2", "other = 3"]))
        c = self.commit({"a.py": SRC}, cwd=self.top)
        for fake in (False, True):
            if fake:
                os.makedirs(os.path.join(self.d, ".git"))            # an empty .git folder is skipped by git as well
            r = self.ev(2, c)
            self.check(r, "unsure", 2, "")
            self.assertNotIn("other", r["code"])

    def test_damaged_git_in_a_subfolder(self):
        with open(os.path.join(self.top, "a.py"), "wb") as f:
            f.write(text(["other = 1", "other = 2", "other = 3"]))
        c = self.commit({"a.py": SRC}, cwd=self.top)
        self.w(".git/HEAD", ["ref: refs/heads/x"])             # git skips it and uses the repository one level up
        self.w("a.py", ["# top"] + SRC)
        r = self.ev(4, c)
        self.check(r, "moved", 5, SRC[3])                     # this folder's own file at C, never the same-named top one
        os.unlink(os.path.join(self.d, "a.py"))
        r = self.ev(2, c)
        self.assertEqual(r["ev"]["st"], "gone")
        self.assertNotIn("other", r["code"])

    def test_link_at_c_is_not_code(self):
        self.w("sub/target.py", SRC)
        for f in ("a.py", "b.py"):
            os.symlink("sub/target.py", os.path.join(self.d, f))
        c = self.commit({})
        for f in ("a.py", "b.py"):
            os.unlink(os.path.join(self.d, f))
        self.w("a.py", SRC)
        r = self.ev(1, c)
        self.check(r, "unsure", 1, SRC[0])
        self.assertNotIn("target.py", json.dumps(r))
        r = E.evline_src("/r", "b.py", 1, 80, c)
        self.assertFalse(r["ok"])
        self.assertNotIn("target.py", json.dumps(r))

    def test_repeated_end_of_a_block_put_in_below(self):
        old = [b"def a():", b"  one()", b"  two()", b"}", b"def z():", b"  nine()"]
        new = [b"def a():", b"  one()", b"  three()", b"}", b"def b():", b"  four()", b"  five()", b"}", b"def z():", b"  nine()"]
        self.assertEqual(E.map_line(old, new, 3), ("unsure", 3))     # only the lower side reaches it, at the end of b()
        twice = [b"def a():", b"  one()", b"}", b"}", b"def z():", b"  nine()"]
        for i in (2, 3):
            self.assertEqual(E.map_line(twice, [b"# top"] + twice, i), ("moved", i + 1))    # both sides reach it

    def test_link_in_the_tree(self):
        self.w("real.py", SRC)
        os.symlink("real.py", os.path.join(self.d, "a.py"))
        self.check(self.ev(1, self.commit({})), "unsure", 1, SRC[0])       # git holds «real.py», not the code

    def test_cp949_bytes(self):
        a, b = b"s = '\xb0\xa1'", b"s = '\xb0\xa2'"          # two syllables, the same text once decoded with replacement
        self.assertEqual(a.decode("utf-8", "replace"), b.decode("utf-8", "replace"))
        c = self.commit({"a.py": b"import os\n" + a + b"\nend()\n"})
        self.w("a.py", b"import os\n" + b + b"\nend()\n")
        self.check(self.ev(2, c), "changed", 2, a.decode("utf-8", "replace"))

    def test_private_key_at_c_not_shown(self):
        mark = "-----BEGIN " + "PRIVATE KEY-----"
        c = self.commit({"a.py": ["import os", 'K = """' + mark, 'abc"""', "go()"], "b.py": [mark, "x"]})
        self.w("a.py", ["import os", "K = load()", "go()"])
        r = self.ev(2, c)
        self.check(r, "unsure", 2, "K = load()")
        self.assertNotIn("PRIVATE", json.dumps(r))
        os.unlink(os.path.join(self.d, "b.py"))
        r = E.evline_src("/r", "b.py", 1, 80, c)
        self.assertFalse(r["ok"])
        self.assertNotIn("PRIVATE", json.dumps(r))

    def test_security_rows_never_get_old_code(self):
        src = ["import os", "import sys", "", 'PASSWORD = "hunter2"', "", "def go():", "    return 1"]
        c = self.commit({"a.py": src, "b.py": src})
        self.w("a.py", src[:3] + ['PASSWORD = os.environ["P"]'] + src[4:])
        os.unlink(os.path.join(self.d, "b.py"))
        self.assertIn("hunter2", self.ev(4, c)["code"])              # a map row: changed, the code as of C
        for line, file in ((4, "a.py"), (4, "b.py"), (1, "b.py")):
            r = E.evline_src("/r", file, line, 80, c, True)
            self.assertNotIn("hunter2", json.dumps(r))
            self.assertEqual(r["ev"]["st"] if r["ok"] else r["msg"], "unsure" if file == "a.py" else "Could not read the file at that point in time.")
        self.w("a.py", ["# top"] + src)
        r = E.evline_src("/r", "a.py", 6, 80, c, True)
        self.check(r, "moved", 7, "def go():")

    def test_xml_at_c_must_be_a_mapper(self):
        c = self.commit({"M.xml": ["<beans>", '<p name="pw" value="s3cret"/>', "</beans>"]})
        self.w("M.xml", ['<mapper namespace="a.M">', "<select/>", "</mapper>"])
        r = self.ev(2, c, "M.xml")
        self.assertEqual(r["ev"]["st"], "unsure")
        self.assertNotIn("s3cret", json.dumps(r))

    def test_time_cap(self):
        def boom(*a, **k):
            raise AssertionError("difflib needs minutes on repeated lines")
        with mock.patch.object(difflib, "SequenceMatcher", boom), mock.patch.object(difflib, "unified_diff", boom):
            self.assertEqual(E.map_line([b"x"] * (E.EV_LINES_MAX - 1), [b"x"] * E.EV_LINES_MAX, 25000), ("unsure", 25000))
        self.assertNotIn("import difflib", inspect.getsource(E))
        self.assertEqual(len(E.split_lines(b"x\n" * E.EV_LINES_MAX)), E.EV_LINES_MAX)
        for n, tail in ((E.EV_LINES_MAX + 1, b""), (E.EV_LINES_MAX, b"x")):
            self.assertIsNone(E.split_lines(b"x\n" * n + tail))


class Guards(Repo):
    def test_guards(self):
        c = self.commit({"a.py": SRC, "long.py": ["v%d = 1" % k for k in range(900)]})
        with open(os.path.join(self.top, "out.py"), "w", encoding="utf-8") as f:
            f.write("outside = 1\n")
        os.symlink(os.path.join(self.top, "out.py"), os.path.join(self.d, "link.py"))
        for path, file, line, lines in (("/r", "../out.py", 1, 80), ("/r", os.path.join(self.d, "a.py"), 1, 80), ("/other", "a.py", 1, 80),
                                        ("/r", "link.py", 1, 80), ("/r", "a.txt", 1, 80), ("/r", "", 1, 80), ("/r", "a.py", "x", 80),
                                        ("/r", "a.py", 1, "x"), ("/r", "M.xml", 1, 80)):
            r = E.evline_src(path, file, line, lines, c)
            self.assertEqual(r, S.structure_src(path, file, line, lines), file)
            self.assertFalse(r["ok"], file)
        r = self.ev(1, c, "long.py", 100000)
        self.assertEqual((r["n"], r["truncated"]), (S.STRUCT_SRC_MAX_LINES, True))
        self.assertEqual(self.ev(-5, c)["line"], 1)
        with mock.patch.object(S, "STRUCT_MAX_BYTES", 50):        # over the size cap on either side
            self.assertFalse(E.evline_src("/r", "a.py", 1, 80, c)["ok"])
            self.w("a.py", ["x = 1"])
            self.check(self.ev(1, c), "unsure", 1, "x = 1")


class Route(Repo):
    def get(self, q):
        RS, out = chouette("routes_struct"), []
        h = type("H", (), {"_raw_json": lambda self, code, o: out.append((code, o))})()
        RS._StructRoutes._g_structure_src(h, urlparse("/api/structure/src?" + q))
        return out[0]

    def test_route_and_demo(self):
        RS = chouette("routes_struct")
        c = self.commit({"a.py": SRC})
        self.w("a.py", ["# top"] + SRC)
        code, r = self.get("path=%s&file=a.py&line=4&lines=3&base=%s" % (quote("/r"), c))
        self.assertEqual((code, r["line"], r["n"], r["ev"]), (200, 5, 3, {"st": "moved", "from": 4, "c": c[:7]}))
        self.assertEqual(sorted(r), ["code", "ev", "file", "line", "n", "ok", "path", "total", "truncated"])
        self.w("a.py", ["# top"] + SRC[:3] + ["def other(a):"] + SRC[4:])
        q = "path=/r&file=a.py&line=4&lines=3&base=" + c
        self.assertEqual([self.get(q + x)[1]["ev"]["st"] for x in ("", "&noold=1")], ["changed", "unsure"])
        self.w("a.py", ["# top"] + SRC)
        with mock.patch.object(RS, "evline_src", side_effect=AssertionError("no base: the plain reader answers")), \
                mock.patch.dict(S._struct_src_cache, clear=True):
            r = self.get("path=/r&file=a.py&line=4&lines=3&src=cur&rev=&at=0")[1]
            self.assertEqual(list(r), ["ok", "path", "file", "src", "rev", "at", "line", "n", "want", "total", "exact", "note", "truncated", "code", "warm"])
            self.assertEqual((r["line"], r["exact"], r["code"]), (4, True, "\n".join((["# top"] + SRC)[3:6])))
            r = self.get("path=/r&file=a.py&line=4&lines=3&src=git&rev=ffffffff&at=0")[1]
            self.assertEqual((r["exact"], r["note"]), (False, "Could not get the source at that point — showing the current file"))

        demo = chouette("demo")
        with mock.patch.object(demo.time, "time", lambda: 1_790_000_600.0):
            w = demo.World(anchor=1_790_000_000)
            get = lambda q: demo.respond(w, "/api/structure/src", urlparse("/api/structure/src?" + q))[1]
            self.demo(get)

    def demo(self, get):
        q = "path=/home/demo/src/shop&file=app/api.py&line=5&lines=80"
        a, b, n = get(q + "&base=" + "a" * 40), get(q + "&base=none"), get(q)
        self.assertEqual((a["line"], a["ev"]), (5, {"st": "same", "from": 5, "c": "aaaaaaa"}))
        self.assertEqual(b["ev"], {"st": "unsure", "from": 5, "c": ""})
        self.assertEqual(a["code"], n["code"])
        self.assertNotIn("ev", n)
        self.assertEqual(sorted(a), ["code", "ev", "file", "line", "n", "ok", "path", "total", "truncated"])


if __name__ == "__main__":
    unittest.main()
