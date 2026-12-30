"""Composer Enter handlers (chat box, work-popup composer, attention reply, To-do add box, Cmd+K palette) ignore Safari's IME commit Enter
(keyCode 229 with isComposing false), a network failure on send shows fetchErrMsg's text, not the browser's
untranslated «Failed to fetch», and text typed in the chat box while a post is pending stays."""
import json
import re
import subprocess
import unittest
from pathlib import Path

from tests._load import js_fn
from tests._node import node_e

WEB = Path(__file__).resolve().parent.parent / "web" / "js"


def run(js):
    return json.loads(subprocess.run(node_e(js), capture_output=True, text=True, check=True, encoding="utf-8").stdout)


def dom_ready(rel):
    # The file's DOMContentLoaded block, which wires the composer's keydown handler.
    src = (WEB / rel).read_text(encoding="utf-8")
    return re.search(r"^window\.addEventListener\('DOMContentLoaded', \(\) ?=> ?\{.*?^\}\);", src, re.S | re.M).group(0)


# A DOM stub that records listeners; fire(id, ev) runs the element's keydown handlers.
DOM = r"""
const L = {}; let READY = null, SENT = 0;
function mk(id){ return {id, style:{}, value:'', addEventListener(t, f){ (L[id + ':' + t] = L[id + ':' + t] || []).push(f); }}; }
const EL = {};
const document = {getElementById: i => EL[i] || (EL[i] = mk(i))};
const window = {addEventListener(t, f){ if(t === 'DOMContentLoaded') READY = f; }};
function fire(id, o){ let pd = false; const e = Object.assign({key: 'Enter', shiftKey: false, isComposing: false, keyCode: 13,
  preventDefault(){ pd = true; }}, o); (L[id + ':keydown'] || []).forEach(f => f(e)); return pd; }
"""

KEYS = "const out = {plain: fire(ID, {}), ime: fire(ID, {keyCode: 229}), composing: fire(ID, {isComposing: true})};"


class ImeCommitEnter(unittest.TestCase):
    def check(self, out):
        self.assertEqual(out, {"plain": True, "ime": False, "composing": False, "sent": 1})

    def test_chat_box(self):
        js = (DOM + "function hdrLang(){} function send(){ SENT++; }\n" + dom_ready("10-feed.js") + "\nREADY();\n"
              + KEYS.replace("ID", "'cbox'") + "out.sent = SENT; process.stdout.write(JSON.stringify(out));")
        self.check(run(js))

    def test_work_popup_composer(self):
        js = (DOM + "const ISWP = true; let wkcAsk = null; function wkcSend(){ SENT++; }\n" + dom_ready("36-wkcompose.js")
              + "\nREADY();\n" + KEYS.replace("ID", "'wkcbox'") + "out.sent = SENT; process.stdout.write(JSON.stringify(out));")
        self.check(run(js))

    def test_attention_reply(self):
        js = (DOM + "let attnRp = {id: 's1', to: 'mb-s1', draft: '', busy: false}, attnHtml = '';"
              " function buildAttn(){} function attnRpSend(){ SENT++; }\n" + js_fn("attnRpKey") + "\n"
              "const tgt = {value: 'hi', matches: s => s === '.atrpi'};\n"
              "L['r:keydown'] = [e => attnRpKey(Object.assign(e, {target: tgt}), null)];\n"
              + KEYS.replace("ID", "'r'") + "out.sent = SENT; process.stdout.write(JSON.stringify(out));")
        self.check(run(js))

    def test_todo_add_box(self):
        # stodoKeydown returns before preventDefault when it ignores the key, so pd mirrors «would add».
        js = (DOM + "const STODO_DRAFT = {}, STODO_SENDING = new Set(); function stodoCwd(){ return '/r'; }"
              " function stodoPost(){ SENT++; return new Promise(() => {}); }\n" + js_fn("stodoKeydown") + "\n"
              "const tgt = {value: 'buy milk', classList: {contains: c => c === 'stda'}, getAttribute: () => 'S|/r'};\n"
              "L['td:keydown'] = [e => stodoKeydown(Object.assign(e, {target: tgt, stopPropagation(){}}))];\n"
              + KEYS.replace("ID", "'td'") + "out.sent = SENT; process.stdout.write(JSON.stringify(out));")
        out = run(js)
        self.assertEqual((out["ime"], out["composing"], out["sent"]), (False, False, 1))

    def test_palette_enter(self):
        # The page-wide keydown listener in 40-sessions.js (Cmd+K and the palette's own keys).
        src = (WEB / "40-sessions.js").read_text(encoding="utf-8")
        block = re.search(r"^document\.addEventListener\('keydown', e => \{.*?^\}\);", src, re.S | re.M).group(0)
        js = (DOM + "let cpOn = true, cpSel = 0; const cpRows = ['row'];"
              " function cpGo(){ SENT++; } function cpClose(){} function cpPaint(){}\n"
              "document.addEventListener = (t, f) => { L['doc:' + t] = [f]; };\n" + block + "\n"
              + KEYS.replace("ID", "'doc'") + "out.sent = SENT; process.stdout.write(JSON.stringify(out));")
        self.check(run(js))


