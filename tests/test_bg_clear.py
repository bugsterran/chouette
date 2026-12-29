"""Background shells that outlive /clear: shown once on the newest live session, closed by the successor's lines (#414).
Synthetic transcripts in a temp dir, frozen clock, no processes."""
import json
import os
import shutil
import tempfile
import time
import types
import unittest
from unittest import mock

from tests import _clock
from tests._load import chouette

ss = chouette("sessions")
sch = chouette("sessions_children")
sc = chouette("sess_clear")
bt = chouette("bgtasks")
bp = chouette("bgtasks_parse")
bo = chouette("bgtasks_open")

NOW = _clock.NOW
CWD = "/w/proj"
A, B, C, D = ("%s-0000-4000-8000-000000000001" % (x * 8) for x in "abcd")
H = 3600


def _ts(at):
    return time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime(at))


class _Base(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.d, True)
        self.saved_file = os.path.join(self.d, "bg-open.json")
        self.live, self.agents, self.warned, self.cards = set(), {}, [], []
        self.files, self.cache = {}, {}
        self.start()
        stubs = [
            (sc, "CLEAR_FILE", os.path.join(self.d, "clears.jsonl")),
            (bo, "BG_OPEN_FILE", self.saved_file), (bo, "_bg_open_prev", {}), (bo, "_bg_open_saved", {}),
            (bp, "BG_DROP", os.path.join(self.d, "drop.txt")), (bp, "ALIVE_FILE", os.path.join(self.d, "alive.json")),
            (bt, "boot_time", lambda: 0),
            (ss, "live_cwds", lambda: {}), (ss, "sid_alive", lambda s: s in self.live),
            (ss, "_sess_state", lambda cwd, shape, live, *a, **k: "wait" if k.get("sid") in self.live else "done"),
            (ss, "_recent_age", lambda now, h: []), (ss, "_recent_transcripts", lambda now, h, live: self.listed()),
            (ss, "_parse_transcript", self.parse), (ss, "_continued", lambda fp: ""),
            (ss, "_parse_cache", types.SimpleNamespace(get=lambda k, d=None: None, put=lambda k, v: None)),
            (ss, "_session_row", self.row), (ss, "_row_acct", lambda sid, fp: {}),
            (ss, "_note_bg_done", lambda fp, r: self.cards.extend((r["sid"], x[1]) for x in bt._bg_finished.pop(fp, []))),
            (ss, "codex_env_dedupe", lambda rows: rows), (ss, "_subs_mt", lambda sd: 0),
            (ss, "_sid_proj", types.SimpleNamespace(put=lambda k, v: None)),
            (ss, "warn_once", lambda *a, **k: self.warned.append(a[0])),
            (sch, "_team_row", lambda fp: None), (sch, "plm_of", lambda s, n: None), (sch, "_mon_rows", lambda *a: []),
            (sch, "_wf_sets", lambda *a: ([], [])), (sch, "_pl_off", lambda *a: False),
            (sch.pl_runs, "pl_model", lambda *a: []), (sch.pl_runs, "pl_none", lambda s: None)]
        stubs += [(ss, k, lambda *a, **k: None) for k in ("_note_transition", "_note_ctx", "ext_children", "term_attach",
                                                          "_wreck_stamp")]
        stubs += [(ss, k, lambda: []) for k in ("ext_rows", "ext_rollout_rows", "ext_presence_rows")]
        if hasattr(bt, "agent_view"):
            stubs.append((bt, "agent_view", lambda: self.agents))
        for m, k, v in stubs:
            p = mock.patch.object(m, k, v)
            p.start()
            self.addCleanup(p.stop)
        self.clk = _clock.frozen(ss, bt, bp, bo, chouette("agents"), chouette("file_owner"))
        self.clk.__enter__()
        self.addCleanup(self.clk.__exit__, None, None, None)
        self.addCleanup(self.start)

    def start(self):
        """Forget everything this process learned about the temp transcripts and the test ids."""
        for m in (bt._bg_open, bt._bg_open_at, bt._bg_offset, bt._bg_finished, getattr(bp, "_bg_preds", {})):
            for fp in [f for f in m if f.startswith(self.d)]:
                m.pop(fp, None)
        for fp in [f for f in bt._bg_seeded if f.startswith(self.d)]:
            bt._bg_seeded.discard(fp)
        for m in (bp._bg_popped, bp._bg_dropped):
            for k in [k for k in m if str(k).startswith("CLR")]:
                m.pop(k, None)

    def restart(self):
        self.start()
        bo._bg_open_prev = bo._bg_open_load(self.saved_file)
        bo._bg_open_saved = {k: dict(v) for k, v in bo._bg_open_prev.items()}

    # --- fixtures
    def fp(self, sid):
        return os.path.join(self.d, sid + ".jsonl")

    def write(self, path, *recs):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "a", encoding="utf-8") as f:
            for r in recs:
                f.write(json.dumps(r, separators=(",", ":")) + "\n")

    def sess(self, sid, at, live=False):
        self.write(self.fp(sid), {"type": "user", "timestamp": _ts(at), "message": {"content": "go"}})
        self.touch(sid, at)
        if live:
            self.live.add(sid)

    def touch(self, sid, at):
        os.utime(self.fp(sid), (at, at))
        self.files[sid] = at

    def launch(self, path, tid, at, lab, quiet=0):
        out = os.path.join(self.d, "tasks", "id" + tid.lower() + ".output")
        os.makedirs(os.path.dirname(out), exist_ok=True)
        open(out, "w", encoding="utf-8").close()
        os.utime(out, (NOW - quiet, NOW - quiet))
        self.write(path, {"type": "assistant", "timestamp": _ts(at), "message": {"content": [
            {"type": "tool_use", "id": tid, "name": "Bash",
             "input": {"command": "x", "description": lab, "run_in_background": True}}]}},
            {"type": "user", "timestamp": _ts(at), "message": {"content": [
                {"type": "tool_result", "tool_use_id": tid, "content":
                 "Command running in background with ID: id%s. Output is being written to: %s" % (tid.lower(), out)}]}})

    def notice(self, sid, tid, at):
        self.write(self.fp(sid), {"type": "queue-operation", "operation": "enqueue", "timestamp": _ts(at), "content":
                   "<task-notification>\n<task-id>id%s</task-id>\n<tool-use-id>%s</tool-use-id>\n"
                   "<status>completed</status>\n<summary>done</summary>\n</task-notification>" % (tid.lower(), tid)})

    def stop(self, sid, tid, at):
        self.write(self.fp(sid), {"type": "user", "timestamp": _ts(at), "message": {"content": [
            {"type": "tool_result", "tool_use_id": "CLRstop", "content": json.dumps(
                {"message": "Successfully stopped task: id%s (x)" % tid.lower(), "task_id": "id" + tid.lower()})}]}})

    def clear(self, old, new, at, pid="77"):
        self.write(sc.CLEAR_FILE, {"at": int(at), "pid": pid, "old": old, "new": new})
        sc._clr_cache["key"] = None

    # --- the poll
    def listed(self):
        return sorted(((at, self.fp(s)) for s, at in self.files.items() if s in self.live or NOW - at <= 12 * H), reverse=True)

    def parse(self, fp):
        sub, bgs, mon = bt._running_bg(fp)
        return {"sid": os.path.basename(fp)[:-6], "cwd": CWD, "sub": sub, "bgs": bgs, "mon": mon, "task": ""}

    def row(self, fp, mt, now, live, p, stale=False):
        dead = stale or p["sid"] not in self.live
        return dict(sch._row_children(fp, p, now, dead, "run"), sid=p["sid"], ageSec=0, state="done" if dead else "wait",
                    nbg=len(p.get("bgs") or []))

    def poll(self):
        rows = {r["sid"]: r for r in ss._sessions(12, 41)}
        self.assertEqual(self.warned, [])
        return rows

    def labs(self, rows=None):
        return {s: sorted(b["lab"] for b in r["bgs"]) for s, r in (rows or self.poll()).items() if r["bgs"]}

    def saved(self):
        try:
            with open(self.saved_file, encoding="utf-8") as f:
                return sorted(k for r in json.load(f).values() for k in r)
        except OSError:
            return []

    def abc(self, age=2 * H):
        """A -> B -> C in one process, C live; one shell by A's main turn, one by A's subagent, one by C itself."""
        t = NOW - age
        self.sess(A, t)
        self.launch(self.fp(A), "CLRmain", t + 10, "Dev server", quiet=2000)
        self.launch(os.path.join(self.d, A, "subagents", "agent-x.jsonl"), "CLRsub", t + 20, "Sub server")
        self.touch(A, t + 30)
        self.clear(A, B, t + 100)
        self.sess(B, t + 101)
        self.clear(B, C, t + 200)
        self.sess(C, NOW - 60, live=True)


