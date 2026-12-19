"""Attention «needs reply» vs FYI split (web/js/17-attention.js attnSplitN): one rule feeds the header chip (25 buildTodo,
red <b> + neutral .tdf) and the Sessions button (41 sesdrBadge, red #sesba + neutral #sesbf). Unknown (ATTN null) shows no
number. Node with stubs; no live files, clock or network."""
import json
import os
import shutil
import subprocess
import unittest

from tests._i18n_js import i18n_prelude
from tests._load import js_fn
from tests._node import node_e

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Demo-world shape: one session awaiting an answer + five FYI-only sessions.
ROWS = ([{"sid": "a", "cwd": "/w/a", "sigs": [{"k": "ask", "since": 100, "pts": 50}]}]
        + [{"sid": "f%d" % i, "cwd": "/w/f%d" % i, "sigs": [{"k": "ctx85", "since": 100, "pts": 40}]} for i in range(5)])

SPLIT_FNS = ("attnRows", "attnBadgeN", "attnSplitN", "attnRowId", "attnAckKey", "attnAckParse", "attnAckHit")


def node(src):
    r = subprocess.run(node_e(src), capture_output=True, text=True, timeout=20, encoding="utf-8")
    if r.returncode:
        raise AssertionError(r.stderr)
    return json.loads(r.stdout)


def split(rows):
    src = ("const T = s => s, attnWhy = () => '';\n"
           "const ALARM_TERM_KINDS = new Set(['ask', 'blocked']), ATTN_ACK_TOL = 2;\n"
           "const attnPolOf = k => k === 'done' ? 'list' : 'badge';\n"
           "const attnAckLoad = () => ({}), attnSnzLoad = () => ({}), attnAckSave = () => {}, attnSnzSave = () => {};\n"
           "const ATTN = " + ("null" if rows is None else json.dumps({"rows": rows})) + ";\n"
           + "\n".join(js_fn(n) for n in SPLIT_FNS) + "\n"
           "process.stdout.write(JSON.stringify({split: attnSplitN(), total: attnBadgeN()}));")
    return node(src)


TODO = ("const BAR = {html: '', querySelectorAll: () => []};\n"
        "const BAR2 = {html: '', querySelectorAll: () => [], querySelector: () => null};\n"
        "var document = {hidden: false, getElementById: id => id === 'todo' ? BAR : id === 'todo2' ? BAR2 : null};\n"
        "const esc = s => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/\"/g, '&quot;'), setHtml = (e, h) => { e.html = h; };\n"
        "const alarmBadgeN = () => 0, attnBadgeN = () => 0, sesdrBadge = () => {}, rvTick = () => {}, softErr = () => {};\n"
        "const SESS = [], DEAD_D = 7, staleThreads = () => []; let stFil = '', todoOpen = false, todoAsk = false;\n")


def chip(sp, lang="'en'"):
    src = (TODO + "const attnSplitN = () => (" + json.dumps(sp) + ");\n" + i18n_prelude(lang) + js_fn("buildTodo")
           + "\nbuildTodo(); process.stdout.write(JSON.stringify(BAR.html));")
    return node(src)


def badge(sp):
    src = ("const LANG = 'en', T = s => s, TV = o => o.msg.replace(/\\{(\\w+)\\}/g, (m, k) => String(o.vars[k]));\n"
           "const EL = {}; for(const k of ['sesbn', 'sesba', 'sesbf', 'sesb']) EL[k] = {textContent: '', title: ''};\n"
           "var document = {getElementById: id => EL[id] || null};\n"
           "let sesdrBdg = ''; const sesCount = () => ({open: 6, work: 2, need: 1, idle: 3});\n"
           "const attnSplitN = () => (" + json.dumps(sp) + ");\n" + js_fn("sesdrBadge")
           + "\nsesdrBadge(); process.stdout.write(JSON.stringify({a: EL.sesba.textContent, f: EL.sesbf.textContent,"
           " n: EL.sesbn.textContent, at: EL.sesba.title, ft: EL.sesbf.title, bt: EL.sesb.title}));")
    return node(src)


