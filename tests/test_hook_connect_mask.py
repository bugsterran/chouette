"""What a settings preview may print (chouette/hook_connect.py `_diff`, shared by Connect, Harness «Remove» and `setup-claude`).

⚠Pure text in, text out, or a tmp file: no real settings file is read.
"""
import json
import os
import shutil
import tempfile
import unittest
from unittest import mock

from tests._load import chouette

HC = chouette("hook_connect")
HR = chouette("hook_remove")
SR = chouette("setup_remove")

M = "MARKER-7"
OURS = {"type": "command", "command": "python3 /x/hooks/pl_flow.py", "timeout": 5}
# every place a value of someone else's hook can sit, numbers under env too
THEIRS = {"type": "http", "url": "https://h.example/p?token=" + M, "headers": {"Authorization": M, "type": M, "n": [M, {"matcher": M}]},
          "env": {"K": M, "N": 424242}, "command": "curl -H " + M, "timeout": 7}
RAW = ("\u2028", "\u2029", "\x85")      # legal raw in a JSON string, a line end for splitlines()


def _layouts(obj):
    """{name: settings text} with a secret beside `hooks` as well."""
    wide = json.dumps(obj, indent=2, ensure_ascii=False)
    return {"one line": json.dumps(obj, ensure_ascii=False), "multi-line": wide + "\n", "crlf": wide.replace("\n", "\r\n") + "\r\n",
            "lone cr": wide.replace("\n", "\r"), "hooks on one line": '{\n  "env": {"K": "%s"},\n  "hooks": %s\n}\n' % (
                M, json.dumps(obj["hooks"], ensure_ascii=False))}


