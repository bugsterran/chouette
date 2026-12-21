"""Source view hover blame client (web/js/81l-structure-blame.js): committed line tip (R1), uncommitted sessions (R2),
quiet/unavailable/stale replies and late replies (R3), edit mode and the per-sha cache key (R4), ko entries.
One node run over stubs — no server, no fetch, no clock."""
import json
import os
import re
import shutil
import subprocess
import unittest

from tests._load import ROOT, js_fn
from tests._node import node_e

BL_JS = os.path.join(ROOT, "web", "js", "81l-structure-blame.js")
FNS = ("strBlKey", "strBlAdapt", "strBlAt", "strBlTipHtml", "strBlPut", "strBlGet", "strBlTarget", "strBlPlace", "fhWho", "fhEditRow")


def _consts():
    with open(BL_JS, encoding="utf-8") as fh:
        return "\n".join(l for l in fh.read().splitlines() if re.match(r"const (STR_BL_|strBl)", l))


HARNESS = r"""
const esc = s => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
const T = s => s, agoAt = t => 'ago:' + t, hhmm = t => 'hm:' + t;
let NOW = 1000000;
const Date = { now: () => NOW };
const strTreeFc = {};
let strTplv = 'src';
const strIsTpl = f => /\.(jsp|jspf|html?)$/i.test(String(f || ''));
const GJ = [];
const getJSON = url => new Promise((res, rej) => GJ.push({url, res, rej}));
const SHA = 'a'.repeat(64), SHB = 'b'.repeat(64);
const H1 = '1111111aaaaa', H2 = '2222222bbbbb';
const OK = {ok: true, path: '/r', file: 'a.py', sha: SHA, n: 6,
  commits: {[H1]: {a: '<script>x</script>', t: 500, s: 'fix <b>it</b>'}, [H2]: {a: 'bo', t: 400, s: 'init'}},
  ranges: [[4, 3, ''], [1, 2, H2], [3, 1, H1]], wt: {since: 500, partial: false, sessions: []}};
const tick = () => new Promise(r => setTimeout(r, 0));
"""


def run(body):
    src = HARNESS + _consts() + "\n" + "\n".join(js_fn(n) for n in FNS) + "\nconst R = {};\n(async () => {\n" + body \
        + "\n})().then(() => process.stdout.write(JSON.stringify(R)));"
    r = subprocess.run(node_e(src), capture_output=True, text=True, timeout=20, encoding="utf-8")
    if r.returncode != 0:
        raise AssertionError(r.stderr)
    return json.loads(r.stdout)


