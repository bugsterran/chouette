#!/usr/bin/python3
"""Build plugin/ (Claude Code plugin) + .claude-plugin/marketplace.json from an explicit allow-list.

Usage: build_plugin.py [--check | --version-check]   (--check: exit 1 if plugin/ or the marketplace file is out of date;
  --version-check: exit 1 if plugin/ changed since the last release tag v* while VERSION still equals the tag's;
  also exit 1 when no tag is reachable or the clone is shallow — release audit, CI on tag push)
⚠The plugin source is plugin/, never the repo root: the repo root holds live data (bus.jsonl, identity.json ...)
that would be copied into every user's plugin cache.
Copies are byte-for-byte; manifests are generated here. Deterministic (no clock), stdlib only, Python 3.9.
"""
import json
import os
import re
import shutil
import sys

USAGE = "Usage: build_plugin.py [--check | --version-check]   (no argument: rebuild plugin/ and the marketplace file)"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "plugin")
MARKET = os.path.join(ROOT, ".claude-plugin", "marketplace.json")

NAME = "chouette"   # plugin + marketplace name (public)
MCP_NAME = "chouette"   # tools are mcp__chouette__* in configs and hooks
VERSION = "0.9.23"
AUTHOR = "bugsterran"
DESC = ("Chouette for Claude Code: mailbox invites and stop-hook relay, pipeline brief, shared-file edit notice, "
        "pipeline stage marks and hand-offs, and the Chouette MCP server (one write tool: To-do labels). "
        "Needs the local Chouette viewer.")

# Old plugin name -> current: Claude Code rewrites `enabledPlugins` (<old>@<mk> -> <new>@<mk>) on load and installs the
# new entry at the next session start. Without it an existing `sidereus@sidereus` install fails to load after a
# marketplace update («Plugin sidereus not found in marketplace»), so its hooks stop. The local marketplace key keeps
# the name it was added under, so no re-add is needed. Measured on Claude Code 2.1.353 (directory marketplace).
RENAMES = {"sidereus": NAME}

# Hand-written second plugin (plugins/orbit/): listed in the marketplace only, never copied by this build.
FA_ENTRY = {"name": "orbit", "source": "./plugins/orbit",
            "description": "Pick a Claude Code config folder (CLAUDE_CONFIG_DIR) per project folder; never copies "
                           "or swaps credentials."}

# Repo file -> same relative path inside plugin/. mailbox_config.py sits at the plugin root because
# hooks/invite_notice.py and mcp/chouette_mcp.py import it from their parent folder.
COPY = ("LICENSE", "mailbox_config.py", "mcp/chouette_mcp.py",
        "hooks/invite_notice.py", "hooks/mailbox_stop.py", "hooks/mailbox_wake.py", "hooks/mail_wait.py",
        "hooks/pipelines_brief.py", "hooks/subagent_brief.py",
        "hooks/file_peers_notice.py", "hooks/pl_mark.py", "hooks/pl_flow.py",
        "hooks/plf_base.py", "hooks/plf_store.py", "hooks/plf_stage.py", "hooks/plf_judge.py", "hooks/plf_ledger.py",
        "hooks/plf_form.py", "hooks/plf_order.py", "hooks/plf_strict.py", "hooks/plf_none.py", "hooks/pl_guard.py",
        "hooks/perm_mark.py", "hooks/compact_mark.py", "hooks/ev_hook.py", "hooks/evf_shell.py",
        "hooks/evf_cmd.py", "hooks/evf_sum.py", "hooks/evf_code.py", "hooks/evf_gate.py", "hooks/evf_store.py", "hooks/now_mark.py",
        "hooks/perm_approve.py", "hooks/p256.py", "hooks/pyrun.sh")

