"""Shared test loader: import chat_server once by path without running main().

main() sits behind `if __name__ == "__main__"`, so loading it as a module starts no
background threads and does not touch the running server.
"""
import importlib
import importlib.util
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_MOD = None
# Data dir, CODEX_HOME and CHOUETTE_HOOK_NO_PID are pinned by the package bootstrap (tests/__init__.py).
from tests import DATA_TMP  # noqa: E402,F401
# Tests call these two real root()s (test_codex, test_first_run); a pinned CODEX_HOME and Gemini `_real_home` keep them off the live folder.
REAL_ROOT = ("codex", "gemini")


def load():
    """Return the chat_server module, loaded once per process."""
    global _MOD
    if _MOD is None:
        if ROOT not in sys.path:
            sys.path.insert(0, ROOT)
        spec = importlib.util.spec_from_file_location("cs", os.path.join(ROOT, "chat_server.py"))
        mod = importlib.util.module_from_spec(spec)
        sys.modules["cs"] = mod
        spec.loader.exec_module(mod)
        _MOD = mod
        # ⚠ext_rows() saves the registry: without this a test's fake row lands in the live ext-sessions.json.
        ext = importlib.import_module("chouette.ext_store")   # owner of the path globals and their writers
        tmp = tempfile.mkdtemp(prefix="chouette-test-")
        ext.EXT_FILE = os.path.join(tmp, "ext-sessions.json")
        ext.EXT_RUNS_FILE = os.path.join(tmp, "ext-runs.json")
        ext.EXT_HOOKTOK_FILE = os.path.join(tmp, "ext-hooktok.json")
        # ⚠The rail joins file owners (git_rail._rail_owners -> file_owner.index): without this it scans live transcripts.
        importlib.import_module("chouette.file_owner").CLAUDE_PROJECTS = os.path.join(tmp, "no-projects")
        # ⚠Managed settings live outside every patched root: without this the machine's own system file is read.
        importlib.import_module("chouette.hook_managed").SYS_DIR = os.path.join(tmp, "no-managed")
        # ⚠Every session row reads this for its auto-compact window: without it a row's % depends on the machine's settings.
        importlib.import_module("chouette.compact_eta").SETTINGS_FILE = os.path.join(tmp, "no-settings.json")
        # ⚠The project list asks the commit index, which scans live transcripts: no feed here, and no live root either.
        importlib.import_module("chouette.pipeline_projects").FEEDS.clear()
        importlib.import_module("chouette.commit_link").CL_ROOT = os.path.join(tmp, "no-projects")
        # ⚠Quota/burn writers: an unstubbed path once wrote a fake plan cut into the live burn-hist-cache.json.
        importlib.import_module("chouette.burn_hist").HIST_CACHE = os.path.join(tmp, "burn-hist-cache.json")
        importlib.import_module("chouette.burn").QB_LIM_CACHE = os.path.join(tmp, "qb-lim-cache.json")
        q = importlib.import_module("chouette.quota")
        q.QUOTA_CACHE = os.path.join(tmp, "quota-cache.json")
        ql = importlib.import_module("chouette.quota_local")   # owner of the OMC paths and their writer
        ql.OMC_CACHE = os.path.join(tmp, "omc-usage-cache.json")
        ql.OMC_CACHE5 = os.path.join(tmp, "omc-usage-cache-anthropic.json")
        # ⚠~/.claude.json readers (account/plan scope, context sources): unredirected, a test that reaches
        # _cc_scope or ctxsrc without its own patch reads the live file. A missing file = signed-out defaults.
        ql.CLAUDE_CONF = os.path.join(tmp, "no-claude.json")
        importlib.import_module("chouette.ctxsrc").CLAUDE_JSON = os.path.join(tmp, "no-claude.json")
        importlib.import_module("chouette.otel").OTEL_TDAY_FILE = os.path.join(tmp, "otel-tools.json")
        importlib.import_module("chouette.otel_cache").OC_FILE = os.path.join(tmp, "otel-cache.json")
        importlib.import_module("chouette.otel_hooks").OH_FILE = os.path.join(tmp, "otel-hooks.json")
        importlib.import_module("chouette.otel_acct").OA_FILE = os.path.join(tmp, "otel-acct.json")
        # ⚠`from chouette.x import PATH` copies the value at import (burn, burn_week, burn_hist read QUOTA_LOG):
        # redirect the owner and every copy, or tests that leave a reader unpatched read the live file.
        _redirect_copies("chouette.quota", "QUOTA_LOG", os.path.join(tmp, "quota-log.jsonl"))
        _redirect_copies("chouette.transcript", "CLAUDE_PROJECTS", os.path.join(tmp, "no-projects"))
        # ⚠Extra account roots: without this `~/.claude-*` in the live home would be scanned.
        cr = importlib.import_module("chouette.claude_roots")
        cr.SCAN_HOME = os.path.join(tmp, "no-home")
        cr.ACCT_DIR = os.path.join(tmp, "no-acct")   # acct_of: never the live per-session account records
        cr._ACCT_MEMO.clear()
        importlib.import_module("chouette.quota_roots").USER_HOME = os.path.join(tmp, "no-home")
        # ⚠Every registered CLI module: without this the live record folders (~/.cursor, ~/.pi, a new adapter's) are scanned.
        os.environ.pop("GEMINI_CLI_HOME", None)
        real = importlib.import_module("chouette.ident")._real_home
        live = real()   # only the live home is swapped: a test's own sandbox home still reaches Gemini root()
        importlib.import_module("chouette.plat_gemini")._real_home = \
            lambda: os.path.join(tmp, "no-home") if real() == live else real()
        pres = importlib.import_module("chouette.ext_presence").PRES_MODS
        for m in list(ext.PLAT_MODS.values()) + list(pres.values()):
            if m.PLAT not in REAL_ROOT:
                m.root = lambda: os.path.join(tmp, "no-home")
        # ⚠Written-repo scans: a fixed clock, and the cold scan runs in the caller instead of a background thread.
        wr = importlib.import_module("chouette.write_repos")
        from tests._clock import NOW as clock_now
        wr._now = lambda: clock_now
        wr._WR_BG.spawn = importlib.import_module("chouette.memo").run_inline
    return _MOD


