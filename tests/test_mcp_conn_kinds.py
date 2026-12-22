"""Connections `kinds` block (chouette/mcp_conn.py `_cc_kinds`): skills (+ slash commands), agents and hook events per session.
Every root is a temp dir and every reader is patched on its owner module (never the live ~/.claude)."""
import json
import os
import shutil
import tempfile
import unittest
from unittest import mock

from tests._load import load, chouette
from tests.test_mcp_conn import CXS, NOW, S1, S2, SECRET, _iso, _w

load()
MC = chouette("mcp_conn")
TI = chouette("toolidx")
TV = chouette("toolinv")
CX = chouette("ctxsrc")
PC = chouette("plat_codex")
PP = chouette("plat_pi")
PG = chouette("plat_gemini")
TX = chouette("toolinv_ext")


def _call(tid, name, inp, ts):
    return {"type": "assistant", "timestamp": _iso(ts),
            "message": {"content": [{"type": "tool_use", "id": tid, "name": name, "input": dict(inp, prompt=SECRET)}]}}


def _slash(uid, name, ts):
    return {"type": "user", "uuid": uid, "timestamp": _iso(ts),
            "message": {"content": "<command-name>/%s</command-name><command-args>%s</command-args>" % (name, SECRET)}}


def _hook(uid, hn, ts, typ="hook_success"):
    return {"type": "attachment", "uuid": uid, "timestamp": _iso(ts),
            "attachment": {"type": typ, "hookName": hn, "command": SECRET, "stdout": SECRET, "content": SECRET}}


def _md(p, name=None):
    _w(p, "---\nname: %s\ndescription: d\n---\n%s\n" % (name, SECRET) if name else "# x\n" + SECRET)


