"""Gate catch / judge «n» findings (chouette/findings.py, R2/R3): fold states, ignore, store, route guards. No live files."""
import json
import os
import shutil
import tempfile
import unittest

from tests._load import chouette
from tests.test_routes_post import post

FD = chouette("findings")
OC = chouette("pl_outcome")
ST = chouette("pl_outcome_store")
PP = chouette("pipeline_projects")
NOW = 2_000_000_000.0
SID = "0123abcd-0000-4000-8000-00000000beef"
IDS = ["cites-lines", "tests-named"]


def row(end, gc=None, ss=None, jd=None, name="flow", sid=SID, gr=None, gt=None):
    r = {"name": name, "t0": end - 100, "end": end, "ss": {t: {"s": s} for t, s in (ss or {}).items()}}
    if gc is not None:
        r["gc"] = gc
    if gr is not None:
        r["gr"] = gr
    if gt is not None:
        r["gt"] = gt
    if jd is not None:
        r["jd"] = jd
    if sid:
        r["sid"] = sid
    return r


def states(items):
    return {(it["kind"], it["stage"], it["id"]): it["state"] for it in items}


class Fold(unittest.TestCase):
    def gate(self, *rows, store=None):
        return FD.fold(list(rows), store or {}, NOW)

    def r(self, end, **kw):
        # whitelisted shape, as _rows returns it
        d = row(end, **kw)
        return {"name": d["name"], "t0": d["t0"], "end": end, "sid": d.get("sid", ""),
                "ss": {t: e["s"] for t, e in d["ss"].items()}, "gc": d.get("gc"), "gr": d.get("gr"), "jd": d.get("jd") or {}}

    def test_r3_gate_transitions(self):
        fail = self.r(NOW - 400, gc={"verify": 1}, ss={"verify": "back"})
        ok = self.r(NOW - 300, gc={}, gr={"verify": 0}, ss={"verify": "done"})
        fail2 = self.r(NOW - 200, gc={"verify": 2}, ss={"verify": "fail"})
        ok2 = self.r(NOW - 100, gc={}, gr={"verify": 0}, ss={"verify": "done"})
        key = ("gate", "verify", "")
        self.assertEqual(states(self.gate(fail))[key], "unresolved")              # none -> fail
        self.assertEqual(states(self.gate(fail, ok))[key], "resolved")            # + pass
        self.assertEqual(states(self.gate(fail, ok, fail2))[key], "recurred")     # resolved + fail
        self.assertEqual(states(self.gate(fail, ok, fail2, ok2))[key], "resolved")   # recurred + pass
        self.assertEqual(self.gate(ok), [])                                       # pass with no fail = no item
        it = self.gate(fail, ok, fail2)[0]
        self.assertEqual((it["n"], it["first"], it["last"]), (2, NOW - 400, NOW - 200))
        self.assertEqual(it["run"], {"t0": NOW - 300, "end": NOW - 200, "sid": SID})
        self.assertEqual(it["k"], FD.item_key("gate", "flow", "verify", ""))

    def test_r3_fixed_in_run_is_resolved(self):
        self.assertEqual(states(self.gate(self.r(NOW - 10, gc={"verify": 1}, ss={"verify": "done"}))),
                         {("gate", "verify", ""): "resolved"})

    def test_gate_result_decides_without_a_declared_loop_back(self):
        ev = lambda **kw: [x[3] for x in FD.events(self.r(NOW, **kw))]   # noqa: E731
        done, back = {"verify": "done"}, {"verify": "back"}
        self.assertEqual(ev(gc={}, gr={"verify": 1}, ss=done), [False])                    # red, nobody looped back
        self.assertEqual(ev(gc={}, gr={"verify": 0}, ss=done), [True])
        self.assertEqual(ev(gc={"verify": 1}, gr={"verify": 0}, ss=done), [False, True])   # fixed in the run
        self.assertEqual(ev(gc={"verify": 1}, gr={"verify": 1}, ss=done), [False])
        self.assertEqual(ev(gc={"verify": 1}, gr={}, ss=done), [False])                    # caught, later result unknown
        self.assertEqual(ev(gc={}, gr={"verify": 0}, ss=back), [])
        self.assertEqual(ev(gc={}, gr={}, ss=done), [])                                    # no recorded result
        self.assertEqual(ev(gc={}, ss=done), [])                                           # older row: no proof of a pass
        self.assertEqual(ev(gc={"verify": 1}, ss=done), [False, True])                     # older row: as before

    def test_sent_back_without_evidence_is_no_event(self):
        """A send-back with no recorded gate (gc {}, title not in gr) is neither a catch nor a pass."""
        row = self.r(NOW - 100, gc={}, gr={}, ss={"verify": "back"})
        self.assertEqual(FD.events(row), [])
        self.assertEqual(self.gate(row), [])
        fail = self.r(NOW - 400, gc={"verify": 1}, gr={"verify": 1}, ss={"verify": "back"})
        later = self.r(NOW - 50, gc={}, gr={}, ss={"verify": "done"})   # sent back, then passed unrecorded
        self.assertEqual(states(self.gate(fail, row, later)), {("gate", "verify", ""): "unresolved"})

    def test_r3_row_without_gc_is_unknown(self):
        # older ledger rows: no gate events, so a done stage does not resolve an open catch
        fail = self.r(NOW - 400, gc={"verify": 1}, ss={"verify": "back"})
        old = self.r(NOW - 100, ss={"verify": "done"})
        self.assertEqual(states(self.gate(fail, old)), {("gate", "verify", ""): "unresolved"})

    def test_r3_judge_events(self):
        jd = lambda a, b: {"review": {"ids": IDS, "a": a, "b": b}}   # noqa: E731
        ev = FD.events(self.r(NOW, jd=jd("yn", "yy")))
        self.assertEqual(ev, [("judge", "review", "cites-lines", True), ("judge", "review", "tests-named", False)])
        # why codes and a single pass never read as a pass
        self.assertEqual(FD.events(self.r(NOW, jd=jd("yy", "running"))), [])
        self.assertEqual(FD.events(self.r(NOW, jd=jd("missing", "malformed"))), [])
        self.assertEqual(FD.events(self.r(NOW, jd=jd("yn", "running"))), [("judge", "review", "tests-named", False)])
        n = self.r(NOW - 200, jd=jd("yn", "yn"))
        why = self.r(NOW - 100, jd=jd("yy", "rubric"))
        self.assertEqual(states(self.gate(n, why))[("judge", "review", "tests-named")], "unresolved")
        y = self.r(NOW - 50, jd=jd("yy", "yy"))
        self.assertEqual(states(self.gate(n, why, y))[("judge", "review", "tests-named")], "resolved")

    def test_r3_ignore_then_later_fail_recurs(self):
        fail = self.r(NOW - 400, gc={"verify": 1}, ss={"verify": "back"})
        k = FD.item_key("gate", "flow", "verify", "")
        store = {k: {"ig": NOW - 350, "req": None}}
        it = self.gate(fail, store=store)[0]
        self.assertEqual((it["state"], it["ig"]), ("ignored", NOW - 350))
        fail2 = self.r(NOW - 100, gc={"verify": 1}, ss={"verify": "fail"})
        self.assertEqual(self.gate(fail, fail2, store=store)[0]["state"], "recurred")
        # ignored then fixed = resolved
        ok = self.r(NOW - 100, gc={}, gr={"verify": 0}, ss={"verify": "done"})
        self.assertEqual(self.gate(fail, ok, store=store)[0]["state"], "resolved")

    def req(self, at, stage="verify", kind="gate", rid=""):
        return {FD.item_key(kind, "flow", stage, rid): {"ig": 0, "req": {"at": at, "to": "mbox-a"}}}

    def test_r1_after_request_counts(self):
        fail = self.r(NOW - 900, gc={"verify": 1}, ss={"verify": "back"})
        ok = self.r(NOW - 500, gc={}, gr={"verify": 0}, ss={"verify": "done"})
        fail2 = self.r(NOW - 200, gc={"verify": 1}, ss={"verify": "fail"})
        it = self.gate(fail, ok, fail2, store=self.req(NOW - 800))[0]
        self.assertEqual((it["state"], it["af"]), ("recurred", {"p": 1, "f": 1, "last": NOW - 200, "part": False, "ok": 0}))
        # another pipeline's run of a same-named stage is another item
        other = self.r(NOW - 100, gc={}, gr={"verify": 0}, ss={"verify": "done"}, name="flow2")
        self.assertEqual(self.gate(fail, ok, fail2, other, store=self.req(NOW - 800))[0]["af"], it["af"])

    def test_r1_run_under_way_not_counted(self):
        fail = self.r(NOW - 900, gc={"verify": 1}, ss={"verify": "back"})
        open_at_req = self.r(NOW - 750, gc={}, gr={"verify": 0}, ss={"verify": "done"})   # t0 = NOW - 850, request NOW - 800
        same = dict(self.r(NOW - 700, gc={}, gr={"verify": 0}, ss={"verify": "done"}), t0=NOW - 800)
        no_start = dict(self.r(NOW - 300, gc={}, gr={"verify": 0}, ss={"verify": "done"}), t0=NOW - 300)
        it = self.gate(fail, open_at_req, same, no_start, store=self.req(NOW - 800))[0]
        self.assertEqual((it["state"], it["af"]), ("resolved", {"p": 0, "f": 0, "last": 0, "part": False, "ok": NOW - 750}))   # its pass still closes the item

    def test_r1_fail_then_pass_in_one_run_counts_once(self):
        fail = self.r(NOW - 900, gc={"verify": 1}, ss={"verify": "back"})
        both = self.r(NOW - 300, gc={"verify": 1}, ss={"verify": "done"})
        it = self.gate(fail, both, store=self.req(NOW - 800))[0]
        self.assertEqual((it["state"], it["n"], it["af"]), ("resolved", 2, {"p": 1, "f": 0, "last": NOW - 300, "part": False, "ok": NOW - 300}))

    def test_r1_pass_before_first_window_fail_counts(self):
        ok = self.r(NOW - 500, gc={}, gr={"verify": 0}, ss={"verify": "done"})
        fail = self.r(NOW - 200, gc={"verify": 1}, ss={"verify": "back"})
        it = self.gate(ok, fail, store=self.req(NOW - FD.FD_WIN_S - 10))[0]
        self.assertEqual((it["state"], it["af"]), ("unresolved", {"p": 1, "f": 1, "last": NOW - 200, "part": True, "ok": 0}))

    def test_r2_unknown_result_is_neither(self):
        zero = {"p": 0, "f": 0, "last": 0, "part": False, "ok": 0}
        fail = self.r(NOW - 900, gc={"verify": 1}, ss={"verify": "back"})
        old = self.r(NOW - 300, ss={"verify": "done"})   # no `gc`
        self.assertEqual(self.gate(fail, old, store=self.req(NOW - 800))[0]["af"], zero)
        jd = lambda a, b: {"review": {"ids": IDS, "a": a, "b": b}}   # noqa: E731
        n = self.r(NOW - 900, jd=jd("yn", "yn"))
        store = self.req(NOW - 800, "review", "judge", "tests-named")
        why = self.r(NOW - 300, jd=jd("missing", "malformed"))
        single = self.r(NOW - 200, jd=jd("yy", "running"))
        it = self.gate(n, why, single, store=store)[0]
        self.assertEqual((it["id"], it["state"], it["af"]), ("tests-named", "unresolved", zero))

    def test_window_and_other_kinds(self):
        old = self.r(NOW - FD.FD_WIN_S - 10, gc={"verify": 1}, ss={"verify": "back"})
        self.assertEqual(self.gate(old), [])
        # ungated done stages give pass events only, never an item
        self.assertEqual(self.gate(self.r(NOW, gc={}, ss={"build": "done", "review": "skip"})), [])

    def test_cap_keeps_open_items(self):
        items = [{"k": "%016x" % i, "state": "resolved", "last": NOW - i} for i in range(FD.FD_MAX + 5)]
        items.append({"k": "f" * 16, "state": "unresolved", "last": 1.0})
        kept, cut = FD._sorted(items)
        self.assertTrue(cut)
        self.assertEqual(len(kept), FD.FD_MAX)
        self.assertEqual(kept[0]["state"], "unresolved")


