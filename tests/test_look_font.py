"""The «Dial-up BBS» screen style's font: served by Chouette under a hashed URL, licence shipped, CSP unchanged."""
import hashlib
import importlib.util
import io
import os
import re
import unittest
from tests._load import load, chouette

cs = load()
pg = chouette("page")
rg = chouette("routes_get")
feat = chouette("features")
demo = chouette("demo")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FONT = os.path.join(ROOT, "web", "fonts", "neodgm.woff2")
URLS = [p for p, (_, ctype) in pg.PWA_FILES.items() if ctype == "font/woff2"]


class _U:
    query = ""

    def __init__(self, path):
        self.path = path


def _read(*parts):
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as f:
        return f.read()


def _get(routes, path):
    h = cs.Handler.__new__(cs.Handler)
    sent = []
    h.headers = {}
    h.wfile = io.BytesIO()
    h.send_response = lambda code: sent.append(("code", code))
    h.send_header = lambda k, v: sent.append((k, v))
    h.end_headers = lambda: None
    routes[path](h, _U(path))
    return dict(sent), h.wfile.getvalue()


class LookFont(unittest.TestCase):
    def test_font_route(self):
        self.assertEqual(len(URLS), 1)
        with open(FONT, "rb") as f:
            raw = f.read()
        self.assertEqual(raw[:4], b"wOF2")
        tag = re.match(r"^/fonts/neodgm-([0-9a-f]{8})\.woff2$", URLS[0]).group(1)
        self.assertEqual(hashlib.sha256(raw).hexdigest()[:8], tag)

        class H:
            _GET_ROUTES = dict(cs.Handler._GET_ROUTES)
            _POST_ROUTES = {}
        demo.install(H, "b")
        for routes in (cs.Handler._GET_ROUTES, H._GET_ROUTES):
            hdr, body = _get(routes, URLS[0])
            self.assertEqual((hdr["code"], hdr["Content-Type"]), (200, "font/woff2"))
            self.assertEqual(hdr["Cache-Control"], "public, max-age=31536000, immutable")
            self.assertEqual(hdr["X-Content-Type-Options"], "nosniff")
            self.assertEqual(hdr["Content-Length"], str(len(raw)))
            self.assertEqual(body, raw)
        self.assertIsNone(feat.route_feature(URLS[0]))

    def test_missing_font_is_not_cached(self):
        old = pg.PWA_FILES[URLS[0]]
        pg.PWA_FILES[URLS[0]] = (b"", "font/woff2")
        try:
            code, hdr, _ = pg.pwa_reply(URLS[0])
        finally:
            pg.PWA_FILES[URLS[0]] = old
        self.assertEqual(code, 404)
        self.assertNotIn("Cache-Control", dict(hdr))

    def test_url_and_licence(self):
        css = _read("web", "css", "97-look-bbs.css")
        urls = re.findall(r"url\(\s*['\"]?([^'\")\s]+)", css)
        self.assertEqual(urls, URLS)
        self.assertIn("SIL OPEN FONT LICENSE Version 1.1", _read("web", "fonts", "neodgm-OFL.txt"))
        self.assertIn("font-src 'self'", rg.PAGE_CSP.split("; "))

    @unittest.skipUnless(importlib.util.find_spec("setuptools"), "test interpreter lacks setuptools (setup.py imports it)")
    def test_font_and_licence_in_the_wheel_bundle(self):
        spec = importlib.util.spec_from_file_location("_look_setup", os.path.join(ROOT, "setup.py"))
        setup = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(setup)
        shipped = setup.bundle_files()
        self.assertIn("web/fonts/neodgm.woff2", shipped)
        self.assertIn("web/fonts/neodgm-OFL.txt", shipped)


if __name__ == "__main__":
    unittest.main()
