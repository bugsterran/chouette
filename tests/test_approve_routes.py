"""Feature `approve` routes (routes_get `_g_approve_pending`, routes_post `_p_approve`): feature gate, peer gate,
Origin rules and the body cap. The approve functions are replaced on the route modules except where a test says so."""
import http.client
import io
import json
import shutil
import tempfile
import os
import unittest
from unittest import mock

from tests._load import load, chouette
from tests.test_routes_post import post, EVIL, OWN, HOST, PORT

cs = load()
RG = chouette("routes_get")
RP = chouette("routes_post")
F = chouette("features")
A = chouette("approve")
SID = "11111111-2222-3333-4444-555555555555"
LOCAL = "http://localhost:%d" % PORT


def get(path):
    """Run do_GET on a socketless Handler; returns (status, parsed body or text)."""
    hdr = "Host: %s\r\n\r\n" % HOST
    h = cs.Handler.__new__(cs.Handler)
    h.headers = http.client.parse_headers(io.BytesIO(hdr.encode("latin-1")))
    h.rfile, h.wfile = io.BytesIO(b""), io.BytesIO()
    h.path, h.command, h.request_version = path, "GET", "HTTP/1.1"
    h.requestline = "GET %s HTTP/1.1" % path
    h.close_connection = False
    h.client_address = ("127.0.0.1", 0)
    h.do_GET()
    head, _, payload = h.wfile.getvalue().partition(b"\r\n\r\n")
    code = int(head.split(b"\r\n", 1)[0].split()[1])
    try:
        return code, json.loads(payload.decode("utf-8"))
    except ValueError:
        return code, payload.decode("utf-8", "replace")


class _Base(unittest.TestCase):
    peer = True

    def setUp(self):
        self.seen = []
        rec = lambda name, out: (lambda *a: (self.seen.append((name, a)), out)[1])   # noqa: E731
        for p in (mock.patch.object(F, "_TOGGLES", {"approve": True}),      # off by default (manifest default_on false)
                  mock.patch.object(RG, "peer_state", lambda addr: self.peer),
                  mock.patch.object(RG, "approve_pending", rec("pending", (200, {"ok": True, "items": []}))),
                  mock.patch.object(RP, "approve_decide", rec("decide", (200, {"ok": True}))),
                  mock.patch.object(RP, "approve_passkey", rec("passkey", (200, {"ok": True})))):
            p.start()
            self.addCleanup(p.stop)


class Gates(_Base):
    def test_R4_feature_off_404_everywhere(self):
        # R4: feature off (toggled off or never saved) -> every approve route 404s and nothing is called
        for tg in ({"approve": False}, {}):
            with self.subTest(toggles=tg), mock.patch.object(F, "_TOGGLES", tg):
                self.assertEqual(get("/api/approve/pending?sid=" + SID), (404, {"error": "feature off"}))
                for path in ("/api/approve/decide", "/api/approve/passkey"):
                    self.assertEqual(post(path, {}, origin=OWN)[:2], (404, {"error": "feature off"}))
        self.assertEqual(self.seen, [])

    def test_R4_manifest_off_by_default(self):
        # R4: off by default for both the owner and public installs
        m = F._load(F.FEATURES_DIR)["approve"]
        self.assertIs(m["default_on"], False)
        self.assertIs(m["default_on_public"], False)
        self.assertEqual(m["title"], "Approvals")
        self.assertEqual(m["modules"], ["approve"])
        for r in ("/api/approve/pending", "/api/approve/decide", "/api/approve/passkey"):
            self.assertEqual(F.route_feature(r), "approve")

    def test_R1_pending_passes_sid(self):
        # R1: the popup's poll reaches pending() with its sid
        self.assertEqual(get("/api/approve/pending?sid=" + SID), (200, {"ok": True, "items": []}))
        self.assertEqual(self.seen, [("pending", (SID,))])

    def test_R1_peer_gate_403_503(self):
        # R1 (rule 1): the input is reached only through the work routes' peer gate
        for ok, code in ((False, 403), (None, 503)):
            with self.subTest(peer=ok):
                self.peer = ok
                self.assertEqual(get("/api/approve/pending?sid=" + SID)[0], code)
                c, _out, h = post("/api/approve/decide", {"a": 1}, origin=OWN)
                self.assertEqual(c, code)
                self.assertTrue(h.close_connection)
        self.assertEqual(self.seen, [])

    def test_R2_missing_or_foreign_origin_403_body_unread(self):
        # R2: decide/passkey need an Origin (stricter than do_POST, which lets Origin-less posts through)
        for path in ("/api/approve/decide", "/api/approve/passkey"):
            for origin in ("", EVIL, "null"):
                with self.subTest(path=path, origin=origin):
                    code, _out, h = post(path, {"op": "remove"}, origin=origin)
                    self.assertEqual(code, 403)
                    self.assertEqual(h.rfile.reads, 0)
                    self.assertTrue(h.close_connection)
        self.assertEqual(self.seen, [])

    def test_R2_oversize_413(self):
        # R2: body over BODY_MAX (8 KiB) is refused unread
        self.assertEqual(A.BODY_MAX, 8192)
        code, _out, h = post("/api/approve/decide", {"a": 1}, clen=A.BODY_MAX + 1, origin=OWN)
        self.assertEqual(code, 413)
        self.assertEqual(h.rfile.reads, 0)
        self.assertEqual(self.seen, [])

    def test_R2_viewer_origin_reaches_handlers(self):
        # R2: both viewer origins reach decide; passkey gets the Origin for its own localhost rule
        self.assertEqual(post("/api/approve/decide", {"nonce": "x"}, origin=OWN)[:2], (200, {"ok": True}))
        self.assertEqual(post("/api/approve/passkey", {"op": "remove"}, origin=LOCAL)[:2], (200, {"ok": True}))
        self.assertEqual(self.seen, [("decide", ({"nonce": "x"},)), ("passkey", ({"op": "remove"}, LOCAL))])