class ShownAcrossClear(_Base):
    def test_once_on_newest_with_every_count(self):
        self.abc()
        self.launch(self.fp(C), "CLRown", NOW - 60, "Own")
        self.touch(C, NOW - 60)
        rows = self.poll()
        self.assertEqual(self.labs(rows), {C: ["Dev server", "Own", "Sub server"]})
        r = rows[C]
        self.assertEqual((r["runmin"]["bg"], r["nbg"]), (119, 3))
        self.assertEqual((r["bgIdle"]["n"], r["bgIdle"]["idle"], r["bgLong"]["n"], r["bgLong"]["long"]), (3, 1, 3, 2))
        self.assertNotIn("bgIdle", rows[A])
        self.assertNotIn(self.d, json.dumps(rows))            # no output path on a row

    def test_parse_result_not_changed(self):
        self.abc()
        got = {}
        with mock.patch.object(ss, "_parse_transcript", lambda fp: got.setdefault(fp, self.parse(fp))):
            self.poll()
        self.assertEqual(got[self.fp(C)]["bgs"], [])
        self.assertNotIn("bgv", got[self.fp(C)])

    def test_ended_successor_shows_nothing(self):
        self.abc()
        self.live.clear()
        self.assertEqual(self.labs(), {})

    def test_other_process_same_cwd(self):
        self.abc()
        self.live = {D}
        self.sess(D, NOW - 30, live=True)
        self.assertEqual(self.labs(), {})
        self.live.add(C)
        self.assertEqual(self.labs(), {C: ["Dev server", "Sub server"]})

    def test_successor_resumed_in_another_process(self):
        self.abc()
        self.agents = {"88": {"sessionId": C}}
        self.assertEqual(self.labs(), {})
        self.agents = {"77": {"sessionId": C}}
        self.assertEqual(self.labs(), {C: ["Dev server", "Sub server"]})

    def test_link_of_another_pid_ends_the_chain(self):
        self.abc()
        os.remove(sc.CLEAR_FILE)
        self.clear(A, B, NOW - 2 * H + 100, pid="66")
        self.clear(B, C, NOW - 2 * H + 200)
        self.assertEqual(self.labs(), {})

    def test_predecessor_resumed_elsewhere_and_cleared_again(self):
        # A ran in pid 77, was resumed in pid 99, started «Second» there and was cleared to D
        self.abc()
        self.launch(self.fp(A), "CLRnew", NOW - H, "Second")
        self.touch(A, NOW - H)
        self.live.add(A)
        self.assertEqual(self.labs(), {A: ["Second"], C: ["Dev server", "Sub server"]})
        self.live.discard(A)
        self.clear(A, D, NOW - 600, pid="99")
        self.sess(D, NOW - 500, live=True)
        self.assertEqual(self.labs(), {D: ["Second"], C: ["Dev server", "Sub server"]})


