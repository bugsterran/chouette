"""chouette/mail_receipts.py: strip warning when hooked mails in a row have no receipt. Temp files and a fixed clock only."""
import json
import os
import re
import shutil
import tempfile
import types
import unittest
from unittest import mock

from tests._load import ROOT, chouette

MR = chouette("mail_receipts")
bus = chouette("bus")
W = chouette("warn")
SH = chouette("sessions_health")
ident = chouette("ident")
import mailbox_core  # noqa: E402  (on sys.path after the loader)

MIN = 60 * 10 ** 9
H = 60 * MIN
NOW = 1_800_000_000 * 10 ** 9
ACT = "restart those sessions if they are still open; their mailbox MCP server writes no receipts"


class _Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="chouette-mr-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.acks = os.path.join(self.tmp, "acks.jsonl")
        self.now = NOW
        clock = types.SimpleNamespace(time=lambda: self.now / 1e9, time_ns=lambda: self.now)
        for obj, name, val in ((mailbox_core, "ACKS", self.acks), (bus, "DATA_DIR", self.tmp), (MR, "time", clock),
                               (W, "time", clock), (SH, "time", clock), (SH, "ext_hook_check", lambda: None),
                               (SH, "perm_hook_check", lambda: None),
                               # ⚠Unpatched, the liveness lookup starts the real `claude agents` and `ps`.
                               (SH, "agent_view", lambda: None), (SH, "agent_view_unknown", set), (SH, "live_cwds", dict),
                               (SH, "waiting_view", dict), (SH, "_open_mbox", [None]), (ident, "_mbox_env_default", lambda: "")):
            p = mock.patch.object(obj, name, val)
            p.start()
            self.addCleanup(p.stop)
        saved = (list(W._WARN_LOG), dict(W._SOFT), dict(W._wmute), set(W._warned))

        def restore():
            W._WARN_LOG[:] = saved[0]
            for live, old in zip((W._SOFT, W._wmute, W._warned), saved[1:]):
                live.clear()
                live.update(old)
            self.restart()
            with bus._parse_lock:
                bus._parse_cache.pop(self.acks, None)
        self.addCleanup(restore)
        W._WARN_LOG[:] = []
        for s in (W._SOFT, W._wmute, W._warned):
            s.clear()
        self.restart()

    def restart(self):
        MR._st.update(map=None, pairs=[], key=None, t=0, mute=None, ids=[], unk=[])

    def put(self, *recs):
        """(mail id, who, kind, t[, note]) lines appended to acks.jsonl."""
        with open(self.acks, "a", encoding="utf-8") as f:
            for r in recs:
                f.write(json.dumps({"id": r[0], "who": r[1], "kind": r[2], "t": r[3], "note": (r[4:] or ("",))[0]}) + "\n")

    def hooked(self, *ages, who="app-a", start=1):
        """One hooked mail per age (ns before NOW)."""
        self.put(*[("m%d" % (start + i), who, "hooked", NOW - a) for i, a in enumerate(ages)])

    def keys(self):
        """Keys on the strip after one poll."""
        return [w["key"] for w in SH.health()["warns"]]

    def dismiss(self, key):
        """What POST /api/health/dismiss does to one key."""
        with W._warn_lock:
            W._WARN_LOG[:] = [w for w in W._WARN_LOG if w["key"] != key]
            W._wmute[key] = self.now / 1e9 + W.WARN_MUTE_S
        W._warned.discard(key)
        MR.dismissed(key)