class Mask(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="chouette-hcm-")
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def _clean(self, diff, why):
        for s in (M, "424242", "h.example"):
            self.assertNotIn(s, diff, why)

    def test_remove_shows_only_the_removed_entry(self):
        """Neighbours in the same group, the same event and another event; the diff has the cut entry, its env and nothing of theirs."""
        cut = dict(OURS, env={"MINE": "readable"})
        obj = {"env": {"K": M}, "hooks": {"Stop": [{"matcher": "Bash", "hooks": [THEIRS, cut, THEIRS]}, {"hooks": [THEIRS]}],
                                          "PreToolUse": [{"hooks": [THEIRS]}]}, "z": M}
        for name, text in _layouts(obj).items():
            new, diff = HR.cut(text.encode("utf-8"), obj if name != "hooks on one line" else json.loads(text), [("Stop", 0, 1)], "s.json")
            self._clean(diff, name)
            self.assertIn(OURS["command"], diff, name)
            self.assertIn("readable", diff, name)
            self.assertIn(M, new.decode("utf-8"), name)      # masked on screen only
            self._clean(SR._preview_of(text.encode("utf-8"), new, json.loads(text), [("Stop", 0, 1, "p")], "s.json"), name)

    def test_connect_shows_only_the_added_entries(self):
        for plat, theirs in (("cursor", [THEIRS]), ("copilot", [THEIRS]), ("codex", [{"env": {"K": M}, "hooks": [THEIRS]}]),
                             ("gemini", [{"matcher": "*", "hooks": [THEIRS]}])):
            tpl = HC._template(plat)
            ev = next(iter(tpl))
            obj = {"env": {"K": M}, "hooks": {ev: theirs, "Mine": theirs, "Odd": [{"x": M}]}}
            for name, text in _layouts(obj).items():
                p = os.path.join(self.tmp, "s.json")
                with open(p, "w", encoding="utf-8", newline="") as f:
                    f.write(text)
                with mock.patch.object(HC, "_linked", lambda *a: False):
                    pl = HC._plan(plat, p)
                self.assertIsNone(pl["err"], (plat, name))
                self._clean(pl["diff"], (plat, name))
                self.assertIn("ext_hook.py", pl["diff"], (plat, name))

    def test_odd_event_shape_is_refused(self):
        """An event that is no list, used by the template or not: the same one-line refusal for dry run and apply, the file untouched."""
        p = os.path.join(self.tmp, "hooks.json")
        with mock.patch.object(HC, "HC_FILES", {plat: p for plat, _n in HC.PLATS}), \
                mock.patch.object(HC, "TRASH_DIR", os.path.join(self.tmp, "trash")):
            for plat, _n in HC.PLATS:
                for ev in (next(iter(HC._template(plat))), "Mine"):
                    for odd in ({"x": M}, None, M):
                        raw = json.dumps({"hooks": {ev: odd}}).encode("utf-8")
                        with open(p, "wb") as f:
                            f.write(raw)
                        want = (400, {"ok": False, "err": "hooks.{ev} is not a list — fix it by hand", "vars": {"ev": ev}})
                        self.assertEqual(HC.connect({"plat": plat, "dry": True}), want)
                        self.assertEqual(HC.connect({"plat": plat, "dry": False, "base": HC._sha(raw)}), want)
                        self.assertEqual(HC._state(plat, p), ("unreadable", want[1]["err"]))
                        with open(p, "rb") as f:
                            self.assertEqual(f.read(), raw)
            self.assertEqual(os.listdir(self.tmp), ["hooks.json"])      # no backup, no temp file

    def test_raw_line_separators_do_not_unmask(self):
        """A raw U+2028, U+2029 or U+0085 in a value: neither beside `hooks`, nor in a kept entry, is the rest printed."""
        for ch in RAW:
            v = "a" + ch + M
            obj = {"env": {"K": v}, "hooks": {"Stop": [{"hooks": [dict(THEIRS, command=v, env={"K": v}), OURS]}]}, "z": v}
            for name, text in _layouts(obj).items():
                d = json.loads(text)
                _new, diff = HR.cut(text.encode("utf-8"), d, [("Stop", 0, 1)], "s.json")
                self._clean(diff, (hex(ord(ch)), name))
                self.assertIn(OURS["command"], diff, (hex(ord(ch)), name))

    def test_lines_are_cut_at_json_line_ends_only(self):
        self.assertEqual(HC._lines("a\r\nb\nc\rd\n\ne"), ["a\r\n", "b\n", "c\r", "d\n", "\n", "e"])
        self.assertEqual((HC._lines(""), HC._lines("a\n")), ([], ["a\n"]))
        for ch in RAW + ("\x0b", "\x0c"):
            self.assertEqual(HC._lines("a%sb\n" % ch), ["a%sb\n" % ch])
            # not valid JSON with \x0b or \x0c: the line-by-line mask has to hold as well
            diff = HC._diff("", '{\n"k": "a%s%s"\n}\n' % (ch, M), "s", set(), set())
            self.assertNotIn(M, diff, hex(ord(ch)))

    def test_an_entry_written_another_way_is_still_kept(self):
        """The rewrite normalises escapes, floats and repeated keys: the entry is the same one, not an edited one."""
        one = '{"type": "command", "command": "\\u004d%s", "timeout": 5e0, "env": {"K": "%s"}, "env": {"K": "%s"}}' % (M, M, M)
        text = '{"hooks": {"Stop": [{"hooks": [%s, %s]}]}}' % (one, json.dumps(OURS))
        _new, diff = HR.cut(text.encode("utf-8"), json.loads(text), [("Stop", 0, 1)], "s.json")
        self._clean(diff, "escapes")
        self.assertIn(OURS["command"], diff)

    def test_labels_stay_readable(self):
        obj = {"hooks": {"Stop": [{"matcher": "Bash", "hooks": [THEIRS, OURS]}]}}
        _new, diff = HR.cut(json.dumps(obj, indent=2).encode("utf-8"), obj, [("Stop", 0, 1)], "s.json")
        self.assertIn('"timeout": 7', diff)
        self.assertIn('"command": "…"', diff)
        _new, diff = HR.cut(json.dumps(obj).encode("utf-8"), obj, [("Stop", 0, 1)], "s.json")
        self.assertIn('+      "matcher": "Bash"', diff)
        self.assertIn('"type": "http"', diff)


if __name__ == "__main__":
    unittest.main()
