"""chouette/live_dirs.py wiring: every global its functions load is bound, and git_write and srcedit share its one copy.
Also `live.live_cwds_now` (the guards' own liveness call) and the row cap of `sessions()`. Most behaviour is tested through
the callers (tests/test_git_write.py, tests/test_srcedit.py). No live process, clock or file."""
import builtins
import contextlib
import dis
import os
import types
import unittest
from unittest import mock

from tests._live_state import NOW, _state, live_state, procs
from tests._load import chouette

LD = chouette("live_dirs")
W = chouette("git_write")
S = chouette("srcedit")
LV = chouette("live")
SS = chouette("sessions")
LIVE = LD.live_cwds
FNS = "_real _same _dot_git _uses _cwd_in _row_in _unlisted _open _live_in".split()
LIVE_FNS = "live_cwds_now _live_take guard_seen _live_pid_cwds _pid_mine".split()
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

    def test_B1_live_call_globals_are_bound(self):
        for name in LIVE_FNS:                                         # `live_cwds_now` turns a NameError into «busy» too
            fn = getattr(LV, name)
            miss = [n for n in sorted(loaded(fn.__code__)) if n not in fn.__globals__ and not hasattr(builtins, n)]
            self.assertEqual(miss, [], name)
        self.assertIs(LD.live_cwds, LV.live_cwds_now)
        self.assertIs(S.live_cwds, LV.live_cwds_now)

    def test_R2_one_unlisted(self):
        self.assertIs(S._unlisted, LD._unlisted)
        self.assertIs(S._real, LD._real)
        self.assertIs(W._live_in, LD._live_in)

    def test_R3_old_names_gone(self):
        self.assertEqual([n for n in GONE if hasattr(W, n)], [])
        self.assertFalse(hasattr(S, "LV"))


class LiveNow(unittest.TestCase):
    """The clock stands still, so every cached list still counts as fresh."""

    def test_B1_failure_is_none_beside_a_good_last_value(self):
        for fail in ("ps", "lsof"):
            with self.subTest(fail), procs(LD, LIVE) as ps:
                ps.table["7"] = ("claude", "/w/a")
                self.assertEqual(LD.live_cwds(), {"/w/a": 1})
                if fail == "ps":
                    ps.rc = 1
                    self.assertIsNone(LD.live_cwds())
                else:
                    with mock.patch.object(LV, "subprocess", mock.Mock(run=mock.Mock(side_effect=OSError))):
                        self.assertIsNone(LD.live_cwds())
                self.assertEqual(LV.live_cwds(), {"/w/a": 1})          # the screen keeps its last good value

    def test_B6_new_process_and_moved_folder_seen_at_once(self):
        with procs(LD, LIVE) as ps:
            self.assertEqual(LD.live_cwds(), {})
            ps.table["7"] = ("claude", "/w/a")
            self.assertEqual(LD.live_cwds(), {"/w/a": 1})
            ps.table["7"] = ("claude", "/w/b")
            self.assertEqual(LD.live_cwds(), {"/w/b": 1})

    def test_B1_process_without_a_cwd(self):
        with procs(LD, LIVE) as ps:
            ps.table.update({"7": ("claude", "/w/a"), "8": ("claude", None)})
            self.assertIsNone(LD.live_cwds())
            for err in (PermissionError, ProcessLookupError):         # another user's process, or gone since `ps`
                with mock.patch.object(os, "kill", mock.Mock(side_effect=err)):
                    self.assertEqual(LD.live_cwds(), {"/w/a": 1})

    def test_B1_more_processes_than_the_poll_asks_for(self):
        with procs(LD, LIVE) as ps:
            ps.table.update({str(100 + i): ("claude", "/w/%d" % i) for i in range(70)})
            self.assertEqual(len(LD.live_cwds()), 70)

    def test_B1_request_path_is_unknown(self):
        with procs(LD, LIVE), mock.patch.object(LV, "on_request_path", lambda: True):
            self.assertIsNone(LD.live_cwds())

    def test_B6_off_macos_the_list_must_match_the_registry(self):
        reg = os.path.join("cfg", "sessions")
        with procs(LD, LIVE) as ps, mock.patch.object(LV, "IS_MAC", False), mock.patch.object(LV, "_reg_dirs", lambda: [reg]), \
                mock.patch.object(LV, "_sid_transcript", lambda s: ""), mock.patch.object(LV._la, "_av_unknown", set()) as bad, \
                mock.patch.object(LV._la, "_av_sigs", {"": ("old",)}), \
                mock.patch.object(LV._la, "_av_registry_sig", lambda d: sig[d]):
            ps.view, sig = {"7": {"sessionId": "s-1", "cwd": "/w/a"}}, {"cfg": ("old",)}
            self.assertEqual(LD.live_cwds(), {"/w/a": 1})
            sig["cfg"] = ("new",)                                      # a session started or ended since the last answer
            self.assertIsNone(LD.live_cwds())
            sig["cfg"] = ("old",)
            bad.add("work")                                            # one account could not be asked
            self.assertIsNone(LD.live_cwds())