# Source of the hook set: `chouette_cli.py setup-claude` prints plugin/hooks/hooks.json with the clone's real paths.
# (event, matcher or None, script, timeout s)
HOOKS = (("SessionStart", None, "invite_notice.py", 10),
         ("SessionStart", None, "pipelines_brief.py", 5),
         ("UserPromptSubmit", None, "invite_notice.py", 10),
         ("UserPromptSubmit", None, "pipelines_brief.py", 5),
         ("SubagentStart", None, "subagent_brief.py", 5),
         ("Stop", None, "mailbox_stop.py", 5),
         # asyncRewake: runs in the background after each turn; exit 2 wakes the idle session (no Monitor needed).
         ("Stop", None, "mailbox_wake.py", 6 * 3600 + 120, {"asyncRewake": True}),
         # /clear and resume kill the previous waiter; without this the session is deaf to mail until its first turn ends.
         ("SessionStart", "clear|resume", "mailbox_wake.py", 6 * 3600 + 120, {"asyncRewake": True}),
         ("PreToolUse", "Edit|Write|MultiEdit|NotebookEdit", "file_peers_notice.py", 2),
         ("PreToolUse", "Task|Agent|SendMessage", "pl_mark.py", 5),
         ("PreToolUse", "Bash", "pl_mark.py", 5),
         ("PreToolUse", "Task|Agent|SendMessage", "pl_flow.py", 5),
         ("PreToolUse", "Bash", "pl_flow.py", 5),
         ("PreToolUse", "Edit|Write|MultiEdit|NotebookEdit", "pl_flow.py", 5),   # first-edit [pl-none] reminder
         ("PostToolUse", "Task|Agent|SendMessage", "pl_flow.py", 5),
         ("Notification", "permission_prompt|elicitation_dialog", "perm_mark.py", 5),
         # «Compacting» row label: PreCompact writes the marker, PostCompact removes it.
         ("PreCompact", None, "compact_mark.py", 5),
         ("PostCompact", None, "compact_mark.py", 5),
         # Harness evidence: test/build/check/lint Bash runs -> evidence.jsonl rows (metadata only).
         ("PreToolUse", "Bash", "ev_hook.py", 3),
         ("PostToolUse", "Bash", "ev_hook.py", 3),
         ("PostToolUseFailure", "Bash", "ev_hook.py", 3),
         # «now» line of a session row: every tool call, so no matcher (label rules in hooks/now_mark.py).
         ("PreToolUse", None, "now_mark.py", 2),
         ("PostToolUse", None, "now_mark.py", 2),
         ("PostToolUseFailure", None, "now_mark.py", 2),
         # Opt-in «Approvals»: silent unless features.approve and a passkey; exits on its own when the terminal answers.
         ("PermissionRequest", None, "perm_approve.py", 600))


def _json(obj):
    return (json.dumps(obj, indent=2, ensure_ascii=False) + "\n").encode("utf-8")


def _license_id():
    with open(os.path.join(ROOT, "LICENSE"), encoding="utf-8") as f:
        head = f.readline().strip()
    return "MIT" if head == "MIT License" else "SEE LICENSE"


def hooks_json():
    ev = {}
    for event, matcher, script, timeout, *extra in HOOKS:
        # ⚠${CLAUDE_PLUGIN_ROOT} stays quoted: the plugin cache path may contain spaces.
        # pyrun.sh picks a real Python on Windows (python3 there may be the Store stub); elsewhere it execs python3.
        cmd = {"type": "command", "command": 'sh "${CLAUDE_PLUGIN_ROOT}/hooks/pyrun.sh" "${CLAUDE_PLUGIN_ROOT}/hooks/%s"'
               % script, "timeout": timeout}
        cmd.update(extra[0] if extra else {})
        groups = ev.setdefault(event, [])
        grp = next((g for g in groups if g.get("matcher") == matcher), None)
        if grp is None:
            grp = {"matcher": matcher} if matcher else {}
            grp["hooks"] = []
            groups.append(grp)
        grp["hooks"].append(cmd)
    return {"hooks": ev}


def expected():
    """{path relative to ROOT: bytes} for every file the build owns."""
    out = {}
    for rel in COPY:
        with open(os.path.join(ROOT, rel), "rb") as f:
            out["plugin/" + rel] = f.read()
    out["plugin/.claude-plugin/plugin.json"] = _json({
        "name": NAME, "version": VERSION, "description": DESC,
        "author": {"name": AUTHOR}, "license": _license_id()})
    out["plugin/hooks/hooks.json"] = _json(hooks_json())
    # ⚠MCP stdio is spawned with no shell, so pyrun.sh cannot pick the Python here; on Windows `python3` is the Store
    # alias (exit 49) and the user sets CHOUETTE_PYTHON=py. `${VAR:-default}` verified on Claude Code 2.1.302.
    out["plugin/.mcp.json"] = _json({"mcpServers": {MCP_NAME: {
        "command": "${CHOUETTE_PYTHON:-python3}", "args": ["${CLAUDE_PLUGIN_ROOT}/mcp/chouette_mcp.py"]}}})
    out[".claude-plugin/marketplace.json"] = _json({
        "name": NAME, "owner": {"name": AUTHOR},
        "metadata": {"description": "Chouette: local session control viewer for Claude Code."},
        "renames": RENAMES,
        "plugins": [{"name": NAME, "source": "./plugin", "description": DESC}, FA_ENTRY]})
    return out


