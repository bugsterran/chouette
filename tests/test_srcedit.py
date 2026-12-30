"""R1-R4: chouette/srcedit.py save() on temp dirs only.
Patched on srcedit: `sessions_cached`, `live_cwds`, `_wt_of`, `TRASH_DIR`, `LOG_PATH`; on structure_tree: `_struct_src_root`,
`_claude_dirs`, `_tree_git_ls` (no git runs). The live repo and DATA_DIR are never touched."""
import glob
import hashlib
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from unittest import mock

from tests._live_state import live_state, procs, snapshot, unlisted
from tests._load import chouette

S = chouette("srcedit")
LD = chouette("live_dirs")
T = chouette("structure_tree")
SS = chouette("sessions")
LIVE = S.live_cwds                # the real one; `Base.setUp` patches the name
MARK = "SRCEDIT-MARKER-7f3a"


def sha(b):
    return hashlib.sha256(b).hexdigest()


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="chouette-srcedit-"))
        self.root = os.path.join(self.tmp, "proj")
        self.out = os.path.join(self.tmp, "outside")
        self.trash = os.path.join(self.tmp, "trash")
        self.log = os.path.join(self.tmp, "data", "srcedit.jsonl")
        for d in (self.root, self.out, os.path.join(self.tmp, "claude")):
            os.makedirs(d)
        self.rows = []
        self.listed = None                      # None = walk the tmp root
        T._tree_cache.clear()
        roots = lambda p: (os.path.realpath(p) if p and os.path.realpath(p) == self.root else "")
        pats = [mock.patch.object(T, "_struct_src_root", roots),
                mock.patch.object(T, "_claude_dirs", lambda: {os.path.join(self.tmp, "claude")}),
                mock.patch.object(S, "sessions_cached", lambda **k: (self.rows, True)),
                mock.patch.object(S, "live_cwds", lambda: {}),
                mock.patch.object(S, "_wt_of", lambda c: None),
                mock.patch.object(S, "TRASH_DIR", self.trash),
                mock.patch.object(S, "LOG_PATH", self.log)]
        for p in pats:
            p.start()
            self.addCleanup(p.stop)
        live_state(self, LD.LV)
        self.addCleanup(T._tree_cache.clear)
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def put(self, rel, data, base=None):
        fp = os.path.join(base or self.root, rel)
        os.makedirs(os.path.dirname(fp), exist_ok=True)
        with open(fp, "wb") as f:
            f.write(data)
        return fp

    def raw(self, rel):
        with open(os.path.join(self.root, rel), "rb") as f:
            return f.read()

    def save(self, rel, text, base=None, dry=False):
        T._tree_cache.clear()
        if base is None:
            base = sha(self.raw(rel)) if os.path.isfile(os.path.join(self.root, rel)) else "0" * 64
        return S.save({"path": self.root, "file": rel, "text": text, "base": base, "dry": dry})

    def backups(self):
        return glob.glob(os.path.join(self.trash, "*", "*"))

    def logs(self):
        try:
            with open(self.log, encoding="utf-8") as f:
                return [json.loads(x) for x in f.read().splitlines()]
        except OSError:
            return []


