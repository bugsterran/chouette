"""«Working now» live line (48ja nowlData/nowlTxt/nowlHtml) and its wiring into 48j plNowList (R1-R3).
Pure functions under node with stubs; the clock is a fixed `now` argument (NOW = 1000), no live files."""
import re
import shutil
import unittest

from tests._load import ROOT, js_fn
from tests.test_pl_now_js import NOW, _const, run

STUB = """
function U(n, u){ return n + u; }
function AGO(t){ return t + ' ago'; }
"""
NL = (STUB + js_fn("ago") + "\n" + _const("NOWL_KIND", "48ja-now-line.js") + "\n" + _const("NOWL_END", "48ja-now-line.js") + "\n"
      + "\n".join(js_fn(n) for n in ("nowlWaiting", "nowlRel", "nowlData", "nowlTxt", "nowlInner", "nowlKey", "nowlHtml", "nowlRefresh")) + "\n")
CLOCK = "Date.now = () => 1000000;\n"   # plNowList calls nowl* without `now`: pin the clock
SOLO = NL + _const("PLNOW_AGMAX", "48j-pipeline-now.js") + "\n"   # NOW already declares PLNOW_QUIET (same statement)
SECRET = "rm -rf /w/private-notes"


def line(x, aid="undefined"):
    """The poll HTML: bare line, no elapsed part."""
    return run(SOLO + "console.log(JSON.stringify(nowlHtml(" + x + ", " + aid + ")));")


def seen(x, aid="undefined"):
    """What nowlRefresh writes into the span at now = 1000: {txt, tip, cls}."""
    return run(SOLO + "console.log(JSON.stringify(nowlData(" + x + ", " + aid + ", 1000)));")


def text(h):
    return re.sub(r"<[^>]+>", "", h).replace("&amp;", "&").replace("&lt;", "<").replace("&quot;", '"')


