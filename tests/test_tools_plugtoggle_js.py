"""Tools «Plugins» «Disable»/«Enable» (web/js/47r-tools-plugin.js · 47-tools.js tvwPlugins): button by state, dry-then-base
posts, reload after an in-flight poll, «Applies to new sessions» note, AGENTS.md rule 7 and Korean entries.
⚠Rule 7: nothing is written before «Apply»; Apply carries the preview's base sha."""
import json
import os
import re
import subprocess
import unittest

from tests._i18n_js import i18n_prelude
from tests._load import ROOT, js_fn
from tests._node import node_e

_STUBS = ("const T = s => s; const U = n => String(n); const fmtTok = n => 'k' + n; const TE = r => String(r && (r.err || r.error) || r || '');"
          " const TV = j => j.msg.replace(/\\{(\\w+)\\}/g, (a, k) => j.vars[k]);"
          " const diffHtml = d => '<pre>' + d + '</pre>'; const agLang = () => 'json';"
          " const esc = s => String(s).replace(/[&<>\"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '\"': '&quot;', \"'\": '&#39;'})[c]);\n")


def _run(fns, body, pre=""):
    js = _STUBS + pre + "\n".join(js_fn(n) for n in fns) + "\n" + body
    return json.loads(subprocess.run(node_e(js), capture_output=True, text=True, check=True, encoding="utf-8").stdout)


def _read(*p):
    with open(os.path.join(ROOT, *p), encoding="utf-8") as f:
        return f.read()


