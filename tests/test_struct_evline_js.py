"""Evidence code popup opened from an older map (web/js/81-structure-panel.js strPopOpenRel · strEvOf · strEvNote · strRelPopPaint):
the notice and header per server verdict, «Whole file», and one request per click with the reply kept on that click."""
import json
import re
import shutil
import subprocess
import unittest

from tests._i18n_js import i18n_switch
from tests._load import js_all, js_fn
from tests._node import node_e

FNS = ("strPopDoc", "strPopPaint", "strPopKey", "strWinName", "strPopPaint1", "strPopShow", "strPopOpenRel", "strEvOf", "strEvNote",
       "strRelPopPaint", "strRelLang", "strPairLang", "strCodeTable")
PRE = r"""
let LANG = 'en';
const esc = s => String(s).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'})[c]), NL = '\n', hl = t => esc(t);
const softErr = (t, e) => { throw e; }, strSplitHook = () => {}, strTreeBrSync = () => {}, popFeat = () => '', strWinTheme = () => {}, srcEdEsc = () => false;
const strWins = {}, gets = [], trees = [], opened = []; let strPop = null, strWin = null, block = false;
const getJSON = url => new Promise((res, rej) => gets.push({url, res, rej}));
const strTreeFc = {}, strPopClose = () => {};
const strPopOpenTree = (...a) => trees.push(a);
function mkDoc(){ const els = {}; ['sptl', 'spsub', 'spbtn', 'spbody', 'spx'].forEach(k => { els[k] = { textContent: '', html: '', full: null,
    get innerHTML(){ return this.html; }, set innerHTML(v){ this.html = v; this.full = v.indexOf('data-spt=full') >= 0 ? {} : null; }, querySelector(){ return this.full; } }; });
  return { title: '', els, body: { classList: { add(){} } }, getElementById: id => els[id] || null }; }
const document = mkDoc();
const strPopWrite = () => {};
const window = { open: (u, nm) => { if(block) return null; const w = { nm, closed: false, document: mkDoc(), addEventListener(){}, focus(){} }; opened.push(w); return w; } };
const tick = () => new Promise(r => setTimeout(r, 1));
const C = '0123456789abcdef0123456789abcdef01234567';
const view = w => { const e = (w ? w.document : document).els; return { ttl: e.sptl.textContent, sub: e.spsub.textContent, btn: e.spbtn.html, body: e.spbody.html, full: e.spbtn.full }; };
const rep = (st, line, code) => ({ ok: true, line, n: 1, total: 9, truncated: false, code: code || 'x = 1', ev: { st, from: 124, c: C.slice(0, 7) } });
"""


# the real «Whole file» path of 81b: only the painting is a stub (marked line, or the text of an open edit)
TREE_FNS = ("strPopOpenTree", "strTreeIsDir", "strTreeFile", "strTreeAdapt", "strTreeRedraw")
TREE = r"""
const strTreeFcLoad = {}, strTreeLs = {}, STR_TREE_FC_KEEP = 8, strTreeRevealFile = () => {}, strShort = p => p;
const strTreePaint = (t, s, b, body) => { const q = strPop.tree, g = q.edit ? null : strTreeFile(q.p, q.file, q.line);
  body.innerHTML = q.edit ? 'edit:' + q.edit.text : g ? (g.ok ? q.line + ':' + g.text.split('\n')[q.line - 1] : g.msg) : 'wait'; };
"""


def run(body, tree=False):
    lang = re.search(r"^const STR_TEXT_LANG = .*$", js_all(), re.M).group(0)
    pre = PRE.replace("const strPopOpenTree = (...a) => trees.push(a);\n", TREE) if tree else PRE
    src = (pre + i18n_switch(("T", "TV")) + lang + "\n" + "\n".join(js_fn(f) for f in FNS + (TREE_FNS if tree else ())) + "\n(async () => { const R = {};\n" + body
           + "\nprocess.stdout.write(JSON.stringify(R)); })().catch(e => { console.error(e); process.exit(1); });")
    r = subprocess.run(node_e(src), capture_output=True, text=True, timeout=30, encoding="utf-8")
    if r.returncode != 0:
        raise AssertionError(r.stderr)
    return json.loads(r.stdout)


