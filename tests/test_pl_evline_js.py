"""48d plEvLine: a stage card names the newest gate run inside its window (metadata only)."""
import json
import subprocess
import unittest

from tests._i18n_js import i18n_prelude
from tests._load import js_fn
from tests._node import node_e


def _ev(rows, L, commits=None):
    call = "plEvLine(%s, %s)" % (json.dumps(rows), json.dumps(L)) if commits is None else "plEvLine(%s, %s, %s)" % (json.dumps(rows), json.dumps(L), json.dumps(commits))
    src = (i18n_prelude("'ko'", ("T", "TV", "U")) + "const esc = s => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/\"/g, '&quot;');\n"
           + js_fn("plEvLine") + "\nconsole.log(JSON.stringify(%s))" % call)
    return json.loads(subprocess.run(node_e(src), capture_output=True, text=True, check=True, encoding="utf-8").stdout)


PASS = {"ts": 1000, "rc": 0, "steps": [{"name": "tests", "rc": 0, "n": 2908, "failed": 0}],
        "screen": [{"ok": True}, {"ok": True}]}
FAIL = {"ts": 900, "rc": 1, "steps": [{"name": "py_compile", "rc": 0, "n": 9}, {"name": "tests", "rc": 1, "n": 912, "failed": 3}]}


KEY, OTHER = "a" * 12, "b" * 12
OWN = dict(PASS, gk=[KEY])
PRE_GATE = (i18n_prelude("'en'", ("T", "TV", "U")) + "const esc = s => String(s);\nconst plAgLab = a => a.lab;\nconst PLEV = {};\n"
            + "\n".join(js_fn(n) for n in ("plTk", "plAgLabs", "plPass", "plEvCommits", "plEvPasses", "plEvGate", "plEvLine")) + "\n")


def _node(src):
    r = subprocess.run(node_e(src), capture_output=True, text=True, encoding="utf-8")
    if r.returncode:
        raise AssertionError(r.stderr)
    return json.loads(r.stdout)


def _card(cases, entry=None):
    """What a card shows per case {rows, L, name, title, pr, pass, ...cache fields}: the real plEvGate + plEvLine on a filled cache."""
    base = {"rows": [], "cms": [], "gate": [], "since": 0, "gat": 5000,
            "gates": {"p": {"Verify": KEY, "Lint": OTHER}, "q": {"Verify": OTHER}}}
    src = (PRE_GATE + "function plEvRows(){}\nconst out = [];\nfor(const c of %s){ PLEV['/r'] = Object.assign(%s, c.c || {});"
           " const L = c.pass === undefined ? c.L : Object.assign({}, c.L, plPass(c.L, c.pass)), g = plEvGate('/r', c.name, c.title, c.pr === undefined ? {stages: {[c.title]: {}}} : c.pr);"
           " out.push(plEvLine(g.rows, L, [], true, g)); }\nconsole.log(JSON.stringify(out));"
           % (json.dumps([dict({"name": "p", "title": "Verify"}, **c) for c in cases]), json.dumps(dict(base, **(entry or {})))))
    return _node(src)


W = {"st": "done", "w0": 950, "w1": 990, "ag": []}
NR = "gate result not recorded"
AGAIN = "the exit code of that run was not recorded"


def _twin(rows, a, b, **c):
    """Cards of «A» and «B», which declare the same gate: plrun rows a, b -> [A, B] (+ A's earlier pass 0 when it has one)."""
    def L(v):
        return dict({"st": v["o"], "w0": v["t0"], "w1": v["t1"], "ag": []}, **{k: v[k] for k in ("k", "p0", "ps") if k in v})
    e = {"gates": {"p": {"A": KEY, "B": KEY, "C": OTHER}}, "gate": rows}
    pr = {"stages": {"A": a, "B": b}}
    return _card([{"title": t, "L": L(v), "pr": pr, "c": dict(e, **c)} for t, v in (("A", a), ("B", b))] + ([{"title": "A", "L": L(a), "pr": pr, "pass": 0, "c": dict(e, **c)}] if a.get("ps") else []))


