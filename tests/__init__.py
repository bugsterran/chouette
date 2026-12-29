"""Test package bootstrap: pin the host locale that leaks into child processes.

⚠Node >= 21 exposes navigator.language from LC_ALL / LC_MESSAGES / LANG (none set -> 'en-US'), and web/js/05-i18n.js
picks the UI language from it when nothing is saved. JS tests expect the 'ko' default, so they passed or failed with the
caller's shell (28 failures under `env -i`, or any en_* locale). Every tests.* module imports this package first, so
pinning here covers tests/run.sh, run_parallel.py groups and single-file runs alike; tests that need 'en' set it
explicitly (mbLang / LANG inside the node source).
"""
import os
import tempfile

for _k in ("LC_ALL", "LC_MESSAGES"):
    os.environ.pop(_k, None)
os.environ["LANG"] = "ko_KR.UTF-8"

# ⚠Git gives a commit hook GIT_INDEX_FILE=.git/index (in a linked worktree also GIT_DIR = the real repo), and the gate runs
# the tests from that hook: `worktree add` in a temp repo failed, and a GIT_DIR would point a test's git at the real repo.
# ⇒ Drop what `git rev-parse --local-env-vars` lists; a test that needs one sets it itself.
for _k in ("GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_CONFIG", "GIT_CONFIG_PARAMETERS", "GIT_CONFIG_COUNT", "GIT_OBJECT_DIRECTORY",
           "GIT_DIR", "GIT_WORK_TREE", "GIT_IMPLICIT_WORK_TREE", "GIT_GRAFT_FILE", "GIT_INDEX_FILE", "GIT_NO_REPLACE_OBJECTS",
           "GIT_REPLACE_REF_BASE", "GIT_PREFIX", "GIT_SHALLOW_FILE", "GIT_COMMON_DIR"):
    os.environ.pop(_k, None)

# ⚠Isolation env lives here, not only in tests/_load.py: a test module doing `from chouette import x` before
# `from tests._load import ...` froze chouette.config.DATA_DIR on the live ~/.mailbox-mcp for its whole process,
# and ext_store._ext_load() then read the live ext-sessions.json at import.
# ⚠Never the live ~/.codex: Codex scans (chouette/plat_codex.py) read CODEX_HOME at call time.
# ⚠Keep this outside the repo: a stray write under tests/ once turned it into a live Codex home.
os.environ["CODEX_HOME"] = os.path.join(os.devnull, "no-codex-home")
# ⚠No live processes: ext_hook.build() would otherwise walk real parents with `ps` (tests that need it fake `_ps`).
os.environ["CHOUETTE_HOOK_NO_PID"] = "1"
# ⚠DATA_DIR and every path built from it (BUS, CARDS, rooms.json, ...) are copied by value into many modules,
# so only the env var set before any chouette import reaches them all.
DATA_TMP = tempfile.mkdtemp(prefix="chouette-data-")
os.environ["MAILBOX_DIR"] = DATA_TMP
with open(os.path.join(DATA_TMP, "config.local.json"), "w", encoding="utf-8") as _f:
    _f.write("{}\n")   # empty config = defaults, without the «not found» warning

# ⚠No live machine probes in any test process: a background sessions refresh once ran a real `ps`, its rows stayed in
# live_probe's module cache and a later test in the same parallel group read them (srvLoad.top became a live dict).
# Stubbing per test missed every path nobody thought to stub, so the refusal sits on subprocess.run itself.
# ⇒ The commands below raise FileNotFoundError (the «tool not installed» path every caller already handles).
# Tests that exercise a probe fake `subprocess` or `_ps_snap` on the module under test, which bypasses this.
import subprocess as _sp  # noqa: E402

_LIVE_PROBES = frozenset(("ps", "pgrep", "lsof", "sysctl", "security", "osascript", "open", "claude"))
_real_run = _sp.run


class LiveProbeBlocked(FileNotFoundError):
    """A test reached a live process/system probe that it did not fake."""


def _guarded_run(*a, **k):
    argv = a[0] if a else k.get("args")
    head = argv if isinstance(argv, str) else (argv[0] if argv else "")
    if not k.get("shell") and os.path.basename(os.fsdecode(head)) in _LIVE_PROBES:
        raise LiveProbeBlocked("live probe blocked in tests: %s" % os.path.basename(os.fsdecode(head)))
    return _real_run(*a, **k)


_sp.run = _guarded_run
