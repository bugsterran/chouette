"""Session to-do chip and layer (web/js/40c-sessions-todo.js): count, empty state, order, escaping, no T() on item text."""
import json
import os
import shutil
import subprocess
import unittest

from tests._node import node_e

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
with open(os.path.join(ROOT, "web", "js", "40c-sessions-todo.js"), encoding="utf-8") as _f:
    SRC = _f.read()

STUB = ("const TCALLS = [];"
        "const esc = s => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/\"/g, '&quot;');"
        "const T = s => { TCALLS.push(s); return s; };"
        "const TE = r => r && r.err ? r.err.replace(/\\{(\\w+)\\}/g, (m, k) => r.vars[k]) : '';"
        "const TV = o => { TCALLS.push(o.msg); return o.msg.replace(/\\{(\\w+)\\}/g, (m, k) => o.vars[k]); };"
        "const sessLabel = x => 'LIVE-' + x.state; const softErr = () => {}; let note = () => {};"
        "const getJSON = () => new Promise(() => {}); let postJSON = () => new Promise(() => {});"
        "let sessHover = false, sessDirty = false; const buildSessions = () => {};"
        "const DL = {}; const document = {body: {}, activeElement: null, hasFocus: () => true, getElementById: () => null, addEventListener(t, f){ DL[t] = f; }};\n")


def _js(body):
    r = subprocess.run(node_e(STUB + SRC + "\n" + body), capture_output=True, text=True, timeout=20, encoding="utf-8")
    if r.returncode != 0:
        raise AssertionError(r.stderr)
    return json.loads(r.stdout)


ITEMS = "[{i: 0, s: 'x', t: 'done one', h: 'a'}, {i: 1, s: ' ', t: 'open <b>&', h: 'b'}, {i: 2, s: '~', t: 'busy', h: 'c', sid: 's'}]"


@unittest.skipUnless(shutil.which("node"), "node not installed")
class TodoChip(unittest.TestCase):
    def test_count_is_open_plus_working(self):
        o = _js("stodoSet({'/r': {o: 2, w: 1, d: 5}}); console.log(JSON.stringify(stodoChip({cwd: '/r', sid: 's'})));")
        self.assertIn(">To-do 3<", o)

    def test_empty_or_missing_draws_nothing(self):
        o = _js("const a = stodoChip({cwd: '/r'}); stodoSet({'/r': {o: 0, w: 0, d: 0}});"
                "console.log(JSON.stringify([a, stodoChip({cwd: '/r'}), stodoChip({cwd: '/q'}),"
                " (STODO_OPEN.add('|/r'), stodoLayer({cwd: '/r'})), (stodoSet(undefined), stodoChip({cwd: '/r'}))]));")
        self.assertEqual(o, ["", "", "", "", ""])

    def test_order_working_open_done_and_live_label(self):
        o = _js("console.log(JSON.stringify(stodoItemsHtml(" + ITEMS + ", {sid: 's', state: 'tool'})));")
        self.assertLess(o.index("busy"), o.index("open &lt;b&gt;&amp;"))
        self.assertLess(o.index("open &lt;b&gt;&amp;"), o.index("done one"))
        self.assertIn("Working</span> <span class=stds>LIVE-tool<", o)
        self.assertEqual(o.count("LIVE-"), 1)   # only the `- [~]` item carries the state label

    def test_working_label_is_the_starting_session_not_the_row(self):
        items = "[{i: 1, s: '~', t: 'mine', h: 'a', sid: 's1'}, {i: 2, s: '~', t: 'theirs', h: 'b', sid: 's2'}, {i: 3, s: '~', t: 'gone', h: 'c', sid: 's3'}]"
        o = _js("var SESS = [{sid: 's1', state: 'tool'}, {sid: 's2', state: 'wait'}];"
                "console.log(JSON.stringify(stodoItemsHtml(" + items + ", {sid: 's1', state: 'tool'})));")
        mine, theirs, gone = o[o.index("mine"):o.index("theirs")], o[o.index("theirs"):o.index("gone")], o[o.index("gone"):]
        self.assertIn("LIVE-tool", mine)
        self.assertIn("LIVE-wait", theirs)       # other on-screen session's own label
        self.assertNotIn("LIVE-tool", theirs)
        self.assertIn("Working</span>", gone)
        self.assertNotIn("LIVE-", gone)           # starter not on screen: plain «Working»

    def test_text_escaped_and_never_through_T(self):
        o = _js("const h = stodoItemsHtml(" + ITEMS + ", {state: 'wait'}) + stodoDaysHtml([{day: '2026-01-01', added: ['<i>x'], started: [], done: ['busy']},"
                " {day: '2026-01-02', added: ['n'], started: ['m'], done: []}]);"
                "console.log(JSON.stringify({h: h, t: TCALLS}));")
        self.assertNotIn("<b>", o["h"])
        self.assertNotIn("<i>", o["h"])
        self.assertIn("&lt;i&gt;x", o["h"])
        for t in ("done one", "open <b>&", "busy", "<i>x", "n", "m"):
            self.assertNotIn(t, o["t"])
        self.assertLess(o["h"].index("2026-01-02"), o["h"].index("2026-01-01"))   # newest day first


