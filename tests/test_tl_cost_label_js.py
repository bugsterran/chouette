"""Timeline drawer «Cost» row: the this-window token label says it covers all accounts, and its tooltip says the status
bar «5h used» counts the primary account only. The tkTxt line from 76-timeline-drawer.js runs with the real dictionaries."""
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
with open(os.path.join(ROOT, "web", "js", "76-timeline-drawer.js"), encoding="utf-8") as fh:
    SRC = fh.read()
LINE = re.search(r"^ *const tkTxt = .*$", SRC, re.M).group(0)


def run(lang):
    js = (i18n_prelude(json.dumps(lang), ("T",))
          + "const esc = s => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/\"/g, '&quot;');"
          + "const fmtTok = n => String(n), cl = '', cc = 1200, xs = '';"
          + "const out = [];"
          + "{ const _w = 1200, pk = '';\n" + LINE + "\nout.push(tkTxt); }"
          + "{ const _w = null, pk = '';\n" + LINE + "\nout.push(tkTxt); }"
          + "process.stdout.write(JSON.stringify(out));")
    r = subprocess.run(node_e(js), capture_output=True, text=True, timeout=20, encoding="utf-8")
    if r.returncode != 0:
        raise AssertionError(r.stderr)
    return json.loads(r.stdout)


@unittest.skipUnless(shutil.which("node"), "node not installed")
class TlCostLabel(unittest.TestCase):
    def test_en(self):
        w, nw = run("en")
        self.assertEqual(w, '<span title="The status bar «5h used» counts the primary account only">'
                            'this-window tokens · all accounts</span> 1200')
        self.assertEqual(nw, "tokens 1200")    # no window measured: plain total, no account claim

    def test_ko(self):
        w, _ = run("ko")
        self.assertEqual(w, '<span title="상태바 «5h 사용»은 주 계정만 셉니다">이번 창 토큰 · 모든 계정</span> 1200')


DONE, FAIL = {"o": "done", "t0": 1100, "t1": 1200}, {"o": "fail", "t0": 1100, "t1": 1200}


def _past(rid, cur="B", stages=None, **kw):
    return dict({"rid": rid, "t0": rid, "t1": rid + 100, "end": rid + 100, "cur": cur, "stop": 0, "stages": stages or {"A": DONE, "B": DONE}}, **kw)


def _node(fns, body):
    js = (i18n_prelude('"en"', ("T", "TV")) + "const esc = s => String(s), ago = s => s + 's', AGO = s => s + ' ago', plgShow = t => t;"
          "const DEFS = {chg: ['A', 'B']}, visitDefs = (p, n) => DEFS[n] || null;\n" + "\n".join(js_fn(n) for n in ("visitVerdict",) + fns) + "\n" + body)
    r = subprocess.run(node_e(js), capture_output=True, text=True, timeout=20, encoding="utf-8")
    if r.returncode != 0:
        raise AssertionError(r.stderr)
    return json.loads(r.stdout)


@unittest.skipUnless(shutil.which("node"), "node not installed")
class TlRunVerdicts(unittest.TestCase):
    def test_p6_summary_ticks_only_proven_runs(self):
        run = lambda **kw: dict({"name": "chg", "t0": 1100, "end": 1500, "stop": 0, "cur": "B", "stages": {"A": DONE, "B": DONE}}, **kw)
        base = [run(), run(stages={"A": DONE, "B": FAIL}), run(cur="A", stages={"A": DONE})]
        more = [run(end=0), run(rest=True), run(name="nodef"), run(past=[_past(1050, stop=None)])]   # open, resting, no definition, stop not recorded
        out = _node(("tlSumWork",), "let SESS = []; const plEvRows = () => [], plEvCommits = () => [], tlLiveOf = () => null;"
                    "const go = rs => { SESS = [{cwd: '/w', plrun: rs}]; const w = tlSumWork([{cwd: '/w'}], 1000, 2000); return [w.ok, w.bad, w.fin, w.n]; };"
                    "process.stdout.write(JSON.stringify([go(%s), go(%s)]));" % (json.dumps(base), json.dumps(more)))
        self.assertEqual(out, [[1, 1, 1, 3], [1, 0, 2, 5]])
        self.assertIn("(w.fin ? ' · ' + T('Ended') + ' ' + w.fin : '')", SRC)

    def test_p4_past_runs_are_listed_once(self):
        past = [_past(1300), _past(1250, stop=None), _past(1200, stages={"A": DONE, "B": FAIL}), _past(500)]   # the last is before the window
        row = {"name": "chg", "proj": "/w", "rid": 1600, "t0": 1600, "t1": 1800, "end": 0, "cur": "A", "stop": 0,
               "stages": {"A": {"o": "run", "t0": 1600}}, "past": past + [_past(1600)]}
        out = _node(("tlPlRun", "plPrLive", "tlPlEnd", "tlPlSt"), "const TLPL_MAX = 3, SESS = [{sid: 's', plrun: [%s]}, {sid: 's', plrun: [%s]}];"
                    "const tlPlOne = (o, fin) => ({sid: o.sid, pr: o.r, proj: o.r.proj, name: o.r.name, titles: Object.keys(o.r.stages), fin, past: !!o.past, now: 2000,"
                    " lt: Object.fromEntries(Object.entries(o.r.stages).map(([t, s]) => [t, {st: s.o}]))});"
                    "const pl = tlPlRun({items: [{sid: 's'}]}, {t0: 1000, now: 2000});"
                    "process.stdout.write(JSON.stringify([pl.runs.map(r => r.pr.rid), pl.ended.map(r => [r.pr.rid, r.name, tlPlEnd(r, 'B', true)]), pl.st, tlPlEnd(pl.ended[1], 'B')]));"
                    % (json.dumps(row), json.dumps(row)))
        self.assertEqual(out[0], [1600])
        self.assertEqual(out[1], [[1300, "chg", "ok"], [1250, "chg", "end"], [1200, "chg", "fail"]])   # stop not recorded = not a pass
        self.assertEqual(out[2], "run")   # a replaced run's failure does not colour the row
        self.assertIn("<strong>Ended</strong>", out[3])


if __name__ == "__main__":
    unittest.main()