# one click per verdict, both languages; `noev` = a reply without ev, `odd` = a word this page does not know
STATES = r"""
for(const l of ['en', 'ko']){ LANG = l; R[l] = {};
  const S = { same: rep('same', 124), moved: rep('moved', 151), changed: rep('changed', 124), gone: rep('gone', 124), unsure: rep('unsure', 124), noev: rep('same', 124), odd: rep('maybe', 124) };
  delete S.noev.ev;
  let k = 0;
  for(const st in S){ k++;
    strPopOpenRel('/r', 'a<i>/' + l + k + '.py', 124, 80, 'sym<b>', '', C); const w = opened[opened.length - 1];
    const wait = view(w); gets[gets.length - 1].res(S[st]); await tick();
    const v = view(w); if(v.full && v.full.onclick) v.full.onclick();
    R[l][st] = { wait, v, tree: v.full ? trees[trees.length - 1] : null }; } }
LANG = 'en';
"""


@unittest.skipUnless(shutil.which("node"), "node not installed")
class EvLine(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.R = run(STATES)

    def test_texts(self):
        unsure = {"en": "Not checked against later changes: recorded line 124 of the current file.",
                  "ko": "이후 변경과 대조하지 못했습니다. 현재 파일에서 기록된 124번 줄을 보여 줍니다."}
        note = {"en": {"moved": ("strpnl", "Line moved since 0123456: 124 → 151"),
                       "changed": ("strpnw", "This line was changed or removed after 0123456. Below is the code as of 0123456, not the current file."),
                       "gone": ("strpnw", "This file was removed or renamed after 0123456. Below is the code as of 0123456, not the current file.")},
                "ko": {"moved": ("strpnl", "0123456 이후 줄이 옮겨짐: 124 → 151"),
                       "changed": ("strpnw", "0123456 이후 이 줄이 바뀌었거나 삭제되었습니다. 아래는 현재 파일이 아니라 0123456 시점의 코드입니다."),
                       "gone": ("strpnw", "0123456 이후 이 파일이 삭제되었거나 이름이 바뀌었습니다. 아래는 현재 파일이 아니라 0123456 시점의 코드입니다.")}}
        cur, past = {"en": "current files", "ko": "현재 파일 기준"}, {"en": "as of 0123456", "ko": "0123456 시점"}
        for lang in ("en", "ko"):
            for st, x in self.R[lang].items():
                v = x["v"]
                cls, msg = note[lang].get(st, ("strpnw", unsure[lang]))
                if st == "same":
                    self.assertTrue(v["body"].startswith("<table"), v["body"])
                else:
                    self.assertTrue(v["body"].startswith("<div class=%s role=status>%s</div><table" % (cls, msg)), (lang, st, v["body"]))
                old = st in ("changed", "gone")
                line = 151 if st == "moved" else 124
                self.assertIn(" : %d · " % line, v["sub"])
                self.assertTrue(v["sub"].endswith(" · " + (past if old else cur)[lang]), (st, v["sub"]))
                self.assertNotIn((cur if old else past)[lang], v["sub"])
                self.assertIn("<td class=xn>%d</td>" % line, v["body"])
                self.assertNotIn(cur[lang], x["wait"]["sub"])           # nothing is claimed before the reply

    def test_markup_is_escaped(self):
        r = run(r"""
strPopOpenRel('/r', '<img src=x>.py', 1, 80, '', '', C);
gets[0].res({ ok: true, line: 1, n: 1, code: '<u>$&</u>', ev: { st: 'changed', from: '<s>', c: '<b>$&' } }); await tick(); R.a = view(opened[0]);
strPopOpenRel('/r', 'b.py', 1, 80, '', '', C);
gets[1].res({ ok: false, msg: '<q>no' }); await tick(); R.b = view(opened[1]); R.b.full.onclick(); R.tree = trees;
strPopOpenRel('/r', 'c.py', 7, 80, '', '', ''); gets[2].rej(new Error('down')); await tick(); R.c = view(opened[2]); R.url = gets[2].url;
""")
        self.assertNotRegex(r["a"]["body"], r"<(u|s|b|img)[ >]")
        self.assertIn("&lt;b&gt;$&amp;", r["a"]["body"])              # no replacement pattern is expanded
        self.assertEqual(r["a"]["ttl"], "<img src=x>.py")            # textContent
        self.assertIn("&lt;q&gt;no", r["b"]["body"])
        self.assertEqual(r["tree"], [["/r", "b.py", 1]])
        self.assertIn("Could not fetch — check the server", r["c"]["body"])
        self.assertTrue(r["url"].endswith("&line=7&lines=80&base=none"), r["url"])

    def test_whole_file_button(self):
        for lang in ("en", "ko"):
            for st, x in self.R[lang].items():
                self.assertIn("data-spt=full disabled", x["wait"]["btn"])
                if st == "gone":
                    self.assertNotIn("data-spt=full", x["v"]["btn"])
                    continue
                self.assertNotIn("disabled", x["v"]["btn"])
                self.assertEqual(x["tree"][2], {"moved": 151, "changed": 1}.get(st, 124), st)
                self.assertNotRegex(x["v"]["btn"] + x["v"]["body"], r"(?i)edit")

    def test_reopen_refetches(self):
        r = run(r"""
const go = b => strPopOpenRel('/r', 'a.py', 124, 80, 's', '', b || C), D = 'f' + C.slice(1);
go(); go(D); R.n = [gets.length, opened.length]; R.urls = gets.map(g => g.url.split('&base=')[1]);
gets[1].res(rep('moved', 151, 'second')); await tick(); const a = view(opened[0]);
gets[0].res(rep('same', 124, 'first')); await tick(); const b = view(opened[0]);
R.b = b.body; R.same = a.body === b.body && a.sub === b.sub;
go(); R.again = view(opened[0]).body; gets[2].res(rep('same', 124, 'third')); await tick(); R.third = view(opened[0]).body;
go(); strPopOpenRel('/r', 'b.py', 5, 80, 't', '', C); gets[4].res(rep('moved', 9, 'bcode')); await tick();
gets[3].res(rep('same', 124, 'acode')); await tick(); R.two = [view(opened[0]).body, view(opened[1]).body]; R.wins = opened.length;
for(let i = 0; i < 3; i++) strPopPaint(); R.polls = gets.length;
""")
        self.assertEqual((r["n"], r["urls"]), ([2, 1], ["0123456789abcdef0123456789abcdef01234567", "f123456789abcdef0123456789abcdef01234567"]))
        self.assertIn("second", r["b"])
        self.assertTrue(r["same"])                                     # the late first reply changes nothing
        self.assertIn("Reading the code…", r["again"])
        self.assertIn("third", r["third"])
        self.assertIn("acode", r["two"][0])
        self.assertIn("bcode", r["two"][1])
        self.assertEqual((r["wins"], r["polls"]), (2, 5))             # a repaint asks nothing

    def test_whole_file_reads_the_file_again(self):
        r = run(r"""
const file = (t, sha) => ({ ok: true, path: '/r', file: 'a.py', code: t, sha, edit: { ok: true } }), K = '/r\na.py';
strPopOpenTree('/r', 'a.py', 5); gets[0].res(file('u\n\nv\n\nw', 's1')); await tick(); R.first = view(opened[0]).body;
strPopOpenRel('/r', 'a.py', 3, 80, 's', '', C); gets[1].res(rep('moved', 5, 'v')); await tick();      // two lines were added above
view(opened[1]).full.onclick(); R.wait = view(opened[0]).body; R.url = gets[2] && gets[2].url;
gets[2].res(file('n\nn\nu\n\nv\n\nw', 's2')); await tick(); R.now = view(opened[0]).body;
const E = { p: '/r', file: 'a.py', base: 's2', text: 'typed' }; opened[0]._sp.tree.edit = E;            // an unsaved edit stays as it is
view(opened[1]).full.onclick(); await tick(); R.edit = view(opened[0]).body; R.kept = opened[0]._sp.tree.edit === E && E.base === 's2' && E.text === 'typed';
""", tree=True)
        self.assertEqual(r["first"], "5:w")
        self.assertEqual(r["wait"], "wait")                             # not the cached text, where line 5 is another line
        self.assertIn("/api/structure/file?path=%2Fr&file=a.py&line=5", r["url"])
        self.assertEqual(r["now"], "5:v")
        self.assertEqual((r["edit"], r["kept"]), ("edit:typed", True))

    def test_security_click_asks_for_no_old_code(self):
        r = run(r"""
strPopOpenRel('/r', 'a.py', 1, 80, '', '', C, 1); strPopOpenRel('/r', 'b.py', 1, 80, '', '', C); R.u = gets.map(g => g.url.split('&base=')[1]);
""")
        self.assertEqual(r["u"], ["0123456789abcdef0123456789abcdef01234567&noold=1", "0123456789abcdef0123456789abcdef01234567"])

    def test_overlay_when_popups_are_blocked(self):
        r = run(r"""
block = true; strPopOpenRel('/r', 'a.py', 1, 80, 's', '', C); strPopOpenRel('/r', 'b.py', 2, 80, 't', '', C);
gets[1].res(rep('moved', 9, 'bcode')); await tick(); gets[0].res(rep('same', 1, 'acode')); await tick(); R.v = view(null);
""")
        self.assertIn("bcode", r["v"]["body"])                         # the older click's reply does not land in the newer popup
        self.assertNotIn("acode", r["v"]["body"])


if __name__ == "__main__":
    unittest.main()
