"""«Overview» side panel (49b ovSideHtml, 49 ovHtml/ovClick/ovPaint, 63-overview.css): one panel with tabs Pipelines · Structure · Security,
a summary badge per tab and the picked tab kept as a pref (R1); stage dot track, severity bar and map freshness bar rows (R2).
Node harness of tests/test_overview_js.py; the clock is pinned, no live files or network."""
import os
import re
import shutil
import unittest

from tests._load import ROOT, js_fn
from tests.test_overview_js import FAKE_DOM, H, SECRET, body, html, js, run, sess, text

DAY = 86400
T0 = 1700000000   # pinned clock for freshness rows (s)
CLOCK = "Date.now = () => %d * 1000;" % T0
DONE = {"o": "done", "t0": 0, "t1": 0}


def _css():
    with open(os.path.join(ROOT, "web", "css", "63-overview.css"), encoding="utf-8") as f:
        return f.read()


def sec_d(c=0, h=0, m=0, l=0, at=T0 - 3600):
    return {"ok": True, "checks": {"security": {"at": at, "tools": [{"id": "semgrep", "status": "ok", "n": {"critical": c, "high": h, "medium": m, "low": l}}]}}}


def tab(h, k):
    """-> (button html, badge html or '') of tab k."""
    m = re.search(r'<button type=button role=tab [^>]*data-ovtab=' + k + r' [^>]*>.*?</button>', h)
    assert m, "no tab " + k
    b = re.search(r'<span class="ovbg[^"]*".*?</span>', m.group(0))
    return m.group(0), b.group(0) if b else ""


def cache(d):
    return "".join("ARCH.cache[%s] = %s;" % (js(k), js(v)) for k, v in d.items())


