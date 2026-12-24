"""structure_preview: template preview reads, include resolution, mock store and routes (temp dirs only; the
plug-in, the allow list and ~/.claude are patched — R1–R3, R5)."""
import html
import json
import os
import shutil
import tempfile
import unittest
from unittest import mock

from tests._load import chouette

SPV = chouette("structure_preview")
STO = chouette("structure_tplstore")
ST = chouette("structure_tree")
RS = chouette("routes_struct")
RG = chouette("routes_get")
RP = chouette("routes_post")


def _fake_mock(src, ctx):
    return {"user": {"name": "name", "role": "role"}, "show": True}


def _fake_render(src, data, ctx):
    """One line per directive: `inc <target>` -> ctx.read; anything else prints the user name escaped."""
    out, inc, notes = [], [], []
    for ln in src.splitlines():
        if ln.startswith("inc "):
            rel, text = ctx.read(ln[4:], ctx.rel)
            if rel is None:
                notes.append({"k": "include", "label": "include: %s (%s)" % (ln[4:], text), "line": 1})
                out.append("[%s]" % html.escape(text))
            else:
                inc.append(rel)
                out.append(html.escape(text.strip()))
        else:
            out.append(html.escape(str((data.get("user") or {}).get("name", ""))))
    return {"body": "<p>" + "|".join(out) + "</p><script>x()</script>", "notes": notes, "inc": inc, "cut": False}


FAKE = {"render": _fake_render, "mock": _fake_mock, "label": "FAKE"}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="chouette-tplprev-"))
        self.root = os.path.join(self.tmp, "repo")
        self.outside = os.path.join(self.tmp, "outside")
        self.store = os.path.join(self.tmp, "data", "tplmock")
        os.makedirs(self.root)
        os.makedirs(self.outside)
        self.keep = set()
        self.p = [mock.patch.object(SPV, "_root_keep", self._root_keep),
                  mock.patch.object(SPV, "_spec_for", lambda rel: FAKE if rel.endswith((".jsp", ".jspf")) else None),
                  mock.patch.object(STO, "STORE_DIR", self.store),
                  mock.patch.object(ST, "_claude_dirs", lambda: {os.path.join(self.tmp, "home", ".claude")})]
        for p in self.p:
            p.start()

    def tearDown(self):
        for p in self.p:
            p.stop()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _root_keep(self, path):
        if path != self.root:
            return "", None, {"ok": False, "msg": "Only projects shown on screen can be opened."}
        return self.root, set(self.keep), None

    def put(self, rel, text, listed=True):
        fp = os.path.join(self.root, rel)
        os.makedirs(os.path.dirname(fp), exist_ok=True)
        with open(fp, "w", encoding="utf-8") as f:
            f.write(text)
        if listed:
            self.keep.add(rel)
        return fp

    def get(self, file):
        return SPV.preview(self.root, file)


class Render(Base):
    def test_r1_page_is_sandbox_ready(self):
        self.put("web/a.jsp", "x\n")
        code, r = self.get("web/a.jsp")
        self.assertEqual(code, 200)
        self.assertTrue(r["ok"])
        self.assertIn("Content-Security-Policy", r["html"].split("<head>", 1)[1][:60])
        self.assertIn("<p>name</p>", r["html"])
        self.assertNotIn("x()", r["html"])                      # tpl_html.inert ran
        self.assertEqual(r["mock"], _fake_mock("", None))
        self.assertFalse(r["saved"])

    def test_r5_no_plugin_no_preview(self):
        self.put("a.py", "x\n")
        self.assertEqual(self.get("a.py"), (200, {"ok": False, "msg": "This file has no preview."}))

    def test_refusals(self):
        self.put("a.jsp", "x\n", listed=False)
        self.assertFalse(self.get("a.jsp")[1]["ok"])           # unlisted
        self.assertFalse(SPV.preview(self.outside, "a.jsp")[1]["ok"])
        self.assertFalse(self.get("../a.jsp")[1]["ok"])
        self.put("secret.jsp", "x\n")
        with mock.patch.object(ST, "SECRET_PATS", ("secret*",)):
            self.assertTrue(self.get("secret.jsp")[1]["locked"])
        self.put("bin.jsp", "a\x00b")
        self.assertFalse(self.get("bin.jsp")[1]["ok"])