class GuardSeen(unittest.TestCase):
    """What the guard reads besides `live_cwds()`: everything from its own lookup."""

    def busy(self, rows, root="/w/a"):
        with mock.patch.object(LD, "sessions_cached", lambda **k: (rows, True)), mock.patch.object(LD, "_real", lambda p: p), \
                mock.patch.object(LD, "_cwd_in", lambda c, hit: c == root):
            return LD._live_in(root, root + "/.git")

    def test_poll_that_publishes_an_older_list_in_between(self):
        with procs(LD, LIVE) as ps:
            ps.view, ps.table = {"7": {"sessionId": "s-1", "cwd": "/w/a"}}, {"7": ("claude", "/w/a")}

            def late():
                out = LIVE()
                LV._live_sids[1], LV._live_pid_cwd[1] = set(), {}      # a poll that ran `ps` before the session began
                return out
            with mock.patch.object(LD, "live_cwds", late):
                self.assertEqual(len(self.busy([])), 1)

    def test_parked_continue_terminal_is_no_session(self):
        rows = [{"sid": "s-1", "cwd": "/w/b", "state": "tool"}]
        with procs(LD, LIVE) as ps, mock.patch.object(LV, "_live_parked", lambda pmap, av, claimed: claimed.add("8")):
            ps.view = {"7": {"sessionId": "s-1", "cwd": "/w/b"}}
            ps.table = {"7": ("claude", "/w/b"), "8": ("claude -c", "/w/a")}
            self.assertEqual(self.busy(rows), [])
            ps.table["7"] = ("claude", "/w/a")                         # its folder moved
            self.assertEqual(len(self.busy(rows)), 1)

    def test_moved_folder_while_the_official_list_is_unknown(self):
        rows = [{"sid": "s-1", "cwd": "/w/b", "state": "tool"}]
        with procs(LD, LIVE) as ps, mock.patch.object(LV, "_av_key_unknown", lambda k: ps.view is None):
            ps.view = view = {"7": {"sessionId": "s-1", "cwd": "/w/b"}}
            ps.table = {"7": ("claude", "/w/b")}
            LV._la._av_held[""] = view
            self.assertEqual(self.busy(rows), [])
            ps.view, ps.table["7"] = None, ("claude", "/w/a")
            self.assertEqual(len(self.busy(rows)), 1)