def plugin_files():
    """Relative (to ROOT) paths currently under plugin/, ignoring __pycache__."""
    got = []
    for d, dirs, files in os.walk(OUT):
        dirs[:] = [x for x in dirs if x != "__pycache__"]
        got += [os.path.relpath(os.path.join(d, f), ROOT).replace(os.sep, "/") for f in files]   # keys of expected() use "/"
    return sorted(got)


def stale():
    """Paths that differ from what build() would write (missing, changed or not allow-listed)."""
    exp = expected()
    bad = [p for p in plugin_files() if p not in exp]
    for rel, data in exp.items():
        p = os.path.join(ROOT, rel)
        try:
            with open(p, "rb") as f:
                same = f.read() == data
        except OSError:
            same = False
        if not same:
            bad.append(rel)
    return sorted(bad)


def build():
    exp = expected()
    if os.path.isdir(OUT):
        shutil.rmtree(OUT)   # generated folder only; nothing else is removed
    for rel, data in sorted(exp.items()):
        p = os.path.join(ROOT, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "wb") as f:
            f.write(data)
        if rel.endswith((".py", ".sh")):
            shutil.copymode(os.path.join(ROOT, rel[len("plugin/"):]), p)
    return sorted(exp)


def _version_of(text):
    m = re.search(r'^VERSION = "([^"]+)"', text or "", re.M)
    return m.group(1) if m else None


def unbumped():
    """(problem, commits): problem = why the check cannot decide (None when it could); commits = plugin/ commits since
    the last release tag while VERSION still equals the tag's (empty = ok).
    ⚠Claude Code caches a plugin per version: without a bump, `plugin update` keeps the old hooks.
    ⚠Unknown is not ok: no reachable tag, a shallow clone or an unreadable VERSION is a problem, never a pass."""
    import subprocess

    def git(*a):
        r = subprocess.run(("git", "-C", ROOT) + a, capture_output=True, text=True)
        return r.stdout if r.returncode == 0 else None
    if (git("rev-parse", "--is-shallow-repository") or "").strip() != "false":
        return "shallow clone or not a git repo: fetch full history and tags (fetch-depth: 0)", []

    def last_tag(rev):
        return (git("describe", "--tags", "--abbrev=0", "--match", "v[0-9]*", rev) or "").strip()
    tag = last_tag("HEAD")
    # HEAD is the release being cut (CI on tag push): compare with the release before it.
    if tag and (git("rev-parse", tag + "^{commit}") or "").strip() == (git("rev-parse", "HEAD") or "").strip():
        tag = last_tag("HEAD^") if git("rev-parse", "-q", "--verify", "HEAD^") is not None else ""
    if not tag:
        return "no release tag v* reachable from HEAD (fetch tags)", []
    old = _version_of(git("show", tag + ":scripts/build_plugin.py"))
    try:
        with open(os.path.join(ROOT, "scripts", "build_plugin.py"), encoding="utf-8") as f:
            cur = _version_of(f.read())
    except OSError:
        cur = None
    if old is None or cur is None:
        return "VERSION unreadable (%s: %s, current: %s)" % (tag, old, cur), []
    log = git("log", "--oneline", tag + "..HEAD", "--", "plugin/")
    if log is None:
        return "git log %s..HEAD failed" % tag, []
    if cur != old:
        return None, []
    return None, ["%s (VERSION %s == %s)" % (c, cur, tag) for c in log.splitlines()]


def main(argv):
    if "-h" in argv or "--help" in argv:
        print(USAGE)
        return 0
    bad = [a for a in argv if a not in ("--check", "--version-check")]
    if bad:   # ⚠before any write: an ignored argument ran a full build
        print("unknown argument: %s\n%s" % (" ".join(bad), USAGE), file=sys.stderr)
        return 2
    if "--version-check" in argv:
        problem, bad = unbumped()
        if problem:
            print("version-check: cannot decide: " + problem)
            return 1
        for c in bad:
            print("plugin/ changed since the last release tag: " + c)
        print("%d commit(s) need a VERSION bump" % len(bad) if bad else "VERSION ok (%s)" % VERSION)
        return 1 if bad else 0
    if "--check" in argv:
        bad = stale()
        for p in bad:
            print("stale: " + p)
        return 1 if bad else 0
    for p in build():
        print("wrote " + p)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