class Warns(_Base):
    def test_four_without_receipt_warns(self):
        self.hooked(5 * H, 4 * H, 3 * H, H)
        warns = SH.health()["warns"]
        self.assertEqual([w["key"] for w in warns], ["receipts:%d" % (NOW - H)])
        self.assertEqual(warns[0]["tv"][0]["vars"]["n"], 4)
        self.assertEqual(warns[0]["tv"][-1], {"msg": ACT})
        self.assertEqual(len(self.keys()), 1)             # the next poll keeps one line

    def test_watcher_notice_after_the_hand_over_is_no_receipt(self):
        self.hooked(*[(8 - i) * H for i in range(8)])
        self.put(("m8", "app-a", "delivered", NOW - H + 9 * 10 ** 8))   # the watcher writes this without the MCP server
        warns = SH.health()["warns"]
        self.assertEqual([w["key"] for w in warns], ["receipts:%d" % (NOW - H)])
        self.assertEqual(warns[0]["tv"][0]["vars"]["n"], 8)

    def test_relay_max_below_min_run(self):
        with open(os.path.join(ROOT, "hooks", "mailbox_stop.py"), encoding="utf-8") as f:
            cap = int(re.search(r"^RELAY_MAX = (\d+)", f.read(), re.M).group(1))
        self.assertLess(cap, MR.MIN_RUN)

    def test_no_warning_cases(self):
        cases = {
            "no file": [],
            "3 in a row": [("m%d" % i, "app-a", "hooked", NOW - i * H) for i in (1, 2, 3)],
            "3 aged + 1 young": [("m%d" % i, "app-a", "hooked", NOW - i * H) for i in (1, 2, 3)]
                                + [("m9", "app-a", "hooked", NOW - 59 * MIN)],
            "4 young": [("m%d" % i, "app-a", "hooked", NOW - i * MIN) for i in (1, 2, 3, 59)],
            "one mail to 4": [("m1", "app-%s" % c, "hooked", NOW - 2 * H) for c in "abcd"],
            "no time": [("m%d" % i, "app-a", "hooked", None) for i in range(5)],
            "no recipient": [("m%d" % i, None, "hooked", NOW - 2 * H) for i in range(5)],
            "over 72 h": [("m%d" % i, "app-a", "hooked", NOW - 73 * H - i) for i in range(5)],
            "watcher only": [("m%d" % i, "app-a", "delivered", NOW - 2 * H) for i in range(5)],
        }
        for name, recs in cases.items():
            with self.subTest(name):
                if os.path.exists(self.acks):
                    os.remove(self.acks)
                self.restart()
                if recs:
                    self.put(*recs)
                self.assertEqual(self.keys(), [])

    def test_receipt_of_any_age_ends_the_run(self):
        self.hooked(6 * H, 5 * H, 4 * H, 3 * H)
        self.assertEqual(len(self.keys()), 1)
        self.hooked(5 * MIN, start=5)
        self.put(("m5", "app-a", "ack", NOW - 4 * MIN))    # newest mail is young, but its receipt is proof
        self.assertEqual(self.keys(), [])

    def test_young_mail_is_skipped_until_it_ages(self):
        self.hooked(6 * H, 5 * H, 4 * H, 3 * H)
        old = self.keys()
        self.hooked(5 * MIN, start=5)
        self.assertEqual(self.keys(), old)                  # still on, same key
        self.assertEqual(SH.health()["warns"][0]["tv"][0]["vars"]["n"], 4)
        self.now = NOW + 55 * MIN
        self.assertEqual(self.keys(), ["receipts:%d" % (NOW - 5 * MIN)])   # one line: the old key left

    def test_read_error_makes_no_decision(self):
        self.hooked(6 * H, 5 * H, 4 * H, 3 * H)
        on = self.keys()
        with mock.patch.object(MR, "ack_parsed", lambda: ({}, OSError("x"))):
            self.assertEqual(self.keys(), on)               # not cleared
            self.restart()
            W._WARN_LOG[:] = []
            self.assertEqual(self.keys(), [])               # and not raised

    def test_check_failure_does_not_break_health(self):
        with mock.patch.object(SH, "receipts_check", mock.Mock(side_effect=ValueError("x"))):
            self.assertEqual(SH.health()["warns"], [])
        self.assertEqual(W._SOFT["receipts-check"]["n"], 1)

    def test_replay_outage_shape(self):
        day = 24 * H
        mails = [(0, 9 * H), (day, 5 * H), (day + H, 10 * MIN),       # before the break: slow receipts, but they come
                 (2 * day, None), (4 * day, None), (5 * day, None), (6 * day, None), (7 * day, None),
                 (9 * day, 5 * MIN)]
        ev = []
        for i, (t, lag) in enumerate(mails):
            ev.append((NOW + t, ("m%d" % i, "app-a", "hooked", NOW + t)))
            if lag is not None:
                ev.append((NOW + t + lag, ("m%d" % i, "app-a", "ack", NOW + t + lag)))
        ev.sort(key=lambda x: x[0])
        flips, on = [], False
        for step in range(0, 10 * 24 * 12):                            # one poll every 5 min
            self.now = NOW + step * 5 * MIN
            while ev and ev[0][0] <= self.now:
                self.put(ev.pop(0)[1])
            if bool(self.keys()) != on:
                on = not on
                flips.append((on, self.now - NOW))
        self.assertEqual(flips, [(True, 6 * day + H), (False, 9 * day + 5 * MIN)])

    def test_unchanged_file_is_not_rescanned(self):
        self.hooked(5 * H, 4 * H, 3 * H, 2 * H)
        with mock.patch.object(MR, "_pairs", wraps=MR._pairs) as scan:
            self.keys()
            self.keys()
            self.assertEqual(scan.call_count, 1)
            self.hooked(H, start=5)
            self.keys()
            self.assertEqual(scan.call_count, 2)


