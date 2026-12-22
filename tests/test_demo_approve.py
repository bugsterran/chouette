"""Demo «Approvals» (chouette/demo_http.py · demo_data.py · demo_tools.py): one pending Bash item on the blocked «search» session,
features {approve: true} in the demo state, and decide / passkey POSTs stay the no-op. Synthetic world only — nothing real is read."""
import hashlib
import json
import re
import shlex
import unittest

from tests._load import chouette


class _U:
    def __init__(self, q="", path=""):
        self.query, self.path = q, path


class DemoApproveTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.demo = chouette("demo")
        cls.w = cls.demo.World(anchor=1_790_000_000, page_build="b", now=1_790_000_000)
        cls.search = cls.w.by["search"]

    def pending(self, sid):
        code, out = self.demo.respond(self.w, "/api/approve/pending", _U("sid=" + sid))
        self.assertEqual(code, 200)
        return out

    def test_r1_one_item_on_the_blocked_search_session(self):
        # R1: the blocked «search» session lists exactly one Bash request from its waiting subagent
        out = self.pending(self.search["sid"])
        self.assertEqual((out["ok"], out["passkey"], out["demo"]), (True, True, True))
        self.assertEqual(len(out["items"]), 1)
        it = out["items"][0]
        self.assertEqual(set(it), {"nonce", "aid", "tool", "input", "hash", "t0", "rej"})
        self.assertRegex(it["nonce"], r"^[A-Za-z0-9_-]{24}$")
        self.assertRegex(it["aid"], r"^[0-9a-zA-Z_-]{1,64}$")
        self.assertEqual(it["tool"], "Bash")
        self.assertEqual(it["rej"], "")
        self.assertEqual(it["hash"], hashlib.sha256(it["input"].encode("utf-8")).hexdigest())
        inp = json.loads(it["input"])
        self.assertEqual(set(inp), {"command", "description"})
        self.assertEqual(it["input"], json.dumps(inp, sort_keys=True, ensure_ascii=False, separators=(",", ":")))   # canonical form
        st = self.demo.respond(self.w, "/api/state", _U("since=0"))[1]
        row = next(s for s in st["sessions"] if s["sid"] == self.search["sid"])
        self.assertTrue(row["blocked"])
        self.assertIn(it["aid"], [x["aid"] for x in row["sub"]])

    def test_r4_other_sessions_have_none(self):
        # R4: every other session (and no sid) lists nothing
        for s in self.w.sess:
            if s["k"] != "search":
                self.assertEqual(self.pending(s["sid"])["items"], [])
        self.assertEqual(self.pending("")["items"], [])

    def test_r4_demo_settings_shows_registered(self):
        # R4: the Settings status read (no sid) says supported + registered, so the row shows «Registered» and no register button
        out = self.pending("")
        self.assertEqual((out["passkey"], out["supported"]), (True, True))
        self.assertNotIn("armed", out)
        self.assertIsInstance(out["created"], int)
        self.assertLess(out["created"], self.w.a)

    def test_r1_demo_hook_row(self):
        # R1, R2, R3: the Settings read shows one connected and one missing account with a pasteable line; one live session never asks
        hook = self.pending("")["hook"]
        self.assertEqual(hook["accounts"], [{"name": "personal", "state": "on"}, {"name": "work", "state": "missing"}])
        (h,) = json.loads(hook["line"])["hooks"]
        self.assertEqual((h["type"], h["timeout"]), ("command", 600))
        self.assertEqual(shlex.split(h["command"]), ["/usr/bin/python3", "/home/demo/.chouette/hooks/perm_approve.py"])   # setup-claude's shape
        self.assertNotIn("hook", self.pending(self.search["sid"]))
        st = self.demo.respond(self.w, "/api/state", _U("since=0"))[1]
        quiet = {s["sid"] for s in st["sessions"] if s.get("plat") in (None, "", "cc") and s["state"] not in ("done", "gone", "unknown")
                 and s.get("pmode") in ("auto", "bypassPermissions", "dontAsk")}
        self.assertEqual(quiet, {self.w.by["web"]["sid"]})

    def test_r1_demo_state_and_prefs_turn_approve_on(self):
        # R1: the popup's gate (FEATS.approve === true) holds in the demo; Settings shows the same
        st = self.demo.respond(self.w, "/api/state", _U("since=0"))[1]
        self.assertEqual(st["features"], {"approve": True})
        prefs = self.demo.respond(self.w, "/api/prefs", _U(""))[1]
        for f in prefs["features"]:
            if f["id"] == "approve":
                self.assertEqual((f["on"], f["set"]), (True, True))

    def test_r2_decide_is_a_noop(self):
        # R2 (demo): decide and passkey POSTs answer demo:true and change nothing
        class H:
            _GET_ROUTES = {"/": "page", "/api/state": "real"}
            _POST_ROUTES = {"/api/approve/decide": "real", "/api/approve/passkey": "real"}
        world = self.demo.install(H, "b")
        sid = world.by["search"]["sid"]
        before = self.demo.respond(world, "/api/approve/pending", _U("sid=" + sid))[1]
        sent = []

        class Req:
            def _body_json(self, cap, d):
                return {"sid": sid, "nonce": before["items"][0]["nonce"], "decision": "allow"}

            def _raw_json(self, code, out):
                sent.append((code, out))
        for p in ("/api/approve/decide", "/api/approve/passkey"):
            H._POST_ROUTES[p](Req(), _U("", p))
        self.assertEqual(sent, [(200, {"ok": True, "demo": True})] * 2)
        after = self.demo.respond(world, "/api/approve/pending", _U("sid=" + sid))[1]
        self.assertEqual(before, after)

    def test_r1_input_stays_out_of_state(self):
        # R1 / rule 1: the pending input is only on the pending route, never in the demo state
        it = self.pending(self.search["sid"])["items"][0]
        blob = json.dumps(self.demo.respond(self.w, "/api/state", _U("since=0&cards=300"))[1], ensure_ascii=False)
        self.assertNotIn(it["input"], blob)
        self.assertNotIn(it["nonce"], blob)
        self.assertIsNone(re.search(re.escape(json.loads(it["input"])["command"]), blob))



