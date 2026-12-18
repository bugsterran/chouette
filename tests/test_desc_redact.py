"""Model-written one-line labels (now-line Bash description, file-history Agent description) are masked."""
import unittest

from tests._load import chouette  # noqa: F401  (puts the repo on sys.path)
from chouette import file_hist, now_marks

FAKE = "sk-" + "x" * 24          # dummy token shape, not a real key


class TestDescRedact(unittest.TestCase):
    def test_now_line_bash_description_masked(self):
        out = now_marks._cut("bash", "export API_KEY=" + FAKE + " then run")
        self.assertNotIn("x" * 24, out)
        self.assertIn("•••", out)

    def test_now_line_path_untouched(self):
        self.assertEqual(now_marks._cut("edit", "/a/token/b.py"), "/a/token/b.py")

    def test_file_history_desc_masked_on_read(self):
        d = file_hist._who_dict((0, "s1", "a1", "general-purpose", "use token=" + FAKE))
        self.assertNotIn("x" * 24, d["desc"])

    def test_plain_description_unchanged(self):
        self.assertEqual(now_marks._cut("bash", "Run the fast gate"), "Run the fast gate")


if __name__ == "__main__":
    unittest.main()