class Clears(_Base):
    def test_receipt_clears_on_next_check(self):
        self.hooked(5 * H, 4 * H, 3 * H, 2 * H)
        self.assertEqual(len(self.keys()), 1)
        self.put(("m4", "app-a", "ack", NOW))
        self.assertEqual(self.keys(), [])
        self.assertEqual((W._WARN_LOG, W._wmute), ([], {}))
        self.assertFalse(os.path.exists(os.path.join(self.tmp, MR.MUTE_FILE)))

    def test_later_ack_of_another_mail_clears(self):
        self.hooked(5 * H, 4 * H, 3 * H, 2 * H)
        on = self.keys()
        self.assertEqual(len(on), 1)
        cases = {
            "another recipient": ("x1", "app-b", "ack", NOW),
            "no time": ("x2", "app-a", "ack", None),
            "before every hand-over": ("x3", "app-a", "ack", NOW - 6 * H),
            "watcher": ("x4", "app-a", "delivered", NOW),
        }
        for name, rec in cases.items():
            with self.subTest(name):
                self.put(rec)
                self.assertEqual(self.keys(), on)
        self.put(("x5", "app-a", "ack", NOW - 2 * H))       # same time as the newest hand-over
        self.assertEqual(self.keys(), [])

    def test_ack_between_hand_overs_ends_the_run_there(self):
        self.hooked(9 * H, 8 * H, 7 * H, 6 * H, 5 * H, 4 * H, 3 * H)
        self.assertEqual(SH.health()["warns"][0]["tv"][0]["vars"]["n"], 7)
        self.put(("x1", "app-a", "ack", NOW - 7 * H + MIN))
        self.assertEqual(SH.health()["warns"][0]["tv"][0]["vars"]["n"], 4)

    def test_dismissed_until_next_unreceipted_mail(self):
        self.hooked(6 * H, 5 * H, 4 * H, 3 * H)
        key = self.keys()[0]
        self.dismiss("receipts:1")                          # a key from an older page
        self.assertEqual(self.keys(), [key])
        self.dismiss(key)
        self.assertEqual(self.keys(), [])
        self.now = NOW + 11 * MIN                           # past WARN_MUTE_S
        self.assertEqual(self.keys(), [])
        self.restart()
        W._wmute.clear()
        self.assertEqual(self.keys(), [])                   # read back from disk
        self.hooked(0, start=5)
        self.now = NOW + 59 * MIN
        self.assertEqual(self.keys(), [])
        self.now = NOW + H
        self.assertEqual(self.keys(), ["receipts:%d" % NOW])

    def test_young_mail_at_dismissal_shows_once_aged(self):
        self.hooked(6 * H, 5 * H, 4 * H, 3 * H, 5 * MIN)
        self.dismiss(self.keys()[0])
        self.assertEqual(self.keys(), [])                   # the young one is not covered by the dismissal
        self.now = NOW + 55 * MIN
        self.assertEqual(self.keys(), ["receipts:%d" % (NOW - 5 * MIN)])

    def test_bad_mute_file_is_not_muted(self):
        self.hooked(6 * H, 5 * H, 4 * H, 3 * H)
        for text in ("{broken", "[1]", '{"t": "9"}', '{"t": true}'):
            with open(os.path.join(self.tmp, MR.MUTE_FILE), "w", encoding="utf-8") as f:
                f.write(text)
            self.restart()
            self.assertEqual(len(self.keys()), 1, text)

    def test_unwritable_mute_file_holds_in_memory(self):
        self.hooked(6 * H, 5 * H, 4 * H, 3 * H)
        key = self.keys()[0]
        with mock.patch.object(MR, "_save_json", mock.Mock(side_effect=OSError("full"))):
            self.dismiss(key)
        self.now = NOW + 11 * MIN
        self.assertEqual(self.keys(), [])


