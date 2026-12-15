"""«Working now» live line (48ja nowlData/nowlTxt/nowlHtml) and its wiring into 48j plNowList (R1-R3).
Pure functions under node with stubs; the clock is a fixed `now` argument (NOW = 1000), no live files."""
import re
import shutil
import unittest

from tests._load import js_fn
from tests.test_pl_now_js import NOW, _const, run

STUB = """
function U(n, u){ return n + u; }
function AGO(t){ return t + ' ago'; }
"""
NL = (STUB + js_fn("ago") + "\n" + _const("NOWL_KIND", "48ja-now-line.js") + "\n" + _const("NOWL_END", "48ja-now-line.js") + "\n"
      + "\n".join(js_fn(n) for n in ("nowlWaiting", "nowlRel", "nowlData", "nowlTxt", "nowlHtml")) + "\n")
CLOCK = "Date.now = () => 1000000;\n"   # plNowList calls nowl* without `now`: pin the clock
SOLO = NL + _const("PLNOW_AGMAX", "48j-pipeline-now.js") + "\n"   # NOW already declares PLNOW_QUIET (same statement)
SECRET = "rm -rf /w/private-notes"


def line(x, aid="undefined"):
    return run(SOLO + "console.log(JSON.stringify(nowlHtml(" + x + ", " + aid + ", 1000)));")


def text(h):
    return re.sub(r"<[^>]+>", "", h).replace("&amp;", "&").replace("&lt;", "<").replace("&quot;", '"')


