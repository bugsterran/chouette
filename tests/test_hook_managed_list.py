"""Organization-managed hooks in Harness, Tools and Session tools (chouette/hook_managed.py `managed_groups` and its consumers).

Every root is a temp dir (SYS_DIR included), telemetry days are fixed and the clock-based helper is patched: no live file, clock or network.
"""
import json
import ntpath
import os
import posixpath
import shutil
import tempfile
import types
import time
import unittest
from unittest import mock

from tests import _load

HM = _load.chouette("hook_managed")
H = _load.chouette("harness")
HV = _load.chouette("harness_verdict")
TV = _load.chouette("toolinv")
TX = _load.chouette("toolinv_ext")
MC = _load.chouette("mcp_conn")
CX = _load.chouette("ctxsrc")
PL = _load.chouette("pipeline")
OH = _load.chouette("otel_hooks")
DT = _load.chouette("demo_tools")
SYS_DEFAULT = HM.SYS_DIR      # as tests/_load.py left it
LEAK = "SENTINEL"             # in every value that must stay on the server
DAY = "2026-10-01"
HL = {"hookctx:PreToolUse:Bash": {"n": 2, "bytes": 700}}


def _cmd(c, **kw):
    return dict({"type": "command", "command": c}, **kw)


def _grp(m, *hooks):
    return {"matcher": m, "hooks": list(hooks)}


ORG = _cmd("ORG_KEY=%s-env python3 -u /opt/%s-dir/org-guard.py --token %s-arg" % (LEAK, LEAK, LEAK), timeout=10)


