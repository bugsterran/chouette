"""R1: every file list draws its icons with the shared 07-file-icons.js builder (fileIco / folderIco): the old letter-tile
`ficon`/`dicon` and their `.fic` styles are gone, and each list file calls the shared builder. Static source checks only."""
import glob
import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _read(p):
    with open(p, encoding="utf-8") as f:
        return f.read()


def _js_code(s):
    # Block and line comments out (comments may name the removed helpers); strings stay.
    return re.sub(r"(?m)^\s*//.*$|\s//\s.*$", "", re.sub(r"/\*.*?\*/", "", s, flags=re.S))


JS = {os.path.basename(p): _js_code(_read(p)) for p in glob.glob(os.path.join(ROOT, "web", "js", "*.js"))}
CSS = {os.path.basename(p): re.sub(r"/\*.*?\*/", "", _read(p), flags=re.S) for p in glob.glob(os.path.join(ROOT, "web", "css", "*.css"))}

# list file -> builders it must call
CALLERS = {
    "30-diff.js": ("fileIco(", "folderIco("),          # diff window list + Structure source tree (dfTreeHtml)
    "35-worklog.js": ("fileIco(", "folderIco("),       # work log written-files tree
    "49d-overview-changes.js": ("fileIco(",),          # Overview «Changes» layer rows
    "77b-timeline-rail.js": ("fileIco(", "folderIco("),  # Timeline rail + Overview «Changes» box (49e reuses it)
    "89-branch-worktree.js": ("fileIco(",),            # branch work unit file rows
}


class Callers(unittest.TestCase):   # R1
    def test_no_letter_tile_left_in_js(self):
        for name, code in JS.items():
            for pat in (r"\bficon\(", r"\bdicon\(", r"\bFTL\b", r"\bconst FT\b", r"class=fic\b", r"class=\"fic\b"):
                self.assertIsNone(re.search(pat, code), name + ": " + pat)

    def test_no_fic_selector_in_css(self):
        for name, css in CSS.items():
            self.assertIsNone(re.search(r"\.fic(?![\w-])", css), name)

    def test_each_list_calls_the_shared_builder(self):
        for name, fns in CALLERS.items():
            for fn in fns:
                self.assertIn(fn, JS[name], name + " " + fn)

    def test_diff_tree_folder_follows_fold(self):
        self.assertIn("folderIco(node.label, !shut)", JS["30-diff.js"])

    def test_icon_spacing_ported_to_ftic(self):
        feed, ovc = CSS["50-layout-feed.css"], CSS["63b-overview-changes.css"]
        sel = re.search(r"([^{}]*\.dfi \.ftic[^{}]*)\{([^{}]*)\}", feed)
        self.assertIsNotNone(sel)
        for s in (".dfd .ftic", ".agtd .ftic", ".agtn .ftic"):
            self.assertIn(s, sel.group(1))
        self.assertIn("margin-right:5px", sel.group(2))
        self.assertIn(".ovcpi .ftic{margin-right:0}", ovc)
        rail = CSS["22b-timeline-rail.css"]
        self.assertIn(".tlgri > .ftic{", rail)
        self.assertIn(".tlgrdir .ftic{", rail)


if __name__ == "__main__":
    unittest.main()
