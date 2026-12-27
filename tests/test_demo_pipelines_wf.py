"""Demo /api/pipelines answers the «search» session folder (owner of the demo Workflow run) as an unlisted empty project."""
import unittest

from tests._load import chouette


class _U:
    def __init__(self, q=""):
        self.query = q


class DemoPipelinesWorkflowProject(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.demo = chouette("demo")
        a = 1_790_000_000
        cls.w = cls.demo.World(anchor=a, page_build="abc123def456", now=a)
        cls.search = cls.w.by["search"]["cwd"]

    def get(self, q):
        return self.demo.respond(self.w, "/api/pipelines", _U(q))

    def test_workflow_folder_is_empty_project(self):
        self.assertTrue(self.w.wf_runs("search"))   # the run the «Working now» row opens lives in this folder
        code, b = self.get("proj=" + self.search)
        self.assertEqual(code, 200)
        self.assertEqual((b["proj"], b["pipelines"], b["suggest"]), (self.search, [], []))
        self.assertEqual([x["name"] for x in b["std"]], ["review"])

    def test_project_chips_unchanged(self):
        code, b = self.get("")
        self.assertEqual(code, 200)
        self.assertEqual(b["projects"], [{"path": self.w.by["web"]["cwd"], "n": 2}, {"path": self.w.by["bill"]["cwd"], "n": 0}])
        self.assertNotIn(self.search, [p["path"] for p in b["projects"]])

    def test_eval_still_400(self):
        self.assertEqual(self.demo.respond(self.w, "/api/pipelines/eval", _U("proj=" + self.search))[0], 400)


if __name__ == "__main__":
    unittest.main()