def _key(post):
    """Enter in the add box with postJSON = `post`; prints box value, draft and notes after the POST settles."""
    return ("const NOTES = []; note = m => NOTES.push(m); postJSON = " + post + ";"
            "const t = {value: ' buy milk ', classList: {contains: c => c === 'stda'}, getAttribute: () => 'S|/r'};"
            "STODO_DRAFT['S|/r'] = t.value; let n = 0; postJSON = (f => (u, b) => (n++, f(u, b)))(postJSON);"
            "const ev = {key: 'Enter', target: t, preventDefault(){}, stopPropagation(){}};"
            "stodoKeydown(ev); stodoKeydown(ev);"
            "setTimeout(() => console.log(JSON.stringify({v: t.value, d: STODO_DRAFT['S|/r'] || null, n: NOTES, calls: n})), 0);")


@unittest.skipUnless(shutil.which("node"), "node not installed")
class TodoAddBox(unittest.TestCase):
    def test_maxlength_follows_server_max(self):
        o = _js("stodoSet({'/r': {o: 1, w: 0, d: 0}}); STODO_OPEN.add('|/r'); const a = stodoLayer({cwd: '/r'});"
                "STODO_DATA['/r'] = {sig: '1,0,0', at: Date.now(), items: [], days: [], max: 120};"
                "console.log(JSON.stringify([a, stodoLayer({cwd: '/r'})]));")
        self.assertIn("maxlength=200 ", o[0])   # before GET answers: the server default
        self.assertIn("maxlength=120 ", o[1])

    def test_failed_refresh_keeps_the_list_below_the_error(self):
        pre = "stodoSet({'/r': {o: 1, w: 0, d: 0}}); STODO_OPEN.add('|/r'); const L = () => stodoLayer({cwd: '/r'}), out = [];"
        o = _js(pre + "STODO_DATA['/r'] = {sig: '1,0,0', at: Date.now(), items: [{i: 1, s: ' ', t: 'kept', h: 'a'}], days: [{day: '2026-01-01', added: ['dated']}], err: true};"
                "out.push(L()); STODO_DAY.add('|/r'); out.push(L()); STODO_DAY.clear(); STODO_DATA['/r'] = {sig: '1,0,0', at: Date.now(), err: true}; out.push(L());"
                "console.log(JSON.stringify(out));")
        err = "Could not read the to-do list"
        self.assertLess(o[0].index(err), o[0].index("kept"))
        self.assertLess(o[1].index(err), o[1].index("dated"))
        self.assertIn(err + "</div></div></div>", o[2])   # no list yet: the error alone

    def test_failed_post_keeps_text_and_shows_reason(self):
        o = _js(_key("() => Promise.reject(Object.assign(new Error('text too long'), {status: 400}))"))
        self.assertEqual(o["v"], " buy milk ")
        self.assertEqual(o["d"], " buy milk ")
        self.assertEqual(o["n"], ["Could not save the to-do: text too long"])
        self.assertEqual(o["calls"], 1)   # second Enter while in flight does not post again

    def test_failed_post_reason_goes_through_te(self):
        o = _js(_key("() => Promise.reject(Object.assign(new Error('one line, 1-{n} characters'), "
                     "{status: 400, body: {ok: false, err: 'one line, 1-{n} characters', vars: {n: 200}}}))"))
        self.assertEqual(o["n"], ["Could not save the to-do: one line, 1-200 characters"])

    def test_saved_post_clears_box(self):
        o = _js(_key("() => Promise.resolve({ok: true})"))
        self.assertEqual([o["v"], o["d"], o["n"]], ["", None, []])


