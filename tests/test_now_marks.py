"""now_marks: the «now» line (row nowl/nowa) from hooks/now_mark.py records — R1 builds, R2 turn gating, R3 allow-list/leak, guards."""
import datetime
import importlib.util
import io
import json
import os
import shutil
import tempfile
import unittest
from unittest import mock

from tests._load import ROOT, chouette

M = chouette("now_marks")
S = chouette("sessions")
SID = "0123abcd-4567-89ef-0123-456789abcdef"
AID = "a1b2c3"
NOW = 1_790_000_000
SECRET = "SECRET-91c rm -rf /w/private"


def _hook():
    spec = importlib.util.spec_from_file_location("now_mark_hook", os.path.join(ROOT, "hooks", "now_mark.py"))
    h = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(h)
    return h


class _Base(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.d)
        self.nm = os.path.join(self.d, "nowmark")
        os.mkdir(self.nm)
        for c in (M._NM_MEMO, M._NM_LS, M._NM_TURN):
            c.clear()
            self.addCleanup(c.clear)
        for p in (mock.patch.object(M, "NM_DIR", self.nm), mock.patch.object(M, "_NM_PRUNE_AT", [float(NOW)])):
            p.start()
            self.addCleanup(p.stop)

    def put(self, aid="", raw=None, name=None, **kw):
        rec = {"v": 1, "sid": SID, "u": "toolu_1", "k": "edit", "n": "Edit", "g": "/w/repo/a.py", "t0": NOW - 5}
        if aid:
            rec["aid"] = aid
        rec.update(kw)
        name = name or (SID + ("." + aid if aid else "") + ".json")
        p = os.path.join(self.nm, name)
        with open(p, "w", encoding="utf-8") as f:
            f.write(raw if raw is not None else json.dumps(rec))
        os.utime(p, (NOW - 5, NOW - 5))
        return p


