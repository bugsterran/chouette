"""Anchored validators use fullmatch: `^...$` with match/search also accepts a value ending in "\\n".

`$` matches before a trailing newline, so `RELAY_SID.match("abcdef12\\n")` passed and pl_reqs built `plstop/<sid>\\n.json`.
The guard walks chouette/*.py and the hook/script folders; the behaviour tests feed a trailing newline to the validators that guard paths or ids.
"""
import ast
import importlib.util
import os
import shutil
import tempfile
import unittest
from unittest import mock

from tests._load import ROOT, chouette

SRC = os.path.join(ROOT, "chouette")
# Not validators: findall with re.M, or used through .sub only.
ALLOW = {("commit_link", "_OUT_RE"), ("transcript", "_LABEL_WRAP"), ("usage_index", "_MODEL_WRAP"),
         # leakscan: a match flags a possible secret; staying lenient flags more, which is the safe side.
         ("leakscan", "_OPAQUE")}
NL_SID = "abcdef12\n"


def _anchored(node, flags):
    """A str literal `^...$` (unescaped `$`) without re.M / (?m)."""
    if not (isinstance(node, ast.Constant) and isinstance(node.value, str)):
        return False
    s = node.value
    if not s.startswith("^") or not s.endswith("$") or "(?m" in s:
        return False
    if (len(s) - 1 - len(s[:-1].rstrip("\\"))) % 2:
        return False
    return not any(isinstance(x, ast.Attribute) and x.attr in ("M", "MULTILINE") for f in flags for x in ast.walk(f))


def _re_call(node, names):
    return (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in names
            and isinstance(node.func.value, ast.Name) and node.func.value.id == "re" and bool(node.args))


def _flags(call, pos):
    return list(call.args[pos:]) + [k.value for k in call.keywords if k.arg == "flags"]


def _anchored_compile(node):
    return _re_call(node, ("compile",)) and _anchored(node.args[0], _flags(node, 1))


def scan(trees, aliases=None):
    """file:line hits — an anchored pattern applied with .match/.search (named, imported, module.attr or loop var).

    aliases: {name: module} for module objects passed around as parameters (pl_guard gets pl_flow's names as `flow`; its regexes live in plf_base).
    """
    compiled, boxes = {}, {}
    for mod, tree in trees.items():
        d, b = compiled.setdefault(mod, {}), boxes.setdefault(mod, set())
        for node in ast.walk(tree):
            if not isinstance(node, ast.Assign):
                continue
            names = [t.id for t in node.targets if isinstance(t, ast.Name)]
            if _re_call(node.value, ("compile",)):
                for n in names:
                    d[n] = d.get(n, False) or _anchored_compile(node.value)
            elif any(_anchored_compile(x) for x in ast.walk(node.value)):
                b.update(names)   # a tuple/list of patterns iterated later
    hits = []
    for mod, tree in trees.items():
        names, mods, loopvars = {}, dict(aliases or {}), {}
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module and node.module.split(".")[0] == "chouette":
                for a in node.names:
                    if node.module == "chouette":
                        mods[a.asname or a.name] = a.name
                    else:
                        names[a.asname or a.name] = (node.module.split(".")[-1], a.name)
            elif isinstance(node, ast.Import):
                mods.update((a.asname, a.name.split(".")[-1]) for a in node.names
                            if a.asname and a.name.startswith("chouette."))
            gens = [node] if isinstance(node, ast.For) else getattr(node, "generators", None) or []
            for g in gens:
                it = g.iter.func.value if isinstance(g.iter, ast.Call) and isinstance(g.iter.func, ast.Attribute) else g.iter
                if isinstance(it, ast.Name) and it.id in boxes[mod]:
                    tv = {n.id for n in ast.walk(g.target) if isinstance(n, ast.Name)}
                    for sub in (node.body if isinstance(node, ast.For) else [node]):
                        for c in ast.walk(sub):
                            loopvars[id(c)] = tv
        for node in ast.walk(tree):
            if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                    and node.func.attr in ("match", "search")):
                continue
            where = "%s.py:%d" % (mod, node.lineno)
            if _re_call(node, ("match", "search")):
                if _anchored(node.args[0], _flags(node, 2)):
                    hits.append(where + " inline re." + node.func.attr)
                continue
            v = node.func.value
            if isinstance(v, ast.Name) and v.id in loopvars.get(id(node), ()):
                hits.append("%s %s.%s" % (where, v.id, node.func.attr))
                continue
            if isinstance(v, ast.Name):
                ref = (mod, v.id) if v.id in compiled[mod] else names.get(v.id)
            elif isinstance(v, ast.Attribute) and isinstance(v.value, ast.Name) and v.value.id in mods:
                ref = (mods[v.value.id], v.attr)
            else:
                ref = None
            if ref and compiled.get(ref[0], {}).get(ref[1]) and ref not in ALLOW:
                hits.append("%s %s.%s" % (where, ref[1], node.func.attr))
    return hits


def _trees(files):
    return {m: ast.parse(src, m) for m, src in files.items()}


