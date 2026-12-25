#!/usr/bin/python3
"""Replays the shell reader of the evidence hook (`hooks/evf_shell.py`) over real Claude Code transcripts.

usage: ev_replay.py [--days 14] [--exclude PATH ...] [--root DIR ...]

Prints how many test/build runs the hook would record, how many it misses and why, and how many recorded ones an
independent quote-stripping check cannot confirm (0 expected). Exit 0 = target met, 1 = not met, 2 = no runs found.
⚠Read-only, and it prints counts and tool names only: never a command, a path, output or conversation text.
⚠Reads live transcripts, so it is never part of `check.sh` or `tests/run.sh`; tests use fixtures.
"""
import argparse
import collections
import glob
import importlib.util
import json
import os
import re
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TARGET = 80   # percent of test runs recorded, with background runs counted as misses


def load_reader():
    spec = importlib.util.spec_from_file_location("evf_shell", os.path.join(ROOT, "hooks", "evf_shell.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.is_dir = lambda p: True   # work folders of old sessions are gone by now, but were there when the command ran
    return mod


# ---- independent check: no tokenizer, text is blanked with plain regexes. ⚠Do not share code with evf_shell.
_HEREDOC = re.compile(r"<<-?[ \t]*\\?(['\"]?)([\w.-]+)\1([^\n]*)\n(?:.*?\n)??[ \t]*\2(?=[ \t]*(?:\n|\)|$))", re.S)
_LINE_COMMENT = re.compile(r"(?m)^[ \t]*#[^\n]*")
_COMMENT = re.compile(r"(?<=[\s;])#[^\n]*")   # after quotes are blanked: sed scripts hold « #»
_QUOTED = re.compile(r"'([^']*)'|\"((?:[^\"\\]|\\.)*)\"", re.S)
_SUBST = re.compile(r"[$<>]\([^()]*\)|`[^`]*`")
_FD = re.compile(r"\d*>&\d?-?|&>>?")
_SPLIT = re.compile(r"&&|\|\||[;|&\n(){}]|(?:^|(?<=\s))(?:then|do|else|if|while|until|!)(?=\s)")
_PREFIX = re.compile(r"^(?:\s*(?:[A-Za-z_]\w*\+?=\S*|(?:\S*/)?(?:env|time|nohup|exec|command|nice|caffeinate|noglob|stdbuf|bash|sh)(?=\s)(?:\s+-u\s+\S+|\s+-\S+)*"
                     r"|g?timeout(?:\s+-\S+(?:\s+\d+\w?(?=\s+\d))?)*\s+\S+|(?:uv|poetry|pipenv|pdm|rye)\s+run(?:\s+-\S+)*)(?=\s))*\s*")
_KIND = {   # tool: pattern on the text after the tool name
    "gradle": r"(?:.*\s):?(?:[\w-]+:)*(?:test\w*|\w+Tests?|build|check)\b", "mvn": r"(?:.*\s)(?:\S+:)?(?:test|verify|integration-test)\b",
    "npm": r"(?:.*\s)(?:test|build|check|lint)\b|.*\s(?:vitest|jest|mocha|playwright)\b",
    "npx": r".*\s(?:\S*/)?(?:vitest|jest|mocha|playwright\s+test)\b",
    "python": r".*\s(?:-m\s*(?:pytest|unittest|py\.test|coverage\s+run)|\S*manage\.py\s+test|run\s.*(?:pytest|unittest)|\S*/pytest)\b",
    "node": r".*\s(?:--test\b|\S*(?:vitest|jest|mocha))", "go": r"(?:\s+-C\s+\S+)?\s+test\b",
    "cargo": r".*\s(?:test|build|nextest)\b", "pytest": r"", "vitest": r"", "jest": r"", "mocha": r"", "playwright": r"\s+test\b"}
_KIND = {k: re.compile(v) for k, v in _KIND.items()}
_ALIAS = {"gradlew": "gradle", "mvnw": "mvn", "mvnd": "mvn", "pnpm": "npm", "yarn": "npm", "bun": "npm", "bunx": "npx", "pnpx": "npx",
          "tsx": "node", "py.test": "pytest", "coverage": "python"}
_NOOP = re.compile(r"\s(?:--help|-h|--version|--list\S*|--collect-only|--co|--dry-run|--ui|--watch\S*|--no-run)(?=\s|$)"
                   r"|\s(?:test|build|check|lint)[\w:.-]*[:_-](?:watch|ui|dev|setup|install|server|serve|clean)(?=\s|$)")
_TEST = re.compile(r"[Tt]est|jest|mocha|playwright")


def _unquote(m):
    s = m.group(1) if m.group(1) is not None else m.group(2)
    return s if re.fullmatch(r"[\w./$~{}@:+=-]*", s) else "Q"   # one plain word may be a path; a phrase never is


def plain_runs(cmd):
    """[(tool, is a test)] found by blanking text. Rough on purpose: it only confirms or doubts `evf_shell.find`."""
    s = _LINE_COMMENT.sub("", _HEREDOC.sub(r"\3", cmd.replace("\\\n", " ")))
    s = _COMMENT.sub("", _QUOTED.sub(_unquote, s))
    for _ in range(4):
        s = _SUBST.sub("Q", s)
    out = []
    for part in _SPLIT.split(_FD.sub(" ", s.replace("${", "$").replace("$(", " "))):
        part = re.sub(r"\s(?:-x|--exclude-task)\s+\S+", " ", part[_PREFIX.match(part).end():].rstrip())
        head = part.split(None, 1)[0] if part.strip() else ""
        name = re.sub(r"^python[\d.]*$", "python", head.rsplit("/", 1)[-1])
        name = _ALIAS.get(name, name)
        rx = _KIND.get(name)
        if rx and rx.match(part[len(head):]) and not _NOOP.search(part):
            out.append((name, bool(_TEST.search(part))))
    return out


# ---- transcripts
def transcripts(roots, since):
    seen = set()
    for r in roots:
        for p in glob.iglob(os.path.join(glob.escape(r), "projects", "**", "*.jsonl"), recursive=True):
            real = os.path.realpath(p)
            try:
                if real not in seen and os.path.getmtime(real) >= since:
                    seen.add(real)
                    yield real
            except OSError:
                continue


def calls(path, since_iso):
    """(id, command, cwd, asked for background, moved to background) of every finished Bash call."""
    use = {}
    with open(path, encoding="utf-8", errors="replace") as f:
        for ln in f:
            if '"Bash"' not in ln and '"tool_result"' not in ln:
                continue
            try:
                d = json.loads(ln)
            except ValueError:
                continue
            msg = d.get("message") if isinstance(d, dict) else None
            body = msg.get("content") if isinstance(msg, dict) else None
            if not isinstance(body, list) or str(d.get("timestamp") or "") < since_iso:
                continue
            for b in body:
                if not isinstance(b, dict):
                    continue
                if b.get("type") == "tool_use" and b.get("name") == "Bash" and isinstance(b.get("input"), dict):
                    cmd = b["input"].get("command")
                    if isinstance(cmd, str):
                        use[b.get("id")] = (cmd, d.get("cwd"), b["input"].get("run_in_background") is True)
                elif b.get("type") == "tool_result" and b.get("tool_use_id") in use:
                    r = d.get("toolUseResult")
                    cmd, cwd, asked = use.pop(b["tool_use_id"])
                    yield b["tool_use_id"], cmd, cwd, asked, bool(isinstance(r, dict) and r.get("backgroundTaskId"))


def excluded(cmd, cwd, where, skip):
    for p in skip:
        for d in (cwd, where):
            if isinstance(d, str) and (d == p or d.startswith(p + os.sep)):
                return True
        if "/" + os.path.basename(p) in cmd:   # named through another spelling of the path, such as ~/
            return True
    return False


def replay(roots, days, skip, now, reader):
    """Counter of what the hook would do with each call."""
    c, seen, since = collections.Counter(), set(), now - days * 86400
    iso = time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(since))
    for p in transcripts(roots, since):
        for uid, cmd, cwd, asked, moved in calls(p, iso):
            if uid in seen:   # a resumed session copies earlier lines
                continue
            seen.add(uid)
            hit = reader.find(cmd, cwd)
            if excluded(cmd, cwd, hit and hit["dir"], skip):
                continue
            c["calls"] += 1
            plain = plain_runs(cmd)
            if not hit and not plain:
                continue
            test = hit["kind"] == "test" if hit else any(t for _, t in plain)
            tool = "+".join(sorted({n for n, _ in plain})) or "?"
            for g in ("all",) + (("test",) if test else ()):
                c[g, "runs"] += 1
                if hit and not (any(t for _, t in plain) if test else plain):
                    c[g, "false"] += 1
                if hit and not (asked or moved):
                    c[g, "recorded"] += 1
                    c[g, "own_ok"] += hit["own_ok"]
                    c[g, "own_fail"] += hit["own_fail"]
                else:
                    c[g, "missed", "background" if asked or moved else "check.sh" if "check.sh" in cmd else "not understood"
                      if not reader.segments(cmd) else "not found", tool] += 1
    return c


def report(c):
    out = ["Bash calls: %d" % c["calls"]]
    for g, label in (("test", "test runs"), ("all", "test, build, check and lint runs")):
        n, ok = c[g, "runs"], c[g, "recorded"]
        bg = sum(v for k, v in c.items() if k[:2] == (g, "missed") and k[2] == "background")
        out.append("%s: %d of %d recorded (%.1f%%), %.1f%% without background runs; exit code known on success %d, on failure %d; "
                   "not confirmed %d" % (label, ok, n, 100.0 * ok / max(n, 1), 100.0 * ok / max(n - bg, 1),
                                         c[g, "own_ok"], c[g, "own_fail"], c[g, "false"]))
        why = collections.Counter()
        for k, v in c.items():
            if k[:2] == (g, "missed"):
                why[k[2], k[3]] += v
        out += ["  missed, %s: %s %d" % (a, b, v) for (a, b), v in why.most_common(20)]
    return "\n".join(out)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--days", type=float, default=14)
    ap.add_argument("--exclude", action="append", help="repo folder to leave out (default: this repo)")
    ap.add_argument("--root", action="append", help="Claude config folder (default: ~/.claude and ~/.claude-*)")
    a = ap.parse_args(argv)
    home = os.path.expanduser("~")
    roots = a.root or [os.path.join(home, ".claude")] + sorted(glob.glob(os.path.join(home, ".claude-*")))
    skip = [os.path.abspath(os.path.expanduser(p)) for p in (a.exclude or [ROOT])]
    c = replay(roots, a.days, skip, time.time(), load_reader())
    print(report(c))
    if not c["test", "runs"]:
        return 2
    return 0 if 100 * c["test", "recorded"] >= TARGET * c["test", "runs"] and not c["all", "false"] else 1


if __name__ == "__main__":
    sys.exit(main())
