"""File/folder icons (web/js/07-file-icons.js + 07b-file-brands.js): type keys, glyph coverage, no letter tiles,
folder roles, open/closed shapes, and the brand slug set matching THIRD_PARTY_NOTICES.md.
One node run over the two files as concatenated on the page (no server)."""
import json
import os
import re
import shutil
import subprocess
import unittest

from tests._node import node_e

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
        return f.read()


KEYS = {
    "A.java": "java", "Main.kt": "kt", "build.kts": "kt", "a.ts": "ts", "a.tsx": "react", "a.js": "js", "a.jsx": "react",
    "a.py": "py", "main.go": "go", "lib.rs": "rs", "index.html": "html", "pom.xml": "xml", "page.jsp": "xml",
    "a.css": "css", "a.json": "json", "a.yaml": "yaml", "a.yml": "yaml", "Cargo.toml": "toml",
    "app.properties": "config", "notes.md": "md", "run.sh": "sh", "run.bat": "bat", "q.sql": "sql",
    "build.gradle": "gradle", "build.gradle.kts": "gradle", "settings.gradle": "gradle", "settings.gradle.kts": "gradle",
    "Dockerfile": "docker", "logo.png": "image", "icon.svg": "image", "lib.jar": "jar", "yarn.lock": "lock",
    "poetry.lock": "lock", "package-lock.json": "npm", ".gitignore": "git", ".gitattributes": "git",
    "AGENTS.md": "agentdoc", "CLAUDE.md": "agentdoc", "src/x/AGENTS.md": "agentdoc", "README.md": "readme",
    "x.unknownext": "file", "x.constructor": "file", "toString": "file", "": "file",
}
ROLES = {
    "src": "source", "main": "source", "java": "source", "kotlin": "source", "lib": "source", "src/main": "source",
    "test": "test", "tests": "test", "__tests__": "test", "spec": "test", "app/tests": "test",
    "resources": "resources", "assets": "resources", "static": "resources",
    "build": "output", "target": "output", "dist": "output", "out": "output",
    "doc": "docs", "docs": "docs", ".github": "config", ".git": "config", ".claude": "config", ".idea": "config",
    ".vscode": "config", "node_modules": "node_modules", "app": "plain", "constructor": "plain", "Src/": "source",
}


def run():
    src = (_read("web/js/07-file-icons.js") + "\n" + _read("web/js/07b-file-brands.js")
           + "\nconst R = {keys: {}, roles: {}};\n"
           + "for (const n of %s) R.keys[n] = fileIcoKey(n);\n" % json.dumps(list(KEYS))
           + "for (const n of %s) R.roles[n] = folderRole(n);\n" % json.dumps(list(ROLES))
           + "R.allKeys = [...new Set([...Object.values(FI_EXT), ...Object.values(FI_NAME), 'readme', 'config', 'gradle', 'file'])];\n"
           + "R.svg = FI_SVG; R.brand = FI_BRAND;\n"
           + "R.ico = {}; for (const n of %s) R.ico[n] = fileIco(n);\n" % json.dumps(list(KEYS))
           + "R.dir = {}; for (const n of %s) R.dir[n] = [folderIco(n, false), folderIco(n, true)];\n" % json.dumps(list(ROLES))
           + "process.stdout.write(JSON.stringify(R));")
    r = subprocess.run(node_e(src), capture_output=True, text=True, timeout=20, encoding="utf-8")
    if r.returncode != 0:
        raise AssertionError(r.stderr)
    return json.loads(r.stdout)


def notice_slugs():
    t = _read("THIRD_PARTY_NOTICES.md")
    m = re.search(r"^### File-type icons.*?(?=^## |\Z)", t, re.S | re.M)
    assert m, "THIRD_PARTY_NOTICES.md has no «File-type icons» subsection"
    sec = m.group(0).split("Not used because", 1)[0]
    out = set()
    for part in re.findall(r"\*\*(?:CC0-1\.0|MIT)\*\*.*?(?=\n\n\*\*|\nlogo\.js license|\Z)", sec, re.S):
        out.update(re.findall(r"`([a-z0-9]+)`", part))
    return out


@unittest.skipUnless(shutil.which("node"), "node not installed")
class FileIcons(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.R = run()

    # R2: type key table
    def test_type_keys(self):
        self.assertEqual(self.R["keys"], KEYS)

    # R2: every key draws a glyph
    def test_every_key_has_a_glyph(self):
        missing = [k for k in self.R["allKeys"] if k not in self.R["svg"] and k not in self.R["brand"]]
        self.assertEqual(missing, [])

    # R2: no <text> / letter tiles
    def test_no_letter_tiles(self):
        for k, g in self.R["svg"].items():
            self.assertNotIn("<text", g, k)
        for n, h in self.R["ico"].items():
            self.assertNotIn("<text", h, n)
            self.assertTrue(h.startswith('<i class="ftic ftic-' + KEYS[n] + '" aria-hidden=true><svg '), h[:80])

    # R2: unknown extension = plain page outline
    def test_unknown_is_page_outline(self):
        self.assertIn(self.R["svg"]["file"], self.R["ico"]["x.unknownext"])

    # R2: brand marks are SVG path data only
    def test_brand_paths_are_path_data_only(self):
        for k, (slug, d) in self.R["brand"].items():
            self.assertRegex(d, r"^[MmZzLlHhVvCcSsQqTtAaEe0-9.,\- ]+$", slug)
            self.assertRegex(d, r"^[Mm]", slug)
            for n, h in self.R["ico"].items():
                if KEYS[n] == k:
                    self.assertIn('<svg viewBox="0 0 24 24" width=12 height=12 fill="currentColor"><path d="' + d + '"/>', h, n)

    # R2: brand slug set == THIRD_PARTY_NOTICES.md list
    def test_brand_slugs_match_notices(self):
        self.assertEqual({v[0] for v in self.R["brand"].values()}, notice_slugs())

    # R3: folderRole table
    def test_folder_roles(self):
        self.assertEqual(self.R["roles"], ROLES)

    # R3: open != closed shape
    def test_folder_open_differs_from_closed(self):
        for n, (shut, op) in self.R["dir"].items():
            role = ROLES[n]
            self.assertTrue(shut.startswith('<i class="ftic ftdir ftdir-' + role + '" aria-hidden=true>'), shut[:80])
            self.assertTrue(op.startswith('<i class="ftic ftdir ftdir-' + role + ' ftdir-open" aria-hidden=true>'), op[:80])
            strip = lambda h: re.sub(r'class="[^"]*"', "", h)
            self.assertNotEqual(strip(shut), strip(op), n)
            self.assertNotIn("<text", shut + op)

    # R3: role folders carry a badge, plain/node_modules do not
    def test_role_badges(self):
        for n, (shut, _op) in self.R["dir"].items():
            has_badge = "ft-b" in shut
            self.assertEqual(has_badge, ROLES[n] not in ("plain", "node_modules"), n)


if __name__ == "__main__":
    unittest.main()
