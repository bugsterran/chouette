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

FNS = ["buildHealth", "hlDrop"]   # every helper the strip uses


def run(body, lang="'en'", esc=None):
    src = (BASE.replace("const esc = s => String(s), ", (esc or "const esc = s => String(s);\n") + "const ") + i18n_prelude(lang)
           + "\n".join(js_fn(n) for n in FNS) + "\nconst R = {};\n" + body + "\nprocess.stdout.write(JSON.stringify(R));")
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


def strip(body):
    """The warnings strip with its real click handler. `click(n)` = the n-th click of a series (0 = keyboard), `fire()` = the
    double-click interval passes, SEL = the selected text, `poll(...)` = a new state."""
    p = os.path.join(ROOT, "web", "js", "25-health-todo.js")
    with open(p, encoding="utf-8") as f:
        s = f.read()
    i = s.index("document.getElementById('hlb').onmousedown")
    handler = s[i:s.index("\n};\n", i) + 4]
    return run("let SEL = '', FAIL = false, TM = null, hlTimer = 0, hlDown = [0, 0]; const HL_DBL_MS = 500, D = [], N = [];\n"
               "const getSelection = () => ({toString: () => SEL});\n"
               "const setTimeout = f => { TM = f; return 1; }, clearTimeout = () => { TM = null; };\n"
               "const fire = () => { const f = TM; TM = null; if(f) f(); };\n"
               "const postJSON = (u, b) => { D.push(b.key); return {catch: f => { if(FAIL) f(); }}; };\n"
               "const note = m => N.push(m), click = (n, dx) => {\n  if(n) EL.onmousedown({clientX: 50, clientY: 9});\n  EL.onclick({detail: n, clientX: n ? 50 + (dx || 0) : 0, clientY: n ? 9 : 0, stopPropagation(){}}); };\n"
               "const poll = (...w) => { HLTH = {warns: w}; buildHealth(); };\n"
               "const A = {key: 'a', msg: 'x', at: 1}, B = {key: 'b', msg: 'y', at: 1}, C = {key: 'c', msg: 'z', at: 1};\n" + handler
               + "\npoll(A, B);\n" + body + "\nR.d = D; R.k = HLTH.warns.map(w => w.key || w.msg); R.h = EL.html;")


@unittest.skipUnless(shutil.which("node"), "node not installed")
class StripClick(unittest.TestCase):
    def test_single_click_dismisses_only_the_one_shown(self):
        R = strip("click(1); R.wait = D.length; fire();")
        self.assertEqual((R["wait"], R["d"], R["k"]), (0, ["b"], ["a"]))
        self.assertIn("<span class=hlmsg>x</span>", R["h"])   # the next one is on the strip
        R = strip("click(1); fire(); click(1); fire();")
        self.assertEqual((R["d"], R["h"]), (["b", "a"], ""))

    def test_double_and_triple_click_keep_all(self):
        for body in ("click(1); SEL = 'setup-claude'; click(2); fire();",
                     "click(1); SEL = 'w'; click(2); click(3); fire();",
                     "click(1); click(2); fire();"):   # on a blank part: nothing gets selected
            R = strip(body)
            self.assertEqual((R["d"], R["k"]), ([], ["a", "b"]), body)

    def test_drag_select_keeps_all(self):
        R = strip("SEL = 'chouette setup-claude --write'; click(1); fire();")
        self.assertEqual((R["d"], R["k"]), ([], ["a", "b"]))
        self.assertIn("y +1 more", R["h"])   # the newest one is on the strip
        R = strip("click(1); SEL = 'still dragging'; fire();")
        self.assertEqual((R["d"], R["k"]), ([], ["a", "b"]))

        R = strip("click(1, 60); fire();")   # a drag that selected nothing
        self.assertEqual((R["d"], R["k"]), ([], ["a", "b"]))
        R = strip("click(1, 2); fire();")    # a hand tremor is still a click
        self.assertEqual(R["d"], ["b"])

    def test_poll_before_the_timer_keeps_the_clicked_warning(self):
        R = strip("click(1); poll(Object.assign({}, A), Object.assign({}, B), C); fire();")
        self.assertEqual((R["d"], R["k"]), (["b"], ["a", "c"]))
        R = strip("click(1); poll(A); fire();")   # resolved meanwhile: no POST, or its next occurrence would be muted
        self.assertEqual((R["d"], R["k"]), ([], ["a"]))

    def test_warning_without_a_key(self):
        R = strip("poll(A, {msg: 'p', at: 1}, {msg: 'q', at: 1}); click(1); poll(A, {msg: 'p', at: 1}, {msg: 'q', at: 1}); fire();")
        self.assertEqual((R["d"], R["k"]), ([], ["a", "p"]))

    def test_keyboard_dismisses_at_once(self):
        R = strip("click(0);")
        self.assertEqual((R["d"], R["k"]), (["b"], ["a"]))

    def test_failed_post_says_so(self):
        R = strip("FAIL = true; click(0); R.n = N;")
        self.assertEqual((R["d"], R["n"]), (["b"], ["Could not clear — check the server"]))

    def test_tooltip_names_one_warning(self):
        self.assertTrue(strip("R.t = EL.title;")["t"].startswith("Click to dismiss this warning ("))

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

    def test_tooltip_marks_unknown_ids(self):
        R = run("HLTH = {warns: [{key: 'receipts:1', msg: 'm', at: 1, unk: 'x, <b>y'}]}; buildHealth(); R.t = EL.title; R.h = EL.html;"
                " HLTH.warns[0].unk = undefined; buildHealth(); R.t2 = EL.title;")
        self.assertIn("m · may have ended: x, <b>y · 1m", R["t"])   # a DOM property: plain text, not markup
        self.assertNotIn("<b>y", R["h"])
        self.assertNotIn("may have ended", R["t2"])
        R = run("HLTH = {warns: [{key: 'receipts:1', msg: 'm', at: 1, unk: 'x'}]}; buildHealth(); R.t = EL.title;", lang="'ko'")
        self.assertIn("끝났을 수 있음: x", R["t"])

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
