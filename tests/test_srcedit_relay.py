"""R3: the «Ask the session» relay thread label (web/js/81k-structure-edit.js srcEdThread) passes the server's own
chouette.bus DM_THREAD rule for nested, long and odd file names. Runs the client function in node; no live files, no network."""
import json
import shutil
import subprocess
import unittest

from tests._load import chouette, js_fn
from tests._node import node_e

FILES = ["a.py", "src/deep/nested/dir/module.py", "web/js/81k-structure-edit.js",
         "x/" + "very_long_name_" * 8 + ".py", "dir/파일 이름(1)+[x].md", "dir/.env.example", "/", ""]


@unittest.skipUnless(shutil.which("node"), "node not installed")
class SrcEditRelayThread(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        src = js_fn("srcEdThread") + "\nprocess.stdout.write(JSON.stringify(%s.map(srcEdThread)));" % json.dumps(FILES)
        r = subprocess.run(node_e(src), capture_output=True, text=True, timeout=20, encoding="utf-8")
        if r.returncode != 0:
            raise AssertionError(r.stderr)
        cls.labels = dict(zip(FILES, json.loads(r.stdout)))

    def test_r3_every_label_passes_dm_thread(self):
        rx = chouette("bus").DM_THREAD
        for f, lab in self.labels.items():
            with self.subTest(file=f):
                self.assertTrue(rx.match(lab), lab)
                self.assertLessEqual(len(lab), 60)
                self.assertTrue(lab.startswith("srcedit:"))

    def test_r3_label_is_the_basename(self):
        self.assertEqual(self.labels["src/deep/nested/dir/module.py"], "srcedit:module.py")
        self.assertEqual(self.labels["web/js/81k-structure-edit.js"], "srcedit:81k-structure-edit.js")
        self.assertNotIn("/", "".join(self.labels.values()))
        self.assertEqual(len(self.labels["x/" + "very_long_name_" * 8 + ".py"]), 60)


if __name__ == "__main__":
    unittest.main()
