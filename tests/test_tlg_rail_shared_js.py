"""Overview «Changes» box = the Timeline rail renderer (77b tlgRailPanelHtml over tlgRailSessOf(SESS)): same markup classes,
same groups and +/- counts as the Gantt rows, same fold keys; 77 tlgNextRepos (the Overview fetch queue) and tlgPaint routing."""
import os
import re
import shutil
import unittest

from tests._load import js_all, js_fn
from tests import test_tlg_rail_js as rail
from tests import test_tlg_rail_queue_js as queue

# Baseline badge (77 tlgBaseLabel) so the header shows «Uncommitted» like the Timeline rail.
BASE = "\n".join([re.search(r"^const TLG_BASES = .*$", js_all(), re.M).group(0), "const tlgBase = 'head';",
                  "const TLG_KIND = {head: 'head', start: 'start', branch: 'remote', remote: 'upstream'};",
                  js_fn("tlgBaseText"), js_fn("tlgBaseLabel")]) + "\n"
# Claude Code SESS rows carry plat 'cc'; their Gantt rows carry none.
CC = "SESS[0].plat = 'cc'; SESS[2].plat = 'cc';"
OV = "const OVS = () => tlgRailSessOf(SESS);"
ROWS = "gs => gs.map(g => [g.key, g.files.map(x => [x.e.ck, x.f.path, x.f.add, x.f.del])])"


@unittest.skipUnless(shutil.which("node"), "node not installed")
class TlgRailShared(unittest.TestCase):
    def test_r1_overview_panel_markup(self):
        r = rail.run(BASE + CC + OV + "R.h = tlgRailPanelHtml(OVS(), {tl: false, hid: 'ovth', title: 'Files <x>', empty: 'E'});")
        h = r["h"]
        self.assertTrue(h.startswith('<div class=tlgrp><div class=tlgrh title="Files &lt;x&gt;"><b id="ovth" tabindex=-1>Changes</b>'), h[:200])
        self.assertIn("<span class=tlgrhn>3</span>", h)
        self.assertIn('<span class="tlgbk">Uncommitted</span>', h)
        self.assertRegex(h, r"<button type=button class=tlgrfa data-tlgrfa title=\"[^\"]*\">Collapse all</button></div><div class=tlgrb>")
        self.assertIn('data-tlgrgf data-k="S|/r/a"', h)
        self.assertIn('data-tlgrf data-ck="/r/a" data-p="src/x.js"', h)
        for rid in ("tlgrx", "tlgrgp", "id=tlgrb", "id=tlgrp", "role=region", "id=tlgrfa", "id=tlgrhn"):
            self.assertNotIn(rid, h)
        e = rail.run(BASE + "SESS.forEach(x => { x.wrepos = []; }); R.h = tlgRailPanelHtml(tlgRailSessOf(SESS), {empty: 'No <live>'});")["h"]
        self.assertIn("<div class=tlgrs>No &lt;live&gt;</div>", e)
        self.assertNotIn("<b id=", e)

    def test_r1_timeline_rail_uses_the_same_panel(self):
        r = rail.run(BASE + "R.h = tlgRailHtml(); R.p = tlgRailPanelHtml(null, {tl: true, title: 'Files changed by the sessions on the timeline'});")
        self.assertTrue(r["h"].endswith(r["p"] + "</div>"))
        for k in ('<div class=tlgrp id=tlgrp role=region aria-label="Changes">', "id=tlgrgp", "<span class=tlgrhn id=tlgrhn>3</span>",
                  "class=tlgrfa id=tlgrfa data-tlgrfa", "id=tlgrx", "<div id=tlgrb class=tlgrb>", '<span class="tlgbk">Uncommitted</span>'):
            self.assertIn(k, r["p"])
        # Non-goal of the Overview picker: the Timeline rail header keeps its text label, no <select>.
        self.assertIn('<span class=tlgrhn id=tlgrhn>3</span><span class="tlgbk">Uncommitted</span><button type=button class=tlgrfa', r["p"])
        self.assertNotIn("<select", r["h"])

    def test_r2_same_files_and_counts_as_the_timeline(self):
        r = rail.run(CC + OV + "const rows = " + ROWS + "; R.tl = rows(tlgRailGroups()); R.ov = rows(tlgRailGroups(OVS()));"
                     "R.n = [tlgRailCount(), tlgRailCount(OVS())]; R.rp = [tlgRailRepos(), tlgRailRepos(OVS())];"
                     "R.k = OVS().map(s => [s.key, s.plat, s.sids]);")
        self.assertEqual(r["ov"], r["tl"])
        self.assertEqual(r["tl"], [["S|/r/a", [["/r/a", "src/x.js", 3, 1], ["/r/a", "z.md", 2, 2]]], ["S|pi|/r/b", [["/r/b", "lib/<b>y.py", 1, 0]]]])
        self.assertEqual(r["n"], [3, 3])
        self.assertEqual(r["rp"][0], r["rp"][1])
        self.assertEqual(r["k"], [["S|/r/a", "", ["s1"]], ["S|pi|/r/b", "pi", ["s2"]], ["S|/r/c", "", ["s3"]]])

    def test_r2_rows_sharing_a_key_merge_and_unknown_stays_unknown(self):
        r = rail.run("SESS.unshift({sid: 's0', cwd: '/r/a', plat: 'cc', ageSec: 1}, {sid: 's0', cwd: '/r/a'}, {sid: 'x'}, null);"
                     "R.k = tlgRailSessOf(SESS).map(s => [s.key, s.proj, s.sids]);"
                     "delete tlgC['/r/a']; delete tlgC['/r/b']; R.n = tlgRailCount(tlgRailSessOf(SESS)); R.st = tlgRailEmptySt(tlgRailSessOf(SESS));")
        self.assertEqual(r["k"][0], ["S|/r/a", "a", ["s0", "s1"]])   # deduped by key, sids unique in input order
        self.assertEqual(len(r["k"]), 3)                              # cwd-less and null rows skipped
        self.assertEqual((r["n"], r["st"]), (None, "wait"))           # no reply yet is unknown, not 0

    def test_r3_file_open_on_the_overview_list(self):
        r = rail.run(CC + OV + "tlCurRows = []; tlgRailOpen('/r/a', 'src/x.js', OVS()); tlgRailOpen('/r/a', 'src/x.js');"
                     "tlgRailOpen('/etc', 'passwd', OVS());")
        self.assertEqual(r["diff"], [["/r/a", "src/x.js", "b:abc1234", "", "s1"]])   # no Gantt rows: the default list holds nothing

    def test_r4_fold_keys_shared_with_the_timeline(self):
        r = rail.run(CC + OV + "R.same = JSON.stringify(tlgRailKeys()) === JSON.stringify(tlgRailKeys(OVS()));"
                     "tlgRailFoldSet(['S|/r/a'], true); R.h = tlgRailBody(OVS());"
                     "tlgRailFoldSet(tlgRailKeys(OVS()), true); R.all = [tlgRailAllFolded(), tlgRailAllFolded(OVS())];"
                     "R.p = tlgRailPanelHtml(OVS(), {});")
        self.assertTrue(r["same"])
        self.assertEqual(r["saved"]["chouette.tlgRailFold"], '["S|/r/a","S|pi|/r/b"]')
        self.assertIn('data-k="S|/r/a" aria-expanded="false"', r["h"])
        self.assertNotIn("src/x.js", r["h"])
        self.assertEqual(r["all"], [True, True])
        self.assertIn(">Expand all</button>", r["p"])


