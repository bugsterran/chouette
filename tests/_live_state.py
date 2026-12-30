"""Liveness state for the tests of live_dirs, git_write and srcedit (`_live_in`, `_unlisted`): no process, no clock, no live file."""
import contextlib
import types
from unittest import mock

from tests._load import chouette

NOW = 1.8e9
SEEN = chouette("live").guard_seen


class Procs:
    """What a fake `ps` and `lsof` answer: `table` = {pid: (argv, cwd or None)}, `rc` of `ps`, `view` = the official list."""

    def __init__(self):
        self.table, self.rc, self.view = {}, 0, {}

    def run(self, argv, **_kw):
        if argv[0] == "ps":
            rows = ["1 0 0.0 9 /sbin/launchd"] + ["%s 1 0.0 9 %s" % (p, a) for p, (a, _c) in self.table.items()]
            return types.SimpleNamespace(stdout="" if self.rc else "\n".join(rows) + "\n", returncode=self.rc)
        hit = [(p, self.table[p][1]) for p in argv[-1].split(",") if p in self.table and self.table[p][1]]
        return types.SimpleNamespace(stdout="".join("p%s\nfcwd\nn%s\n" % x for x in hit), returncode=0)

    def kill(self, pid, _sig):
        if str(pid) not in self.table:
            raise ProcessLookupError(pid)


@contextlib.contextmanager
def procs(mod, live):
    """The real `live` (the liveness call `mod` imports) as macOS runs it over a `Procs` table; the clock stands still."""
    lv, lp, la = chouette("live"), chouette("live_probe"), chouette("live_agents")
    p, clock, G = Procs(), types.SimpleNamespace(time=lambda: NOW), types.SimpleNamespace()
    pats = [(mod, "live_cwds", live), (lv, "guard_seen", SEEN), (lp, "_guard", G), (lv, "_guard", G), (lv, "_ps_snap", lp._ps_snap), (lv, "agent_view", lambda: p.view), (la, "_av_held", {}),
            (lv, "_live_sids", [0.0, set()]), (lv, "_live_pid_cwd", [0.0, {}]), (lv, "_live_cache", (0.0, set())),
            (lv, "_live_retired", [set()]), (lv, "_av_argv", {}), (lv, "_reg_dirs", lambda: []),
            (lv, "_sid_transcript", lambda s: s + ".jsonl"), (lv, "_sid_claim_stale", lambda s, c: False),
            (lv, "_slow_why", lambda: []), (lv, "warn_once", lambda *a, **k: None), (lp, "_stale", {}),
            (lp, "_ps_snap_cache", [0.0, None]), (lp, "_ps_res", [0.0, {}]), (lp, "_ps_snap_fail", [0.0, None]),
            (lp.os, "kill", p.kill)]
    pats += [(m, k, v) for m in (lv, lp) for k, v in (("IS_MAC", True), ("subprocess", p), ("time", clock))]
    with contextlib.ExitStack() as st:
        for m, name, val in pats:
            st.enter_context(mock.patch.object(m, name, val))
        yield p


@contextlib.contextmanager
def _state(lv, sids=(), view=None, snap=(), cwds=None):
    """The ids `live_cwds()` saw running, the official list, the process list and the cwd per pid."""
    with contextlib.ExitStack() as st:
        st.enter_context(mock.patch.object(lv, "guard_seen", lambda: (set(sids), view or {}, list(snap), dict(cwds or {}))))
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
