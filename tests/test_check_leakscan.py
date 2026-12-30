"""scripts/leakscan.py matcher: identifiers, home paths, UUIDs, secrets, allow marker, binary skip, .distignore."""
import importlib.util
import os
import shutil
import subprocess
import tempfile
import unittest

from tests._fs import rmtree_force

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_spec = importlib.util.spec_from_file_location("leakscan", os.path.join(ROOT, "scripts", "leakscan.py"))
L = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(L)

IDS = L.identifiers("Kim Tester/Platform Team/CL", "kim.tester@acmecorp.example", "kimt")
UID = "12345678-9abc-4def-8123-456789abcdef"


def kinds(rel, text):
    return [h[2] for h in L.scan_text(rel, text, IDS)]


class Matcher(unittest.TestCase):
    def test_identifiers(self):
        self.assertEqual(kinds("a.py", "by Kim Tester\n"), ["ident"])
        self.assertEqual(kinds("a.py", "mail KIM.TESTER@x\n"), ["ident"])
        self.assertEqual(kinds("a.py", "host acmecorp.io\n"), ["ident"])
        self.assertEqual(kinds("a.py", "who: kimt\n"), ["ident"])
        self.assertEqual(kinds("a.py", "kimtx acmecorpish CL\n"), [])   # word-bounded; short parts ignored

    def _idents(self, glob, local, user="kimt", listed=None):
        """git_idents() in a temp repo with the given global/local (name, email); never reads live config."""
        d = tempfile.mkdtemp()
        try:
            g = os.path.join(d, "global.cfg")
            with open(g, "w", encoding="utf-8") as f:
                f.write("[user]\n\tname = %s\n\temail = %s\n" % glob if glob else "")
            subprocess.run(["git", "init", "-q", d], check=True)
            if local:
                subprocess.run(["git", "-C", d, "config", "user.name", local[0]], check=True)
                subprocess.run(["git", "-C", d, "config", "user.email", local[1]], check=True)
            if listed:
                subprocess.run(["git", "-C", d, "config", "--add", "leakscan.ident", listed], check=True)
                os.makedirs(os.path.join(d, "tests"))
                with open(os.path.join(d, "tests", ".private-deny"), "w", encoding="utf-8") as f:
                    f.write("runner\n")
            env = {"GIT_CONFIG_GLOBAL": g, "GIT_CONFIG_NOSYSTEM": "1", "USER": user}
            old = {k: os.environ.get(k) for k in env}
            os.environ.update(env)
            try:
                ids = L.git_idents(d)
            finally:
                for k, v in old.items():
                    os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)
            hit = lambda t: [h[2] for h in L.scan_text("a.py", t, ids)]  # noqa: E731
            hit.ids = ids
            return hit
        finally:
            rmtree_force(d)

    PRIV = ("Kim Tester/Platform Team/CL", "kim.tester@acmecorp.example")
    PUB = ("nickpub", "nickpub@mailhost.example")

    def test_local_public_identity_not_a_leak(self):
        hit = self._idents(self.PRIV, self.PUB)
        self.assertEqual(hit("by Kim Tester\n"), ["ident"])        # private global identity still caught
        self.assertEqual(hit("Copyright nickpub\n"), [])            # public repo-local author allowed

    def test_no_global_identity_keeps_local_private(self):
        hit = self._idents(None, self.PRIV)
        self.assertEqual(hit("by Kim Tester\n"), ["ident"])

    def test_same_identity_local_and_global_stays_private(self):
        hit = self._idents(self.PRIV, self.PRIV)
        self.assertEqual(hit("by Kim Tester\n"), ["ident"])
        self.assertEqual(hit("host acmecorp.io\n"), ["ident"])

    ORDINARY = "users noreply github dev Dev admin root ubuntu runner\n"

    def test_ordinary_identity_words_are_not_leaks(self):
        # A fork's identity: GitHub noreply, a role mailbox, a cloud image's login.
        for glob, user in ((("octofork", "123+octofork@users.noreply.github.com"), "root"),
                           (("Dev", "dev@acmecorp.example"), "dev"), (("Ubuntu", "ubuntu@github.example"), "ubuntu")):
            for g, loc in ((glob, None), (None, glob)):
                self.assertEqual(self._idents(g, loc, user)(self.ORDINARY), [], (g, loc))

    def test_company_domain_and_real_login_still_hit(self):
        hit = self._idents(("Dev", "dev@acmecorp.example"), None, "kimt")
        self.assertEqual(hit("host acmecorp.io\n"), ["ident"])
        self.assertEqual(hit("who: kimt\n"), ["ident"])
        self.assertEqual(self._idents(("octofork", "123+octofork@users.noreply.github.com"), None)("by octofork\n"), ["ident"])

    def test_address_of_ordinary_or_short_parts_is_caught_whole(self):
        for mail in ("admin@gmail.com", "me@gmail.com"):
            for g, loc in ((("Dev", mail), None), (None, ("Dev", mail)), (("Dev", mail), self.PUB)):
                hit = self._idents(g, loc, "dev")
                self.assertEqual(hit("mail <%s>.\n" % mail.upper()), ["ident"], (mail, g, loc))
                self.assertEqual(hit("x%s admin me gmail %sx\n" % (mail, mail)), [], (mail, g, loc))

    def test_noreply_or_public_address_is_not_added(self):
        for mail in ("dev@users.noreply.github.com", "me@users.noreply.github.com"):
            self.assertEqual(self._idents(("Dev", mail), None, "dev")("<%s>\n" % mail), [], mail)
        # The repo-local author address stays public, whether the global one is another, missing or the same.
        for glob in (("Dev", "me@outlook.example"), ("Dev", ""), ("Root", "admin@gmail.com")):
            self.assertEqual(self._idents(glob, ("Dev", "admin@gmail.com"), "dev")("<admin@gmail.com>\n"), [], glob)

    def test_real_identity_list_is_unchanged(self):
        for loc in (None, self.PUB):
            got = [rx.pattern for rx in self._idents(self.PRIV, loc).ids]
            self.assertEqual(got, [rx.pattern for rx in IDS])

    def test_a_listed_ordinary_word_still_hits(self):
        hit = self._idents(("Dev", "dev@acmecorp.example"), None, "dev", listed="dev")
        self.assertEqual(hit("the dev branch\n"), ["ident"])   # leakscan.ident
        self.assertEqual(hit("a runner\n"), ["ident"])         # tests/.private-deny

    def _config_words(self, out):
        """config_words() with L._git patched: `out` is the config stdout, or an exception to raise."""
        calls, old = [], L._git

        def fake(root, *args):
            calls.append(args)
            if isinstance(out, Exception):
                raise out
            return out
        L._git = fake
        try:
            ids = L.config_words("/nowhere")
        finally:
            L._git = old
        return calls, lambda t: [h[2] for h in L.scan_text("a.py", t, ids)]

    def test_config_idents_matched_case_insensitive(self):
        calls, hit = self._config_words("acme-internal\n\n  \nWidgetCo\n")
        self.assertEqual(calls, [("config", "--get-all", "leakscan.ident")])
        self.assertEqual(hit("see ACME-Internal repo\n"), ["ident"])
        self.assertEqual(hit("by widgetco\n"), ["ident"])
        self.assertEqual(hit("acme-internalx widgetcorp\n"), [])   # word-bounded literal

    def test_config_idents_missing_key_is_empty(self):
        _, hit = self._config_words(subprocess.CalledProcessError(1, ["git"]))
        self.assertEqual(hit("acme-internal\n"), [])

    def test_homedir(self):
        self.assertEqual(kinds("a.py", 'p = "/Users/zed/x"\n'), ["homedir"])  # leakscan: allow
        self.assertEqual(kinds("a.py", 'p = "/Users/x/proj" or "/Users/demo"\n'), [])

    def test_uuid_outside_fixtures(self):
        self.assertEqual(kinds("chouette/x.py", "sid=" + UID + "\n"), ["uuid"])
        self.assertEqual(kinds("tests/test_x.py", "sid=" + UID + "\n"), [])
        self.assertEqual(kinds("chouette/demo_data.py", UID + "\n"), [])

    def test_secrets(self):
        self.assertEqual(kinds("a.py", "k = 'ghp_" + "A" * 20 + "'\n"), ["token"])
        self.assertEqual(kinds("a.py", "-----BEGIN RSA PRIVATE KEY-----\n"), ["private-key"])
        self.assertEqual(kinds("a.py", "API_TOKEN=" + "a1B2" * 8 + "\n"), ["named-secret"])
        self.assertEqual(kinds("a.py", "task-notification token = get_token()\n"), [])
        self.assertEqual(kinds("tests/test_r.py", "sk-ant-" + "x" * 20 + "\n"), [])   # fixture secret

    def test_allow_marker(self):
        self.assertEqual(kinds("a.py", "Kim Tester  # leakscan: allow\n"), [])

    def test_line_numbers(self):
        hits = L.scan_text("a.md", "ok\nok\n/Users/zed\n", IDS)  # leakscan: allow
        self.assertEqual([(h[0], h[1]) for h in hits], [("a.md", 3)])


