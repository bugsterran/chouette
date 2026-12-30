"""After a repaint swaps the focused node out, 98-a11y puts focus back on the same control (web/js/98-a11y.js).

⚠Self-managed controls (own role=button + tabindex, e.g. the timeline's #tlsmore, .tlwtg, .tlpl) carry no data-kb,
so paintTl's #feed rewrite on every timeline fetch dropped their focus to <body>. Run under node with stubs."""
import json
import re
import shutil
import subprocess
import unittest

from tests._load import js_all, js_fn
from tests._node import node_e


def _src():
    js = js_all()
    m = re.search(r"^function a11yKey\(el\)\{[\s\S]*?^function a11yRestore\(\)\{[\s\S]*?^\}\n", js, re.M)
    if m is None:
        raise LookupError("98-a11y.js: a11yKey .. a11yRestore not found")
    return m.group(0)


def run(body):
    code = (r"""
const H = {};
const CSS = { escape: s => String(s) };
function mk(id, attrs, tabIndex){
  const a = Object.assign({}, attrs);
  return { id, tagName: 'SPAN', classList: [], tabIndex, focused: 0,
    get attributes(){ return Object.keys(a).map(n => ({name: n, value: a[n]})); },
    hasAttribute: n => Object.prototype.hasOwnProperty.call(a, n), getAttribute: n => (n in a ? a[n] : null),
    focus(){ this.focused++; document.activeElement = this; } };
}
let NODES = [];
const document = { body: {}, activeElement: null,
  addEventListener(t, f){ H[t] = f; },
  contains: n => NODES.includes(n),
  querySelectorAll: sel => NODES.filter(n => '#' + n.id === sel) };
function a11yOne(){}
""" + _src() + "\n" + body + "\nprocess.stdout.write(JSON.stringify(R));")
    return json.loads(subprocess.run(node_e(code), capture_output=True, text=True, check=True, encoding="utf-8").stdout)


# focus old -> repaint replaces it with a new node of the same id, focus is on <body> -> restore
SWAP = """
const old = mk('x', ATTRS, TI); NODES = [old]; H.focusin({target: old});
const nw = mk('x', ATTRS, TI); NODES = [nw]; document.activeElement = document.body;
a11yRestore(); const R = nw.focused;
"""


@unittest.skipUnless(shutil.which("node"), "node not installed")
class FocusRestore(unittest.TestCase):
    def test_self_managed_button_refocused(self):
        self.assertEqual(run("const ATTRS = {role: 'button', tabindex: '0'}, TI = 0;" + SWAP), 1)

    def test_marked_element_refocused(self):
        self.assertEqual(run("const ATTRS = {'data-kb': ''}, TI = 0;" + SWAP), 1)

    def test_plain_element_not_tracked(self):
        self.assertEqual(run("const ATTRS = {}, TI = -1;" + SWAP), 0)

    def test_negative_tabindex_button_not_tracked(self):
        self.assertEqual(run("const ATTRS = {role: 'button', tabindex: '-1'}, TI = -1;" + SWAP), 0)

    def test_aria_hidden_subtree_gets_no_tab_stop(self):
        # the minimap's cloned svg: aria-hidden on the svg itself, clickable nodes below it
        code = r"""
const A11Y_NATIVE = /^(A|BUTTON)$/, getComputedStyle = () => ({ cursor: 'pointer' });
const mk = (hidden, parent) => { const a = hidden ? {'aria-hidden': 'true'} : {}; return { tagName: 'svg', tabIndex: null, a, parent,
  hasAttribute: k => k in a, setAttribute: (k, v) => { a[k] = v; }, matches: () => false,
  closest(q){ for(let n = this; n; n = n.parent) if(q === '[aria-hidden="true"]' && n.a['aria-hidden'] === 'true') return n; return null; } }; };
const svg = mk(true), node = mk(false, svg), live = mk(false);
[svg, node, live].forEach(a11yOne);
process.stdout.write(JSON.stringify([svg, node, live].map(e => [e.tabIndex, 'data-kb' in e.a, e.a.role || ''])));
"""
        out = subprocess.run(node_e(js_fn("a11yOne") + code), capture_output=True, text=True, check=True, encoding="utf-8").stdout
        self.assertEqual(json.loads(out), [[None, False, ""], [None, False, ""], [0, True, "button"]])


if __name__ == "__main__":
    unittest.main()