class McpConnKindsTest(unittest.TestCase):
    def setUp(self):
        t = self.tmp = tempfile.mkdtemp(prefix="chouette-mck-")
        self.cwd, self.other = os.path.join(t, "repo"), os.path.join(t, "other")
        cd = self.cd = os.path.join(t, "claude")
        live, dead = (os.path.join(cd, "plugins", "cache", "mk", p, "1.0.0") for p in ("browser", "dead"))
        cmd_hooks = [{"type": "command", "command": SECRET}]
        _w(os.path.join(cd, "settings.json"), {
            "enabledPlugins": {"browser@mk": True, "dead@mk": False}, "skillOverrides": {"offsk": "off"},
            "hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": cmd_hooks}, {"matcher": "Edit|Write", "hooks": cmd_hooks}],
                      "Stop": [{"hooks": cmd_hooks}]}})
        _w(os.path.join(cd, "plugins", "installed_plugins.json"),
           {"plugins": {"browser@mk": [{"installPath": live}], "dead@mk": [{"installPath": dead}]}})
        for d, n in ((cd, "alpha"), (cd, "offsk"), (os.path.join(self.cwd, ".claude"), "projsk"),
                     (os.path.join(self.other, ".claude"), "elsewhere"), (live, "snap"), (dead, "ghost")):
            _md(os.path.join(d, "skills", n, "SKILL.md"))
        _md(os.path.join(cd, "commands", "ship.md"))
        _md(os.path.join(cd, "commands", "alpha.md"))                      # same name as a skill: one node
        _md(os.path.join(cd, "agents", "reviewer.md"), "reviewer")
        _md(os.path.join(cd, "chouette-off", "agents", "parked.md"), "parked")
        _md(os.path.join(self.cwd, ".claude", "agents", "builder.md"), "builder")
        _md(os.path.join(self.other, ".claude", "agents", "far.md"), "far")
        _md(os.path.join(dead, "agents", "deadagent.md"), "deadagent")
        _w(os.path.join(self.cwd, ".claude", "settings.json"), {"hooks": {"PostToolUse": [{"matcher": "Write", "hooks": cmd_hooks}]}})
        _w(os.path.join(live, "hooks", "hooks.json"), {"hooks": {"SessionStart": [{"hooks": cmd_hooks}]}})
        _w(os.path.join(dead, "hooks", "hooks.json"), {"hooks": {"Notification": [{"hooks": cmd_hooks}]}})
        _w(os.path.join(t, "cj.json"), {"projects": {self.cwd: {}, self.other: {}}})
        self.rows = [{"sid": S1, "plat": "cc", "cwd": self.cwd}, {"sid": S2, "plat": "cc", "cwd": self.cwd},
                     {"sid": CXS, "plat": "cx", "cwd": self.cwd}, {"sid": "pi-1", "plat": "pi", "cwd": self.cwd},
                     {"sid": "gm-1", "plat": "gm", "cwd": self.cwd}, {"sid": "cu-1", "plat": "cu", "cwd": self.cwd}]
        self.saved = [(CX, "CLAUDE_DIR", CX.CLAUDE_DIR), (CX, "CLAUDE_JSON", CX.CLAUDE_JSON), (TV, "_allowed_cwds", TV._allowed_cwds),
                      (TI, "CLAUDE_PROJECTS", TI.CLAUDE_PROJECTS), (TI, "TI_BG", TI.TI_BG), (PC, "root", PC.root), (PP, "root", PP.root),
                      (PG, "root", PG.root), (TX, "_gemini", TX._gemini),
                      (MC, "sessions_rows", MC.sessions_rows), (MC, "_now", MC._now), (MC, "_git_root", MC._git_root),
                      (MC, "MC_KIND_MAX", MC.MC_KIND_MAX)]
        CX.CLAUDE_DIR, CX.CLAUDE_JSON = cd, os.path.join(t, "cj.json")
        TV._allowed_cwds = lambda **k: []
        TI.CLAUDE_PROJECTS, TI.TI_BG = os.path.join(t, "projects"), False
        PC.root, PP.root = (lambda: os.path.join(t, "codex")), (lambda: os.path.join(t, "pi"))
        PG.root = lambda: os.path.join(t, "gemini")
        MC.sessions_rows, MC._now, MC._git_root = (lambda: self.rows), (lambda: NOW), (lambda d: "")
        TI.reset()
        MC._MC_CACHE["body"].clear()

    def tearDown(self):
        for mod, k, v in self.saved:
            setattr(mod, k, v)
        TI.reset()
        MC._MC_CACHE["body"].clear()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _tx(self, sid, recs, sub=False):
        d = os.path.join(TI.CLAUDE_PROJECTS, "-repo")
        _w(os.path.join(d, sid, "subagents", "agent-a.jsonl") if sub else os.path.join(d, sid + ".jsonl"), recs)

    def _s1(self):
        d = NOW - 3600
        self._tx(S1, [_call("s1", "Skill", {"skill": "alpha"}, d), _slash("c1", "alpha", d + 1), _slash("c2", "ship", d + 2),
                      _slash("c3", "clear", d + 3), _call("s2", "Skill", {"skill": "browser:snap"}, d + 4),
                      _call("s3", "Skill", {"skill": "frontend-x"}, d + 5), _call("a1", "Agent", {"subagent_type": "reviewer"}, d + 6),
                      _call("a3", "Task", {"subagent_type": "Explore"}, d + 7),
                      _hook("h1", "PreToolUse:Bash", d + 8), _hook("h1", "PreToolUse:Bash", d + 8, "hook_additional_context"),
                      _hook("h2", "PreToolUse:Edit", d + 9), _hook("h5", "PreToolUse:Bash", d + 12), _hook("h3", "Stop", d + 10),
                      _hook("h4", "SubagentStop", d + 11)])
        self._tx(S1, [_call("a1", "Agent", {"subagent_type": "reviewer"}, d + 6), _call("a2", "Agent", {"subagent_type": "reviewer"}, d + 20)],
                 sub=True)
        self._tx(S2, [_call("t1", "Skill", {"skill": "alpha"}, d + 30)])
        return d

    @staticmethod
    def _by(body, kind):
        return dict((r["name"], r) for r in body["kinds"][kind]["items"])

    def test_R2_skill_nodes_loadable_only_counts_per_session(self):
        d = self._s1()
        b = MC.conn(S1)
        sk = self._by(b, "skill")
        self.assertEqual(sorted(sk), ["alpha", "browser:snap", "frontend-x", "projsk", "ship"])   # offsk / elsewhere / ghost / clear out
        self.assertEqual((sk["alpha"]["kind"], sk["alpha"]["scope"], sk["alpha"]["n"], sk["alpha"]["last"]), ("skill", "user", 2, int(d + 1)))
        self.assertEqual((sk["ship"]["kind"], sk["ship"]["n"]), ("cmd", 1))
        self.assertEqual((sk["browser:snap"]["scope"], sk["browser:snap"]["plug"], sk["browser:snap"]["n"]), ("plugin", "browser", 1))
        self.assertEqual((sk["frontend-x"]["scope"], sk["frontend-x"]["path"]), ("seen", ""))
        self.assertEqual((sk["projsk"]["scope"], sk["projsk"]["n"], sk["projsk"]["last"]), ("project", 0, 0))
        self.assertEqual([r["name"] for r in b["kinds"]["skill"]["items"]], ["projsk", "alpha", "ship", "browser:snap", "frontend-x"])
        self.assertEqual(self._by(MC.conn(S2), "skill")["alpha"]["n"], 1)
        self.assertEqual(set(b["kinds"]["skill"]), {"supported", "items", "more"})
        self.assertEqual(set(sk["alpha"]), {"name", "kind", "scope", "plug", "path", "n", "last"})

    def test_R2_agent_nodes_subagent_dup_once_seen_builtin(self):
        self._s1()
        ag = self._by(MC.conn(S1), "agent")
        self.assertEqual(sorted(ag), ["Explore", "builder", "reviewer"])        # parked / far / deadagent out
        self.assertEqual((ag["reviewer"]["scope"], ag["reviewer"]["n"]), ("user", 2))   # a1 in parent + subagent file = once
        self.assertEqual((ag["builder"]["scope"], ag["builder"]["n"]), ("project", 0))
        self.assertEqual((ag["Explore"]["scope"], ag["Explore"]["path"], ag["Explore"]["n"]), ("seen", "", 1))
        self.assertEqual(set(ag["reviewer"]), {"name", "scope", "plug", "path", "n", "last"})

    def _agent(self, aid, ty, ended=False, mt=NOW - 30):
        """Subagent log `agent-<aid>` + meta sidecar; the last record is an open (no stop_reason) or end_turn assistant turn."""
        sd = os.path.join(TI.CLAUDE_PROJECTS, "-repo", S1, "subagents")
        msg = {"stop_reason": "end_turn" if ended else None, "content": [{"type": "text", "text": SECRET}]}
        _w(os.path.join(sd, "agent-%s.jsonl" % aid), [{"type": "assistant", "timestamp": _iso(mt), "message": msg}])
        _w(os.path.join(sd, "agent-%s.meta.json" % aid), {"agentType": ty, "toolUseId": "tu-" + aid, "description": SECRET})
        os.utime(os.path.join(sd, "agent-%s.jsonl" % aid), (mt, mt))

    def _run_body(self, sub, boot=0.0):
        """conn(S1) with the session row's `sub` aids (the session list's running judgment) and a stubbed boot time."""
        self.rows[0]["sub"] = [{"lab": "x", "min": 1, "aid": a} for a in sub]
        with mock.patch.object(MC.agents, "boot_time", lambda: boot):
            MC._MC_CACHE["body"].clear()
            return MC.conn(S1)

    def test_R1_running_sub_aid_with_open_turn_is_run_1(self):
        self._s1()
        self._agent("r1", "reviewer")
        b = self._run_body(["r1"])
        ag = self._by(b, "agent")
        self.assertEqual((ag["reviewer"]["run"], ag["reviewer"]["last"]), (1, int(NOW - 3600 + 20)))   # last stays the dispatch
        self.assertFalse(any("act" in r for r in ag.values()))          # the old time-window field is gone
        self.assertNotIn("run", ag["builder"])
        self.assertNotIn("run", ag["Explore"])
        self.assertNotIn(SECRET, json.dumps(b))

    def test_R1_two_running_aids_of_one_type_count_2(self):
        self._s1()
        self._agent("r1", "reviewer")
        self._agent("r2", "reviewer", mt=NOW - 3000)    # old log write, still running: no time window
        self.assertEqual(self._by(self._run_body(["r1", "r2", "r2"]), "agent")["reviewer"]["run"], 2)

    def test_R1_ended_turn_log_has_no_run(self):
        self._s1()
        self._agent("r1", "reviewer", ended=True, mt=NOW - 60)   # still in `sub` (retire waits SUB_DONE_QUIET_S)
        self.assertNotIn("run", self._by(self._run_body(["r1"]), "agent")["reviewer"])

    def test_R1_fresh_log_not_in_sub_has_no_run(self):
        self._s1()
        self._agent("r1", "reviewer", mt=NOW - 1)
        self.assertNotIn("run", self._by(self._run_body([]), "agent")["reviewer"])
        self.assertNotIn("run", self._by(self._run_body(["other"]), "agent")["reviewer"])

    def test_R1_log_before_boot_has_no_run(self):
        self._s1()
        self._agent("r1", "reviewer", mt=NOW - 60)
        self.assertNotIn("run", self._by(self._run_body(["r1"], boot=NOW - 10), "agent")["reviewer"])
        self.assertEqual(self._by(self._run_body(["r1"], boot=NOW - 600), "agent")["reviewer"]["run"], 1)

    def test_R4_no_run_without_counts(self):
        # cx/pi/gm kinds have n unknown (counts false): never a running count, whatever the row's `sub` holds.
        self._s1()
        self._agent("r1", "reviewer")
        for r in self.rows[2:5]:
            r["sub"] = [{"lab": "x", "min": 1, "aid": "r1"}]
            b = MC.conn(r["sid"])
            self.assertFalse(any("run" in it for k in MC.MC_KINDS for it in b["kinds"][k].get("items") or []), r["plat"])

    def test_R3_hooks_per_event_no_command_text(self):
        d = self._s1()
        b = MC.conn(S1)
        hk = self._by(b, "hook")
        self.assertEqual(sorted(hk), ["PostToolUse", "PreToolUse", "SessionStart", "Stop", "SubagentStop"])   # Notification = disabled plugin
        pre = hk["PreToolUse"]
        self.assertEqual((pre["n"], pre["last"], pre["scope"]), (3, int(d + 12), "user"))   # additional_context of h1 not added
        self.assertEqual([(s["name"], s["n"]) for s in pre["subs"]], [("PreToolUse:Bash", 2), ("PreToolUse:Edit", 1)])
        self.assertEqual([f["matcher"] for f in pre["files"]], ["Bash", "Edit|Write"])
        self.assertEqual((hk["PostToolUse"]["scope"], hk["PostToolUse"]["files"][0]["matcher"]), ("project", "Write"))
        self.assertEqual([(hk[e]["n"], hk[e]["last"]) for e in ("PostToolUse", "SessionStart")], [(None, None)] * 2)   # C7: no record = unknown, not 0
        self.assertEqual((hk["SessionStart"]["scope"], hk["SessionStart"]["plug"]), ("plugin", "browser"))
        self.assertEqual((hk["SubagentStop"]["scope"], hk["SubagentStop"]["files"], hk["SubagentStop"]["n"]), ("seen", [], 1))
        self.assertEqual(set(pre), {"name", "scope", "plug", "path", "files", "subs", "n", "last"})
        self.assertNotIn(SECRET, json.dumps(b))
        self.assertNotIn(SECRET, json.dumps(TI._TI_SESS, default=str))
        ev = TI.session_mcp(S1, NOW - 86400, NOW)
        self.assertTrue(all(k.startswith("mcp:") for k in ev["uses"]))
        self.assertFalse(any(k.startswith(("mcp:", "hookc:", "hookctx:", "tool:")) for k in ev["kinds"]))
        self.assertEqual(ev["kinds"]["hook:PreToolUse:Bash"]["n"], 2)

    def test_R4_path_is_tools_form(self):
        self._s1()
        # Patch expanduser, not HOME: Windows Python resolves «~» from USERPROFILE and ignores HOME.
        real = os.path.expanduser
        with mock.patch("os.path.expanduser", lambda p: self.tmp + p[1:] if p.startswith("~") else real(p)):
            b = MC.conn(S1)
        tl = lambda *parts: os.path.join("~", *parts)   # «~» + os.sep form, as toolinv._abbrev builds it
        self.assertEqual(self._by(b, "skill")["alpha"]["path"], tl("claude", "skills", "alpha", "SKILL.md"))
        self.assertEqual(self._by(b, "agent")["builder"]["path"], tl("repo", ".claude", "agents", "builder.md"))
        self.assertEqual(self._by(b, "hook")["Stop"]["path"], tl("claude", "settings.json"))

    def test_cap_keeps_used_reports_more(self):
        self._s1()
        MC.MC_KIND_MAX = 3
        kd = MC.conn(S1)["kinds"]["skill"]
        self.assertEqual(([r["name"] for r in kd["items"]], kd["more"]), (["alpha", "ship", "browser:snap"], 2))   # 0-call projsk, ...
        ag = MC._kind_cap([{"name": n, "scope": "user", "plug": "", "n": 0} for n in ("d", "B", "a", "c")])
        self.assertEqual(([r["name"] for r in ag["items"]], ag["more"]), (["a", "B", "c"], 1))

    def test_nongoal_other_clis_not_read(self):
        self._s1()
        self.assertEqual(MC.conn("cu-1")["kinds"], dict((k, {"supported": False, "items": [], "more": 0}) for k in ("skill", "agent", "hook")))
        for sid in (CXS, "pi-1", "gm-1"):   # empty CLI homes: read and listed as empty, not unknown
            self.assertTrue(all(b["supported"] and b["counts"] is False for b in MC.conn(sid)["kinds"].values()), sid)

    def _pi_home(self):
        pr, pp = os.path.join(self.tmp, "pi"), os.path.join(self.cwd, ".pi")
        _md(os.path.join(pr, "agents", "scout.md"), "scout")
        _md(os.path.join(pr, "agents", "dup.md"), "dup")
        _md(os.path.join(pp, "agents", "dup.md"), "dup")                     # project wins over the user agent of that name
        _md(os.path.join(pr, "prompts", "pa.md"))
        _md(os.path.join(pr, "prompts", "pb.md"))
        _md(os.path.join(pr, "skills", "sk1", "SKILL.md"))
        _w(os.path.join(pr, "extensions", "a.ts"), "export default () => '%s'\n" % SECRET)
        _w(os.path.join(pr, "extensions", "folder", "index.ts"), "// %s\n" % SECRET)
        _w(os.path.join(pr, "extensions", "notes.txt"), SECRET)
        _w(os.path.join(pr, "mcp.json"), {"mcpServers": {"docs": {"command": SECRET}}})

    def _cx_home(self):
        cr = os.path.join(self.tmp, "codex")
        _md(os.path.join(cr, "skills", "x", "SKILL.md"))
        _md(os.path.join(cr, "skills", ".system", "y", "SKILL.md"))
        _md(os.path.join(cr, "prompts", "p.md"))
        cmd = [{"type": "command", "command": SECRET}]
        _w(os.path.join(cr, "hooks.json"), {"hooks": {"Stop": [{"hooks": cmd}, {"matcher": "m2", "hooks": cmd}]}})
        _md(os.path.join(self.cwd, ".codex", "skills", "z", "SKILL.md"))

    def test_r1_pi_kinds(self):
        self._pi_home()
        kd = MC.conn("pi-1")["kinds"]
        ag, sk, hk = self._by({"kinds": kd}, "agent"), self._by({"kinds": kd}, "skill"), self._by({"kinds": kd}, "hook")
        self.assertEqual((sorted(ag), ag["dup"]["scope"], ag["scout"]["scope"]), (["dup", "scout"], "project", "user"))
        self.assertEqual(sorted((n, r["kind"]) for n, r in sk.items()), [("pa", "cmd"), ("pb", "cmd"), ("sk1", "skill")])
        self.assertEqual(sorted(hk), ["a", "folder"])                         # notes.txt is not an extension
        self.assertEqual((hk["a"]["files"][0]["matcher"], hk["a"]["subs"], len(hk["folder"]["files"])), ("", [], 1))
        self.assertTrue(hk["folder"]["path"].endswith(os.path.join("folder", "index.ts")))
        nested = os.path.join(self.cwd, "sub", "deeper")
        os.makedirs(nested)
        self.rows.append({"sid": "pi-2", "plat": "pi", "cwd": nested})
        MC._git_root = lambda d: self.cwd if d.startswith(self.cwd) else ""
        self.assertEqual(MC._ext_proj(nested, ".pi"), os.path.realpath(self.cwd))
        self.assertEqual(self._by(MC.conn("pi-2"), "agent")["dup"]["scope"], "project")   # nested cwd: git root's .pi

    def test_r2_codex_kinds(self):
        self._cx_home()
        b = MC.conn(CXS)
        sk, hk = self._by(b, "skill"), self._by(b, "hook")
        self.assertEqual(sorted((n, r["kind"], r["scope"]) for n, r in sk.items()),
                         [("p", "cmd", "user"), ("x", "skill", "user"), ("y", "skill", "user"), ("z", "skill", "project")])
        self.assertEqual(sorted(hk), ["Stop"])
        self.assertEqual([f["matcher"] for f in hk["Stop"]["files"]], ["", "m2"])   # two groups = one node, two files
        self.assertEqual(b["kinds"]["agent"]["items"], [])

    def test_r3_counts_null(self):
        self._pi_home()
        self._cx_home()
        for sid in ("pi-1", CXS):
            kd = MC.conn(sid)["kinds"]
            self.assertTrue(all(kd[k]["counts"] is False and kd[k]["supported"] for k in MC.MC_KINDS), sid)
            rows = [r for k in MC.MC_KINDS for r in kd[k]["items"]]
            self.assertTrue(rows and all(r["n"] is None and r["last"] is None for r in rows), sid)
        MC.MC_KIND_MAX = 2
        cap = MC._kind_cap([{"name": n, "scope": "user", "plug": "", "n": None} for n in ("c", "a", "b")])
        self.assertEqual(([r["name"] for r in cap["items"]], cap["more"]), (["a", "b"], 1))

    def test_r4_cc_unchanged(self):
        self._s1()
        self._pi_home()
        kd = MC.conn(S1)["kinds"]
        self.assertTrue(all("counts" not in kd[k] for k in MC.MC_KINDS))
        self.assertTrue(all(type(r["n"]) is int for k in ("skill", "agent") for r in kd[k]["items"]))
        self.assertTrue(all(type(r["n"]) is int and r["n"] > 0 or r["n"] is None for r in kd["hook"]["items"]))   # C7: a hook is never a known 0
        self.assertNotIn("scout", self._by(MC.conn(S1), "agent"))             # pi items never reach a Claude Code session

    def test_rule1_no_command_text(self):
        self._pi_home()
        self._cx_home()
        self._gm_home()     # SECRET in a hook command, an mcp env value, an httpUrl/url and oauth_creds.json
        for sid in ("pi-1", CXS, "gm-1"):
            self.assertNotIn(SECRET, json.dumps(MC.conn(sid)), sid)
        self.assertNotIn(SECRET, json.dumps(MC._MC_CACHE["body"], default=str))

    def _gm_home(self):
        gr, gp = os.path.join(self.tmp, "gemini"), os.path.join(self.cwd, ".gemini")
        cmd = [{"type": "command", "command": SECRET}]
        _w(os.path.join(gr, "settings.json"), {
            "hooks": {"BeforeTool": [{"matcher": "run_shell_command", "hooks": cmd}]},
            "mcpServers": {"docs": {"command": "npx", "env": {"K": SECRET}}, "off": {"url": SECRET}, "web": {"httpUrl": SECRET}},
            "mcp": {"excluded": ["off"]}})
        _w(os.path.join(gp, "settings.json"), {
            "hooks": {"BeforeTool": [{"matcher": "write_file", "hooks": cmd}], "AfterAgent": [{"hooks": cmd}]},
            "mcpServers": {"proj": {"command": "y"}, "docs": {"httpUrl": SECRET, "headers": {"Authorization": SECRET}}}})
        _w(os.path.join(gr, "commands", "a.toml"), 'prompt = "%s"\n' % SECRET)
        _w(os.path.join(gr, "commands", "sub", "b.toml"), 'prompt = "x"\n')
        ext = os.path.join(gr, "extensions", "cloudx")
        _w(os.path.join(ext, "gemini-extension.json"), {"name": "cloudx", "mcpServers": {"extsrv": {"command": SECRET},
                                                                                         "web": {"command": "z"}}})
        _w(os.path.join(ext, "commands", "c.toml"), 'prompt = "x"\n')
        _md(os.path.join(gr, "agents", "scout.md"), "scout")
        _md(os.path.join(gr, "agents", "dup.md"), "dup")
        _md(os.path.join(gp, "agents", "dup.md"), "dup")                     # project wins over the user agent of that name
        _md(os.path.join(gr, "skills", "sk1", "SKILL.md"))
        _w(os.path.join(gr, "oauth_creds.json"), {"access_token": SECRET})

    def test_r1_gemini_kinds(self):
        self._gm_home()
        b = MC.conn("gm-1")
        sk, ag, hk = self._by(b, "skill"), self._by(b, "agent"), self._by(b, "hook")
        self.assertEqual(sorted((n, r["kind"], r["scope"]) for n, r in sk.items()),
                         [("a", "cmd", "user"), ("cloudx:c", "cmd", "plugin"), ("sk1", "skill", "user"), ("sub:b", "cmd", "user")])
        self.assertEqual((sorted(ag), ag["dup"]["scope"], ag["scout"]["scope"]), (["dup", "scout"], "project", "user"))
        self.assertEqual(sorted(hk), ["AfterAgent", "BeforeTool"])
        self.assertEqual(sorted((f["scope"], f["matcher"]) for f in hk["BeforeTool"]["files"]),
                         [("project", "write_file"), ("user", "run_shell_command")])   # two files, one event node
        self.assertEqual(hk["AfterAgent"]["scope"], "project")
        # R1: the same items the Tools tab's Gemini rows read for this project (toolinv_ext._gemini)
        tools = [it for it in TX._gemini([os.path.realpath(self.cwd)]) if it["kind"] in TX.SESSION_KINDS]
        self.assertEqual(set(sk), set(it["name"] for it in tools if it["kind"] in ("skill", "cmd")))
        self.assertEqual(set(ag), set(it["name"] for it in tools if it["kind"] == "agent"))
        self.assertEqual(set(hk), set(it["key"][1] for it in tools if it["kind"] == "hook"))
        self.assertEqual(set((it["name"], it["scope"]) for it in tools if it["kind"] in ("skill", "cmd")),
                         set((n, r["scope"]) for n, r in sk.items()))

    def test_r2_gemini_counts_null(self):
        self._gm_home()
        b = MC.conn("gm-1")
        kd = b["kinds"]
        self.assertEqual(b["counts"], False)
        self.assertTrue(all(kd[k]["counts"] is False and kd[k]["supported"] for k in MC.MC_KINDS))
        rows = [r for k in MC.MC_KINDS for r in kd[k]["items"]]
        self.assertTrue(rows and all(r["n"] is None and r["last"] is None for r in rows))
        self.assertTrue(all(s["n"] is None and s["last"] is None for s in b["servers"]))
        self.assertNotIn(0, [r["n"] for r in rows] + [s["n"] for s in b["servers"]])

    def test_r3_gemini_mcp(self):
        self._gm_home()
        b = MC.conn("gm-1")
        by = dict((s["name"], s) for s in b["servers"])
        self.assertTrue(b["supported"])
        self.assertEqual(sorted((n, s["scope"], s["plug"], s["transport"], s["on"]) for n, s in by.items()),
                         [("docs", "project", "", "http", True), ("extsrv", "plugin", "cloudx", "stdio", True),
                          ("off", "user", "", "sse", False), ("proj", "project", "", "stdio", True),
                          ("web", "user", "", "http", True)])     # project > user > extension on a shared name
        self.assertEqual(set((s["state"], s["n"], s["last"], s["err"]) for s in b["servers"]), {("unknown", None, None, "")})
        self.assertEqual(b["totals"]["unknown"], 5)
        for e in ({"httpUrl": "h"}, {"url": "u"}, {"command": "c"}, {"url": "u", "httpUrl": "h"}, {"type": "http"}):
            # one rule with the harness map (plat_gemini._mcp_items)
            self.assertEqual(MC._gm_transport(e), PG._mcp_items({"s": e}, "user", "p")[0]["transport"], e)

        def boom(projs):
            raise OSError("unreadable")
        TX._gemini = boom
        MC._MC_CACHE["body"].clear()
        b = MC.conn("gm-1")
        self.assertEqual((b["supported"], b["servers"], b["kinds"], b["counts"]), (False, [], MC._kinds_none(), False))

    def test_r3_gemini_unparsable_config_unknown(self):
        gr = os.path.join(self.tmp, "gemini")
        self.assertTrue(MC.conn("gm-1")["supported"])                        # missing files: read, listed empty
        self._gm_home()
        ext = os.path.join(gr, "extensions", "cloudx", "gemini-extension.json")
        for p, text in ((os.path.join(gr, "settings.json"), '{"mcpServers": {"docs": {"command": "x"}'),   # half-written
                        (os.path.join(gr, "settings.json"), '// comment\n{"mcpServers": {}}\n'),          # JSONC
                        (os.path.join(self.cwd, ".gemini", "settings.json"), "[1, 2]"),
                        (ext, "{bad")):
            with open(p, encoding="utf-8") as f:
                keep = f.read()
            _w(p, text)
            MC._MC_CACHE["body"].clear()
            b = MC.conn("gm-1")
            self.assertEqual((b["supported"], b["servers"], b["kinds"]), (False, [], MC._kinds_none()), p)
            _w(p, keep)
        MC._MC_CACHE["body"].clear()
        self.assertTrue(MC.conn("gm-1")["supported"])

    def test_r3_gemini_project_excludes_every_scope(self):
        self._gm_home()
        gp = os.path.join(self.cwd, ".gemini", "settings.json")
        with open(gp, encoding="utf-8") as f:
            cfg = json.load(f)
        _w(gp, dict(cfg, mcp={"excluded": ["web", "extsrv"]}))
        by = dict((s["name"], s) for s in MC.conn("gm-1")["servers"])
        self.assertEqual([(n, by[n]["scope"], by[n]["on"]) for n in ("web", "extsrv", "docs", "proj")],
                         [("web", "user", False), ("extsrv", "plugin", False), ("docs", "project", True), ("proj", "project", True)])

    def test_r3_gemini_allowed_intersection_every_scope(self):
        self._gm_home()
        gr, gp = os.path.join(self.tmp, "gemini", "settings.json"), os.path.join(self.cwd, ".gemini", "settings.json")
        with open(gr, encoding="utf-8") as f:
            ucfg = json.load(f)
        with open(gp, encoding="utf-8") as f:
            pcfg = json.load(f)
        names = ("docs", "web", "proj", "extsrv", "off")
        for ua, pa, want in (
                (None, None, (True, True, True, True, False)),                                 # absent: all on, excluded off
                (["docs", "web", "off"], None, (True, True, False, False, False)),             # user only; excluded wins
                (None, ["proj", "extsrv"], (False, False, True, True, False)),                 # project only, every scope
                (["docs", "proj", "web", "off"], ["PROJ ", "web", "off"], (False, True, True, False, False)),   # both
                (["docs"], ["proj"], (True, True, True, True, False)),                         # empty intersection: no limit
                ("docs", None, (True, True, True, True, False))):                              # non-list = not defined
            _w(gr, dict(ucfg, mcp=dict(ucfg["mcp"], **({"allowed": ua} if ua is not None else {}))))
            _w(gp, dict(pcfg, **({"mcp": {"allowed": pa}} if pa is not None else {})))
            MC._MC_CACHE["body"].clear()
            by = dict((s["name"], s["on"]) for s in MC.conn("gm-1")["servers"])
            self.assertEqual(tuple(by[n] for n in names), want, (ua, pa))

    def test_r4_others_byte_identical(self):
        self._s1()
        self._pi_home()
        self._cx_home()
        sids = (S1, S2, CXS, "pi-1")
        before = [json.dumps(MC.conn(sid), sort_keys=True) for sid in sids]
        self._gm_home()
        MC._MC_CACHE["body"].clear()
        TI.reset()
        self.assertEqual([json.dumps(MC.conn(sid), sort_keys=True) for sid in sids], before)

    def test_failure_unknown(self):
        self._pi_home()
        tx = chouette("toolinv_ext")
        saved = tx._pi

        def boom(projs):
            raise OSError("unreadable")
        tx._pi = boom
        try:
            self.assertEqual(MC.conn("pi-1")["kinds"], MC._kinds_none())
        finally:
            tx._pi = saved
        MC._MC_CACHE["body"].clear()
        self.assertTrue(MC.conn("pi-1")["kinds"]["agent"]["supported"])

    def test_mcp_rows_unchanged_by_kinds(self):
        self._s1()
        b = MC.conn(S1)
        self.assertEqual(b["servers"], [])          # skill/agent/hook evidence never becomes an MCP row
        self.assertTrue(b["kinds"]["skill"]["supported"])


if __name__ == "__main__":
    unittest.main()
