"""«Tools» rows for pi, Codex and Gemini (chouette/toolinv_ext.py): kinds, on/off, masking, read-only, Claude rows unchanged.
Fixtures live in a temp dir; plat_*.root, ctxsrc.CLAUDE_DIR/CLAUDE_JSON and toolinv's lookups are patched (never live config)."""
import json
import os
import shutil
import tempfile
import unittest
from unittest import mock

from tests._load import load, chouette

load()
cx = chouette("ctxsrc")
tv = chouette("toolinv")
te = chouette("toolinv_ext")
ppi, pcx, pgm = chouette("plat_pi"), chouette("plat_codex"), chouette("plat_gemini")
hr, hs = chouette("hook_remove"), chouette("harness")
SECRET = "SECRET-ENV-do-not-leak"
ARGSECRET = "SECRET-ARG-do-not-leak"
TOKEN = "abcdef0123456789abcdef"  # gitleaks:allow
HOOKSECRET = "API_TOKEN=" + TOKEN

CODEX_TOML = """model = "o4"
[mcp_servers.docs]
command = "npx"
args = [
  "-y",   # a comment inside the array
  "--api-key", "%s",
]
env = { API_KEY = "%s", N = 3 }
startup_timeout_sec = 10.5
note = '''
multi
line'''

[mcp_servers."quoted.name"]
url = "https://h.example/x"
enabled = false
odd = 1979-05-27T07:32:00Z

[mcp_servers.docs.headers]
Authorization = "Bearer %s"

[profiles.x]
model = "y"
""" % (ARGSECRET, SECRET, SECRET)


