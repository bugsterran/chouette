"""agent_view() asks every signed-in account (CLAUDE_CONFIG_DIR) and merges by pid; a failing account is
reported by agent_view_unknown() instead of hiding the others. Single account = one call, env unchanged.

No live processes, clock or account dirs: subprocess, time, warn_once, bin_path, rich_env and claude_roots are
replaced on the live_agents module.
"""
import json
import os
import subprocess as _real_sp
import types
import unittest
from unittest import mock

from tests._load import chouette

lp = chouette("live_probe")
la = chouette("live_agents")

HOME = "/nohome"
PRIM = HOME + "/.claude-main"
WORK = HOME + "/.claude-work"
DEFAULT = HOME + "/.claude"


class _Clock:
    def __init__(self, t=50_000.0):
        self.t = t

    def time(self):
        return self.t


class _Sub:
    """subprocess stand-in keyed by the CLAUDE_CONFIG_DIR the call carries ("" = unset)."""
    TimeoutExpired = _real_sp.TimeoutExpired

    def __init__(self, outs):
        self.outs, self.calls = outs, []

    def run(self, argv, env=None, **kw):
        d = (env or {}).get("CLAUDE_CONFIG_DIR", "")
        self.calls.append((list(argv), dict(env or {})))
        v = self.outs[d]
        if isinstance(v, BaseException):
            raise v
        return mock.Mock(stdout=v, returncode=0)


def _rows(*pids):
    return json.dumps([{"pid": p, "sessionId": "s%d" % p} for p in pids])


def _job(sid, **kw):
    """A listed background job that waits for an answer and has no process."""
    return dict({"id": "ab12", "sessionId": sid, "kind": "background", "state": "blocked", "cwd": "/w",
                 "name": "free text", "waitingFor": "free text"}, **kw)