class PlugToggleJs(unittest.TestCase):
    def test_R1_button_label_by_state(self):
        ps = [{"id": "a@m", "name": "a", "on": True}, {"id": "b\"@m", "name": "b", "on": False}, {"name": "c", "on": True},
              {"id": "", "name": "d", "on": False}]
        out = _run(["tvwPlugBtn", "tvwPlugins"], "const P = %s; console.log(JSON.stringify([P.map(tvwPlugBtn), tvwPlugins(P, 0)]));" % json.dumps(ps))
        on, off, noid, empty = out[0]
        self.assertIn('data-tvwpt="a@m" data-on="1"', on)
        self.assertIn(">Disable</button>", on)   # R1: an on plugin offers «Disable»
        self.assertIn('data-tvwpt="b&quot;@m" data-on="0"', off)   # id escaped in the attribute
        self.assertIn(">Enable</button>", off)
        self.assertTrue(on.startswith("<button type=button"))   # a native button: a Tab stop
        self.assertEqual([noid, empty], ["", ""])   # R1: no id from the server = no button, never a broken one
        h = out[1]
        self.assertEqual(h.count("<td class=tvwpa>"), 4)   # every row keeps its 6th cell
        self.assertEqual(h.count("data-tvwpt="), 2)
        self.assertEqual(len(re.findall(r"<th[ >]", h)), 6)

    def test_managed_plugin_has_label_not_button(self):
        out = _run(["tvwPlugBtn"], "console.log(JSON.stringify([true, false].map(on => tvwPlugBtn({id: 'a@m', name: 'a', on, org: true}))));")
        for h in out:
            self.assertNotIn("<button", h)
            self.assertNotIn("data-tvwpt", h)
            self.assertIn(">managed</span>", h)

    def test_same_name_plugins_show_their_marketplace(self):
        ps = [{"id": "dup@mk1", "name": "dup", "on": True}, {"id": "dup@<b>", "name": "dup", "on": False},
              {"id": "solo@mk1", "name": "solo", "on": True}, {"name": "old<", "on": True}]
        h = _run(["tvwPlugBtn", "tvwPlugins"], "console.log(JSON.stringify(tvwPlugins(%s, 0)));" % json.dumps(ps))
        self.assertEqual(re.findall(r"<td class=brn title=\"(.*?)\">(.*?)</td>", h),
                         [("dup@mk1", "dup@mk1"), ("dup@&lt;b&gt;", "dup@&lt;b&gt;"), ("solo@mk1", "solo"), ("old&lt;", "old&lt;")])

    def test_R1_apply_posts_base(self):
        pre = ("var PLTG = null, CALLS = [], PAINT = 0, RELOAD = 0, toolsBusy = false; function pltgPaint(){ PAINT++; }"
               " function pltgReload(){ RELOAD++; } var REPLY = {};"
               " async function postJSON(u, b){ CALLS.push([u, b]); return REPLY[b.dry ? 'dry' : 'wet']; }\n")
        body = ("(async () => {"
                " REPLY.dry = {ok: true, diff: '-  \"a@m\": true\\n+  \"a@m\": false', base: 'sha1'};"
                " REPLY.wet = {ok: true, changed: true, backup: 'tool-trash/x.json'};"
                " await pltgPreview('a@m', false); const prev = JSON.parse(JSON.stringify(PLTG)); const reloadsAfterPreview = RELOAD;"
                " await pltgApply(); const done = PLTG;"
                # late reply: the panel moved to another plugin before the preview answered
                " let res; REPLY.dry = new Promise(r => { res = r; }); const p = pltgPreview('x@m', true); PLTG = {st: 'busy', id: 'y@m', on: true};"
                " res({ok: true, diff: 'd', base: 's'}); await p;"
                " console.log(JSON.stringify([CALLS, prev, done, reloadsAfterPreview, RELOAD, PLTG])); })();")
        calls, prev, done, r0, r1, late = _run(["pltgPreview", "pltgApply"], body, pre)
        self.assertEqual(calls[0], ["/api/plugins/toggle", {"id": "a@m", "on": False, "dry": True}])   # R1: preview first, no base
        self.assertEqual(calls[1], ["/api/plugins/toggle", {"id": "a@m", "on": False, "dry": False, "base": "sha1"}])   # R1: Apply posts base
        self.assertEqual(prev["st"], "prev")
        self.assertEqual(r0, 0)   # R1: nothing reloads (nothing written) before Apply
        self.assertEqual(r1, 1)
        self.assertEqual(done["st"], "done")
        self.assertIn("tool-trash/x.json", done["msg"])
        self.assertEqual(late, {"st": "busy", "id": "y@m", "on": True})   # a late reply for another id is dropped

    def test_R2_reload_waits_busy(self):
        pre = ("var toolsBusy = true, LOADS = [], Q = []; function loadTools(f){ LOADS.push(f); }"
               " function setTimeout(f, ms){ Q.push(f); }\n")
        body = ("pltgReload(0); const a = [LOADS.length, Q.length]; Q.shift()(); const b = [LOADS.length, Q.length];"
                " toolsBusy = false; Q.shift()(); const c = [LOADS.slice(), Q.length];"
                " toolsBusy = true; LOADS = []; Q = []; pltgReload(20); const d = [LOADS.slice(), Q.length];"
                " console.log(JSON.stringify([a, b, c, d]));")
        a, b, c, d = _run(["pltgReload"], body, pre)
        self.assertEqual(a, [0, 1])   # R2: a poll fetch in flight predates the write, so wait for it
        self.assertEqual(b, [0, 1])
        self.assertEqual(c, [[True], 0])   # then a forced reload
        self.assertEqual(d, [[True], 0])   # bounded: after 20 tries it forces anyway

    def test_R2_applies_new_sessions_note(self):
        pre = "var PLTG = null;\n"
        body = ("const out = [];"
                " PLTG = {st: 'prev', id: '<i>@m', on: false, diff: 'D', base: 's'}; out.push(pltgHtml());"
                " PLTG = {st: 'done', id: 'a@m', on: false, msg: 'Turned off. Backup: <b>'}; out.push(pltgHtml());"
                " PLTG = {st: 'done', id: 'a@m', on: false, nonote: true, msg: 'Demo — nothing is written'}; out.push(pltgHtml());"
                " PLTG = {st: 'err', id: 'a@m', on: false, msg: 'x', again: true}; out.push(pltgHtml());"
                " console.log(JSON.stringify(out));")
        prev, done, demo, err = _run(["pltgTitle", "pltgHtml"], body, pre)
        self.assertIn("Applies to new sessions", prev)   # R2
        self.assertIn("Nothing is written until Apply.", prev)   # R1
        self.assertIn("data-pltga=apply", prev)
        self.assertIn("&lt;i&gt;@m", prev)   # id escaped
        self.assertIn("Applies to new sessions", done)
        self.assertIn("Backup: &lt;b&gt;", done)
        self.assertNotIn("Applies to new sessions", demo)
        self.assertNotIn("data-pltga=apply", err)
        self.assertIn("data-pltga=again", err)

    def test_R1_view_switch_closes_dialog(self):
        pre = ("var R = {pl: 0, rm: 0}, softErr = () => {}, ARCH = null; function ovCloseAll(){}"
               " const document = {body: {}, activeElement: null};"
               " var PLTG = {st: 'prev', id: 'a@m'}; function pltgClose(){ PLTG = null; R.pl++; }\n")
        body = ("mvCloseOverlays(); const a = [R.pl, PLTG];"
                " var HNRM = {st: 'prev'}; function hnRmClose(){ HNRM = null; R.rm++; } PLTG = {st: 'busy', id: 'b@m'};"
                " mvCloseOverlays(); const b = [R.pl, R.rm, PLTG, HNRM]; mvCloseOverlays();"
                " console.log(JSON.stringify([a, b, [R.pl, R.rm]]));")
        a, b, c = _run(["mvCloseOverlays"], body, pre)
        self.assertEqual(a, [1, None])   # R1: the body-level panel does not outlive the Tools tab (no HNRM defined)
        self.assertEqual(b, [2, 1, None, None])   # both body dialogs close on one switch
        self.assertEqual(c, [2, 1])   # nothing open = nothing closed again

    def test_R1_tools_subview_switch_closes_dialog(self):
        pre = ("var R = {pl: [], paint: 0}, TLVIEWS = ['tools', 'mcp'], TLVIEW = 'tools', mainView = 'tools';"
               " function lsSet(){} function setMainView(){} function tlPaint(){ R.paint++; }"
               " var PLTG = {st: 'prev', id: 'a@m'}; function pltgClose(k){ PLTG = null; R.pl.push(k); }\n")
        body = ("tlSetView('tools'); const a = [R.pl.length, !!PLTG]; tlSetView('mcp'); const b = [R.pl.slice(), PLTG, TLVIEW];"
                " tlSetView('mcp'); console.log(JSON.stringify([a, b, R.pl.length]));")
        a, b, n = _run(["tlSetView"], body, pre)
        self.assertEqual(a, [0, True])   # R1: staying on the Tools list keeps the panel
        self.assertEqual(b, [[True], None, "mcp"])   # R1: leaving it closes the panel without moving focus to a gone row
        self.assertEqual(n, 1)

    def test_R3_error_codes_map(self):
        cases = [[409, "file changed since the preview (open it again)"], [409, "already in that state (reload the list)"],
                 [404, "plugin not installed (reload the list)"], [404, "settings.json not found"], [400, "symlink refused"],
                 [403, "viewer origin required"], [500, "could not edit safely (edit by hand)"]]
        body = ("const C = %s; console.log(JSON.stringify(C.map(([s, m]) => { const e = new Error(m); e.status = s; e.body = {ok: false, err: m};"
                " return [pltgErr(e), pltgSame(e)]; })));") % json.dumps(cases)
        out = _run(["pltgSame", "pltgErr"], body)
        self.assertEqual(out[0], ["The file changed since the preview. Preview again.", False])   # R3 sha mismatch: «Preview again»
        self.assertEqual(out[1], ["The plugin is already in that state. Reload the list.", True])   # stale list, not a sha mismatch
        self.assertIn("not installed", out[2][0])
        self.assertIn("settings.json was not found", out[3][0])
        self.assertIn("symlink", out[4][0])
        self.assertIn("viewer page", out[5][0])
        self.assertTrue(out[6][0].startswith("Not changed: "))

    def test_R4_agents_md_names_enabledPlugins(self):
        a = _read("AGENTS.md")
        impl = next(ln for ln in a.splitlines() if "Implemented today" in ln)
        self.assertIn("enabledPlugins", impl)
        keys = a.split("three keys only", 1)[1].split("**External CLI hook files", 1)[0]
        self.assertIn("`enabledPlugins` (primary `~/.claude/settings.json` only)", keys)   # R4: primary file only, same guards
        for g in ("confirm", "backup", "Origin", "symlinked", "every other byte identical"):
            self.assertIn(g, keys.split("`enabledPlugins`", 1)[1])

    def test_R4_ko_entries(self):
        src = _read("web", "js", "47r-tools-plugin.js")
        lits = set()
        for arg in re.findall(r"\bT\(((?:'[^']*'|[^()'])*)\)", src):   # every quoted literal inside a T(...) call
            lits |= set(re.findall(r"'([^']+)'", arg))
        lits |= set(re.findall(r"'(Turned (?:on|off)\. Backup: \{f\})'", src))   # TV() msg keys
        self.assertIn("Applies to new sessions", lits)
        self.assertIn("Disable", lits)
        js = i18n_prelude("'ko'", ("T",)) + "console.log(JSON.stringify(%s.filter(s => T(s) === s)));" % json.dumps(sorted(lits))
        miss = json.loads(subprocess.run(node_e(js), capture_output=True, text=True, check=True, encoding="utf-8").stdout)
        self.assertEqual(miss, [])


if __name__ == "__main__":
    unittest.main()
