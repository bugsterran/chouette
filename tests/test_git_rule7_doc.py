"""R5: AGENTS.md rule 7 names every git op the server can run (chouette/git_ops.py OPS) and every refused form.

Reads repo files only (AGENTS.md, chouette/git_ops.py); no live data, clock or network.
"""
import os
import re
import unittest

from tests._load import chouette, ROOT

git_ops = chouette("git_ops")


def rule7():
    with open(os.path.join(ROOT, "AGENTS.md"), encoding="utf-8") as f:
        src = f.read()
    m = re.search(r"^7\. \*\*Chouette = monitoring.*?(?=^## )", src, re.M | re.S)
    return m.group(0) if m else ""


def _words(op, spec):
    """The op name and its git verb(s); OPS values are dicts with `verb` (empty when it depends on the kind)."""
    out = {op}
    v = spec.get("verb") if isinstance(spec, dict) else spec
    for w in (v if isinstance(v, (list, tuple, set)) else [v]):
        if isinstance(w, str) and w:
            out.add(w)
    return out


class Rule7Doc(unittest.TestCase):
    def setUp(self):
        self.text = rule7()
        self.assertTrue(self.text, "AGENTS.md rule 7 not found")

    def test_every_op_named(self):   # R5
        self.assertTrue(git_ops.OPS, "git_ops.OPS is empty")
        missing = sorted(w for op, spec in git_ops.OPS.items() for w in _words(op, spec)
                         if not re.search(r"(?<![\w-])%s(?![\w-])" % re.escape(w), self.text))
        self.assertEqual(missing, [], "git_ops.OPS ops/verbs not named in AGENTS.md rule 7")

    def test_bounds_named(self):   # R5: refused forms, owner of the allow-list, Origin, log, opt-in
        for s in ("--force", "--force-with-lease", "+refspec", "reset --hard", "`clean`", "branch -D", "pushed history",
                  "chouette/git_ops.py", "chouette/git_write.py", "git_write_argv", "no shell", "viewer Origin",
                  "DATA_DIR/gitops.jsonl", "`gitops`", "off by default for public installs", "preview + confirm",
                  "mailbox relay"):
            self.assertIn(s, self.text)
        self.assertNotIn("never runs git write commands", self.text)


if __name__ == "__main__":
    unittest.main()