class ClosedAcrossClear(_Base):
    def test_notice_in_successor(self):
        self.abc()
        self.poll()
        self.assertEqual(self.saved(), ["CLRmain", "CLRsub"])
        self.notice(C, "CLRmain", NOW - 5)
        self.assertEqual(self.labs(), {C: ["Sub server"]})
        self.assertEqual(self.saved(), ["CLRsub"])
        self.assertEqual(self.cards, [(C, "Dev server")])
        self.stop(C, "CLRsub", NOW - 4)
        self.assertEqual(self.labs(), {})
        self.assertEqual(self.saved(), [])
        self.assertEqual(self.cards, [(C, "Dev server")])     # a stopped shell is not a completion

    def test_clear_again_after_the_notice(self):
        self.abc()
        self.poll()
        self.notice(C, "CLRmain", NOW - 50)
        self.poll()
        self.live = {D}
        self.clear(C, D, NOW - 40)
        self.sess(D, NOW - 30, live=True)
        self.assertEqual(self.labs(), {D: ["Sub server"]})
        self.restart()
        self.assertEqual(self.labs(), {D: ["Sub server"]})    # the launch line is read again, its notice too

    def test_stopped_ids_of_a_resumed_session(self):
        self.abc()
        self.poll()
        self.write(self.fp(C), {"type": "user", "timestamp": _ts(NOW - 5), "message": {"content":
                   "<task-notification>\n<summary>2 tasks didn't finish before the previous session ended. "
                   "Task ids: idclrmain, idclrsub</summary>\n</task-notification>"}})
        self.assertEqual(self.labs(), {})
        self.assertEqual(self.saved(), [])


