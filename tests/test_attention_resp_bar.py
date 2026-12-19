"""R5: «Needs your response» rows carry no left bar (inset shadow or border) — the signal is the red gutter glyph + word (R2)."""
import os
import re
import unittest

CSS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web", "css", "62-attention.css")


class AttentionRespBar(unittest.TestCase):
    def test_r5_resp_row_has_no_left_bar(self):
        with open(CSS, encoding="utf-8") as f:
            src = re.sub(r"/\*.*?\*/", "", f.read(), flags=re.S)
        for sel, body in re.findall(r"([^{}]*\.atr[^{}]*)\{([^}]*)\}", src):
            self.assertNotRegex(body, r"inset\s+[1-9]", sel)
            self.assertNotRegex(body, r"border-left(-width)?:", sel)


if __name__ == "__main__":
    unittest.main()
