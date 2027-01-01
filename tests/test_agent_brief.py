"""chouette/agent_brief.py — read-only briefs for the MCP server. No live files: every reader is monkeypatched."""
import json
import os
import shutil
import tempfile
import unittest
from tests._load import chouette

ab = chouette("agent_brief")
SECRET = "SECRET-CONVERSATION-TEXT"
ROOT = "/r/repo"


def _rows():
    return [
        {"sid": "aaaaaaaa-1", "project": "repo", "branch": "main", "state": "tool", "tool": "Edit", "ctx": 250000,
         "win": 1000000, "ageSec": 5, "model": "opus", "task": SECRET, "reply": SECRET, "targ": SECRET,
         "wt": {"root": ROOT, "main": "", "name": "repo"},
         "sub": [{"aid": "bbbbbbbbcc", "lab": "general-purpose: " + SECRET, "now": "Bash · " + SECRET, "idle": 0}]},
        {"sid": "cccccccc-2", "project": "repo", "branch": "feat", "state": "ask", "tool": "", "ctx": 0, "win": 0,
         "ageSec": 50, "wt": {"root": "/r/repo-wt", "main": ROOT, "name": "repo-wt"}, "task": SECRET},
        {"sid": "dddddddd-3", "project": "other", "state": "think", "wt": {"root": "/r/other", "main": "", "name": "o"}},
        {"sid": "eeeeeeee-4", "project": "repo", "state": "done", "wt": {"root": ROOT, "main": "", "name": "repo"}},
    ]


class Patch(unittest.TestCase):
    def patch(self, mod, name, val):
        old = getattr(mod, name)
        setattr(mod, name, val)
        self.addCleanup(setattr, mod, name, old)


class TestPeers(Patch):
    def test_same_repo_live_only_and_no_text(self):
        self.patch(ab, "_wt_of", lambda c: {"root": ROOT, "main": "", "name": "repo"})
        out = ab.brief_peers(ROOT, rows=_rows())
        self.assertTrue(out["ok"])
        self.assertEqual([p["sid8"] for p in out["peers"]], ["aaaaaaaa", "cccccccc"])
        self.assertTrue(out["peers"][0]["sameWorktree"])
        self.assertFalse(out["peers"][1]["sameWorktree"])
        self.assertEqual(out["peers"][0]["ctxPct"], 25)
        self.assertEqual(out["peers"][0]["subagents"], [{"aid8": "bbbbbbbb", "type": "general-purpose", "idle": False}])
        self.assertNotIn(SECRET, json.dumps(out))

    def test_not_git(self):
        self.patch(ab, "_wt_of", lambda c: None)
        out = ab.brief_peers("/tmp/x", rows=[{"state": "run", "wt": {}}])  # nosec B108 -- fake cwd, _wt_of is patched
        self.assertTrue(out["ok"])                     # neutral, not an MCP error
        self.assertEqual((out["peers"], out["n"]), ([], 0))
        self.assertIn("not a git repo", out["note"])


