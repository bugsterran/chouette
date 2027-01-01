"""Session search (Cmd+K cpMatch) finds platforms by Korean alias too, since platName shows Latin only. Runs JS through node."""
import json
import shutil
import subprocess
import unittest

from tests._i18n_js import i18n_switch
from tests._load import js_fn
from tests._node import node_e

STUBS = """
const AILG = {cc: ['Claude'], gm: ['Gemini'], cx: ['Codex']};
const LBL = {unknown: '', idle: '유휴'};
const stateLbl = k => LBL[k] || '';
"""
STOP_FNS = ("sessStop", "sessStopLbl", "wfRunning", "waitOnLabel", "sessLabel")
ROWS = [
    {"id": "a", "plat": "gm", "project": "alpha", "cwd": "/w/alpha", "model": "gemini-2.5-pro", "state": "idle"},
    {"id": "b", "plat": "cx", "project": "beta", "cwd": "/w/beta", "model": "gpt-5", "state": "idle"},
    {"id": "c", "project": "gamma", "cwd": "/w/gamma", "model": "opus", "state": "idle"},
]


@unittest.skipUnless(shutil.which("node"), "node not installed")
class PlatSearch(unittest.TestCase):
    def ids(self, q):
        return self.find(STUBS, q, ROWS)

    def find(self, stubs, q, rows, lang="ko"):
        src = "let LANG = " + json.dumps(lang) + ";\n" + i18n_switch(("T", "TV", "U", "srvEn")) + stubs + "\n".join(js_fn(n) for n in ("platName", "platHay", "cpHay", "cpMatch") + STOP_FNS) \
            + "\nprocess.stdout.write(JSON.stringify(cpMatch(" + json.dumps(q) + ", " + json.dumps(rows) + ").map(x => x.id)));"
        r = subprocess.run(node_e(src), capture_output=True, text=True, timeout=20, encoding="utf-8")
        if r.returncode != 0:
            raise AssertionError(r.stderr)
        return json.loads(r.stdout)

    def test_korean_aliases(self):
        self.assertEqual(self.ids("제미나이"), ["a"])
        self.assertEqual(self.ids("코덱스"), ["b"])
        self.assertEqual(self.ids("클로드"), ["c"])

    def test_latin_names_case_insensitive(self):
        self.assertEqual(self.ids("GEMINI"), ["a"])
        self.assertEqual(self.ids("codex"), ["b"])
        self.assertEqual(self.ids("Claude"), ["c"])

    def test_stopped_rows_found_by_the_shown_word(self):
        st = "const AILG = {cc: ['Claude']}; const stateLbl = k => T({wait: 'Awaiting input', tool: 'Running a tool'}[k] || k);\n"
        w = {"state": "wait", "apiErr": "limit", "apiErrAt": 50}
        rows = [dict(w, id="err"), dict(w, id="slp", apiErr="sleep"), dict(w, id="replied", humanAt=60), {"id": "plain", "state": "wait"},
                dict(w, id="bg", bgs=[{}]), dict(w, id="sent", gotPrompt=5)]   # bg, sent: the row shows another word
        for lang, q, want in (("en", "stopped", ["err", "slp"]), ("en", "stopped error", ["err"]), ("en", "sleep", ["slp"]),
                              ("ko", "오류로", ["err"]), ("ko", "잠자기", ["slp"]),
                              ("en", "awaiting input", ["replied", "plain", "bg", "sent"]), ("ko", "입력 대기", ["replied", "plain", "bg", "sent"])):
            self.assertEqual(self.find(st, q, rows, lang), want, (lang, q))

    def test_plain_query_unchanged(self):
        self.assertEqual(self.ids(""), ["a", "b", "c"])
        self.assertEqual(self.ids("beta"), ["b"])
        self.assertEqual(self.ids("제미나이 alpha"), ["a"])
        self.assertEqual(self.ids("제미나이 beta"), [])
        self.assertEqual(self.ids("nomatch"), [])


if __name__ == "__main__":
    unittest.main()
