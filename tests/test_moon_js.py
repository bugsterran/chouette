"""Rail mark moon phase (web/js/92e-moon.js): age against eclipse syzygies, phase names, path geometry. Runs the file through node."""
import json
import os
import re
import shutil
import subprocess
import unittest
from tests._node import node_e

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# no DOM: the file's boot calls (moonPaint, setInterval, listeners) run against inert stubs
STUBS = """
const T = s => s;
const document = {getElementById: () => null, addEventListener() {}, hidden: false};
const setInterval = () => 0, setTimeout = () => 0;
const UIS = {getItem: () => null};
"""


def _src():
    with open(os.path.join(ROOT, "web/js/92e-moon.js"), encoding="utf-8") as f:
        return f.read()


@unittest.skipUnless(shutil.which("node"), "node not installed")
class MoonJs(unittest.TestCase):
    def js(self, expr):
        src = STUBS + _src() + "\nprocess.stdout.write(JSON.stringify(" + expr + "));"
        r = subprocess.run(node_e(src), capture_output=True, text=True, timeout=20, env=dict(os.environ, TZ="UTC"), encoding="utf-8")
        if r.returncode != 0:
            raise AssertionError(r.stderr)
        return json.loads(r.stdout)

    def age(self, iso):
        return self.js("moonPhase(Date.parse('%s'))" % iso)

    def test_eclipse_syzygies_within_half_a_day(self):
        P = self.js("MOON_P")
        new = self.age("2024-04-08T18:21:00Z")   # total solar eclipse = new moon
        self.assertLess(min(new["age"], P - new["age"]), 0.5)
        self.assertEqual(new["name"], "New moon")
        for iso in ("2024-09-18T02:34:00Z", "2025-03-14T06:55:00Z", "2026-03-03T11:38:00Z"):   # lunar eclipses = full moon
            ph = self.age(iso)
            self.assertLess(abs(ph["age"] - P / 2), 0.5, iso)
            self.assertEqual(ph["name"], "Full moon", iso)
            self.assertGreater(ph["k"], .99, iso)

    def test_known_day(self):
        ph = self.age("2026-10-12T00:00:00Z")   # new moon 2026-10-10
        self.assertTrue(0 < ph["age"] < 2.5, ph)
        self.assertEqual(ph["name"], "New moon")
        self.assertTrue(ph["waxing"])

    def test_pre_epoch_age_is_positive(self):
        ph = self.age("1969-07-20T20:17:00Z")
        self.assertTrue(0 <= ph["age"] < self.js("MOON_P"), ph)

    def test_path_geometry(self):
        P = self.js("MOON_P")
        self.assertEqual(self.js("moonPath(0.2, 16, 16, 12, 0)"), "")   # k < .01: no lit part
        q = self.js("moonPath(%r, 16, 16, 12, 0)" % (P / 4))
        rx = float(re.search(r"A([\d.]+) 12 0 0 \d 16,4Z$", q).group(1))
        self.assertLess(rx, 0.05)   # first quarter: straight terminator
        # waxing = lit limb on the right (sweep 1 from the top); waning = left (sweep 0)
        self.assertTrue(self.js("moonPath(5, 16, 16, 12, 0)").startswith("M16,4A12 12 0 0 1 16,28"))
        self.assertTrue(self.js("moonPath(22, 16, 16, 12, 0)").startswith("M16,4A12 12 0 0 0 16,28"))
        # crescent terminator bulges toward the lit limb (sweep 0), gibbous away from it (sweep 1)
        self.assertRegex(self.js("moonPath(4, 16, 16, 12, 0)"), r"A[\d.]+ 12 0 0 0 16,4Z$")
        self.assertRegex(self.js("moonPath(11, 16, 16, 12, 0)"), r"A[\d.]+ 12 0 0 1 16,4Z$")
        self.assertIn("A12 12 0 1 1", self.js("moonPath(%r, 16, 16, 12, 0)" % (P / 2)))

    def test_path_stays_in_disc_and_finite(self):
        # [R4] the lit path is a clean limb arc + terminator ellipse; the soft edge comes from the mask blur
        paths = self.js("Array.from({length: 30}, (_, a) => moonPath(a + .37, 16, 16, 12))")
        for age, d in enumerate(paths):
            self.assertNotIn("NaN", d)
            self.assertNotIn("Infinity", d)
            for x, y in re.findall(r"([\d.-]+),([\d.-]+)", d):
                self.assertLessEqual(((float(x) - 16) ** 2 + (float(y) - 16) ** 2) ** .5, 12.01, (age, x, y))

    def test_maria_table_and_blobs(self):
        # [R1] ten named near-side maria plus Vaporum/Medii; shapes are fixed, not random
        self.assertEqual(self.js("MARIA.length"), 11)
        blobs = self.js("MARIA.map((m, i) => moonBlob(m[0], m[1], m[2], m[3], m[4], i * 2.3))")
        self.assertEqual(blobs, self.js("MARIA.map((m, i) => moonBlob(m[0], m[1], m[2], m[3], m[4], i * 2.3))"))
        for row, d in zip(self.js("MARIA"), blobs):
            self.assertLess((row[0] ** 2 + row[1] ** 2) ** .5, 1, row)   # centre on the disc
            pts = re.findall(r"([\d.-]+),([\d.-]+)", d)
            self.assertEqual(len(pts), 21, d)   # M + 10 quadratic segments (control + end point)
            for x, y in pts:
                # ⚠Procellarum and Frigoris overhang the limb by up to ~0.25 unit; the disc clip trims it
                self.assertLessEqual(((float(x) - 16) ** 2 + (float(y) - 16) ** 2) ** .5, 12.5, (row, x, y))

    def dom(self, expr):
        # minimal #dot stub: records appended maria, the mask d and the .es class; Date.now is fixed (hourly cycle, TZ=UTC)
        src = """
const T = s => s;
const mk = () => ({kids: [], attrs: {}, get childElementCount(){ return this.kids.length; }, appendChild(c){ this.kids.push(c); }, setAttribute(k, v){ this.attrs[k] = String(v); }});
const G = {'.bmmar': mk(), '.bmesm': mk(), 'path.bmlit': mk(), 'title': {textContent: ''}};
const CLS = new Set();
const EL = Object.assign(mk(), {querySelector: q => G[q] || null, classList: {toggle(c, on){ if(on) CLS.add(c); else CLS.delete(c); }}, addEventListener(){}});
const document = {getElementById: () => EL, addEventListener() {}, hidden: false, createElementNS: () => mk()};
const setInterval = () => 0, setTimeout = () => 0;
const UIS = {getItem: () => null};
let NOW = Date.parse('2026-10-12T07:30:00Z'); Date.now = () => NOW;
const at = m => { NOW = Date.parse('2026-10-12T07:' + String(m).padStart(2, '0') + ':00Z'); moonPaint(); return CLS.has('es'); };
""" + _src() + "\nprocess.stdout.write(JSON.stringify(" + expr + "));"
        r = subprocess.run(node_e(src), capture_output=True, text=True, timeout=20, env=dict(os.environ, TZ="UTC"), encoding="utf-8")
        if r.returncode != 0:
            raise AssertionError(r.stderr)
        return json.loads(r.stdout)

    def test_maria_filled_once(self):
        # [R1] lit maria at half strength, [R2] earthshine maria at .3; a second init adds nothing
        # two explicit calls: the guard is checked even if the load-time call in 92e-moon.js goes away
        mar, esm = self.dom("(moonMariaInit(), moonMariaInit(), [G['.bmmar'].kids.map(p => p.attrs['fill-opacity']), G['.bmesm'].kids.map(p => p.attrs['fill-opacity'])])")
        rows = self.js("MARIA")
        self.assertEqual(mar, ["%.2f" % (r[5] * .5) for r in rows])
        self.assertEqual(esm, ["%.2f" % (r[5] * .3) for r in rows])

    def test_earthshine_below_one_fifth_lit(self):
        # [R2] k < .2 = earthshine: :05 (k≈.07) and :08 (k≈.17) on, :09 (k≈.21) and :30 (full) off
        self.assertEqual(self.js("MOON_ES"), .2)
        self.assertEqual(self.dom("[at(5), at(8), at(9), at(30), at(52)]"), [True, True, False, False, True])
        # [R1] the paint moves only the mask path; new moon draws no lit part
        d_full, d_new = self.dom("[(at(30), G['path.bmlit'].attrs.d), (at(0), G['path.bmlit'].attrs.d)]")
        self.assertIn("A12 12 0 1 1", d_full)
        self.assertEqual(d_new, "")

    def test_tooltip_text(self):
        self.assertEqual(self.js("moonTip({name: 'Waxing crescent', age: 3.4, k: .123})"), "Waxing crescent · day 4 · 12% lit")
        self.assertEqual(self.js("moonTitle({name: 'Full moon', age: 14.2, k: .996})"), "Today's moon: Full moon · day 15 · 100% lit")

    def test_hourly_cycle(self):
        # one lunation per hour on the local clock (TZ=UTC here): :00 new, :15 first quarter, :30 full
        P = self.js("MOON_P")
        self.assertEqual(self.js("moonHourAge(Date.parse('2026-10-12T07:00:00Z'))"), 0)
        self.assertAlmostEqual(self.js("moonHourAge(Date.parse('2026-10-12T07:15:00Z'))"), P / 4, 6)
        self.assertAlmostEqual(self.js("moonHourAge(Date.parse('2026-10-12T07:30:00Z'))"), P / 2, 6)
        self.assertEqual(self.js("moonPath(moonHourAge(Date.parse('2026-10-12T07:00:20Z')), 16, 16, 12, 0)"), "")   # new: no lit part
        self.assertIn("A12 12 0 1 1", self.js("moonPath(moonHourAge(Date.parse('2026-10-12T07:30:00Z')), 16, 16, 12, 0)"))
        self.assertLess(self.js("moonHourAge(Date.parse('2026-10-12T07:59:59Z'))"), P)
        self.assertFalse(self.js("moonReal()"))


if __name__ == "__main__":
    unittest.main()