def _w(h):
    return "PASS" if "gate PASS" in h else "FAIL" if "gate FAIL" in h else "NR" if NR in h else h


class OwnGate(unittest.TestCase):
    def test_only_own_gate(self):
        foreign = {"gate": [dict(PASS, gk=[OTHER]), dict(FAIL, ts=960, gk=[OTHER])], "rows": [PASS, FAIL]}
        own = {"gate": [dict(FAIL, ts=1001, gk=[OTHER]), OWN]}
        red = {"gate": [OWN, dict(FAIL, ts=980, mode="full", gk=[OTHER, KEY])]}
        a, b, nogate, shown, fail, other_pl = _card([
            {"c": foreign, "L": W}, {"c": foreign, "L": dict(W, st="run")}, {"c": dict(foreign, gates={"p": {}}), "L": W},
            {"c": own, "L": W}, {"c": red, "L": dict(W, w1=930, w0=900)}, {"c": {"gate": [OWN]}, "name": "q", "L": W}])
        self.assertIn(NR, a)
        for h in (a, b, nogate, other_pl):
            self.assertNotIn("gate PASS", h)
            self.assertNotIn("gate FAIL", h)
        self.assertEqual((b, nogate), ("", ""))
        self.assertIn("gate PASS · 2908 tests", shown)
        self.assertNotIn("plevnr", shown)
        self.assertIn("gate FAIL", fail)
        self.assertIn('data-plevf="full|980"', fail)

    def test_gate_row_without_exit_code(self):
        rows = [{"kind": "gate", "ts": 980, "res": r, "head": "abc1234", "gk": [KEY]} for r in ("pass", "fail")]
        ok, ng = _card([{"c": {"gate": [r]}, "L": W} for r in rows])
        self.assertEqual(ok, '<div class="plev" title="head abc1234">gate PASS</div>')
        self.assertEqual(ng, '<div class="plev plevng" title="head abc1234">gate FAIL</div>')   # no link: the report has no incident for it

    def test_not_recorded(self):
        two = dict(W, k=2, p0=950, w0=850, w1=990, ps=[{"a": 850, "b": 940, "s": "back"}])
        hs = _card([{"L": dict(W, st=s)} for s in ("done", "fail", "back")] + [
            {"c": {"gate": [OWN]}, "L": two, "pass": 0}, {"c": {"gate": [dict(FAIL, gk=[KEY])]}, "L": two}, {"c": {"since": 900}, "L": W},
            {"L": W, "pr": {"end": 995, "stages": {"Verify": {"guess": True}}}}])
        for h in hs:
            self.assertIn(">" + NR + "<", h)
            self.assertIn('class="plev plevnr"', h)
            self.assertNotIn("plevng", h)
            self.assertIn("It counts neither as a pass nor as a failure.", h)

    def test_two_stages_with_the_same_gate(self):
        # F5 (R1): a result belongs to the stage that was on when it came; the slack of one stage never reaches the other
        g = lambda ts, res: {"kind": "gate", "ts": ts, "res": res, "head": "", "gk": [KEY]}
        a, b = {"o": "done", "t0": 950, "t1": 990}, {"o": "done", "t0": 995.6, "t1": 1040}
        for rows, a1, b1, want in (
                ([g(1030, "fail"), g(980, "pass")], a, b, ["PASS", "FAIL"]),
                ([g(1030, "pass")], a, b, ["NR", "PASS"]),
                ([g(994, "pass")], a, b, ["PASS", "NR"]),                                       # A's late pass: not in B's lead-in
                ([g(995, "pass")], a, b, ["NR", "PASS"]),                                       # rows are whole seconds: split at floor(start)
                ([g(989, "pass")], a, dict(b, t0=990), ["PASS", "NR"]),                         # B begins as A ends: A keeps its last second
                ([g(1030, "fail"), g(980, "pass")], a, dict(b, o="run"), ["PASS", "FAIL"]),
                ([g(1030, "fail")], a, dict(b, t0=985), ["FAIL", "FAIL"]),                      # overlap: each keeps its plain window
                ([g(1030, "fail")], a, dict(b, o="skip"), ["FAIL", ""]),                        # a skipped stage ran no gate
                ([g(994, "pass")], dict(a, t0=800, t1=900), b, ["NR", "PASS"]),                 # A was long over: B's lead-in is B's
                # A, B, A again: three windows, three results
                ([g(1060, "pass"), g(1030, "fail"), g(980, "pass")], {"o": "done", "t0": 950, "t1": 1070, "k": 2, "p0": 1050, "ps": [{"a": 950, "b": 990, "s": "back"}]}, b, ["PASS", "FAIL", "PASS"])):
            self.assertEqual([_w(h) for h in _twin(rows, a1, b1)], want, (rows, a1, b1))
        # Controls: a stage with another gate, one that never started and the stage itself cap nothing
        L = {"st": "done", "w0": 950, "w1": 990, "ag": []}
        pr = {"stages": {"A": a, "C": b}}
        e = {"gates": {"p": {"A": KEY, "B": KEY, "C": OTHER}}, "gate": [g(1030, "fail")]}
        self.assertEqual([_w(h) for h in _card([{"title": "A", "L": L, "pr": pr, "c": e}])], ["FAIL"])

    def test_lost_exit_code_after_the_result(self):
        # F7: a later run that says the opposite makes the older result stale (R1 no gate word, R2 not recorded); it is never a result itself
        g = lambda ts, res, k=KEY: {"kind": "gate", "ts": ts, "res": res, "head": "", "gk": [k]}
        x = lambda ts, res, k=KEY: {"ts": ts, "res": res, "gk": [k]}
        red = dict(FAIL, ts=960, gk=[KEY])
        on, two = dict(W, st="run"), dict(W, k=2, p0=970, ps=[{"a": 950, "b": 965, "s": "back"}])
        cases = [([g(960, "pass")], [x(980, "fail")], W, "NR"), ([red], [x(980, "pass")], W, "NR"), ([g(960, "fail")], [x(980, "pass"), x(970, "fail")], W, "NR"),
                 ([g(960, "pass")], [x(980, "fail")], dict(W, st="fail"), "NR"),
                 ([g(960, "pass")], [x(980, "pass"), x(970, "fail")], W, "PASS"), ([red], [x(980, "fail")], W, "FAIL"),      # the newest says the same
                 ([g(980, "pass")], [x(970, "fail")], W, "PASS"), ([g(980, "pass")], [x(980, "fail")], W, "PASS"),          # not later
                 ([g(960, "pass")], [x(991, "fail")], W, "PASS"), ([g(992, "pass")], [x(980, "fail")], W, "PASS"),          # no slack after the stage
                 ([g(960, "pass")], [x(980, "fail", OTHER)], W, "PASS"), ([g(960, "pass")], [x(960, "fail")], two, "NR"),   # another gate; an earlier pass
                 ([g(960, "pass")], [x(980, "fail")], on, ""), ([], [x(980, "fail")], on, ""), ([], [x(980, "fail")], W, "NR")]
        hs = _card([{"c": {"gate": a, "again": b}, "L": L} for a, b, L, _w1 in cases])
        for c, h in zip(cases, hs):
            self.assertEqual(_w(h), c[3], c)
            self.assertNotIn("data-plevf" if c[3] != "FAIL" else "plevnr", h)
        self.assertEqual([AGAIN in h for h in hs], [True] * 4 + [False] * (len(hs) - 4))
        # A cut or an older fetch: no word about a result that may still come, and a window before the last cut is no obstacle
        h = _card([{"c": {"gate": [g(960, "pass")], "again": [x(980, "fail")], **c}, "L": W} for c in ({"gat": 1040}, {"since": 955})])
        self.assertEqual([_w(v) for v in h], ["", "NR"])
        # The next stage's rerun of the same gate says nothing about this one
        a, b = {"o": "done", "t0": 950, "t1": 990}, {"o": "done", "t0": 990, "t1": 1040}
        self.assertEqual([_w(v) for v in _twin([g(960, "pass")], a, b, again=[x(990, "fail")])], ["PASS", "NR"])

    def test_not_recorded_keeps_the_commit(self):
        src = PRE_GATE + "console.log(JSON.stringify(plEvLine([], %s, [{h: 'abcdef1234', ct: 981}], false, {want: 'k', at: 5000})));" % json.dumps(dict(W, cm=[980]))
        h = _node(src)
        self.assertIn(NR + " · <span class=plevc", h)
        self.assertIn("commit abcdef1<", h)

    def test_not_recorded_stays_silent(self):
        run = {"stages": {"Verify": {"guess": True}}}
        cases = [{"L": dict(W, st=s)} for s in ("run", "wait", "hold", "skip")] + [
            {"L": dict(W, cut=1)}, {"L": dict(W, w0=0)}, {"L": W, "title": "Design"}, {"L": W, "name": "nope"}, {"L": W, "title": "constructor"}, {"L": W, "name": "constructor"},
            {"L": W, "title": "__proto__"}, {"L": W, "c": {"since": 945}}, {"L": W, "c": {"since": 970}}, {"L": W, "c": {"gat": 1050}}, {"L": W, "c": {"gat": 0}},
            {"L": W, "pr": run}, {"L": W, "pr": dict(run, end=995, rest=True)}, {"L": W, "pr": None}, {"L": W, "c": {"gates": {}}},
            {"L": dict(W, k=2, p0=950, w0=850, ps=[{"a": 850, "b": 940, "s": "run"}]), "pass": 0}]
        for c, h in zip(cases, _card(cases)):
            self.assertEqual(h, "", c)

    def test_fetch_state(self):
        # A reply asked for before the window closed says nothing about its end; a failed fetch leaves the last answer and its time
        src = (PRE_GATE + "const PLEV_TTL = 20000; let CLK = 1040000, NEXT; Date.now = () => CLK;\nconst fetch = () => NEXT;\n" + js_fn("plEvRows") + """
const ok = b => Promise.resolve({ json: () => Promise.resolve(b) }), tick = () => new Promise(r => setTimeout(r, 0));
const L = %s, out = [], pr = { stages: { Verify: {} } };
const show = () => { const g = plEvGate('/r', 'p', 'Verify', pr); return plEvLine(g.rows, L, [], false, g); };
const step = async (ms, next) => { CLK += ms; NEXT = next; show(); CLK += 15000; await tick(); out.push([show(), PLEV['/r'].gat]); };
(async () => {
  const body = { ok: true, evidence: [], commits: [], gates: { p: { Verify: '%s' } }, gate: [], gate_rerun: [{ ts: 1, res: 'pass', gk: ['x'] }], gate_since: 0 };
  await step(0, ok(body));                                  // asked at 1040, answered at 1055: the window is open until 1050
  await step(21000, Promise.reject(new Error('down')));
  await step(21000, ok({ ok: false, msg: 'unknown project' }));
  await step(21000, ok(body));
  out.push(PLEV['/r'].again.length);
  console.log(JSON.stringify(out));
})();""" % (json.dumps(W), KEY))
        out = _node(src)
        self.assertEqual(out.pop(), 1)
        self.assertEqual([h != "" for h, _t in out], [False, False, False, True])
        self.assertEqual([t for _h, t in out[:3]], [1040, 1040, 1040])

    def test_run_line_takes_every_gate_of_its_pipeline(self):
        src = PRE_GATE + "function plEvRows(){} PLEV['/r'] = {gate: %s, gates: {p: {A: 'k1', B: 'k2'}}}; PLEV['/r'].again = [{ts: 9, res: 'fail', gk: ['k1']}]; const g = plEvGate('/r', 'p'); console.log(JSON.stringify([g.rows.map(r => r.ts), g.again, g.want, plEvGate('/r', 'x').rows, plEvGate('', 'p').rows]));" % (
            json.dumps([{"ts": 3, "gk": ["k3"]}, {"ts": 2, "gk": ["k2"]}, {"ts": 1, "gk": ["k1"]}, {"ts": 0}]))
        self.assertEqual(_node(src), [[2, 1], [], "", [], []])