@unittest.skipUnless(shutil.which("node"), "node not installed")
class TlgNextRepos(unittest.TestCase):
    DONE = queue.TlgRailQueue.DONE
    L3 = "const L = [{ck: '/r/b', cwd: '/r/b', sid: 's2'}, {ck: '/r/c', cwd: '/r/c'}, {ck: '/r/b', cwd: '/r/b'}];"

    def test_one_in_flight_order_and_dedupe(self):
        r = queue.run("mainView = 'ov';" + self.L3 + "tlgNextRepos(L); tlgNextRepos(L); R.n1 = R.urls.length;" + self.DONE
                      + "tlgNextRepos(L);" + self.DONE + "tlgNextRepos(L);")
        self.assertEqual(r["n1"], 1)
        self.assertEqual([queue.cwd_of(u) for u in r["urls"]], ["/r/b", "/r/c"])
        self.assertIn("&sid=s2", r["urls"][0])

    def test_ttl_default_60s_and_nogit_10min(self):
        r = queue.run("mainView = 'ov';" + self.L3 + "tlgC['/r/b'] = {at: NOW, d: {ok: true}, busy: false};"
                      "tlgC['/r/c'] = {at: NOW, d: {ok: false, msg: 'Not a git repository.'}, busy: false};"
                      "NOW += 45000; tlgNextRepos(L); R.a45 = R.urls.length; tlgNextRepos(L, 30); R.a45t = R.urls.length;" + self.DONE
                      + "NOW += 20000; tlgNextRepos(L); R.a65 = R.urls.length;"
                      "NOW += 600000; tlgNextRepos(L);" + self.DONE + "tlgNextRepos(L);")
        self.assertEqual((r["a45"], r["a45t"], r["a65"]), (0, 1, 1))   # 45 s: not due at 60, due at ttl 30; no-git waits
        self.assertEqual([queue.cwd_of(u) for u in r["urls"]], ["/r/b", "/r/b", "/r/c"])   # no-git rechecked after 10 min

    def test_cap_30(self):
        r = queue.run("const L = Array.from({length: 40}, (_, i) => ({ck: '/r/x' + i, cwd: '/r/x' + i}));"
                      "for(let i = 0; i < 45; i++){ tlgNextRepos(L);" + self.DONE + "} R.n = R.urls.length;")
        self.assertEqual(r["n"], 30)

    def test_hidden_tab_or_busy_timeline_fetch_no_fetch(self):
        r = queue.run(self.L3 + "document.hidden = true; tlgNextRepos(L); document.hidden = false;"
                      "tlgC['/r/a'] = {at: 0, d: null, busy: true}; tlgNextRepos(L);")
        self.assertEqual(r["urls"], [])

    def test_paint_on_overview_routes_to_ovpaint(self):
        r = queue.run("R.ids = []; R.ov = 0; function ovPaint(){ R.ov++; }"
                      "document.getElementById = id => { R.ids.push(id); return null; };"
                      "mainView = 'ov'; tlgPaint(); " + js_fn("tlgTick") + " tlgTick(); R.n = R.urls.length;")
        self.assertEqual((r["ov"], r["rail"], r["chip"], r["ids"], r["n"]), (1, 0, 0, [], 0))   # tlgTick stays Timeline-only

    def test_timeline_header_wraps_and_keeps_the_close_button(self):
        with open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web", "css",
                               "22b-timeline-rail.css"), encoding="utf-8") as f:
            css = f.read()
        self.assertIn("#tlgr .tlgrh{position:relative;flex-wrap:wrap;row-gap:4px;padding-right:26px}", css)
        self.assertIn("#tlgr .tlgrx{position:absolute;top:9px;right:6px}", css)


if __name__ == "__main__":
    unittest.main()
