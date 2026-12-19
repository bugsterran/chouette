"""#285 de-template round 2 (slice s2): Structure (79, 79f) and Timeline (21, 22b) CSS and the Pipelines run-row selection
(43 tr.on) carry no coloured left stripe (border-left >=2px unequal to the other sides, or an inset Npx 0 shadow, N>=2);
state stays a coloured var(--stat-*) word, selection a background tone + weight 600. Reads the shipped CSS only."""
import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FILES = ("79-structure-arch.css", "79f-structure-arch-focus-html.css", "21-timeline-plrun.css", "22b-timeline-rail.css")


def css(name):
    with open(os.path.join(ROOT, "web", "css", name), encoding="utf-8") as f:
        return re.sub(r"/\*.*?\*/", "", f.read(), flags=re.S)


def rules(src):
    """[(selector, body)] for every innermost rule (inside @media too)."""
    return [(re.sub(r"\s+", " ", s.strip()), b) for s, b in re.findall(r"([^{}]+)\{([^{}]*)\}", src)]


def rule(name, sel):
    hits = [b for s, b in rules(css(name)) if s == sel]
    assert len(hits) == 1, (name, sel, len(hits))
    return hits[0]


LEFT = re.compile(r"border-left(?:-width)?:\s*(?:\w+\s+)?(\d+(?:\.\d+)?)px")
INSET = re.compile(r"inset\s+(\d+(?:\.\d+)?)px\s+0(?:px)?\b")
# R4 allow-list: structural 1px grey lines in other files; kept explicit so a later scan of those files does not flag them.
R4_ALLOW = {("75-structure.css", "blockquote"), ("20-timeline.css", ".tlax"), ("20-timeline.css", ".tlclr")}


def stripe(body):
    """Text of a left stripe in one rule body, or None."""
    for m in LEFT.finditer(body):
        if float(m.group(1)) >= 2 and not re.search(r"(?<![-\w])border:\s*[^;]*?\b" + re.escape(m.group(1)) + r"px", body):
            return m.group(0)
    m = INSET.search(body)
    if m and float(m.group(1)) >= 2:
        return m.group(0)
    return None


class NoStripe(unittest.TestCase):
    def test_r1_slice_files_have_no_left_stripe(self):
        for f in FILES:
            rs = rules(css(f))
            self.assertTrue(rs, f)
            for s, b in rs:
                if any(f == a and s.endswith(x) for a, x in R4_ALLOW):
                    continue
                self.assertIsNone(stripe(b), "R1 coloured left stripe in %s: %s" % (f, s))

    def test_r1_pipeline_run_row_selection(self):
        # Only the run-row selection is in scope; the other 43-pipeline stripes are later follow-ups.
        rs = [(s, b) for s, b in rules(css("43-pipeline.css")) if "plrtb tr.on" in s]
        self.assertTrue(rs)
        for s, b in rs:
            self.assertIsNone(stripe(b), "R1 coloured left stripe in 43-pipeline.css: " + s)
            self.assertNotIn("box-shadow", b, s)

    def test_r1_detector_catches_known_shapes(self):
        self.assertTrue(stripe("border-left:3px solid red"))
        self.assertTrue(stripe("box-shadow:inset 2.4px 0 0 red"))
        self.assertTrue(stripe("border:2px solid red;border-left-width:4px"))
        self.assertIsNone(stripe("border:2px solid red"))
        self.assertIsNone(stripe("border-left:1px solid grey"))
        self.assertIsNone(stripe("box-shadow:inset 0 0 0 1px red"))


class KeepsMeaning(unittest.TestCase):
    def test_r4_event_list_guide_is_1px_rule(self):
        self.assertIn("border-left:1px solid var(--nx-rule", rule("79-structure-arch.css", ".archev"))

    def test_r2_severity_word_uses_stat_tokens(self):
        f = "79-structure-arch.css"
        for sel, tok in ((".archckl .archcks", "--stat-warn"),
                         (".archckl li.critical .archcks,.archckl li.high .archcks", "--stat-fail"),
                         (".archckl li.low .archcks", "--stat-idle")):
            b = rule(f, sel)
            self.assertIn("color:var(" + tok, b, sel)
            self.assertNotRegex(b, r"#[0-9a-fA-F]{3,8}", sel)
        # --stat-* are consumed here, never declared (02-status.css owns them)
        for f2 in FILES:
            self.assertNotRegex(css(f2), r"--stat-[\w-]+\s*:", f2)

    def test_r2_selection_is_background_and_weight(self):
        for f, sel in (("79-structure-arch.css", ".archfv button.on"),
                       ("43-pipeline.css", ".plrtb tr.on td")):
            b = rule(f, sel)
            self.assertIn("background:", b, sel)
            self.assertIn("font-weight:600", b, sel)
        # rail group: tone on the group, weight on its header button only
        f = "22b-timeline-rail.css"
        self.assertIn("background:", rule(f, ".tlgrg.tlghi"))
        self.assertIn("font-weight:600", rule(f, ".tlgrg.tlghi > .tlgrgh"))

    def test_r2_rail_file_rows_keep_their_weight(self):
        # file rows inherit font from .tlgrg, so a weight there flips every row bold on each Gantt hover
        self.assertNotIn("font-weight", rule("22b-timeline-rail.css", ".tlgrg.tlghi"),
                         "R2: file rows keep their weight (weight goes on .tlgrgh only)")

    def test_r2_in_out_heads_stay_bold(self):
        self.assertIn("font-weight:600", rule("79-structure-arch.css", ".archnxd>.archnxb"))

    def test_r2_focus_box_even_border(self):
        f = "79f-structure-arch-focus-html.css"
        b = rule(f, ".archfh .archfh-n")
        self.assertIn("border:1px solid color-mix(in srgb,var(--ac)", b)
        self.assertIn("background:color-mix(in srgb,var(--ac)", b)
        self.assertIn("border:2px solid", rule(f, ".archfh .archfh-n[data-on]"))

    def test_r2_run_dot_carries_run_colour(self):
        f = "21-timeline-plrun.css"
        b = rule(f, ".tlrs.tlrpl > .tlnm::before")
        self.assertIn("background:var(--tlpl-ac)", b)
        self.assertIn("flex:none", b)
        self.assertIn("border-radius:50%", b)
        # the dot must not push the name onto its own line in the wrapping name cell
        self.assertIn("max-width:calc(100% - 12px)", rule(f, ".tlrs.tlrpl > .tlnm > b"))
        self.assertNotIn("padding-left", "".join(b for s, b in rules(css(f)) if s == ".tlrs.tlrpl > .tlnm"))


if __name__ == "__main__":
    unittest.main()
