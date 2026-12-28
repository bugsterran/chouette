"""Health banner (web/js/25-health-todo.js buildHealth): stale-only draws nothing; a dead thread adds the restart hint."""
import json
import os
import shutil
import subprocess
import unittest

from tests._i18n_js import i18n_prelude
from tests._load import ROOT, js_fn
from tests._node import node_e

BASE = ("const EL = {className: '', title: '', html: null};\n"
        "var document = {getElementById: () => EL};\n"
        "const esc = s => String(s), setHtml = (e, h) => { e.html = h; }, agoAt = () => '1m', hlMsg = w => w.msg || '';\n"
        "let HLTH = null;\n")


def run(body, lang="'en'", esc=None):
    src = (BASE.replace("const esc = s => String(s), ", (esc or "const esc = s => String(s);\n") + "const ") + i18n_prelude(lang) + js_fn("buildHealth")
           + "\nconst R = {};\n" + body + "\nprocess.stdout.write(JSON.stringify(R));")
    r = subprocess.run(node_e(src), capture_output=True, text=True, timeout=20, encoding="utf-8")
    if r.returncode != 0:
        raise AssertionError(r.stderr)
    return json.loads(r.stdout)


@unittest.skipUnless(shutil.which("node"), "node not installed")
class HealthBanner(unittest.TestCase):
    def test_stale_only_is_empty(self):
        R = run("HLTH = {stale: [{key: 'k', label: 'x', at: 1}], diag: [{key: 'd'}]}; buildHealth();"
                " R.h = EL.html; R.c = EL.className; R.t = EL.title;")
        self.assertEqual((R["h"], R["c"], R["t"]), ("", "hlb", ""))

    def test_dead_has_restart_clause(self):
        R = run("HLTH = {dead: [{thread: 'poll', exc: 'Boom', at: 1}], stale: [{key: 'k', label: 'x', at: 1}]};"
                " buildHealth(); R.h = EL.html;")
        self.assertIn("poll · Boom · Restart Chouette to recover", R["h"])
        self.assertNotIn("previous", R["h"])

    def test_dead_restart_clause_korean(self):
        R = run("HLTH = {dead: [{thread: 'poll', exc: 'Boom', at: 1}]}; buildHealth(); R.h = EL.html;", lang="'ko'")
        self.assertIn("Chouette를 재시작하면 복구됩니다", R["h"])


def strip_click(sel):
    """What a click on the warnings strip does while `sel` is the selected text."""
    p = os.path.join(ROOT, "web", "js", "25-health-todo.js")
    with open(p, encoding="utf-8") as f:
        s = f.read()
    i = s.index("document.getElementById('hlb').onclick")
    handler = s[i:s.index("\n};\n", i) + 4]
    return run("let SEL = %s; const D = []; const getSelection = () => ({toString: () => SEL});\n" % json.dumps(sel)
               + "const postJSON = (u, b) => { D.push(b.key); return Promise.resolve({}); }, note = () => {};\n" + handler
               + "\nHLTH = {warns: [{key: 'a', msg: 'x', at: 1}, {key: 'b', msg: 'y', at: 1}]}; buildHealth();"
                 " EL.onclick({stopPropagation(){}}); R.d = D; R.n = HLTH.warns.length; R.h = EL.html;")


