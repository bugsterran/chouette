"""R5: the repo's .semgrep.yml rule pack and how sec_checks plans it (project config + registry packs online, project
only offline). Rule ids are read by text search (no yaml library). Temp repos only; semgrep is never run.
"""
import os
import re
import shutil
import tempfile
import unittest

from tests._load import chouette, ROOT

SC = chouette("sec_checks")
SG = lambda n: "/bin/" + n   # every tool "installed"
IDS = ("chouette-git-write-argv-outside-git-write", "chouette-git-write-verb-outside-ops", "chouette-git-force-token",
       "chouette-subprocess-shell")


def _rule_ids(text):
    return re.findall(r"^\s*-\s*id:\s*(\S+)\s*$", text, re.M)


class SemgrepCfg(unittest.TestCase):
    def setUp(self):
        self.repo = tempfile.mkdtemp(prefix="sgcfg-")
        self.addCleanup(shutil.rmtree, self.repo, True)
        with open(os.path.join(self.repo, "a.py"), "w", encoding="utf-8") as f:
            f.write("x = 1\n")

    def sg(self, net):
        return next(p for p in SC.detect(self.repo, SG, net=net) if p["id"] == "semgrep")

    def test_rule_ids(self):   # R5: ids parse_semgrep keeps (chouette- prefix, no dots) and the allow-list rules exist
        with open(os.path.join(ROOT, ".semgrep.yml"), encoding="utf-8") as f:
            ids = _rule_ids(f.read())
        self.assertEqual(sorted(ids), sorted(IDS))
        self.assertTrue(all(i.startswith("chouette-") and "." not in i for i in ids), ids)

    def test_online_project_plus_registry(self):   # R5
        with open(os.path.join(self.repo, ".semgrep.yml"), "w", encoding="utf-8") as f:
            f.write("rules: []\n")
        reg = [a for p in SC.SEMGREP_PACKS for a in ("--config", p)]
        p = self.sg(True)
        self.assertEqual(p["argv"], ["/bin/semgrep", "scan", "--config", ".semgrep.yml"] + reg + list(SC.SG_TAIL))
        self.assertEqual((p["rules"], p["net"]), ("project", True))
        self.assertNotIn("auto", p["argv"])

    def test_offline_project_only(self):   # R5: offline keeps the local rules, never a skipped row
        with open(os.path.join(self.repo, ".semgrep.yml"), "w", encoding="utf-8") as f:
            f.write("rules: []\n")
        p = self.sg(False)
        self.assertEqual(p["argv"], ["/bin/semgrep", "scan", "--config", ".semgrep.yml"] + list(SC.SG_TAIL))
        self.assertEqual((p["rules"], p.get("net"), p.get("status")), ("project", None, None))

    def test_no_config_unchanged(self):   # R5: without a local config: registry online, skipped offline
        p = self.sg(True)
        self.assertEqual((p["rules"], p["net"]), ("default", True))
        self.assertNotIn(".semgrep.yml", p["argv"])
        self.assertEqual((self.sg(False)["status"], self.sg(False)["why"]), ("skipped", SC.WHY_SG_OFFLINE))

    def test_online_net_failure_is_skipped(self):   # R5: unknown, never «0 issues»
        with open(os.path.join(self.repo, ".semgrep.yml"), "w", encoding="utf-8") as f:
            f.write("rules: []\n")
        self.assertTrue(SC.net_fail(self.sg(True), {"rc": 2, "err": "Failed to resolve semgrep.dev", "out": ""}))


if __name__ == "__main__":
    unittest.main()