class AfterRestart(_Base):
    def old_chain(self):
        """The viewer saw A's shells, then restarted when A and B were past the 12 h list."""
        self.abc(20 * H)
        self.live.update((A, B))
        self.poll()
        self.live -= {A, B}
        self.assertEqual(self.saved(), ["CLRmain", "CLRsub"])

    def test_shows_and_closes(self):
        self.old_chain()
        self.restart()
        rows = self.poll()
        self.assertEqual(list(rows), [C])
        self.assertEqual(self.labs(rows), {C: ["Dev server", "Sub server"]})
        self.notice(C, "CLRmain", NOW - 5)
        self.stop(C, "CLRsub", NOW - 5)
        self.assertEqual(self.labs(), {})
        self.assertEqual(self.saved(), [])

    def test_closed_while_the_viewer_was_down(self):
        self.old_chain()
        self.notice(B, "CLRmain", NOW - 19 * H)               # B is not scanned any more
        self.touch(B, NOW - 19 * H)
        self.notice(C, "CLRsub", NOW - 5)
        self.restart()
        self.assertEqual(self.labs(), {})
        self.assertEqual(self.saved(), [])

    def test_closed_before_the_seed_window(self):
        self.abc()
        self.poll()
        self.notice(C, "CLRmain", NOW - 50)
        self.stop(C, "CLRsub", NOW - 50)
        self.write(self.fp(C), {"type": "user", "timestamp": _ts(NOW - 40), "message": {"content": "x" * 4000}})
        self.restart()                                        # A is recent: both launch lines are read again
        with mock.patch.object(bt, "BG_SEED_BYTES", 1000):
            self.assertEqual(self.labs(), {})

    def test_dismiss_reaches_an_unlisted_predecessor(self):
        self.old_chain()
        self.restart()
        self.poll()
        cwds = {self.fp(C): CWD}                              # only a listed session has a known cwd
        self.assertEqual(bt.bg_dismiss("/w/none", "", cwds.get), 0)
        self.assertEqual(bt.bg_dismiss(CWD, "", cwds.get), 2)
        self.assertEqual((self.labs(), self.saved()), ({}, []))
        self.restart()
        self.assertEqual(self.labs(), {})

    def test_old_transcript_not_parsed(self):
        self.old_chain()
        self.restart()
        seen, real = [], bt._bg_lines
        with mock.patch.object(bt, "_bg_lines", lambda fp: seen.append(os.path.basename(fp)[:-6]) or real(fp)):
            self.poll()
        self.assertEqual(seen, [C])


if __name__ == "__main__":
    unittest.main()
