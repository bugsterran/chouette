"""R4: chat posts (web/js/10-feed.js bubble) stay bubbles with avatars, own posts on the right; the per-message «Room» pill
is gone (a DM keeps its «→ to» pill); every mailbox value is escaped; no left stripe on the bubbles."""
import json
import os
import re
import shutil
import subprocess
import unittest

from tests._i18n_js import i18n_prelude
from tests._load import js_fn
from tests._node import node_e

STUBS = r"""
function T(s){ return s; }
function esc(s){ return String(s == null ? '' : s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;'); }
const hm = t => 'H' + t, nmSty = w => ' style="color:hue-' + w.length + '"';   // real nmSty/avSty emit a numeric hue only
const avSty = w => ' style="bg:hue-' + w.length + '"', ini = w => String(w).slice(0, 2);
function waiting(){ return false; } function mbody(m){ return m.body || ''; } function digest(){ return {long: false}; }
const md = esc, inline = esc, stripTag = s => s; function receipt(){ return ''; }
let MSGS = [], place = 'room:r';
"""


def m(i, frm, t, **k):
    return dict({"id": "m%d" % i, "from": frm, "t": t, "room": "r", "to": "", "role": "", "body": "b%d" % i,
                 "mine": False, "selfaddr": False}, **k)


def bubble(msg, place="room:r"):
    js = (STUBS + js_fn("bubble") + "\nplace = %s;\nprocess.stdout.write(JSON.stringify(bubble(%s, false)));"
          % (json.dumps(place), json.dumps(msg)))
    r = subprocess.run(node_e(js), capture_output=True, text=True, timeout=20, encoding="utf-8")
    if r.returncode:
        raise AssertionError(r.stderr)
    return json.loads(r.stdout)


@unittest.skipUnless(shutil.which("node"), "node not installed")
class ChatBubbles(unittest.TestCase):
    def test_r4_bubble_and_avatar_present(self):
        h = bubble(m(1, "ann", 10, role="dev", thread="t1"))
        self.assertRegex(h, r'^<div class="row" data-id="m1" data-t="10"><div class=av style="bg:hue-3">an</div><div class=col>')
        self.assertIn("<div class=bub>", h)
        self.assertIn('<span class="pill thp" title="Thread · t1">t1</span>', h)   # thread pill kept

    def test_r4_own_post_on_the_right(self):
        self.assertTrue(bubble(m(1, "ann", 10, mine=True)).startswith('<div class="row me"'))

    def test_r4_room_pill_only_outside_its_room(self):
        h = bubble(m(1, "ann", 10, room="release"), place="room:release")
        self.assertNotIn("Room ", h)   # the open room: no pill on every bubble
        self.assertNotIn("release", h)
        self.assertNotIn("<span class=pill>", h)
        # search from the room list mixes every room's posts: the pill names each one (escaped)
        a = bubble(m(1, "ann", 10, room="re<b>l"), place="all")
        self.assertIn("<span class=pill>Room re&lt;b&gt;l</span>", a)
        self.assertNotIn("re<b>l", a)
        self.assertIn("<span class=pill>Room x</span>", bubble(m(1, "ann", 10, room="x"), place="dm"))

    def test_r4_dm_keeps_recipient(self):
        d = bubble(m(1, "ann", 10, room="", to="bo<b>"))
        self.assertIn("<span class=pill>→ bo&lt;b&gt;</span>", d)

    def test_r4_values_escaped(self):
        h = bubble(m(1, "<b>x", 10, role="<i>r", thread="<u>t"))
        self.assertIn(">&lt;b&gt;x</b>", h)
        self.assertIn(">&lt;b</div>", h)                 # avatar initials
        self.assertIn('data-who="&lt;b&gt;x"', h)
        self.assertIn("<span>&lt;i&gt;r</span>", h)
        self.assertIn(">&lt;u&gt;t</span>", h)
        for raw in ("<b>x", "<i>r", "<u>t"):
            self.assertNotIn(raw, h)


@unittest.skipUnless(shutil.which("node"), "node not installed")
class DigestMeta(unittest.TestCase):
    def meta(self, src, lang="'en'"):
        js = (i18n_prelude(lang) + "\n" + js_fn("fmtChars") + "\n" + js_fn("digest")
              + "\nprocess.stdout.write(JSON.stringify(digest(%s).meta));" % json.dumps(src))
        r = subprocess.run(node_e(js), capture_output=True, text=True, timeout=20, encoding="utf-8")
        if r.returncode:
            raise AssertionError(r.stderr)
        return json.loads(r.stdout).split(" · ")[1:]

    def test_rows_in_a_run_are_one_table(self):
        tbl, code = "| a | b |\n|---|---|\n| 1 | 2 |\n", "```\n| x | y |\n```\n"
        self.assertEqual(self.meta(tbl), ["1 table"])
        self.assertEqual(self.meta(tbl + "text\n" + tbl), ["2 tables"])
        self.assertEqual(self.meta(tbl + code + tbl + code), ["2 tables", "2 code blocks"])
        self.assertEqual(self.meta("plain text"), [])
        self.assertEqual(self.meta(code), ["1 code block"])
        self.assertEqual(self.meta(tbl + code, "'ko'"), ["\ud45c 1", "\ucf54\ub4dc 1"])


class ChatBubblesCss(unittest.TestCase):
    def test_long_unbroken_subject_wraps(self):
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(os.path.join(root, "web", "css", "60-sessions.css"), encoding="utf-8") as fh:
            self.assertRegex(fh.read(), r"\n\.bub\{[^}]*overflow-wrap:anywhere")

    def test_r4_bubbles_without_left_stripe(self):
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(os.path.join(root, "web", "css", "60-sessions.css"), encoding="utf-8") as fh:
            src = re.sub(r"/\*.*?\*/", "", fh.read(), flags=re.S)
        self.assertIn(".row.me{flex-direction:row-reverse}", src)
        self.assertRegex(src, r"(^|\n)\.bub\{background:")
        self.assertRegex(src, r"(^|\n)\.av\{")
        for sel, body in re.findall(r"([^{}]*\.(?:bub|row|av)\b[^{}]*)\{([^}]*)\}", src):
            self.assertNotRegex(body, r"border-left(-width)?:|inset\s+[1-9]", sel)


if __name__ == "__main__":
    unittest.main()
