"""tpl_el: EL find/parse/eval for template previews (R2, R4)."""
import random
import unittest
from unittest import mock

from tests._load import chouette

EL = chouette("tpl_el")


def ev(expr, scope=None):
    return EL.el_eval(EL.el_parse(expr), scope or {})


class Find(unittest.TestCase):
    def test_r2_balanced_and_escaped(self):
        t = 'a ${x["}"]} b \\${lit} #{y} ${open'
        self.assertEqual([e for _, _, e in EL.el_find(t)], ['x["}"]', "y"])
        parts = EL.el_split(t)
        self.assertEqual(parts[0], "a ")
        self.assertIn(" b ${lit} ", parts[2])                          # backslash dropped, stays text
        self.assertTrue(parts[-1].endswith("${open"))                  # unclosed = text

    def test_r2_too_long_stays_text(self):
        self.assertEqual(EL.el_find("${" + "a" * (EL.EL_LEN_MAX + 5) + "}"), [])

    def test_unclosed_openers_are_not_scanned_each(self):
        real, calls = EL.el_end, []
        with mock.patch.object(EL, "el_end", lambda t, i: calls.append(i) or real(t, i)):
            self.assertEqual(EL.el_find("${" * 5000), [])
        self.assertEqual(len(calls), EL.SCAN_FAILS)

    def test_table_answers_like_the_scan(self):
        rnd = random.Random(7)
        for lim in (3, 40, 2000):
            with mock.patch.object(EL, "EL_LEN_MAX", lim), mock.patch.object(EL, "SCAN_FAILS", 1):
                for _ in range(300):
                    t = "".join(rnd.choice(["${", "#{", "{", "}", "'", '"', "\\", "a"]) for _ in range(40))
                    ends = EL.ElEnds(t)
                    ends._build()
                    at = [i for i in range(len(t)) if t[i:i + 2] in ("${", "#{")]
                    self.assertEqual([ends.end(i) for i in at], [EL.el_end(t, i) for i in at], t)


class Eval(unittest.TestCase):
    SC = {"a": {"b": [{"c": "deep"}]}, "n": 3, "s": "", "l": [1, 2], "on": True, "st": "ACTIVE"}

    def test_r2_paths(self):
        self.assertEqual(ev("a.b[0].c", self.SC), "deep")
        self.assertEqual(ev("a['b'][0]['c']", self.SC), "deep")
        self.assertEqual(ev("requestScope.n", self.SC), 3)
        self.assertIsNone(ev("a.zz.yy", self.SC))                      # missing -> None
        self.assertEqual(EL.el_str(ev("missing", self.SC)), "")        # prints ""
        self.assertIsNone(ev("l[9]", self.SC))

    def test_r2_operators(self):
        sc = self.SC
        self.assertTrue(ev("empty s", sc))
        self.assertTrue(ev("empty missing", sc))
        self.assertFalse(ev("empty l", sc))
        self.assertTrue(ev("not empty l", sc))
        self.assertTrue(ev("!false", sc))
        self.assertTrue(ev("st eq 'ACTIVE'", sc))
        self.assertTrue(ev("st ne 'X'", sc))
        self.assertTrue(ev("n == 3 && on", sc))
        self.assertTrue(ev("n == 3 and on", sc))
        self.assertTrue(ev("false || on", sc))
        self.assertTrue(ev("false or on", sc))
        self.assertEqual(ev("on ? 'y' : 'n'", sc), "y")
        self.assertEqual(ev("n gt 5 ? 'big' : 'small'", sc), "small")
        self.assertEqual(ev("n * 2 + 1", sc), 7)
        self.assertEqual(EL.el_str(ev("n / 2", sc)), "1.5")
        self.assertEqual(ev("-7 % 3", sc), -1)                          # Java remainder
        self.assertTrue(ev("n >= 3 and n le 3", sc))
        self.assertEqual(ev("fn:length(l)", sc), 2)
        self.assertEqual(ev("fn:toUpperCase(st)", sc), "ACTIVE")
        self.assertTrue(ev("fn:contains(st, 'TIV')", sc))
        self.assertEqual(ev("fn:trim('  x ')", sc), "x")

    def test_r4_escape_xml_is_safe(self):
        v = ev("fn:escapeXml('<b>')")
        self.assertIsInstance(v, EL.Safe)
        self.assertEqual(v, "&lt;b&gt;")

    def test_r2_errors(self):
        for bad in ("a.b(", "a.size()", "fn:nope(1)", "x = 1", "1 +", "(a", "a instanceof b", ""):
            with self.assertRaises(EL.ElError, msg=bad):
                EL.el_parse(bad)
        with self.assertRaises(EL.ElError):
            ev("1 / 0")
        with self.assertRaises(EL.ElError):
            ev("'abc' + 1")

    def test_r2_depth_cap(self):
        ok = "(" * 10 + "1" + ")" * 10
        self.assertEqual(ev(ok), 1)
        with self.assertRaises(EL.ElError):
            EL.el_parse("(" * (EL.EL_DEPTH_MAX + 1) + "1" + ")" * (EL.EL_DEPTH_MAX + 1))
        with self.assertRaises(EL.ElError):
            EL.el_parse("!" * (EL.EL_DEPTH_MAX + 1) + "x")


class Paths(unittest.TestCase):
    def test_r3_roles(self):
        got = EL.el_paths(EL.el_parse("not empty u.tags && st eq 'ON' ? a.b[0].c : fn:length(items)"))
        self.assertIn((("u", "tags"), "empty"), got)
        self.assertIn((("st",), 'cmp:"ON"'), got)
        self.assertIn((("a", "b", 0, "c"), "val"), got)
        self.assertIn((("items",), "list"), got)
        self.assertEqual(EL.el_paths(EL.el_parse("sessionScope.user.id")), [(("user", "id"), "val")])
        self.assertEqual(EL.el_paths(EL.el_parse("x != null")), [(("x",), "val")])


if __name__ == "__main__":
    unittest.main()
