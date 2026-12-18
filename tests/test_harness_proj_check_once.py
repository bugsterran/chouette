"""harness() checks the project allow-list once per request: pipelines() re-checking it made a cold request wait
0.5 s twice in work._allowed_cwds (an empty snapshot is never reused). Unknown projects are still refused by both routes."""
import os
import unittest

from tests._load import load, chouette
from tests import test_harness as TH

load()
H = chouette("harness")
PL = chouette("pipeline")
PP = chouette("pipeline_projects")


class ProjCheckOnceTest(unittest.TestCase):
    _base_setup = TH.HarnessTest.setUp
    _base_teardown = TH.HarnessTest.tearDown

    def setUp(self):
        self._base_setup()
        self.calls = []
        self.saved_pp = [(PP, "_allowed_cwds", PP._allowed_cwds), (PP, "known_projects", PP.known_projects),
                         (PP, "PROJ_STORE", PP.PROJ_STORE)]
        PL._proj_ok = H._proj_ok = PP._proj_ok   # the real check (fixture stubbed it); restored by the base tearDown

        def cwds(*a, **kw):
            self.calls.append(kw.get("wait", 0.5))
            return {self.proj: {"cwd": self.proj, "repos": [self.proj]}}
        PP._allowed_cwds = cwds
        PP.known_projects = lambda: []
        PP.PROJ_STORE = os.path.join(self.tmp, "no-store.json")

    def tearDown(self):
        for mod, k, v in self.saved_pp:
            setattr(mod, k, v)
        self._base_teardown()

    def test_harness_checks_allow_list_once(self):
        code, b = H.harness(self.proj, 30)
        self.assertEqual(code, 200)
        self.assertTrue(b["agents"])           # the pipeline-derived parts were still built
        self.assertEqual(self.calls, [0.5])   # the allow-list path keeps its fresh-snapshot wait

    def test_pipelines_route_unchanged(self):
        code, b = PL.pipelines(self.proj)
        self.assertEqual((code, b["proj"]), (200, self.proj))
        self.assertEqual(len(self.calls), 1)
        self.assertEqual(b, PL.project_pipelines(self.proj))

    def test_unknown_project_refused_by_both(self):
        other = os.path.join(self.tmp, "elsewhere")
        os.makedirs(other)
        self.assertEqual(H.harness(other, 30), (400, {"ok": False, "msg": "unknown project"}))
        self.assertEqual(PL.pipelines(other), (400, {"ok": False, "msg": "unknown project"}))


if __name__ == "__main__":
    unittest.main()
