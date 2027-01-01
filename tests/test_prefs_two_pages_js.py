"""Two open pages share one preference store: a page that changes one field keeps what the other page saved, and a change
listener never writes (two pages would ping-pong). 15-alarms (alert policy), 20-session-state (session filter), 41-sesdrawer (pin/open)."""
import json
import re
import subprocess
import unittest

from tests._load import js_all, js_fn
from tests._node import node_e


def block(pat):
    return re.search(pat, js_all(), re.S | re.M).group(0)


# STORE is the shared file; each page() has its own UIS whose writes reach the other pages' listeners, as app-head pull() does.
STORE = r"""
const DB = {}, PAGES = [], WR = []; let NOTIFY = 0;
function page(src, init){
  const L = [], me = {n: PAGES.length, L, paints: []};
  const UIS = {getItem: k => k in DB ? DB[k] : null, onChange: f => L.push(f), removeItem: k => { delete DB[k]; },
    setItem(k, v){ v = String(v); if(DB[k] === v) return; DB[k] = v; WR.push([me.n, k, NOTIFY]);
      NOTIFY++; for(const p of PAGES) if(p !== me) p.L.forEach(f => f([k])); NOTIFY--; }};
  PAGES.push(me);
  me.run = new Function('UIS', 'me', HELP + src)(UIS, me);
  return me;
}
const HELP = "const softErr = (t, e) => { throw e; }; const paint = n => () => me.paints.push(n);"
  + "const buildAlarm = paint('alarm'), buildSessions = paint('sess'), buildTodo = paint('todo');";
"""

LS = "\n".join(js_fn(n) for n in ("lsGet", "lsSet", "lsDel", "lsJson", "lsSetJson"))
ALARM = "\n".join([block(r"^const APOL_PRESET = .*?;$"), js_fn("apolLoad"), block(r"^let APOL = .*?$"), js_fn("apolSave"), js_fn("apolSync"),
                   block(r"^try\{ UIS\.onChange\(apolSync\);.*?$")]) + "\nreturn s => eval(s);"
FILT = "\n".join([block(r"^const IDLE_STEPS .*?$"), block(r"^const GIT_STEPS .*?$"), block(r"^let idleMin = .*?$"), js_fn("sessFilLoad"), "sessFilLoad();",
                  js_fn("saveFil"), js_fn("sessFilSync"), block(r"^try\{ UIS\.onChange\(sessFilSync\);.*?$")]) + "\nreturn s => eval(s);"
DRAW = ("const ISPOP = false, ISWP = false, ISBP = false, document = {getElementById: () => null, activeElement: null, body: {}}; let sessHover = false, sesdrFrom = null, sesdrAttn = false;"
        "const sesdrApply = () => {};\n" + block(r"^let SESPIN = .*?$") + "\n" + block(r"^\(function\(\)\{\n  let p = lsGet\('chouette\.sespin'.*?^\}\)\(\);")
        + "\n" + "\n".join(js_fn(n) for n in ("sesdrSave", "sesdrOpen", "sesdrPin")) + "\nreturn s => eval(s);")


def run(src, body):
    js = STORE + "const SRC = " + json.dumps(LS + "\n" + src) + ";\nconst R = {};\n" + body + "\nprocess.stdout.write(JSON.stringify(R));"
    r = subprocess.run(node_e(js), capture_output=True, text=True, timeout=20, encoding="utf-8")
    if r.returncode != 0:
        raise AssertionError(r.stderr)
    return json.loads(r.stdout)


class TwoPages(unittest.TestCase):
    def test_alert_policy(self):
        R = run(ALARM, "const A = page(SRC), B = page(SRC);"
                "A.run(\"APOL.preset = 'all'; APOL.kinds = Object.assign({}, APOL_PRESET.all); apolSave()\");"
                "R.b = B.run('APOL.preset'); R.paint = B.paints; B.run('APOL.group = false; apolSave()');"
                "R.db = JSON.parse(DB.mbAlertPolicy); R.a = A.run('[APOL.preset, APOL.group]'); R.wr = WR;")
        self.assertEqual((R["b"], R["paint"]), ("all", ["alarm"]))
        self.assertEqual((R["db"]["preset"], R["db"]["group"], R["db"]["kinds"]["agent"]), ("all", False, "badge"))
        self.assertEqual(R["a"], ["all", False])
        self.assertEqual(R["wr"], [[0, "mbAlertPolicy", 0], [1, "mbAlertPolicy", 0]])   # no write while notifying

    def test_session_filter(self):
        R = run(FILT, "const A = page(SRC), B = page(SRC); A.run('idleMin = 30; saveFil()'); R.paint = B.paints.slice();"
                "B.run(\"gitFil = 'push'; saveFil()\"); R.db = JSON.parse(DB.mbSessFil); R.a = A.run('[idleMin, gitFil, stFil]');"
                "B.run(\"idleMin = 0; gitFil = ''; saveFil()\"); R.a2 = A.run('[idleMin, gitFil, stFil]'); R.wr = WR.map(w => w[2]);")
        self.assertEqual(R["paint"], ["sess", "todo"])
        self.assertEqual(R["db"], {"idle": 30, "git": "push", "st": ""})
        self.assertEqual((R["a"], R["a2"]), ([30, "push", ""], [0, "", ""]))   # a cleared filter clears on the other page too
        self.assertEqual(R["wr"], [0, 0, 0])

    def test_other_keys_do_not_repaint(self):
        for src in (ALARM, FILT):
            R = run(src, "const A = page(SRC); A.L.forEach(f => { f(['mbOther']); f(undefined); }); R.p = A.paints;")
            self.assertEqual(R["p"], [])

    def test_drawer_open_keeps_the_other_pages_pin(self):
        R = run(DRAW, "const A = page(SRC), B = page(SRC); A.run('sesdrPin(true, true)'); B.run('sesdrOpen(true, false)');"
                "R.db = [DB['chouette.sespin'], DB['chouette.sesdr']]; R.b = B.run('SESPIN'); R.keys = WR.filter(w => w[0] === 1).map(w => w[1]);"
                "B.run('sesdrPin(true, true)'); B.run('sesdrPin(false, false)'); R.un = [DB['chouette.sespin'], DB['chouette.sesdr']];")
        self.assertEqual(R["db"], ["1", "1"])
        self.assertIs(R["b"], False)   # page B's own drawer does not move
        self.assertNotIn("chouette.sespin", R["keys"])
        self.assertEqual(R["un"], ["0", "0"])


if __name__ == "__main__":
    unittest.main()