def _get(handler_cls, path):
    """do_GET on a socketless handler (same dispatch as the server: host check, feature gate, route table) -> (status, body)."""
    import http.client
    import io
    from tests.test_routes_post import HOST
    h = handler_cls.__new__(handler_cls)
    h.headers = http.client.parse_headers(io.BytesIO(("Host: %s\r\n\r\n" % HOST).encode("latin-1")))
    h.rfile, h.wfile = io.BytesIO(b""), io.BytesIO()
    h.path, h.command, h.request_version = path, "GET", "HTTP/1.1"
    h.requestline = "GET %s HTTP/1.1" % path
    h.close_connection = False
    h.client_address = ("127.0.0.1", 0)
    h.do_GET()
    head, _, payload = h.wfile.getvalue().partition(b"\r\n\r\n")
    return int(head.split(b"\r\n", 1)[0].split()[1]), json.loads(payload.decode("utf-8"))


class DemoApproveDispatchTest(unittest.TestCase):
    """R1 / R4 through the real GET dispatch: the demo gate reads DEMO_FEATS, live mode still reads the saved toggles."""

    @classmethod
    def setUpClass(cls):
        from tests._load import load
        cls.cs = load()
        cls.F = chouette("features")
        cls.demo = chouette("demo")

    def test_r1_demo_dispatch_answers_pending_with_real_feature_off(self):
        # R1: a bare --demo server answers /api/approve/pending even when the real config has the feature off
        from unittest import mock

        class H(self.cs.Handler):
            pass
        world = self.demo.install(H, "b")
        sid = world.by["search"]["sid"]
        with mock.patch.object(self.F, "_TOGGLES", {"approve": False}):
            code, out = _get(H, "/api/approve/pending?sid=" + sid)
        self.assertEqual(code, 200, out)
        self.assertEqual(len(out["items"]), 1)
        self.assertIs(self.cs.Handler._feature_off, self.cs.Handler.__dict__["_feature_off"])   # the live class is untouched

    def test_r4_live_dispatch_feature_off_still_404(self):
        # R4: live mode with the feature off (toggled off or never saved) -> 404 feature off
        from unittest import mock
        for tg in ({"approve": False}, {}):
            with self.subTest(toggles=tg), mock.patch.object(self.F, "_TOGGLES", tg):
                self.assertEqual(_get(self.cs.Handler, "/api/approve/pending?sid=" + "1" * 8), (404, {"error": "feature off"}))

if __name__ == "__main__":
    unittest.main()