class Guard(unittest.TestCase):
    def test_no_anchored_match_in_chouette(self):
        files = {}
        for fn in sorted(os.listdir(SRC)):
            if fn.endswith(".py"):
                with open(os.path.join(SRC, fn), encoding="utf-8") as f:
                    files[fn[:-3]] = f.read()
        hits = scan(_trees(files))
        self.assertEqual(hits, [], "anchored ^...$ applied with match/search; use fullmatch:\n" + "\n".join(hits))

    def test_no_anchored_match_outside_chouette(self):
        # Hook stdin session ids become MARK_DIR/<sid>.json paths, same hole as the chouette/ validators.
        # plugin/hooks/ is built from hooks/ by scripts/build_plugin.py, so the source folder covers it.
        # Same folder list as the py_compile gate in scripts/check.sh (chouette/ has its own test above).
        subs = [".", "mcp", "hooks", "scripts", "ext-hooks"]
        pdir = os.path.join(ROOT, "plugins")
        subs += sorted(os.path.join("plugins", p, "scripts") for p in os.listdir(pdir)
                       if os.path.isdir(os.path.join(pdir, p, "scripts")))
        hits = []
        for sub in subs:
            d = os.path.join(ROOT, sub)
            files = {}
            for fn in sorted(os.listdir(d)):
                if fn.endswith(".py"):
                    with open(os.path.join(d, fn), encoding="utf-8") as f:
                        files[fn[:-3]] = f.read()
            hits += [os.path.join(sub, h) for h in scan(_trees(files), dict({"flow": "plf_base"}, **{m: m for m in files if m.startswith("plf_")}))]
        self.assertEqual(hits, [], "anchored ^...$ applied with match/search; use fullmatch:\n" + "\n".join(hits))

    def test_guard_catches_each_shape(self):
        hits = scan(_trees({
            "a": "import re\nX = re.compile(r'^[a-f]+$')\nY = re.compile(r'^a$', re.M)\nZ = re.compile(r'^a\\$')\n"
                 "L = ((re.compile(r'^t_(.+)$'), 1),)\n"
                 "def f(s):\n    X.match(s); X.search(s); X.fullmatch(s); Y.match(s); Z.match(s)\n"
                 "    re.match(r'^b$', s); re.search(r'^b', s)\n    for rx, _ in L:\n        rx.match(s)\n",
            "b": "from chouette.a import X as Q\nfrom chouette import a\ndef g(s):\n    Q.match(s); a.X.search(s)\n",
        }))
        self.assertEqual(hits, ["a.py:7 X.match", "a.py:7 X.search", "a.py:8 inline re.match",
                                "a.py:10 rx.match", "b.py:4 X.match", "b.py:4 X.search"])


class TrailingNewline(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)

    def patch(self, obj, name, value):
        p = mock.patch.object(obj, name, value)
        p.start()
        self.addCleanup(p.stop)

    def test_pl_reqs_check_refuses_sid(self):
        pq = chouette("pl_reqs")
        self.patch(pq, "PLSTOP_DIR", os.path.join(self.tmp, "plstop"))
        req = {"relay": True, "to": "alice"}
        plreq = {"kind": "req", "pipeline": "arch-map", "repo": "/tmp/repo"}  # nosec B108 -- never touched
        self.assertEqual(pq.check(plreq, dict(req, sid=NL_SID)), (None, "Invalid session id"))
        self.assertIsNotNone(pq.check(plreq, dict(req, sid=NL_SID[:-1]))[0])
        pq._marker(NL_SID, "arch-map", {"t": 1})
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "plstop")))   # no `<sid>\n.json` written

    def test_bus_dm_send_refuses_relay_sid(self):
        bus = chouette("bus")
        self.patch(bus, "BUS", os.path.join(self.tmp, "bus.jsonl"))
        self.patch(bus, "_load", lambda name, d: {"/p/a": "alice"} if name == "identity.json" else d)
        out = bus.dm_send({"to": "alice", "body": "x", "relay": True, "sid": NL_SID}, "viewer-me")
        self.assertEqual(out, {"ok": False, "error": "Invalid session id"})
        out = bus.dm_send({"to": "alice", "body": "x", "thread": "t1\n"}, "viewer-me")
        self.assertEqual(out, {"ok": False, "error": "Invalid thread name"})
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "bus.jsonl")))

    def test_work_sid_path_refuses_sid(self):
        work = chouette("work")
        fp = os.path.join(self.tmp, "t.jsonl")
        open(fp, "w", encoding="utf-8").close()
        self.patch(work, "_sid_transcript", lambda sid: fp)
        self.patch(work, "_under_projects", lambda c: c)
        self.patch(work.claude_roots, "projects_dirs", lambda base: [])
        self.assertEqual(work._sid_path("/p", NL_SID), "")
        self.assertEqual(work._sid_path("/p", NL_SID[:-1]), fp)

    def test_prefs_features_rejects_key(self):
        prefs = chouette("prefs")
        with self.assertRaises(ValueError):
            prefs._v_features({"a\n": True})
        self.assertEqual(prefs._v_features({"a": True}), {"a": True})

    def test_todo_agent_refuses_sid(self):
        todo = chouette("todo")
        self.assertEqual(todo.agent({"action": "list", "sid": NL_SID}), (400, {"ok": False, "err": "bad sid"}))

    def test_git_view_commit_refuses_sha(self):
        gv = chouette("git_view")
        self.patch(gv, "_branch_ok", lambda cwd: True)
        self.patch(gv, "_git_run", lambda *a, **k: self.fail("git must not run"))
        self.assertEqual(gv.git_commit(self.tmp, "abc1234\n"), (400, {"ok": False, "err": "sha must be 4-40 hex chars"}))

    def test_hook_start_path_refuses_tool_use_id(self):
        spec = importlib.util.spec_from_file_location("ev_hook_nl", os.path.join(ROOT, "hooks", "ev_hook.py"))
        ev = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(ev)
        self.patch(ev, "START_DIR", self.tmp)
        self.assertEqual(ev._start_path("toolu_01\n"), "")
        self.assertEqual(ev._start_path("toolu_01"), os.path.join(self.tmp, "toolu_01"))


if __name__ == "__main__":
    unittest.main()
