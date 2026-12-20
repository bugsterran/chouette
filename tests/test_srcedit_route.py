"""R4: POST /api/structure/save (routes_post `_p_structure_save`) — viewer Origin checked first with the body unread,
body cap 413, feature gate. `srcedit_save` is replaced on routes_post: nothing is read or written on disk."""
import unittest
from unittest import mock

from tests._load import load, chouette
from tests.test_routes_post import post, EVIL, OWN

load()
RP = chouette("routes_post")
F = chouette("features")
S = chouette("srcedit")
T = chouette("structure_tree")
BODY = {"path": "/tmp/x", "file": "a.py", "text": "y\n", "base": "0" * 64, "dry": True}


class SaveRoute(unittest.TestCase):
    def setUp(self):
        self.seen = []
        for p in (mock.patch.object(RP, "srcedit_save", lambda req: (self.seen.append(req), (200, {"ok": True}))[1]),
                  mock.patch.object(F, "_TOGGLES", {"srcedit": True})):   # off by default (manifest default_on false)
            p.start()
            self.addCleanup(p.stop)

    def test_R4_no_or_foreign_origin_403_body_unread(self):
        for origin in ("", EVIL, "null"):
            with self.subTest(origin=origin):
                code, out, h = post("/api/structure/save", BODY, origin=origin)
                self.assertEqual(code, 403, out)
                self.assertEqual(h.rfile.reads, 0)
                self.assertTrue(h.close_connection)
        self.assertEqual(self.seen, [])

    def test_R4_viewer_origin_reaches_handler(self):
        code, out, _h = post("/api/structure/save", BODY, origin=OWN)
        self.assertEqual((code, out), (200, {"ok": True}))
        self.assertEqual(self.seen, [BODY])

    def test_R4_oversize_body_413_nothing_written(self):
        self.assertEqual(S.SE_BODY_MAX, 2 * T.FILE_MAX_BYTES + 8192)
        code, out, h = post("/api/structure/save", BODY, clen=S.SE_BODY_MAX + 1, origin=OWN)
        self.assertEqual(code, 413, out)
        self.assertEqual(h.rfile.reads, 0)
        self.assertTrue(h.close_connection)
        self.assertEqual(self.seen, [])                   # srcedit never called: nothing can be written

    def test_R4_feature_off_404(self):
        for tg in ({"srcedit": False}, {}):               # off when toggled off and when no toggle is saved
            with self.subTest(toggles=tg), mock.patch.object(F, "_TOGGLES", tg):
                code, out, _h = post("/api/structure/save", BODY, origin=OWN)
                self.assertEqual((code, out), (404, {"error": "feature off"}))
        self.assertEqual(self.seen, [])

    def test_R4_manifest_off_by_default_for_public(self):
        m = F._load(F.FEATURES_DIR)["srcedit"]
        self.assertIs(m["default_on_public"], False)
        self.assertIs(m["default_on"], False)
        self.assertEqual((m["modules"], m["web"]), (["srcedit"], []))
        self.assertEqual(F.route_feature("/api/structure/save"), "srcedit")


if __name__ == "__main__":
    unittest.main()