@unittest.skipUnless(shutil.which("node"), "node not installed")
class OverviewSide(unittest.TestCase):
    # R1 ──────────────────────────────────────────────────────────────────────
    def test_r1_one_panel_three_tabs_one_body_roving_tabindex(self):
        h = html(js([sess(1, repos=["/r"])]))
        self.assertEqual(h.count('class="ovcd ovtabs"'), 1)
        self.assertEqual(re.findall(r"data-ovtab=(\w+)", h), ["pipe", "map", "sec"])
        self.assertEqual(re.findall(r'class="ovtp (\w+)"', h), ["ovpipe"])                 # only the picked tab's body
        self.assertIn('<div class=ovtbl role=tablist>', h)
        for k, on in (("pipe", True), ("map", False), ("sec", False)):
            b, _ = tab(h, k)
            self.assertIn("aria-selected=" + ("true" if on else "false"), b)
            self.assertIn("tabindex=" + ("0" if on else "-1"), b)
        self.assertIn("aria-labelledby=ovtb-pipe", h)
        off = run(H + "var FEATS = {pipeline: false}; SESS = " + js([sess(1)]) + "; console.log(JSON.stringify(ovHtml()));")
        self.assertEqual(re.findall(r"data-ovtab=(\w+)", off), ["map", "sec"])
        self.assertEqual(re.findall(r'class="ovtp (\w+)"', off), ["ovmapc"])

    def test_r1_pipe_badge_open_count_and_worst_verdict(self):
        defs = "VISIT_DEFS['/w/p01'] = {at: 1, map: {ok: ['Design', 'Review'], bad: ['Design', 'Verify'], halt: ['Design', 'Ship']}};"
        ok = {"name": "ok", "cur": "Review", "t0": 500, "rid": 500, "end": 900, "stages": {"Design": DONE, "Review": DONE}}
        bad = {"name": "bad", "cur": "Verify", "t0": 400, "rid": 400, "end": 800, "stages": {"Design": DONE, "Verify": {"o": "fail"}}}
        halt = {"name": "halt", "cur": "Design", "t0": 300, "rid": 300, "end": 700, "stop": {"mid": "m", "at": 690}, "stages": {"Design": DONE}}
        op = [{"name": "o%d" % i, "cur": "Design", "t0": 600 + i, "rid": 600 + i, "end": 0, "stages": {"Design": {"o": "run"}}} for i in range(2)]
        h = html(js([sess(1, plrun=op + [ok, bad, halt])]), defs)
        b, bg = tab(h, "pipe")
        self.assertEqual(bg, '<span class="ovbg ovbg-pipe" aria-hidden=true><b>2</b><i class="ovbgd ovbgd-fail"></i></span>')   # fail > stop > pass
        self.assertIn('aria-label="Pipelines · 2 open runs · Worst recent verdict FAIL"', b)
        _, st = tab(html(js([sess(1, plrun=[ok, halt])]), defs), "pipe")
        self.assertEqual(st, '<span class="ovbg ovbg-pipe" aria-hidden=true><i class="ovbgd ovbgd-stop"></i></span>')   # no open run: no count, never «0»
        _, ps = tab(html(js([sess(1, plrun=[ok])]), defs), "pipe")
        self.assertIn("ovbgd-pass", ps)
        b0, none = tab(html(js([sess(1)])), "pipe")
        self.assertEqual(none, "")                                                         # no runs: no badge
        self.assertIn('aria-label="Pipelines"', b0)

    def test_r1_structure_badge_stale_count_loading_none(self):
        rows = js([sess(1, repos=["/a"]), sess(2, repos=["/b"])])
        built = {"ok": True, "at": T0 - DAY, "commit": "abc"}
        _, bg = tab(html(rows, CLOCK + cache({"/a": dict(built, stale=True)})), "map")     # /b still loading, one stale found
        self.assertEqual(bg, '<span class="ovbg ovbg-warn" aria-hidden=true><b>1</b></span>')
        b, ld = tab(html(rows, CLOCK + cache({"/a": built})), "map")                        # none stale yet, /b loading
        self.assertEqual(ld, '<span class="ovbg ovbg-unk" aria-hidden=true><b>…</b></span>')
        self.assertIn('aria-label="Structure · Loading…"', b)
        _, clean = tab(html(rows, CLOCK + cache({"/a": built, "/b": {"ok": True, "empty": True, "stale": True}})), "map")
        self.assertEqual(clean, "")                                                         # not built is not stale: no badge

    def test_r1_security_badge_top_severity_loading_none(self):
        rows = js([sess(1, repos=["/a"]), sess(2, repos=["/b"])])
        b, bg = tab(html(rows, cache({"/a": sec_d(h=2, l=4), "/b": sec_d(m=1)})), "sec")
        self.assertEqual(bg, '<span class="ovbg ovbg-high" aria-hidden=true><b>2</b></span>')   # highest level present, its count
        self.assertRegex(b, r'aria-label="Security · \w+ 2"')
        _, cr = tab(html(rows, cache({"/a": sec_d(c=1, h=2), "/b": sec_d(c=2)})), "sec")
        self.assertEqual(cr, '<span class="ovbg ovbg-critical" aria-hidden=true><b>3</b></span>')
        _, ld = tab(html(rows, cache({"/a": sec_d()})), "sec")                                    # nothing found yet, /b loading
        self.assertIn("ovbg-unk", ld)
        self.assertIn("<b>…</b>", ld)
        for d in ({"/a": sec_d(), "/b": sec_d()}, {"/a": {"ok": True, "checks": {}}, "/b": {"ok": False, "msg": "x"}}):
            _, none = tab(html(rows, cache(d)), "sec")
            self.assertEqual(none, "")                                                       # clean or never checked: no badge, never «0»

    def test_r1_tab_click_stores_pref_reload_restores_unknown_defaults(self):
        hit = "{target: {closest: q => ({hasAttribute: k => k === 'data-ovtab', getAttribute: k => 'sec'})}}"
        out = run(H + "SESS = " + js([sess(1)]) + "; ovClick(" + hit + "); console.log(JSON.stringify([LS['chouette.ovTab'], OV.tab, ovHtml().match(/class=\"ovtp (\\w+)\"/)[1]]));")
        self.assertEqual(out, ["sec", "sec", "ovsecc"])
        for pref, pre, want in (("sec", "", "ovsecc"), ("map", "", "ovmapc"), ("bogus", "", "ovpipe"),
                                ("pipe", "var FEATS = {pipeline: false};", "ovmapc")):              # reload: OV.tab null reads the pref
            got = run(H + pre + "LS['chouette.ovTab'] = " + js(pref) + "; SESS = " + js([sess(1)]) + "; console.log(JSON.stringify(ovHtml().match(/class=\"ovtp (\\w+)\"/)[1]));")
            self.assertEqual(got, want, pref)
        bad = run(H + "SESS = []; ovTabSet('code', false); console.log(JSON.stringify(['chouette.ovTab' in LS, OV.tab]));")
        self.assertEqual(bad, [False, None])                                                  # an unknown tab is refused

    def test_r1_keyboard_arrows_home_end(self):
        out = run(H + "SESS = []; const got = []; const key = (k, on) => ovTabKey({key: k, preventDefault(){}, target: {closest: q => ({getAttribute: a => on})}});"
                  " key('ArrowRight', 'sec'); got.push(OV.tab); key('ArrowLeft', 'pipe'); got.push(OV.tab); key('Home', 'sec'); got.push(OV.tab);"
                  " key('End', 'pipe'); got.push(OV.tab); key('Enter', 'map'); got.push(OV.tab); console.log(JSON.stringify([got, LS['chouette.ovTab']]));")
        self.assertEqual(out, [["pipe", "sec", "pipe", "sec", "sec"], "sec"])              # wraps both ways; other keys do nothing

    def test_r1_arch_polled_whatever_tab(self):
        rows = js([sess(i, repos=["/r%d" % i]) for i in range(3)])
        out = run(H + "SESS = " + rows + "; OV.tab = 'pipe'; ovHtml(); console.log(JSON.stringify(CALLS.filter(c => c[0] === 'archFetch').map(c => c[1])));")
        self.assertEqual(out, ["/r0", "/r1", "/r2"])                                         # badges need the cache on the Pipelines tab too

    def test_r1_paint_wires_keydown_once_and_ticks_changes_box(self):
        out = run(H + FAKE_DOM + "var mainView = 'ov'; FEED = El('main'); const EV = []; FEED.addEventListener = k => EV.push(k);"
                  " function ovcpTick(){} function ovcpPaint(){} let TT = 0; function ovgTick(){ TT++; }"
                  " SESS = " + js([sess(1)]) + "; ovPaint(); ovPaint(); console.log(JSON.stringify([EV, TT]));")
        self.assertEqual(out, [["click", "keydown"], 2])                                     # one 49e rail-fetch step per paint
        tc = run(H + "const GOT = []; function ovgClick(t, e){ GOT.push(t.k); } let Q = '';"
                 " for(const a of ['data-tlgrgf', 'data-tlgrfa', 'data-tlgrf', 'data-tlgrm']) ovClick({target: {closest: q => { Q = q; return {k: a, hasAttribute: k => k === a}; }}});"
                 " console.log(JSON.stringify([GOT, CALLS, /\\.ovw \\[data-ovtab\\]/.test(Q) && /\\.ovw \\.ovgr \\[data-tlgrm\\]/.test(Q), /data-ovt[zjsfm]\\b/.test(Q)]));")
        self.assertEqual(tc, [["data-tlgrgf", "data-tlgrfa", "data-tlgrf", "data-tlgrm"], [], True, False])   # box controls go to 49e, never the work log; old tree selectors gone

    # R2 ──────────────────────────────────────────────────────────────────────
    def test_r2_stage_track_states(self):
        st = run(H + "console.log(JSON.stringify(ovStages({cur: 'C', stages: {A: {o: 'done'}, B: {o: 'back'}, C: {o: 'run'}}}, ['A', 'B', 'C', 'D']).map(s => s.s)));")
        self.assertEqual(st, ["done", "back", "cur", "pend"])
        self.assertEqual(run(H + "console.log(JSON.stringify(OV_TK_ST.back));"), "looped back")
        defs = "VISIT_DEFS['/w/p01'] = {at: 1, map: {chg: ['Design', 'Implement', 'Review', 'Ship']}};"
        r = {"name": "chg", "cur": "Review", "t0": 600, "rid": 600, "end": 0, "stages": {"Design": DONE, "Implement": {"o": "back"}, "Review": {"o": "run"}}}
        card = body(html(js([sess(1, plrun=[r])]), defs), "ovpipe")
        trk = re.search(r"<span class=ovrtk [^>]*>(.*?)</span>", card).group(1)
        self.assertEqual(re.findall(r'class="ovtd ovtd-(\w+)"', trk), ["done", "back", "cur", "pend"])
        self.assertIn("Implement looped back", card)                                         # title spells the states out
        css = _css()
        self.assertRegex(css, r"\.ovrtk \.ovtd-cur\{animation:")                              # current pulses
        self.assertRegex(css, r"(?m)^\.ovtd-back\{background:var\(--nx-warn")
        self.assertNotRegex(re.search(r"(?m)^\.ovtd\{([^}]*)\}", css).group(1), r"background")   # pending stays hollow
        self.assertIn("prefers-reduced-motion", css)

    def test_r2_security_bar_grow_equals_counts(self):
        card = body(html(js([sess(1, repos=["/r"])]), "OV.tab = 'sec';" + cache({"/r": sec_d(c=1, h=2, l=5)})), "ovsecc")
        bar = re.search(r"<span class=ovsb aria-hidden=true>(.*?)</span>", card).group(1)
        self.assertEqual(re.findall(r'<i class="ovsb-(\w+)" style="flex-grow:(\d+)"></i>', bar), [("critical", "1"), ("high", "2"), ("low", "5")])
        self.assertEqual(re.findall(r'ovsev-(\w+)[^"]*">\w+ <b>(\d+)</b>', card), [("critical", "1"), ("high", "2"), ("medium", "0"), ("low", "5")])
        clean = body(html(js([sess(1, repos=["/r"])]), "OV.tab = 'sec';" + cache({"/r": sec_d()})), "ovsecc")
        self.assertIn('<span class=ovsb aria-hidden=true><i class=ovsb-ok style="flex-grow:1"></i></span>', clean)

    def test_r2_freshness_width_quantised_and_stale(self):
        def row(d, now=T0):
            return body(html(js([sess(1, repos=["/r"])]), "Date.now = () => %d * 1000; OV.tab = 'map';" % now + cache({"/r": d})), "ovmapc")
        widths = [re.search(r'<span class="ovfr[^"]*" aria-hidden=true><i style="width:(\d+)%"></i></span>', row({"ok": True, "at": T0 - a * DAY})).group(1)
                  for a in (0, 2.2, 3.1, 7, 30)]
        self.assertEqual(widths, ["100", "70", "60", "0", "0"])                              # 1 - age/7d in 10% steps
        a, b = row({"ok": True, "at": T0 - 2 * DAY}), row({"ok": True, "at": T0 - 2 * DAY}, T0 + 60)
        self.assertEqual(a, b)                                                                 # a poll a minute later builds the same HTML
        self.assertIn('class="ovfr st"', row({"ok": True, "at": T0 - DAY, "stale": True}))

    def test_r2_unknown_rows_no_digit_no_date_no_bar(self):
        for tb, d, want in (("map", None, "Loading…"), ("map", {"ok": True, "empty": True}, "Not built"), ("map", {"ok": False, "msg": "x"}, "Could not load"),
                            ("sec", None, "Loading…"), ("sec", {"ok": True, "checks": {}}, "No security check yet"), ("sec", {"ok": False, "msg": "x"}, "Could not load")):
            pre = "OV.tab = '" + tb + "';" + (cache({"/r": d}) if d else "")
            card = body(html(js([sess(1, repos=["/r"])]), pre), "ovmapc" if tb == "map" else "ovsecc")
            self.assertIn(want, card)
            self.assertNotRegex(text(card), r"\d", (tb, d))                                      # never 0, a count or a date
            for cls in ("ovfr", "ovsb", "ovmc"):
                self.assertNotIn(cls, card)

    # Outage ──────────────────────────────────────────────────────────────────
    def _net(self, steps):
        """Real archFetch over a fake fetch; each step sets REP, fetches and records the cached object -> [[ok, msg, same object as MAP, fail set]]."""
        return run(H + js_fn("archFetch") + "\nlet mainView = 'ov', REP = null; function archSentFin(){} function paintStruct(){}"
                   " const rep = (st, body) => () => Promise.resolve({status: st, json: async () => JSON.parse(body)}), down = () => Promise.reject(new TypeError('Failed to fetch'));"
                   " globalThis.fetch = () => REP(); const MAP = {ok: true, at: 5, modules: []}, TXT = JSON.stringify(MAP), got = [];"
                   " const go = async r => { REP = r; archFetch('/r', true); for(let i = 0; i < 12; i++) await null;"
                   " const d = ARCH.cache['/r']; got.push([d.ok, d.msg || '', d === MAP, !!ARCH.fail['/r'], !!ARCH.load['/r']]); };"
                   " (async () => { " + steps + " console.log(JSON.stringify(got)); })();")

    def test_failed_fetch_keeps_a_good_map(self):
        out = self._net("ARCH.cache['/r'] = MAP; await go(down); await go(rep(503, '{\"ok\": false, \"busy\": true}')); await go(rep(500, 'oops'));"
                        " await go(rep(200, '{\"ok\": tr')); await go(rep(200, TXT));")
        self.assertEqual(out, [[True, "", True, True, False]] * 4 + [[True, "", True, False, False]])   # an unchanged answer keeps the object and clears the mark

    def test_failed_fetch_without_a_map_is_an_error_then_recovers(self):
        out = self._net("await go(down); await go(rep(200, TXT));")
        self.assertEqual(out, [[False, "Could not fetch — check the server", False, True, False], [True, "", False, False, False]])

    def test_server_refusal_replaces_a_good_map(self):
        for st, b in ((403, '{"ok": false, "msg": "no"}'), (200, '{"ok": false, "msg": "no"}'), (403, "forbidden")):   # JSON at any status, or plain-text 4xx
            out = self._net("ARCH.cache['/r'] = MAP; await go(rep(%d, %s));" % (st, js(b)))
            self.assertEqual(out, [[False, "no" if b[0] == "{" else "HTTP 403", False, False, False]], (st, b))

    def test_retry_after_20s_only_while_the_last_fetch_failed(self):
        out = run(H + "const got = []; const n = t => { CALLS = []; ovArchPoll('/r', t); got.push(CALLS.length); };"
                  " ARCH.cache['/r'] = {ok: true}; OV.archAt['/r'] = 1000; n(1000 + 21000); n(1000 + 299000);"           # healthy: TTL 300 s
                  " ARCH.fail['/r'] = 1; n(1000 + 19000); n(1000 + 20000); n(1000 + 39000); n(1000 + 40000);"
                  " ARCH.load['/r'] = 1; n(1000 + 90000); console.log(JSON.stringify(got));")
        self.assertEqual(out, [0, 0, 0, 1, 0, 1, 0])

    def test_r2_modules_flows_only_when_arrays(self):
        def row(extra):
            d = dict({"ok": True, "at": T0 - DAY}, **extra)
            return body(html(js([sess(1, repos=["/r"])]), CLOCK + "OV.tab = 'map';" + cache({"/r": d})), "ovmapc")
        self.assertIn("<span class=ovmc>3 modules · 1 flows</span>", row({"modules": [{}, {}, {}], "flows": [{}]}))
        self.assertIn("<span class=ovmc>2 modules</span>", row({"modules": [{}, {}]}))
        self.assertIn("<span class=ovmc>0 flows</span>", row({"modules": "x", "flows": []}))   # an empty array is a known 0
        self.assertNotIn("ovmc", row({"modules": None, "flows": {"n": 3}}))

    def test_modules_exclude_externals_and_stores(self):
        ms = [{"kind": "module"}, {"kind": "module"}, {"kind": "entry"}, {"kind": "external"}, {"kind": "store"}]
        d = {"ok": True, "at": T0 - DAY, "modules": ms, "flows": [{}]}
        card = body(html(js([sess(1, repos=["/r"])]), CLOCK + "OV.tab = 'map';" + cache({"/r": d})), "ovmapc")
        self.assertIn("<span class=ovmc>3 modules · 1 flows</span>", card)
        self.assertIn("3 modules · 2 external or store", card)                                # the rest is named in the tip

    def test_security_open_from_an_earlier_scan(self):
        prev = "function archChkPrev(d){ return d.prev || null; }"

        def show(d, pre=prev):
            h = html(js([sess(1, repos=["/r"])]), pre + CLOCK + "OV.tab = 'sec';" + cache({"/r": d}))
            return body(h, "ovsecc"), tab(h, "sec")
        d = dict(sec_d(), prev={"n": 3, "lv": "high", "tools": []})
        card, (b, bg) = show(d)
        self.assertIn("<b>3 open from an earlier scan</b>", card)
        self.assertIn('<i class="ovsb-high"', card)
        self.assertNotIn("ovsb-ok", card)                                                     # not the clean bar
        self.assertNotIn("<b>0</b>", card)
        self.assertEqual(bg, '<span class="ovbg ovbg-high" aria-hidden=true><b>3</b></span>')
        self.assertIn("3 open from an earlier scan", b)
        card, (_, bg) = show(dict(sec_d(c=1), prev={"n": 3, "lv": "high"}))                   # findings now: both, the worse level on the tab
        self.assertIn("3 open from an earlier scan", card)
        self.assertIn('ovsev-critical"', card)
        self.assertIn("ovbg-critical", bg)
        self.assertIn("ovbg-high", show(dict(sec_d(l=2), prev={"n": 3, "lv": "high"}))[1][1])
        self.assertIn("≥3 open from an earlier scan", show(dict(sec_d(), prev={"n": 3, "lv": "high", "ge": True}))[0])   # cut list: a minimum
        off = {"ok": True, "prev": {"n": 2, "lv": "x<"}, "checks": {"security": {"at": T0 - 60, "tools": [{"id": "semgrep", "status": "missing"}]}}}
        card, _ = show(off)
        self.assertIn("Security not checked", card)
        self.assertIn('ovsev-medium"><b>2 open', card)                                        # an unknown level never reaches the class
        for pre, x in ((prev, sec_d()), ("", d)):                                             # nothing open, or 84l without the function
            card, (_, bg) = show(x, pre)
            self.assertIn("ovsb-ok", card)
            self.assertEqual(bg, "")

    def test_security_row_stale_mark(self):
        d = sec_d(h=1)
        row = lambda: body(html(js([sess(1, repos=["/r"])]), CLOCK + "OV.tab = 'sec';" + cache({"/r": d})), "ovsecc")
        self.assertNotIn("stale", row())
        d["checks"]["security"]["stale"] = True
        self.assertRegex(row(), r"<span class=ovago>[^<]+ ⚠ stale</span>")

    def test_r2_metadata_only_sentinel_every_tab(self):
        S = SECRET
        r = {"name": "chg", "cur": "Design", "t0": 1, "rid": 1, "end": 0, "targ": S, "prompt": S, "stages": {"Design": {"o": "run", "targ": S, "prompt": S}}}
        fin = dict(r, rid=0, t0=0, end=5, stages={"Design": {"o": "done", "targ": S, "prompt": S}})
        for k in ("pipe", "map", "sec"):
            h = html(js([sess(1, repos=["/r"], plrun=[r, fin])]), "OV.tab = '" + k + "';" + cache({"/r": dict(sec_d(h=1), at=T0 - DAY, modules=[{"n": S}])}))
            self.assertNotIn(S, h, k)


if __name__ == "__main__":
    unittest.main()