@unittest.skipUnless(shutil.which("node"), "node not installed")
class StructureBlameJs(unittest.TestCase):
    def test_r1_range_lookup_and_escape(self):
        R = run("const g = strBlAdapt(OK, SHA); R.at = [1, 2, 3, 4, 6, 7, 0].map(l => { const r = strBlAt(g, l); return r ? r.h : null; });"
                "R.tip = strBlTipHtml(g, 3); R.tip2 = strBlTipHtml(g, 1); R.out = strBlTipHtml(g, 9);")
        self.assertEqual(R["at"], ["2222222bbbbb", "2222222bbbbb", "1111111aaaaa", "", "", None, None])
        self.assertIn("⎇ 1111111<", R["tip"])
        self.assertIn("&lt;script&gt;x&lt;/script&gt;", R["tip"])
        self.assertIn("fix &lt;b&gt;it&lt;/b&gt;", R["tip"])
        self.assertNotIn("<script>", R["tip"])
        self.assertIn("ago:500", R["tip"])
        self.assertIn("init", R["tip2"])
        self.assertEqual(R["out"], "")

    def test_r2_uncommitted_sessions(self):
        R = run("let g = strBlAdapt(OK, SHA); R.none = strBlTipHtml(g, 5);"
                "const o = JSON.parse(JSON.stringify(OK)); o.wt = {since: 500, partial: true, sessions: ["
                " {sid8: 'aaaaaaaa', aid: 'main', agent: '', desc: '', model: 'm-1', t: 600},"
                " {sid8: 'bbbbbbbb', aid: 'a1', agent: 'impl', desc: '<i>slice</i>', model: '', t: 550}]};"
                "g = strBlAdapt(o, SHA); R.rows = strBlTipHtml(g, 4);"
                "const u = JSON.parse(JSON.stringify(OK)); u.wt = {since: null, partial: false, sessions: []};"
                "R.unknown = strBlTipHtml(strBlAdapt(u, SHA), 4);"
                "const e = {sid8: 'bbbbbbbb', aid: 'a1', agent: 'impl', desc: '<i>slice</i>', model: ''};"
                "R.who = [fhWho(e), fhWho({aid: 'main'}), fhWho({main: true}), fhWho({aid: 'a2', agent: 'ag'})];"
                "R.row = fhEditRow(e, 0);")
        self.assertIn("Uncommitted", R["none"])
        self.assertIn("No recorded session", R["none"])
        self.assertNotIn("File history still loading", R["none"])
        self.assertIn("main", R["rows"])
        self.assertIn("aaaaaaaa · m-1 · ago:600", R["rows"])
        self.assertIn("&lt;i&gt;slice&lt;/i&gt;", R["rows"])
        self.assertNotIn("<i>", R["rows"])
        self.assertIn("File history still loading", R["rows"])
        self.assertNotIn("No recorded session", R["rows"])
        self.assertNotIn("No recorded session", R["unknown"])     # unknown commit time is not «zero sessions»
        self.assertEqual(R["who"], ["<i>slice</i>", "main", "main", "ag"])
        self.assertIn(">&lt;i&gt;slice&lt;/i&gt;</span>", R["row"])    # 40e shows the same label

    def test_r3_quiet_unavailable_stale(self):
        R = run("R.bare = strBlTipHtml(strBlAdapt({ok: true}, SHA), 1);"
                "R.nogit = strBlTipHtml(strBlAdapt({ok: false, why: 'nogit'}, SHA), 1);"
                "R.demo = strBlTipHtml(strBlAdapt({ok: false, why: 'demo'}, SHA), 1);"
                "R.timeout = strBlTipHtml(strBlAdapt({ok: false, why: 'timeout'}, SHA), 1);"
                "R.odd = strBlTipHtml(strBlAdapt({ok: false, why: 'new-reason'}, SHA), 1);"
                "R.nul = strBlTipHtml(strBlAdapt(null, SHA), 1);"
                "R.stale = strBlTipHtml(strBlAdapt(OK, SHB), 1);"
                "R.load = strBlTipHtml(null, 1);")
        self.assertEqual(R["bare"], "")
        self.assertEqual(R["nogit"], "")
        self.assertEqual(R["demo"], "")
        self.assertIn("Blame unavailable", R["timeout"])
        self.assertIn("Blame unavailable", R["odd"])
        self.assertIn("Blame unavailable", R["nul"])
        self.assertIn("file changed since it was opened", R["stale"])
        self.assertIn("Loading blame", R["load"])

    def test_r3_one_request_per_key_and_late_reply(self):
        R = run("let hits = 0; R.a = strBlGet('/r', 'a.py', SHA, () => { hits++; }); R.b = strBlGet('/r', 'a.py', SHA, () => { hits += 10; });"
                "R.n1 = GJ.length; R.url = GJ[0].url;"
                # the file was re-read (new sha) before the old reply landed: the old reply fills its own key only
                "R.c = strBlGet('/r', 'a.py', SHB, null); R.n2 = GJ.length;"
                "GJ[0].res(OK); await tick();"
                "R.hits = hits; R.oldKey = !!strBlC[strBlKey('/r', 'a.py', SHA)]; R.newKey = strBlGet('/r', 'a.py', SHB, null); R.n3 = GJ.length;"
                "R.cached = strBlGet('/r', 'a.py', SHA, null).ok; R.n4 = GJ.length;"
                "GJ[1].rej(new Error('net')); await tick(); R.fail = strBlTipHtml(strBlGet('/r', 'a.py', SHB, null), 1); R.n5 = GJ.length;"
                "NOW += 31000; R.retry = strBlGet('/r', 'a.py', SHB, null); R.n6 = GJ.length;")
        self.assertIsNone(R["a"])
        self.assertIsNone(R["b"])
        self.assertEqual(R["n1"], 1)                                   # one in-flight request per key
        self.assertEqual(R["url"], "/api/structure/blame?path=%2Fr&file=a.py")
        self.assertEqual(R["n2"], 2)                                   # new sha = new key = new request
        self.assertEqual(R["hits"], 10)                                # only the newest waiting hover is called back
        self.assertTrue(R["oldKey"])
        self.assertIsNone(R["newKey"])                                 # the old reply never answers for the new sha
        self.assertEqual(R["n3"], 2)
        self.assertTrue(R["cached"])
        self.assertEqual(R["n4"], 2)                                   # loaded once per file version
        self.assertIn("Blame unavailable", R["fail"])
        self.assertEqual(R["n5"], 2)
        self.assertIsNone(R["retry"])
        self.assertEqual(R["n6"], 3)                                   # an unavailable reply is retried later

    def test_r1_ok_reply_ages_out(self):
        # [R1] a commit that keeps the bytes keeps the key: an ok reply older than the limit is asked again
        R = run("strBlGet('/r', 'a.py', SHA, null); GJ[0].res(OK); await tick();"
                "NOW += 29000; R.within = strBlGet('/r', 'a.py', SHA, null).ok; R.n1 = GJ.length;"
                "NOW += 2000; const g = strBlGet('/r', 'a.py', SHA, null); R.shown = !!(g && g.ok); R.n2 = GJ.length;"
                "GJ[1].rej(new Error('net')); await tick(); R.kept = strBlGet('/r', 'a.py', SHA, null).ok; R.n3 = GJ.length;"
                "NOW += 31000; strBlGet('/r', 'a.py', SHA, null);"
                "const c = JSON.parse(JSON.stringify(OK)); c.ranges = [[1, 6, H1]]; GJ[2].res(c); await tick();"
                "R.after = strBlTipHtml(strBlGet('/r', 'a.py', SHA, null), 5);")
        self.assertTrue(R["within"])
        self.assertEqual(R["n1"], 1)                                   # within the limit: no fetch
        self.assertTrue(R["shown"])                                    # the old reply stays visible while it is re-asked
        self.assertEqual(R["n2"], 2)
        self.assertTrue(R["kept"])                                     # a failed refresh keeps the old ok reply
        self.assertEqual(R["n3"], 2)
        self.assertIn("⎇ 1111111", R["after"])                          # the committed line no longer shows «Uncommitted»
        self.assertNotIn("Uncommitted", R["after"])

    def test_r2_r3_partial_is_asked_again(self):
        R = run("const o = JSON.parse(JSON.stringify(OK)); o.wt.partial = true;"
                "strBlGet('/r', 'a.py', SHA, null); GJ[0].res(o); await tick();"
                "R.same = !!strBlGet('/r', 'a.py', SHA, null); R.n1 = GJ.length;"          # just arrived: no loop from the callback
                "NOW += 6000; const g = strBlGet('/r', 'a.py', SHA, null); R.shown = !!(g && g.ok); R.n2 = GJ.length;"
                "GJ[1].rej(new Error('net')); await tick(); R.kept = strBlGet('/r', 'a.py', SHA, null).ok;"
                "NOW += 6000; strBlGet('/r', 'a.py', SHA, null); GJ[2].res(OK); await tick();"
                "R.full = strBlGet('/r', 'a.py', SHA, null).wt.partial; R.n3 = GJ.length;"
                "R.beyond = strBlTipHtml(strBlAdapt(OK, SHA), 7);")
        self.assertTrue(R["same"])
        self.assertEqual(R["n1"], 1)
        self.assertTrue(R["shown"])                                    # the partial reply stays visible while it is re-asked
        self.assertEqual(R["n2"], 2)
        self.assertTrue(R["kept"])                                     # a failed refresh does not turn it into «unavailable»
        self.assertFalse(R["full"])
        self.assertEqual(R["n3"], 3)
        self.assertEqual(R["beyond"], "")                              # a line past git's count (trailing newline) has no tip

    def test_r3_cache_keeps_newest(self):
        R = run("for(let i = 0; i < 10; i++) strBlPut('k' + i, {ok: true});"
                "R.keys = Object.keys(strBlC);")
        self.assertEqual(R["keys"], ["k%d" % i for i in range(2, 10)])

    def test_r4_edit_mode_and_sha_key(self):
        R = run("strTreeFc['/r\\na.py'] = {ok: true, sha: SHA};"
                "const q = {p: '/r', file: 'a.py'};"
                "R.view = strBlTarget({tree: q});"
                "q.edit = {id: 1}; R.edit = strBlTarget({tree: q}); q.edit = null;"
                "strTreeFc['/r\\na.py'] = {ok: true, sha: ''}; R.nosha = strBlTarget({tree: q});"
                "strTreeFc['/r\\na.py'] = {ok: true, sha: SHB}; R.saved = strBlTarget({tree: q});"
                "strTreeFc['/r\\nv.jsp'] = {ok: true, sha: SHA}; strTplv = 'prev'; R.tpl = strBlTarget({tree: {p: '/r', file: 'v.jsp'}});"
                "R.other = strBlTarget({rel: {}});"
                "R.k = [strBlKey('/r', 'a.py', SHA) !== strBlKey('/r', 'a.py', SHB)];"
                "R.place = [strBlPlace(100, {top: 50, bottom: 70}, 300, 80, 900, 800), strBlPlace(800, {top: 700, bottom: 720}, 300, 80, 900, 800)];")
        self.assertEqual(R["view"], {"p": "/r", "file": "a.py", "sha": "a" * 64})
        self.assertIsNone(R["edit"])                                   # no tip, no fetch while editing
        self.assertIsNone(R["nosha"])
        self.assertEqual(R["saved"]["sha"], "b" * 64)                  # after «Save» the refetched file has a new key
        self.assertIsNone(R["tpl"])
        self.assertIsNone(R["other"])
        self.assertEqual(R["k"], [True])
        self.assertEqual(R["place"], [{"left": 112, "top": 74}, {"left": 596, "top": 616}])   # inside the window, flipped above

    def test_r1_r2_t_literals_have_ko(self):
        with open(BL_JS, encoding="utf-8") as fh:
            src = fh.read()
        lits = sorted(set(re.findall(r"\bT\('((?:[^'\\]|\\.)*)'\)", src)))
        self.assertGreaterEqual(len(lits), 6)
        js = ("import('node:url').then(u => import(u.pathToFileURL(%s).href)).then(m => { const ko = m.loadI18n().I18N.ko;"
              " process.stdout.write(JSON.stringify(%s.filter(k => !Object.prototype.hasOwnProperty.call(ko, k)))); })"
              % (json.dumps(os.path.join(ROOT, "scripts", "i18n_flip.mjs")), json.dumps(lits)))
        r = subprocess.run(node_e(js), capture_output=True, text=True, timeout=30, encoding="utf-8")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(json.loads(r.stdout), [])


if __name__ == "__main__":
    unittest.main()
