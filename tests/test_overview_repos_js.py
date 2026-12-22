"""«Overview» card: other repos of a session (49 ovRepoGroups/ovRepoLine, 63-overview.css): +N head badge (R1), «Repos» chip line (R2),
chip click opens «Changes» (R3), no old «+…» details chip (R4). Chips come from row `crepos` only, never `repos`/`wrepos`.
Node harness from tests.test_overview_code_js; REPO_MAIN is set per test."""
import json
import re
import shutil
import subprocess
import unittest

from tests._load import chouette
from tests._node import node_e
from tests.test_overview_code_js import CSS, DOT, H2, _src, card, cards
from tests.test_overview_js import FAKE_DOM, SECRET, js, sess, text
from tests.test_pl_now_js import PRE, run

MAP = "var REPO_MAIN = " + js({"/w/m-wt1": "/w/m", "/w/m-wt2": "/w/m"}) + ";"



def heads(m):
    return "var REPO_HEAD = " + js(m) + ";"


def rs(n, repos=(), wrepos=None, **kw):
    """A row whose `crepos` marks every repo written ("w"): the card lists written repos only, so these
    tests exercise grouping, naming and caps; read-only ("t") rows are covered by their own test.
    The cwd itself is left out (not written) unless ownw=True: its chip has its own tests."""
    w, cwd = list(wrepos or []), None if kw.pop("ownw", False) else kw.get("cwd", "/w/p%02d" % n)
    cr = [[p, "w"] for p in list(repos) + [q for q in w if q not in repos] if p.rstrip("/") != cwd]
    return sess(n, repos=list(repos), wrepos=w, crepos=cr, **kw)


def chips(c):
    return re.findall(r'<button type=button class="ovrp ovrp-(\w)" data-ovdiff="([^"]*)" title="([^"]*)" aria-label="([^"]*)"(?: data-ovtk="[^"]*")?>(.*?)</button>', c, re.S)


def labels(c):
    return [text(b[4]).replace("✎", "") for b in chips(c)]


def badge(c):
    return re.search(r"<span class=ovrn [^>]*>[^<]*</span>", c).group(0)


def head(c):
    return re.search(r"<button type=button class=ovsh.*?</button>", c, re.S).group(0)