class Includes(Base):
    def body(self, file):
        return self.get(file)[1]["html"].split("<body>", 1)[1]

    def test_r2_relative_and_parent_inside_repo(self):
        self.put("web/inc/h.jspf", "HEAD")
        self.put("web/v/a.jsp", "inc ../inc/h.jspf\n")
        r = self.get("web/v/a.jsp")[1]
        self.assertIn("HEAD", r["html"])
        self.assertEqual(r["inc"], ["web/inc/h.jspf"])

    def test_r2_web_root_slash(self):
        self.put("app/WEB-INF/parts/f.jsp", "FOOT")
        self.put("app/v/a.jsp", "inc /WEB-INF/parts/f.jsp\n")
        self.put("top.jspf", "TOP")
        self.put("b.jsp", "inc /top.jspf\n")
        self.assertIn("FOOT", self.body("app/v/a.jsp"))
        self.assertIn("TOP", self.body("b.jsp"))                # no WEB-INF above: repo root

    def test_r2_refused_targets(self):
        with open(os.path.join(self.outside, "x.jspf"), "w", encoding="utf-8") as f:
            f.write("LEAK")
        os.symlink(os.path.join(self.outside, "x.jspf"), os.path.join(self.root, "link.jspf"))
        self.keep.add("link.jspf")
        self.put("hidden.jspf", "HIDDEN", listed=False)
        self.put("a.jsp", "inc ../../x\ninc link.jspf\ninc hidden.jspf\ninc http://h/x\ninc //h/x\ninc .env\n")
        self.put(".env", "K=1")
        r = self.get("a.jsp")[1]
        b = r["html"]
        self.assertNotIn("LEAK", b)
        self.assertNotIn("HIDDEN", b)
        self.assertNotIn("K=1", b)
        self.assertEqual(r["inc"], [])
        self.assertEqual([n["label"].rsplit("(", 1)[1] for n in r["notes"] if n["k"] == "include"],
                         ["outside repo)", "outside repo)", "not found)", "outside repo)", "outside repo)", "locked)"])

    def test_r2_read_cap(self):
        ctx = SPV._Ctx(self.root, {"f%d.jspf" % i for i in range(70)}, "a.jsp")
        for i in range(70):
            self.put("f%d.jspf" % i, "x")
        got = [ctx.read("f%d.jspf" % i)[1] for i in range(70)]
        self.assertEqual(got[SPV.READS_MAX - 1], "x")
        self.assertEqual(got[SPV.READS_MAX], "too many includes")


class Store(Base):
    def setUp(self):
        super().setUp()
        self.put("a.jsp", "x\n")

    def post(self, req):
        return SPV.preview_post(req)

    def test_r3_save_reload_fill_reset(self):
        code, r = self.post({"path": self.root, "file": "a.jsp", "mock": {"user": {"name": "<b>Kim</b>"}}})
        self.assertEqual(code, 200)
        self.assertIn("&lt;b&gt;Kim&lt;/b&gt;", r["html"])
        self.assertTrue(r["saved"])
        self.assertEqual(r["mock"], {"user": {"name": "<b>Kim</b>", "role": "role"}, "show": True})   # deep-filled, saved wins
        r2 = self.get("a.jsp")[1]
        self.assertTrue(r2["saved"])
        self.assertIn("Kim", r2["html"])
        names = os.listdir(self.store)
        self.assertEqual(len(names), 1)
        self.assertRegex(names[0], r"^[0-9a-f]{24}\.json$")
        with open(os.path.join(self.store, names[0]), encoding="utf-8") as f:
            rec = json.load(f)
        self.assertEqual((rec["v"], rec["repo"], rec["file"]), (1, self.root, "a.jsp"))
        code, r3 = self.post({"path": self.root, "file": "a.jsp", "mock": None})
        self.assertEqual((code, r3["saved"], r3["mock"]), (200, False, _fake_mock("", None)))
        self.assertEqual(os.listdir(self.store), [])

    def test_r3_bad_bodies(self):
        self.assertEqual(self.post([1])[0], 400)
        self.assertEqual(self.post({"path": self.root, "file": "a.jsp", "mock": [1]})[0], 400)
        self.assertEqual(self.post({"path": self.root, "file": "a.jsp", "mock": "x"})[0], 400)
        self.assertEqual(self.post({"path": self.root, "file": "a.jsp", "mock": {"k": "x" * (SPV.MOCK_MAX + 1)}})[0], 413)
        deep = {}
        cur = deep
        for _ in range(SPV.MOCK_DEPTH + 2):
            cur["d"] = {}
            cur = cur["d"]
        self.assertEqual(self.post({"path": self.root, "file": "a.jsp", "mock": deep})[0], 413)
        self.assertFalse(os.path.exists(self.store))

    def test_r3_symlinked_store_refused(self):
        os.makedirs(os.path.dirname(self.store))
        os.symlink(self.outside, self.store)
        r = self.post({"path": self.root, "file": "a.jsp", "mock": {"a": 1}})[1]
        self.assertFalse(r["ok"])
        self.assertEqual(os.listdir(self.outside), [])

    def test_r3_symlinked_record_refused(self):
        os.makedirs(self.store)
        tgt = os.path.join(self.outside, "t.json")
        os.symlink(tgt, os.path.join(self.store, STO._key(self.root, "a.jsp") + ".json"))
        self.assertFalse(self.post({"path": self.root, "file": "a.jsp", "mock": {"a": 1}})[1]["ok"])
        self.assertFalse(os.path.exists(tgt))

    def test_r3_nothing_written_outside_store(self):
        before = sorted(os.listdir(self.tmp)), sorted(os.listdir(self.root))
        self.post({"path": self.root, "file": "a.jsp", "mock": {"a": 1}})
        self.assertEqual(sorted(os.listdir(self.root)), before[1])
        self.assertEqual(sorted(os.listdir(self.tmp)), sorted(before[0] + ["data"]))
        self.assertEqual(os.listdir(os.path.dirname(self.store)), ["tplmock"])
        if os.name != "nt":                                          # Windows has no POSIX mode bits
            self.assertEqual(oct(os.stat(self.store).st_mode & 0o777), oct(0o700 & ~self._umask()))

    @staticmethod
    def _umask():
        u = os.umask(0)
        os.umask(u)
        return u


