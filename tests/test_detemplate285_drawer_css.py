"""#285 de-template round 2, slice s3: the sessions drawer (92-sessions-drawer.css) and the session to-do layer
(60b-sessions-todo.css) carry no coloured left stripe, and the action chips of an expanded drawer card use the shared
segment-button tokens only. Reads the shipped CSS only."""
import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FILES = ("92-sessions-drawer.css", "60b-sessions-todo.css")
CHIPS = re.compile(r"\.(hit|sw|stdc|stdb|swt)\b(?![-\w])")


def css(name):
    with open(os.path.join(ROOT, "web", "css", name), encoding="utf-8") as f:
        return re.sub(r"/\*.*?\*/", "", f.read(), flags=re.S)


def rules(src):
    """[(selector, body)] for every innermost rule (inside @media too)."""
    return [(re.sub(r"\s+", " ", s.strip()), b) for s, b in re.findall(r"([^{}]+)\{([^{}]*)\}", src)]


def parts(sel):
    """Top-level selector list items (commas inside :is() are kept)."""
    out, d, cur = [], 0, ""
    for ch in sel:
        d += (ch == "(") - (ch == ")")
        if ch == "," and not d:
            out.append(cur)
            cur = ""
        else:
            cur += ch
    return [x.strip() for x in out + [cur] if x.strip()]


def px(v):
    m = re.match(r"\s*(\d+(?:\.\d+)?)px", v)
    return float(m.group(1)) if m else None


class NoStripe(unittest.TestCase):
    def test_r1_no_left_border_stripe(self):
        for f in FILES:
            for sel, body in rules(css(f)):
                for m in re.finditer(r"border-left(?:-width)?\s*:\s*([^;]+)", body):
                    w = px(m.group(1))
                    if w is None or w < 2:
                        continue
                    other = re.search(r"(?<![-\w])border(?:-width)?\s*:\s*([^;]+)", body)
                    self.assertTrue(other and px(other.group(1)) == w,
                                    "R1: %s `%s` has a %gpx left border unlike its other sides (coloured stripe)" % (f, sel, w))

    def test_r1_no_inset_left_shadow(self):
        for f in FILES:
            for sel, body in rules(css(f)):
                self.assertIsNone(re.search(r"inset\s+([2-9]|\d{2,})(\.\d+)?px\s+0(px)?\b(?!\s+0\s+[1-9])", body),
                                  "R1: %s `%s` draws an inset left shadow stripe" % (f, sel))

    def test_r1_todo_layer_is_a_1px_guide(self):
        body = dict(rules(css("60b-sessions-todo.css"))).get(".stdl", "")
        self.assertRegex(body, r"border-left:\s*1px solid var\(--stat-rule", "R1: .stdl must be the 1px --stat-rule guide (as .hub)")


class DrawerChips(unittest.TestCase):
    def drawer_chip_rules(self):
        return [(s, b) for s, b in rules(css("92-sessions-drawer.css")) if CHIPS.search(s)]

    def test_r3_scoped_to_open_drawer_card(self):
        found = self.drawer_chip_rules()
        self.assertTrue(found, "R3: 92-sessions-drawer.css has no rule for the card's action chips")
        for sel, _ in found:
            for part in parts(sel):
                if CHIPS.search(part) and "sxid" not in part:
                    self.assertIn("#sess .sxw.sxo", part,
                                  "R3: `%s` must be scoped to #sess .sxw.sxo (Overview chips unchanged)" % part.strip())

    def test_r3_shared_button_look(self):
        found = [(s, b) for s, b in self.drawer_chip_rules() if "#sess .sxw.sxo" in s]
        self.assertTrue(found, "R3: no #sess .sxw.sxo chip rule")
        base = [b for s, b in found if ":hover" not in s and ".on" not in s and ".w" not in s]
        self.assertTrue(base and "var(--seg-bg)" in base[0] and "1px solid var(--seg-bd)" in base[0]
                        and "var(--seg-r)" in base[0], "R3: base chip rule must use --seg-bg/--seg-bd/--seg-r with a 1px border")
        for sel, body in found:
            for m in re.finditer(r"background(?:-color)?\s*:\s*([^;]+)", body):
                self.assertRegex(m.group(1).strip(), r"^var\(--seg-[\w-]+\)$", "R3: `%s` fills with %s, not a --seg-* token" % (sel, m.group(1)))
            for m in re.finditer(r"border-radius\s*:\s*([^;]+)", body):
                v = m.group(1)
                self.assertNotIn("999px", v, "R3: `%s` is a pill" % sel)
                for n in re.findall(r"(\d+(?:\.\d+)?)px", v):
                    self.assertLessEqual(float(n), 5, "R3: `%s` radius %spx > 5px" % (sel, n))
            self.assertNotIn("999px", body, "R3: `%s` is a pill" % sel)

    def test_r2_warning_chip_keeps_colour_on_hover(self):
        hov = [s for s, b in self.drawer_chip_rules()
               if any(p.endswith(".stdc.w:hover") and "#sess .sxw.sxo" in p for p in parts(s)) and "var(--stat-warn)" in b]
        self.assertTrue(hov, "R2: warning chip keeps --stat-warn on hover (needs a #sess .sxw.sxo .stdc.w:hover rule)")

    def test_r3_tokens_consumed_not_declared(self):
        for f in FILES:
            self.assertIsNone(re.search(r"--(seg|stat)-[\w-]+\s*:", css(f)), "%s declares a --seg-*/--stat-* token (owned by 05/02)" % f)


if __name__ == "__main__":
    unittest.main()