@unittest.skipUnless(shutil.which("node"), "node not installed")
class NowLine(unittest.TestCase):
    def test_r1_edit_path_relative_to_cwd_full_in_title(self):
        h = line("{state: 'tool', cwd: '/w/app', nowl: {k: 'edit', n: 'Edit', g: '/w/app/src/a.py', t0: 988}}")
        self.assertEqual(text(h), "Edit · src/a.py · 12s")
        self.assertIn('title="Edit · /w/app/src/a.py · Running · 12s"', h)
        self.assertIn('class="plnow plnow-run"', h)

    def test_r1_write_and_read_names(self):
        self.assertEqual(text(line("{state: 'tool', cwd: '/w', nowl: {k: 'edit', n: 'Write', g: '/w/b.md', t0: 990}}")), "Write · b.md · 10s")
        self.assertEqual(text(line("{state: 'tool', cwd: '/w', nowl: {k: 'read', n: 'Read', g: '/etc/hosts', t0: 1000}}")), "Read · /etc/hosts · 0s")

    def test_r1_bash_description(self):
        self.assertEqual(text(line("{state: 'tool', cwd: '/w', nowl: {k: 'bash', n: 'Bash', g: 'Run the tests', t0: 960}}")), "Bash · Run the tests · 40s")

    def test_r1_agent_waiting_on_main_subs(self):
        # main row counts hot subs whose par is empty; a quiet sub and a sub launched by another agent do not count
        x = ("{state: 'tool', cwd: '/w', nowl: {k: 'agent', n: 'Agent', g: 'x', t0: 900},"
             " sub: [{aid: 'a1', busy: 1}, {aid: 'a2', idle: 5}, {aid: 'a3', idle: 999}, {aid: 'a4', par: 'a1', idle: 1}]}")
        self.assertEqual(text(line(x)), "Waiting on 2 subagents · 1m")

    def test_r1_sub_row_line_and_waiting_on_its_children(self):
        x = ("{state: 'tool', cwd: '/w', nowa: {a1: {k: 'agent', n: 'Agent', t0: 990}, a2: {k: 'edit', n: 'Edit', g: '/w/c.js', t0: 995}},"
             " sub: [{aid: 'a1', busy: 1}, {aid: 'a4', par: 'a1', idle: 1}]}")
        self.assertEqual(text(line(x, "'a1'")), "Waiting on 1 subagents · 10s")
        self.assertEqual(text(line(x, "'a2'")), "Edit · c.js · 5s")
        self.assertEqual(line(x, "'zz'"), "")   # aid not in nowa: no line, never the main row's

    def test_r2_finished_ok_failed_and_age(self):
        ok = line("{state: 'think', cwd: '/w', nowl: {k: 'bash', n: 'Bash', g: 'Build', t0: 700, t1: 820, ok: 1}}")
        self.assertEqual(text(ok), "✓ Bash · Build · 3m ago")
        self.assertIn("plnow-ok", ok)
        self.assertIn("· ok ·", ok)
        bad = line("{state: 'think', cwd: '/w', nowl: {k: 'edit', n: 'Edit', g: '/w/a', t0: 990, t1: 995, ok: 0}}")
        self.assertEqual(text(bad), "✗ Edit · a · 5s ago")
        self.assertIn("plnow-fail", bad)
        self.assertIn("· failed ·", bad)

    def test_r2_unknown_outcome_and_time_are_not_zero(self):
        h = line("{state: 'think', cwd: '/w', nowl: {k: 'bash', n: 'Bash', g: 'Build', t1: 990}}")
        self.assertEqual(text(h), "Bash · Build · 10s ago")   # no ok field: neither ✓ nor ✗
        self.assertEqual(text(line("{state: 'tool', cwd: '/w', nowl: {k: 'bash', n: 'Bash', g: 'Build'}}")), "Bash · Build")   # no t0: no «0s»

    def test_r2_turn_ended_no_line(self):
        for st in ("wait", "done", "abort", "gone"):
            self.assertEqual(line("{state: '" + st + "', cwd: '/w', nowl: {k: 'bash', n: 'Bash', g: 'B', t0: 990, t1: 995, ok: 1}}"), "", st)

    def test_r1_no_data_no_line_and_fallback(self):
        self.assertEqual(line("{state: 'think', cwd: '/w'}"), "")
        self.assertEqual(line("{state: 'tool', cwd: '/w'}"), "")
        self.assertEqual(text(line("{state: 'tool', cwd: '/w', tool: 'shell', ageSec: 7}")), "shell · 7s")   # other CLIs / no hook

    def test_r3_hostile_target_escaped(self):
        h = line("{state: 'tool', cwd: '/w', nowl: {k: 'bash', n: 'Bash', g: '<img src=x onerror=alert(1)>\\nline2', t0: 990}}")
        self.assertNotIn("<img", h)
        self.assertIn("&lt;img src=x onerror=alert(1)> line2", h)   # newline folded: one line

    def test_r3_unread_fields_never_rendered(self):
        x = ("{state: 'tool', cwd: '/w', cmd: '" + SECRET + "', targ: '" + SECRET + "', msg: '" + SECRET + "',"
             " nowl: {k: 'bash', n: 'Bash', g: 'Clean build', t0: 990, cmd: '" + SECRET + "', input: {command: '" + SECRET + "'}}}")
        h = line(x)
        self.assertEqual(text(h), "Bash · Clean build · 10s")
        self.assertNotIn("private-notes", h)

    def test_r1_wired_into_card_sub_row_and_rail(self):
        S = ("[{state: 'tool', sid: 's1', cwd: '/w', plat: 'cc', project: 'p', nowl: {k: 'edit', n: 'Edit', g: '/w/a.py', t0: 997},"
             " cmd: '" + SECRET + "', nowa: {a1: {k: 'bash', n: 'Bash', g: 'Lint', t0: 997, cmd: '" + SECRET + "'}},"
             " sub: [{aid: 'a1', busy: 1, lab: 'impl: do it'}, {aid: 'a2', busy: 1, lab: 'rev: look'}]}]")
        h = run(NOW + NL + CLOCK + "console.log(JSON.stringify(plNowList(" + S + ")));")
        i = h.index('class="plnli')
        card = h[i:h.index("</button>", i)]
        self.assertRegex(card, r'<span class="plnow plnow-run" title="[^"]*">Edit · a\.py · 3s</span>$')
        self.assertRegex(card, r'aria-label="p · Working · [^"]*Edit · a\.py · 3s"')
        subs = re.findall(r'<button type=button class="plnagr[^>]*>.*?</button>', h)
        self.assertEqual(len(subs), 2)
        self.assertIn(">Bash · Lint · ", subs[0])
        self.assertNotIn("plnow", subs[1])                           # a2 not in nowa
        self.assertEqual(h.count("<button"), 4)                     # fold + card + 2 subs: no new focusable element
        self.assertNotIn("private-notes", h)
        r = run(NOW + NL + CLOCK + "LS['sidereus.plnowc'] = '1'; console.log(JSON.stringify(plNowList(" + S + ")));")
        self.assertRegex(r, r'data-pnls="Working · [^"]*Edit · a\.py · 3s"')
        self.assertNotIn("private-notes", r)

    def test_r1_list_unchanged_without_line_module(self):
        h = run(NOW + "console.log(JSON.stringify(plNowList([{state: 'tool', sid: 's1', cwd: '/w', project: 'p', nowl: {k: 'bash', n: 'Bash', g: 'X', t0: 1}}])));")
        self.assertNotIn("plnow", h)   # typeof guard: harnesses that load plNowList alone


if __name__ == "__main__":
    unittest.main()
