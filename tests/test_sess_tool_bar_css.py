"""R5: sessions-list rows carry no left bar — neither the tool-state bar (the pulsing .s-tool .sd dot says «running»)
nor the account band (the account is a coloured mark next to the name)."""
import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def css(name):
    with open(os.path.join(ROOT, "web", "css", name), encoding="utf-8") as fh:
        return re.sub(r"/\*.*?\*/", "", fh.read(), flags=re.S)


class NoRowBars(unittest.TestCase):
    def test_r5_no_tool_bar_or_account_band_anywhere(self):
        for name in sorted(os.listdir(os.path.join(ROOT, "web", "css"))):
            if name.endswith(".css"):
                src = css(name)
                self.assertNotRegex(src, r"\.sxw\.s-tool::before", name)
                self.assertNotRegex(src, r"\.acb:is\(", name)
                self.assertNotRegex(src, r"@keyframes bar\{", name)

    def test_r5_running_dot_still_pulses(self):
        # the signal the bar duplicated stays (reduced-motion turns it off)
        src = css("60-sessions.css")
        self.assertRegex(src, r"\.s-tool \.sd\{[^}]*animation:pl ")
        self.assertRegex(src, r"prefers-reduced-motion:reduce\)\{\s*\.s-tool \.sd,")


if __name__ == "__main__":
    unittest.main()