class SaveTest(Base):
    def test_R1_dry_diff_then_write_and_backup(self):
        self.put("a.py", b"one\ntwo\n")
        code, out = self.save("a.py", "one\nTWO\n", dry=True)
        self.assertEqual(code, 200, out)
        self.assertIn("-two\n+TWO\n", out["diff"])
        self.assertEqual((out["base"], out["live"]), (sha(b"one\ntwo\n"), []))
        self.assertNotIn("cut", out)
        self.assertEqual(self.raw("a.py"), b"one\ntwo\n")             # dry writes nothing
        code, out = self.save("a.py", "one\nTWO\n")
        self.assertEqual(code, 200, out)
        self.assertEqual(self.raw("a.py"), b"one\nTWO\n")
        self.assertEqual(out["sha"], sha(b"one\nTWO\n"))
        with open(out["backup"], "rb") as f:
            self.assertEqual(f.read(), b"one\ntwo\n")
        self.assertTrue(os.path.basename(out["backup"]).startswith("srcedit-a.py"))

    def test_R1_crlf_and_bom_kept(self):
        self.put("w.txt", b"\xef\xbb\xbfa\r\nb\r\n")
        code, out = self.save("w.txt", "\ufeffa\nB\n")
        self.assertEqual(code, 200, out)
        self.assertEqual(self.raw("w.txt"), b"\xef\xbb\xbfa\r\nB\r\n")
        self.put("n.txt", b"x\n")
        code, out = self.save("n.txt", "x\ny")                       # no BOM added, LF kept
        self.assertEqual((code, self.raw("n.txt")), (200, b"x\ny"))

    def test_R1_mode_kept_and_no_change_refused(self):
        fp = self.put("run.sh", b"echo 1\n")
        os.chmod(fp, 0o755)
        self.assertEqual(self.save("run.sh", "echo 2\n")[0], 200)
        if os.name != "nt":                                          # Windows has no POSIX mode bits to keep
            self.assertEqual(os.stat(fp).st_mode & 0o777, 0o755)
        self.assertEqual(self.save("run.sh", "echo 2\n")[0], 400)   # same bytes: no write, no backup
        self.assertEqual(len(self.backups()), 1)

    def test_R1_diff_cap_cut(self):
        self.put("big.txt", b"a\n" * 1000)
        with mock.patch.object(S, "SE_DIFF_MAX", 200):
            code, out = self.save("big.txt", "b\n" * 1000, dry=True)
        self.assertEqual(code, 200)
        self.assertTrue(out["cut"])
        self.assertLessEqual(len(out["diff"].encode("utf-8")), 200)

    def test_R2_changed_on_disk_409(self):
        self.put("a.py", b"v1\n")
        base = sha(b"v1\n")
        self.put("a.py", b"v2 from an editor\n")
        for dry in (True, False):
            code, out = self.save("a.py", "mine\n", base=base, dry=dry)
            self.assertEqual((code, out.get("changed")), (409, True))
        self.assertEqual(self.raw("a.py"), b"v2 from an editor\n")
        self.assertEqual(self.backups(), [])

    def test_R2_changed_between_check_and_replace(self):
        self.put("a.py", b"v1\n")
        real = S._read_old
        calls = []

        def late(fp):
            calls.append(fp)
            if len(calls) == 2:                                       # the re-read inside _write
                with open(fp, "wb") as f:
                    f.write(b"raced\n")
            return real(fp)
        with mock.patch.object(S, "_read_old", late):
            code, out = self.save("a.py", "mine\n")
        self.assertEqual((code, out.get("changed")), (409, True))
        self.assertEqual(self.raw("a.py"), b"raced\n")
        self.assertEqual([p for p in os.listdir(self.root) if "chouette-tmp" in p], [])

    def test_R3_live_session_busy(self):
        self.put("a.py", b"x\n")
        self.rows = [{"sid": "s1", "mbox": "m1", "project": "proj", "state": "idle", "cwd": os.path.join(self.root, "sub")}]
        code, out = self.save("a.py", "y\n", dry=True)
        self.assertEqual((code, out["live"]), (200, [{"sid": "s1", "mbox": "m1", "project": "proj"}]))
        code, out = self.save("a.py", "y\n")
        self.assertEqual((code, out["busy"]), (409, True))
        self.rows = [{"sid": "s2", "state": "unknown", "cwd": self.tmp}]     # a parent folder covers the root too
        self.assertEqual(self.save("a.py", "y\n")[1].get("busy"), True)
        self.rows = [{"sid": "s3", "state": "done", "cwd": self.root}]       # ended rows do not block
        self.assertEqual(self.save("a.py", "y\n")[0], 200)

    def test_R3_session_under_another_spelling_busy(self):
        self.put("a.py", b"x\n")
        os.makedirs(os.path.join(self.root, "sub"))
        d, name = os.path.split(self.root)
        case = os.path.join(d, name.swapcase())              # one folder, two names: a disk that ignores letter case
        link = os.path.join(self.tmp, "alias")               # the same on any disk
        try:
            os.symlink(self.root, link, target_is_directory=True)
        except OSError:
            link = ""                                        # Windows without the privilege
        names = [x for x in (case, link) if x and os.path.exists(x)]
        if not names:
            self.skipTest("one spelling only")
        for n in names:
            for sub in ("", "sub", "gone"):
                f = os.path.join(n, sub) if sub else n
                with self.subTest(folder=f):
                    self.rows = [{"sid": "s1", "state": "idle", "wt": {"root": f}}]
                    self.assertEqual(self.save("a.py", "y\n")[1].get("busy"), True)
                    self.rows = []
                    with mock.patch.object(S, "live_cwds", lambda: {f: 1}), mock.patch.object(S, "_wt_of", lambda c: {"root": f}):
                        self.assertEqual(self.save("a.py", "y\n")[1].get("busy"), True)
        self.assertEqual(self.raw("a.py"), b"x\n")

    def test_R3_folder_identity_unknown_busy_and_gone_or_other_folder_free(self):
        self.put("a.py", b"x\n")
        self.rows = [{"sid": "s1", "state": "idle", "cwd": self.out}]
        with mock.patch.object(S, "_folder_id", mock.Mock(side_effect=PermissionError("no"))):
            self.assertEqual(self.save("a.py", "y\n")[1]["busy"], None)
        self.rows += [{"sid": "s2", "state": "idle", "cwd": os.path.join(self.tmp, "gone", "deep")}]
        self.assertEqual(self.save("a.py", "y\n")[0], 200)   # a sibling folder and a deleted one do not block

    def test_R3_session_elsewhere_in_the_repo_above_busy(self):
        self.put("a.py", b"x\n")                             # the edited root is a subfolder of the repo `tmp`
        for d in (self.tmp, os.path.join(self.tmp, "nested")):
            subprocess.run(["git", "init", "-q", d], check=True, capture_output=True)
        broken, plain = os.path.join(self.tmp, "broken"), os.path.join(self.tmp, "plain")
        os.makedirs(os.path.join(broken, ".git"))            # git walks past an empty `.git`
        os.makedirs(plain)
        out = os.path.realpath(tempfile.mkdtemp(prefix="chouette-srcedit-out-"))
        self.addCleanup(shutil.rmtree, out, True)
        link = os.path.join(out, "link")
        try:
            os.symlink(plain, link, target_is_directory=True)
        except OSError:
            link = ""                                        # Windows without the privilege
        for f in [x for x in (broken, link) if x]:
            for rows, cw in (([{"sid": "s1", "state": "idle", "cwd": f}], {}), ([], {f: 1}),
                             ([{"sid": "s1", "state": "idle", "wt": {"root": f}}], {}),
                             ([{"sid": "s1", "state": "idle", "repos": [f]}], {})):
                with self.subTest(folder=f, rows=rows, cw=cw):
                    self.rows = rows
                    with mock.patch.object(S, "live_cwds", lambda: cw):
                        self.assertEqual(self.save("a.py", "y\n")[1].get("busy"), True)
        self.assertEqual(self.raw("a.py"), b"x\n")
        self.rows = [{"sid": "s1", "state": "idle", "cwd": os.path.join(self.tmp, "nested")}]
        self.assertEqual(self.save("a.py", "y\n")[0], 200)   # a repo of its own

    def test_R3_unknown_liveness_busy_null(self):
        self.put("a.py", b"x\n")

        def boom(**k):
            raise OSError("ps failed")
        with mock.patch.object(S, "sessions_cached", boom):
            code, out = self.save("a.py", "y\n")
            self.assertEqual((code, out["busy"]), (409, None))
            self.assertIsNone(self.save("a.py", "y\n", dry=True)[1]["live"])
        with mock.patch.object(S, "live_cwds", lambda: None):
            self.assertEqual(self.save("a.py", "y\n")[1]["busy"], None)
        with mock.patch.object(S, "live_cwds", lambda: {self.root: 1}):     # a process there, no row
            self.assertEqual(self.save("a.py", "y\n")[1]["busy"], True)
        self.assertEqual(self.raw("a.py"), b"x\n")
        self.assertEqual(self.backups(), [])


    def test_R3_session_list_not_fresh_busy(self):
        self.put("a.py", b"x\n")
        for name, at in (("cold", 0), ("stale", 61)):
            with self.subTest(name), snapshot(S, SS, at, self.rows):
                self.assertEqual(self.save("a.py", "y\n", dry=True)[1].get("live", 0), None)
                code, out = self.save("a.py", "y\n")
                self.assertEqual((code, out.get("busy", 0), self.raw("a.py")), (409, None, b"x\n"))
        with snapshot(S, SS, 1, self.rows):
            self.assertEqual(self.save("a.py", "y\n")[0], 200)

    def test_R3_running_session_without_a_row_busy(self):
        self.put("a.py", b"x\n")
        for name, here, there in unlisted(LD.LV, self.root, self.out):
            with self.subTest(name):
                with here:
                    self.assertEqual(self.save("a.py", "y\n")[1].get("busy"), True)
                with there:
                    self.assertEqual(self.save("a.py", "y\n", dry=True)[1]["live"], [])
        with mock.patch.object(LD.LV, "guard_seen", lambda: ({"s-1"}, {}, (), {})):
            self.assertEqual(self.save("a.py", "y\n")[1].get("busy", 0), None)
        self.assertEqual(self.raw("a.py"), b"x\n")

    def test_B1_B3_B6_processes_read_at_the_save(self):
        self.put("a.py", b"x\n")
        with procs(S, LIVE) as ps:
            self.assertEqual(self.save("a.py", "y\n", dry=True)[1]["live"], [])
            ps.rc = 1
            self.assertEqual(self.save("a.py", "y\n")[1].get("busy", 0), None)          # `ps` failed: unknown
        with procs(S, LIVE) as ps:
            self.assertEqual(self.save("a.py", "y\n", dry=True)[1]["live"], [])
            ps.table["7"] = ("claude", self.root)                                       # started after the preview
            self.assertEqual(self.save("a.py", "y\n")[1].get("busy"), True)
        with procs(S, LIVE) as ps:
            self.rows = [{"sid": "s-1", "cwd": self.out, "state": "tool"}]
            ps.view, ps.table = {"7": {"sessionId": "s-1", "cwd": self.out}}, {"7": ("claude", self.out)}
            self.assertEqual(self.save("a.py", "y\n", dry=True)[1]["live"], [])
            ps.table["7"] = ("claude", self.root)                                       # its folder was moved to `root`
            self.assertEqual(self.save("a.py", "y\n")[1].get("busy"), True)
            self.assertEqual(self.raw("a.py"), b"x\n")
            ps.table["7"] = ("claude", self.out)
            self.assertEqual(self.save("a.py", "y\n")[0], 200)