class TestFile(Patch):
    def setUp(self):
        self.patch(ab, "_realpath", lambda p: p)   # fake roots: Windows would add a drive letter

    def test_recent_editors_live_and_dirty(self):
        now = 10000.0
        p = os.path.normpath(ROOT + "/a.py")   # brief_file normpaths (backslashes on Windows)
        idx = {p: {("aaaaaaaa-1", "main"): {"ts": now - 60, "agent": "", "desc": SECRET, "cwd": ROOT},
                   ("aaaaaaaa-1", "bbbbbbbbcc"): {"ts": now - 120, "agent": "general-purpose", "desc": SECRET,
                                                  "cwd": ROOT},
                   ("dddddddd-3", "main"): {"ts": now - 4000, "agent": "", "desc": "", "cwd": ROOT}}}
        self.patch(ab._fo, "index", lambda n=None: idx)
        self.patch(ab._fo, "_dirty", lambda root, n: {p})
        self.patch(ab, "_edit_target", lambda x: {"cwd": ROOT, "path": "a.py"})
        out = ab.brief_file("a.py", ROOT, rows=_rows(), now=now)
        self.assertEqual(out["path"], p)
        self.assertTrue(out["uncommitted"])
        self.assertEqual(out["n"], 2)               # 4000 s old edit is outside the 30 min window
        self.assertEqual(out["liveN"], 2)
        self.assertEqual([e["unit"] for e in out["editors"]], ["main", "bbbbbbbb"])
        self.assertNotIn(SECRET, json.dumps(out))

    def test_untracked_file_is_uncommitted(self):
        fo, root = ab._fo, os.path.normpath(ROOT)
        self.patch(fo, "index", lambda n=None: {})
        self.patch(fo, "_FO_GIT", {})
        self.patch(fo, "_FO_UNTR", {})
        self.patch(fo, "wt_files", lambda c: (200, {"files": [{"st": "??", "path": "new.py"}, {"st": "??", "path": "pkg/"}]}))
        self.patch(ab, "_edit_target", lambda x: {"cwd": root, "path": ""})
        self.patch(ab, "_exists", lambda p: not p.endswith("typo.py"))
        got = {f: ab.brief_file(f, root, rows=[], now=1.0)["uncommitted"]
               for f in ("new.py", "pkg/sub/x.py", "pkg2/x.py", "pkg/typo.py")}
        self.assertEqual(got, {"new.py": True, "pkg/sub/x.py": True, "pkg2/x.py": False, "pkg/typo.py": False})
        self.patch(fo, "wt_files", lambda c: (504, {"ok": False}))
        out = ab.brief_file("new.py", root, rows=[], now=1000.0)
        self.assertIsNone(out["uncommitted"])   # git failed: unknown
        self.assertIs(out["git"], True)         # ... which is not «outside git»

    def test_outside_git(self):
        self.patch(ab._fo, "index", lambda n=None: {})
        self.patch(ab, "_edit_target", lambda x: None)
        out = ab.brief_file("/r/plain/a.txt", "", rows=[], now=1.0)
        self.assertEqual((out["git"], out["uncommitted"]), (False, None))

    def test_missing_file_flagged(self):
        self.patch(ab._fo, "index", lambda n=None: {})
        self.patch(ab, "_edit_target", lambda x: None)
        self.patch(ab, "_exists", lambda p: False)
        self.assertIs(ab.brief_file("/r/repo/123", "", rows=[], now=1.0)["exists"], False)

    def test_relative_without_cwd(self):
        self.assertFalse(ab.brief_file("a.py", "", rows=[])["ok"])