class AgentViewAccounts(unittest.TestCase):
    def setUp(self):
        self.clock = _Clock()
        self.sub = _Sub({})
        self.accs = [{"dir": PRIM, "label": "main", "primary": True}]
        roots = types.SimpleNamespace(accounts=lambda: [dict(a) for a in self.accs], SCAN_HOME=HOME)
        base_env = {"PATH": "/bin", "CLAUDE_CONFIG_DIR": PRIM}
        self.signed = {PRIM, WORK, DEFAULT}
        # ⚠_av_accounts passes realpath(dir): on Windows "/nohome/x" becomes "D:\\nohome\\x", so compare realpaths.
        for name, val in (("_av_signed_in", lambda d: d in {os.path.realpath(s) for s in self.signed}),
                          ("time", self.clock), ("subprocess", self.sub), ("claude_roots", roots),
                          ("warn_once", lambda key, msg, **kw: None), ("bin_path", lambda n: n),
                          ("bin_forget", lambda n: None), ("rich_env", lambda: dict(base_env)),
                          ("_slow_why", lambda: [])):
            p = mock.patch.object(la, name, val)
            p.start()
            self.addCleanup(p.stop)
        p = mock.patch.object(lp, "time", self.clock)    # `_stale_mark` stays in live_probe and reads its clock
        p.start()
        self.addCleanup(p.stop)
        self.kicks = []

        def spawn(fn):                  # background refresh runs inline, so the cache is filled when kick returns
            self.kicks.append(fn)
            fn()
        p = mock.patch.object(la._AV_BG, "spawn", spawn)
        p.start()
        self.addCleanup(p.stop)
        saved = (list(la._av_cache), list(la._av_fail), dict(la._av_acct), set(la._av_unknown), dict(lp._stale))

        def restore():
            la._av_cache[:], la._av_fail[:] = saved[0], saved[1]
            la._av_acct.clear(), la._av_acct.update(saved[2])
            la._av_unknown.clear(), la._av_unknown.update(saved[3])
            lp._stale.clear(), lp._stale.update(saved[4])
        self.addCleanup(restore)
        la._av_cache[:] = [0.0, None]
        la._av_fail[:] = [0.0]
        la._av_acct.clear()
        la._av_unknown.clear()
        p = mock.patch.dict(la._av_waiting, clear=True)
        p.start()
        self.addCleanup(p.stop)

    def two(self):
        self.accs.append({"dir": WORK, "label": "work", "primary": False})

    def test_single_account_one_call_env_unchanged(self):
        self.sub.outs[PRIM] = _rows(1)
        self.assertEqual(set(la.agent_view()), {"1"})
        self.assertEqual(len(self.sub.calls), 1)
        self.assertEqual(self.sub.calls[0][1], {"PATH": "/bin", "CLAUDE_CONFIG_DIR": PRIM})
        self.assertEqual(la.agent_view_unknown(), set())

    def test_union_of_accounts(self):
        self.two()
        self.sub.outs[PRIM] = _rows(1)
        self.sub.outs[WORK] = _rows(2, 3)
        self.assertEqual(set(la.agent_view()), {"1", "2", "3"})
        self.assertEqual(la.agent_view_unknown(), set())
        self.assertEqual(la._av_cache[1], la.agent_view())   # term.py reads the merged view here

    def test_duplicate_realpath_asked_once(self):
        self.accs.append({"dir": PRIM, "label": "again", "primary": False})
        self.sub.outs[PRIM] = _rows(1)
        la.agent_view()
        self.assertEqual(len(self.sub.calls), 1)

    def test_one_failing_keeps_others_and_is_negative_cached(self):
        self.two()
        self.sub.outs[PRIM] = _rows(1)
        self.sub.outs[WORK] = _real_sp.TimeoutExpired("claude", 6)
        self.assertEqual(set(la.agent_view()), {"1"})
        self.assertEqual(la.agent_view_unknown(), {"work"})
        n = len(self.sub.calls)
        self.clock.t += la.AGENTS_TTL + 1                      # primary refreshes, dead account does not fork
        la.agent_view()
        self.assertEqual([c[1].get("CLAUDE_CONFIG_DIR") for c in self.sub.calls[n:]], [PRIM])

    def test_stale_value_served_and_refreshed_in_background(self):
        self.sub.outs[PRIM] = _rows(1)
        la.agent_view()                                          # cold start: inline, no background run
        self.assertEqual((len(self.sub.calls), len(self.kicks)), (1, 0))
        self.sub.outs[PRIM] = _rows(2)
        self.clock.t += la.AGENTS_MAX_AGE + 1                    # stale but younger than AGENTS_STALE_S
        with mock.patch.object(la._AV_BG, "spawn", lambda fn: self.kicks.append(fn)):   # refresh not run yet
            self.assertEqual(set(la.agent_view()), {"1"})        # last value, no CLI call on the request path
            self.assertEqual(set(la.agent_view()), {"1"})        # second request while running: no second kick
        self.assertEqual((len(self.sub.calls), len(self.kicks)), (1, 1))
        la._AV_BG._on.clear()
        self.kicks[0]()                                          # the background run lands
        self.assertEqual(set(la.agent_view()), {"2"})

    def test_all_failing_is_none(self):
        self.two()
        self.sub.outs[PRIM] = ValueError("x")
        self.sub.outs[WORK] = ValueError("x")
        self.assertIsNone(la.agent_view())
        self.assertEqual(la.agent_view_unknown(), {"", "work"})

    def test_default_dir_runs_without_config_var(self):
        self.accs.append({"dir": DEFAULT, "label": "default", "primary": False})
        self.sub.outs[PRIM] = _rows(1)
        self.sub.outs[""] = _rows(9)
        self.assertEqual(set(la.agent_view()), {"1", "9"})
        # Accounts are asked on parallel threads, so call order is not fixed.
        self.assertEqual(sorted(c[1].get("CLAUDE_CONFIG_DIR") or "" for c in self.sub.calls), ["", PRIM])

    def test_accounts_asked_in_parallel(self):
        # Each stand-in call waits for the other account's call: a sequential loop (or one shared lock) breaks the
        # barrier and both accounts end up unknown.
        import threading
        self.two()
        self.sub.outs[PRIM] = _rows(1)
        self.sub.outs[WORK] = _rows(2)
        gate = threading.Barrier(2, timeout=5)
        run = self.sub.run

        def meet(argv, env=None, **kw):
            gate.wait()
            return run(argv, env=env, **kw)
        with mock.patch.object(self.sub, "run", meet):
            self.assertEqual(set(la.agent_view()), {"1", "2"})
        self.assertEqual(la.agent_view_unknown(), set())

    def test_request_path_stays_on_the_caller_thread(self):
        # The request-path flag is thread-local: helper threads there would spawn inline instead of kicking.
        self.two()
        self.sub.outs[PRIM] = _rows(1)
        self.sub.outs[WORK] = _rows(2)
        import threading
        seen = []
        run = self.sub.run

        def where(argv, env=None, **kw):
            seen.append(threading.current_thread())
            return run(argv, env=env, **kw)
        with mock.patch.object(la, "on_request_path", lambda: True), mock.patch.object(self.sub, "run", where):
            self.assertEqual(set(la.agent_view()), {"1", "2"})
        self.assertEqual(seen, [threading.current_thread()] * 2)

    def test_never_signed_in_dir_is_not_asked(self):
        # The CLI would create .claude.json + backups/ in a dir it never ran in; such a dir runs nothing.
        self.two()
        self.signed.discard(WORK)
        self.sub.outs[PRIM] = _rows(1)
        self.assertEqual(set(la.agent_view()), {"1"})
        self.assertEqual([c[1].get("CLAUDE_CONFIG_DIR") for c in self.sub.calls], [PRIM])
        self.assertEqual(la.agent_view_unknown(), set())

    def test_never_signed_in_dir_does_not_hide_failed_primary(self):
        self.two()
        self.signed.discard(WORK)
        self.sub.outs[PRIM] = ValueError("x")
        self.assertIsNone(la.agent_view())                      # unknown, not a false "no sessions"

    def test_pidless_blocked_kept_apart_from_pid_view(self):
        self.sub.outs[PRIM] = json.dumps([
            {"pid": 1, "sessionId": "s1"}, _job("w1"), _job("s1"),                  # s1: its process runs again
            _job("w2", state="working"), _job("w3", kind="interactive"), _job(["bad"]), _job(None), "junk"])
        self.assertEqual(set(la.agent_view()), {"1"})
        self.assertEqual(la.waiting_view(), {"w1": {"sessionId": "w1", "id": "ab12", "kind": "background",
                                                    "state": "blocked", "cwd": "/w"}})   # no name, no waitingFor

    def test_waiting_survives_failed_lookup_and_clears_on_success(self):
        self.sub.outs[PRIM] = json.dumps([_job("w1")])
        self.assertEqual(la.agent_view(), {})
        for bad in (_real_sp.TimeoutExpired("claude", 6), ValueError("x"), FileNotFoundError("claude")):
            self.sub.outs[PRIM] = bad
            self.clock.t += la.AGENTS_STALE_S + 1
            self.assertIsNone(la.agent_view())
            self.assertEqual(set(la.waiting_view()), {"w1"})
        self.assertTrue(la.lookup_unknown())
        self.sub.outs[PRIM] = "[]"
        self.clock.t += la.AGENTS_FAIL_TTL + 1
        self.assertEqual((la.agent_view(), la.waiting_view(), la.lookup_unknown()), ({}, {}, False))

    def test_waiting_per_account(self):
        self.sub.outs[PRIM] = json.dumps([_job("w1")])
        la.agent_view()
        self.two()
        self.assertEqual(la.waiting_view(), {})                 # the one-account answer is not one of these accounts'
        self.sub.outs[PRIM], self.sub.outs[WORK] = _rows(1), json.dumps([_job("w2")])
        la.agent_view()
        self.assertEqual(set(la.waiting_view()), {"w2"})
        self.sub.outs[PRIM], self.sub.outs[WORK] = json.dumps([_job("w3")]), ValueError("x")
        self.clock.t += la.AGENTS_STALE_S + 1
        self.assertEqual(la.agent_view(), {})
        self.assertEqual(set(la.waiting_view()), {"w2", "w3"})  # one account failed: its last answer stays
        self.assertTrue(la.lookup_unknown())
        self.accs.pop()                                         # account removed
        self.sub.outs[PRIM] = "[]"
        self.clock.t += la.AGENTS_STALE_S + 1
        la.agent_view()
        self.assertEqual(la.waiting_view(), {})