class GuardTest(Base):
    def refused(self, rel, text="new\n", code=None, base=None):
        before = {p: open(p, "rb").read() for p in glob.glob(os.path.join(self.tmp, "**", "*"), recursive=True)
                  if os.path.isfile(p) and not os.path.islink(p) and p != self.log}
        c, out = self.save(rel, text, base=base)
        self.assertGreaterEqual(c, 400, (rel, out))
        if code:
            self.assertEqual(c, code, (rel, out))
        self.assertFalse(out["ok"])
        after = {p: open(p, "rb").read() for p in before}
        self.assertEqual(before, after, rel)
        self.assertEqual(self.backups(), [])
        return out

    def test_R4_paths(self):
        self.put("a.py", b"x\n")
        self.put("secret.txt", b"x\n", base=self.out)
        self.refused("../outside/secret.txt", code=400)
        self.refused(os.path.join(self.out, "secret.txt"), code=400)
        self.put(".git/config", b"[core]\n")
        self.refused(".git/config", code=403)
        self.refused("sub/.GIT/x", code=403)

    def test_R4_symlinks(self):
        self.put("x.txt", b"out\n", base=self.out)
        os.symlink(os.path.join(self.out, "x.txt"), os.path.join(self.root, "esc.txt"))
        self.put("real.txt", b"in\n")
        os.symlink(os.path.join(self.root, "real.txt"), os.path.join(self.root, "link.txt"))
        self.refused("esc.txt", base=sha(b"out\n"), code=403)
        self.refused("link.txt", base=sha(b"in\n"), code=403)
        self.assertTrue(os.path.islink(os.path.join(self.root, "link.txt")))
        self.put("config", b"[core]\n", base=os.path.join(self.root, ".git"))
        os.symlink(os.path.join(self.root, ".git"), os.path.join(self.root, "g"))   # a dir link into .git
        with mock.patch.object(T, "_tree_get", lambda r: ((None, {"g/config"}, False, False), False)):
            self.refused("g/config", base=sha(b"[core]\n"), code=403)

    def test_R4_tool_config_refused(self):
        rels = [".claude/agents/x.md", "sub/.Claude/settings.json", ".mcp.json", "pkg/.MCP.json", "cfg/settings.json"]
        for rel in rels[:4]:
            self.put(rel, b"{}\n")
        os.symlink(os.path.join(self.root, ".claude"), os.path.join(self.root, "cfg"))   # a dir link into .claude
        self.put("settings.json", b"{}\n", base=os.path.join(self.root, ".claude"))
        with mock.patch.object(T, "_tree_get", lambda r: ((None, set(rels), False, False), False)):
            for rel in rels:
                with self.subTest(rel=rel):
                    out = self.refused(rel, base=sha(b"{}\n"), code=403)
                    self.assertEqual(out["err"], T.TOOL_CFG_WHY)

    @unittest.skipUnless(hasattr(os, "mkfifo"), "no FIFOs on this platform")
    def test_R4_fifo_and_unlisted(self):
        os.mkfifo(os.path.join(self.root, "pipe"))
        with mock.patch.object(T, "_tree_get", lambda r: ((None, {"pipe"}, False, False), False)):
            self.refused("pipe", code=400)
        self.refused("nope.py", code=404)

    def test_R4_content(self):
        self.put("bin.dat", b"a\x00b\n")
        self.refused("bin.dat", base=sha(b"a\x00b\n"))
        self.put("a.py", b"x\n")
        self.refused("a.py", text="x\x00\n")
        self.refused("a.py", text="ok\rmac\n")
        self.put("k.txt", b"-----BEGIN RSA " + b"PRIVATE KEY-----\n")   # split: a literal marker trips the secret scanner
        self.refused("k.txt", code=403)
        self.refused("a.py", text="-----BEGIN " + "PRIVATE KEY-----\n", code=403)
        self.put("ko.txt", "\ud55c\uae00\n".encode("cp949"))
        self.refused("ko.txt", code=400)
        self.put("mix.txt", b"a\r\nb\n")
        self.refused("mix.txt", code=400)
        self.put(".env", b"K=1\n")
        with mock.patch.object(T, "_tree_get", lambda r: ((None, {".env"}, False, False), False)):
            self.refused(".env", code=403)

    def test_R4_size_caps(self):
        with mock.patch.object(T, "FILE_MAX_BYTES", 64):
            self.put("big.txt", b"x" * 65)
            self.refused("big.txt", code=413)
            self.put("s.txt", b"x\n")
            self.refused("s.txt", text="y" * 65, code=413)

    def test_R4_bad_args(self):
        self.put("a.py", b"x\n")
        good = {"path": self.root, "file": "a.py", "text": "y\n", "base": sha(b"x\n"), "dry": False}
        for k, v in (("base", "ABC"), ("base", sha(b"x\n") + "\n"), ("dry", "false"), ("text", None), ("file", 3)):
            with self.subTest(k=k, v=v):
                self.assertEqual(S.save(dict(good, **{k: v}))[0], 400)
        self.assertEqual(S.save(None)[0], 400)
        self.assertEqual(S.save(dict(good, path=self.out))[0], 403)
        self.assertEqual(self.raw("a.py"), b"x\n")

    def test_R4_log_metadata_only(self):
        self.put("a.py", b"x\n")
        self.save("a.py", MARK + "\n", dry=True)                   # a clean preview is not logged
        self.save("a.py", MARK + "\n")
        self.save("a.py", MARK + "\n", base="0" * 64)
        rows = self.logs()
        self.assertEqual(len(rows), 2)
        for r in rows:
            self.assertEqual(set(r), {"t", "root", "file", "old", "new", "outcome", "code"})
        self.assertEqual([(r["file"], r["old"], r["new"], r["outcome"], r["code"]) for r in rows],
                         [("a.py", 2, len(MARK) + 1, "ok", 200), ("a.py", len(MARK) + 1, None, "changed", 409)])
        with open(self.log, encoding="utf-8") as f:
            self.assertNotIn(MARK, f.read())

    def test_R4_log_keeps_newest(self):
        self.put("a.py", b"x\n")
        with mock.patch.object(S, "LOG_KEEP", 3):
            for _ in range(5):
                self.save("nope.py", "y\n")
        self.assertEqual(len(self.logs()), 3)


if __name__ == "__main__":
    unittest.main()
