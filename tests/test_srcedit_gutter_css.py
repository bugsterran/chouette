"""Source edit box (75c): the gutter and the textarea outrank `.dbody pre` (50) and share font and top padding, so numbers stay on their lines."""
import os
import re
import unittest

from tests._load import ROOT

BBS = "html[data-ui=next][data-ui][data-look=bbs] "
GUT, TXT = ".sedw .sedg", ".sedw .sedt"


def rules(name):
    """[(selector, {prop: value})] in file order, one entry per selector of a list; plain rules only."""
    with open(os.path.join(ROOT, "web", "css", name), encoding="utf-8") as fh:
        src = re.sub(r"/\*.*?\*/", "", fh.read(), flags=re.S)
    out = []
    for m in re.finditer(r"([^{}]+)\{([^{}]*)\}", src):
        d = dict((k.strip(), v.strip()) for k, v in (p.split(":", 1) for p in m.group(2).split(";") if ":" in p))
        out += [(s.strip(), d) for s in m.group(1).split(",")]
    return out


def spec(sel):
    """(classes + attributes, tags); enough for the selectors used here (no ids, no :is)."""
    cls = len(re.findall(r"\.[\w-]+|\[[^\]]+\]", sel))
    return cls, len(re.findall(r"(?:^|\s)[a-z]+", sel))


def box(rs, sel):
    """Top and bottom padding, font, margin and the rest as the cascade leaves them for one exact selector."""
    out = {}
    for s, d in rs:
        if s != sel:
            continue
        for k, v in d.items():
            if k == "padding":
                p = v.split()
                out["padding-top"], out["padding-bottom"] = p[0], p[2] if len(p) > 2 else p[0]
            else:
                out[k] = v
    return out


def px(v):
    return int(re.match(r"(\d+)(?:px)?$", v).group(1))


class GutterCss(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = rules("75c-structure-edit.css")
        cls.g, cls.t = box(cls.base, GUT), box(cls.base, TXT)

    def test_outranks_the_popup_pre_rule(self):
        pre = [(s, d) for s, d in rules("50-layout-feed.css") if s == ".dbody pre"]
        self.assertEqual(len(pre), 1)
        for sel in (GUT, TXT):
            self.assertGreater(spec(sel), spec(pre[0][0]))
        own = set(self.g) | {"overflow-x" if "overflow" in self.g else "", "padding" if "padding-top" in self.g else ""}
        self.assertLessEqual(set(pre[0][1]), own)   # everything the popup rule sets is set again
        self.assertEqual([s for s, _ in self.base if s in (".sedg", ".sedt")], [])   # one class loses to it

    def test_same_line_grid(self):
        for k in ("font", "padding-top", "margin", "border", "border-radius"):
            self.assertIsNotNone(self.g.get(k), k)
            self.assertEqual(self.g[k], self.t.get(k), k)
        self.assertRegex(self.g["font"], r"^12px/1\.5 ")
        self.assertEqual((self.g["margin"], self.g["border"], self.g["border-radius"]), ("0", "0", "0"))
        self.assertIn("border-right", self.g)
        for d in (self.g, self.t):
            self.assertNotIn("line-height", d)
            self.assertNotIn("border-top", d)

    def test_gutter_scrolls_as_far_as_the_text(self):
        # a 15px always-visible horizontal scrollbar shortens the textarea only
        self.assertGreaterEqual(px(self.g["padding-bottom"]) - px(self.t["padding-bottom"]), 15)

    def test_bbs_look_keeps_the_grid(self):
        rs = rules("97d-look-bbs-structure.css")
        g, t = box(rs, BBS + GUT), box(rs, BBS + TXT)
        self.assertEqual(g["padding-top"], t["padding-top"])
        self.assertGreaterEqual(px(g["padding-bottom"]) - px(t["padding-bottom"]), 15)
        self.assertEqual((g["border-width"], t["border"]), ("0 1px 0 0", "0"))


if __name__ == "__main__":
    unittest.main()