class NowLines(_Base):
    def test_main_and_sub_records(self):                    # R1
        self.put()
        self.put(aid=AID, k="bash", n="Bash", g="Run the tests", t0=NOW - 3, t1=NOW - 1, ok=0)
        main, subs = M.now_lines(SID, 0, NOW)
        self.assertEqual(main, {"k": "edit", "n": "Edit", "g": "/w/repo/a.py", "t0": NOW - 5})
        self.assertEqual(subs, {AID: {"k": "bash", "n": "Bash", "g": "Run the tests", "t0": NOW - 3, "t1": NOW - 1, "ok": 0}})

    def test_no_record_is_none_not_zero(self):
        self.assertEqual(M.now_lines(SID, 0, NOW), (None, {}))
        shutil.rmtree(self.nm)
        self.assertEqual(M.now_lines(SID, 0, NOW), (None, {}))

    def test_r3_unknown_keys_dropped_and_g_cut(self):        # R3
        self.put(k="bash", n="Bash", g="x" * 500, command=SECRET, tool_input={"command": SECRET})
        main, _ = M.now_lines(SID, 0, NOW)
        self.assertEqual(set(main), {"k", "n", "g", "t0"})
        self.assertLessEqual(len(main["g"]), M.NM_DESC_MAX)
        self.assertNotIn("SECRET", json.dumps(main))

    def test_path_cut_and_newlines_flattened(self):
        self.put(g="/w/" + "p" * 600 + "\nline2")
        main, _ = M.now_lines(SID, 0, NOW)
        self.assertEqual(len(main["g"]), M.NM_PATH_MAX)
        self.assertNotIn("\n", main["g"])

    def test_since_and_stale_dropped(self):                 # R2 + NM_MAX_S
        self.put(t0=NOW - 100)
        self.assertIsNone(M.now_lines(SID, NOW - 50, NOW)[0])
        self.assertIsNotNone(M.now_lines(SID, NOW - 200, NOW)[0])
        M._NM_MEMO.clear()
        self.put(t0=NOW - M.NM_MAX_S - 10)
        self.assertIsNone(M.now_lines(SID, 0, NOW)[0])

    def test_guards(self):
        self.put(sid="ffffffff-0000")                       # sid inside != file name
        self.assertIsNone(M.now_lines(SID, 0, NOW)[0])
        self.put(name=SID + "." + AID + ".json", aid="other")   # aid inside != file name
        self.assertEqual(M.now_lines(SID, 0, NOW)[1], {})
        for bad in ({"k": "shell"}, {"n": "Bad name!"}, {"t0": "x"}, {"t0": True}, {"v": 2}):
            M._NM_MEMO.clear()
            self.put(**bad)
            self.assertIsNone(M.now_lines(SID, 0, NOW)[0], bad)
        M._NM_MEMO.clear()
        self.put(raw="{" + " " * (M.NM_READ_MAX + 10) + "}")     # oversize
        self.assertIsNone(M.now_lines(SID, 0, NOW)[0])
        self.assertEqual(M.now_lines("../etc", 0, NOW), (None, {}))
        self.assertEqual(M.now_lines("s1", 0, NOW), (None, {}))

    def test_symlinked_file_and_dir_refused(self):
        real = os.path.join(self.d, "real.json")
        with open(real, "w", encoding="utf-8") as f:
            json.dump({"v": 1, "sid": SID, "k": "edit", "n": "Edit", "g": "/a", "t0": NOW - 5}, f)
        os.symlink(real, os.path.join(self.nm, SID + ".json"))
        self.assertIsNone(M.now_lines(SID, 0, NOW)[0])
        os.unlink(os.path.join(self.nm, SID + ".json"))
        alt = os.path.join(self.d, "alt")
        shutil.move(self.nm, alt)
        os.symlink(alt, self.nm)
        with open(os.path.join(alt, SID + ".json"), "w", encoding="utf-8") as f:
            json.dump({"v": 1, "sid": SID, "k": "edit", "n": "Edit", "g": "/a", "t0": NOW - 5}, f)
        self.assertEqual(M.now_lines(SID, 0, NOW), (None, {}))

    def test_t1_before_t0_and_bool_ok_dropped(self):
        self.put(t1=NOW - 10, ok=1)
        self.assertNotIn("t1", M.now_lines(SID, 0, NOW)[0])
        M._NM_MEMO.clear()
        self.put(t1=NOW - 1, ok=True)
        main = M.now_lines(SID, 0, NOW)[0]
        self.assertEqual(main["t1"], NOW - 1)
        self.assertNotIn("ok", main)

    def test_sub_cap_keeps_open_and_newest(self):
        with mock.patch.object(M, "NM_SUB_MAX", 2):
            self.put(aid="old", t0=NOW - 30, t1=NOW - 29, ok=1)
            self.put(aid="open", t0=NOW - 40)
            self.put(aid="new", t0=NOW - 2, t1=NOW - 1, ok=1)
            self.assertEqual(sorted(M.now_lines(SID, 0, NOW)[1]), ["new", "open"])

    def test_prune_throttled_and_keeps_fresh(self):
        old = self.put(aid="gone")
        os.utime(old, (NOW - M.NM_KEEP_S - 1, NOW - M.NM_KEEP_S - 1))
        fresh = self.put()
        self.assertEqual(M.prune(NOW + 1), 0)               # within NM_PRUNE_S of the last sweep
        self.assertEqual(M.prune(NOW + M.NM_PRUNE_S), 1)
        self.assertFalse(os.path.exists(old))
        self.assertTrue(os.path.exists(fresh))

    def test_cut_matches_hook(self):                         # one rule, both sides
        h = _hook()
        self.assertEqual((h.DESC_MAX, h.PATH_MAX), (M.NM_DESC_MAX, M.NM_PATH_MAX))
        for s in ("a\nb c  d", "w " * 120, "é" * 90):
            self.assertEqual(h._label("Bash", {"description": s, "command": SECRET}), M._cut("bash", s))
        p = "/w/" + "q\t" * 200
        self.assertEqual(h._label("Edit", {"file_path": p}), M._cut("edit", p))

    def test_reads_hook_output(self):
        h = _hook()
        ev = {"hook_event_name": "PreToolUse", "session_id": SID, "tool_name": "Bash", "tool_use_id": "toolu_9",
              "tool_input": {"command": SECRET, "description": "List files"}}
        with mock.patch.object(h, "MARK_DIR", self.nm), mock.patch.object(h, "_prune", lambda now: None), \
                mock.patch.object(h.time, "time", lambda: NOW - 2), mock.patch.object(h.sys, "stdin", io.StringIO(json.dumps(ev))):
            h.main()
        main, _ = M.now_lines(SID, 0, NOW)
        self.assertEqual(main, {"k": "bash", "n": "Bash", "g": "List files", "t0": NOW - 2})