def _redirect_copies(owner, name, new):
    """Set owner.NAME and every chouette.* module's NAME that still holds the owner's live value to `new`."""
    live = getattr(importlib.import_module(owner), name)
    for mn, m in list(sys.modules.items()):
        if (mn == owner or mn.startswith("chouette.")) and m is not None and getattr(m, name, None) == live:
            setattr(m, name, new)


_JS_ALL = None
_JS_FN = {}


def js_all():
    """All web/js/*.js joined in name order - the same order `_load_page` uses."""
    # Memoised per process: re-reading web/js on every js_fn call nearly doubled the suite time.
    global _JS_ALL
    if _JS_ALL is None:
        import glob
        out = []
        for p in sorted(glob.glob(os.path.join(ROOT, "web", "js", "*.js"))):
            with open(p, encoding="utf-8", newline="") as fh:
                out.append(fh.read())
        _JS_ALL = "".join(out)
    return _JS_ALL


def js_fn(name):
    """Top-level `function name(...)` or `async function name(...)` source, found by name across all web/js files.
    ⚠Looked up by name, not file, so splitting a JS file does not break the test."""
    if name in _JS_FN:
        return _JS_FN[name]
    import re
    src = js_all()
    head = r"^(?:async )?function " + name + r"\("
    m = re.search(head + r".*$", src, re.M)
    if m is None:
        raise LookupError("web/js: no top-level function " + name)
    if m.group(0).count("{") == m.group(0).count("}"):   # one-liner
        out = m.group(0)
    else:
        out = re.compile(head + r".*?^}", re.S | re.M).search(src, m.start()).group(0)
    _JS_FN[name] = out
    return out


def chouette(name):
    """Return chouette.<name> (after chat_server is loaded, so shared state is wired)."""
    load()
    return importlib.import_module("chouette." + name)