class EvLine(unittest.TestCase):
    def test_pass_in_window(self):
        h = _ev([PASS, FAIL], {"w0": 950, "w1": 990})
        self.assertIn("게이트 PASS · 테스트 2908 · 화면 2/2", h)
        self.assertNotIn("plevng", h)

    def test_fail_names_first_bad_step(self):
        h = _ev([PASS, FAIL], {"w0": 850, "w1": 920})
        self.assertIn("게이트 FAIL · tests 실패 3/912", h)
        self.assertIn("plevng", h)

    def test_outside_window_or_no_window(self):
        self.assertEqual(_ev([PASS], {"w0": 2000, "w1": 2100}), "")
        self.assertEqual(_ev([PASS], {"w0": 0, "w1": 0}), "")

    def test_latest_pass_window(self):
        # second pass starts at 950: the first pass's FAIL (ts 900) must not show; rows are newest first
        h = _ev([PASS, FAIL], {"w0": 850, "w1": 1010, "k": 2, "p0": 950})
        self.assertIn("게이트 PASS", h)
        self.assertEqual(_ev([FAIL], {"w0": 850, "w1": 1010, "k": 2, "p0": 950}), "")

    def test_earlier_pass_window(self):
        # pass 1 (850..940) failed its gate, the latest pass (950..) passed: each window shows its own result
        src = (i18n_prelude("'ko'", ("T", "TV", "U")) + "const esc = s => String(s);\nconst plAgLab = a => a.lab;\n" + js_fn("plAgLabs") + "\n" + js_fn("plPass")
               + "\n" + js_fn("plEvLine") + "\nconst L = %s;\nconsole.log(JSON.stringify([plEvLine(%s, Object.assign({}, L, plPass(L, 0))), plEvLine(%s, L)]))"
               % (json.dumps({"w0": 850, "w1": 1010, "k": 2, "p0": 950, "ag": [], "ps": [{"a": 850, "b": 940, "s": "back"}]}), json.dumps([PASS, FAIL]), json.dumps([PASS, FAIL])))
        one, latest = json.loads(subprocess.run(node_e(src), capture_output=True, text=True, check=True, encoding="utf-8").stdout)
        self.assertIn("게이트 FAIL", one)
        self.assertIn("게이트 PASS", latest)

    def test_step_name_escaped(self):
        bad = {"ts": 10, "rc": 1, "steps": [{"name": "<b>x", "rc": 2}]}
        h = _ev([bad], {"w0": 5, "w1": 20})
        self.assertIn("&lt;b&gt;x rc=2", h)
        self.assertNotIn("<b>x", h)


    def test_pass_counts_and_tooltip(self):
        h = _ev([PASS], {"w0": 950, "w1": 990}, [])
        self.assertIn(">게이트 PASS · 테스트 2908 · 화면 2/2<", h)
        self.assertIn("tests rc=0 n=2908 failed=0", h)

    def test_gate_without_tests_says_so(self):
        r = {"ts": 100, "rc": 0, "steps": [{"name": "test", "rc": 0, "n": 0, "failed": 0, "secs": 1, "zero": True}]}
        h = _ev([r], {"w0": 90, "w1": 110}, [])
        self.assertIn(">게이트 PASS · 실행된 테스트 없음<", h)
        self.assertNotIn("plevng", h)
        r["steps"][0].pop("zero")
        self.assertIn(">게이트 PASS<", _ev([r], {"w0": 90, "w1": 110}, []))

    def test_failed_tests_under_exit_0_are_named(self):
        for name in ("test", "tests"):
            for st in ({"n": 5, "failed": 1}, {"n": 0, "failed": 0, "res": "fail"}):
                h = _ev([{"ts": 100, "rc": 0, "steps": [dict({"name": name, "rc": 0, "secs": 1}, **st)]}], {"w0": 90, "w1": 110}, [])
                self.assertIn(">게이트 PASS · 종료 코드 0, 실패한 테스트 있음", h)
                self.assertNotIn("plevng", h)
        for st in ({"name": "tests", "n": 5, "failed": 0}, {"name": "perf", "n": 5, "failed": 1}):
            self.assertNotIn("종료 코드 0", _ev([{"ts": 100, "rc": 0, "steps": [dict(st, rc=0)]}], {"w0": 90, "w1": 110}, []))

    def test_fail_screen_first_bad_plus_more(self):
        r = {"ts": 100, "rc": 1, "head": "abc1234", "steps": [{"name": "tests", "rc": 0, "n": 5}, {"name": "screen", "rc": 1, "n": 6, "failed": 2}],
             "screen": [{"w": 900, "lang": "ko", "ok": True}, {"w": 1100, "lang": "ko", "ok": False}, {"w": 1440, "lang": "en", "ok": False}]}
        h = _ev([r], {"w0": 90, "w1": 110})
        self.assertIn(">게이트 FAIL · 화면 1100-ko +1<", h)
        self.assertIn("plevng", h)
        self.assertIn("head abc1234", h)

    def test_fail_tests_f_of_n(self):
        self.assertIn(">게이트 FAIL · tests 실패 3/912<", _ev([FAIL], {"w0": 850, "w1": 920}, []))

    def test_commit_appended_and_commit_only(self):
        cms = [{"h": "0123456789ab", "ct": 1100}, {"h": "fedcba9", "ct": 500}]
        h = _ev([PASS], {"w0": 950, "w1": 990, "cm": [980.5]}, cms)
        self.assertIn("화면 2/2 · <span class=plevc ", h)
        self.assertIn(">커밋 0123456</span>", h)
        self.assertIn("커밋 0123456789ab", h)   # full hash in the tooltip
        # the commit segment explains itself: title + aria-label with the full hash
        self.assertIn('title="이 단계에서 만든 커밋: 0123456789ab" aria-label="이 단계에서 만든 커밋: 0123456789ab"', h)
        only = _ev([], {"w0": 400, "w1": 600, "cm": [499.0]}, cms)
        self.assertIn(">커밋 fedcba9<", only)
        self.assertNotIn("plevng", only)

    def test_commit_outside_window_ignored(self):
        cms = [{"h": "0123456", "ct": 1300}, {"h": "fedcba9", "ct": 970}]
        self.assertEqual(_ev([], {"w0": 950, "w1": 990, "cm": [980]}, cms), "")   # 1300 > cm+300, 970 < cm-2
        self.assertNotIn("커밋", _ev([PASS], {"w0": 950, "w1": 990, "cm": [980]}, cms))

    def test_commit_closest_not_newest(self):
        cms = [{"h": "bbbbbbb", "ct": 1200}, {"h": "aaaaaaa", "ct": 1010}]   # newest first, both within cm+300
        self.assertIn(">커밋 aaaaaaa<", _ev([], {"w0": 950, "w1": 1100, "cm": [1000]}, cms))

    def test_no_rows_empty(self):
        self.assertEqual(_ev([], {"w0": 950, "w1": 990}, []), "")
        self.assertEqual(_ev([], {"w0": 950, "w1": 990, "cm": [960]}), "")

    def test_two_arg_call_unchanged(self):
        L = {"w0": 950, "w1": 990, "cm": [980]}
        self.assertEqual(_ev([PASS], L), _ev([PASS], {"w0": 950, "w1": 990}, []))


if __name__ == "__main__":
    unittest.main()
