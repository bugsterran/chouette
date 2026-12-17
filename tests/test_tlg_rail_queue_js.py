"""Timeline light «Changes» rail wiring (77 tlgNext · tlgPaint, 74 paintTl): the fetch queue takes the followed repo, then its
session's repos, then the 77b rail's repos (deduped by ck, TLG_RAIL_TTL_S for rail-only repos, one fetch in flight), tlgPaint
repaints the rail even under an open picker, and paintTl keeps/inserts/restores the rail around its rebuild.
The 77b functions are stubbed, except the wrepos tests (real=True) that load the 77/77b link chain."""
import json
import re
import shutil
import subprocess
import unittest

from tests._load import js_all, js_fn
from tests._node import node_e

PRE = r"""
const R = {urls: [], rail: 0, chip: 0};
let mainView = 'time', NOW = 1e9, POP = false, RAIL = [];
const tlgBase = 'head';
var document = {hidden: false, activeElement: null, getElementById: id => id === 'tlgb' ? {} : null};
Date.now = () => NOW;
const TG = {cwd: '/r/a', ck: '/r/a', sid: 's1', mine: [{ck: '/r/a', cwd: '/r/a', sid: 's1'}, {ck: '/r/w', cwd: '/r/w', sid: 's1'}]};
function tlgTarget(){ return TG; }
function tlgRailPaint(){ R.rail++; }
function popIsOpen(id){ return POP && id === 'ppop'; }
function tlgFocusId(){ return ''; } function tlgChipInner(){ return ''; } function tlgWire(){}
function setHtml(){ R.chip++; return true; }
function getJSON(u){ R.urls.push(u); return {then: () => ({then: () => 0})}; }   // never resolves: the fetch stays in flight
"""


STUB = "function tlgRailRepos(){ return RAIL; }\n"
# Real 77/77b link chain (SESS rows -> written repos -> tlgRailRepos) for the wrepos tests.
REAL = ("tlgAge", "tlgName", "tlgSessions", "tlgSid", "tlgReposAll", "tlgRepos", "tlgRailItemSid", "tlgRailSess", "tlgRailWrote",
        "tlgRailLinks", "tlgRailRepos")


def run(body, real=False):
    src = js_all()
    consts = "\n".join(re.search(p, src, re.M).group(0) for p in (
        r"^const TLG_TTL_S = .*$", r"^const TLG_RAIL_TTL_S = .*$", r"^const tlgC = .*$",
        r"^const TLG_MAX_REPOS = .*$", r"^const TLG_NOGIT_TTL_S = .*$"))
    fns = "\n".join(js_fn(n) for n in ("tlgNoGit", "tlgFetch", "tlgNext", "tlgDue", "tlgNextRepos", "tlgPaint"))
    extra = ("let SESS = [], tlCurRows = [];\n" + "\n".join(js_fn(n) for n in REAL)) if real else STUB
    js = PRE + extra + "\n" + consts + "\n" + fns + "\n" + body + "\nprocess.stdout.write(JSON.stringify(R));"
    r = subprocess.run(node_e(js), capture_output=True, text=True, timeout=20, encoding="utf-8")
    if r.returncode != 0:
        raise AssertionError(r.stderr)
    return json.loads(r.stdout)


def cwd_of(u):
    return re.search(r"cwd=([^&]*)", u).group(1).replace("%2F", "/")


