"""#291 de-template round 3, slice s2: branch rows, diff commit list, review note, board cards and file history carry
no coloured left stripe; selection stays a tint + weight (or outline) and board-card state a dot in its column's
colour. Reads the shipped CSS/JS only."""
import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FILES = ("80-branch.css", "50-layout-feed.css", "82-review.css", "83-board.css", "85e-filehist.css")
# Selectors under test (R1); `.cres.ccode` is a 1px-style grey code-block edge and stays (R3).
TARGETS = re.compile(r"\.(brr\.on|brdf\.on|brwt\.on|dcm\.on|rvnc|bdc|fhr|fhc)(?![-\w])")
KEEP = (".cres.ccode",)
STATES = ("blk", "run", "rv", "ok")


def raw(*p):
    with open(os.path.join(ROOT, *p), encoding="utf-8") as f:
        return f.read()


def css(name):
    return re.sub(r"/\*.*?\*/", "", raw("web", "css", name), flags=re.S)


def rules(src):
    """[(selector, body)] for every innermost rule (inside @media too)."""
    return [(re.sub(r"\s+", " ", s.strip()), b) for s, b in re.findall(r"([^{}]+)\{([^{}]*)\}", src)]


def px(v):
    m = re.match(r"\s*(\d+(?:\.\d+)?)px", v)
    return float(m.group(1)) if m else None


def stripes(src):
    """Selectors of rules that draw a >= 2px left border unlike the other sides, or an inset left shadow."""
    out = []
    for sel, body in rules(src):
        for m in re.finditer(r"border-left(?:-width)?\s*:\s*([^;]+)", body):
            w = px(m.group(1))
            if w is None or w < 2:
                continue
            other = re.search(r"(?<![-\w])border(?:-width)?\s*:\s*([^;]+)", body)
            if not (other and px(other.group(1)) == w):
                out.append(sel)
        if re.search(r"inset\s+([2-9]|\d{2,})(\.\d+)?px\s+0(px)?\b(?!\s+0\s+[1-9])", body):
            out.append(sel)
    return out


def body_of(name, sel):
    hits = [b for s, b in rules(css(name)) if s == sel]
    return hits[-1] if hits else ""


def token(body):
    m = re.search(r"background\s*:\s*(var\(--[\w-]+[^;]*?\))", body)
    return re.sub(r"\s+", "", m.group(1)) if m else None


class NoStripe(unittest.TestCase):
    def test_r1_detector_catches_planted_stripes(self):
        planted = (".bdc.bd-ok{border-left-color:red}.bdc{border:1px solid #000;border-left-width:3px}"
                   ".brr.on{box-shadow:inset 3px 0 0 #58a6ff}.rvnc{border-left:3px solid var(--nx-info)}")
        self.assertEqual(stripes(planted), [".bdc", ".brr.on", ".rvnc"])

    def test_r1_no_stripe_on_targets(self):
        for f in FILES:
            for sel in stripes(css(f)):
                if sel in KEEP or not TARGETS.search(sel):
                    continue
                self.fail("R1: %s `%s` draws a coloured left stripe" % (f, sel))

    def test_r1_no_left_border_colour_on_cards_or_history(self):
        for f in ("83-board.css", "85e-filehist.css"):
            for sel, body in rules(css(f)):
                if TARGETS.search(sel):
                    self.assertNotRegex(body, r"border-left(-color|-width)?\s*:", "R1: %s `%s` sets a left border" % (f, sel))


class MeaningKept(unittest.TestCase):
    def test_r2_selection_tint_and_weight(self):
        self.assertRegex(body_of("80-branch.css", ".brr.on"), r"outline:\s*1px solid", "R2: .brr.on keeps its 1px outline")
        self.assertRegex(body_of("80-branch.css", "html[data-ui=next] .brwt.on"), r"background\s*:",
                         "R2: .brwt.on selection is a background tint")
        self.assertRegex(body_of("80-branch.css", ".brdf.on b"), r"font-weight:\s*600", "R2: .brdf.on title is bold")
        self.assertRegex(body_of("50-layout-feed.css", ".dcm.on"), r"font-weight:\s*600", "R2: .dcm.on is bold")

    def test_r2_tinted_worktree_meta_not_t3(self):
        # t3 on the 12% info tint measured 4.30:1 on the dark panel.
        self.assertRegex(body_of("80-branch.css", "html[data-ui=next] .brwt.on em"), r"color:\s*var\(--nx-t2\)",
                         "R2: .brwt.on em moves to --nx-t2 on the tint")

    def test_r2_card_dot_matches_column_dot(self):
        self.assertEqual(token(body_of("83-board.css", ".bdc .bdt b::before")),
                         token(body_of("83-board.css", ".bdcol > h4::before")), "R2: idle card dot = idle column dot")
        for st in STATES:
            card = token(body_of("83-board.css", ".bdc.bd-%s .bdt b::before" % st))
            col = token(body_of("83-board.css", ".bdcol.bd-%s > h4::before" % st))
            self.assertIsNotNone(col, "R2: column header dot rule for bd-%s missing" % st)
            self.assertEqual(card, col, "R2: bd-%s card dot %s != column dot %s" % (st, card, col))

    def test_r2_card_title_markup(self):
        self.assertRegex(raw("web", "js", "88b-board.js"), r"<button class=bdt[^>]*>'?\s*[^<]*<b>",
                         "R2: board card title is .bdt b (the dot selector depends on it)")


class StructuralLines(unittest.TestCase):
    def test_r3_branch_pane_divider_stays(self):
        src = css("80-branch.css")
        # The first .brpan rule is the side-pane one; the <1000px @media one stacks the pane and drops the divider.
        first = [b for s, b in rules(src) if s == ".brpan"][0]
        self.assertRegex(first, r"border-left:\s*1px solid", "R3: .brpan 1px divider")
        self.assertIn("html.brpgr .brpan{border-left-color:", re.sub(r"\s+", " ", src), "R3: drag-highlight divider stays")

    def test_r3_code_result_edge_stays(self):
        self.assertRegex(body_of("50-layout-feed.css", ".cres.ccode"), r"border-left:\s*2px solid #2b2d30",
                         "R3: .cres.ccode keeps its grey code-block edge")


class FileHistory(unittest.TestCase):
    def test_r4_commit_rows_distinct(self):
        js = raw("web", "js", "40e-filehist.js")
        m = re.search(r"function fhCommitRow\(c\)\{(.*?)\n\}", js, re.S)
        self.assertTrue(m, "R4: fhCommitRow missing")
        self.assertIn("\u2387", m.group(1), "R4: commit row carries the branch glyph")
        self.assertIn("fhcs", m.group(1), "R4: commit row text uses .fhcs")
        self.assertRegex(body_of("85e-filehist.css", "html[data-ui] .fhp .fhcs"), r"color:\s*var\(--nx-t2\)",
                         "R4: commit row text stays --nx-t2")


if __name__ == "__main__":
    unittest.main()
