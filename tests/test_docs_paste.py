"""Shell blocks in the user docs must survive a paste into an interactive zsh (the macOS default shell).

⚠zsh leaves INTERACTIVE_COMMENTS off, so a pasted `# note` is not a comment: its words become arguments
(`git clone URL dir # any folder` fails). An unquoted `[--flag]` is a glob there and fails with «no matches found».
"""
import os
import re
import subprocess
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SHELL = {"", "sh", "shell", "bash", "zsh", "console"}   # "" = a block without a language
FENCE = re.compile(r"^[ \t>]*(`{3,}|~{3,})[ \t]*([\w+-]*)")
ROOT_DOCS = re.compile(r"(README|CONTRIBUTING|SECURITY)(\.ko)?\.md")
ORBIT = "plugins/orbit/"   # a separate plugin with its own user docs
LINK = re.compile(r"\]\((?![a-z]+:)([^)\s]+)\)")   # relative links only
WHY_HASH = "`#` comment in a paste block: interactive zsh passes its words as arguments; move the note to the text"
WHY_GLOB = "unquoted `[` in a paste block: zsh takes it as a glob and fails; describe the option in the text"


def is_user_doc(rel):
    if not rel.endswith(".md"):
        return False
    if rel.startswith("docs/"):
        return not rel.startswith(("docs/dev/", "docs/notes/"))
    return rel.startswith(".github/") or bool(ROOT_DOCS.fullmatch(rel[len(ORBIT):] if rel.startswith(ORBIT) else rel))


def user_docs():
    try:
        out = subprocess.run(["git", "-C", ROOT, "ls-files"], capture_output=True, text=True, timeout=20, encoding="utf-8")
    except (OSError, subprocess.SubprocessError):
        return None
    return [p for p in out.stdout.splitlines() if is_user_doc(p)] if out.returncode == 0 else None


def shell_lines(text, prose=False):
    """[(line number, line)] inside fenced shell blocks (`prose`: outside every fence instead).
    A fence closes only on the same mark, at least as long, bare."""
    out, mark, shell = [], None, False
    for n, line in enumerate(text.splitlines(), 1):
        m = FENCE.match(line)
        if mark is None and m:
            mark, shell = m.group(1), m.group(2).lower() in SHELL
        elif mark and m and m.group(1).startswith(mark) and line.strip(" \t>") == m.group(1):
            mark = None
        elif mark is None if prose else mark and shell:
            out.append((n, line))
    return out


def problem(line):
    """Why this shell line breaks when pasted, else None. `#` and `[` count only unquoted at the start of a word."""
    quote, start, i = "", True, 0
    while i < len(line):
        c = line[i]
        if quote:
            if c == "\\" and quote == '"':
                i += 1
            elif c == quote:
                quote = ""
        elif c == "\\":
            i += 1
            start = False
        elif c in "'\"":
            quote, start = c, False
        elif c == "#" and start:
            return WHY_HASH
        elif c == "[" and start and line[i + 1:i + 2] not in ("", " ", "["):   # `[ test ]` and `[[ test ]]` are commands
            return WHY_GLOB
        else:
            start = c in " \t;|&()"
        i += 1
    return None


def anchors(text):
    """GitHub heading slugs: lower case, punctuation dropped, spaces to `-`, repeats get -1, -2; Hangul is kept."""
    out, seen = set(), {}
    for _, line in shell_lines(text, prose=True):
        m = re.match(r"#{1,6}\s+(.*?)\s*#*$", line)
        if m:
            title = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", m.group(1))
            slug = re.sub(r"[^\w\- ]", "", title.lower()).replace(" ", "-")
            n = seen[slug] = seen.get(slug, -1) + 1
            out.add("%s-%d" % (slug, n) if n else slug)
    return out


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


class DocsPaste(unittest.TestCase):
    def test_relative_links_and_anchors_resolve(self):
        files = user_docs()
        if files is None:
            self.skipTest("not a git checkout")
        bad, seen = [], 0
        for rel in files:
            path = os.path.join(ROOT, rel)
            if not os.path.isfile(path):
                continue
            for n, line in shell_lines(read(path), prose=True):
                for link in LINK.findall(re.sub(r"`[^`]*`", "", line)):
                    seen += 1
                    name, _, frag = link.partition("#")
                    dst = os.path.normpath(os.path.join(os.path.dirname(path), name)) if name else path
                    if not os.path.exists(dst):
                        bad.append("%s:%d no such file: %s" % (rel, n, link))
                    elif frag and dst.endswith(".md") and frag not in anchors(read(dst)):
                        bad.append("%s:%d no such heading: %s" % (rel, n, link))
        self.assertGreater(seen, 0, "no relative link found: the link pattern is broken")
        self.assertEqual(bad, [], "\n" + "\n".join(bad))

    def test_anchor_slugs(self):
        self.assertEqual(anchors("# Keys (`config.local.json`)\n## \uc774\uc0c1\ud560 \ub54c\n## A\n## A\n```\n# no\n```"),
                         {"keys-configlocaljson", "\uc774\uc0c1\ud560-\ub54c", "a", "a-1"})

    def test_user_doc_shell_blocks_paste_into_zsh(self):
        files = user_docs()
        if files is None:
            self.skipTest("not a git checkout")
        self.assertIn("README.md", files)
        self.assertIn("docs/GETTING-STARTED.ko.md", files)
        bad, seen = [], 0
        for rel in files:
            path = os.path.join(ROOT, rel)
            if not os.path.isfile(path):
                continue
            with open(path, encoding="utf-8") as f:
                for n, line in shell_lines(f.read()):
                    seen += 1
                    why = problem(line)
                    if why:
                        bad.append("%s:%d %s" % (rel, n, why))
        self.assertGreater(seen, 0, "no shell block found: the fence parser is broken")
        self.assertEqual(bad, [], "\n" + "\n".join(bad))

    def test_problem_lines(self):
        for line in ("git clone URL ~/x      # any folder works", "# whole line", "  # indented", "a;# b"):
            self.assertEqual(problem(line), WHY_HASH, line)
        self.assertEqual(problem("chouette setup-claude [--mailbox-mcp DIR]"), WHY_GLOB)

    def test_allowed_lines(self):
        for line in ("open http://127.0.0.1:8799/#tok", "echo 'a # b' \"c # d\"", "echo a#b \\# c", "[ -f x ] && ls",
                     "[[ -f x ]] || ls", "for f in web/*.js; do node --check \"$f\"; done", "launchctl print gui/$(id -u)/x"):
            self.assertIsNone(problem(line), line)

    def test_only_shell_blocks_are_read(self):
        text = "\n".join(["```yaml", "a: 1  # kept", "```", "- item", "  ```sh", "  ls # no", "  ```", "# Heading",
                          "```", "ls", "```", "````md", "```", "# inner", "````"])
        self.assertEqual(shell_lines(text), [(6, "  ls # no"), (10, "ls")])


if __name__ == "__main__":
    unittest.main()