class Files(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="leakscan-")
        self.addCleanup(rmtree_force, self.d)

    def w(self, rel, data):
        p = os.path.join(self.d, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "wb") as f:
            f.write(data)

    def test_binary_skipped(self):
        self.w("img.bin", b"\x89PNG\0\0 Kim Tester")
        self.w("t.txt", b"Kim Tester\n")
        self.assertEqual(L.scan_file(self.d, "img.bin", IDS), [])
        self.assertEqual(len(L.scan_file(self.d, "t.txt", IDS)), 1)

    def test_shipped_honours_distignore(self):
        if shutil.which("git") is None:
            self.skipTest("no git")
        self.w(".distignore", b"secret/\n*.log\nNOTES-*\n")
        for rel in ("a.py", "secret/b.py", "x.log", "NOTES-1.md", "docs/c.md"):
            self.w(rel, b"x\n")
        env = dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_SYSTEM=os.devnull)
        subprocess.run(["git", "init", "-q", self.d], check=True, env=env)
        subprocess.run(["git", "-C", self.d, "add", "-A"], check=True, env=env)
        self.assertEqual(sorted(L.shipped(self.d)), [".distignore", "a.py", "docs/c.md"])


if __name__ == "__main__":
    unittest.main()


class PrePush(unittest.TestCase):
    """--pre-push: outgoing commits' added lines, messages and e-mails (temp repo, no live config)."""

    def test_push_ranges(self):
        z = L.ZERO
        self.assertEqual(L.push_ranges(["r a1 r b2", "r %s r b2" % z, "r a1 r %s" % z, "junk"]),
                         [["b2..a1"], ["a1", "--not", "--remotes"]])

    def test_added_lines(self):
        d = "+++ b/x.py\n@@ -1,0 +5,2 @@\n+one\n+two\n+++ /dev/null\n@@ -1 +0,0 @@\n+gone\n"
        self.assertEqual(L.added_lines(d), [("x.py", 5, "one"), ("x.py", 6, "two")])

    def test_scan_push_sees_removed_secret_message_and_distignore(self):
        d = tempfile.mkdtemp()
        self.addCleanup(rmtree_force, d)
        env = dict(os.environ, GIT_CONFIG_GLOBAL=os.path.join(d, "none"), GIT_CONFIG_NOSYSTEM="1")
        g = lambda *a: subprocess.run(["git", "-C", d] + list(a), check=True, capture_output=True, env=env, text=True, encoding="utf-8").stdout
        g("init", "-q"); g("config", "user.name", "nickpub"); g("config", "user.email", "nickpub@mailhost.example")
        w = lambda rel, t: open(os.path.join(d, rel), "w", encoding="utf-8").write(t)
        w(".distignore", "local.txt\n"); g("add", "."); g("commit", "-qm", "base")
        base = g("rev-parse", "HEAD").strip()
        w("a.py", "k = 'ghp_" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q7r8'\n")
        w("local.txt", "by Kim Tester\n")
        g("add", "."); g("commit", "-qm", "add for Kim Tester")
        g("rm", "-q", "a.py"); g("commit", "-qm", "remove")
        shas, hits = L.scan_push(d, [[base + "..HEAD"]], IDS)
        self.assertEqual(len(shas), 2)
        kinds_ = sorted((h[0].split(":", 1)[1], h[2]) for h in hits)
        self.assertEqual(kinds_, [("a.py", "token"), ("meta", "ident")])   # local.txt excluded by .distignore
