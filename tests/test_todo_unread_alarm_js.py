"""Health strip «Unread» cell -> alerts panel (web/js/25-health-todo.js buildTodo .td onclick).

⚠The cell sits outside #alarm: without stopPropagation the window outside-click listener (95-poll.js) saw the same
click with alarmOpen true and closed the panel at once. Node with stubs; no live files."""
import json
import shutil
import subprocess
import unittest

from tests._load import js_all
from tests._node import node_e


def td_onclick():
    """The `.td` click handler arrow from buildTodo, as an expression."""
    s = js_all()
    head = "bar.querySelectorAll('.td').forEach(el => el.onclick = "
    i = s.index(head) + len(head)
    return s[i:s.index("\n  });", i) + 4]


def outside_click():
    """The window click listener that closes the alarm on an outside click."""
    s = js_all()
    i = s.index("addEventListener('click',(e)=>{ const a=document.getElementById('alarm');")
    return s[i:s.index("openAlarm(false); });", i) + len("openAlarm(false); });")]


def run(go):
    src = (
        "const R = {stopped: false, keep: null};\n"
        "let alarmOpen = false, alarmPtrEnd = 0;\n"
        "function openAlarm(f){ alarmOpen = f === undefined ? !alarmOpen : f; }\n"
        "function ovCloseAll(keep){ R.keep = keep; if(keep !== 'alarm') alarmOpen = false; }\n"
        "const ALARM = {contains: t => t === ALARM};\n"
        "const document = {getElementById: id => id === 'alarm' ? ALARM : null, contains: () => true};\n"
        "let LISTENER = null;\n"
        "function addEventListener(type, fn){ if(type === 'click') LISTENER = fn; }\n"
        + outside_click() + "\n"
        "const el = {dataset: {go: " + json.dumps(go) + "}};\n"
        "const handler = " + td_onclick() + ";\n"
        "const ev = {target: el, stopPropagation(){ R.stopped = true; }};\n"
        "handler(ev);\n"
        "if(!R.stopped) LISTENER(ev);   // the click bubbles on to window unless stopped\n"
        "R.open = alarmOpen;\n"
        "process.stdout.write(JSON.stringify(R));")
    r = subprocess.run(node_e(src), capture_output=True, text=True, timeout=20, encoding="utf-8")
    if r.returncode != 0:
        raise AssertionError(r.stderr)
    return json.loads(r.stdout)


@unittest.skipUnless(shutil.which("node"), "node not installed")
class UnreadCellOpensAlarm(unittest.TestCase):
    def test_unread_click_keeps_alarm_open(self):
        r = run("bell")
        self.assertTrue(r["stopped"])
        self.assertTrue(r["open"])

    def test_unread_click_closes_other_overlays_but_alarm(self):
        self.assertEqual(run("bell")["keep"], "alarm")


if __name__ == "__main__":
    unittest.main()
