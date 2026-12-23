"""Stage model mismatch mark: expected model per lit stage (48b plPrLt `xm`) vs the model each stage agent ran on
(plrun `stages[t].ag[].m`), shown as ≠ on the stage card (48d plMFam · plModelMis · plNodeHtml). Display only.
Pure functions under node; no live files."""
import json
import shutil
import unittest

from tests import test_pipeline_run as tpr

ESC = "globalThis.esc = s => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/\"/g, '&quot;');"
MIS = ("plMFam", "plModelMis")


def _mis(L, lang="ko"):
    return tpr._js("(() => { %s LANG = %s; return plModelMis(%s); })()" % (ESC, json.dumps(lang), json.dumps(L)), *MIS)


def _ag(m=None):
    a = {"aid": "a1", "lab": "impl: [pl:p/구현] x", "run": False, "t0": 10, "t1": 20}
    if m is not None:
        a["m"] = m
    return a


def _xm(pr, stages):
    return tpr._js("(() => { const lt = plPrLt(%s, %s, 0); return Object.keys(lt).map(t => [t, lt[t].xm === undefined ? 'absent' : lt[t].xm]); })()"
                   % (json.dumps(pr), json.dumps(stages)), *tpr.MODEL)


@unittest.skipUnless(shutil.which("node"), "node not installed")
class ExpectedModel(unittest.TestCase):
    ST = {"o": "done", "n": 1, "t0": 10, "t1": 20, "from": {}, "ag": []}

    def test_override_beats_stage_model_and_past_rows_have_none(self):
        stages = [{"title": "구현", "model": "opus"}, {"title": "재검증", "model": "haiku"}, {"title": "리뷰"}]
        S = {"구현": self.ST, "재검증": self.ST, "리뷰": self.ST}
        self.assertEqual(_xm({"mo": {}, "stages": S}, stages), [["구현", "opus"], ["재검증", "haiku"], ["리뷰", ""]])
        self.assertEqual(_xm({"mo": {"구현": "sonnet"}, "stages": S}, stages)[0], ["구현", "sonnet"])   # [pl-model:] override wins
        old = _xm({"mo": {"재검증": "opus"}, "stages": {"재검증": self.ST}}, [{"title": "최종 검증", "model": "haiku"}])
        self.assertEqual(old, [["최종 검증", "opus"]])                                                   # renamed title keyed through plTk
        self.assertEqual(_xm({"stages": S}, stages), [["구현", None], ["재검증", None], ["리뷰", None]])   # past row: no mo, unknown
        self.assertEqual(_xm({"mo": {}, "stages": {}}, stages)[0], ["구현", "absent"])                    # unlit stage: nothing


@unittest.skipUnless(shutil.which("node"), "node not installed")
class MismatchMark(unittest.TestCase):
    def test_other_family_marks_with_both_names(self):
        r = _mis({"xm": "opus", "ag": [_ag("claude-sonnet-5-5")]}, lang="en")
        self.assertIn("<span class=plmm ", r)
        self.assertIn('title="Expected model opus · ran on claude-sonnet-5-5"', r)
        self.assertIn('aria-label="Model mismatch — Expected model opus · ran on claude-sonnet-5-5"', r)
        ko = _mis({"xm": "opus", "ag": [_ag("claude-sonnet-5-5")]})
        self.assertIn('title="지정 모델 opus · 실제 실행 모델 claude-sonnet-5-5"', ko)

    def test_distinct_actual_ids_joined_and_escaped(self):
        r = _mis({"xm": "haiku", "ag": [_ag("claude-opus-5-5"), _ag("claude-opus-5-5"), _ag("claude-haiku-5-5"), _ag('opus"<x>')]}, lang="en")
        self.assertIn("ran on claude-opus-5-5, claude-haiku-5-5, opus&quot;&lt;x&gt;", r)
        self.assertNotIn("<x>", r)

    def test_unknown_or_matching_shows_nothing(self):
        for L in ({"xm": "haiku", "ag": [_ag("claude-haiku-5-5")]},       # same family
                  {"xm": None, "ag": [_ag("claude-sonnet-5-5")]},         # past row: no expectation recorded
                  {"xm": "inherit", "ag": [_ag("claude-sonnet-5-5")]},    # inherit = no expectation
                  {"xm": "", "ag": [_ag("claude-sonnet-5-5")]},           # no stage model
                  {"xm": "opus", "ag": [_ag()]},                          # actual not recorded (older CLI, no line yet)
                  {"xm": "opus", "ag": [_ag("gpt-5.1-codex")]},           # actual without a known family
                  {"xm": "opus", "ag": []},
                  {"xm": "opus"}):
            self.assertEqual(_mis(L), "", L)


