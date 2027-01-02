"""Harness «Gate runs» rows whose exit code was lost (web/js/47b hnRunRow): counts, «read from summary», unknown is never PASS/FAIL/red."""
import json
import os
import subprocess
import unittest

from tests._load import ROOT
from tests import test_harness_js as thj   # module import: its classes must not be collected twice


def _run(res="pass", src="sum", n=5, failed=0, skip=2, **kw):
    d = {"kind": "run", "ts": 1790000000, "mode": "hook-test", "head": "abcdef0123", "dirty": None, "res": res, "src": src,
         "steps": [{"name": "test", "n": n, "failed": failed, "skip": skip, "secs": None}]}
    d.update(kw)
    return d


def _res(rows, lang="en"):
    return thj._js("LANG = %s; console.log(JSON.stringify(hnRes(%s, true)))" % (json.dumps(lang), json.dumps(rows)))


class RunRows(unittest.TestCase):
    def test_node_check(self):
        subprocess.run(["node", "--check", os.path.join(ROOT, "web", "js", "06-i18n-zzzv-evrun.js")], check=True)

    def test_run_rows(self):
        h = _res([_run("fail", n=7, failed=2)])
        self.assertIn('class="hnrun hnng"', h)
        self.assertIn('class="hnpf hnng">FAIL', h)
        self.assertIn('class="hnstp hnng">5 passed · 2 failed · 2 skipped<', h)
        self.assertIn(">read from summary</em>", h)
        self.assertIn(">abcdef01</code>", h)
        h = _res([_run()])
        self.assertIn('class="hnpf hnok">PASS', h)
        self.assertIn("5 passed · 0 failed · 2 skipped", h)
        self.assertNotIn("hnng", h)
        self.assertNotIn("changes not checked", h)
        ko = _res([_run("fail", n=7, failed=2)], "ko")
        self.assertIn("요약에서 읽음", ko)
        self.assertIn("통과 5 · 실패 2 · 건너뜀 2", ko)

    def test_unknown_is_neither_pass_nor_fail(self):
        for r in (_run("unknown", "none", None, None, None), _run("unknown", n=5), _run(None), _run("constructor"), _run("PASS"),
                  {"kind": "run"}, _run("unknown", steps=None)):
            h = _res([r])
            self.assertIn("ran, result unknown", h)
            for bad in ("PASS", "FAIL", "hnng", "hnok", "hnpf", "passed", "read from summary", "changes not checked"):
                self.assertNotIn(bad, h, r)
        self.assertIn("돌렸음, 결과 모름", _res([_run("unknown", "none")], "ko"))

    def test_unknown_counts_are_left_out(self):
        h = _res([_run("fail", n=None, failed=3, skip=None)])
        self.assertIn(">3 failed<", h)
        self.assertNotIn("passed", h)
        self.assertNotIn("skipped", h)
        self.assertNotIn("undefined", _res([_run("pass", steps=[])]))

    def test_values_escaped(self):
        x = '"><img onerror=1>'
        for r in (_run(mode=x, head=x, src=x, ts=x, repo=x), _run("pass", n=x, failed=x, skip=x), _run(x)):
            self.assertNotIn("<img", _res([r]))

    def test_check_row_keeps_its_look(self):
        r = {"kind": "check", "ts": 1790000000, "mode": "fast", "head": "abc1234", "dirty": None, "rc": 1,
             "steps": [{"name": "tests", "rc": 1, "n": 4, "failed": 1, "secs": 2, "skip": 3}]}
        h = _res([r])
        self.assertIn("changes not checked", h)
        self.assertIn("tests rc=1 · failed 1/4 · 3 skipped · 2s", h)
        self.assertNotIn("skipped", _res([dict(r, steps=[dict(r["steps"][0], skip=0)])]))

    def test_run_without_tests_is_not_a_pass(self):
        st = {"name": "test", "rc": 0, "n": 0, "failed": 0, "secs": 2, "skip": 3, "zero": True}
        r = {"kind": "check", "ts": 1790000000, "mode": "hook-test", "head": "abc1234", "dirty": False, "rc": 0, "steps": [st]}
        h = _res([r])
        self.assertIn(">no tests ran<", h)
        for bad in ("PASS", "FAIL", "hnng", "hnpf"):
            self.assertNotIn(bad, h)
        self.assertIn(">실행된 테스트 없음<", _res([r], "ko"))
        self.assertIn("PASS", _res([dict(r, steps=[dict(st, zero=x)]) for x in (1, "true")]))
        old = _res([dict(r, steps=[{k: v for k, v in st.items() if k != "zero"}])])   # passed, count not known
        self.assertIn('class="hnpf hnok">PASS', old)
        self.assertNotIn("no tests ran", old)
        self.assertIn('class="hnpf hnng">FAIL', _res([dict(r, rc=1)]))

    def test_build_line_row(self):   # Gradle's build line, a printed exit code or `go test -run` gives a result without counts
        for res, mark in (("pass", "PASS"), ("fail", "FAIL")):
            r = _run(res, n=None, failed=None, skip=None)
            h, ko = _res([r]), _res([r], "ko")
            self.assertIn(">%s</b>" % mark, h)
            self.assertIn(">read from output</em>", h)
            self.assertIn("read from its output, which gave no usable test count.", h)
            self.assertIn(">test count not known</span>", h)
            self.assertIn(">출력에서 읽음</em>", ko)
            self.assertIn("출력에서 결과를 읽었습니다", ko)
            self.assertNotIn("The exit code of this run", ko)   # both strings have a Korean entry
            self.assertIn("테스트 개수 모름", ko)
            for txt in (h, ko):
                self.assertNotRegex(txt.split("hnpf", 1)[1], "[0-9]")
                self.assertNotIn("summary", txt)
        for r in (_run(), _run("fail", n=None, failed=3)):
            h = _res([r])
            self.assertIn(">read from summary</em>", h)
            self.assertNotIn("not known", h)

    def test_exit_0_with_failed_tests_is_not_a_pass(self):   # R3
        st = {"name": "test", "rc": 0, "n": 12, "failed": 1, "secs": 2}
        r = {"kind": "check", "ts": 1790000000, "mode": "hook-test", "head": "abc1234", "dirty": False, "rc": 0, "steps": [st]}
        h = _res([r])
        self.assertIn(">exit code 0, but tests failed<", h)
        self.assertIn("failed 1/12", h)
        for bad in ("PASS", "FAIL", "hnng", "hnpf"):
            self.assertNotIn(bad, h)
        self.assertIn(">종료 코드 0, 실패한 테스트 있음<", _res([r], "ko"))
        h = _res([dict(r, steps=[dict(st, n=0, failed=0, res="fail")])])   # the count is not known
        self.assertIn(">exit code 0, but tests failed<", h)
        self.assertNotIn("PASS", h)
        for ok in (dict(st, failed=0), dict(st, name="perf"), dict(st, failed=0, res="pass")):
            self.assertIn("PASS", _res([dict(r, steps=[ok])]))
        self.assertIn('class="hnpf hnng">FAIL', _res([dict(r, rc=1)]))

    def test_report_empty_text_points_to_runs(self):
        js = "LANG = 'en'; console.log(JSON.stringify([hnReport({evidence: %s}), hnReport({evidence: []}), hnReport({})]))" % json.dumps([_run()])
        with_runs, none, missing = thj._js(js)
        self.assertIn("«Gate runs» below", with_runs)
        for h in (none, missing):
            self.assertIn("No gate records yet", h)
            self.assertNotIn("«Gate runs» below", h)

    def test_gate_runs_fold_survives_a_poll(self):
        """The toggle listener stores the open state; the next paint with fresh data keeps both folds open."""
        rows = [_run(ts=1790000000 - i) for i in range(8)]
        h = thj._js_doc("HN.data[hnKey('/w/a')] = {ok: true, evidence: %s}; HN.at[hnKey('/w/a')] = NOW;"
                        " const shut = hnHtml(), t = (k, open) => LST.toggle.forEach(f => f({target: {open, dataset: {hnmore: k}, classList: {contains: c => c === 'hnmore'}}}));"
                        " t('runs', true); t('ev', true); HN.data[hnKey('/w/a')] = {ok: true, evidence: %s};"
                        " console.log(JSON.stringify([shut, hnHtml()]))" % (json.dumps(rows), json.dumps([_run("fail", failed=1)] + rows)))
        self.assertIn("data-hnmore=runs><", h[0])
        self.assertIn("data-hnmore=runs open><", h[1])
        self.assertIn("data-hnmore=ev open><", h[1])


if __name__ == "__main__":
    unittest.main()