class TestFileRealNames(Patch):
    """brief_file on a real folder tree (bare `.git` folders, git status stubbed): build folders and symlinks."""
    def setUp(self):
        self.top = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.top, True)
        self.listed, self.asked, self.idx = {}, [], {}   # listed: realpath of a root -> status rows
        fo = ab._fo
        self.patch(fo, "index", lambda n=None: self.idx)
        self.patch(fo, "_FO_GIT", {})
        self.patch(fo, "_FO_UNTR", {})
        self.patch(fo, "wt_files", self._git)
        self.repo = self.mk("repo/.git", "")

    def _git(self, cwd):
        self.asked.append(os.path.realpath(cwd))
        return 200, {"files": [{"st": st, "path": p} for st, p in self.listed.get(os.path.realpath(cwd), ())]}

    def mk(self, d, *files):
        d = os.path.join(self.top, *d.split("/"))
        os.makedirs(d, exist_ok=True)
        for f in filter(None, files):
            with open(os.path.join(d, f), "w", encoding="utf-8") as h:
                h.write("x")
        return d if not d.endswith(".git") else os.path.dirname(d)

    def link(self, target, name):
        try:
            os.symlink(target, os.path.join(self.top, *name.split("/")))
        except (OSError, NotImplementedError):
            self.skipTest("no symlinks here")

    def ask(self, name):
        o = ab.brief_file(os.path.join(self.top, *name.split("/")), "", rows=[], now=5000.0)
        return o["git"], o["uncommitted"]

    def test_build_folder_listed_or_unknown_never_clean(self):
        self.mk("repo/build", "changed.py", "ignored.o")
        self.mk("repo/vendor/new", "a.py")
        self.mk("repo/src", "a.py")
        self.listed[self.repo] = [("M", "build/changed.py"), ("??", "vendor/")]
        self.assertEqual(self.ask("repo/build/changed.py"), (True, True))
        self.assertEqual(self.ask("repo/vendor/new/a.py"), (True, True))
        self.assertEqual(self.ask("repo/build/ignored.o"), (True, None))
        self.assertEqual(self.ask("repo/src/a.py"), (True, False))      # elsewhere git's silence still means clean

    def test_symlinked_folder_finds_editors_and_state(self):
        self.mk("repo/src", "a.py", "b.py")
        self.link(self.repo, "lnk")                                      # a link to the repo
        self.link(os.path.join(self.repo, "src"), "sub")                 # a link to a folder in it, from outside git
        self.link(os.path.join(self.repo, "src"), "repo/in")             # a link inside the repo
        self.listed[self.repo] = [("M", "src/a.py")]
        real = os.path.join(self.repo, "src", "a.py")
        self.idx[real] = {("aaaaaaaa-1", "main"): {"ts": 4900.0, "agent": "", "cwd": self.repo},
                          ("cccccccc-2", "main"): {"ts": 4800.0, "agent": "", "cwd": self.repo}}
        typed = os.path.join(self.top, "lnk", "src", "a.py")
        self.idx[typed] = {("aaaaaaaa-1", "main"): {"ts": 4700.0, "agent": "", "cwd": self.repo}}
        for name in ("lnk/src/a.py", "sub/a.py", "repo/in/a.py"):
            out = ab.brief_file(os.path.join(self.top, *name.split("/")), "", rows=[], now=5000.0)
            self.assertEqual((out["git"], out["uncommitted"]), (True, True), name)
            self.assertEqual([(e["sid8"], e["agoSec"]) for e in out["editors"]], [("aaaaaaaa", 100), ("cccccccc", 200)], name)
            self.assertEqual(self.ask(name.replace("a.py", "b.py")), (True, False), name)
        self.assertEqual(set(self.asked), {self.repo})

    def test_edit_under_a_link_name_is_found_by_the_real_name(self):
        self.mk("repo/src", "a.py", "b.py")
        self.link(self.repo, "lnk")
        self.link(os.path.join(self.repo, "src", "a.py"), "repo/a")
        ed = lambda sid, ts: {(sid, "main"): {"ts": ts, "agent": "", "cwd": self.repo}}
        self.idx[os.path.join(self.top, "lnk", "src", "a.py")] = ed("aaaaaaaa-1", 4900.0)   # through a linked folder
        self.idx[os.path.join(self.repo, "a")] = ed("cccccccc-2", 4800.0)                   # through a linked file
        self.idx[os.path.join(self.top, "lnk", "src", "b.py")] = ed("dddddddd-3", 4900.0 - ab._fo.FO_CONFLICT_S)
        for name in ("repo/src/a.py", "lnk/src/a.py", "repo/a"):
            out = ab.brief_file(os.path.join(self.top, *name.split("/")), "", rows=[], now=5000.0)
            self.assertEqual([(e["sid8"], e["agoSec"]) for e in out["editors"]], [("aaaaaaaa", 100), ("cccccccc", 200)], name)
        out = ab.brief_file(os.path.join(self.repo, "src", "b.py"), "", rows=[], now=5000.0)
        self.assertEqual(out["editors"], [])                                                # out of the window

    def test_symlink_to_a_build_folder_is_not_clean(self):
        self.mk("repo/build", "x.o")
        self.link(os.path.join(self.repo, "build"), "repo/latest")
        self.assertEqual(self.ask("repo/latest/x.o"), (True, None))

    def test_symlinked_file_target_state(self):
        self.mk("repo/src", "a.py", "b.py")
        self.link(os.path.join(self.repo, "src", "a.py"), "repo/a")
        self.link(os.path.join(self.repo, "src", "b.py"), "repo/b")
        self.listed[self.repo] = [("M", "src/a.py")]
        self.assertEqual(self.ask("repo/a"), (True, True))
        self.assertEqual(self.ask("repo/b"), (True, False))

    def test_link_out_of_the_repo_is_not_followed(self):
        other = self.mk("other/.git", "")
        self.mk("other/src", "s.py")
        self.mk("plain", "p.txt")
        self.link(os.path.join(other, "src"), "repo/ext")
        self.link(os.path.join(self.top, "plain", "p.txt"), "repo/p.txt")
        self.listed[other] = [("M", "src/s.py")]
        for p in (os.path.join(other, "src", "s.py"), os.path.join(self.top, "plain", "p.txt")):
            self.idx[p] = {("dddddddd-3", "main"): {"ts": 4900.0, "agent": "", "cwd": other}}
        for name in ("repo/ext/s.py", "repo/p.txt"):
            out = ab.brief_file(os.path.join(self.top, *name.split("/")), "", rows=[], now=5000.0)
            self.assertEqual((out["git"], out["uncommitted"], out["editors"]), (True, None, []), name)
            self.assertNotIn(other, json.dumps(out))
        self.assertNotIn(other, self.asked)

    def test_outside_git_and_odd_path(self):
        self.mk("plain", "p.txt")
        self.assertEqual(self.ask("plain/p.txt"), (False, None))
        out = ab.brief_file(os.path.join(self.repo, "a\0b.py"), "", rows=[], now=5000.0)   # no exception
        self.assertEqual((out["exists"], bool(out["uncommitted"])), (False, False))         # MCP: «no such file»