class Store(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="findings-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.proj = os.path.join(self.tmp, "proj")
        os.makedirs(self.proj)
        saved = [(ST, "OC_EVAL_DIR"), (FD, "_now"), (FD, "_commits"), (PP, "allowed_projects")]
        for m, k in saved:
            self.addCleanup(setattr, m, k, getattr(m, k))
        ST.OC_EVAL_DIR = os.path.join(self.tmp, "eval")
        FD._now = lambda: NOW
        FD._commits = lambda proj, since: None
        PP.allowed_projects = lambda: [self.proj]
        p = OC._ledger_path(OC.repo_key(self.proj))
        os.makedirs(os.path.dirname(p))
        rows = [row(NOW - 300, gc={"verify": 1}, ss={"verify": "back"}),
                row(NOW - 200, ss={"verify": "done"}, sid=""),                       # older row shape: no gc, no sid
                row(NOW - 100, jd={"review": {"ids": IDS, "a": "ny", "b": "yy"}}, gc={}, ss={"review": "done"})]
        with open(p, "w", encoding="utf-8") as f:
            f.write("not json\n" + "\n".join(json.dumps(r) for r in rows) + "\n")
        self.gk = FD.item_key("gate", "flow", "verify", "")

    def test_r3_findings_body(self):
        code, out = FD.findings(self.proj)
        self.assertEqual((code, out["ok"], out["cut"], out["now"]), (200, True, False, NOW))
        self.assertEqual(states(out["items"]), {("gate", "verify", ""): "unresolved", ("judge", "review", "cites-lines"): "unresolved"})
        for it in out["items"]:
            self.assertEqual(set(it), {"k", "kind", "pipe", "stage", "id", "state", "n", "first", "last", "run", "ig", "req", "af", "hf", "rep", "hq", "ck", "tr"})
            self.assertEqual((it["rep"], it["hq"]), (False, None))
            self.assertEqual((it["af"], it["hf"], it["ck"], it["tr"]), (None, None, None, {}))   # no request, no counts

    def test_rows_sorted_by_end_and_gr_whitelisted(self):
        """A replaced run is appended long after its end: file order must not make its old fail the newest event."""
        key = OC.repo_key(self.proj)
        with open(OC._ledger_path(key), "w", encoding="utf-8") as f:
            f.write(json.dumps(row(NOW - 50, gc={}, gr={"verify": 0, "x": None, "y": True, "z": "0"}, ss={"verify": "done"})) + "\n")
            f.write(json.dumps(row(NOW - 900, gc={}, gr={"verify": 1}, ss={"verify": "done"})) + "\n")
        rows = FD._rows(key, 0)
        self.assertEqual([(r["end"], r["gr"]) for r in rows], [(NOW - 900, {"verify": 1}), (NOW - 50, {"verify": 0})])
        self.assertEqual(states(FD.findings(self.proj)[1]["items"]), {("gate", "verify", ""): "resolved"})

    def test_r2_new_request_restarts_counts(self):
        af = lambda: [x for x in FD.findings(self.proj)[1]["items"] if x["k"] == self.gk][0]["af"]   # noqa: E731
        FD._now = lambda: NOW - 280
        FD.set_item({"proj": self.proj, "k": self.gk, "act": "req", "to": "mbox-a"})
        with open(OC._ledger_path(OC.repo_key(self.proj)), "a", encoding="utf-8") as f:
            f.write(json.dumps(row(NOW - 50, gc={}, gr={"verify": 0}, ss={"verify": "done"}, name="flow")) + "\n")
        FD._now = lambda: NOW
        self.assertEqual(af(), {"p": 1, "f": 0, "last": NOW - 50, "part": False, "ok": NOW - 50})
        FD.set_item({"proj": self.proj, "k": self.gk, "act": "req", "to": "mbox-a"})
        self.assertEqual(af(), {"p": 0, "f": 0, "last": 0, "part": False, "ok": 0})

    def test_r2_store_round_trip(self):
        self.assertEqual(FD.set_item({"proj": self.proj, "k": self.gk, "act": "ignore"})[0], 200)
        path = FD._path(OC.repo_key(self.proj))
        if os.name != "nt":                                          # Windows has no POSIX mode bits
            self.assertEqual(os.stat(path).st_mode & 0o777, 0o600)
        with open(path, encoding="utf-8") as f:
            self.assertEqual(json.load(f), {"v": 1, "items": {self.gk: {"ig": NOW, "req": None}}})
        self.assertEqual(states(FD.findings(self.proj)[1]["items"])[("gate", "verify", "")], "ignored")
        code, out = FD.set_item({"proj": self.proj, "k": self.gk, "act": "req", "to": "mbox-a"})
        self.assertEqual((code, out["req"]), (200, {"at": NOW, "to": "mbox-a"}))
        FD.set_item({"proj": self.proj, "k": self.gk, "act": "unignore"})
        it = [x for x in FD.findings(self.proj)[1]["items"] if x["k"] == self.gk][0]
        self.assertEqual((it["state"], it["ig"], it["req"]), ("unresolved", 0, {"at": NOW, "to": "mbox-a"}))

    def test_hard_mark(self):
        """R3: act `hard` records the sent gate request, only for an item that failed 3 times and is not ignored."""
        key, ask = OC.repo_key(self.proj), {"proj": self.proj, "k": self.gk, "act": "hard", "to": "mbox-a"}
        self.assertEqual(FD.set_item(ask), (400, {"ok": False, "err": "not repeated"}))
        self.assertFalse(os.path.exists(FD._path(key)))
        with open(OC._ledger_path(key), "a", encoding="utf-8") as f:
            for ago in (90, 80):
                f.write(json.dumps(row(NOW - ago, gc={"verify": 1}, ss={"verify": "back"})) + "\n")
        req = {"at": NOW - 5, "to": "mbox-b"}
        FD._save(key, {self.gk: {"ig": NOW - 500, "req": req}})
        self.assertEqual(FD.set_item(dict(ask, to=""))[0], 400)
        self.assertEqual(FD.set_item(ask), (200, {"ok": True, "k": self.gk, "ig": NOW - 500, "req": req, "hq": {"at": NOW, "to": "mbox-a"}}))
        self.assertEqual(FD._load(key), {self.gk: {"ig": NOW - 500, "req": req, "hq": {"at": NOW, "to": "mbox-a"}}})
        it = [x for x in FD.findings(self.proj)[1]["items"] if x["k"] == self.gk][0]
        self.assertEqual((it["n"], it["rep"], it["req"], it["hq"]), (3, True, req, {"at": NOW, "to": "mbox-a"}))
        FD.set_item(dict(ask, act="unignore"))
        self.assertEqual(FD._load(key)[self.gk]["hq"], {"at": NOW, "to": "mbox-a"})
        FD.set_item(dict(ask, act="ignore"))
        self.assertEqual(FD.set_item(ask)[0], 400)   # ignored: no gate request
        self.assertEqual(post("/api/findings/set", ask)[0], 403)
        self.assertEqual(post("/api/findings/set", ask, origin="http://evil.example")[0], 403)

    def test_hard_mark_follows_a_rename(self):
        """R3: a gate request under the old pipeline name still shows, and the newest one wins."""
        key, nk = self._rename(row(NOW - 300, gc={"verify": 1}, ss={"verify": "back"}))
        hq = lambda t: {"at": t, "to": "mbox-a"}   # noqa: E731
        FD._save(key, {self.gk: {"ig": 0, "req": None, "hq": hq(NOW - 90)}})
        self.assertEqual(FD.findings(self.proj)[1]["items"][0]["hq"], hq(NOW - 90))
        FD._save(key, {self.gk: {"ig": 0, "req": None, "hq": hq(NOW - 90)}, nk: {"ig": 0, "req": None, "hq": hq(NOW - 200)}})
        self.assertEqual(FD.findings(self.proj)[1]["items"][0]["hq"], hq(NOW - 90))

    def _rename(self, *rows):
        key = OC.repo_key(self.proj)
        with open(OC._ledger_path(key), "w", encoding="utf-8") as f:
            f.write("".join(json.dumps(r) + "\n" for r in rows))
        with open(OC._alias_path(key), "w", encoding="utf-8") as f:
            json.dump({"flow": "flow-new"}, f)
        return key, FD.item_key("gate", "flow-new", "verify", "")

    def test_renamed_pipeline_is_one_item(self):
        self._rename(row(NOW - 300, gc={"verify": 1}, ss={"verify": "back"}),
                     row(NOW - 100, gc={}, gr={"verify": 0}, ss={"verify": "done"}, name="flow-new"))
        items = FD.findings(self.proj)[1]["items"]
        self.assertEqual([(it["pipe"], it["state"], it["n"]) for it in items], [("flow-new", "resolved", 1)])

    def test_mark_under_the_old_name_still_counts(self):
        fail = row(NOW - 300, gc={"verify": 1}, ss={"verify": "back"})
        key, nk = self._rename(fail)
        FD._save(key, {self.gk: {"ig": NOW - 200, "req": {"at": NOW - 250, "to": "mbox-a"}}})
        it = FD.findings(self.proj)[1]["items"][0]
        self.assertEqual((it["k"], it["state"], it["ig"], it["req"]["at"]), (nk, "ignored", NOW - 200, NOW - 250))
        self.assertEqual(FD.set_item({"proj": self.proj, "k": nk, "act": "unignore"})[0], 200)
        self.assertEqual(FD._load(key), {nk: {"ig": 0, "req": {"at": NOW - 250, "to": "mbox-a"}}})   # moved, request kept
        self.assertEqual(FD.findings(self.proj)[1]["items"][0]["state"], "unresolved")
        self.assertEqual(FD.set_item({"proj": self.proj, "k": self.gk, "act": "ignore"})[0], 400)    # the old key is no item

    def test_marks_under_both_names_later_wins(self):
        key, nk = self._rename(row(NOW - 300, gc={"verify": 1}, ss={"verify": "back"}))
        req = lambda t: {"at": t, "to": "mbox-a"}   # noqa: E731
        FD._save(key, {self.gk: {"ig": NOW - 100, "req": req(NOW - 90)}, nk: {"ig": NOW - 200, "req": req(NOW - 80)}})
        it = FD.findings(self.proj)[1]["items"][0]
        self.assertEqual((it["ig"], it["req"]["at"]), (NOW - 100, NOW - 80))

    def test_store_cap_with_renamed_marks(self):
        key, nk = self._rename(row(NOW - 300, gc={"verify": 1}, ss={"verify": "back"}))
        FD._save(key, dict([("%016x" % i, {"ig": NOW - 1000 - i, "req": None}) for i in range(FD.FD_STORE_MAX - 1)]
                           + [(self.gk, {"ig": NOW - 200, "req": None})]))
        self.assertEqual(FD.set_item({"proj": self.proj, "k": nk, "act": "ignore"})[0], 200)
        st = FD._load(key)
        self.assertEqual((len(st), st[nk]["ig"], self.gk in st), (FD.FD_STORE_MAX, NOW, False))

    def test_bad_alias_file_changes_nothing(self):
        key, _nk = self._rename(row(NOW - 300, gc={"verify": 1}, ss={"verify": "back"}))
        with open(OC._alias_path(key), "w", encoding="utf-8") as f:
            f.write("{not json")
        FD._save(key, {self.gk: {"ig": NOW - 200, "req": None}})
        it = FD.findings(self.proj)[1]["items"][0]
        self.assertEqual((it["k"], it["pipe"], it["state"]), (self.gk, "flow", "ignored"))

    def test_r2_bad_input_400(self):
        self.assertEqual(FD.findings(os.path.join(self.tmp, "other"))[0], 400)
        bad = [{"proj": "/nope", "k": self.gk, "act": "ignore"}, {"proj": self.proj, "k": "XYZ", "act": "ignore"},
               {"proj": self.proj, "k": self.gk, "act": "send"}, {"proj": self.proj, "k": self.gk, "act": "req"},
               {"proj": self.proj, "k": self.gk, "act": "req", "to": "a\nb"}, {"proj": self.proj, "k": "0" * 16, "act": "ignore"},
               None]
        for req in bad:
            self.assertEqual(FD.set_item(req)[0], 400, req)
        self.assertFalse(os.path.exists(FD._path(OC.repo_key(self.proj))))

    def test_r2_post_needs_viewer_origin(self):
        body = {"proj": self.proj, "k": self.gk, "act": "ignore"}
        self.assertEqual(post("/api/findings/set", body)[0], 403)                          # no Origin
        self.assertEqual(post("/api/findings/set", body, origin="http://evil.example")[0], 403)
        self.assertFalse(os.path.exists(FD._path(OC.repo_key(self.proj))))


if __name__ == "__main__":
    unittest.main()
