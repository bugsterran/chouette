"""R5: POST /api/git/op (routes_post `_p_git_op`) — viewer Origin checked first with the body unread; feature gate.
`git_op` (git_write.handle) is replaced on routes_post: no git runs here."""
import unittest
from unittest import mock

from tests._load import load, chouette
from tests.test_routes_post import post, EVIL, OWN

load()
RP = chouette("routes_post")
F = chouette("features")
BODY = {"op": "fetch", "repo": "/tmp/x", "dry": True}


class GitOpRoute(unittest.TestCase):
    def setUp(self):
        self.seen = []
        for p in (mock.patch.object(RP, "git_op", lambda req: (self.seen.append(req), (200, {"ok": True}))[1]),
                  mock.patch.object(F, "_TOGGLES", {"gitops": True})):   # off by default (manifest default_on false)
            p.start()
            self.addCleanup(p.stop)

    def test_R5_no_or_foreign_origin_403_body_unread(self):
        for origin in ("", EVIL, "null"):
            with self.subTest(origin=origin):
                code, out, h = post("/api/git/op", BODY, origin=origin)
                self.assertEqual(code, 403, out)               # foreign Origin stops in do_POST's _origin_ok already
                self.assertEqual(h.rfile.reads, 0)
                self.assertTrue(h.close_connection)
        self.assertEqual(self.seen, [])

    def test_R5_viewer_origin_reaches_handler(self):
        code, out, _h = post("/api/git/op", BODY, origin=OWN)
        self.assertEqual((code, out), (200, {"ok": True}))
        self.assertEqual(self.seen, [BODY])

    def test_R5_oversize_body_not_parsed(self):
        code, _out, _h = post("/api/git/op", BODY, clen=5000, origin=OWN)
        self.assertEqual(self.seen, [None])               # handle(None) answers 400 in git_write

    def test_R5_feature_off_404(self):
        with mock.patch.object(F, "_TOGGLES", {"gitops": False}):
            code, out, _h = post("/api/git/op", BODY, origin=OWN)
        self.assertEqual((code, out), (404, {"error": "feature off"}))
        self.assertEqual(self.seen, [])

    def test_R5_off_without_a_toggle(self):
        with mock.patch.object(F, "_TOGGLES", {}):
            code, out, _h = post("/api/git/op", BODY, origin=OWN)
        self.assertEqual((code, out), (404, {"error": "feature off"}))
        self.assertEqual(self.seen, [])

    def test_R5_manifest_off_by_default_for_public(self):
        m = F._load(F.FEATURES_DIR)["gitops"]
        self.assertIs(m["default_on_public"], False)
        self.assertEqual(F.route_feature("/api/git/op"), "gitops")


if __name__ == "__main__":
    unittest.main()
