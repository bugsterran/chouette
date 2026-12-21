"""R1-R4 server: chouette/structure_blame.py blame() + file_hist.edits_after on temp dirs only.
Patched on structure_blame: `_git_run_capped`/`_git_run` (no git runs); on structure_tree: `_struct_src_root`,
`_claude_dirs`, `_tree_get`, `_st_get`; file_hist's store is reset in place. No live files, clock or network."""
import hashlib
import os
import shutil
import subprocess
import tempfile
import unittest
from unittest import mock
from urllib.parse import urlparse

from tests._load import chouette, load

SB = chouette("structure_blame")
ST = chouette("structure_tree")
FH = chouette("file_hist")
RS = chouette("routes_struct")
NOW = 1_790_000_000.0
H1, H2, Z = "a1" * 20, "b2" * 20, "0" * 40
SID = "11112222-3333-4444-5555-666677778888"
ROW_KEYS = {"sid8", "main", "agent", "desc", "model", "t"}


def inc(*entries):
    """Canned `blame --incremental` output: (sha, final, count, header dict | None)."""
    out = []
    for sha, final, cnt, hd in entries:
        out.append("%s %d %d %d" % (sha, final, final, cnt))
        if hd:
            out += ["author " + hd["a"], "author-mail <dev@example.invalid>", "author-time %d" % hd["t"],
                    "author-tz +0000", "committer X", "committer-mail <c@example.invalid>", "committer-time 1",
                    "committer-tz +0000", "summary " + hd["s"], "boundary"]
        out.append("filename f.py")
    return "\n".join(out) + "\n"


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="chouette-blame-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.root = os.path.join(self.tmp, "proj")
        os.makedirs(self.root)
        os.makedirs(os.path.join(self.tmp, "claude"))
        self.keep, self.git, self.smap = set(), True, {}
        self.calls, self.log_calls = [], []
        self.out = ""
        self.raise_ = None

        def capped(cwd, args, timeout, cap, wait=None):
            self.calls.append(list(args))
            if self.raise_:
                raise self.raise_
            return self.out, len(self.out)

        def run(cwd, args, timeout, wait=None):
            self.log_calls.append(list(args))
            return subprocess.CompletedProcess(args, 0, "%d\n" % int(NOW - 3600), "")

        roots = lambda p: (os.path.realpath(p) if p and os.path.realpath(p) == self.root else "")
        pats = [mock.patch.object(ST, "_struct_src_root", roots),
                mock.patch.object(ST, "_claude_dirs", lambda: {os.path.join(self.tmp, "claude")}),
                mock.patch.object(ST, "_tree_get", lambda r: (([], self.keep, self.git, False), True)),
                mock.patch.object(ST, "_st_get", lambda r: (self.smap, ()) if self.git else None),
                mock.patch.object(SB, "_git_run_capped", capped),
                mock.patch.object(SB, "_git_run", run)]
        for p in pats:
            p.start()
            self.addCleanup(p.stop)
        self.fh_reset()
        self.addCleanup(self.fh_reset)
        SB._BL_CACHE.clear()
        self.addCleanup(SB._BL_CACHE.clear)

    def fh_reset(self):
        FH._FH.clear()
        FH._FH.update(FH._fresh())
        FH._FH["loaded"], FH._FH["partial"] = True, False

    def rec(self, p, t, sid=SID, aid="main", agent="", desc="", model="opus"):
        with FH._FH_LOCK:
            FH._add(p, (t, sid, aid, agent, desc, model, "", FH._key(p, t, sid, aid)))

    def put(self, rel, data, listed=True):
        fp = os.path.join(self.root, rel)
        os.makedirs(os.path.dirname(fp), exist_ok=True)
        with open(fp, "wb") as f:
            f.write(data)
        if listed:
            self.keep.add(rel)
        return fp

    def blame(self, rel, path=None):
        return SB.blame(path or self.root, rel, now=NOW)


