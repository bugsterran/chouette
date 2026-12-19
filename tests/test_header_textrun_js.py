"""R4 header text run: #todo (25 buildTodo) cells are «label n» text, «·»-joined, no pill box; the click targets (data-go) are the
same set the handler serves; only a non-zero «Needs your response» count is red, and it is the same attnSplitN().resp as #sesba
(41 sesdrBadge). Unknown attention (null) -> no cell. Node with stubs; no live files, clock or network."""
import json
import os
import re
import shutil
import subprocess
import unittest

from tests._i18n_js import i18n_prelude
from tests._load import js_fn
from tests._node import node_e

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

STUB = ("const BAR = {html: '', querySelectorAll: () => []};\n"
        "const BAR2 = {html: '', querySelectorAll: () => [], querySelector: () => null};\n"
        "const EL = {todo: BAR, todo2: BAR2}; for(const k of ['sesbn', 'sesba', 'sesbf', 'sesb']) EL[k] = {textContent: '', title: ''};\n"
        "var document = {hidden: false, getElementById: id => EL[id] || null};\n"
        "const esc = s => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/\"/g, '&quot;'), setHtml = (e, h) => { e.html = h; };\n"
        # softErr rethrows: a stub gap fails loudly instead of leaving #sesba empty
        "var LANG = 'en'; const rvTick = () => {}, softErr = (w, e) => { throw e; }, DEAD_D = 7;\n"
        "let stFil = '', todoOpen = false, todoAsk = false, sesdrBdg = '';\n"
        "const sesCount = () => ({open: 6, work: 2, need: 1, idle: 3});\n")


def run(sp, full=True):
    """buildTodo + sesdrBadge with attnSplitN() = sp; full = every other cell present too."""
    extra = ("const REVIEW = {n: 2}, SESS = [{sub: [1], bgs: []}], alarmBadgeN = () => 3;\n"
             "const staleThreads = () => [{th: 't<1>', last: 'x', n: 2, idleH: 30, turn: []}];\n"
             "const HC_LOGO = {}, hcLoad = () => {}, hcTodo = () => [{plat: 'cursor'}], aiLogo = k => '<i class=ailg></i>';\n"
             if full else "const SESS = [], alarmBadgeN = () => 0, staleThreads = () => [];\n")
    src = (STUB + extra + "const attnSplitN = () => (" + json.dumps(sp) + ");\n" + i18n_prelude("'en'")
           + js_fn("sesdrBadge") + "\n" + js_fn("buildTodo")
           + "\nbuildTodo(); process.stdout.write(JSON.stringify({h: BAR.html, a: EL.sesba.textContent}));")
    r = subprocess.run(node_e(src), capture_output=True, text=True, timeout=20, encoding="utf-8")
    if r.returncode:
        raise AssertionError(r.stderr)
    return json.loads(r.stdout)


def css(name):
    with open(os.path.join(ROOT, "web", "css", name), encoding="utf-8") as f:
        return re.sub(r"/\*.*?\*/", "", f.read(), flags=re.S)


@unittest.skipUnless(shutil.which("node"), "node not installed")
class HeaderTextRun(unittest.TestCase):
    def test_r4_same_click_targets(self):
        h = run({"resp": 1, "fyi": 2})["h"]
        gos = re.findall(r'class="td [^"]*" data-go="(\w+)"', h)
        self.assertEqual(gos, ["attn", "review", "run", "bell", "stale", "hooks"])
        with open(os.path.join(ROOT, "web", "js", "25-health-todo.js"), encoding="utf-8") as f:
            src = f.read()
        handled = set(re.findall(r"go === '(\w+)'", src))
        self.assertTrue({"attn", "review", "run", "bell", "stale", "hooks"} <= handled)   # every cell keeps its handler
        self.assertIn("bar.querySelectorAll('.td').forEach(el => el.onclick", src)

    def test_r4_red_only_when_resp(self):
        r = run({"resp": 2, "fyi": 3})
        self.assertIn('class="td blk" data-go="attn"', r["h"])
        self.assertIn("<b>2</b>", r["h"])
        self.assertEqual(r["a"], "2")   # one rule: same attnSplitN().resp as the Sessions button's red number
        r0 = run({"resp": 0, "fyi": 3})
        self.assertNotIn("blk", r0["h"])
        self.assertEqual(r0["a"], "")
        self.assertIn("class=tdfl>FYI 3<", r0["h"])   # FYI stays as muted text

    def test_r4_unknown_is_no_cell(self):
        r = run(None)
        self.assertNotIn('data-go="attn"', r["h"])
        self.assertEqual(r["a"], "")
        self.assertEqual(run(None, full=False)["h"], "")   # nothing known -> empty run (no «0» cell)

    def test_r4_css_text_run(self):
        c = css("50-layout-feed.css")
        rules = dict((s.strip(), b) for s, b in re.findall(r"([^{}]+)\{([^{}]*)\}", c))
        td = [(s, b) for s, b in rules.items() if re.search(r"(^|[\s,])\.td(?![\w-])", s)]
        self.assertTrue(td)
        for s, b in td:
            for bad in ("background", "border", "outline", "box-shadow"):
                self.assertNotIn(bad, b, s)   # no pill box
        self.assertIn("content:'·'", rules["html[data-ui=next] .td+.td::before"])
        self.assertIn("text-decoration:underline", rules["html[data-ui=next] .td.on"])
        red = [s for s, b in td if "--stat-need" in b or "--nx-err" in b]
        self.assertEqual(red, ["html[data-ui=next] .td.blk b"])   # the only red rule
        for f in ("82-review.css", "70-health.css"):
            self.assertNotRegex(css(f), r"\.td\.\w+\{[^}]*background")
        sb = css("92-sessions-drawer.css")
        for k in ("sesbn", "sesba", "sesbf"):
            b = re.search(r"\.sesb \.%s\{([^}]*)\}" % k, sb).group(1)
            self.assertNotIn("background", b)
            self.assertNotIn("border", b)
        self.assertIn("var(--stat-need", re.search(r"\.sesb \.sesba\{([^}]*)\}", sb).group(1))


if __name__ == "__main__":
    unittest.main()
