"""scripts/pipeline_check.mjs over a folder of malformed pipeline files: every file is reported, none stops the run.
⚠Runs a copy of the script and its runner in a tmp dir (the script finds the repo from its own path); no repo file is read as input."""
import json
import os
import shutil
import subprocess
import tempfile
import unittest

from tests._load import ROOT, chouette

PS = chouette("pipeline_schema")


@unittest.skipUnless(shutil.which("node"), "node not installed")
class CheckBadFiles(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
        for rel in ("scripts/pipeline_check.mjs", ".claude/workflows/pipeline.js"):
            os.makedirs(os.path.dirname(os.path.join(self.root, rel)), exist_ok=True)
            shutil.copy(os.path.join(ROOT, rel), os.path.join(self.root, rel))
        os.makedirs(os.path.join(self.root, ".claude", "pipelines"))

    def _check(self, files):
        for name, text in files.items():
            with open(os.path.join(self.root, ".claude", "pipelines", name + ".json"), "w", encoding="utf-8") as f:
                f.write(text)
        r = subprocess.run(["node", os.path.join(self.root, "scripts", "pipeline_check.mjs")],
                           capture_output=True, text=True, timeout=30, encoding="utf-8")
        self.assertEqual(r.stderr, "")
        return r.returncode, r.stdout.splitlines()

    def test_null_file_keeps_the_errors_of_the_next_file(self):
        code, out = self._check({"a-null": "null", "b-bad": json.dumps({"v": 2})})
        self.assertEqual(code, 1)
        for name in ("a-null", "b-bad"):
            self.assertTrue([x for x in out if x.startswith("FAIL %s.json: " % name)], (name, out))
        self.assertTrue(out[-1].startswith("pipeline_check: "))

    def test_every_shape_is_named(self):
        ok = {"v": 1, "name": "x", "title": "t", "defaults": {"model": "inherit", "retry": 0}}
        files = {"list": [1], "num": 3, "str": "x", "zero": 0, "no": False, "st-obj": dict(ok, stages={"a": 1}), "st-num": dict(ok, stages=3),
                 "st-str": dict(ok, stages="abc"), "stage-num": dict(ok, stages=[3]), "stage-null": dict(ok, stages=[None])}
        code, out = self._check({k: json.dumps(v) for k, v in files.items()})
        self.assertEqual(code, 1)
        for name, v in files.items():   # the shape error reads the same as in the viewer
            want = "top level must be an object" if not isinstance(v, dict) else "stages[0]: object" if name.startswith("stage-") else "stages: 1..20"
            self.assertIn("FAIL %s.json: %s" % (name, want), out)
            self.assertIn(want, PS.validate(v, name))


if __name__ == "__main__":
    unittest.main()
