"""chouette/live_dirs.py wiring: every global its functions load is bound, and git_write and srcedit share its one copy.
Behaviour is tested through the callers (tests/test_git_write.py, tests/test_srcedit.py). Loads modules only."""
import builtins
import dis
import types
import unittest

from tests._load import chouette

LD = chouette("live_dirs")
W = chouette("git_write")
S = chouette("srcedit")
FNS = "_real _same _dot_git _uses _cwd_in _row_in _unlisted _live_in".split()
GONE = ("_real _same _uses _cwd_in _row_in _unlisted stat LV live_cwds _wt_of git_tops _line_of sessions_cached folder_name "
        "LIVE_WAIT_S").split()


def loaded(code):
    """Names read with LOAD_GLOBAL in `code` and the code nested in it."""
    out = {i.argval for i in dis.get_instructions(code) if i.opname == "LOAD_GLOBAL"}
    for c in code.co_consts:
        if isinstance(c, types.CodeType):
            out |= loaded(c)
    return out


class LiveDirs(unittest.TestCase):
    def test_R1_every_global_is_bound(self):
        # ⚠A missing import raises NameError inside `_live_in`'s `except Exception`: every folder would read as busy forever
        seen = set()
        for name in FNS:
            names = loaded(getattr(LD, name).__code__)
            seen |= names
            self.assertEqual([n for n in sorted(names) if not hasattr(LD, n) and not hasattr(builtins, n)], [], name)
        self.assertLessEqual({"LV", "_line_of", "_same", "folder_name", "sessions_cached"}, seen)    # nested code is read too

    def test_R2_one_unlisted(self):
        self.assertIs(S._unlisted, LD._unlisted)
        self.assertIs(S._real, LD._real)
        self.assertIs(W._live_in, LD._live_in)

    def test_R3_old_names_gone(self):
        self.assertEqual([n for n in GONE if hasattr(W, n)], [])
        self.assertFalse(hasattr(S, "LV"))


if __name__ == "__main__":
    unittest.main()
