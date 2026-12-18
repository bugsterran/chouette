"""Stage agent names: built-in types are capitalised (Explore, Plan) and must validate; skills stay lowercase."""
import unittest

from chouette.pipeline_schema import _AGENT, _SKILL


class AgentName(unittest.TestCase):
    def test_builtin_capitalised_ok(self):
        for n in ("Explore", "Plan", "general-purpose", "chouette_x"):
            self.assertTrue(_AGENT.fullmatch(n), n)

    def test_bad_names_refused(self):
        for n in ("", "Bad Name", "-lead", "a/b", "x" * 61, "Explore\n"):
            self.assertFalse(_AGENT.fullmatch(n), repr(n))

    def test_skill_stays_lowercase(self):
        self.assertTrue(_SKILL.fullmatch("chouette-ship"))
        self.assertFalse(_SKILL.fullmatch("Chouette-ship"))


if __name__ == "__main__":
    unittest.main()