if __name__ == "__main__":
    unittest.main()


class AgentViewSigHolds(unittest.TestCase):
    """A slow CLI past AGENTS_STALE_S keeps the last value while the registry signature is unchanged."""

    def setUp(self):
        AgentViewAccounts.setUp(self)            # same stand-ins; not a subclass so the account tests do not rerun
        self.sig = ("pid1", "s1")
        p = mock.patch.object(la, "_av_registry_sig", lambda d: self.sig)
        p.start()
        self.addCleanup(p.stop)
        saved = dict(la._av_sigs)
        self.addCleanup(lambda: (la._av_sigs.clear(), la._av_sigs.update(saved)))
        la._av_sigs.clear()

    def _age_and_fail(self):
        self.sub.outs[PRIM] = _rows(1)
        self.assertEqual(set(la.agent_view()), {"1"})
        self.sub.outs[PRIM] = _real_sp.TimeoutExpired("claude", 6)
        for _ in range(4):                       # several failed safety refreshes, past the stale window
            self.clock.t += max(la.AGENTS_MAX_AGE, la.AGENTS_FAIL_TTL) + 1
            v = la.agent_view()
        self.assertGreater(self.clock.t - la._av_cache[0], la.AGENTS_STALE_S)
        return v

    def test_unchanged_signature_keeps_last_value(self):
        self.assertEqual(set(self._age_and_fail()), {"1"})

    def test_changed_signature_still_expires(self):
        self.sub.outs[PRIM] = _rows(1)
        la.agent_view()
        self.sig = ("pid2", "s2")                # a session started or ended: the old answer may be wrong
        self.sub.outs[PRIM] = _real_sp.TimeoutExpired("claude", 6)
        self.clock.t += la.AGENTS_STALE_S + 1
        self.assertIsNone(la.agent_view())