class Parse(Base):
    def test_R1_incremental_to_commits_and_ranges(self):
        self.put("f.py", b"a\nb\nc\nd\n")
        self.out = inc((H1, 1, 1, {"a": "Ann", "t": 1700000000, "s": "first subj"}), (H2, 2, 2, {"a": "Bo", "t": 1700000100, "s": "two"}),
                       (H1, 4, 1, None))
        r = self.blame("f.py")
        self.assertTrue(r["ok"])
        self.assertEqual(r["ranges"], [[1, 1, H1[:12]], [2, 2, H2[:12]], [4, 1, H1[:12]]])
        self.assertEqual(r["commits"][H1[:12]], {"a": "Ann", "t": 1700000000, "s": "first subj"})
        self.assertEqual(set(r["commits"][H2[:12]]), {"a", "t", "s"})
        self.assertNotIn("example.invalid", repr(r))                  # author-mail parsed and dropped
        self.assertEqual(r["sha"], hashlib.sha256(b"a\nb\nc\nd\n").hexdigest())
        self.assertEqual((r["n"], r["file"], r["path"]), (4, "f.py", self.root))
        self.assertEqual(r["wt"], {"since": None, "partial": False, "sessions": []})
        self.assertEqual(self.log_calls, [])                           # no uncommitted line: no log call

    def test_R1_caps_author_and_subject(self):
        self.put("f.py", b"a")
        self.out = inc((H1, 1, 1, {"a": "A" * 300, "t": 5, "s": "S" * 900}))
        c = self.blame("f.py")["commits"][H1[:12]]
        self.assertEqual((len(c["a"]), len(c["s"])), (SB.BLAME_AUTHOR_MAX, SB.BLAME_SUBJ_MAX))


class Uncommitted(Base):
    def test_R2_zero_sha_is_empty_range_with_sessions(self):
        fp = self.put("f.py", b"a\nb\n")
        self.out = inc((H1, 1, 1, {"a": "Ann", "t": 1, "s": "s"}), (Z, 2, 1, {"a": "Not Committed Yet", "t": 9, "s": "v"}))
        self.rec(fp, NOW - 60, model="opus")
        self.rec(fp, NOW - 7200)                                        # before the last commit: not listed
        r = self.blame("f.py")
        self.assertEqual(r["ranges"], [[1, 1, H1[:12]], [2, 1, ""]])
        self.assertNotIn("", r["commits"])
        self.assertEqual(r["wt"]["since"], int(NOW - 3600))
        self.assertEqual(len(r["wt"]["sessions"]), 1)
        self.assertEqual(set(r["wt"]["sessions"][0]), ROW_KEYS)
        self.assertTrue(r["wt"]["sessions"][0]["main"])
        self.assertIn(":(literal)f.py", self.log_calls[0])

    def test_R2_untracked_skips_blame(self):
        self.put("new.py", b"x\ny\nz\n")
        self.smap = {"new.py": "A"}
        r = self.blame("new.py")
        self.assertEqual((r["ranges"], r["untracked"], r["wt"]["since"]), ([[1, 3, ""]], True, 0))
        self.assertEqual(self.calls, [])
        self.assertEqual(r["wt"]["sessions"], [])                       # none recorded -> empty list, not unknown


class EditsAfter(Base):
    def test_R2_after_since_dedupe_cap_redact_partial(self):
        fp = os.path.join(self.root, "f.py")
        self.rec(fp, NOW - 500, aid="a1", agent="impl", desc="old run")
        self.rec(fp, NOW - 100, aid="a1", agent="impl", desc="fix API_TOKEN=abcdefgh123")   # same (sid, aid): newest kept
        for i in range(6):
            self.rec(fp, NOW - 200 - i, sid="s%d" % i, aid="main")
        self.rec(fp, NOW - 5000, sid="early")                          # before since
        self.rec(os.path.join(self.root, "g.py"), NOW - 10, sid="other")
        FH._FH["partial"] = True
        rows, partial = FH.edits_after(fp, NOW - 1000, now=NOW, limit=5)
        self.assertTrue(partial)
        self.assertEqual(len(rows), 5)
        self.assertEqual([r["t"] for r in rows], sorted((r["t"] for r in rows), reverse=True))
        self.assertEqual(rows[0]["desc"], "fix API_TOKEN=•••")
        self.assertEqual((rows[0]["agent"], rows[0]["main"]), ("impl", False))
        self.assertTrue(all(set(r) == ROW_KEYS for r in rows))
        self.assertNotIn("early", repr(rows))
        self.assertEqual(len(FH.edits_after(fp, None, now=NOW, limit=50)[0]), 8)   # since unknown: 7-day window

    def test_R2_symlinked_root(self):
        real = os.path.join(self.tmp, "real")
        os.makedirs(real)
        with open(os.path.join(real, "f.py"), "w", encoding="utf-8") as f:
            f.write("x")
        link = os.path.join(self.tmp, "link")
        os.symlink(real, link)
        self.rec(os.path.join(link, "f.py"), NOW - 10)
        rows, _p = FH.edits_after(os.path.join(real, "f.py"), 0, now=NOW)
        self.assertEqual(len(rows), 1)