# A list stub: rows() = one .stdl per [row key, item ids]; morph() rewrites the ids in place, as morphHtml does.
_LIST = """
function mkBox(k, i){ const e = {a: {'data-tdi': String(i)}, isConnected: true, row: null, classList: {contains: c => c === 'stdx'},
  getAttribute: n => e.a[n], closest: s => s === '.stdl' ? e.row : null,
  focus(o){ FOC.push([e.row.k, e.a['data-tdi'], !!(o && o.preventScroll)]); document.activeElement = e; DL.focusin({target: e}); }}; return e; }
const FOC = [];
const rows = spec => spec.map(([k, ids]) => { const r = {k, getAttribute: () => k}; r.x = ids.map(i => { const e = mkBox(k, i); e.row = r; return e; });
  r.querySelectorAll = () => r.x; return r; });
const boxOf = rs => ({querySelectorAll: s => s === '.stdl' ? rs : []});
const morph = (r, ids) => ids.forEach((i, n) => { r.x[n].a['data-tdi'] = String(i); });
const cur = () => { const e = document.activeElement; return e && e.row ? [e.row.k, e.a['data-tdi']] : null; };
"""


@unittest.skipUnless(shutil.which("node"), "node not installed")
class TodoFocus(unittest.TestCase):
    def test_resorted_list_keeps_focus_on_the_same_item(self):
        # Two rows of one repo show the same ids: the row key decides.
        o = _js(_LIST + "const R = rows([['A|/r', [1, 2, 3]], ['B|/r', [1, 2, 3]]]), b = boxOf(R); R[1].x[0].focus(); FOC.length = 0;"
                " for(const r of R) morph(r, [2, 3, 1]); stodoAfter(b); const one = cur(); stodoAfter(b);"
                " console.log(JSON.stringify([one, FOC]));")
        self.assertEqual(o, [["B|/r", "1"], [["B|/r", "1", True]]])

    def test_focus_is_never_pulled_back(self):
        o = _js(_LIST + "const R = rows([['A|/r', [1, 2]]]), b = boxOf(R), out = [], other = {classList: {contains: () => false}};"
                " R[0].x[0].focus(); document.activeElement = other; DL.focusin({target: other}); morph(R[0], [2, 1]); stodoAfter(b);"
                " out.push(document.activeElement === other);"
                " R[0].x[0].focus(); document.activeElement = document.body; DL.focusout({relatedTarget: null}); R[0].x[0].isConnected = false; stodoAfter(b);"
                " out.push(document.activeElement === document.body); console.log(JSON.stringify(out));")
        self.assertEqual(o, [True, True])

    def test_removed_node_and_window_switch_keep_the_item(self):
        o = _js(_LIST + "const R = rows([['A|/r', [1, 2]]]), N = rows([['A|/r', [2, 1]]]); R[0].x[0].focus(); FOC.length = 0;"
                " document.hasFocus = () => false; DL.focusout({relatedTarget: null});"
                " R[0].x[0].isConnected = false; document.activeElement = document.body; stodoAfter(boxOf(N)); console.log(JSON.stringify([cur(), FOC.length]));")
        self.assertEqual(o, [["A|/r", "1"], 1])


if __name__ == "__main__":
    unittest.main()