class ManagedListTest(unittest.TestCase):
    def setUp(self):
        t = self.tmp = tempfile.mkdtemp(prefix="chouette-hml-")
        self.addCleanup(shutil.rmtree, t, True)
        self.cd, self.sys, self.proj = (os.path.join(t, x) for x in ("claude", "sys", "proj"))
        for d in (self.cd, self.sys, self.proj):
            os.makedirs(d)
        self.user = {"PreToolUse": [_grp("Bash", _cmd("python3 /u/guard.py", timeout=5), _cmd("python3 /u/second.py", timeout=5))],
                     "PostToolUse": [_grp("Write", _cmd("python3 /u/after.py", timeout=5))]}
        self._w("claude/settings.json", {"hooks": self.user})
        self._w("cj.json", {})
        for mod, k, v in ((HM, "SYS_DIR", self.sys), (CX, "CLAUDE_DIR", self.cd), (CX, "CLAUDE_JSON", os.path.join(t, "cj.json")),
                          (CX, "CLAUDE_PROJECTS", os.path.join(t, "projects")), (CX, "_git_root", lambda c: ""),
                          (TV, "known_projects", lambda: [self.proj]), (TV, "tool_uses", lambda d: {}), (TV, "hook_load", lambda d: HL),
                          (TV, "scanning", lambda d=None: False), (TX, "_raw_ext", lambda: []), (H, "tool_uses", lambda d: {}),
                          (H, "scanning", lambda d=None: False), (H, "mcp_status", lambda d: {}), (H, "_proj_ok", lambda p: p == self.proj),
                          (PL, "_proj_ok", lambda p: p == self.proj), (H, "DATA_DIR", os.path.join(t, "data")), (H, "_days_since", lambda y: 5),
                          (OH, "_oh", {}), (OH, "_ohn", {}), (OH, "_ohx", {}), (OH, "_oh_meta", dict(OH._oh_meta, loaded=True)),
                          (OH, "OH_FILE", os.path.join(t, "otel-hooks.json"))):
            p = mock.patch.object(mod, k, v)
            p.start()
            self.addCleanup(p.stop)

    def _w(self, rel, doc):
        p = os.path.join(self.tmp, *rel.split("/"))
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8") as f:
            f.write(doc if isinstance(doc, str) else json.dumps(doc))

    def _remote(self, hooks):
        self._w("claude/remote-settings.json", {"hooks": hooks})

    def _rows(self):
        """{event: rows} with telemetry on, built from the real inventory."""
        items = [x for x in TV._raw_items() if x["kind"] == "hook"]
        return {e["ev"]: e["hooks"] for e in H._hook_rows(items, self.proj, {}, since="2026-09-30")}

    def _kinds(self):
        return MC._cc_kinds({"kinds": {}}, TV._raw_items(), self.proj)

    def _all(self):
        code, b = H.harness(self.proj, 30)
        self.assertEqual(code, 200)
        return [HV.verdict(b, 30), TV.scan_items(30), self._kinds()]

    def test_harness_row(self):
        """[R1] a managed hook is a row under its event; [R2] with nothing to open or remove."""
        self._remote({"PreToolUse": [_grp("Bash", ORG)], "Stop": [{"hooks": [
            {"type": "http", "url": "https://x/" + LEAK}, {"type": "prompt", "prompt": LEAK}, {"type": "mcp_tool", "server": LEAK, "tool": LEAK},
            {"type": "agent", "prompt": LEAK}, _cmd('python3 "/a b' + LEAK), {"type": "later-" + LEAK}]}]})
        rows = self._rows()
        r, u = rows["PreToolUse"][-1], rows["PreToolUse"][0]
        self.assertEqual((r["scope"], r["src"], r["cmd"], r["matcher"], r["timeout"]), ("managed", "managed", "org-guard.py", "Bash", 10))
        self.assertEqual((r["n"], r["qwhy"], r["eff"], r["open"], r["rm"], r["cost"], r["over"]), (None, "managed", "ext", "", "", None, False))
        self.assertEqual(sorted(r), sorted(u))                               # same keys as every other row
        self.assertEqual([(x["cmd"], x["tdef"]) for x in rows["Stop"]],      # no command name: the type, never empty
                         [("http", 600), ("prompt", 30), ("mcp_tool", 600), ("agent", 60), ("command", 600), ("hook", None)])

    def test_sources(self):
        """[R1] the account's remote settings win; an empty remote object leaves the system file, then its `.d` folder in name order."""
        def names():
            return [x["command"] for g in HM.managed_groups(self.cd).get("Stop", []) for x in g["hooks"]]
        self._w("sys/managed-settings.json", {"hooks": {"Stop": [_grp("", _cmd("/o/base.sh"))]}})
        for fn in ("20-b", "10-a", ".hidden"):
            self._w("sys/managed-settings.d/%s.json" % fn, {"hooks": {"Stop": [_grp("", _cmd("/o/%s.sh" % fn.strip(".")))]}})
        self._w("sys/managed-settings.d/15-broken.json", "{")
        self._w("sys/managed-settings.d/notes.txt", "x")
        self.assertEqual(names(), ["base.sh", "10-a.sh", "20-b.sh"])
        self._w("claude/remote-settings.json", {})
        self.assertEqual(names(), ["base.sh", "10-a.sh", "20-b.sh"])
        self._remote({"Stop": [_grp("", _cmd("/o/remote.sh", **{"if": "Bash(git *)"}))]})
        self.assertEqual(names(), ["remote.sh"])
        self._w("claude/remote-settings.json", {"model": "x"})               # in force without hooks: the file does not apply
        self.assertEqual(names(), [])

    def test_script_at_on_windows(self):
        """Claude Code runs hooks through Git Bash there: `/usr/bin/python3` is the interpreter, not a script of that name."""
        nt = types.SimpleNamespace(name="nt", path=ntpath)
        with mock.patch.object(HM, "os", nt):
            for cmd, tok, label in (
                    (r"/usr/bin/python3 -u C:\u\block.py --token=x", r"C:\u\block.py", "block.py"),
                    (r"/usr/bin/env python3 C:\u\block.py", r"C:\u\block.py", "block.py"),
                    (r"python3 C:\u\block.py", r"C:\u\block.py", "block.py"),
                    (r"C:\Py\python.exe C:\u\block.py", r"C:\u\block.py", "block.py"),
                    ("/usr/bin/node --require x.js main.js", "", "node"),
                    ("/opt/org/bin/env a.py", "/opt/org/bin/env", "env")):
                toks, i, _n = HM.script_at(cmd)
                self.assertEqual((toks[i] if i >= 0 else "", HM._label(cmd)), (tok, label), cmd)

    @unittest.skipIf(os.name == "nt", "POSIX paths")
    def test_own_hook_interpreter_in_any_folder(self):
        """A person's hook run by a venv / nvm / pyenv interpreter is named after its script; a managed one keeps the strict name."""
        for cmd, own, strict in (
                ("/p/.venv/bin/python /a/x.py k", "x.py", "python"), ("/p/v/bin/python3.12 -u -B $CLAUDE_PROJECT_DIR/x.py", "x.py", "python3.12"),
                ("/h/.nvm/versions/node/v22/bin/node '/a b/c.js'", "c.js", "node"), ("/h/.local/bin/uv run /a/x.py", "x.py", "uv"),
                ("A=1 env /p/v/bin/python x.py", "x.py", "python"),
                # not certain: the first token stays the script, and no argument is shown
                ("/p/v/bin/python -W /s/t.py", "python", "python"), ("/p/v/bin/python /s/token", "python", "python"), ("/p/v/bin/python -m t.py", "python", "python"),
                ("/p/v/bin/node https://h/x.js", "node", "node"), ("/p/v/bin/python K=/s/t.py", "python", "python"), ("/p/v/bin/python", "python", "python"),
                ("/opt/org/bin/env a.py", "env", "env"), ("/opt/org/run a.py", "run", "run"), ("/p/v/bin/node --require a.js b.js", "node", "node")):
            self.assertEqual((HM._label(cmd, own=True), HM._label(cmd)), (own, strict), cmd)

    def test_quoted_path_with_shell_characters(self):
        for cmd, want in (('"/a (b)/c.sh" k', "c.sh"), ("node '/a (b); c/c.js'", "c.js"), ('"/a & b/python3" x', "python3"),
                          ('"$(cat /s)/x.sh"', ""), ('"`cat /s`/x.sh"', ""), ("node /a(b)/c.js", "node")):
            self.assertEqual(HM._label(cmd), want, cmd)
        # An escaped quote opens nothing in a POSIX shell; on Windows the command is not split at all, so no name goes out.
        for fake, want in ((types.SimpleNamespace(name="posix", path=posixpath), "python3"), (types.SimpleNamespace(name="nt", path=ntpath), "")):
            with mock.patch.object(HM, "os", fake):
                self.assertEqual(HM._label('python3 \\"/a(s)\\"/x.sh'), want, fake.name)
        with mock.patch.object(HM, "os", types.SimpleNamespace(name="nt", path=ntpath)):
            toks, i, _n = HM.script_at(r'"C:\Program Files (x86)\nodejs\node.exe" "C:\h (1)\a.js"')
            self.assertEqual((toks[i], i), (r"C:\h (1)\a.js", 1))

    @unittest.skipIf(os.name == "nt", "POSIX quoting")
    def test_label_table(self):
        """[R2] the label is the script's basename or an interpreter, never part of an argument."""
        for cmd, want in (
                # the first command is the script, whatever it is called
                ("/opt/x/guard.sh --key k", "guard.sh"), ("guard k", "guard"), ("A=/s/t B='c d' /o/x.sh", "x.sh"), ('"/opt/My Tools/guard.sh" x', "guard.sh"),
                ("$CLAUDE_PROJECT_DIR/h/x.sh", "x.sh"), ('"${HOME}"/h/x.sh', "x.sh"), ("K=$HOME/s /o/x.sh", "x.sh"), ("/opt/org/hooks/run sk-demo-abc123", "run"),
                ("run sk-demo", "run"), ("/opt/org/bin/env demo-token", "env"), ("/opt/org/bin/python3 /s/t.py", "python3"),
                # inline shell code has no script: its first word is not one
                ('case "$X" in a) /o/x.sh;; esac', ""), ("if [ -f /s/t ]; then /o/x.sh; fi", ""), ("[ -f /s/t ] && /o/x.sh", ""), ("cd /s/t && ./x.sh", ""),
                (". /s/t.sh", ""), ("echo sk-demo", ""), ("/o/test k", "test"), ("env case", "env"),
                # after an interpreter: a path or a script extension only
                ("python3 -u -B /opt/x/guard.py a", "guard.py"), ("python3 /opt/org/run /etc/org/x.key", "run"), ("bash /o/env /s/t.sh", "env"),
                ("/usr/bin/env python3 /a/x.py", "x.py"), ("env A=1 B=/s/t node /o/x.mjs", "x.mjs"), ("env A=b /opt/org/g.sh", "g.sh"), ("env guard.sh s", "guard.sh"),
                ("uv run /o/x.py", "x.py"), ("uv run guard.py", "guard.py"), ("uv run run s.py", "uv"), ("uv run python x.py", "uv"), ("bash x.sh s", "x.sh"),
                ("npx demo-pkg", "npx"), ("npx tool /s", "npx"), ("bash secretword", "bash"), ("python3 A=/s/t.py", "python3"), ("node '/o/a b'", "node"),
                ("deno run https://sk-key@host", "deno"), ("deno run https://h/x.ts?k=s", "deno"), ("bash", "bash"), ("python3 # /s/t.py", "python3"),
                # flags
                ("python3 -c 'open(\"/s/t\")'", "python3"), ('sh -c "cat /s/t"', "sh"), ("bash -lc /s/t", "bash"), ("node --require /s/t /o/x.js", "node"),
                ("node --opt v x.js", "node"), ("perl -E exit", "perl"), ("env -u TOKEN x", "env"), ("bash -s secret", "bash"),
                ("uv run --with x guard.py", "uv"), ("uv run --with s x.py", "uv"), ("ruby -I /s/t x.rb", "ruby"), ("--token s", ""),
                # shell text the split does not follow
                ("HOOK_KEY=${HOOK_KEY:-alpha bravo charlie} /opt/org/guard.sh", ""), ("python3 ${D:-/opt/orgdir tools}/x.py", "python3"), ("${D#/s /t}/x.sh", ""),
                ("env K=${K:-a b c} /o/g.sh", "env"), ("A=$(cat /s/t | head) x", ""), ("A=`cat /s /t` x", ""), ("A=(s t) x", ""), ("A=$'a\\' s \\'b' /o/g.sh", ""),
                ("A=a\rsecret /o/g.sh", "g.sh"), ("2>/s/t x.sh", ""), ("bash <(curl https://h/s)", "bash"), ("(cd /s/t)", ""), ("a.sh;b", ""), ("a=b", ""), ("'x", ""),
                (". /s/t", ""), ("$CMD s", ""), ("", ""), ("'a b'", ""), ("/o/" + "n" * 99, "")):
            self.assertEqual(HM._label(cmd), want, cmd)

    def test_no_leak(self):
        """[R2] no command, path, argument, env, url or prompt leaves in any response, and no ref opens the script."""
        script = os.path.join(self.cd, LEAK, "org.py")                       # under a readable root: only the missing ref keeps it closed
        self._w("claude/%s/org.py" % LEAK, "print(1)")
        self._remote({"PreToolUse": [_grp("Bash", ORG, _cmd("python3 %s %s" % (script, LEAK), env={"K": LEAK}, statusMessage=LEAK),
                                          _cmd('sh -c "cat /%s/%s"' % (LEAK, LEAK)), _cmd("node --require /x/%s y.js" % LEAK),
                                          _cmd("/opt/org/hooks/run %s-key" % LEAK), _cmd("K=${K:-a %s b} /o/g.sh" % LEAK))],
                      "Stop": [_grp("", {"type": "http", "url": LEAK, "headers": {"A": LEAK}}, {"type": "prompt", "prompt": LEAK},
                                    {"type": LEAK, "command": LEAK}, {"type": [LEAK]})]})
        out = self._all()
        tools = [r for r in out[1] if r["scope"] == "managed"]
        self.assertEqual(len(tools), 2)
        out += [TX.tool_file_all(r["id"]) for r in tools]
        self.assertEqual([(c, b["sha"], b["mtime"]) for c, b in out[3:]], [(200, "", 0)] * 2)
        self.assertIn("command: org-guard.py\ncommand: org.py\ncommand: sh\ncommand: node\ncommand: run\ncommand: command", out[-2][1]["text"] + out[-1][1]["text"])
        self.assertNotIn(LEAK, json.dumps(out))
        mg = [h for e in out[0]["events"] for h in e["hooks"] if h["scope"] == "managed"]
        self.assertEqual([h["cmd"] for h in mg[:6]], ["org-guard.py", "org.py", "sh", "node", "run", "command"])
        self.assertEqual((len(mg), set(h["open"] for h in mg), set(h["rm"] for h in mg)), (10, {""}, {""}))
        for ev, n in (("PreToolUse", 10), ("Stop", 6)):
            for i in range(n):
                self.assertEqual(H.harness_file(self.proj, "h:%s:%d" % (ev, i))[0], 404)

    def test_tools_and_session(self):
        """[R3] Tools and Session tools name the same hook «managed», read-only and on; the event keeps the user's scope."""
        self.user["PreToolUse"] += [_grp("T%d" % i, _cmd("x")) for i in range(12)]
        self._w("claude/settings.json", {"hooks": self.user})
        self._remote({"PreToolUse": [_grp("Bash", ORG)], "ConfigChange": [_grp("", ORG)]})
        r = next(x for x in TV.scan_items(30) if x["scope"] == "managed" and x["name"] == "PreToolUse Bash")
        self.assertEqual((r["ro"], r["on"], r["path"], r["sha"], r["flags"], r["plug"]), (True, True, "", "", [], ""))
        self.assertEqual([r[k] for k in ("bytes", "tok", "load", "loadB", "loadPart", "uses")], [None] * 6)     # unknown, not 0
        ev = {x["name"]: x for x in self._kinds()["hook"]["items"]}
        self.assertEqual((ev["PreToolUse"]["scope"], ev["ConfigChange"]["scope"]), ("user", "managed"))
        self.assertEqual(ev["PreToolUse"]["files"][-1], {"scope": "managed", "path": "", "matcher": "Bash"})   # past the 10-entry cap
        self.assertEqual(len(ev["PreToolUse"]["files"]), MC.MC_FILE_MAX + 1)

    def test_absent_or_broken(self):
        """[R4] a missing, broken or wrong-shaped file gives exactly the output of no managed settings."""
        self.assertFalse(os.path.exists(SYS_DEFAULT))                        # tests/_load.py keeps the live system folder out
        self.assertTrue(SYS_DEFAULT.startswith(os.path.realpath(tempfile.gettempdir())) or SYS_DEFAULT.startswith(tempfile.gettempdir()))
        want = json.dumps(self._all())
        bad = ["", "{", "[]", "null", '"x"', "[" * 200000, b"\xff\xfe".decode("latin-1") + "{", {"hooks": []}, {"hooks": None}, {"hooks": {}}, {"hooks": {"Stop": {}}},
               {"hooks": {"Stop": ["x", None, {}, {"hooks": "x"}, {"hooks": []}, {"hooks": ["x", None]}, {"hooks": [{}]}]}},
               {"hooks": {"Stop": [{"hooks": [{"type": "command", "command": 5}, _cmd(" ")]}]}}, {"hooks": {"a b": [_grp("", _cmd("x.sh"))]}},
               json.dumps({"hooks": {"Stop": [_grp("", _cmd("x.sh"))]}}) + " " * HM.HM_DOC_MAX]
        for rel in ("claude/remote-settings.json", "sys/managed-settings.json", "sys/managed-settings.d/a.json"):
            for doc in bad:
                self._w(rel, doc)
                self.assertEqual(json.dumps(self._all()), want, (rel, str(doc)[:60]))
            os.remove(os.path.join(self.tmp, rel))
            os.mkdir(os.path.join(self.tmp, rel))
            self.assertEqual(json.dumps(self._all()), want, rel + " as a folder")
            os.rmdir(os.path.join(self.tmp, rel))

    def test_broken_remote_hides_the_file_source(self):
        """[R4] which source applies is unknown then, so the system file is not shown as if it did."""
        self._w("sys/managed-settings.json", {"hooks": {"Stop": [_grp("", _cmd("/o/x.sh"))]}})
        self._w("claude/remote-settings.json", "{")
        self.assertEqual(HM.managed_groups(self.cd), {})

    def test_wrong_typed_fields(self):
        """[R4] one bad field is dropped, the hook stays; the reply stays valid JSON."""
        self._w("claude/remote-settings.json", '{"hooks": {"Stop": [{"matcher": 5, "hooks": [{"command": "/o/a.sh", "timeout": NaN},'
                                               ' {"command": "/o/b.sh", "timeout": true}, {"command": "/o/c.sh", "timeout": "9"}]}]}}')
        self.assertEqual(HM.managed_groups(self.cd), {"Stop": [{"matcher": "", "hooks": [
            {"type": "command", "command": n} for n in ("a.sh", "b.sh", "c.sh")]}]})
        json.dumps(self._all(), allow_nan=False)

    def _fire(self, ev, sub, n, ms):
        for _ in range(n):
            OH._oh_add(time.mktime(time.strptime(DAY + " 12", "%Y-%m-%d %H")), ev, ms, 0, ev + ":" + sub, blk=False, out=True)

    def _mine(self):
        """What the person sees of their own hooks: rows with verdicts, and list rows."""
        ev = self._rows()
        body = HV.verdict({"events": [{"ev": e, "hooks": hs} for e, hs in ev.items()]}, 30)
        return ({e: [h for h in hs if h["scope"] != "managed"] for e, hs in ev.items()},
                [r for r in TV.scan_items(30) if r["scope"] != "managed"], (body["verdict"], body["common"]))

    def test_user_rows_unchanged(self):
        """[R5] runs, average, k, `over`, flags, Load share and verdict of the user's hooks do not move."""
        self._fire("PreToolUse", "Bash", 9, 40)
        self._fire("PostToolUse", "Bash", 2, 10)                             # only a managed PostToolUse hook fits Bash
        self._fire("PostToolUse", "Write", 4, 20)
        rows, tools, vd = self._mine()
        a = rows["PreToolUse"][0]
        self.assertEqual((a["n"], a["cost"]["avg"], a["cost"]["k"], a["over"]), (9, 40, 2, False))
        self.assertIsNotNone(next(r for r in tools if r["name"] == "PreToolUse Bash")["loadPart"])
        self._remote({"PreToolUse": [_grp("Bash", ORG, ORG)], "PostToolUse": [_grp("Bash", ORG)]})
        self.assertEqual(self._mine(), (rows, tools, vd))
        self._remote({"PreToolUse": [_grp("Bash", ORG)], "PostToolUse": [_grp("Write", ORG)]})
        rows2 = self._mine()[0]
        self.assertEqual(rows2["PreToolUse"], rows["PreToolUse"])
        self.assertEqual([r["PostToolUse"][0]["cost"]["k"] for r in (rows, rows2)], [1, 2])   # it runs in the same firing there

    def test_no_verdict(self):
        """[R5] a managed twin of a user hook, with no timeout, flags neither and counts in no total."""
        twin = _cmd("python3 /u/guard.py", timeout=5)
        a = self._all()[0]
        self._remote({"PreToolUse": [_grp("Bash", twin, _cmd("/o/slow.sh"))]})
        b = self._all()[0]
        self.assertEqual((b["verdict"], b["common"]), (a["verdict"], a["common"]))
        hs = next(e for e in b["events"] if e["ev"] == "PreToolUse")["hooks"]
        self.assertEqual([(h["scope"], "vd" in h and h["vd"]["why"] == "dup") for h in hs], [("user", False)] * 2 + [("managed", False)] * 2)
        self.assertFalse(any("vd" in h for h in hs if h["scope"] == "managed"))

    def test_group_cap(self):
        """[R4] a huge file lists at most HM_GROUPS_MAX groups per event."""
        self._remote({"Stop": [_grp("", _cmd("/o/x.sh"))] * (HM.HM_GROUPS_MAX + 5)})
        self.assertEqual(len(HM.managed_groups(self.cd)["Stop"]), HM.HM_GROUPS_MAX)

    def test_demo_rows(self):
        """[R1, R2, R3] the demo screens carry the same managed fields as the real rows."""
        self._remote({"PreToolUse": [_grp("Bash", _cmd("/o/org-guard.sh", timeout=10))]})
        real = self._rows()["PreToolUse"][-1]
        demo = next(h for e in DT._demo_harness(1e9, "/api/harness")[1]["events"] for h in e["hooks"] if h["scope"] == "managed")
        self.assertEqual({k: demo[k] for k in demo}, {k: real[k] for k in demo})
        tools = DT._demo_tools(1e9, "/api/tools", "")[1]["items"]
        rt = next(r for r in TV.scan_items(30) if r["scope"] == "managed")
        dm = next(r for r in tools if r["scope"] == "managed")
        self.assertEqual({k: v for k, v in dm.items() if k != "id"}, {k: v for k, v in rt.items() if k != "id"})
        for a, b in ((DT._demo_tools(1e9, "/api/tools/file", dm["id"]), TV.tool_file(rt["id"])),):
            self.assertEqual((a[0], a[1]["text"], a[1]["sha"], a[1]["mtime"]), (b[0], b[1]["text"], b[1]["sha"], b[1]["mtime"]))
        node = next(x for x in DT._demo_kinds(1000000, 0)["hook"]["items"] if x["name"] == "PreToolUse")
        self.assertEqual((node["scope"], node["files"][-1]), ("user", self._kinds()["hook"]["items"][-1]["files"][-1]))


if __name__ == "__main__":
    unittest.main()
