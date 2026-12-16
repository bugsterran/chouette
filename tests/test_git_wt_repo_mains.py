"""/api/state `repoMain` (sidereus/git_wt.py `repo_mains`): row repo string -> main checkout for linked worktrees.
No live files or clock: `git_wt._wt_main` and `git_wt._mono` are patched; the memo is cleared per test."""
import unittest

from tests._load import sidereus
from tests.test_state_guard import _READERS

g = sidereus("git_wt")
st = sidereus("state")

MAIN = "/repo/app"
WT = "/repo/app/.claude/worktrees/fix-x"
LIB = "/repo/lib"


class RepoMains(unittest.TestCase):
    def setUp(self):
        self._saved = (g._wt_main, g._mono)
        self.t = [960.0]                   # start of a 60 s bucket
        self.calls = []
        self.mains = {WT: MAIN, "/private/tmp/wt2": "/private/tmp/m2"}
        g._mono = lambda: self.t[0]
        g._wt_main = self._fake
        g._RM.clear()

    def tearDown(self):
        g._wt_main, g._mono = self._saved
        g._RM.clear()

    def _fake(self, p):
        self.calls.append(p)
        return self.mains.get(p, "")

    def test_worktree_maps_to_main(self):
        rows = [{"sid": "a", "repos": [MAIN, WT]}, {"sid": "b", "repos": ["/private/tmp/wt2"]}]
        self.assertEqual(g.repo_mains(rows), {WT: MAIN, "/private/tmp/wt2": "/private/tmp/m2"})

    def test_main_checkout_and_plain_repo_absent(self):
        out = g.repo_mains([{"repos": [MAIN, LIB]}])
        self.assertEqual(out, {})          # absent = not a worktree; never an empty-string value
        self.assertNotIn(MAIN, out)

    def test_memo_no_reread_within_ttl(self):
        rows = [{"repos": [WT, LIB]}, {"repos": [WT]}]
        g.repo_mains(rows)
        self.assertEqual(self.calls, [WT, LIB])   # same path in two rows is read once
        self.t[0] += g.RM_TTL_S / 2
        g.repo_mains(rows)
        self.assertEqual(len(self.calls), 2)

    def test_memo_reread_after_ttl(self):
        g.repo_mains([{"repos": [WT]}])
        self.t[0] += g.RM_TTL_S
        self.mains[WT] = ""                # worktree removed: the next bucket sees it
        self.assertEqual(g.repo_mains([{"repos": [WT]}]), {})
        self.assertEqual(self.calls, [WT, WT])

    def test_error_skipped_not_memoized(self):
        def boom(p):
            self.calls.append(p)
            if p == WT:
                raise RuntimeError("read")
            return ""
        g._wt_main = boom
        self.assertEqual(g.repo_mains([{"repos": [WT, LIB]}]), {})
        self.assertNotIn(WT, g._RM)
        g._wt_main = self._fake
        self.assertEqual(g.repo_mains([{"repos": [WT]}]), {WT: MAIN})   # retried, not served from a memo

    def test_main_of_shares_memo_with_repo_mains(self):
        g.repo_mains([{"repos": [WT]}])
        self.assertEqual((g.main_of(WT), g.main_of(LIB)), (MAIN, ""))
        self.assertEqual(self.calls, [WT, LIB])           # WT served from the repo_mains memo
        g.repo_mains([{"repos": [LIB]}])
        self.assertEqual(self.calls, [WT, LIB])           # and LIB from main_of's
        self.assertEqual((g.main_of("rel/wt"), g.main_of(None)), ("", ""))

        def boom(p):
            raise RuntimeError("read")
        g._wt_main = boom
        self.assertIsNone(g.main_of("/repo/other"))       # error: unknown, nothing stored
        self.assertNotIn("/repo/other", g._RM)

    def test_bad_rows_empty(self):
        for rows in (None, "x", {"repos": [WT]}, [None, "x", {"repos": None}, {"repos": WT},
                                                    {"repos": ["rel/wt", "", None, 3]}]):
            self.assertEqual(g.repo_mains(rows), {}, rows)
        self.assertEqual(self.calls, [])   # nothing relative or non-string reaches the .git read


class StateWiresRepoMain(unittest.TestCase):
    def setUp(self):
        saved = {k: getattr(st, k) for k in _READERS}
        saved_g = (g._wt_main, g._mono)
        self.addCleanup(lambda: [setattr(st, k, v) for k, v in saved.items()])
        self.addCleanup(lambda: (setattr(g, "_wt_main", saved_g[0]), setattr(g, "_mono", saved_g[1]), g._RM.clear()))
        for k, v in _READERS.items():
            setattr(st, k, v)
        g._RM.clear()
        g._mono = lambda: 5.0
        g._wt_main = lambda p: MAIN if p == WT else ""

    def test_state_wires_repoMain(self):
        st.sessions_cached = lambda **k: ([{"sid": "a", "cwd": MAIN, "repos": [MAIN, WT]}], True)
        self.assertEqual(st.state()["repoMain"], {WT: MAIN})

    def test_state_piece_error_is_empty(self):
        def boom(p):
            raise RuntimeError("x")
        g._wt_main = boom
        st.sessions_cached = lambda **k: ([{"sid": "a", "cwd": MAIN, "repos": [WT]}], True)
        self.assertEqual(st.state()["repoMain"], {})


if __name__ == "__main__":
    unittest.main()