class RowCap(unittest.TestCase):
    def test_B2_running_session_behind_the_cap_keeps_its_row(self):
        live_state(self, LV)
        app = os.path.realpath(os.path.join(os.sep, "w", "app"))
        files = [(NOW - i, os.path.join("p", "s%d.jsonl" % i)) for i in range(43)]      # s41 and s42 are past the cap

        def row(fp, _mt, _now, _lv, p, _stale):
            return {"sid": p["sid"], "cwd": "/w/other", "repos": [app] if p["sid"] == "s41" else [],
                    "state": "wait" if p["sid"] == "s41" else "done"}
        pats = {"_live_overlap": lambda *a: {}, "_recent_transcripts": lambda *a: list(files), "sid_alive": lambda s: s == "s41",
                "_parse_src": lambda fp, mt, now: {"sid": os.path.basename(fp)[:-6], "cwd": "/w/other"},
                "_live_slot": lambda *a: ({}, False), "_clear_bgs": lambda pre: pre, "_session_row": row,
                "agent_view_unknown": set, "_row_acct": lambda *a: {}, "codex_env_dedupe": lambda rows: rows,
                "ext_rows": list, "ext_rollout_rows": list, "ext_presence_rows": list, "_SNAP": {"at": 0, "rows": [], "busy": 0},
                "_sid_proj": mock.Mock(), "time": types.SimpleNamespace(time=lambda: NOW)}
        for k in ("_note_bg_done", "_wreck_stamp", "mark_cleared", "_note_transition", "_note_ctx", "ext_children", "term_attach"):
            pats[k] = lambda *a, **k: None
        with contextlib.ExitStack() as st:
            for k, v in pats.items():
                st.enter_context(mock.patch.object(SS, k, v))
            rows = SS._sessions(12, 40)
        self.assertEqual((len(rows), "s41" in [r["sid"] for r in rows], "s42" in [r["sid"] for r in rows]), (41, True, False))
        with mock.patch.object(LD, "sessions_cached", lambda **k: (rows, True)), mock.patch.object(LD, "live_cwds", dict), \
                mock.patch.object(S, "sessions_cached", lambda **k: (rows, True)), mock.patch.object(S, "live_cwds", dict):
            self.assertEqual([r["sid"] for r in LD._live_in(app, os.path.join(app, ".git")) or ()], ["s41"])
            self.assertEqual([r["sid"] for r in S._live_in(app) or ()], ["s41"])


class Resumed(unittest.TestCase):
    def test_session_resumed_after_the_rows_were_built(self):
        app = os.path.realpath(os.path.join(os.sep, "w", "app"))
        rows = [{"sid": "s-1", "cwd": "/w/other", "repos": [app], "state": "done"}]
        for sids, want in ((("s-1",), ["s-1"]), ((), [])):             # its process runs again · it really ended
            for mod, args in ((LD, (app, os.path.join(app, ".git"))), (S, (app,))):
                with self.subTest(mod=mod.__name__, sids=sids), mock.patch.object(mod, "live_cwds", dict), \
                        _state(LV, sids, {"7": {"sessionId": "s-1", "cwd": "/w/other"}}), \
                        mock.patch.object(mod, "sessions_cached", lambda **k: (rows, True)):
                    self.assertEqual([r["sid"] for r in mod._live_in(*args)], want)


class NoProcess(unittest.TestCase):
    """A `noproc` row: a job that waits for an answer after its process ended."""
    APP = os.path.realpath(os.path.join(os.sep, "w", "app"))
    ROW = {"sid": "s-1", "cwd": "/w/other", "repos": [APP], "state": "ask", "noproc": True}

    def live(self, sids, known=True, row=None, **kw):
        out = []
        for mod, args in ((LD, (self.APP, os.path.join(self.APP, ".git"))), (S, (self.APP,))):
            with mock.patch.object(mod, "live_cwds", dict), mock.patch.object(LD, "lookup_unknown", lambda: not known), \
                    _state(LV, sids, **kw), mock.patch.object(mod, "sessions_cached", lambda **k: ([row or self.ROW], True)):
                got = mod._live_in(*args)
                out.append(got if got is None else [r["sid"] for r in got])
        self.assertEqual(out[0], out[1])
        return out[0]

    def test_noproc_row_is_not_live(self):
        self.assertEqual(self.live(()), [])
        self.assertEqual(self.live((), row={k: v for k, v in self.ROW.items() if k != "noproc"}), ["s-1"])

    def test_noproc_row_resumed_since_stays_live(self):
        self.assertEqual(self.live(("s-1",), view={"7": {"sessionId": "s-1", "cwd": "/w/other"}}), ["s-1"])

    def test_noproc_row_is_live_while_the_official_list_is_unknown(self):
        self.assertEqual(self.live((), known=False), ["s-1"])

    def test_noproc_row_resumed_in_a_folder_nobody_can_name(self):
        self.assertIsNone(self.live(("s-1",), row=dict(self.ROW, repos=[])))


if __name__ == "__main__":
    unittest.main()
