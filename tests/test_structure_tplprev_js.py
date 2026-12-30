"""Template preview UI (web/js/81j-structure-tplprev.js): the frame is sandbox="" with no allow-* token and no srcdoc
in markup (R1/R4), .jsp/.jspf/.html detection, Source|Preview buttons, reply adapter, every T() literal has a ko entry.
One node run; no server, no fetch."""
import json
import os
import re
import shutil
import subprocess
import unittest

from tests._i18n_js import i18n_prelude
from tests._load import ROOT, js_fn
from tests._node import node_e

FNS = ("strTplExt", "strIsTpl", "strTreeAdapt", "strTplBtns", "strTplAdapt", "strTplKey", "strTplK2", "strTplNotes", "strTplBody")
SRC = os.path.join(ROOT, "web", "js", "81j-structure-tplprev.js")


def run(body):
    src = ("const esc = s => String(s).replace(/[&<>\"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','\"':'&quot;',\"'\":'&#39;'})[c]);\n"
           + i18n_prelude("'ko'", ("T", "TV")) + "let strTplv = 'src'; const strTplC = {}, strTplGen = {}, strTplExts = new Set();\n"
           + "\n".join(js_fn(f) for f in FNS) + "\nconst R = {};\n" + body + "\nprocess.stdout.write(JSON.stringify(R));")
    r = subprocess.run(node_e(src), capture_output=True, text=True, timeout=20, encoding="utf-8")
    if r.returncode != 0:
        raise AssertionError(r.stderr)
    return json.loads(r.stdout)


def _literals():
    with open(SRC, encoding="utf-8") as f:
        return sorted(set(re.findall(r"\bT\('((?:[^'\\]|\\.)*)'\)", f.read())))


@unittest.skipUnless(shutil.which("node"), "node not installed")
class TplPrev(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.R = run(r"""
const G = strTplAdapt({ok: true, html: '<!doctype html><script>x</script>', mock: {a: 1}, notes: [{label: '<my:w>', line: 3}], cut: 1});
R.body = strTplBody(G);
R.wait = strTplBody(null);
R.na = strTplBody(strTplAdapt({ok: true}));
R.err = strTplBody(strTplAdapt({ok: false, msg: 'This file has no preview.'}));
R.bad = strTplAdapt({ok: true, html: 'x', mock: [1]}).mock;
R.is = ['a.jsp', 'B.JSPF', 'a.jsp.bak', 'a.html', 'B.HTM', 'a.html.txt', ''].map(strIsTpl);
const pv = f => strTreeAdapt('file', {ok: true, code: 'x', file: f, prev: true});
strTreeAdapt('file', {ok: true, code: 'x', file: 'a/b.zz', prev: false});
R.p0 = ['a/b.zz', 'c.blade.php'].map(strIsTpl); pv('a/b.ZZ'); pv('v/c.blade.php');
R.p1 = ['x/y.zz', 'Y.Zz', 'd.blade.php', 'd.php', 'zz', 'a.zz/b', 'a.jsp', ''].map(strIsTpl);
R.html = strTplBody(strTplAdapt({ok: true, html: '<b>x</b>', mock: {}}));
R.saved0 = strTplBody(strTplAdapt({ok: true, html: 'x', mock: {}, saved: true}));
R.btnSrc = strTplBtns(); strTplv = 'prev'; R.btnPrev = strTplBtns();
const q = {p: '/r', file: 'a.jsp'};
R.k0 = strTplK2(q); strTplC[strTplKey('/r', 'a.jsp')] = G; R.k1 = strTplK2(q);
strTplC[strTplKey('/r', 'a.jsp')] = strTplAdapt({ok: true, html: 'y', mock: {b: 2}}); R.k1b = strTplK2(q);
strTplv = 'src'; R.ks = strTplK2(q);
R.lits = %s.map(s => [s, T(s)]);
""" % json.dumps(_literals()))

    def test_r1_frame_sandboxed_no_srcdoc_in_markup(self):
        b = self.R["body"]
        self.assertIn('<iframe class=srtplf sandbox="" referrerpolicy=no-referrer', b)
        self.assertNotIn("allow-", b)
        self.assertNotIn("srcdoc", b)
        self.assertNotIn("<script", b)                          # the page html never enters markup
        self.assertIn("<textarea class=srtplt", b)
        self.assertIn("&lt;my:w&gt;", b)                         # note labels escaped (tooltip)
        self.assertIn("그리지 않은 부분 1개", b)

    def test_states(self):
        self.assertIn("미리보기를 그리는 중", self.R["wait"])
        self.assertIn("여기서는 미리보기를 쓸 수 없습니다", self.R["na"])
        self.assertIn("이 파일은 미리보기가 없습니다.", self.R["err"])
        self.assertEqual(self.R["bad"], {})

    def test_detect_and_buttons(self):
        self.assertEqual(self.R["is"], [True, True, False, True, True, False, False])
        self.assertEqual(self.R["p0"], [False, False])                 # a plug-in preview: known once the file reply says so
        self.assertEqual(self.R["p1"], [True, True, True, False, False, False, True, False])
        self.assertIn('data-srb="tpl:src" class=on', self.R["btnSrc"])
        self.assertIn('data-srb="tpl:prev" class=on', self.R["btnPrev"])

    def test_r1_r4_html_frame_only(self):
        h = self.R["html"]                                       # mock {} and nothing saved: no mock pane
        self.assertIn('<div class="srtpl srtpl1"><iframe class=srtplf sandbox=""', h)
        self.assertNotIn("textarea", h)
        self.assertNotIn("srcdoc", h)
        self.assertNotIn("<b>", h)
        self.assertIn("<textarea class=srtplt", self.R["saved0"])  # a saved {} keeps the pane

    def test_k2_stable_across_mock_edits(self):
        self.assertEqual((self.R["k0"], self.R["k1"], self.R["k1b"], self.R["ks"]), ("tpl:prev0", "tpl:prev1", "tpl:prev1", "tpl:src0"))

    def test_t_literals_have_ko(self):
        lits = self.R["lits"]
        self.assertGreater(len(lits), 8)
        for src, ko in lits:
            self.assertNotEqual(src, ko, src)


if __name__ == "__main__":
    unittest.main()