@unittest.skipUnless(shutil.which("node"), "node not installed")
class SplitRule(unittest.TestCase):
    def test_one_reply_five_fyi(self):
        r = split(ROWS)
        self.assertEqual(r["split"], {"resp": 1, "fyi": 5})
        self.assertEqual(r["total"], 6)   # attnBadgeN stays the total (tab title [N])

    def test_unknown_is_null(self):
        self.assertIsNone(split(None)["split"])

    def test_policy_free_rows_only(self):
        self.assertEqual(split(ROWS[1:])["split"], {"resp": 0, "fyi": 5})


@unittest.skipUnless(shutil.which("node"), "node not installed")
class HeaderChip(unittest.TestCase):
    def test_red_count_and_neutral_fyi(self):
        h = chip({"resp": 1, "fyi": 5})
        self.assertIn('class="td blk"', h)
        self.assertIn("<b>1</b>", h)
        self.assertIn("<span class=tdf><span class=tdfl>FYI 5</span><span class=tdfs>5</span></span>", h)
        self.assertIn('title="Attention — Needs your response 1 · FYI 5"', h)

    def test_no_reply_is_neutral(self):
        h = chip({"resp": 0, "fyi": 5})
        self.assertIn('data-go="attn"', h)
        self.assertNotIn("blk", h)
        self.assertNotIn("<b>", h)
        self.assertIn("class=tdf", h)

    def test_reply_only_has_no_fyi_tail(self):
        h = chip({"resp": 2, "fyi": 0})
        self.assertIn("<b>2</b>", h)
        self.assertNotIn("tdf", h)

    def test_unknown_or_empty_has_no_chip(self):
        self.assertNotIn('data-go="attn"', chip(None))
        self.assertNotIn('data-go="attn"', chip({"resp": 0, "fyi": 0}))

    def test_korean_fyi_word(self):
        self.assertIn("<span class=tdfl>참고 5</span>", chip({"resp": 1, "fyi": 5}, "'ko'"))


@unittest.skipUnless(shutil.which("node"), "node not installed")
class SessionsButton(unittest.TestCase):
    def test_red_and_neutral_badges(self):
        r = badge({"resp": 1, "fyi": 5})
        self.assertEqual((r["a"], r["f"], r["n"]), ("1", "5", "6"))
        self.assertEqual((r["at"], r["ft"]), ("Needs your response 1", "FYI 5"))
        self.assertIn("Attention 6", r["bt"])

    def test_unknown_shows_no_number(self):
        r = badge(None)
        self.assertEqual((r["a"], r["f"]), ("", ""))
        self.assertIn("Attention ?", r["bt"])

    def test_markup_and_css(self):
        with open(os.path.join(ROOT, "web", "index.html"), encoding="utf-8") as f:
            html = f.read()
        self.assertIn("<b class=sesba id=sesba></b><b class=sesbf id=sesbf></b>", html)
        self.assertIn("<b id=rattnn></b><i id=rattnf></i>", html)
        with open(os.path.join(ROOT, "web", "css", "92-sessions-drawer.css"), encoding="utf-8") as f:
            css = f.read()
        self.assertIn(".sesb .sesba{color:var(--stat-need,var(--nx-err))}", css)   # R4: red text only, no filled badge
        self.assertNotRegex(css, r"\.sesb \.sesb[naf]\{[^}]*(background:var|border:1px|border-radius)")


class KoEntries(unittest.TestCase):
    def test_fyi_entry(self):
        with open(os.path.join(ROOT, "web", "js", "06-i18n-zz.js"), encoding="utf-8") as f:
            src = f.read()
        self.assertIn("'FYI {n}': '참고 {n}'", src)


if __name__ == "__main__":
    unittest.main()