class RegisterOrigin(_Base):
    def test_R2_port_register_refused_from_127_origin(self):
        # R2 port: through the real passkey_op, a 127.0.0.1 page cannot register (WebAuthn rpId is localhost)
        tmp = tempfile.mkdtemp(prefix="chouette-approve-rt-")
        self.addCleanup(shutil.rmtree, tmp, True)
        with open(os.path.join(tmp, "arm"), "w", encoding="ascii") as f:   # armed, so only the Origin can refuse
            f.write("ABCD2345")
        with mock.patch.object(RP, "approve_passkey", A.passkey_op), mock.patch.object(A.sys, "platform", "darwin"), \
                mock.patch.object(A, "ARM_PATH", os.path.join(tmp, "arm")), mock.patch.object(A, "APPROVE_DIR", tmp), mock.patch.object(A, "REQ_DIR", os.path.join(tmp, "req")), \
                mock.patch.object(A, "PASSKEY_PATH", os.path.join(tmp, "passkey.json")), \
                mock.patch.object(A, "LOG_PATH", os.path.join(tmp, "approve.jsonl")):
            code, out, _h = post("/api/approve/passkey", {"op": "register", "code": "ABCD2345", "cred": "Y3JlZA"}, origin=OWN)
        self.assertEqual((code, out), (403, {"ok": False, "err": "localhost origin required"}))
        self.assertEqual(os.listdir(tmp), ["arm"])

    def test_R4_off_macos_routes_refuse(self):
        # R4: with the real approve functions on a non-macOS platform every route answers 404 unsupported
        with mock.patch.object(RG, "approve_pending", A.pending), mock.patch.object(RP, "approve_decide", A.decide), \
                mock.patch.object(RP, "approve_passkey", A.passkey_op), mock.patch.object(A.sys, "platform", "linux"):
            self.assertEqual(get("/api/approve/pending?sid=" + SID), (404, {"ok": False, "err": "unsupported"}))
            self.assertEqual(get("/api/approve/pending")[1]["supported"], False)
            for path in ("/api/approve/decide", "/api/approve/passkey"):
                self.assertEqual(post(path, {"op": "register"}, origin=LOCAL)[:2], (404, {"ok": False, "err": "unsupported"}))

    def test_R4_no_remove_route(self):
        # R4: removal is terminal-only (`chouette approve reset`): op remove is a bad op and no remove path exists
        with mock.patch.object(RP, "approve_passkey", A.passkey_op), mock.patch.object(A.sys, "platform", "darwin"):
            self.assertEqual(post("/api/approve/passkey", {"op": "remove"}, origin=LOCAL)[:2], (400, {"ok": False, "err": "bad op"}))
        for path in ("/api/approve/remove", "/api/approve/passkey/remove"):
            self.assertEqual(post(path, {}, origin=LOCAL)[0], 404)


if __name__ == "__main__":
    unittest.main()
