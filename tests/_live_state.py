"""Liveness state for the tests of live_dirs, git_write and srcedit (`_live_in`, `_unlisted`): no process, no clock, no live file."""
import contextlib
import types
from unittest import mock

NOW = 1.8e9


@contextlib.contextmanager
def _state(lv, sids=(), view=None, snap=(), cwds=None):
    """The ids `live_cwds()` saw running, the official list, the process list and the cwd per pid."""
    with contextlib.ExitStack() as st:
        for name, val in (("_live_sids", [NOW, set(sids)]), ("agent_view", lambda: view), ("_ps_snap", lambda: list(snap)),
                          ("_live_pid_cwd", [NOW, dict(cwds or {})])):
            st.enter_context(mock.patch.object(lv, name, val))
        yield


def live_state(tc, lv):
    """No running session for the whole test `tc`."""
    cm = _state(lv)
    cm.__enter__()
    tc.addCleanup(cm.__exit__, None, None, None)


def unlisted(lv, here, other):
    """(name, state with a running session in `here` that has no row, the same in `other`), one per way it is known."""
    helper = {"9": here}          # a claude process that is no session of its own (background host, parked terminal)
    for name, args in (("official", lambda d: {"view": {"7": {"sessionId": "s-1", "cwd": d}}}),
                       ("resume argv", lambda d: {"snap": [("7", "1", "claude --resume s-1")], "cwds": {"7": d}}),
                       ("continue argv", lambda d: {"snap": [("7", "1", "claude -c")], "cwds": {"7": d}})):
        a, b = args(here), args(other)
        b["cwds"] = dict(helper, **b.get("cwds", {}))
        b["snap"] = list(b.get("snap", ())) + [("9", "1", "claude")]
        yield name, _state(lv, ["s-1"], **a), _state(lv, ["s-1"], **b)


@contextlib.contextmanager
def snapshot(mod, ss, age, rows):
    """The real `sessions_cached` with a snapshot `age` s old (0 = none yet) and a refresh that never finishes."""
    with mock.patch.object(ss, "time", types.SimpleNamespace(time=lambda: NOW)), \
            mock.patch.object(ss, "_SNAP", {"at": NOW - age if age else 0, "rows": rows, "busy": 0}), \
            mock.patch.object(ss, "_REFRESH", {"on": False}), mock.patch.object(ss, "_refresh_run", lambda: None), \
            mock.patch.object(mod, "LIVE_WAIT_S", 0), mock.patch.object(mod, "sessions_cached", ss.sessions_cached):
        yield