@unittest.skipUnless(shutil.which("node"), "node not installed")
class NowLine(unittest.TestCase):
    def test_r1_edit_path_relative_to_cwd_full_in_title(self):
        x = "{state: 'tool', cwd: '/w/app', nowl: {k: 'edit', n: 'Edit', g: '/w/app/src/a.py', t0: 988}}"
        self.assertEqual(seen(x), {"txt": "Edit · src/a.py · 12s", "tip": "Edit · /w/app/src/a.py · Running · 12s", "cls": "run", "p": ["Edit", "src/a.py", "12s"]})
        h = line(x)
        self.assertEqual(text(h), "Edit · src/a.py")                      # poll HTML carries no elapsed part
        self.assertIn('title="Edit · /w/app/src/a.py · Running"', h)
        self.assertIn('class="plnow plnow-run" data-nlk="/w/app\n" data-nla=""', h)

    def test_r1_write_and_read_names(self):
        self.assertEqual(seen("{state: 'tool', cwd: '/w', nowl: {k: 'edit', n: 'Write', g: '/w/b.md', t0: 990}}")["txt"], "Write · b.md · 10s")
        self.assertEqual(seen("{state: 'tool', cwd: '/w', nowl: {k: 'read', n: 'Read', g: '/etc/hosts', t0: 1000}}")["txt"], "Read · /etc/hosts · 0s")

    def test_r1_bash_description(self):
        self.assertEqual(seen("{state: 'tool', cwd: '/w', nowl: {k: 'bash', n: 'Bash', g: 'Run the tests', t0: 960}}")["txt"], "Bash · Run the tests · 40s")

    def test_r1_agent_waiting_on_main_subs(self):
        # main row counts hot subs whose par is empty; a quiet sub and a sub launched by another agent do not count
        x = ("{state: 'tool', cwd: '/w', nowl: {k: 'agent', n: 'Agent', g: 'x', t0: 900},"
             " sub: [{aid: 'a1', busy: 1}, {aid: 'a2', idle: 5}, {aid: 'a3', idle: 999}, {aid: 'a4', par: 'a1', idle: 1}]}")
        self.assertEqual(seen(x)["txt"], "Waiting on 2 subagents · 1m")

    def test_r1_sub_row_line_and_waiting_on_its_children(self):
        x = ("{state: 'tool', cwd: '/w', nowa: {a1: {k: 'agent', n: 'Agent', t0: 990}, a2: {k: 'edit', n: 'Edit', g: '/w/c.js', t0: 995}},"
             " sub: [{aid: 'a1', busy: 1}, {aid: 'a4', par: 'a1', idle: 1}]}")
        self.assertEqual(seen(x, "'a1'")["txt"], "Waiting on 1 subagents · 10s")
        self.assertEqual(seen(x, "'a2'")["txt"], "Edit · c.js · 5s")
        self.assertIn('data-nla="a2"', line(x, "'a2'"))
        self.assertEqual(line(x, "'zz'"), "")   # aid not in nowa: no line, never the main row's

    def test_r2_finished_ok_failed_and_age(self):
        ok = seen("{state: 'think', cwd: '/w', nowl: {k: 'bash', n: 'Bash', g: 'Build', t0: 700, t1: 820, ok: 1}}")
        self.assertEqual(ok["txt"], "✓ Bash · Build · 3m ago")
        self.assertEqual(ok["cls"], "ok")
        self.assertIn("· ok ·", ok["tip"])
        bad = seen("{state: 'think', cwd: '/w', nowl: {k: 'edit', n: 'Edit', g: '/w/a', t0: 990, t1: 995, ok: 0}}")
        self.assertEqual(bad["txt"], "✗ Edit · a · 5s ago")
        self.assertIn("plnow-fail", line("{state: 'think', cwd: '/w', nowl: {k: 'edit', n: 'Edit', g: '/w/a', t0: 990, t1: 995, ok: 0}}"))
        self.assertTrue(bad["tip"].endswith("· failed · 5s ago"))

    def test_r2_unknown_outcome_and_time_are_not_zero(self):
        self.assertEqual(seen("{state: 'think', cwd: '/w', nowl: {k: 'bash', n: 'Bash', g: 'Build', t1: 990}}")["txt"], "Bash · Build · 10s ago")   # no ok field: neither ✓ nor ✗
        self.assertEqual(seen("{state: 'tool', cwd: '/w', nowl: {k: 'bash', n: 'Bash', g: 'Build'}}")["txt"], "Bash · Build")   # no t0: no «0s»

    def test_r2_turn_ended_no_line(self):
        for st in ("wait", "done", "abort", "gone"):
            self.assertEqual(line("{state: '" + st + "', cwd: '/w', nowl: {k: 'bash', n: 'Bash', g: 'B', t0: 990, t1: 995, ok: 1}}"), "", st)

    def test_r1_no_data_no_line_and_fallback(self):
        self.assertEqual(line("{state: 'think', cwd: '/w'}"), "")
        self.assertEqual(line("{state: 'tool', cwd: '/w'}"), "")
        self.assertEqual(seen("{state: 'tool', cwd: '/w', tool: 'shell', ageSec: 7}")["txt"], "shell · 7s")   # other CLIs / no hook
        self.assertEqual(text(line("{state: 'tool', cwd: '/w', tool: 'shell', ageSec: 7}")), "shell")     # server-side age kept out of the poll HTML too

    def test_r3_hostile_target_escaped(self):
        h = line("{state: 'tool', cwd: '/w', nowl: {k: 'bash', n: 'Bash', g: '<img src=x onerror=alert(1)>\\nline2', t0: 990}}")
        self.assertNotIn("<img", h)
        self.assertIn("&lt;img src=x onerror=alert(1)> line2", h)   # newline folded: one line

    def test_r3_unread_fields_never_rendered(self):
        x = ("{state: 'tool', cwd: '/w', cmd: '" + SECRET + "', targ: '" + SECRET + "', msg: '" + SECRET + "',"
             " nowl: {k: 'bash', n: 'Bash', g: 'Clean build', t0: 990, cmd: '" + SECRET + "', input: {command: '" + SECRET + "'}}}")
        h = line(x)
        self.assertEqual(seen(x)["txt"], "Bash · Clean build · 10s")
        self.assertNotIn("private-notes", h + str(seen(x)))

    def test_r1_wired_into_card_sub_row_and_rail(self):
        S = ("[{state: 'tool', sid: 's1', cwd: '/w', plat: 'cc', project: 'p', nowl: {k: 'edit', n: 'Edit', g: '/w/a.py', t0: 997},"
             " cmd: '" + SECRET + "', nowa: {a1: {k: 'bash', n: 'Bash', g: 'Lint', t0: 997, cmd: '" + SECRET + "'}},"
             " sub: [{aid: 'a1', busy: 1, lab: 'impl: do it'}, {aid: 'a2', busy: 1, lab: 'rev: look'}]}]")
        h = run(NOW + NL + CLOCK + "console.log(JSON.stringify(plNowList(" + S + ")));")
        i = h.index('class="plnli')
        card = h[i:h.index("</button>", i)]
        self.assertRegex(card, r'<span class="plnow plnow-run" data-nlk="/w\ncc" data-nla="" title="[^"]*"><span class=nln>Edit</span><span class=nls> · </span><span class=nlg>a\.py</span></span>$')
        self.assertRegex(card, r'aria-label="p · Working · [^"]*Edit · a\.py"')
        subs = re.findall(r'<button type=button class="plnagr[^>]*>.*?</button>', h, re.S)
        self.assertEqual(len(subs), 2)
        self.assertIn('data-nla="a1" title="Bash · Lint · Running"><span class=nln>Bash</span><span class=nls> · </span><span class=nlg>Lint</span></span>', subs[0])
        self.assertNotIn("plnow", subs[1])                           # a2 not in nowa
        self.assertEqual(h.count("<button"), 4)                     # fold + card + 2 subs: no new focusable element
        self.assertNotIn("private-notes", h)
        r = run(NOW + NL + CLOCK + "LS['chouette.plnowc'] = '1'; console.log(JSON.stringify(plNowList(" + S + ")));")
        self.assertRegex(r, r'data-pnls="Working · [^"]*Edit · a\.py" data-nlk="/w\ncc"')
        self.assertNotIn("private-notes", r)

    def test_r1_list_unchanged_without_line_module(self):
        h = run(NOW + "console.log(JSON.stringify(plNowList([{state: 'tool', sid: 's1', cwd: '/w', project: 'p', nowl: {k: 'bash', n: 'Bash', g: 'X', t0: 1}}])));")
        self.assertNotIn("plnow", h)   # typeof guard: harnesses that load plNowList alone

    S1 = ("[{state: 'tool', sid: 's1', cwd: '/w', plat: 'cc', project: 'p', nowl: {k: 'edit', n: 'Edit', g: '/w/a.py', t0: 997},"
          " nowa: {a1: {k: 'bash', n: 'Bash', g: 'Lint', t0: 990}}, sub: [{aid: 'a1', busy: 1, lab: 'impl: do it'}]}]")

    def test_poll_with_only_elapsed_changed_keeps_html(self):
        # same HTML 5 s later ⇒ paintPipe's `box._plw === h` skip holds ⇒ no innerHTML rebuild under a hovered title tooltip
        for fold in ("", "LS['chouette.plnowc'] = '1';"):
            a, b = run(NOW + NL + fold + "Date.now = () => 1000000; const a = plNowList(" + self.S1 + ");"
                       " Date.now = () => 1005000; console.log(JSON.stringify([a, plNowList(" + self.S1 + ")]));")
            self.assertEqual(a, b, fold)
        p = open(ROOT + "/web/js/48-pipeline.js", encoding="utf-8").read()
        i = p.index("function paintPipe(")
        body = p[i:p.index("\n}\n", i)]
        self.assertEqual(body.count("nowlRefresh(box)"), 2)
        self.assertLess(body.index("nowlRefresh(box)"), body.index("box._plw === h"))       # also on the skip / hold returns
        self.assertLess(body.index("box.innerHTML = h;"), body.rindex("nowlRefresh(box)"))  # and on the rebuilt nodes

    def test_parts_spell_the_line(self):
        """The spans of a line, tags removed, are its text: a style may place them, the default look reads as before."""
        rows = ["{state: 'think', cwd: '/w', nowl: {k: 'edit', n: 'Edit', g: '/w/a<b', t0: 990}}", "{state: 'think', cwd: '/w', nowl: {k: 'bash', n: 'Bash', g: '', t0: 990, t1: 995, ok: 1}}",
                "{state: 'think', cwd: '/w', nowl: {k: 'bash', n: 'Bash', g: 'x', t0: 990, t1: 995, ok: 0}}", "{state: 'think', cwd: '/w', nowl: {k: 'read', n: 'Read', g: '/w/a', t0: 990, t1: 995}}",
                "{state: 'tool', tool: 'Grep', ageSec: 25}", "{state: 'think', cwd: '/w', sub: [{busy: 1}, {busy: 1}], nowl: {k: 'agent', n: 'Agent', g: 'x', t0: 990}}"]
        got = run(SOLO + "console.log(JSON.stringify([" + ",".join(rows) + "].flatMap(x => [0, 1].map(b => { const d = nowlData(x, undefined, 1000, !!b); return [nowlInner(d).replace(/<[^>]*>/g, ''), esc(d.txt)]; }))));")
        self.assertEqual(len(got), 12)
        for a, b in got:
            self.assertEqual(a, b)
        self.assertEqual(got[4][0], "✗ Bash · x · 5s ago")

    def test_refresh_updates_line_and_open_rail_tip_in_place(self):
        dom = """
const HT = o => Object.defineProperty(o, 'innerHTML', {set(v){ this.textContent = v.replace(/<[^>]*>/g, ''); }});
const span = {dataset: {nlk: '/w\\ncc', nla: ''}, textContent: 'Edit · a.py', title: 'Edit · /w/a.py · Running'};
const sub = {dataset: {nlk: '/w\\ncc', nla: 'a1'}, textContent: 'Bash · Lint', title: ''};
const lost = {dataset: {nlk: '/gone\\ncc', nla: ''}, textContent: 'Read · x', title: 't'};
const dot = {dataset: {nlk: '/w\\ncc', pnlp: 'p', pnls: 'Working · Edit · a.py'}, getBoundingClientRect: () => ({right: 10, top: 0, height: 8})};
let TIP = {dataset: {k: '/w\\ncc'}, style: {}, innerHTML: 'stale', remove(){ TIP = null; }};
globalThis.document = {getElementById: () => TIP, querySelectorAll: () => [dot]};
const box = {querySelectorAll: q => q.indexOf('.plnow') >= 0 ? [span, sub, lost] : q.indexOf('.plnlrd') >= 0 ? [dot] : []};
[span, sub, lost].forEach(HT);
SESS = """ + self.S1 + """;
const snap = () => [span.textContent, span.title, sub.textContent, lost.textContent, dot.dataset.pnls, TIP && TIP.innerHTML];
Date.now = () => 1000000; nowlRefresh(box); const a = snap();
Date.now = () => 1005000; nowlRefresh(box); const b = snap();
dot.dataset.nlk = '/other\\ncc'; nowlRefresh(box);
console.log(JSON.stringify([a, b, TIP]));
"""
        fns = "\n".join(js_fn(n) for n in ("plNowTip", "plNowTipHide", "plNowTipShow", "plNowTipSync")) + "\n"
        a, b, tip = run(NOW + NL + fns + dom)
        self.assertEqual(a, ["Edit · a.py · 3s", "Edit · /w/a.py · Running · 3s", "Bash · Lint · 10s", "Read · x",
                             "Working · Edit · a.py · 3s", "<b>p</b><span>Working · Edit · a.py · 3s</span>"])
        self.assertEqual(b[0], "Edit · a.py · 8s")                         # elapsed ticks without a rebuild
        self.assertEqual(b[4], "Working · Edit · a.py · 8s")
        self.assertEqual(b[5], "<b>p</b><span>Working · Edit · a.py · 8s</span>")   # open rail label re-read, not the hover-start copy
        self.assertEqual(b[3], "Read · x")                                 # row gone: bare line kept, no guessed age
        self.assertIsNone(tip)                                             # its dot is gone: label dropped


if __name__ == "__main__":
    unittest.main()
