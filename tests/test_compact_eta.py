"""Row `cmpEta` «Compacts in ~N turns» (chouette/compact_eta.py): fixture transcripts and settings in a tmp dir only."""
import json
import os
import shutil
import tempfile
import types
from collections import OrderedDict
import unittest

from tests._load import chouette

ce = chouette("compact_eta")
parse = chouette("parse")
sessions = chouette("sessions")
children = chouette("sessions_children")
bu = chouette("burn_scan")


def _asst(ctx, mid, side=False):
    return json.dumps({"type": "assistant", "isSidechain": side, "sessionId": "s1", "message": {
        "id": mid, "model": "claude-opus-5", "content": [{"type": "text", "text": "x"}],
        "usage": {"input_tokens": 10, "cache_read_input_tokens": ctx - 10, "cache_creation_input_tokens": 0}}})


FUTURE = 2 ** 40   # a recorded change after any fixture file was born
BOUNDARY = json.dumps({"type": "system", "subtype": "compact_boundary", "compactMetadata": {"trigger": "auto"}})


class _Fix:
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.d, True)
        self.fp = os.path.join(self.d, "s1.jsonl")
        with open(self.fp, "w", encoding="utf-8") as f:
            f.write("{}\n")
        self.stg = os.path.join(self.d, "settings.json")
        self.cw = os.path.join(self.d, "compact-win.json")
        self.acct = ("", "")
        for n, v in {"SETTINGS_FILE": self.stg, "CW_FILE": self.cw, "_SET_MEMO": {}, "_SERIES": OrderedDict(),
                     "claude_roots": types.SimpleNamespace(acct_of=lambda sid, fp: self.acct)}.items():
            self.patch(ce, n, v)
        self.settings({"autoCompactWindow": 450000})
        self.window(450000)

    def patch(self, mod, name, val):
        old = getattr(mod, name)
        setattr(mod, name, val)
        self.addCleanup(setattr, mod, name, old)

    def settings(self, d, path=None):
        with open(path or self.stg, "w", encoding="utf-8") as f:
            json.dump(d, f)
        ce._SET_MEMO.clear()

    def window(self, value, since=0, prev=None):
        with open(self.cw, "w", encoding="utf-8") as f:
            json.dump({"value": value, "since": since, "prev": prev, "approx": False}, f)
        ce._SET_MEMO.clear()

    def eta(self, ctxs, win=1_000_000, dead=False):
        return ce.row_eta(self.fp, {"sid": "s1", "ctx": ctxs[-1] if ctxs else 0, "ctxs": ctxs}, win, dead)


