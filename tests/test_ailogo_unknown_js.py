"""aiLogo with an unregistered platform code: neutral mark titled with the code, never the Claude logo. Node, no live files."""
import json
import re
import shutil
import subprocess
import unittest

from tests._load import js_fn
from tests._node import node_e
from tests.test_saver_quota_js import jconst


def run(expr):
    src = "\n".join([jconst("esc"), "const T = s => s;",
                     "const AILG = {cc: ['Claude', '<svg id=cc></svg>'], gm: ['Gemini', '<svg id=gm></svg>']};",
                     jconst("AILG_NA"), js_fn("aiLogo"), "process.stdout.write(JSON.stringify(%s));" % expr])
    r = subprocess.run(node_e(src), capture_output=True, text=True, timeout=20, encoding="utf-8")
    if r.returncode != 0:
        raise AssertionError(r.stderr)
    return json.loads(r.stdout)


@unittest.skipUnless(shutil.which("node"), "node not installed")
class AiLogoUnknown(unittest.TestCase):
    def test_unknown_code_is_neutral(self):
        h = run("aiLogo('zz', ' Session')")
        self.assertIn('title="zz Session"', h)
        self.assertIn('class="ailg ailg-na"', h)
        self.assertIn("var(--nx-t3", h)                  # muted text token: defined for dark and light
        self.assertNotIn("Claude", h)
        self.assertNotIn("id=cc", h)

    def test_no_code_is_claude(self):
        for h in run("[aiLogo(), aiLogo(''), aiLogo(null), aiLogo('cc')]"):
            self.assertIn('class="ailg ailg-cc" title="Claude"', h)
        self.assertIn("ailg-gm", run("aiLogo('gm')"))

    def test_code_is_escaped_and_title_strips(self):
        h = run("""aiLogo('"><img src=x>')""")
        self.assertNotIn("<img", h)
        self.assertIn('title="&quot;&gt;&lt;img src=x&gt;"', h)
        self.assertNotIn("title=", re.sub(r' title="[^"]*"', "", h))   # callers (60-statusbar.js) drop the title this way


if __name__ == "__main__":
    unittest.main()
