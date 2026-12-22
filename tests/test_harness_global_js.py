"""Harness viewer-wide section (47b hnGlobal): runtime (47d) and guard self-check (47f) render outside the per-project .hnrep box."""
import json
import os
import re
import subprocess
import unittest

from tests._load import ROOT
from tests._node import node_e
from tests import test_harness_js as thj   # module import: the Harness class must not be collected twice
from tests._i18n_js import i18n_switch

_FS = [os.path.join(ROOT, "web", "js", f) for f in ("47b-harness.js", "47d-harness-runtime.js", "47e-harness-person.js", "47f-harness-selfcheck.js", "47j-harness-cost.js")]
_RT = {"state": "unknown", "at": 1789990000, "report": "sec.md", "cmd": "scripts/arch_checks.py --category security",
       "items": [{"rt": "nodejs", "path": "/opt/homebrew/bin/node", "cur": "20.1.0", "cycle": "20", "level": "fail", "fix": "brew-node",
                  "patch": {"level": "fail", "target": "20.18.1"}, "newest": {"level": "info", "target": "24.2.0", "behind_n": 2}}]}
_SC = {"state": "ok", "ts": 1790000000, "head": "abcdef0123456789", "stale": False, "cmd": "python3 scripts/harness_selfcheck.py",
       "cases": [{"name": "keep-held", "guard": "keep", "situation": "s", "expect": "held", "actual": "held", "pass": True, "pair": "keep-held", "codes": []},
                 {"name": "guard-jump", "guard": "guard", "situation": "s", "expect": "blocked", "actual": "blocked", "pass": True, "pair": "guard-jump", "codes": ["jump"]}]}


def _html(lang, cost=False):
    src = thj._STUB + i18n_switch() + "const document = {addEventListener(){}, querySelector(){ return null; }};\n"
    for p in _FS:
        with open(p, encoding="utf-8") as f:
            src += f.read() + "\n"
    d = dict(thj.Harness._VIEW, report=thj.Harness._REPORT, guards=thj.Harness._GUARDS, runtime=_RT, selfcheck=_SC)
    if cost:
        d["cost"] = {"blocked": 1, "overridden": 0, "unknown": 0, "gate_ms": 5000, "gate_lb": False, "hook_ms": 900, "pause_ms": 0, "ev": {}}
    body = "LANG = %s; HN.data[hnKey(PLS.proj)] = %s; HN.at[hnKey(PLS.proj)] = NOW; console.log(JSON.stringify(hnHtml()))" % (json.dumps(lang), json.dumps(d))
    return json.loads(subprocess.run(node_e(src + body), capture_output=True, text=True, check=True, encoding="utf-8").stdout)


class HarnessGlobal(unittest.TestCase):
    # bugfix #harness-global: viewer-wide runtime/self-check sat inside each project's report with no label, so switching project looked unchanged.
    def test_runtime_and_selfcheck_outside_report(self):
        h = _html("en")
        self.assertEqual(h.count("<section class=hngl "), 1)
        rep = h.split("<div class=hnrep>", 1)[1].split("class=hnvdl>", 1)[0]
        for k in ("hnrtw", "hnrti", "hnskw", "hngl"):
            self.assertNotIn(k, rep)
        gl = h.split("<section class=hngl ", 1)[1].split("</section>", 1)[0]
        self.assertIn("Chouette viewer (all projects)", gl)
        self.assertIn("data-hnmore=rt", gl)
        self.assertIn('class="hnrti hnrtl-fail"', gl)
        self.assertIn("data-hnmore=sc", gl)
        self.assertNotIn("hnrun", gl)   # plain rows, not project incident cards
        self.assertLess(h.index("data-hnmore=runs"), h.index("<section class=hngl "))

    def test_project_counts_stay_in_report(self):
        h = _html("en")
        rep = h.split("<div class=hnrep>", 1)[1].split("class=hnvdl>", 1)[0]
        gl = h.split("<section class=hngl ", 1)[1].split("</section>", 1)[0]
        self.assertIn("<div class=hnskreal>", rep)
        self.assertIn("Seen in real runs of this project", rep)
        self.assertIn("Stage jump: Blocked 2", rep)
        self.assertNotIn("held 3", rep)   # the «Held» tile already says it
        for k in ("hnske", "hnskreal", "Seen in real runs"):
            self.assertNotIn(k, gl)   # the viewer-wide section keeps only the self-check result
        self.assertIn("PASS 2/2", gl)

    def test_caught_number_has_one_label(self):
        rep = _html("en", cost=True).split("<div class=hnrep>", 1)[1].split("class=hnvdl>", 1)[0]
        txt = re.sub(r"<[^>]*>", "\n", rep)
        self.assertEqual(txt.count("Caught"), 1)
        self.assertEqual(re.findall(r"(?m)^ *5$", txt), ["5"])   # report.counts.caught, printed once (the tile)

    def test_hook_overhead_marked_all_projects(self):
        en = _html("en", cost=True)
        rep = en.split("<div class=hnrep>", 1)[1].split("class=hnvdl>", 1)[0]
        hook = rep.split("Hook overhead", 1)[1].split("</span>", 2)
        self.assertIn("(all projects)", hook[0] + hook[1])
        self.assertEqual(rep.count("(all projects)"), 1)   # per-project figures carry no qualifier
        self.assertIn("(모든 프로젝트)", _html("ko", cost=True))

    def test_ko_label(self):
        h = _html("ko")
        self.assertIn("Chouette 뷰어 (모든 프로젝트 공통)", h.split("<section class=hngl ", 1)[1])


if __name__ == "__main__":
    unittest.main()