class Refuse(Base):
    def test_R3_paths_refused_without_spawn(self):
        self.put("f.py", b"a\n")
        other = os.path.join(self.tmp, "other")
        os.makedirs(other)
        self.assertEqual(SB.blame(other, "f.py", now=NOW)["why"], "root")
        self.assertEqual(self.blame("../x")["why"], "path")
        self.assertEqual(self.blame(os.path.join(self.root, "f.py"))["why"], "path")
        self.assertEqual(self.blame("a.jsonl")["why"], "path")
        self.put("unlisted.py", b"a\n", listed=False)
        self.assertEqual(self.blame("unlisted.py")["why"], "list")
        self.put(".env", b"K=v\n")
        self.assertEqual(self.blame(".env")["why"], "secret")
        self.put("k.txt", b"-----BEGIN RSA PRIVATE KEY-----\n")
        self.assertEqual(self.blame("k.txt")["why"], "secret")
        self.assertEqual(self.calls, [])

    def test_R3_dash_name_after_double_dash(self):
        self.put("-rf.py", b"a\n")
        self.out = inc((H1, 1, 1, {"a": "A", "t": 1, "s": "s"}))
        self.assertTrue(self.blame("-rf.py")["ok"])
        a = self.calls[0]
        self.assertLess(a.index("--"), a.index("-rf.py"))
        self.assertIn("blame.ignoreRevsFile=", a)
        self.assertIn("--no-textconv", a)

    def test_R3_bin_big_link_nogit(self):
        self.put("b.dat", b"ab\x00cd")
        self.assertEqual(self.blame("b.dat")["why"], "bin")
        with mock.patch.object(ST, "FILE_MAX_BYTES", 4):
            self.put("big.py", b"0123456789")
            self.assertEqual(self.blame("big.py")["why"], "big")
        self.put("t.py", b"a\n")
        os.symlink(os.path.join(self.root, "t.py"), os.path.join(self.root, "l.py"))
        self.keep.add("l.py")
        self.assertEqual(self.blame("l.py")["why"], "link")
        self.git = False
        self.assertEqual(self.blame("t.py")["why"], "nogit")
        self.assertEqual(self.calls, [])

    def test_R3_timeout_failure_and_output_cap(self):
        self.put("f.py", b"a\nb\n")
        self.raise_ = subprocess.TimeoutExpired(["git"], 8)
        self.assertEqual(self.blame("f.py"), {"ok": False, "why": "timeout"})
        self.raise_ = None
        self.out = ""                                                   # failed blame prints nothing: unknown, not uncommitted
        self.assertEqual(self.blame("f.py"), {"ok": False, "why": "git"})
        self.out = inc((H1, 1, 1, {"a": "A", "t": 1, "s": "s"}))        # covers 1 of 2 lines
        self.assertEqual(self.blame("f.py")["why"], "git")
        with mock.patch.object(SB, "BLAME_OUT_MAX", 10):
            self.out = inc((H1, 1, 2, {"a": "A", "t": 1, "s": "s"}))
            self.assertEqual(self.blame("f.py")["why"], "big")


class Cache(Base):
    def test_R3_cache_by_content_sha(self):
        self.put("f.py", b"a\n")
        self.out = inc((H1, 1, 1, {"a": "A", "t": 1, "s": "s"}))
        r1, r2 = self.blame("f.py"), self.blame("f.py")
        self.assertEqual(len(self.calls), 1)
        self.assertEqual(r1, r2)
        self.put("f.py", b"b\n")
        r3 = self.blame("f.py")
        self.assertEqual(len(self.calls), 2)
        self.assertNotEqual(r3["sha"], r1["sha"])


class Route(unittest.TestCase):
    def test_R3_route_and_demo(self):
        cs = load()
        self.assertIs(cs.Handler._GET_ROUTES["/api/structure/blame"], RS._StructRoutes._g_structure_blame)
        demo, dh = chouette("demo"), chouette("demo_http")
        w = demo.World(anchor=int(NOW), page_build="abc123def456", now=int(NOW))
        code, out = dh.respond(w, "/api/structure/blame", urlparse("/api/structure/blame?path=/x&file=a.py"))
        self.assertEqual((code, out), (200, {"ok": False, "why": "demo"}))


if __name__ == "__main__":
    unittest.main()
