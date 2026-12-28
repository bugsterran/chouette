"""Launcher files at the repo root (chouette_cli.py + chouette_cli_*.py): one owner per name, alias imports only, and the test proxy tests/_cli.py."""
import ast
import builtins
import dis
import glob
import json
import os
import re
import subprocess
import sys
import tempfile
import types
import unittest
from unittest import mock

from tests import _cli
from tests._load import ROOT, chouette

ALIAS = {"chouette_cli_base": "B", "chouette_cli_proc": "P", "chouette_cli_service": "S", "chouette_cli_hooks": "H",
         "chouette_cli_setup": "W"}
MAY_IMPORT = {"chouette_cli_base": "", "chouette_cli_proc": "B", "chouette_cli_service": "BP", "chouette_cli_hooks": "B",
              "chouette_cli_setup": "BPSH", "chouette_cli": "BPSHW"}
FILE_MAX, FUNC_MAX = 620, 130


def _tree(path):
    with open(path, encoding="utf-8") as f:
        return ast.parse(f.read(), path)


def _trees():
    return {n: _tree(os.path.join(ROOT, n + ".py")) for n in _cli.names()}


def _top_names(tree):
    """Names bound by top-level statements, imports left out."""
    out = []
    for n in tree.body:
        if isinstance(n, (ast.FunctionDef, ast.ClassDef)):
            out.append(n.name)
        elif not isinstance(n, (ast.Import, ast.ImportFrom)):
            out += [x.id for x in ast.walk(n) if isinstance(x, ast.Name) and isinstance(x.ctx, ast.Store)]
    return out


def _codes(code):
    yield code
    for c in code.co_consts:
        if isinstance(c, types.CodeType):
            for x in _codes(c):
                yield x


class Modules(unittest.TestCase):
    def test_one_owner_and_alias_only(self):
        """A name lives in one file; the others reach it as `<alias>.<name>`, so one patch reaches every caller."""
        trees, owners, bad = _trees(), {}, []
        self.assertEqual(set(trees), set(MAY_IMPORT))
        for mod, tree in trees.items():
            for name in set(_top_names(tree)):
                owners.setdefault(name, []).append(mod)
            for n in ast.walk(tree):
                if isinstance(n, ast.ImportFrom) and (n.module or "").startswith(_cli.MAIN):
                    bad.append("%s:%d from %s import" % (mod, n.lineno, n.module))
                for a in n.names if isinstance(n, ast.Import) else ():
                    if a.name.startswith(_cli.MAIN) and (a.asname != ALIAS.get(a.name) or a.asname not in MAY_IMPORT[mod] or n not in tree.body):
                        bad.append("%s:%d import %s as %s" % (mod, n.lineno, a.name, a.asname))
                if isinstance(n, ast.Attribute) and not isinstance(n.ctx, ast.Load) and isinstance(n.value, ast.Name) and n.value.id in ALIAS.values():
                    bad.append("%s:%d sets %s.%s" % (mod, n.lineno, n.value.id, n.attr))
        self.assertEqual(bad, [])
        self.assertEqual({k: v for k, v in owners.items() if len(v) > 1 or k in ALIAS.values()}, {})

    def test_every_global_resolves(self):
        """No name was left behind in another file: a missing one would only fail on the path that reads it."""
        cli, bad, seen = _cli.fresh(), [], 0
        trees = _trees()
        for mod, m in cli._mods.items():
            with open(m.__file__, encoding="utf-8") as f:
                code = compile(f.read(), m.__file__, "exec")
            for c in _codes(code):
                for i in dis.get_instructions(c):
                    if i.opname == "LOAD_GLOBAL":
                        seen += 1
                        if i.argval not in vars(m) and not hasattr(builtins, i.argval):
                            bad.append("%s.%s: %s" % (mod, c.co_name, i.argval))
            for n in ast.walk(trees[mod]):
                if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and n.value.id in ALIAS.values():
                    seen += 1
                    owner = next(k for k, v in ALIAS.items() if v == n.value.id)
                    if n.attr not in _top_names(trees[owner]):
                        bad.append("%s:%d %s.%s" % (mod, n.lineno, n.value.id, n.attr))
        self.assertEqual(bad, [])
        self.assertGreater(seen, 500)

    def test_setup_remove_namespace(self):
        """`setup-claude --remove` gets every name chouette/setup_remove.py reads as `cli.X`, the owner's current object."""
        used = {n.attr for n in ast.walk(_tree(os.path.join(ROOT, "chouette", "setup_remove.py")))
                if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and n.value.id == "cli"}
        self.assertGreater(len(used), 5)
        cli, got = _cli.fresh(), []
        cli._which = fake = lambda n: None      # read at call time, not at import
        with mock.patch.object(chouette("setup_remove"), "run", lambda ns, yes: got.append((ns, yes)) or 0):
            self.assertEqual(cli.main(["setup-claude", "--remove", "--yes"]), 0)
        (ns, yes), = got
        self.assertTrue(yes)
        self.assertEqual(sorted(used - set(vars(ns))), [])
        self.assertIs(ns._which, fake)
        for k, v in vars(ns).items():
            self.assertIs(v, getattr(cli, k), k)

    def test_import_leaves_viewer_package_out(self):
        """⚠chouette/config.py makes DATA_DIR at import: `--help` or `status` must not do that."""
        with tempfile.TemporaryDirectory() as tmp:
            env = dict(os.environ, MAILBOX_DIR=os.path.join(tmp, "data"), HOME=tmp, USERPROFILE=tmp, PYTHONDONTWRITEBYTECODE="1")
            env.pop("MAILBOX_CONFIG", None)
            r = subprocess.run([sys.executable, "-c", "import json, sys, chouette_cli; print(json.dumps(sorted(sys.modules)))"],
                               cwd=ROOT, env=env, capture_output=True, text=True, encoding="utf-8", timeout=60)
            self.assertEqual(r.returncode, 0, r.stderr)
            mods = json.loads(r.stdout.splitlines()[-1])
            self.assertEqual([m for m in mods if m.partition(".")[0] == "chouette"], [])
            self.assertEqual([m for m in mods if m.startswith(_cli.MAIN)], _cli.names())
            self.assertFalse(os.path.exists(os.path.join(tmp, "data")))

    def test_file_lists(self):
        """The wheel and the dependency audit name every launcher file (a missing one breaks only pipx/uv installs)."""
        def listed(rel, name):
            node = next(n for n in _tree(os.path.join(ROOT, rel)).body if isinstance(n, ast.Assign) and n.targets[0].id == name)
            return ast.literal_eval(node.value)      # ⚠read, not imported: setup.py needs setuptools
        want = set(_cli.names())
        self.assertEqual({m for m in listed("setup.py", "PY_MODULES") if m.startswith(_cli.MAIN)}, want)
        self.assertEqual({f[:-3] for f in listed(os.path.join("scripts", "deps_audit.py"), "PY_FILES") if f.startswith(_cli.MAIN)}, want)

    def test_size_caps(self):
        bad = []
        for mod, tree in _trees().items():
            with open(os.path.join(ROOT, mod + ".py"), encoding="utf-8") as f:
                n = len(f.readlines())
            if n > FILE_MAX:
                bad.append("%s: %d lines" % (mod, n))
            bad += ["%s.%s: %d lines" % (mod, x.name, x.end_lineno - x.lineno + 1) for x in ast.walk(tree)
                    if isinstance(x, ast.FunctionDef) and x.end_lineno - x.lineno + 1 > FUNC_MAX]
        self.assertEqual(bad, [])


