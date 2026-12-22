"""A `claude -p` run says «One-off run» + its agent name on the Overview card and list row (parse._oneoff_of · 40ba sessOnceChip)."""
import json
import shutil
import unittest

from tests._load import chouette, js_fn, load
from tests.test_overview_js import H, js, sess
from tests.test_pl_now_js import run

load()
parse = chouette("parse")
AGENT = {"type": "agent-setting", "agentSetting": "java-review"}


def turn(entry, text="x"):
    return {"type": "assistant", "entrypoint": entry, "message": {"role": "assistant", "content": [{"type": "text", "text": text}]}}


def ask(*recs):
    return parse._oneoff_of([json.dumps(r) for r in recs])


class Parse(unittest.TestCase):
    def test_print_mode_with_and_without_agent(self):
        self.assertEqual(ask(AGENT, turn("sdk-cli")), {"agent": "java-review"})
        self.assertEqual(ask(turn("sdk-cli"), AGENT), {"agent": "java-review"})
        self.assertEqual(ask(turn("sdk-cli")), {"agent": ""})

    def test_terminal_session_is_not_one_off(self):
        self.assertIsNone(ask(AGENT, turn("cli")))
        self.assertIsNone(ask(turn("sdk-cli"), turn("cli")))        # resumed in a terminal: newest wins
        self.assertIsNone(ask(AGENT))
        self.assertIsNone(ask())

    def test_quoted_text_is_not_a_marker(self):
        self.assertIsNone(ask(turn("cli", '"entrypoint":"sdk-cli" "agent-setting"')))
        self.assertIsNone(parse._oneoff_of(['{"entrypoint":"sdk-cli"', "[]"]))   # cut line, not an object

    def test_odd_agent_value_dropped(self):
        for bad in ("a b\nc", "x" * 61, 5, None):
            self.assertEqual(ask({"type": "agent-setting", "agentSetting": bad}, turn("sdk-cli")), {"agent": ""})


@unittest.skipUnless(shutil.which("node"), "node not installed")
class Card(unittest.TestCase):
    def card(self, x):
        fns = "".join(js_fn(n) + "\n" for n in ("sessOnceTxt", "sessOnceChip"))
        return run(H + fns + "console.log(JSON.stringify(ovSessCard(" + js(x) + ")));")

    def test_label_and_agent(self):
        h = self.card(sess(1, state="done", oneoff={"agent": "java-review"}))
        self.assertIn(">One-off run · java-review</span>", h)
        self.assertRegex(h, r'aria-label="[^"]*One-off run · java-review')
        self.assertIn(">One-off run</span>", self.card(sess(1, oneoff={"agent": ""})))

    def test_ordinary_card_unchanged(self):
        self.assertNotIn("One-off", self.card(sess(1)))
        self.assertNotIn("ovonce", self.card(sess(1)))

    def test_agent_name_escaped(self):
        self.assertNotIn("<b>", self.card(sess(1, oneoff={"agent": "<b>"})).split("ovonce")[1].split("</span>")[0])


if __name__ == "__main__":
    unittest.main()