class ToolInvExtTest(unittest.TestCase):
    def setUp(self):
        t = self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="chouette-tvx-"))
        self.home = os.path.join(t, "home", ".claude")
        self.cj = os.path.join(t, "home", ".claude.json")
        self.proj = os.path.join(t, "work", "repo")
        self.pi, self.cx, self.gm = (os.path.join(t, "home", d) for d in ("pi", "codex", "gemini"))
        w = self._w
        # Claude Code
        w(os.path.join(self.home, "skills", "ship", "SKILL.md"), "x")
        w(os.path.join(self.home, "settings.json"), json.dumps({
            "hooks": {"Stop": [{"hooks": [{"type": "command", "command": "cc " + HOOKSECRET}]}]}}))
        w(self.cj, json.dumps({"mcpServers": {"docs": {"command": "npx", "env": {"K": SECRET}}},
                               "projects": {self.proj: {}}}))
        # pi
        w(os.path.join(self.pi, "agents", "a.md"), "---\nname: piagent\n---\n")
        w(os.path.join(self.proj, ".pi", "agents", "pa.md"), "x")
        w(os.path.join(self.pi, "prompts", "pp.md"), "x")
        w(os.path.join(self.pi, "extensions", "one.ts"), "const k = '%s';\n" % HOOKSECRET)
        w(os.path.join(self.pi, "extensions", "two", "index.ts"), "x")
        w(os.path.join(self.pi, "extensions", "notes.md"), "x")
        w(os.path.join(self.pi, "mcp.json"), json.dumps({"mcpServers": {"srv": {"command": "c", "env": {"K": SECRET}}}}))
        w(os.path.join(self.pi, "skills", "psk", "SKILL.md"), "x")
        # Codex
        w(os.path.join(self.cx, "skills", "csk", "SKILL.md"), "x")
        w(os.path.join(self.cx, "skills", ".system", "sys", "SKILL.md"), "x")
        w(os.path.join(self.cx, "prompts", "cp.md"), "x")
        self.cx_hooks = os.path.join(self.cx, "hooks.json")
        w(self.cx_hooks, json.dumps({"hooks": {"Stop": [{"hooks": [{"type": "command", "command": "run " + HOOKSECRET}]}]}}))
        w(os.path.join(self.cx, "config.toml"), CODEX_TOML)
        w(os.path.join(self.proj, ".codex", "config.toml"), "[mcp_servers.local]\ncommand = \"l\"\n")
        # Gemini
        w(os.path.join(self.gm, "settings.json"), json.dumps({
            "hooksConfig": {"enabled": True},
            "hooks": {"BeforeTool": [{"matcher": "run", "hooks": [{"command": "g " + HOOKSECRET}]}]},
            "mcpServers": {"g1": {"command": "x", "env": {"T": SECRET}}, "g2": {"url": "u"}},
            "mcp": {"excluded": ["g2"]}}))
        w(os.path.join(self.gm, "commands", "a", "b.toml"), "prompt = 'x'")
        w(os.path.join(self.gm, "agents", "ga.md"), "x")
        w(os.path.join(self.gm, "skills", "gsk", "SKILL.md"), "x")
        w(os.path.join(self.gm, "extensions", "e1", "gemini-extension.json"), json.dumps({"mcpServers": {"em": {"command": "y"}}}))
        w(os.path.join(self.gm, "extensions", "e1", "commands", "run.toml"), "x")
        w(os.path.join(self.proj, ".gemini", "settings.json"), json.dumps({
            "hooksConfig": {"enabled": False}, "hooks": {"AfterTool": [{"hooks": [{"command": "p"}]}]}}))
        w(os.path.join(self.proj, ".gemini", "commands", "pc.toml"), "x")
        self.saved = (cx.CLAUDE_DIR, cx.CLAUDE_JSON, tv._allowed_cwds, tv.tool_uses, ppi.root, pcx.root, pgm.root,
                      tv.hook_load, tv.scanning)
        cx.CLAUDE_DIR, cx.CLAUDE_JSON = self.home, self.cj
        tv._allowed_cwds = lambda **k: {}
        tv.tool_uses = lambda days: {"skill:ship": {"n": 4, "last": 100}}
        # ⚠the real toolidx can finish a scan between two scan_items calls (hook Load null -> 0)
        tv.hook_load, tv.scanning = (lambda days: {}), (lambda days=None: False)
        ppi.root, pcx.root, pgm.root = (lambda: self.pi), (lambda: self.cx), (lambda: self.gm)

    def tearDown(self):
        (cx.CLAUDE_DIR, cx.CLAUDE_JSON, tv._allowed_cwds, tv.tool_uses, ppi.root, pcx.root, pgm.root,
         tv.hook_load, tv.scanning) = self.saved
        shutil.rmtree(self.tmp, ignore_errors=True)

    @staticmethod
    def _w(p, text):
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8") as f:
            f.write(text)

    def _rows(self, plat):
        return [r for r in te.ext_rows() if r["plat"] == plat]

    def _id(self, plat, kind, name):
        return next(r["id"] for r in self._rows(plat) if r["kind"] == kind and r["name"] == name)

    def _common(self, rows):
        for r in rows:
            self.assertEqual((r["ro"], r["uses"], r["last"]), (True, None, 0), r)
            self.assertNotIn("unused", r["flags"])
            self.assertNotIn("shadow", r["flags"])

    @unittest.skipUnless(hasattr(os, "mkfifo"), "no FIFO on this OS")
    def test_special_config_files_are_never_opened(self):
        # A FIFO blocked open() in the JSON and TOML readers, so GET /api/tools never answered.
        cfg, fifos = chouette("config"), []
        for d, n in ((self.pi, "mcp.json"), (self.cx, "hooks.json"), (self.cx, "config.toml"), (self.gm, "settings.json")):
            p = os.path.join(d, n)
            if os.path.exists(p):
                os.remove(p)
            os.makedirs(d, exist_ok=True)
            os.mkfifo(p)
            fifos.append(p)

        def guard(real):          # fails instead of hanging the run
            def f(p, *a, **k):
                self.assertNotIn(p, fifos)
                return real(p, *a, **k)
            return f
        with mock.patch("builtins.open", guard(open)), mock.patch.object(cfg.os, "open", guard(os.open)):
            self.assertEqual([pgm._load_json(p) for p in fifos], [{}] * 4)
            self.assertEqual((pcx.toml_mcp(fifos[2]), te._toml_mcp_entries(fifos[2])), ([], {}))
            rows = te.ext_rows()
        self.assertTrue(rows)     # the skills and commands of the same homes are still listed

    def test_K9_claude_code_hooks_have_no_use_count(self):
        with open(os.path.join(self.home, "settings.json"), "w", encoding="utf-8") as f:
            json.dump({"hooks": {"Stop": [{"hooks": [{"type": "command", "command": "x"}]}]}}, f)
        rows = tv.scan_items()
        hk = [r for r in rows if r["kind"] == "hook"]
        self.assertTrue(hk)
        for r in hk:
            self.assertIsNone(r["uses"])                       # unknown, never 0
            self.assertNotIn("unused", r["flags"])
        self.assertEqual({r["uses"] is None for r in rows if r["kind"] == "skill"}, {False})

    def test_r1_pi_rows(self):
        rows = self._rows("pi")
        got = sorted((r["kind"], r["name"], r["scope"], r["on"]) for r in rows)
        self.assertEqual(got, sorted([
            ("agent", "piagent", "user", True), ("agent", "pa", "project", True), ("cmd", "pp", "user", True),
            ("hook", "one", "user", True), ("hook", "two", "user", True), ("mcp", "srv", "user", True),
            ("skill", "psk", "user", True)]))
        self._common(rows)
        one = next(r for r in rows if r["name"] == "one")
        self.assertEqual(one["bytes"], os.path.getsize(os.path.join(self.pi, "extensions", "one.ts")))
        self.assertTrue(next(r for r in rows if r["name"] == "two")["path"].endswith(os.path.join("two", "index.ts")))

    def test_r2_codex_rows(self):
        rows = self._rows("cx")
        got = sorted((r["kind"], r["name"], r["scope"], r["on"]) for r in rows)
        self.assertEqual(got, sorted([
            ("skill", "csk", "user", True), ("skill", "sys", "user", True), ("cmd", "cp", "user", True),
            ("hook", "Stop", "user", True), ("mcp", "docs", "user", True), ("mcp", "quoted.name", "user", False),
            ("mcp", "local", "project", True)]))
        self._common(rows)
        cfg = os.path.join(self.cx, "config.toml")
        ent = te._toml_mcp_entries(cfg)
        # One rule for names and on/off: the harness map's reader and this one see the same servers
        self.assertEqual(sorted(ent), sorted(n for n, _t, _o in pcx.toml_mcp(cfg)))
        d = ent["docs"]
        self.assertEqual(d["args"], ["-y", "--api-key", ARGSECRET])
        self.assertEqual(d["env"], {"API_KEY": SECRET, "N": 3})
        self.assertEqual(d["headers"], {"Authorization": "Bearer " + SECRET})
        self.assertEqual((d["startup_timeout_sec"], d["note"]), (10.5, "multi\nline"))
        self.assertIs(ent["quoted.name"]["enabled"], False)
        self.assertEqual(ent["quoted.name"]["odd"], "1979-05-27T07:32:00Z")   # unreadable value -> raw string
        self.assertNotIn("model", d)

    def test_r3_gemini_rows(self):
        rows = self._rows("gm")
        got = sorted((r["kind"], r["name"], r["scope"], r["on"]) for r in rows)
        self.assertEqual(got, sorted([
            ("hook", "BeforeTool run", "user", True), ("hook", "AfterTool", "project", False),
            ("mcp", "g1", "user", True), ("mcp", "g2", "user", False), ("mcp", "em", "plugin", True),
            ("cmd", "a:b", "user", True), ("cmd", "e1:run", "plugin", True), ("cmd", "pc", "project", True),
            ("agent", "ga", "user", True), ("skill", "gsk", "user", True)]))
        self._common(rows)

    def test_r3_gemini_allowed(self):
        us, ps = os.path.join(self.gm, "settings.json"), os.path.join(self.proj, ".gemini", "settings.json")
        with open(us, encoding="utf-8") as f:
            ucfg = json.load(f)
        names = ("g1", "g2", "em", "p1", "p2")
        for ua, pa, want in (
                (None, None, (True, False, True, True, True)),                         # absent: all on, excluded off
                (["g1", "g2", "p1"], None, (True, False, False, True, False)),         # user list: every row; excluded wins
                (None, ["p2"], (True, False, True, False, True)),                      # project list: project rows only
                (["g1", "p1", "p2"], ["P1"], (True, False, False, True, False))):      # project rows: user ∩ project
            self._w(us, json.dumps(dict(ucfg, mcp=dict(ucfg["mcp"], **({"allowed": ua} if ua is not None else {})))))
            self._w(ps, json.dumps(dict({"mcpServers": {"p1": {"command": "a"}, "p2": {"command": "b"}}},
                                        **({"mcp": {"allowed": pa}} if pa is not None else {}))))
            by = dict((r["name"], r["on"]) for r in self._rows("gm") if r["kind"] == "mcp")
            self.assertEqual(tuple(by[n] for n in names), want, (ua, pa))

    def test_r4_file_masked(self):
        for plat, name in (("cx", "docs"), ("pi", "srv"), ("gm", "g1")):
            code, d = te.tool_file_all(self._id(plat, "mcp", name))
            self.assertEqual(code, 200, plat)
            for s in (SECRET, ARGSECRET):
                self.assertNotIn(s, d["text"], plat)
            self.assertIn(tv.MASK, d["text"])
        for plat, kind, name in (("cx", "hook", "Stop"), ("gm", "hook", "BeforeTool run"), ("pi", "hook", "one")):
            code, d = te.tool_file_all(self._id(plat, kind, name))
            self.assertEqual(code, 200, plat)
            self.assertNotIn(TOKEN, d["text"], plat)
        code, d = te.tool_file_all(self._id("cx", "cmd", "cp"))
        self.assertEqual((code, d["text"]), (200, "x"))
        # outside symlink, transcript, oversize
        out = os.path.join(self.tmp, "outside.md")
        self._w(out, "private")
        os.makedirs(os.path.join(self.pi, "skills", "evil"))
        os.symlink(out, os.path.join(self.pi, "skills", "evil", "SKILL.md"))
        jl = os.path.join(self.pi, "sessions", "s.jsonl")
        self._w(jl, "{}")
        os.symlink(jl, os.path.join(self.pi, "agents", "j.md"))
        self._w(os.path.join(self.pi, "prompts", "big.md"), "x" * (tv.TOOL_FILE_MAX + 1))
        self.assertEqual(te.tool_file_all(self._id("pi", "skill", "evil"))[0], 404)
        self.assertEqual(te.tool_file_all(self._id("pi", "agent", "j"))[0], 404)
        self.assertEqual(te.tool_file_all(self._id("pi", "cmd", "big"))[0], 413)
        self.assertEqual(te.tool_file_all("skill:000000000000")[0], 404)
        self.assertEqual(te.tool_file_all("bogus")[0], 404)

    def test_r4_no_write(self):
        before = open(self.cx_hooks, "rb").read()
        xid = self._id("cx", "hook", "Stop")
        self.assertIsNone(tv.item_by_id(xid))
        for rm in (xid, hs.rm_key(self.cx_hooks, "Stop", "", {"type": "command", "command": "run " + HOOKSECRET}, 0)):
            for dry in (True, False):
                code, _b = hr.remove({"rm": rm, "proj": self.proj, "dry": dry, "base": "x"})
                self.assertNotEqual(code, 200)
        self.assertEqual(open(self.cx_hooks, "rb").read(), before)

    def test_r5_cc_identical(self):
        cc = tv.scan_items(30)
        allr = te.scan_all(30)
        self.assertEqual(allr[:len(cc)], cc)
        self.assertTrue(all("plat" not in r for r in cc))
        self.assertTrue(all(r.get("plat") in te.EXT_PLATS for r in allr[len(cc):]))
        self.assertEqual(next(r for r in cc if r["name"] == "ship")["uses"], 4)
        for r in cc:
            self.assertEqual(te.tool_file_all(r["id"]), tv.tool_file(r["id"]))
        ids = [r["id"] for r in allr]
        self.assertEqual(len(ids), len(set(ids)))
        # no extra config at all -> the response is exactly the Claude Code rows
        for d in (self.pi, self.cx, self.gm, os.path.join(self.proj, ".pi"), os.path.join(self.proj, ".codex"),
                  os.path.join(self.proj, ".gemini")):
            shutil.rmtree(d)
        self.assertEqual(te.scan_all(30), cc)

    def test_r5_bad_toml_keeps_rows(self):
        cfg = os.path.join(self.cx, "config.toml")
        cc = tv.scan_items(30)
        for body in ('[mcp_servers.x]\nk = "\\UFFFFFFFF"\n"\\UFFFFFFFF" = 1\n',
                     # lone surrogates (value, key, header): kept raw / skipped, never a str that cannot encode
                     '[mcp_servers.x]\nk = "\\uD800"\n"\\uDFFF" = 1\n[mcp_servers."\\U0000D800"]\nk = 1\n',
                     "[mcp_servers.x]\nk = " + "[" * 3000 + "]" * 3000 + "\n"):
            self._w(cfg, body)
            ent = te._toml_mcp_entries(cfg)
            self.assertIsInstance(ent["x"]["k"], str)   # unreadable value kept raw, no exception
            json.dumps(ent, ensure_ascii=False).encode("utf-8")   # raises on a lone surrogate
            allr = te.scan_all(30)
            self.assertEqual(allr[:len(cc)], cc)
            self.assertIn("cx", set(r.get("plat") for r in allr[len(cc):]))   # the Codex rows survive
            self.assertEqual(te.tool_file_all(self._id("cx", "mcp", "x"))[0], 200)

    def test_r5_json_lone_surrogate_keeps_rows(self):
        # ⚠json.loads accepts "\ud800": a strict utf-8 encode in _item_bytes / make_id dropped every extra-CLI row
        cfg = os.path.join(self.pi, "mcp.json")
        cc = tv.scan_items(30)
        for body, srv in (('{"mcpServers": {"srv": {"command": "\\ud800"}}}', True),    # value: row kept
                          ('{"mcpServers": {"\\udc00": {"command": "c"}}}', False)):    # name: that item skipped
            self._w(cfg, body)
            allr = te.scan_all(30)
            self.assertEqual(allr[:len(cc)], cc)
            self.assertEqual(set(r.get("plat") for r in allr[len(cc):]), {"pi", "cx", "gm"})
            self.assertEqual(any(r.get("plat") == "pi" and r["kind"] == "mcp" and r["name"] == "srv" for r in allr), srv)
            json.dumps(allr, ensure_ascii=False).encode("utf-8")   # the /api/tools reply still encodes
            if srv:   # the kept row's detail popup: the value's surrogate is shown escaped, the reply encodes
                code, body = te.tool_file_all(self._id("pi", "mcp", "srv"))
                self.assertEqual(code, 200)
                self.assertIn("\\ud800", body["text"])
                json.dumps(body, ensure_ascii=False).encode("utf-8")
        self.assertFalse(tv.encodes({"name": "ok", "key": ["mcpServers", "\udc00"]}))
        self.assertTrue(tv.encodes({"name": "café", "key": ["mcpServers", "x"]}))

    def test_r5_escaped_quoted_key_matches_entry(self):
        # ⚠toml_mcp kept `"caf\u00e9"` undecoded while the entry reader decoded it: raw name on screen, empty detail
        cfg = os.path.join(self.cx, "config.toml")
        self._w(cfg, '[mcp_servers."caf\\u00e9"]\ncommand = "c"\n[mcp_servers."tab\\tx"]\ncommand = "t"\n'
                     '[mcp_servers."\\uD800"]\ncommand = "s"\n')
        names = [n for n, _t, _o in pcx.toml_mcp(cfg)]
        self.assertEqual(names[:2], ["caf\u00e9", "tab\tx"])
        self.assertEqual(names[2], "\\uD800")   # bad escape: kept raw (a str that still encodes)
        ent = te._toml_mcp_entries(cfg)
        self.assertEqual(ent["caf\u00e9"]["command"], "c")
        self.assertEqual(te.tool_file_all(self._id("cx", "mcp", "caf\u00e9"))[0], 200)

    def test_r5_failing_platform_drops_only_itself(self):
        cc = tv.scan_items(30)
        saved_cx, saved_raw = te._codex, te._raw_ext

        def boom(_projs):
            raise RecursionError("deep")
        te._codex = boom
        try:
            allr = te.scan_all(30)
            self.assertEqual(allr[:len(cc)], cc)
            plats = set(r.get("plat") for r in allr[len(cc):])
            self.assertEqual(plats, {"pi", "gm"})
            te._raw_ext = lambda: boom(None)
            self.assertEqual(te.scan_all(30), cc)
            self.assertEqual(te.tool_file_all(cc[0]["id"]), tv.tool_file(cc[0]["id"]))
        finally:
            te._codex, te._raw_ext = saved_cx, saved_raw

    def test_r4_codex_headers_masked(self):
        self._w(os.path.join(self.cx, "config.toml"),
                '[mcp_servers.h]\nurl = "https://h.example/mcp"\n'
                'http_headers = { Cookie = "sess=COOKIE-do-not-leak", "X-Session" = "XSESS-do-not-leak" }\n'
                'env_http_headers = { "X-Key" = "ENVNAME-do-not-leak" }\n'
                'bearer_token_env_var = "TOKVAR-do-not-leak"\n')
        code, d = te.tool_file_all(self._id("cx", "mcp", "h"))
        self.assertEqual(code, 200)
        for s in ("COOKIE", "XSESS", "ENVNAME", "TOKVAR"):
            self.assertNotIn(s, d["text"])
        body = json.loads(d["text"])
        self.assertEqual(body["http_headers"], {"Cookie": tv.MASK, "X-Session": tv.MASK})
        self.assertEqual(body["bearer_token_env_var"], tv.MASK)

    def test_r4_cli_home_credentials_refused(self):
        creds = {"cx": os.path.join(self.cx, "auth.json"), "gm": os.path.join(self.gm, "oauth_creds.json"),
                 "pi": os.path.join(self.pi, "auth.json"),
                 # distinct targets for the user links: one real file = one id (make_id resolves symlinks)
                 "cx2": os.path.join(self.cx, "mcp-auth.json"), "pi2": os.path.join(self.pi, "state.sqlite")}
        for p in creds.values():
            self._w(p, '{"token": "CRED-do-not-leak"}')
        links = [  # (plat, kind, name, link path, target): project symlinks fall outside [proj]; user ones refused by name
            ("cx", "skill", "x", os.path.join(self.proj, ".codex", "skills", "x", "SKILL.md"), creds["cx"]),
            ("gm", "agent", "a", os.path.join(self.proj, ".gemini", "agents", "a.md"), creds["gm"]),
            ("pi", "agent", "a", os.path.join(self.proj, ".pi", "agents", "a.md"), creds["pi"]),
            ("cx", "skill", "y", os.path.join(self.cx, "skills", "y", "SKILL.md"), creds["cx2"]),
            ("pi", "cmd", "c", os.path.join(self.pi, "prompts", "c.md"), creds["pi2"]),
        ]
        for plat, kind, name, link, target in links:
            os.makedirs(os.path.dirname(link), exist_ok=True)
            os.symlink(target, link)
        rows = te.ext_rows()
        for plat, kind, name, link, _t in links:
            # not listed at all (no size/token row); serving its id stays refused
            self.assertFalse([r for r in rows if (r["plat"], r["kind"], r["name"]) == (plat, kind, name)], (plat, kind, name))
            code, d = te.tool_file_all(tv.make_id(kind, link, ["@" + plat]))
            self.assertEqual(code, 404, (plat, kind, name))
            self.assertNotIn("CRED", json.dumps(d))
        # a project row may not read the CLI home even without a refused name
        other = os.path.join(self.cx, "prompts", "cp.md")
        os.makedirs(os.path.join(self.proj, ".codex", "skills", "z"))
        os.symlink(other, os.path.join(self.proj, ".codex", "skills", "z", "SKILL.md"))
        self.assertEqual(te.tool_file_all(self._id("cx", "skill", "z"))[0], 404)

    def test_r4_secret_symlink_not_listed(self):
        auth = os.path.join(self.gm, "auth.json")
        self._w(auth, '{"token": "CRED-do-not-leak"}')
        os.symlink(auth, os.path.join(self.gm, "agents", "link.md"))
        names = [r["name"] for r in self._rows("gm") if r["kind"] == "agent"]
        self.assertNotIn("link", names)
        self.assertIn("ga", names)
        sess = [it["name"] for it in te.session_items("gm", "", ("agent",))]
        self.assertEqual(sess, ["ga"])


if __name__ == "__main__":
    unittest.main()