class Proxy(unittest.TestCase):
    def test_proxy_refuses_unowned_name(self):
        """A patch that would reach nobody is an error, not a test that passes without testing."""
        cli = _cli.fresh()
        for name in ("no_such_name", "os", "mailbox_config", "B"):      # `os` is imported by several files: owner("...") says which
            with self.assertRaises(AttributeError):
                setattr(cli, name, 1)
            with self.assertRaises(AttributeError):
                delattr(cli, name)
        self.assertIs(cli.os, os)
        two = types.ModuleType("one"), types.ModuleType("two")
        for m in two:
            m.x = 1
        with self.assertRaisesRegex(AttributeError, "2 owners"):
            _cli._Launcher({m.__name__: m for m in two}).x = 2
        self.assertEqual([m.x for m in two], [1, 1])

    def test_proxy_patch_reaches_the_owner_and_is_undone(self):
        cli = _cli.fresh()
        real = cli._shq
        self.assertEqual(cli.owner("_shq").__name__, "chouette_cli_base")
        with mock.patch.object(cli, "_shq", lambda p: "<%s>" % p):
            self.assertIn("-- <py> <", cli.setup_claude_text("py"))     # chouette_cli_setup reads it as B._shq
        self.assertIs(cli._shq, real)
        self.assertIs(cli.owner("_shq")._shq, real)

    def test_fresh_copies_are_isolated(self):
        """Two copies share no launcher module, and sys.modules keeps what it had (approve.py imports the real ones)."""
        before = {n: sys.modules.get(n) for n in _cli.names()}
        a, b = _cli.fresh(), _cli.fresh()
        self.assertEqual({n: sys.modules.get(n) for n in _cli.names()}, before)
        a.IS_WIN = "a"
        self.assertNotEqual(b.IS_WIN, "a")
        for n, m in a._mods.items():
            self.assertIsNot(m, b._mods[n])
            self.assertIsNot(m, before[n])
            for k, v in vars(m).items():
                if isinstance(v, types.ModuleType) and v.__name__ in a._mods:
                    self.assertIs(v, a._mods[v.__name__], "%s.%s" % (n, k))

    def test_only_helper_loads_launcher(self):
        """⚠A test that loads chouette_cli.py on its own patches a module whose functions live elsewhere."""
        bad = []
        for path in sorted(glob.glob(os.path.join(ROOT, "tests", "*.py"))):
            rel = os.path.basename(path)
            if rel in ("_cli.py", os.path.basename(__file__)):
                continue
            with open(path, encoding="utf-8") as f:
                src = f.read()
            for n in ast.walk(ast.parse(src, path)) if _cli.MAIN in src else ():
                if isinstance(n, ast.Import) and any(a.name == _cli.MAIN for a in n.names) or isinstance(n, ast.ImportFrom) and n.module == _cli.MAIN:
                    bad.append("%s:%d import" % (rel, n.lineno))
                elif isinstance(n, ast.Call) and re.search(r"(spec_from_file_location|import_module|__import__|run_path)$", ast.unparse(n.func)) \
                        and any(isinstance(x, ast.Constant) and x.value in (_cli.MAIN, _cli.MAIN + ".py") for x in ast.walk(n)):
                    bad.append("%s:%d %s" % (rel, n.lineno, ast.unparse(n.func)))
        self.assertEqual(bad, [])


if __name__ == "__main__":
    unittest.main()