class Content(_Base):
    def test_only_count_and_ids(self):
        self.put(*[("mail-%d" % i, "app-%s" % c, "hooked", NOW - (9 - i) * H, "NOTEMARK")
                   for i, c in enumerate("abcde")])
        h = SH.health()
        v = h["warns"][0]["tv"][0]["vars"]
        self.assertEqual(v, {"n": 5, "ids": "app-e, app-d, app-c, app-b", "more": 1})
        self.assertIn("app-b +1 more", h["warns"][0]["msgEn"])
        self.assertEqual(h["warns"][0]["ids"], "app-e, app-d, app-c, app-b, app-a")   # every id, for the tooltip
        self.assertNotIn("ids", W._WARN_LOG[0])
        text = json.dumps(h)
        self.assertNotIn("NOTEMARK", text)
        self.assertNotIn("mail-", text)

    def test_four_ids_need_no_full_list(self):
        self.put(*[("m%d" % i, "app-%s" % c, "hooked", NOW - (9 - i) * H) for i, c in enumerate("abcd")])
        self.assertNotIn("ids", SH.health()["warns"][0])


class Ended(_Base):
    """Which ids the warning names: an ended session is left out, an unknown one stays and is marked."""

    def setUp(self):
        super().setUp()
        self.a, self.b = (os.path.join(self.tmp, "w", x) for x in "ab")
        self.ident({self.a: "app-a", self.b: "app-b"})
        self.look(rows=set())
        self.put(*[("m%d" % i, "app-%s" % "ab"[i % 2], "hooked", NOW - (9 - i) * H) for i in range(6)])   # newest: app-b

    def ident(self, d):
        with open(os.path.join(self.tmp, "identity.json"), "w", encoding="utf-8") as f:
            json.dump(d, f)

    def look(self, av=(), cwds=(), wait=(), unknown=(), rows=None):
        """Answers of the lookups: folders per source; None = that lookup failed."""
        def view(ds):
            return None if ds is None else {str(i): {"cwd": d} for i, d in enumerate(ds)}
        SH.agent_view, SH.waiting_view = lambda: view(av), lambda: view(wait)
        SH.live_cwds = lambda: None if cwds is None else {c: 1 for c in cwds}
        SH.agent_view_unknown = lambda: set(unknown)
        SH._open_mbox[0] = rows

    def rows(self, rows):
        """selfcheck() of `rows` up to its early return: past it, a real process lookup warns where no claude is installed."""
        with mock.patch.object(SH, "agent_view", lambda: None):
            SH.selfcheck(rows)

    def warn(self):
        """(named ids, unknown ids) of the warning, None = no warning."""
        ws = SH.health()["warns"]
        return (ws[0]["tv"][0]["vars"]["ids"], ws[0].get("unk")) if ws else None

    def test_ended_id_is_not_named(self):
        for src in ("av", "cwds", "wait"):
            for d in (self.a, os.path.join(self.a, "sub"), os.path.dirname(self.a) + "/a/"):
                with self.subTest(src=src, d=d):
                    self.look(rows=set(), **{src: [d]})
                    self.assertEqual(self.warn(), ("app-a", None))
        w = SH.health()["warns"][0]["tv"][0]["vars"]
        self.assertEqual(w, {"n": 6, "ids": "app-a", "more": -3})       # n stays the count of all mails in the run

    def test_sibling_folder_is_not_inside(self):
        self.look(av=[self.a + "-two", self.b], rows=set())
        self.assertEqual(self.warn(), ("app-b", None))

    def test_all_ended_clears_the_warning(self):
        self.look(av=[self.a], rows=set())
        self.assertIsNotNone(self.warn())
        self.look(rows=set())
        self.assertIsNone(self.warn())
        self.assertEqual(W._WARN_LOG, [])
        self.assertIsNone(self.warn())
        self.look(cwds=[self.b], rows=set())                             # a session is back: so is the warning
        self.assertEqual(self.warn(), ("app-b", None))

    def test_unknown_id_stays_and_is_marked(self):
        for d in ({self.a: "app-a", "pi:" + self.b: "app-b"}, {self.a: "app-a"}, {self.a: "app-a", self.b: "app-b", "codex:/x": "app-b"},
                  {self.a: "app-a", self.b: "app-b", "default": "app-b"}):
            with self.subTest(d):
                self.ident(d)
                self.assertEqual(self.warn(), ("app-b", "app-b"))
        self.assertNotIn("unk", W._WARN_LOG[0])
        for text in ("{broken", "[1]"):
            with open(os.path.join(self.tmp, "identity.json"), "w", encoding="utf-8") as f:
                f.write(text)
            self.assertEqual(self.warn(), ("app-b, app-a", "app-b, app-a"), text)

    def test_failed_lookup_is_unknown(self):
        for bad in ({"av": None, "rows": set()}, {"unknown": ["work"], "rows": set()}, {"cwds": None, "rows": set()}, {"rows": None}):
            with self.subTest(bad):
                self.look(**bad)
                self.assertEqual(self.warn(), ("app-b, app-a", "app-b, app-a"))
        self.look(rows=set())
        boom = mock.Mock(side_effect=OSError("x"))
        SH.live_cwds = boom
        self.assertEqual(self.warn(), ("app-b, app-a", "app-b, app-a"))
        self.assertEqual(boom.call_count, 1)                              # asked once per poll, not once per id

    def test_open_row_elsewhere_counts_as_live(self):
        row = {"sid": "x", "mbox": "app-a", "state": "wait", "cwd": "/elsewhere"}
        self.rows([row, dict(row, mbox="app-b", state="done")])           # selfcheck returns early, and still keeps the rows
        self.assertEqual(SH._open_mbox[0], {"app-a"})
        self.assertEqual(self.warn(), ("app-a", None))

    def test_empty_list_before_any_rows_is_unknown(self):
        self.look(rows=None)
        self.rows([])
        self.assertIsNone(SH._open_mbox[0])
        self.assertEqual(self.warn(), ("app-b, app-a", "app-b, app-a"))

    def test_empty_list_after_rows_keeps_ended_ids_out(self):            # rows leave the list after 12 h, the warning stays 72 h
        self.look(rows=None)
        self.rows([{"sid": "x", "mbox": "app-a", "state": "done"}])
        self.assertIsNone(self.warn())
        self.rows([])
        self.assertEqual(SH._open_mbox[0], set())
        self.assertIsNone(self.warn())

    def test_no_lookup_without_a_warning(self):
        os.remove(self.acks)
        self.hooked(3 * H, 2 * H, H)
        SH.agent_view = mock.Mock()
        self.assertIsNone(self.warn())
        SH.agent_view.assert_not_called()


if __name__ == "__main__":
    unittest.main()