@unittest.skipUnless(shutil.which("node"), "node not installed")
class StripClick(unittest.TestCase):
    def test_plain_click_dismisses_all(self):
        R = strip_click("")
        self.assertEqual((R["d"], R["n"], R["h"]), (["a", "b"], 0, ""))

    def test_click_that_ends_a_selection_does_not_dismiss(self):
        R = strip_click("chouette setup-claude --write")
        self.assertEqual((R["d"], R["n"]), ([], 2))
        self.assertIn("y +1 more", R["h"])   # the newest one is on the strip

    @unittest.skipUnless(shutil.which("node"), "node not installed")
    def test_folder_in_a_warning_is_escaped(self):
        with open(os.path.join(ROOT, "web", "js", "00-core.js"), encoding="utf-8") as f:
            s = f.read()
        i = s.index("const esc = ")
        real = s[i:s.index(";\n", i) + 2].replace("const esc", "const realEsc", 1)
        R = run("HLTH = {warns: [{key: 'a', msg: 'CLAUDE_CONFIG_DIR=<img src=x>', at: 1}]}; buildHealth(); R.h = EL.html;",
                esc=real + "const esc = realEsc;\n")
        self.assertNotIn("<img", R["h"])
        self.assertIn("&lt;img src=x&gt;", R["h"])

    def test_text_wraps_and_is_selectable(self):
        with open(os.path.join(ROOT, "web", "css", "70-health.css"), encoding="utf-8") as f:
            css = f.read()
        self.assertIn(".hlb.hlwarn{user-select:text}", css)
        self.assertNotIn("text-overflow", "".join(x for x in css.splitlines() if x.startswith(".hlb")))


TODO = ("const CELL = {dataset: {go: 'stale'}, onclick: null};\n"
        "const BAR = {html: '', querySelectorAll: s => s === '.td' ? [CELL] : []};\n"
        "const BAR2 = {html: '', querySelectorAll: () => [], querySelector: () => null};\n"
        "var document = {hidden: false, getElementById: id => id === 'todo' ? BAR : id === 'todo2' ? BAR2 : null};\n"
        "const esc = s => String(s), setHtml = (e, h) => { e.html = h; };\n"
        "const alarmBadgeN = () => 0, attnBadgeN = () => 0, attnSplitN = () => null, sesdrBadge = () => {}, rvTick = () => {}, softErr = () => {};\n"
        "const SESS = [], DEAD_D = 7; let stFil = '', todoOpen = false, todoAsk = false;\n"
        "const STALE = [{th: 'a', last: 'x', n: 2, idleH: 3, turn: []}, {th: 'b', last: 'y', n: 1, idleH: 5, turn: []}];\n"
        "const staleThreads = () => STALE;\n")


def run_todo(body):
    src = (TODO + i18n_prelude("'en'") + js_fn("buildTodo")
           + "\nconst R = {};\n" + body + "\nprocess.stdout.write(JSON.stringify(R));")
    r = subprocess.run(node_e(src), capture_output=True, text=True, timeout=20, encoding="utf-8")
    if r.returncode != 0:
        raise AssertionError(r.stderr)
    return json.loads(r.stdout)


@unittest.skipUnless(shutil.which("node"), "node not installed")
class StaleTodoConfirm(unittest.TestCase):
    """Health «Stale» cell (buildTodo): folding the list drops a pending «Clear» confirm."""

    def test_fold_then_unfold_drops_clear_all_confirm(self):
        R = run_todo("todoOpen = true; todoAsk = true; buildTodo(); R.open = BAR2.html.includes('tdq');"
                     " CELL.onclick(); R.fold = todoAsk; CELL.onclick();"
                     " R.ask = todoAsk; R.on = todoOpen; R.q = BAR2.html.includes('tdq'); R.all = BAR2.html.includes('tdall');")
        self.assertTrue(R["open"])
        self.assertEqual((R["fold"], R["ask"], R["on"], R["q"], R["all"]), (False, False, True, False, True))

    def test_fold_then_unfold_drops_single_clear_confirm(self):
        R = run_todo("todoOpen = true; todoAsk = 'a'; buildTodo(); CELL.onclick(); CELL.onclick();"
                     " R.ask = todoAsk; R.q = BAR2.html.includes('tdq');")
        self.assertEqual((R["ask"], R["q"]), (False, False))

    def test_confirm_kept_while_open(self):
        R = run_todo("todoOpen = true; todoAsk = true; buildTodo(); buildTodo();"
                     " R.ask = todoAsk; R.q = BAR2.html.includes('tdq');")
        self.assertEqual((R["ask"], R["q"]), (True, True))


if __name__ == "__main__":
    unittest.main()