@unittest.skipUnless(shutil.which("node"), "node not installed")
class OverviewRepos(unittest.TestCase):
    def test_r1_badge_counts_groups_once(self):
        x = rs(1, cwd="/w/app", repos=["/w/app", "/w/m-wt1", "/w/m-wt2", "/w/lib", "/w/docs"], wrepos=["/w/app", "/w/lib"])
        h = cards([x, rs(2, repos=["/w/p02"], wrepos=["/w/p02"])], MAP)
        hd = head(card(h, "s01"))
        self.assertIn(">+3</span>", badge(hd))                     # two worktrees of /w/m count once
        self.assertRegex(hd, r'</b><span class=ovrn title="" data-ovtk="R\+sid:s01">\+3</span><span class="ovst stat-w is-')   # after the name, before the state word
        self.assertRegex(hd, r'aria-label="p01 · 3 other repos · ')
        self.assertNotIn("ovrn", card(h, "s02"))
        self.assertNotIn("ovrps", card(h, "s02"))

    def test_r2_only_written_repos_listed(self):
        x = sess(1, cwd="/w/app", repos=["/w/app", "/w/zeta", "/w/beta", "/w/alpha"], wrepos=["/w/zeta"],
                 crepos=[["/w/zeta", "w"], ["/w/beta", "t"], ["/w/alpha", "t"]])
        h = cards([x])
        c = card(h, "s01")
        cs = chips(c)
        self.assertEqual([(b[0], b[1]) for b in cs], [("w", "/w/zeta")])      # read-only repos are review, not work
        self.assertIn("✎", cs[0][4])
        self.assertEqual(cs[0][3], "zeta · Wrote files here")
        self.assertIn(">+1</span>", badge(head(c)))
        self.assertRegex(c, r"</span><span class=ovrps role=group aria-label=\"Repos\"><span class=ovrpl>Repos</span><button")

    def test_r2_read_only_or_unknown_kind_no_line(self):
        x = sess(1, cwd="/w/app", repos=["/w/app", "/w/lib", "/w/docs", "/w/q"],
                 crepos=[["/w/lib", "t"], ["/w/docs", "?"], ["/w/q", None]])
        c = card(cards([x]), "s01")
        self.assertNotIn("ovrps", c)
        self.assertNotIn("ovrn", c)

    def test_r2_no_crepos_no_line_no_badge(self):
        c = card(cards([sess(1, cwd="/w/app", repos=["/w/app", "/w/lib"], wrepos=["/w/lib"])]), "s01")
        self.assertNotIn("ovrps", c)                                        # unknown: never falls back to repos/wrepos
        self.assertNotIn("ovrn", c)

    def test_r2_bash_only_repo_not_listed(self):
        x = sess(1, cwd="/w/app", repos=["/w/app", "/w/a", "/w/b"], wrepos=["/w/a", "/w/b"], crepos=[["/w/a", "w"]])
        c = card(cards([x]), "s01")
        self.assertEqual([(b[0], b[1]) for b in chips(c)], [("w", "/w/a")])   # /w/b is only in repos/wrepos
        self.assertIn(">+1</span>", badge(c))

    def test_r2_worktrees_collapse_only_with_repoMain(self):
        x = rs(1, cwd="/w/app", repos=["/w/app", "/w/m-wt2", "/w/m-wt1"])
        c = card(cards([x], MAP), "s01")
        cs = chips(c)
        self.assertEqual(labels(c), ["m (worktree 2)"])
        self.assertEqual(cs[0][1], "/w/m-wt2")                              # the first member opens
        pop = run(H2 + MAP + "SESS = [" + js(x) + "]; console.log(JSON.stringify(ovRepoPopOf('R=sid:s01|/w/m')));")
        self.assertEqual(re.findall(r"<small>(.*?)</small>", pop), ["/w/m-wt2", "/w/m-wt1"])   # every member in the popover
        c2 = card(cards([x]), "s01")
        self.assertEqual(labels(c2), ["m-wt1", "m-wt2"])   # by label: stable across polls
        self.assertIn("+2</span>", c2)

    def test_r2_own_repo_listed_first_not_counted(self):
        x = rs(1, cwd="/w/zed", repos=["/w/lib", "/w/zed"], ownw=True)
        c = card(cards([x], heads({"/w/zed": "dev"})), "s01")
        self.assertEqual(labels(c), ["zed⎇ dev", "lib"])                    # where it wrote, whatever the session path is
        self.assertIn(">+1</span>", badge(c))                               # the head counts the other repos only
        only = card(cards([rs(2, cwd="/w/zed", repos=["/w/zed"], ownw=True)]), "s02")
        self.assertEqual(labels(only), ["zed"])
        self.assertNotIn("ovrn", only)
        self.assertEqual(labels(card(cards([rs(3, cwd="/w/zed/sub", repos=["/w/a", "/w/zed"])]), "s03")), ["zed", "a"])   # cwd in a subfolder
        pop = run(H2 + "SESS = [" + js(x) + "]; console.log(JSON.stringify(ovRepoPopOf('R+sid:s01')));")
        self.assertEqual(re.findall(r"<li><b>(.*?)</b>", pop), ["lib"])     # +N lists what it counts

    def test_r2_own_worktree_group_is_one_own_chip(self):
        x = rs(1, cwd="/w/m-wt1", wt={"name": "wt1", "root": "/w/m-wt1", "main": "/w/m"}, repos=["/w/m-wt1", "/w/m-wt2", "/w/lib"], ownw=True)
        c = card(cards([x], MAP), "s01")
        self.assertEqual(labels(c), ["m (worktree 2)", "lib"])
        self.assertIn(">+1</span>", badge(c))

    def test_r2_nongit_cwd_keeps_worktree_repo(self):
        W = "/r/M/.claude/worktrees/x"
        x = rs(1, cwd="/Users/a/scratch", wt={"name": "x", "root": W, "main": "/r/M"}, repos=[W, "/r/O"], wrepos=[W])
        c = card(cards([x], "var REPO_MAIN = " + js({W: "/r/M"}) + ";"), "s01")
        self.assertEqual(labels(c), ["M (worktree 1)", "O"])                # wt came from repos[0], not from cwd: still listed
        self.assertIn(">+2</span>", badge(c))
        c2 = card(cards([x]), "s01")
        self.assertEqual(labels(c2), ["M", "O"])                            # named like a card for that root: worktree path trimmed
        self.assertIn(">+2</span>", badge(c2))                     # same count with and without repoMain

    def test_r2_chip_named_like_card_title(self):
        x = rs(1, cwd="/w/app", repos=["/w/app", "/w/proj2/admin", "/w/k/api-wt"], wrepos=["/w/proj2/admin"])
        c = card(cards([x], "var REPO_MAIN = " + js({"/w/k/api-wt": "/w/k/api"}) + ";"), "s01")
        self.assertEqual(labels(c), ["k/api (worktree 1)", "proj2/admin"])   # a generic leaf keeps its parent, as ident._proj_name

    def test_alias_names_every_label_helper(self):
        core = _src("web", "js", "00-core.js")
        i = core.index("let PROJ_ALIAS = {};")
        fn = [core[i:core.index("\n}\n", i) + 3]]
        for f, name in (("80-structure.js", "strShort"), ("40d-palette.js", "cpBase"), ("49b-overview-cards.js", "ovProjName"),
                        ("84jc-structure-arch-request.js", "archBase"), ("77-timeline-git.js", "tlgRepoName"), ("88c-review.js", "rvBase")):
            fn.append(re.search(r"(?m)^function " + name + r"\(.*$", _src("web", "js", f)).group(0))
        out = run(H2 + "\n".join(fn) + "\nPROJ_ALIAS = {'/w/.tool': 'Nice'};"
                  " const F = [ovRepoName, strShort, cpBase, ovProjName, archBase, tlgRepoName, rvBase];"
                  " console.log(JSON.stringify([F.map(f => f('/w/.tool')), F.map(f => f('/w/other')), projAlias('/w/.tool/'), projAlias('/w/.tool/.claude/worktrees/x'),"
                  " projAlias('/w/.tool/sub'), projAlias('constructor'), projAlias(null)]));")
        self.assertEqual(out, [["Nice"] * 7, ["other"] * 7, "Nice", "Nice", "", "", ""])

    def test_repo_name_matches_server_proj_name(self):
        ident = chouette("ident")
        ins = ["/w/proj2/admin", "/w/a/src", "/w/plain", "/r/M/.claude/worktrees/agent-x", "/r/p/admin/.claude/worktrees/a",
               "/.claude/worktrees/x", "/w/app/", "/admin", "/w/x/.claude", "/w/api-docs"] + ["/q/%s" % d for d in sorted(ident.GENERIC_DIRS)]
        old = ident._proj_root
        ident._proj_root = lambda p: p
        try:
            want = [ident._proj_name(p) for p in ins]
        finally:
            ident._proj_root = old
        got = run(H2 + "console.log(JSON.stringify([" + js(ins) + ".map(ovRepoName), Array.from(OV_GENERIC_DIRS).sort()]));")
        self.assertEqual(got, [want, sorted(ident.GENERIC_DIRS)])

    def test_r2_cap_4_more_lists_hidden(self):
        rr = ["/w/r%d" % i for i in range(1, 7)]
        c = card(cards([rs(1, cwd="/w/app", repos=["/w/app"] + rr, wrepos=[])]), "s01")
        self.assertEqual(labels(c), ["r1", "r2", "r3", "r4"])
        self.assertIn(">+6</span>", badge(c))                      # counted before the cap
        m = re.search(r'<span class=ovrpm tabindex=0 role=img data-ovtk="R-sid:s01" aria-label="([^"]*)">([^<]*)</span>', c)
        self.assertEqual(m.groups(), ("+2 more: r5, r6", "+2 more"))

    def test_hover_lists_repos(self):
        """+N badge = every repo, «+N more» = only those without a chip; also on an ended card; gone card = nothing."""
        rr = ["/w/r%d" % i for i in range(1, 7)]
        rows = [rs(1, cwd="/w/app", repos=["/w/app"] + rr), rs(2, cwd="/w/z", state="done", repos=["/w/<b>"]), rs(3, cwd="/w/q", repos=["/w/q"])]
        got = run(H2 + heads({"/w/r6": "dev"}) + "SESS = " + js(rows) + "; console.log(JSON.stringify(['R+sid:s01', 'R-sid:s01', 'R+sid:s02', 'R+sid:s03', 'R+sid:s9'].map(ovRepoPopOf)));")
        self.assertEqual(re.findall(r"<li><b>(.*?)</b>", got[0]), ["r1", "r2", "r3", "r4", "r5", "r6"])
        self.assertEqual(re.findall(r"<li><b>(.*?)</b>", got[1]), ["r5", "r6"])
        self.assertIn("<small>/w/r6 ⎇ dev</small>", got[1])
        self.assertIn("<li><b>&lt;b>", got[2])
        self.assertNotIn("<b><b>", got[2])
        self.assertEqual(got[3:], ["", ""])

    def test_hover_list_capped(self):
        wt = {"/w/k-%d" % i: "/w/k" for i in range(5)}
        x = rs(1, cwd="/w/app", repos=["/w/r%02d" % i for i in range(20)] + sorted(wt))
        h = run(H2 + "var REPO_MAIN = " + js(wt) + "; SESS = [" + js(x) + "]; console.log(JSON.stringify(ovRepoPopOf('R+sid:s01')));")
        self.assertIn("Repos 21<", h)
        self.assertEqual(h.count("<li>"), 12)
        self.assertTrue(h.endswith("<small>+9 more</small>"))
        self.assertIn("<small>+2 more</small></li>", h)

    def test_r3_r5_chip_click_opens_changes_layer_not_worklog(self):
        x = js([rs(1, cwd="/w/app", repos=["/w/app", "/w/lib"], wrepos=["/w/lib"])])
        out = run(H2 + FAKE_DOM + DOT + "var mainView = 'ov'; FEED = El('main'); SESS = " + x + "; ovPaint(); CALLS = [];"
                  " const el = find(FEED, 'ovrp'), wrap = n => ({dataset: {ovdiff: n._a['data-ovdiff'], ovcwd: n._a['data-ovcwd'], ovsid: n._a['data-ovsid']},"
                  " hasAttribute: k => k in n._a, closest: q => { const c = n.closest(q); return c && {querySelector: s => { const h = find(c, 'ovsh'); return h && {dataset: {ovsid: h._a['data-ovsid']}}; }}; }});"
                  " let STOP = 0; ovClick({target: {closest: q => wrap(el)}, stopPropagation(){ STOP++; }});"
                  " console.log(JSON.stringify([CALLS, STOP, el.nodeName]));")
        self.assertEqual(out, [[["ovcpSelect", "s01", True]], 0, "BUTTON"])   # R5: the «Changes» layer on the card's session; no loadDiff, no work log
        c = card(cards([rs(1, cwd="/w/app", repos=["/w/app", "/w/lib"], wrepos=["/w/lib"], branch="dev")]), "s01")
        self.assertEqual(head(c).count("<button"), 1)                       # the badge is a span: no nested controls

    def test_l4_chip_of_cli_without_file_history_opens_diff_window(self):
        for plat in ("cx", "gm", "cu", "cp"):
            x = js([rs(1, cwd="/w/app", repos=["/w/app", "/w/lib"], wrepos=["/w/lib"], plat=plat)])
            out = run(H2 + FAKE_DOM + DOT + "var mainView = 'ov'; FEED = El('main'); SESS = " + x + "; ovPaint(); CALLS = [];"
                      " const el = find(FEED, 'ovrp'), wrap = n => ({dataset: {ovdiff: n._a['data-ovdiff']},"
                      " hasAttribute: k => k in n._a, closest: q => { const c = n.closest(q); return c && {querySelector: s => { const h = find(c, 'ovsh'); return h && {dataset: {ovsid: h._a['data-ovsid']}}; }}; }});"
                      " ovClick({target: {closest: q => wrap(el)}}); console.log(JSON.stringify(CALLS));")
            self.assertEqual(out, [["loadDiff", "/w/lib"]], plat)                 # as before the layer: that repo's diff window

    def test_chip_branch(self):
        x = rs(1, cwd="/w/app", repos=["/w/app", "/w/lib", "/w/docs", "/w/odd"])
        c = card(cards([x], heads({"/w/lib": "feature/#653", "/w/docs": "0a1b2c3", "/w/odd": 7})), "s01")
        self.assertEqual(labels(c), ["docs⎇ 0a1b2c3", "lib⎇ feature/#653", "odd"])   # a non-string value is unknown: nothing
        self.assertEqual(chips(c)[1][3], "lib · feature/#653 · Wrote files here")
        self.assertNotIn("⎇", card(cards([x]), "s01"))                      # REPO_HEAD undefined
        self.assertNotIn("⎇", card(cards([x], heads({})), "s01"))
        y = rs(2, cwd="/w/app", repos=["/w/app", "/w/constructor", "constructor"])
        self.assertNotIn("⎇", card(cards([y], heads({})), "s02"))           # own keys only

    def test_group_branches(self):
        x = rs(1, cwd="/w/app", repos=["/w/app", "/w/m-wt2", "/w/m-wt1", "/w/m"])
        c = card(cards([x], MAP + heads({"/w/m-wt2": "feat/b", "/w/m-wt1": "feat/a"})), "s01")
        self.assertEqual(labels(c), ["m (worktree 2)⎇ feat/b+1"])
        cls, _, title, aria, _ = chips(c)[0]
        self.assertEqual(title, "")                                         # the popover lists the worktrees instead
        pop = run(H2 + MAP + heads({"/w/m-wt2": "feat/b", "/w/m-wt1": "feat/a"}) + "SESS = [" + js(x) + "];"
                  " console.log(JSON.stringify([ovRepoPopOf('R=sid:s01|/w/m'), ovRepoPopOf('R=sid:s01|/w/none'), ovRepoPopOf('R=sid:s9|/w/m')]));")
        self.assertIn('data-ovtk="R=sid:s01|/w/m"', c)
        self.assertEqual(re.findall(r"<li><b>(.*?)</b><small>(.*?)</small></li>", pop[0]),
                         [("⎇ feat/b", "/w/m-wt2"), ("⎇ feat/a", "/w/m-wt1"), ("m", "/w/m")])   # unknown branch = folder name
        self.assertEqual(pop[1:], ["", ""])
        self.assertEqual(aria, "m (worktree 2) · feat/b, feat/a · Wrote files here")
        c2 = card(cards([x], MAP + heads({"/w/m-wt2": "dev", "/w/m-wt1": "dev"})), "s01")
        self.assertEqual(labels(c2), ["m (worktree 2)⎇ dev"])
        rr = ["/w/r%d" % i for i in range(1, 7)]
        c3 = card(cards([rs(1, cwd="/w/app", repos=rr)], heads({"/w/r5": "dev"})), "s01")
        self.assertIn('data-ovtk="R-sid:s01" aria-label="+2 more: r5, r6"', c3)   # branches: test_hover_lists_repos

    def test_poll_branch_switch_keeps_order(self):
        x = js([rs(1, cwd="/w/app", repos=["/w/app", "/w/lib", "/w/docs"])])
        out = run(H2 + FAKE_DOM + DOT + "var mainView = 'ov'; FEED = El('main'); SESS = " + x + ";" + heads({"/w/lib": "aaa", "/w/docs": "zzz"})
                  + " const all = n => (n._a && String(n._a['class'] || '').split(' ').includes('ovrp') ? [n] : []).concat(...(n.childNodes || []).map(all));"
                  " ovPaint(); const a = all(FEED); const t = a.map(n => n.textContent); " + heads({"/w/lib": "zzz", "/w/docs": "aaa"}).replace("var ", "")
                  + " ovPaint(); const b = all(FEED); console.log(JSON.stringify([t, b.map(n => n.textContent), a.every((n, i) => n === b[i])]));")
        self.assertEqual(out, [["✎docs⎇ zzz", "✎lib⎇ aaa"], ["✎docs⎇ aaa", "✎lib⎇ zzz"], True])   # same nodes: focus stays

    def test_poll_sets_repo_head(self):
        line = re.search(r"(?m)^\s*(REPO_HEAD = .*)$", _src("web", "js", "95-poll.js")).group(1)
        out = run("let REPO_HEAD = {a: 'old'}; const go = s => { " + line + "\n return REPO_HEAD; };"
                  "console.log(JSON.stringify([{repoHead: {a: 'dev'}}, {}, {repoHead: ['x']}, {repoHead: 'x'}].map(go)));")
        self.assertEqual(out, [{"a": "dev"}, {}, {}, {}])
        self.assertRegex(_src("web", "js", "00-core.js"), r"(?m)^let REPO_HEAD = \{\};")

    def test_long_branch_title_aria_esc(self):
        long = "feature/" + "x" * 150 + '<"&'
        x = rs(1, cwd="/w/app", repos=["/w/app", "/w/lib", "/w/docs"])
        pre = PRE.replace("const T = s => s;", "const T = s => s === 'Security' ? 'XLATED' : s;")
        r = subprocess.run(node_e(pre + H2 + heads({"/w/lib": long, "/w/docs": "Security"}) + "SESS = " + js([x]) + "; console.log(JSON.stringify(ovHtml()));"),
                           capture_output=True, text=True, timeout=20, encoding="utf-8")
        self.assertEqual(r.returncode, 0, r.stderr)
        c = card(json.loads(r.stdout), "s01")
        want = "feature/" + "x" * 150 + "&lt;&quot;&amp;"
        docs, lib = chips(c)
        self.assertEqual(lib[2], "/w/lib ⎇ " + want)
        self.assertEqual(lib[3], "lib · " + want + " · Wrote files here")
        self.assertIn("<span class=ovrpb>⎇ " + want + "</span>", lib[4])
        self.assertNotIn(long, c)
        self.assertNotIn("XLATED", c)                                       # branch names never go through T()
        self.assertIn("⎇ Security", docs[4])

    def test_css_branch_shrinks_first(self):
        def rule(sel):
            return re.search(r"(?m)^" + re.escape(sel) + r"\{([^}]*)\}", CSS).group(1)
        shrink = {s: int(re.search(r"flex:0 (\d+) auto", rule(s)).group(1)) for s in (".ovrpn", ".ovrpb")}
        self.assertGreaterEqual(shrink[".ovrpb"], 10000 * shrink[".ovrpn"])   # at 100 a sub-pixel loss drew the name's ellipsis
        for s in (".ovrpn", ".ovrpb"):
            self.assertIn("overflow:hidden;text-overflow:ellipsis", rule(s))
        self.assertIn("min-width:3ch", rule(".ovrpb"))
        for p in ("display:inline-flex", "min-width:4ch", "max-width:40%"):
            self.assertIn(p, rule(".ovrp"))
        self.assertIn("max-width:100%", rule(".ovrp:only-of-type"))

    def test_r4_no_ovd_repos(self):
        c = card(cards([rs(1, cwd="/w/app", repos=["/w/app", "/w/lib"], wrepos=["/w/docs"])]), "s01")
        self.assertNotIn("ovd-repos", c)
        self.assertNotIn("+lib", c)
        src = _src("web", "js", "49-overview.js")
        self.assertNotIn("ovd-repos", src)
        self.assertNotIn("T('Other repos')", src)

    def test_r4_css_one_line_no_white(self):
        def rule(sel):
            return re.search(r"(?m)^" + re.escape(sel) + r"\{([^}]*)\}", CSS).group(1)
        for p in ("flex:none", "flex-wrap:nowrap", "white-space:nowrap", "overflow:hidden", "line-height:17px"):
            self.assertIn(p, rule(".ovrps"))
        for p in ("min-width:4ch", "max-width:40%", "text-overflow:ellipsis", "white-space:nowrap", "line-height:15px"):
            self.assertIn(p, rule(".ovrp"))
        self.assertIn("flex:none", rule(".ovrn"))
        for m in re.finditer(r"(?m)^[^{\n]*\.ovr[a-z-]*[^{\n]*\{([^}]*)\}", CSS):
            self.assertNotIn("#fff", m.group(1).lower())
            self.assertNotRegex(m.group(1), r"background:(?!none|var\(--nx-hover)")

    def test_metadata_and_esc_sentinel(self):
        x = rs(1, cwd="/w/app", repos=["/w/app", '/w/a<"&b', "/w/Security"], wrepos=["/w/Security"], targ=SECRET, prompt=SECRET, msg=SECRET)
        pre = PRE.replace("const T = s => s;", "const T = s => s === 'Security' ? 'XLATED' : s;")
        r = subprocess.run(node_e(pre + H2 + "SESS = " + js([x]) + "; console.log(JSON.stringify(ovHtml()));"),
                           capture_output=True, text=True, timeout=20, encoding="utf-8")
        self.assertEqual(r.returncode, 0, r.stderr)
        c = card(json.loads(r.stdout), "s01")
        self.assertNotIn(SECRET, c)
        self.assertNotIn('a<"&b', c)
        self.assertIn('data-ovdiff="/w/a&lt;&quot;&amp;b"', c)
        self.assertNotIn("XLATED", c)                                       # repo names never go through T()
        self.assertIn("Security", labels(c))


if __name__ == "__main__":
    unittest.main()