class TestQuota(Patch):
    def _base(self, view, saver):
        self.patch(ab, "quota", lambda: {"age": 3, "five_hour": {"pct": 55.0, "resets_at": "x", "leftSec": 7000},
                                         "seven_day": {"pct": 38.0, "resets_at": "y", "leftSec": 90000}})
        self.patch(ab, "quota_burn", lambda: {"head": {"tok": 200_000_000, "eff": 150_000_000, "cap": "7d"},
                                              "cur": {"used_local": 27_000_000}, "proj": {"over_at": 2000}})
        self.patch(ab, "_saver_state", lambda p, l: saver)
        self.patch(ab, "_saver_view", lambda: view)
        self.patch(ab, "same_labels", lambda accts=None: set())   # never stats the fake roots
        self.patch(ab, "claude_accounts", lambda: [{"label": "main", "dir": "/c/main", "primary": True},
                                                   {"label": "work", "dir": "/c/work", "primary": False}])

    def test_fast_pace_says_slow_down(self):
        self._base({"at": 1000, "lv": 1, "lvNm": "빠름", "earlyMin": 29, "goal": 100, "mode": "auto", "rec": 1,
                    "head": SECRET}, {"on": False, "why": "auto"})
        out = ab.brief_quota(now=1010)
        self.assertEqual(out["used5Tok"], 27_000_000)
        self.assertEqual(out["emptyAt"], 2000)
        self.assertTrue(out["advice"].startswith("slow down"))
        self.assertEqual(out["sevenDay"]["pct"], 38.0)

    def test_no_token_headroom(self):
        # ★2026-10-02: tokens per 1% has no stable denominator — never hand agents a token headroom.
        self._base({"at": 1000, "lv": 0}, {"on": False, "why": "auto"})
        out = ab.brief_quota(now=1001)
        self.assertNotIn("leftTok", out)
        self.assertNotIn("leftCap", out)

    def test_saver_on_wins_and_stale_view_ignored(self):
        self._base({"at": 0, "lv": -2}, {"on": True, "why": "quota", "stage": 1, "cap": 2})
        out = ab.brief_quota(now=10_000)
        self.assertIsNone(out["pace"]["lv"])
        self.assertIn("stage 1", out["advice"])

    def test_on_pace_ok(self):
        self._base({"at": 1000, "lv": 0}, {"on": False, "why": "auto"})
        self.assertTrue(ab.brief_quota(now=1001)["advice"].startswith("ok"))

    def test_no_verdict_is_not_on_pace(self):
        # mode off -> lv None: never "on pace"; over_at 2000 is before the reset (now + 7000) -> warn.
        self._base({"at": 1000, "lv": None, "mode": "off"}, {"on": False, "why": "auto"})
        adv = ab.brief_quota(now=1001)["advice"]
        self.assertNotIn("on pace", adv)
        self.assertIn("empties before it resets", adv)
        self.patch(ab, "quota_burn", lambda: {"cur": {"used_local": 1}, "proj": {"over_at": 99_999}})
        adv = ab.brief_quota(now=1001)["advice"]
        self.assertEqual(adv, "no pace verdict (pace mode off)")

    def test_fresh_install_no_pace_data_is_neutral(self):
        self._base(None, {"on": False, "why": "auto"})
        self.patch(ab, "quota_burn", lambda: {})
        adv = ab.brief_quota(now=1001)["advice"]
        self.assertEqual(adv, "no pace data yet")
        self.assertNotIn("missing", adv)


