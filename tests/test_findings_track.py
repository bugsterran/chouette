"""How far a finding's request got (chouette/findings.py `_track`, `ck`, `ok`; bus.relay_seen). Temp files only, git faked."""
import json
import os
import shutil
import subprocess
import tempfile
import types
import unittest

from tests._load import chouette
from tests.test_findings import row
from tests.test_routes_post import OWN, post

FD = chouette("findings")
FR = chouette("findings_runs")
OC = chouette("pl_outcome")
ST = chouette("pl_outcome_store")
PP = chouette("pipeline_projects")
HE = chouette("harness_evidence")
GI = chouette("gitinfo")
bus = chouette("bus")
import mailbox_core  # noqa: E402  (on sys.path after the loader)

NOW = 2_000_000_000.0
NS = 10 ** 9
FAIL = dict(gc={"verify": 1}, ss={"verify": "back"})
PASS = dict(gc={}, gr={"verify": 0}, ss={"verify": "done"})


class Track(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="findings-track-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.proj = os.path.join(self.tmp, "proj")
        os.makedirs(self.proj)
        self.now, self.git, self.calls = NOW, (0, ""), []
        for m, k, v in ((ST, "OC_EVAL_DIR", os.path.join(self.tmp, "eval")), (HE, "EV_FILE", os.path.join(self.tmp, "evidence.jsonl")),
                        (FR, "_now", lambda: self.now), (FR, "_SEEN", {"ev": None, "prune": 0.0, "err": ""}), (FD, "_now", lambda: self.now),
                        (PP, "allowed_projects", lambda: [self.proj]), (GI, "_git_run", self.run_git),
                        (bus, "BUS", os.path.join(self.tmp, "bus.jsonl")), (mailbox_core, "ACKS", os.path.join(self.tmp, "acks.jsonl"))):
            self.addCleanup(setattr, m, k, getattr(m, k))
            setattr(m, k, v)
        self.key = OC.repo_key(self.proj)
        os.makedirs(os.path.dirname(OC._ledger_path(self.key)))
        self.ledger(row(NOW - 900, **FAIL))
        self.gk = FD.item_key("gate", "flow", "verify", "")

    def run_git(self, cwd, args, timeout, wait=None):
        self.calls.append((cwd, args, timeout, wait))
        if isinstance(self.git, Exception):
            raise self.git
        return types.SimpleNamespace(returncode=self.git[0], stdout=self.git[1])

    def lines(self, path, rows):
        with open(path, "a", encoding="utf-8") as f:
            f.write("".join(json.dumps(r) + "\n" for r in rows))

    def ledger(self, *rows):
        self.lines(OC._ledger_path(self.key), rows)

    def msg(self, mid, at, to="mbox-a", thread="finding-fix", src="viewer"):
        self.lines(bus.BUS, [{"id": mid, "t": int(at * NS), "from": "me", "idSrc": src, "to": to, "thread": thread, "body": "SECRET"}])

    def ack(self, mid, kind, at, who="mbox-a"):
        self.lines(mailbox_core.ACKS, [{"id": mid, "who": who, "kind": kind, "t": int(at * NS)}])

    def item(self, k=None):
        code, out = FD.findings(self.proj)
        self.assertEqual(code, 200)
        self.assertNotIn("SECRET", json.dumps(out))
        return next(x for x in out["items"] if x["k"] == (k or self.gk))

    def mark(self, **kw):
        FD._save(self.key, {self.gk: dict({"ig": 0, "req": None}, **kw)})

    def set(self, act, **kw):
        return FD.set_item(dict({"proj": self.proj, "k": self.gk, "act": act}, **({"to": "mbox-a"} if act in FD.FD_SEND else {}), **kw))

    def test_delivery_states(self):   # R1
        self.assertEqual(bus.relay_seen("a0000001", "mbox-a"), 0)          # no receipt file yet
        self.ack("a0000001", "delivered", NOW)
        self.ack("a0000001", "hooked", NOW + 5)
        self.ack("a0000001", "hooked", NOW + 9)
        self.ack("a0000001", "ack", NOW + 7)
        self.ack("a0000002", "ack", NOW + 3)
        self.ack("a0000002", "ack", NOW + 4)
        self.ack("a0000003", "delivered", NOW)
        self.ack("a0000004", "hooked", NOW, who="mbox-b")
        self.ack("a0000005", "hooked", 0)
        got = [bus.relay_seen("a000000%d" % i, "mbox-a") for i in range(1, 7)]
        self.assertEqual(got, [NOW + 5, NOW + 3, None, None, None, 0])     # hook · confirmed · watcher only · another id · no time · none
        self.assertIsInstance(got[5], int)
        self.addCleanup(setattr, bus, "_read_tail", bus._read_tail)

        def broken(*a):
            raise PermissionError("no")
        bus._read_tail = broken
        self.ack("a0000001", "ack", NOW + 20)
        self.assertIsNone(bus.relay_seen("a0000001", "mbox-a"))
        self.assertIsNone(bus.relay_seen("a0000006", "mbox-a"))            # unknown, not «no receipt»

    def test_message_match(self):   # R1
        q = lambda at, **kw: dict({"at": at, "to": "mbox-a"}, **kw)   # noqa: E731
        got = lambda k=None: self.item(k)["tr"]["req"]["got"]   # noqa: E731
        self.msg("a0000001", NOW - 500.02)
        self.msg("a0000002", NOW - 496.82)
        for i, at in ((1, NOW - 480), (2, NOW - 470)):
            self.ack("a000000%d" % i, "hooked", at)
        self.ledger(row(NOW - 800, gc={"build": 1}, ss={"build": "back"}))
        bk = FD.item_key("gate", "flow", "build", "")
        FD._save(self.key, {self.gk: {"ig": 0, "req": q(NOW - 500)}, bk: {"ig": 0, "req": q(NOW - 496.8)}})
        self.assertEqual((got(), got(bk)), (NOW - 480, NOW - 470))         # each mark gets its own message
        self.mark(req=q(NOW - 496.8, mid="a0000001"))
        self.assertEqual(got(), NOW - 480)                                 # the id wins over the nearest one
        for m in (q(NOW - 496.8, mid="ffffffff"), q(NOW - 400), dict(q(NOW - 496.8), to="mbox-z"), q(NOW - 501)):
            self.mark(req=m)
            self.assertIsNone(got(), m)
        self.mark(hq=q(NOW - 496.8))                                       # another thread
        self.assertIsNone(self.item()["tr"]["hq"]["got"])
        self.msg("a0000003", NOW - 300.01, src="env")                      # not sent by the page
        self.mark(req=q(NOW - 300))
        self.assertIsNone(got())
        self.msg("a0000004", NOW - 200.01)
        self.mark(req=q(NOW - 200))
        self.assertEqual(got(), 0)                                         # found, no receipt

    def test_commit_count(self):   # R1
        cs = lambda: {q: (t["cs"], t["more"]) for q, t in self.item()["tr"].items()}   # noqa: E731
        self.assertEqual((self.item()["tr"], self.calls), ({}, []))        # no request: no git
        req, hq = {"at": NOW - 500.5, "to": "mbox-a"}, {"at": NOW - 100, "to": "mbox-a"}
        self.mark(req=req)
        self.assertEqual(cs(), {"req": (0, False)})
        self.mark(req=req, hq=hq)
        self.calls.clear()
        self.git = (0, "".join("%d\n" % (NOW - x) for x in (50, 100, 400, 501)))
        self.assertEqual(cs(), {"req": (3, False), "hq": (1, False)})
        self.assertEqual(self.calls, [(self.proj, ["log", "--branches", "HEAD", "--since=@%d" % (NOW - 501), "-n", "51", "--format=%ct", "--"], 3, 0.5)])
        self.git = (0, ("%d\n" % NOW) * 51)
        self.assertEqual(cs(), {"req": (50, True), "hq": (50, True)})
        for bad in ((128, ""), (0, "fatal: x"), subprocess.TimeoutExpired("git", 3), OSError()):
            self.git = bad
            self.assertEqual(cs(), {"req": (None, False), "hq": (None, False)}, bad)
        self.calls.clear()
        self.assertEqual(self.set("ignore")[0], 200)
        self.assertEqual(self.calls, [])                                   # never under _LOCK

    def test_ok_time(self):   # R2
        self.mark(req={"at": NOW - 800, "to": "mbox-a"})
        af = lambda: (lambda x: (x["state"], x["af"]["p"], x["af"]["f"], x["af"]["ok"]))(self.item())   # noqa: E731
        self.assertEqual(af(), ("unresolved", 0, 0, 0))
        self.ledger(row(NOW - 750, **PASS))                                # started before the request (t0 = NOW - 850)
        self.assertEqual(af(), ("resolved", 0, 0, NOW - 750))
        self.ledger(row(NOW - 600, **PASS))
        self.assertEqual(af(), ("resolved", 1, 0, NOW - 750))              # the first pass stays the time
        self.ledger(row(NOW - 500, **FAIL))
        self.assertEqual(af(), ("recurred", 1, 1, 0))
        self.ledger(row(NOW - 400, **PASS), row(NOW - 300, ss={"verify": "done"}))
        self.assertEqual(af(), ("resolved", 2, 1, NOW - 400))              # the last run says nothing about the gate

    def test_gate_run_after_the_request_in_an_open_run(self):   # R2
        """A run can stay open for hours: its gate that ran again after the request counts, whenever the run began."""
        self.mark(req={"at": NOW - 800, "to": "mbox-a"}, hq={"at": NOW - 780, "to": "mbox-a"})
        red = lambda ran: row(NOW - 750, gc={}, gr={"verify": 1}, ss={"verify": "done"}, **({"gt": {"verify": ran}} if ran else {}))   # noqa: E731
        for ran, af, hf in ((NOW - 760, 1, 1), (NOW - 790, 1, 0), (NOW - 820, 0, 0), (0, 0, 0)):   # after both · between · before · not recorded
            open(OC._ledger_path(self.key), "w", encoding="utf-8").close()
            self.ledger(row(NOW - 900, **FAIL), red(ran))
            it = self.item()
            self.assertEqual((it["af"]["f"], it["hf"]["f"], it["af"]["ok"]), (af, hf, 0), ran)
        self.ledger(row(NOW - 700, gt={"verify": NOW - 710}, **PASS))
        self.assertEqual([self.item()["af"][x] for x in ("p", "ok")], [1, NOW - 700])

    def test_gate_run_after_the_run_ended(self):   # R2
        """The run is closed at its last stage's end; its gate ran again later, after the request or the «Ignore»."""
        ended = lambda **kw: row(NOW - 820, gt={"verify": NOW - 700}, **kw)   # noqa: E731
        af = lambda: [self.item()["af"][x] for x in ("p", "f", "last", "ok")]   # noqa: E731
        for kw, want in ((PASS, [1, 0, NOW - 700, NOW - 700]), (FAIL, [0, 1, NOW - 700, 0])):
            open(OC._ledger_path(self.key), "w", encoding="utf-8").close()
            self.ledger(row(NOW - 900, **FAIL), ended(**kw))
            self.mark(req={"at": NOW - 800, "to": "mbox-a"})
            self.assertEqual(af(), want)
            self.mark(req={"at": NOW - 690, "to": "mbox-a"})
            self.assertEqual(af(), [0, 0, 0, 0])
        FD._save(self.key, {self.gk: {"ig": NOW - 800, "req": None}})
        self.assertEqual((self.item()["state"], self.item()["last"]), ("recurred", NOW - 700))
        FD._save(self.key, {self.gk: {"ig": NOW - 690, "req": None}})
        self.assertEqual(self.item()["state"], "ignored")

    def test_ok_time_of_a_test_run_item(self):   # R2
        rk = FD.item_key("run", "", "", "")
        put = lambda *cells: FR._save(self.key, [[int(NOW - ago), let, 40, n, ""] for ago, let, n in cells])   # noqa: E731
        ok = lambda: self.item(rk)["af"]["ok"]   # noqa: E731
        FD._save(self.key, {rk: {"ig": 0, "req": {"at": NOW - 9000, "to": "mbox-a"}}})
        red = (20000, "f", 2)
        put(red)
        self.assertEqual(ok(), 0)
        put(red, (8000, "p", None), (7000, "p", None))
        self.assertEqual(ok(), NOW - 8000)
        put(red, (8000, "p", None), (7000, "f", 1))
        self.assertEqual(ok(), 0)
        put(red, (8000, "p", None), (7000, "f", 1), (3000, "p", None))
        self.assertEqual(ok(), NOW - 3000)
        put(red, (9500, "p", None))
        self.assertEqual(ok(), 0)                                          # closed before the request

    def test_check_mark(self):   # R3
        self.assertEqual(self.set("check"), (400, {"ok": False, "err": "no request"}))
        self.assertFalse(os.path.exists(FD._path(self.key)))
        self.now = NOW - 700
        self.assertEqual(self.set("req", mid="a0000001")[1]["req"], {"at": NOW - 700, "to": "mbox-a", "mid": "a0000001"})
        self.ledger(row(NOW - 500, **FAIL))
        self.now = NOW
        af = self.item()["af"]
        for mid in ("xyz", "A0000001", "a000001", "a" * 33, "a0000001\n", "", 7):
            self.assertEqual(self.set("check", mid=mid)[0], 400, mid)
        self.assertEqual(FD.set_item({"proj": self.proj, "k": self.gk, "act": "check"})[0], 400)      # no `to`
        code, out = self.set("check", mid="a0000002")
        self.assertEqual((code, set(out)), (200, {"ok", "k", "ig", "req", "hq"}))
        self.msg("a0000002", NOW - .01, thread="finding-check")
        self.ack("a0000002", "hooked", NOW + 2)
        it = self.item()
        self.assertEqual((it["ck"], it["af"], it["tr"]["ck"]), ({"at": NOW, "to": "mbox-a", "mid": "a0000002"}, af, {"got": NOW + 2}))
        self.assertEqual(self.set("ignore")[0], 200)
        self.assertEqual(FD._load(self.key)[self.gk]["ck"], it["ck"])
        with open(OC._alias_path(self.key), "w", encoding="utf-8") as f:
            json.dump({"flow": "flow-new"}, f)
        nk = FD.item_key("gate", "flow-new", "verify", "")
        self.assertEqual(self.item(nk)["ck"], it["ck"])
        body = {"proj": self.proj, "k": nk, "act": "check", "to": "mbox-a"}
        self.assertEqual(post("/api/findings/set", body)[0], 403)          # no Origin
        self.assertEqual(post("/api/findings/set", body, origin=OWN)[0], 200)
        self.now = NOW + 10
        self.assertEqual(FD.set_item(dict(body, act="req"))[0], 200)       # a new fix request drops the old re-check
        self.assertEqual(FD._load(self.key), {nk: {"ig": NOW, "req": {"at": NOW + 10, "to": "mbox-a"}}})

    def test_junk_message_id_keeps_the_mark(self):   # R1
        self.mark(req={"at": NOW - 10, "to": "mbox-a", "mid": "../x"}, ck={"at": NOW - 20, "to": "mbox-a"})
        self.assertEqual(FD._load(self.key), {self.gk: {"ig": 0, "req": {"at": NOW - 10, "to": "mbox-a"}}})   # and an older `ck` goes

    def test_gate_request_counts(self):   # R4
        self.mark(req={"at": NOW - 800, "to": "mbox-a"}, hq={"at": NOW - 450, "to": "mbox-a"})
        self.ledger(row(NOW - 600, **FAIL), row(NOW - 300, **PASS))
        it = self.item()
        self.assertEqual(it["af"], {"p": 1, "f": 1, "last": NOW - 300, "part": False, "ok": NOW - 300})
        self.assertEqual(it["hf"], {"p": 1, "f": 0, "last": NOW - 300, "part": False, "ok": NOW - 300})
        self.mark(hq={"at": NOW - 250, "to": "mbox-a"})
        it = self.item()
        self.assertEqual((it["af"], it["hf"]), (None, {"p": 0, "f": 0, "last": 0, "part": False, "ok": 0}))


if __name__ == "__main__":
    unittest.main()