@unittest.skipUnless(shutil.which("node"), "node not installed")
class TlgRailQueue(unittest.TestCase):
    # Settle the in-flight entry as fetched at NOW (getJSON never resolves in the harness).
    DONE = "for(const k in tlgC) if(tlgC[k].busy){ tlgC[k].busy = false; tlgC[k].at = NOW; tlgC[k].d = {ok: true}; }"

    def test_followed_first_then_rail_deduped_one_in_flight(self):
        r = run("RAIL = [{ck: '/r/w', cwd: '/r/w'}, {ck: '/r/b', cwd: '/r/b', sid: 's2'}, {ck: '/r/b', cwd: '/r/b'}, {ck: '/r/c', cwd: '/r/c'}];"
                "tlgNext(); tlgNext();"   # second call: one already in flight -> nothing
                "R.n1 = R.urls.length;" + self.DONE
                + "tlgNext();" + self.DONE + "tlgNext();" + self.DONE + "tlgNext();" + self.DONE + "tlgNext();" + self.DONE
                + "tlgNext();")   # every repo fresh -> nothing more
        self.assertEqual(r["n1"], 1)
        self.assertEqual([cwd_of(u) for u in r["urls"]], ["/r/a", "/r/w", "/r/b", "/r/c"])
        self.assertIn("&sid=s2", r["urls"][2])

    def test_rail_only_ttl_is_60s_followed_keeps_30s(self):
        r = run("RAIL = [{ck: '/r/b', cwd: '/r/b'}];"
                "for(const ck of ['/r/a', '/r/w', '/r/b']) tlgC[ck] = {at: NOW, d: {ok: true}, busy: false};"
                "NOW += 45000; tlgNext(); R.at45 = R.urls.slice();" + self.DONE
                + "tlgNext();" + self.DONE + "tlgNext(); R.at45b = R.urls.length;"
                "NOW += 20000; tlgNext(); R.at65 = R.urls.slice();")
        self.assertEqual([cwd_of(u) for u in r["at45"]], ["/r/a"])   # 45 s: followed repo stale, rail repo not yet
        self.assertEqual(r["at45b"], 2)                              # /r/w refetched, /r/b still fresh at 45 s
        self.assertEqual(cwd_of(r["at65"][-1]), "/r/b")              # 65 s after its fetch: rail repo is due

    def test_gate_hidden_tab_or_other_view(self):
        r = run("RAIL = [{ck: '/r/b', cwd: '/r/b'}]; document.hidden = true; tlgNext();"
                "document.hidden = false; mainView = 'chat'; tlgNext();")
        self.assertEqual(r["urls"], [])

    def test_cap_applies_to_the_whole_queue(self):
        r = run("RAIL = Array.from({length: 40}, (_, i) => ({ck: '/r/x' + i, cwd: '/r/x' + i}));"
                "for(let i = 0; i < 45; i++){ tlgNext();" + self.DONE + "} R.n = R.urls.length;")
        self.assertEqual(r["n"], 30)

    def test_read_only_repo_not_in_rail_repos(self):
        r = run("SESS = [{sid: 's1', cwd: '/r/a', ageSec: 1, repos: ['/r/a', '/r/ro'], wrepos: ['/r/a']}];"
                "tlCurRows = [{sess: true, cwd: '/r/a', items: [{tid: 'sess:/r/a|s1'}]}]; R.rp = tlgRailRepos().map(e => e.ck);", real=True)
        self.assertEqual(r["rp"], ["/r/a"])

    def test_written_repo_past_the_cap_is_queued(self):
        r = run("SESS = Array.from({length: 35}, (_, i) => ({sid: 's' + i, cwd: '/r/x' + i, ageSec: 10 + i, wrepos: ['/r/x' + i]}));"
                "tlCurRows = [{sess: true, cwd: '/r/x34', items: [{sid: 's34'}]}];"
                "R.capped = tlgRepos().some(e => e.ck === '/r/x34');"
                "for(let i = 0; i < 4; i++){ tlgNext();" + self.DONE + "}", real=True)
        self.assertFalse(r["capped"])                                # past TLG_MAX_REPOS in tlgRepos
        self.assertEqual([cwd_of(u) for u in r["urls"]], ["/r/a", "/r/w", "/r/x34"])

    def test_paint_repaints_rail_even_with_picker_open(self):
        r = run("POP = true; tlgPaint(); R.c1 = R.chip; POP = false; tlgPaint();")
        self.assertEqual((r["rail"], r["c1"], r["chip"]), (2, 0, 1))

    def test_painttl_keeps_inserts_restores_rail(self):
        f = js_fn("paintTl")
        k, h, s, n, g, rr = (f.rfind(x) for x in ("tlgRailKeep(box)", "tlgRailHtml()", "<div class=tlscr>",
                                                  "box.innerHTML = tlHead", "tlgRestore(gk)", "tlgRailRestore(rk)"))
        self.assertTrue(min(k, h, s, n, g, rr) >= 0, f)
        self.assertTrue(k < n < s < h < g < rr)
        empty = next(ln for ln in f.splitlines() if "if(!rows.length)" in ln)
        self.assertNotIn("tlgRail", empty)


if __name__ == "__main__":
    unittest.main()