class TestQuotaAcct(Patch):
    _base = TestQuota._base

    def test_primary_unchanged_plus_acct(self):
        # R2: no account = today's body; only the label is added.
        self._base({"at": 1000, "lv": 0}, {"on": False, "why": "auto"})
        out = ab.brief_quota(now=1001)
        self.assertEqual(out["acct"], "main")
        self.assertEqual(out, ab.brief_quota(now=1001, acct="main"))
        self.assertEqual(out["fiveHour"]["pct"], 55.0)
        self.assertNotIn("err", out)

    def test_extra_account_reads_its_own_row(self):
        self._base({"at": 1000, "lv": 2}, {"on": False, "why": "auto"})
        self.patch(ab, "quota_accounts", lambda: [{"label": "work", "age": 9, "err": None,
                                                   "five_hour": {"pct": 12.0, "resets_at": "w", "leftSec": 5000},
                                                   "seven_day": {"pct": 4.0, "resets_at": "v", "leftSec": 80000}}])
        self.patch(ab, "quota_burn_acct", lambda lab: {"ok": True, "acct": lab, "proj": {"over_at": 3000}})
        self.patch(ab, "_saver_views", lambda: {"work": {"at": 1000, "lv": -1, "mode": "auto"}})
        out = ab.brief_quota(now=1001, acct="work")
        self.assertTrue(out["ok"])
        self.assertEqual((out["acct"], out["fiveHour"]["pct"], out["sevenDay"]["pct"]), ("work", 12.0, 4.0))
        self.assertEqual((out["emptyAt"], out["used5Tok"], out["pace"]["lv"]), (3000, None, -1))

    def test_extra_saver_from_own_view_else_fallback(self):
        self._base(None, {"on": False, "why": "auto"})
        self.patch(ab, "quota_accounts", lambda: [{"label": "work", "five_hour": {"pct": 90.0, "leftSec": 900}}])
        self.patch(ab, "quota_burn_acct", lambda lab: {})
        self.patch(ab, "_saver_views", lambda: {"work": {"at": 1000, "mode": "auto", "stage": 2}})
        sv = ab.brief_quota(now=1001, acct="work")["saver"]
        self.assertEqual((sv["on"], sv["stage"], sv["cap"], sv["why"]), (True, 2, 1, "hook"))
        self.patch(ab, "_saver_views", lambda: {})      # missing view -> the derived rule
        self.assertEqual(ab.brief_quota(now=1001, acct="work")["saver"]["why"], "auto")

    def test_extra_failed_refetch_keeps_fresh_data(self):
        self._base({"at": 1000, "lv": 0}, {"on": False, "why": "auto"})
        self.patch(ab, "quota_burn_acct", lambda lab: {})
        self.patch(ab, "_saver_views", lambda: {})
        fh = {"pct": 12.0, "resets_at": "w", "leftSec": 5000}
        self.patch(ab, "quota_accounts", lambda: [{"label": "work", "age": 40, "err": "HTTPError 429", "five_hour": fh}])
        out = ab.brief_quota(now=1001, acct="work")
        self.assertEqual((out["ok"], out["fiveHour"]["pct"], out["age"]), (True, 12.0, 40))
        self.assertNotIn("err", out)
        cap = chouette("quota_roots").ROW_KEEP_S
        for r in ({"label": "work", "age": cap + 1, "err": "HTTPError 429", "five_hour": fh},
                  {"label": "work", "age": None, "err": "HTTPError 429"}):
            self.patch(ab, "quota_accounts", lambda r=r: [r])
            out = ab.brief_quota(now=1001, acct="work")
            self.assertEqual((out["ok"], out["err"], out["fiveHour"]["pct"]), (False, "not measured", None))

    def test_extra_unmeasured_is_not_primary(self):
        self._base({"at": 1000, "lv": 0}, {"on": False, "why": "auto"})
        self.patch(ab, "quota_accounts", lambda: [])
        self.patch(ab, "quota_burn_acct", lambda lab: {"ok": False, "why": "not measured"})
        self.patch(ab, "_saver_views", lambda: {})
        out = ab.brief_quota(now=1001, acct="work")
        self.assertFalse(out["ok"])
        self.assertEqual((out["acct"], out["err"], out["fiveHour"]["pct"]), ("work", "not measured", None))