class NetworkErrorText(unittest.TestCase):
    STUB = ("function T(s){ return 'T:' + s; } function TE(s){ return 'TE:' + s; }\n" + js_fn("fetchErrMsg") + "\n"
            "let ERR = new TypeError('Failed to fetch'); const SHOWN = [];\n"
            "function postJSON(){ return Promise.reject(ERR); }\n")

    def test_chat_send(self):
        js = (self.STUB + "function mk(){ return {value: ' hi ', style: {}, focus(){}, disabled: false}; }\n"
              "const E = {cbox: mk(), csend: mk()}; const document = {getElementById: i => E[i]};\n"
              "let replyTo = null; const MSGS = [];\n"
              "function chatTarget(){ return {room: 'r1'}; } function ctoPaint(){} function note(){}\n"
              "async function uiAlert(t, o){ SHOWN.push(o.body); }\n" + js_fn("send") + "\n"
              "(async () => { await send(); ERR = new Error('server text'); await send();"
              " process.stdout.write(JSON.stringify(SHOWN)); })();")
        self.assertEqual(run(js), ["T:check the server", "TE:server text"])

    def test_work_popup_send(self):
        js = (self.STUB + "function mk(){ return {value: 'hi', style: {}, focus(){}, disabled: false, hidden: true, innerHTML: ''}; }\n"
              "const E = {wkcsend: mk(), wkcbox: mk(), wkcq: mk()}; const document = {getElementById: i => E[i]};\n"
              "let wkcBusy = false, wkcAsk = null; function wkcPaint(){}\n"
              "function note(s){ SHOWN.push(s); }\n" + js_fn("wkcPost") + "\n"
              "(async () => { await wkcPost('s1', 'hi'); ERR = new Error('server text'); await wkcPost('s1', 'hi');"
              " process.stdout.write(JSON.stringify(SHOWN)); })();")
        self.assertEqual(run(js), ["T:Could not send: T:check the server", "T:Could not send: TE:server text"])


class TypedWhilePending(unittest.TestCase):
    # `mid` runs while the POST is pending; returns [box text, reply target] after it.
    def after(self, mid):
        js = ("function T(s){ return s; } function mk(){ return {value: ' hi ', style: {}, focus(){}, disabled: false}; }\n"
              "const E = {cbox: mk(), csend: mk()}; const document = {getElementById: i => E[i]};\n"
              "let replyTo = 'm1', GO; const MSGS = [];\n"
              "function setReply(id){ replyTo = id; } function chatTarget(){ return {room: 'r1'}; } function ctoPaint(){} async function poll(){}\n"
              "function postJSON(){ return new Promise(r => { GO = r; }); }\n" + js_fn("send") + "\n"
              "(async () => { const p = send(); " + mid + " GO({ok: true}); await p;"
              " process.stdout.write(JSON.stringify([E.cbox.value, replyTo])); })();")
        return run(js)

    def test_sent_text_is_cleared_with_its_reply_target(self):
        self.assertEqual(self.after(""), ["", None])

    def test_typed_text_stays_under_the_same_reply_target(self):
        # ⚠Dropping the target would send the rest of a DM reply to the open room.
        self.assertEqual(self.after("E.cbox.value = 'hi there';"), ["hi there", "m1"])

    def test_reply_target_picked_meanwhile_stays(self):
        self.assertEqual(self.after("setReply('m2');"), ["", "m2"])


if __name__ == "__main__":
    unittest.main()
