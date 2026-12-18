"""A Read of a user/project SKILL.md counts as `skill:<name>` use; plugin copies and other files do not."""
import unittest

from tests._load import load, chouette

load()
ti = chouette("toolidx")
fmt = chouette("toolidx_fmt")


def _rec(name, inp, tid="t1"):
    return {"type": "assistant", "message": {"content": [{"type": "tool_use", "id": tid, "name": name, "input": inp}]}}


class SkillReadTest(unittest.TestCase):
    def test_read_of_user_and_project_skill_counts(self):
        for fp, want in (("/Users/a/.claude/skills/docnote/SKILL.md", "skill:docnote"),
                         ("/Users/a/.claude-work/skills/sonar/SKILL.md", "skill:sonar"),
                         ("/repo/.claude/skills/chouette-test/SKILL.md", "skill:chouette-test")):
            self.assertEqual(fmt._line_events(_rec("Read", {"file_path": fp})), [("t1", want)], fp)

    def test_other_reads_do_not_count(self):
        for fp in ("/Users/a/.claude/plugins/cache/m/p/1.0/skills/x/SKILL.md",   # plugin copy
                   "/Users/a/.claude/skills/docnote/references/a.md",            # not the skill file
                   "/repo/docs/skills/x/SKILL.md",                               # not under .claude
                   "/Users/a/.claude/skills/Bad_Name/SKILL.md", None, 3):
            self.assertEqual(fmt._line_events(_rec("Read", {"file_path": fp})), [], fp)

    def test_skill_call_unchanged(self):
        self.assertEqual(fmt._line_events(_rec("Skill", {"skill": "docnote"})), [("t1", "skill:docnote")])

    def test_hint_lets_the_read_line_through(self):
        ln = b'{"type":"assistant","message":{"content":[{"type":"tool_use","name":"Read","input":{"file_path":"/r/.claude/skills/x/SKILL.md"}}]}}'
        self.assertTrue(any(h in ln for h in ti._TI_HINT))


if __name__ == "__main__":
    unittest.main()