class TestAttention(Patch):
    def test_labels_only(self):
        self.patch(ab, "perm_rows", lambda r, n: r)
        self.patch(ab, "cards", lambda n: [])
        self.patch(ab, "quota", lambda: {})
        self.patch(ab, "attention", lambda r, c, q: {"rows": [{"sid": "aaaaaaaa-1", "project": "repo", "branch": "m",
                                                               "why": "Asked a question", "score": 90, "cwd": ROOT,
                                                               "sigs": [{"k": "ask", "why": "Asked a question",
                                                                         "v": {"kept": False}}]}]})
        out = ab.brief_attention(rows=[])
        # MCP output is the signal's English why, field by field (no v, no cwd).
        self.assertEqual(out["rows"], [{"sid8": "aaaaaaaa", "project": "repo", "branch": "m", "why": "Asked a question",
                                        "score": 90}])


class TestAttentionPermMarks(Patch):
    def test_perm_marker_blocked_reaches_mcp_attention(self):
        """brief_attention ranked the raw snapshot without perm_rows, so a marker-only «blocked» (subagent waiting
        for approval, score 100 on /api/state) never appeared in chouette_attention. Rows must pass perm_rows first."""
        import shutil
        import tempfile
        from chouette import perm_marks as LP
        sid, aid, now = "0123abcd-0000-4000-8000-0123456789ab", "a1b2c3d4e5f6", 1_800_000_000.0
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp)
        with open(os.path.join(tmp, sid + "." + aid + ".json"), "w", encoding="utf-8") as f:
            json.dump({"sid": sid, "t": now - 10, "k": "req", "aid": aid, "tool": "Bash"}, f)
        for k, v in (("PERM_DIR", tmp), ("tool_busy", lambda: None), ("_DEC_AT", {}), ("_SUB_LOG", {})):
            self.patch(LP, k, v)
        self.patch(ab, "_now", lambda: now)
        self.patch(ab, "cards", lambda n: [])
        self.patch(ab, "quota", lambda: {})
        seen = []

        def fake_attention(rows, c, q):
            # Stand-in for attention(): one blocked signal per row that carries `blocked` (real ranking reads the clock).
            seen.extend(rows)
            return {"rows": [{"sid": r["sid"], "project": r.get("project"), "branch": "", "score": 100,
                              "sigs": [{"k": "blocked", "why": r["blocked"]}]} for r in rows if r.get("blocked")]}
        self.patch(ab, "attention", fake_attention)
        row = {"sid": sid, "project": "proj", "state": "wait", "ageSec": 1, "blocked": "", "tool": "Edit",
               "task": SECRET, "sub": [{"lab": "x", "min": 3, "idle": 60, "aid": aid, "now": "Read"}]}
        out = ab.brief_attention(rows=[row])
        self.assertEqual(seen[0]["blocked"], "subagent waiting for approval")
        self.assertEqual([(r["sid8"], r["project"], r["score"]) for r in out["rows"]], [("0123abcd", "proj", 100)])
        self.assertEqual(out["rows"][0]["why"], "Waiting for permission")
        self.assertNotIn(SECRET, json.dumps(out))