@unittest.skipUnless(shutil.which("node"), "node not installed")
class StageCard(unittest.TestCase):
    def _card(self, pr, model="opus", lang="ko", pick=""):
        body = ("%s LANG = %s; const n = E.G.nodes[0]; n.model = %s; const lt = plPrLt(%s, [{title: '구현', model: %s}], 0); %s"
                " return plNodeHtml(E, n, false, lt).match(/<div class=plnm[^>]*>.*?<\\/div>/)[0];"
                % (ESC, json.dumps(lang), json.dumps(model), json.dumps(pr), json.dumps(model), pick))
        return tpr.LoopBack()._cv(body, extra=tpr.MODEL + MIS + ("plLabTip", "plLabParts", "plLabDesc"))

    def _pr(self, ms, mo=None, ps=None):
        st = {"o": "done", "n": len(ms), "t0": 10, "t1": 40, "k": 2 if ps else 1, "p0": 30, "from": {}, "ag": [_ag(m) for m in ms]}
        if ps:
            st["ps"] = ps
        pr = {"stages": {"구현": st}}
        if mo is not None:
            pr["mo"] = mo
        return pr

    def test_card_marks_after_model_line(self):
        h = self._card(self._pr(["claude-sonnet-5-5"], mo={}), lang="en")
        self.assertTrue(h.startswith("<div class=plnm>opus <span class=plmm "), h)
        self.assertIn('title="Expected model opus · ran on claude-sonnet-5-5"', h)

    def test_card_override_match_and_past_row(self):
        self.assertNotIn("plmm", self._card(self._pr(["claude-sonnet-5-5"], mo={"구현": "sonnet"})))   # override matches what ran
        self.assertIn("plmm", self._card(self._pr(["claude-opus-5-5"], mo={"구현": "sonnet"})))        # override beats the file's opus
        self.assertNotIn("plmm", self._card(self._pr(["claude-sonnet-5-5"])))                          # past row: no mo
        self.assertNotIn("plmm", self._card(self._pr(["claude-sonnet-5-5"], mo={}), model="inherit"))

    def test_picked_pass_keeps_expectation(self):
        # Pass overlay (Object.assign over L0) keeps xm; its ag are only the agents of that pass.
        pr = self._pr(["claude-sonnet-5-5"], mo={}, ps=[{"a": 5, "b": 25, "s": "fail"}])
        self.assertIn("plmm", self._card(pr, pick="E.pass = {a: {k: 2, i: 0}};"))
        pr["stages"]["구현"]["ag"][0].update(t0=35, t1=38)             # agent outside the picked pass window
        self.assertNotIn("plmm", self._card(pr, pick="E.pass = {a: {k: 2, i: 0}};"))

    def test_retry_with_model_override_marks_only_matching_pass(self):
        # pass 1 ran on sonnet, then [pl-model:]=opus for the retry (pass 2, p0=30) which ran on opus: no false mark.
        pr = self._pr(["claude-sonnet-5-5", "claude-opus-5-5"], mo={"구현": "opus"}, ps=[{"a": 5, "b": 25, "s": "fail"}])
        pr["stages"]["구현"]["ag"][1]["t0"] = 35
        self.assertNotIn("plmm", self._card(pr, model="sonnet"))                                   # default view: pass 2 only
        self.assertNotIn("plmm", self._card(pr, model="sonnet", pick="E.pass = {a: {k: 2, i: 0}};"))   # pass 1: expectation unknown
        pr["stages"]["구현"]["ag"][1]["m"] = "claude-haiku-5-5"                                     # pass 2 really differs
        self.assertIn("plmm", self._card(pr, model="sonnet"))

    def test_latest_pass_compares_continued_agents(self):
        # t0 = real start: an agent of pass 1 continued into pass 2 (p0=30) still starts at 10.
        for a, shown in (({"t1": 20}, False),                      # only in pass 1
                         ({"t1": 38}, True),                       # continued into pass 2, finished
                         ({"t1": 27}, False),                      # ended within the 5 s before p0: pass 1 only
                         ({"t1": 30}, False),
                         ({"run": True, "t1": None}, True),        # running now, no last write yet
                         ({"run": True, "t1": 20}, True),          # running, quiet since pass 1
                         ({"t0": 27, "t1": 27}, True)):            # started in the 5 s before p0: dispatch of pass 2
            pr = self._pr(["claude-sonnet-5-5"], mo={}, ps=[{"a": 5, "b": 25, "s": "fail"}])
            pr["stages"]["구현"]["ag"][0].update(a)
            self.assertEqual("plmm" in self._card(pr), shown, a)


if __name__ == "__main__":
    unittest.main()