PNG = (b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00\x1f\x15\xc4\x89"
       b"\x00\x00\x00\rIDATx\x9cc\xf8\x0f\x00\x00\x01\x01\x00\x05\x18\xd8N\x00\x00\x00\x00IEND\xaeB`\x82")
RAW = {"render": lambda src, data, ctx: {"body": src, "notes": [], "inc": [], "cut": False},
       "mock": lambda src, ctx: {}, "label": "RAW"}


class Assets(Base):
    """Repo stylesheets and images inlined before tpl_html.page (R1/R4)."""

    def setUp(self):
        super().setUp()
        self.p.append(mock.patch.object(SPV, "_spec_for", lambda rel: RAW))
        self.p[-1].start()
        self.put("web/WEB-INF/web.xml", "<web-app/>")
        self.put("web/css/app.css", '@import "base.css";\n.icon { background: url(img/ico.png) }\n</style><b>')
        self.put("web/css/base.css", "body { color: #123456 }")
        fp = os.path.join(self.root, "web", "css", "img", "ico.png")
        os.makedirs(os.path.dirname(fp))
        with open(fp, "wb") as f:
            f.write(PNG)
        self.keep.add("web/css/img/ico.png")

    def notes(self, r, k):
        return [n["label"] for n in r["notes"] if n["k"] == k]

    def test_r1_css_import_and_image_inlined(self):
        self.put("web/v/a.jsp", '<link href="/css/app.css" rel="stylesheet" /><img src="/css/img/ico.png" class="i">'
                                '<script src="/js/app.js"></script><p>x</p>')
        r = self.get("web/v/a.jsp")[1]
        h = r["html"].split("<body>", 1)[1]
        self.assertNotIn("<link", h)
        self.assertIn("color: #123456", h)                                   # @import followed
        self.assertIn('url("data:image/png;base64,', h)
        self.assertIn('<img src="data:image/png;base64,', h)                 # data: src survives inert()
        self.assertNotIn("</style><b>", h)                                   # `</style` stripped from the sheet
        self.assertNotIn("app.js", h)                                         # JS never inlined
        self.assertEqual(self.notes(r, "assets"), ["css 2 inlined · img 1 inlined"])   # same image twice = one read
        self.assertEqual(self.notes(r, "dropped"), ["script 1"])
        self.assertIn("img-src data:;", SPV.tpl_html.PREVIEW_CSP)

    def test_r4_outside_external_and_secret_not_inlined(self):
        with open(os.path.join(self.outside, "x.png"), "wb") as f:
            f.write(PNG)
        self.put("web/my-secret.css", "LEAK { }")
        self.put("web/a.jsp", '<img src="../../outside/x.png"><img src="http://h/x.png"><img src="//h/y.png">'
                              '<link rel="stylesheet" href="/my-secret.css"><link rel="stylesheet" href="/nope.css">')
        r = self.get("web/a.jsp")[1]
        h = r["html"].split("<body>", 1)[1]
        self.assertNotIn("base64", h)
        self.assertNotIn("LEAK", h)
        self.assertIn('data-tpl-src="http://h/x.png"', h)
        self.assertEqual(self.notes(r, "assets"), ["css 1 locked · 1 not found · img 2 external · 1 outside repo"])

    def test_r4_mock_context_path_stripped_by_whole_segment(self):
        spec = dict(RAW, mock=lambda src, ctx: {"pageContext": {"request": {"contextPath": "/app"}}})
        self.put("web/a.jsp", '<link rel="stylesheet" href="/app/css/base.css"><link rel="stylesheet" '
                              'href="/apple/css/base.css"><img src="/app/css/img/ico.png">')
        with mock.patch.object(SPV, "_spec_for", lambda rel: spec):
            r = self.get("web/a.jsp")[1]
        self.assertEqual(self.notes(r, "assets"), ["css 1 inlined · 1 not found · img 1 inlined"])
        il = SPV._Inline(None, "/app/")
        self.assertEqual([il._local("css", u) for u in ("/apple/x.css", "/app/x.css", "/app", "/app?v=1")],
                         ["/apple/x.css", "/x.css", "/app", "?v=1"])                  # whole segment only
        self.assertEqual(SPV._Inline(None, "/")._local("css", "/x.css"), "/x.css")   # "/" strips nothing
        self.assertEqual(SPV._cpath({"pageContext": {"request": {"contextPath": 3}}}), "")

    def test_r4_repeated_image_charged_per_copy(self):
        uri_len = len("data:image/png;base64,") + 4 * ((len(PNG) + 2) // 3)
        self.put("web/a.jsp", '<img src="/css/img/ico.png">' * 5)
        reads = []
        real = SPV._bytes
        with mock.patch.object(SPV, "INLINE_BUDGET", uri_len * 3), \
                mock.patch.object(SPV, "_bytes", lambda *a: reads.append(a[2]) or real(*a)):
            r = self.get("web/a.jsp")[1]
        self.assertEqual(r["html"].count('<img src="data:image/png'), 3)            # budget stops copies 4 and 5
        self.assertEqual(r["html"].count('data-tpl-src="/css/img/ico.png"'), 2)
        self.assertEqual(self.notes(r, "assets"), ["img 1 inlined · 2 over the inline cap"])
        self.assertEqual(reads.count("web/css/img/ico.png"), 1)                     # file read once

    def test_r4_inline_caps_noted(self):
        self.put("web/a.jsp", '<img src="/css/img/ico.png"><link rel="stylesheet" href="/css/base.css">')
        with mock.patch.object(SPV, "INLINE_FILES_MAX", 1):
            r = self.get("web/a.jsp")[1]
        self.assertEqual(self.notes(r, "assets"), ["css 1 over the inline cap · img 1 inlined"])
        with mock.patch.object(SPV, "ASSET_MAX", 10):
            r = self.get("web/a.jsp")[1]
        self.assertEqual(self.notes(r, "assets"), ["css 1 inlined · img 1 too large"])
        with mock.patch.object(SPV, "INLINE_BUDGET", 30):
            r = self.get("web/a.jsp")[1]
        self.assertIn("over the inline cap", self.notes(r, "assets")[0])


class Routes(unittest.TestCase):
    def test_r1_routes_registered(self):
        self.assertIs(RG._GetRoutes._GET_ROUTES["/api/structure/preview"], RS._StructRoutes._g_structure_preview)
        self.assertIn("/api/structure/preview", RP._PostRoutes._POST_ROUTES)

    def test_r3_post_needs_viewer_origin(self):
        fn = RP._PostRoutes._POST_ROUTES["/api/structure/preview"]
        self.assertIsNot(fn, RP._PostRoutes._p_struct_preview)
        seen = []

        class H:                                                # no headers/rfile: reaching the body would raise
            def _refuse_origin(self):
                seen.append(1)
                return True
        self.assertIsNone(fn(H(), None))
        self.assertEqual(seen, [1])


if __name__ == "__main__":
    unittest.main()
