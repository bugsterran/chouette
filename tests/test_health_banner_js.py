"""Health banner (web/js/25-health-todo.js buildHealth): stale-only draws nothing; a dead thread adds the restart hint."""
import json
import shutil
import subprocess
import unittest

from tests._i18n_js import i18n_prelude
from tests._load import js_fn
from tests._node import node_e

BASE = ("const EL = {className: '', title: '', html: null};\n"
        "var document = {getElementById: () => EL};\n"
        "const esc = s => String(s), setHtml = (e, h) => { e.html = h; }, agoAt = () => '1m', hlMsg = w => w.msg || '';\n"
        "let HLTH = null;\n")


def run(body, lang="'en'"):
    src = (BASE + i18n_prelude(lang) + js_fn("buildHealth")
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