class CompactEtaTest(_Fix, unittest.TestCase):
    def test_R1_n_from_median(self):
        # diffs 10k, 20k, 30k -> median 20k; (450k - 33k - 160k) / 20k = 12.85 -> 13
        self.assertEqual(self.eta([100000, 110000, 130000, 160000]),
                         {"cmpEta": {"n": 13, "pt": 417000, "grow": 20000, "k": 3}})

    def test_point_is_a_fixed_amount_below_the_window(self):
        self.settings({"autoCompactWindow": 350000})
        self.window(350000)
        ctxs = [237197 - 1556 * i for i in (3, 2, 1, 0)]
        self.assertEqual(self.eta(ctxs), {"cmpEta": {"n": 52, "pt": 317000, "grow": 1556, "k": 3}})   # 73 against the window itself
        p = {"sid": "s1", "ctx": ctxs[-1], "ctxs": ctxs}
        self.assertEqual(ce.row_cwin(self.fp, p, 1_000_000), {"cwin": 350000})   # the % window keeps the full setting
        self.assertEqual(self.eta([314000, 315000, 316000, 317000]), {})         # at the point, still under the window

    def test_R1_dedups_message_id_and_skips_sidechain(self):
        rows = [_asst(100000, "m1"), _asst(100000, "m1"), _asst(120000, "m2"), _asst(900000, "sx", side=True),
                _asst(140000, "m3"), _asst(140000, "m3"), json.dumps({"type": "assistant", "message": {
                    "id": "z", "usage": {"input_tokens": 0}}}), _asst(160000, "m4")]
        self.assertEqual(ce.ctx_turns(rows), [100000, 120000, 140000, 160000])

    def test_R1_keeps_newest_points_only(self):
        rows = [_asst(100000 + i * 1000, "m%d" % i) for i in range(30)]
        got = ce.ctx_turns(rows)
        self.assertEqual(len(got), ce.ETA_KEEP)
        self.assertEqual(got[-1], 129000)

    def test_R1_window_is_min_of_model_and_session_setting(self):
        ctxs = [100000, 110000, 120000, 130000]
        self.assertEqual(self.eta(ctxs, win=200000)["cmpEta"]["pt"], 167000)      # model window smaller
        self.assertEqual(self.eta(ctxs, win=1000000)["cmpEta"]["pt"], 417000)     # session setting smaller
        # born before the last recorded change: the previous value is in effect for this session
        self.window(450000, since=FUTURE, prev=300000)
        self.assertEqual(self.eta(ctxs)["cmpEta"]["pt"], 267000)
        # extra account: that account's own settings.json
        other = os.path.join(self.d, "acct2")
        os.mkdir(other)
        self.settings({"autoCompactWindow": 250000}, os.path.join(other, "settings.json"))
        self.acct = ("work", other)
        self.assertEqual(self.eta(ctxs)["cmpEta"]["pt"], 217000)

    def test_R2_disabled_setting(self):
        self.settings({"autoCompactWindow": 450000, "autoCompactEnabled": False})
        self.assertEqual(self.eta([100000, 110000, 120000, 130000]), {})

    def test_R2_env_disable(self):
        for k in ("DISABLE_AUTO_COMPACT", "DISABLE_COMPACT", "DISABLE_AUTOCOMPACT"):
            self.settings({"env": {k: "1"}})
            self.assertEqual(self.eta([100000, 110000, 120000, 130000]), {}, k)
        self.settings({"env": {"DISABLE_AUTO_COMPACT": "0"}})
        self.assertIn("cmpEta", self.eta([100000, 110000, 120000, 130000]))

    def test_R2_fewer_than_3(self):
        self.assertEqual(self.eta([100000, 110000, 120000]), {})
        self.assertEqual(self.eta([]), {})

    def test_R2_median_nonpositive(self):
        self.assertEqual(self.eta([100000, 110000, 105000, 100000]), {})
        self.assertEqual(self.eta([100000, 100000, 100000, 100000]), {})

    def test_R2_window_unknown(self):
        ctxs = [100000, 110000, 120000, 130000]
        self.assertEqual(self.eta(ctxs, win=0), {})                        # model window unknown
        os.remove(self.cw)
        ce._SET_MEMO.clear()
        self.assertEqual(self.eta(ctxs), {})                               # no compact-win.json yet
        self.window(450000, since=FUTURE, prev=None)
        self.assertEqual(self.eta(ctxs), {})                               # born before an unrecorded change
        with open(self.stg, "w", encoding="utf-8") as f:
            f.write("{half")
        ce._SET_MEMO.clear()
        self.window(450000)
        self.assertEqual(self.eta(ctxs), {})                               # mid-write settings: unknown, not default

    def test_R2_dead_row(self):
        self.assertEqual(self.eta([100000, 110000, 120000, 130000], dead=True), {})

    def test_R2_past_compaction_point(self):
        self.assertEqual(self.eta([420000, 440000, 460000, 480000]), {})

    def test_R2_tail_without_response_falls_back_to_kept_series(self):
        # ⚠a tail with no response parses ctx=0 while ctxs keeps the older series: n must not count from 0
        self.settings({"autoCompactWindow": 1_000_000})
        self.window(1_000_000)
        ctxs = [800000, 850000, 900000, 950000, 1000000]
        self.assertEqual(ce.row_eta(self.fp, {"sid": "s1", "ctx": 0, "ctxs": ctxs}, 1_000_000, False), {})
        self.assertEqual(ce.row_eta(self.fp, {"sid": "s1", "ctxs": ctxs[:-1]}, 1_000_000, False),
                         {"cmpEta": {"n": 1, "pt": 967000, "grow": 50000, "k": 3}})

    def test_R4_cut_at_compact_boundary(self):
        rows = [_asst(300000, "a"), _asst(320000, "b"), _asst(340000, "c"), BOUNDARY,
                _asst(50000, "d"), _asst(60000, "e"), _asst(70000, "f")]
        self.assertEqual(ce.ctx_turns(rows), [50000, 60000, 70000])
        self.assertEqual(self.eta(ce.ctx_turns(rows)), {})                 # 2 diffs after the compaction

    def write(self, lines, mode="a"):
        with open(self.fp, mode, encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")

    def test_R1_series_survives_a_tail_with_few_responses(self):
        first = [_asst(100000 + i * 10000, "m%d" % i) for i in range(10)]
        self.write(first, "w")
        self.assertEqual(len(ce.ctx_turns(first, self.fp)), 10)
        # big tool-result lines push older responses out of the parse tail: only 2 new responses left in it
        big = json.dumps({"type": "user", "message": {"content": "x" * 1000}})
        newer = [_asst(200000, "m10"), big, big, _asst(210000, "m11")]
        self.write(newer)
        got = ce.ctx_turns(newer, self.fp)
        self.assertEqual(got, [100000 + i * 10000 for i in range(1, 10)] + [200000, 210000])
        eta = self.eta(got)["cmpEta"]
        self.assertGreaterEqual(eta["k"], 10)
        self.assertEqual((eta["grow"], eta["n"]), (10000, 21))   # (417k - 210k) / 10k = 20.7
        # a tail with no response at all keeps the series
        self.write([big])
        self.assertEqual(ce.ctx_turns([big], self.fp), got)
        # without a path the tail alone is used (no memo)
        self.assertEqual(ce.ctx_turns(newer), [200000, 210000])

    def test_R4_cut_in_later_tail_resets_the_kept_series(self):
        first = [_asst(300000 + i * 10000, "m%d" % i) for i in range(8)]
        self.write(first, "w")
        ce.ctx_turns(first, self.fp)
        later = [_asst(380000, "m8"), BOUNDARY, _asst(50000, "n1"), _asst(60000, "n2")]
        self.write(later)
        self.assertEqual(ce.ctx_turns(later, self.fp), [50000, 60000])
        self.assertEqual(ce.ctx_turns([_asst(70000, "n3")], self.fp), [50000, 60000, 70000])
        # unmarked compaction in the gap between the kept series and the tail: cut at the drop too
        ce._SERIES.clear()
        ce.ctx_turns(first, self.fp)
        self.write(["{}"])
        self.assertEqual(ce.ctx_turns([_asst(60000, "z1"), _asst(70000, "z2")], self.fp), [60000, 70000])

    def test_R4_replaced_file_resets(self):
        first = [_asst(100000 + i * 10000, "m%d" % i) for i in range(10)]
        self.write(first, "w")
        ce.ctx_turns(first, self.fp)
        tail = [_asst(300000, "q1"), _asst(310000, "q2")]
        self.write(tail[:1], "w")                                          # truncated / rewritten: smaller
        self.assertEqual(ce.ctx_turns(tail, self.fp), [300000, 310000])
        ce.ctx_turns(first, self.fp)
        new = self.fp + ".new"                                             # replaced: other inode, larger
        with open(new, "w", encoding="utf-8") as f:
            f.write("\n".join(first + first) + "\n")
        os.replace(new, self.fp)
        self.assertNotEqual(ce._SERIES[self.fp][0], os.stat(self.fp).st_ino)
        self.assertEqual(ce.ctx_turns(tail, self.fp), [300000, 310000])

    def test_R4_cut_at_large_drop(self):
        rows = [_asst(300000, "a"), _asst(320000, "b"), _asst(340000, "c"),
                _asst(60000, "d"), _asst(70000, "e"), _asst(80000, "f"), _asst(90000, "g")]
        self.assertEqual(ce.ctx_turns(rows), [60000, 70000, 80000, 90000])
        # a small drop (> 70% of the older value) is kept as a negative diff
        rows = [_asst(100000, "a"), _asst(90000, "b"), _asst(120000, "c")]
        self.assertEqual(ce.ctx_turns(rows), [100000, 90000, 120000])

    def test_R5_session_row_has_cmpEta_from_fixture(self):
        cwd = "/w/repo-e"
        lines = [_asst(100000 + i * 20000, "m%d" % i) for i in range(6)]
        with open(self.fp, "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
        self.patch(parse, "_running_bg", lambda fp: ([], [], []))
        self.patch(parse, "_home_cwd", lambda s, *c: cwd)
        self.patch(parse, "_human_deep", lambda fp: 0)
        p = parse._parse_transcript(self.fp)
        self.assertEqual(p["ctxs"], [100000, 120000, 140000, 160000, 180000, 200000])
        for n, v in {"_ctx_window": lambda *a: (1000000, "obs"), "_otel_state": lambda sid: None,
                     "session_repos": lambda *a: [], "_wt_of": lambda *a: None, "mbox_of": lambda *a: ("", ""),
                     "_projcost_of": lambda *a: 0.0, "_git_state": lambda *a: "", "_model_win": lambda *a: (0, 0),
                     "_dead": lambda *a: False, "_row_acct": lambda *a: {}, "compacting": lambda *a: None,
                     "perm_wait": lambda *a: None}.items():
            self.patch(sessions, n, v)
        for n, v in {"_bg_show": lambda *a: [], "_mon_rows": lambda *a: [], "_bg_age": lambda *a: 0,
                     "plm_of": lambda *a: None}.items():
            self.patch(children, n, v)
        self.patch(sessions.pl_runs, "PLR_DIR", self.d)   # no live plmark/ reads
        now = os.path.getmtime(self.fp) + 5    # file time, not the clock
        row = sessions._session_row(self.fp, now - 5, now, {cwd: 1}, p)
        # (417k - 200k) / 20k = 10.85 -> 11
        self.assertEqual(row["cmpEta"], {"n": 11, "pt": 417000, "grow": 20000, "k": 5})

    def test_R5_burn_compact_setting_unchanged(self):
        self.patch(bu, "CLAUDE_SETTINGS", self.stg)
        for d, want in (({"autoCompactWindow": 300000}, 300000), ({}, ce.COMPACT_DEFAULT),
                        ({"autoCompactWindow": "abc"}, ce.COMPACT_DEFAULT), ({"autoCompactWindow": 5}, ce.COMPACT_DEFAULT),
                        ({"autoCompactWindow": 300000, "env": {"CLAUDE_CODE_AUTO_COMPACT_WINDOW": "200000"}}, 200000),
                        ({"env": {"DISABLE_AUTOCOMPACT": "1"}}, ce.COMPACT_DEFAULT), ({"env": None}, ce.COMPACT_DEFAULT),
                        ({"autoCompactWindow": 300000, "autoCompactEnabled": False}, 300000), ([1], ce.COMPACT_DEFAULT)):
            self.settings(d)
            self.assertEqual(bu._compact_setting()[0], want, d)
        self.assertIs(bu.COMPACT_DEFAULT, ce.COMPACT_DEFAULT)
        self.assertIs(bu._sess_win, ce.sess_win)


class PctWinTest(_Fix, unittest.TestCase):
    """The % window equals the one Claude Code's status line uses."""
    M = "claude-opus-5-6"

    def w(self, d, win=1_000_000, model=M, ctx=0):
        self.settings(d)
        return ce.pct_win(self.fp, "s1", model, win, ctx)

    def test_documented_order(self):
        ms = lambda v: {"autoCompactWindow": 450000, "modelSettings": {"claude-opus-5-6": {"autoCompactWindow": v}, "claude-opus-5": {"autoCompactWindow": 120000}}}
        self.assertEqual(self.w({"autoCompactWindow": 450000}), 450000)
        self.assertEqual(self.w(ms(300000)), 300000)                         # the model's own value first; another model's is not taken
        self.assertEqual(self.w(ms("auto")), 400000)
        self.assertEqual(self.w(ms(True)), 450000)
        self.window(200000)
        self.assertEqual(self.w(dict(ms(300000), env={"CLAUDE_CODE_AUTO_COMPACT_WINDOW": "200000"})), 200000)   # env over both

    def test_auto_and_unset(self):
        for d in ({}, {"autoCompactWindow": "auto"}):
            self.assertEqual(self.w(d), 400000)
            self.assertEqual(self.w(d, 200000), 200000)                      # capped at the model window
            self.assertEqual(self.w(d, model="claude-opus-4-6[1m]"), 1_000_000)

    def test_model_window_when_off_or_unknown(self):
        self.assertEqual(self.w({"autoCompactWindow": 450000, "autoCompactEnabled": False}), 1_000_000)
        self.window(450000, since=FUTURE, prev=None)
        self.assertEqual(self.w({"autoCompactWindow": 450000}), 1_000_000)   # born before an unrecorded change
        self.assertEqual(self.w({"autoCompactWindow": 450000}, 0), 0)

    def test_row_key(self):
        p = {"sid": "s1", "model": self.M}
        self.assertEqual(ce.row_cwin(self.fp, p, 1_000_000), {"cwin": 450000})
        self.assertEqual(ce.row_cwin(self.fp, p, 200_000), {})               # same as win: no key
        self.assertEqual(ce.row_cwin(self.fp, p, 0), {})

    def test_auto_past_400k_uses_the_model_window(self):
        self.assertEqual(self.w({}, ctx=400_000), 400_000)
        self.assertEqual(self.w({}, ctx=400_001), 1_000_000)
        self.window(400_000)
        self.assertEqual(self.w({"autoCompactWindow": 400_000}, ctx=500_000), 400_000)      # explicit: stays, the % goes over 100
        self.settings({})
        p = {"sid": "s1", "model": self.M, "ctx": 0, "ctxs": [400_000, 420_000, 440_000, 460_000]}
        self.assertEqual(ce.row_cwin(self.fp, p, 1_000_000), {})                            # ctx 0: the kept series decides
        self.assertEqual(ce.row_eta(self.fp, p, 1_000_000, False), {"cmpEta": {"n": 26, "pt": 967_000, "grow": 20_000, "k": 3}})
        p["ctxs"] = [300_000, 320_000, 340_000, 360_000]
        self.assertEqual(ce.row_eta(self.fp, p, 1_000_000, False)["cmpEta"]["pt"], ce.row_cwin(self.fp, p, 1_000_000)["cwin"] - 33_000)

    def test_env_values(self):
        K = "CLAUDE_CODE_AUTO_COMPACT_WINDOW"
        for v, want in (("200000", 200_000), (250000, 250_000), ("200k", 200_000), ("0.5M", 500_000), ("1m", 1_000_000), ("200", 100_000), ("50000", 100_000),
                        ("auto", None), ("abc", None), ("", None), ("0", None), ("-200000", None), (True, None), (None, None), ("9" * 400, None)):
            d = {"env": {K: v}}
            self.assertEqual(ce._env_window(d), want, v)
            self.assertEqual(ce.settings_compact(d)[0], want or ce.COMPACT_DEFAULT, v)
            if want:
                self.window(want)
                self.assertEqual(self.w(dict(d, modelSettings={self.M: {"autoCompactWindow": 300_000}})), want, v)
            else:                                                                           # ignored: model, top-level key, auto
                self.window(450_000)
                self.assertEqual(self.w(dict(d, autoCompactWindow=450_000, modelSettings={self.M: {"autoCompactWindow": 300_000}})), 300_000, v)
                self.assertEqual(self.w(dict(d, autoCompactWindow=450_000)), 450_000, v)
                self.assertEqual(self.w(d), 400_000, v)

    def test_session_born_under_auto_keeps_it_after_a_save(self):
        for flag, ctx, want in ((True, 300_000, 400_000), (True, 500_000, 1_000_000), (False, 300_000, 1_000_000), (None, 300_000, 1_000_000)):
            with open(self.cw, "w", encoding="utf-8") as f:
                json.dump(dict({"value": 350_000, "since": FUTURE, "prev": 1_000_000, "auto": False}, **({} if flag is None else {"prevAuto": flag})), f)
            self.assertEqual(self.w({"autoCompactWindow": 350_000}, ctx=ctx), want, (flag, ctx))


if __name__ == "__main__":
    unittest.main()
