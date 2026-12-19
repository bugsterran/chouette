"""R5: the drawer, attention, alert and chat stylesheets carry no left stripe (border-left >= 2px or an `inset Npx 0 0`
left shadow, N >= 2) and no rounded card box on those rows. Light twins are derived from these same rules (00-core),
so a stripe removed here is gone in both themes; no other stylesheet may add one back to these rows."""
import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CSS_DIR = os.path.join(ROOT, "web", "css")
FILES = ("60-sessions.css", "62-attention.css", "65-code-compose-alarm.css", "70-health.css")
STRIPE_BORDER = re.compile(r"border-left(?:-width)?\s*:\s*(?:[a-z]+\s+)*([\d.]+)px")
STRIPE_INSET = re.compile(r"inset\s+([\d.]+)px\s+0(?:px)?\s+0")


def css(name):
    with open(os.path.join(CSS_DIR, name), encoding="utf-8") as fh:
        return re.sub(r"/\*.*?\*/", "", fh.read(), flags=re.S)


def rules(src):
    """(selector, body) for every innermost rule; a selector inside @media keeps the @media prefix (harmless here)."""
    return [(s.strip(), b) for s, b in re.findall(r"([^{}]+)\{([^{}]*)\}", src)]


def stripes(body):
    w = [float(x) for x in STRIPE_BORDER.findall(body)] + [float(x) for x in STRIPE_INSET.findall(body)]
    return [x for x in w if x >= 2]


def decl(src, selector):
    m = re.search(r"(?:^|[}\s])" + re.escape(selector) + r"\{([^}]*)\}", src)
    assert m, selector
    return m.group(1)


class NoStripes(unittest.TestCase):
    def test_r5_slice_files_have_no_left_stripe(self):
        for name in FILES:
            for sel, body in rules(css(name)):
                self.assertEqual(stripes(body), [], "%s: %s" % (name, sel))

    def test_r5_no_stripe_added_back_elsewhere(self):
        # rows this slice touched: attention rows, alert cards, chat rows/bubbles, the account band
        row = re.compile(r"\.(atr|card|row|bub|acb)\b")
        for name in sorted(os.listdir(CSS_DIR)):
            if not name.endswith(".css"):
                continue
            for sel, body in rules(css(name)):
                if row.search(sel):
                    self.assertEqual(stripes(body), [], "%s: %s" % (name, sel))

    def test_r5_removed_rules_stay_removed(self):
        s60, s62, s70 = css("60-sessions.css"), css("62-attention.css"), css("70-health.css")
        self.assertNotIn(".acb:is(", s60)               # account band -> account mark next to the name
        self.assertNotIn("s-tool::before", s60)         # running bar -> the pulsing .sd dot alone
        self.assertNotIn(".atr.resp{", s62)             # needs-you bar -> red gutter glyph + word
        self.assertNotIn(".atd", s62)                   # colour-only dot -> shaped glyph
        self.assertNotRegex(s70, r"\.card\.k-")         # per-kind stripe colours -> glyph + word


class FlatRows(unittest.TestCase):
    def test_r5_attention_row_is_a_hairline_row(self):
        b = decl(css("62-attention.css"), "html[data-ui=next] .attn .atr")
        for k in ("border:0", "border-bottom:1px solid var(--stat-rule", "border-radius:0", "background:none"):
            self.assertIn(k, b)

    def test_r5_alert_card_is_a_hairline_row(self):
        b = decl(css("70-health.css"), ".card")
        self.assertIn("border-bottom:1px solid", b)
        self.assertNotIn("border-radius", b)
        self.assertNotIn("border-left", b)

    def test_r5_quote_guides_are_hairlines(self):
        src = css("65-code-compose-alarm.css")
        for sel in (".reply", ".sum"):
            self.assertIn("border-left:1px solid var(--stat-rule", decl(src, sel), sel)

    def test_r5_account_mark_is_text(self):
        src = css("60-sessions.css")
        for sel in (":is(.sx .sacb,.srec .srecac)", ".attn .atac"):
            b = decl(src, sel)
            self.assertIn("color:var(--acc", b, sel)
            for k in ("border", "background", "border-radius"):
                self.assertNotIn(k, b, sel)


if __name__ == "__main__":
    unittest.main()