class TestRoutes(unittest.TestCase):
    def test_routes_registered(self):
        from tests._load import load
        r = load().Handler._GET_ROUTES
        for p in ("/api/agent/quota", "/api/agent/peers", "/api/agent/file", "/api/agent/attention"):
            self.assertIn(p, r)

    def test_quota_dir_resolves_account(self):
        ru = chouette("routes_usage")
        seen = []
        for name, val in (("claude_accounts", lambda: [{"label": "main", "dir": "/c/main", "primary": True},
                                                       {"label": "work", "dir": "/c/work", "primary": False}]),
                          ("brief_quota", lambda acct=None: seen.append(acct) or {"ok": True, "acct": acct})):
            old = getattr(ru, name)
            setattr(ru, name, val)
            self.addCleanup(setattr, ru, name, old)
        self.assertEqual(ru._agent_quota("/c/work")["acct"], "work")
        self.assertEqual(ru._agent_quota(""), {"ok": True, "acct": None})
        for bad in ("/c/nope", "/c/\x00work"):
            self.assertEqual(ru._agent_quota(bad), {"ok": False, "err": "unknown account"})
        self.assertEqual(seen, ["work", None])


class TestWhyEveryKind(unittest.TestCase):
    # One sample v per kind; a new ATT_PTS kind without a sample (and an attention._why branch) fails here.
    V = {"gone": {"q": False}, "ask": {"kept": False}, "abort": {}, "ctx95": {"pct": 96}, "ctx85": {"pct": 88},
         "wreck": {"n": 2}, "stall": {"m": 30}, "loop": {"n": 8, "tool": None}, "toolfail": {"n": 4, "tool": "Bash"},
         "fail": {"kind": "fcut", "n": 2}, "mailidle": {"n": 3, "m": 7}, "bglong": {"n": 2, "m": 41, "idle": 0},
         "bgidle": {"n": 2, "idle": 1, "m": 9}, "done": {"s": 30}, "bgdone": {"n": 1, "src": ["bg"]},
         "conflict": {"files": 2, "sids": ["aaaaaaaa", "bbbbbbbb"]}, "credit": {"s": 5},
         "apistop": {"w": "limit"}, "slept": {}}

    def test_every_attention_kind_has_english_label(self):
        att = chouette("attention")
        self.assertEqual(set(self.V) | {"blocked"}, set(att.ATT_PTS) | {"gone"})   # gone has its own pts=10
        for k, v in self.V.items():
            out = att._why(k, v)
            self.assertTrue(out and out != k, k)
            self.assertFalse(any("\uac00" <= ch <= "\ud7a3" for ch in out), (k, out))
            self.assertEqual(ab._why_en({"k": k, "why": out, "v": v}), out)
        self.assertEqual(att._why("bglong", {"n": 1, "m": 41, "idle": 1}), "Long background 1 · longest 41 min · 1 idle")
        self.assertEqual(att._why("done", {"s": 300}), "Done · waiting for input 5 min")

    def test_blocked_and_missing_why(self):
        self.assertEqual(ab._why_en({"k": "blocked", "why": "Bash waiting for approval"}), "Waiting for permission")
        self.assertEqual(ab._why_en({"k": "ask"}), "ask")
        self.assertEqual(ab._why_en({}), "needs attention")


if __name__ == "__main__":
    unittest.main()