class RowKeys(_Base):
    def test_row_now_gating(self):                           # R1/R2
        self.put(t0=NOW - 5)
        self.put(aid=AID, t0=NOW - 4)
        r = M.row_now(SID, True, "tool", NOW - 60, NOW)
        self.assertEqual(r["nowl"]["n"], "Edit")
        self.assertIn(AID, r["nowa"])
        for st0 in ("wait", "ask", "unknown", "abort"):
            self.assertNotIn("nowl", M.row_now(SID, True, st0, NOW - 60, NOW), st0)
        self.assertNotIn("nowl", M.row_now(SID, True, "think", NOW - 1, NOW))   # t0 < humanAt
        self.assertEqual(M.row_now(SID, False, "tool", 0, NOW), {})
        shutil.rmtree(self.nm)
        self.assertEqual(M.row_now(SID, True, "tool", 0, NOW), {})              # no record -> no key

    def _transcript(self, end_at, sidechain_at=None):
        fp = os.path.join(self.d, SID + ".jsonl")
        iso = lambda t: datetime.datetime.utcfromtimestamp(t).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"
        lines = [{"type": "assistant", "timestamp": iso(end_at - 2), "message": {"content": [{"type": "text"}]}},
                 {"type": "system", "subtype": "stop_hook_summary", "timestamp": iso(end_at)},
                 {"type": "user", "timestamp": iso(end_at + 30), "message": {"content": "<task-notification>"}}]
        if sidechain_at:
            lines.append({"type": "system", "subtype": "turn_duration", "isSidechain": True, "timestamp": iso(sidechain_at)})
        with open(fp, "w", encoding="utf-8") as f:
            f.write("".join(json.dumps(x) + "\n" for x in lines))
        return fp

    def test_r2_woken_turn_hides_previous_record(self):     # R2: asyncRewake turn, humanAt unchanged
        fp = self._transcript(NOW - 40.5, sidechain_at=NOW - 10)
        self.put(t0=NOW - 50, t1=NOW - 45, ok=1)            # previous turn's finished record
        self.put(aid=AID, t0=NOW - 60)                      # background subagent from the old turn
        r = M.row_now(SID, True, "think", NOW - 600, NOW, fp)
        self.assertNotIn("nowl", r)
        self.assertIn(AID, r["nowa"])                       # subagents are not turn-gated
        self.assertIn("nowl", M.row_now(SID, True, "think", NOW - 600, NOW))     # no transcript = humanAt gate only
        M._NM_MEMO.clear()
        self.put(t0=NOW - 50)                               # previous turn's denied call (no t1)
        self.assertNotIn("nowl", M.row_now(SID, True, "think", NOW - 600, NOW, fp))
        M._NM_MEMO.clear()
        self.put(t0=NOW - 40.2)                             # new Pre in the marker's second: raw t0 compared
        self.assertEqual(M.row_now(SID, True, "tool", NOW - 600, NOW, fp)["nowl"]["t0"], NOW - 41)
        self.assertEqual(M.turn_start(os.path.join(self.d, "missing.jsonl")), 0)

    def test_session_row_carries_nowl_nowa(self):
        self.put(k="bash", n="Bash", g="y" * 200, command=SECRET)
        self.put(aid=AID, k="read", n="Read", g="/w/repo/b.py", t0=NOW - 3, t1=NOW - 2, ok=1)
        p = {"sid": SID, "cwd": "/w/repo", "humanAt": NOW - 60}
        stubs = {"_ctx_window": lambda *a: (1000000, "obs"), "_row_state": lambda *a: ("tool", None, 0, False),
                 "session_repos": lambda *a: [], "session_wrepos": lambda *a: None, "_wt_of": lambda *a: None,
                 "mbox_of": lambda *a: ("", ""), "_projcost_of": lambda *a: 0.0, "_git_state": lambda *a: "",
                 "_row_children": lambda *a: {}, "compacting": lambda *a: None, "perm_wait": lambda *a: False,
                 "git_branch": lambda *a: "", "_row_repos_wt": lambda *a: {}, "_row_ctx": lambda *a: {},
                 "_row_status": lambda *a: {"state": "tool"}, "_row_acct": lambda *a: {}}
        with mock.patch.multiple(S, **stubs), mock.patch.object(S.compact_eta, "row_eta", lambda *a: {}):
            row = S._session_row("/nonexistent/" + SID + ".jsonl", NOW - 1, NOW, {}, p)
        self.assertEqual(row["nowl"]["n"], "Bash")
        self.assertLessEqual(len(row["nowl"]["g"]), 80)
        self.assertEqual(row["nowa"][AID]["ok"], 1)
        self.assertNotIn("SECRET", json.dumps(row))
        self.assertNotIn("command", json.dumps(row))


if __name__ == "__main__":
    unittest.main()
