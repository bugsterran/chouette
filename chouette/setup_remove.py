"""`setup-claude --remove`: take Chouette's own hooks and user-scope MCP registration out of every Claude Code account folder.

Terminal command only (chouette_cli_setup.cmd_setup_claude imports it lazily; no route of the viewer reaches it). `cli` = the names that function hands over.
Preview of everything, one question, then per account: hooks (backup, bytes re-read, `hooks` value only), then `claude mcp remove`.
⚠In doubt an entry is kept and named: a hook that is not ours must never be cut, and one left behind must be said out loud
(a hook whose script is gone exits 2, and Claude Code then blocks every prompt).
"""
import json
import os
import re
import stat
import subprocess
import sys

from chouette import cc_settings, claude_roots, config, hook_connect, hook_connect_pi, hook_managed, hook_remove

SR_EXTRA = ("room_auto.py",)      # a manual-only hook (docs/HOOKS.md); the others come from plugin/hooks/hooks.json
SR_MCP = "chouette_mcp.py"
SR_OLD = "sidereus"               # the project's name before 0.28.0: an MCP server may still be registered under it
SR_OLD_MCP = ("sidereus_mcp.py", SR_MCP)
SR_MCP_ANY = SR_OLD_MCP + ("gemini_mailbox_mcp.sh",)      # MCP commands of this code in other CLIs' files
SR_REMOVE = ("mcp", "remove", "chouette", "-s", "user")
SR_ACCT_MAX = 1000                # newest session records read for account folders outside ~/.claude-*
SR_FILES = ("settings.json", "settings.local.json", ".claude.json")
# Interpreters script_at takes for the script itself: the Windows launcher (`py -3`), pypy, a macOS framework «Python», and the
# free-threaded, debug and Intel-only builds (`--write` prints sys.executable, whatever its name).
_PY = re.compile(r"(?i)(py|python|pypy)[0-9.]*t?(-dbg|-intel64)?(\.exe)?")
_PY_OPT = re.compile(r"-[0-9][0-9.]*(-\d+)?|-V:\S+|-[uBEIsS]")
_LIT = {ord("$"): 0xE010, ord("`"): 0xE011}      # the two inside single quotes, where the shell leaves them alone
_UNLIT = {v: k for k, v in _LIT.items()}
_DISK = re.compile(r"(/Volumes/[^/]+|/media/[^/]+/[^/]+|/run/media/[^/]+/[^/]+|/mnt/[^/]+)/")


# ---- which hook is ours ----

def names(asset):
    """File names of the shipped entry hooks."""
    with open(os.path.join(asset, "plugin", "hooks", "hooks.json"), encoding="utf-8") as f:
        return frozenset(re.findall(r"/hooks/([\w.-]+\.py)", f.read())) | frozenset(SR_EXTRA)


def _named(text, known, path=False):
    """First shipped hook file name in `text` (with `path`: only one that ends a path), or ""."""
    m = re.search(r"%s(%s)(?![\w.-])" % (r"[\\/]" if path else r"(?<![\w.-])", "|".join(re.escape(n) for n in sorted(known))), text)
    return m.group(1) if m else ""


def _literal(cmd):
    """`cmd` with `$` and backticks inside single quotes set aside (_LIT): `--write` quotes a clone path that holds one this way.
    ⚠Single quotes only: in double quotes or bare the shell expands them, and only it knows the path then."""
    q = hook_managed._QUOTED_NT if os.name == "nt" else hook_managed._QUOTED
    return q.sub(lambda m: m.group().translate(_LIT) if m.group()[0] == "'" else m.group(), cmd)


def _path(tok):
    """Absolute path of a script token, or "" when only a shell or the session's folder could tell."""
    p = re.sub(r"^\$(HOME|\{HOME\})(?=[\\/])", "~", tok)
    p = os.path.expanduser(p)
    if "$" in p or "\0" in p:      # a NUL makes realpath raise
        return ""
    p = p.translate(_UNLIT)
    if os.name == "nt" and p.startswith("/"):
        # ⚠Hooks run through Git Bash there: /c/x is C:\x, while os.stat reads it as \c\x and would call a live script gone.
        m = re.match(r"/([A-Za-z])/", p)
        return m.group(1) + ":/" + p[3:] if m else ""
    return p if os.path.isabs(p) else ""


def _disk_off(p):
    """True when `p` sits on a disk that is not attached now: its script may still exist."""
    root = os.path.splitdrive(p)[0]
    m = _DISK.match(p)
    root = root + os.sep if root else (m.group(1) if m else "")
    return bool(root) and not os.path.exists(root)


def _is(d, name):
    """True when the existing folder `d` is called `name`. ⚠samefile, not text: a case-insensitive disk also runs …/Hooks/x.py."""
    try:
        return os.path.samefile(d, os.path.join(os.path.dirname(d), name))
    except OSError:
        return False


def _tree(d):
    """True when `d` (the parent of a hooks folder) belongs to a Chouette tree: a clone, its plugin/ copy, or a pipx/uv bundle."""
    up = os.path.dirname(d)
    roots = [d] + ([up] if _is(d, "plugin") else []) + ([os.path.dirname(up)] if _is(d, "_bundle") else [])
    return any(os.path.isfile(os.path.join(r, n)) for r in roots for n in ("chouette_cli.py", "mailbox_config.py"))


def _in_hooks(p):
    return os.path.normcase(os.path.basename(os.path.dirname(p))) == "hooks"


def _owner(p, own):
    """"ours" · "foreign" · "unsure" for the script path `p`; `own` = this install's hooks folder."""
    rp = os.path.realpath(p)     # also follows a link whose target is gone
    try:
        os.stat(p)
    except (FileNotFoundError, NotADirectoryError):
        if not (_in_hooks(p) or _in_hooks(rp)):
            return "foreign"
        return "unsure" if _disk_off(p) or _disk_off(rp) else "ours"
    except (OSError, ValueError):     # no permission, dead mount: it may exist
        return "unsure"
    d = os.path.dirname(rp)
    mine = os.path.isdir(own) and os.path.samefile(d, own)
    return "ours" if mine or (_is(d, "hooks") and _tree(os.path.dirname(d))) else "foreign"


def classify(h, known, own):
    """(verdict, script path or name) of one hook entry, or None when it has nothing to do with a shipped hook name.
    Verdicts: "ours" = cut · "foreign" = someone else's script, kept · "unsure" = kept, to edit by hand."""
    if h.get("type", "command") != "command" or not isinstance(h.get("command"), str):
        return None
    cmd = h["command"].strip()
    if "args" in h:      # exec form: script_at reads one command line only
        n = _named(json.dumps([cmd, h["args"]], ensure_ascii=False), known)
        return ("unsure", n) if n else None
    n = _named(cmd, known)
    if not n:
        return None
    toks, i, name = hook_managed.script_at(_literal(cmd), own=True)
    if i >= 0 and name in ("", "env") and _PY.fullmatch(os.path.basename(toks[i])):
        i, name = i + 1, "python"
        while i < len(toks) and _PY_OPT.fullmatch(toks[i]):
            i += 1
    elif i >= 0 and os.path.basename(toks[i]) == "pyrun.sh":      # the plugin's launcher, with a clone's paths
        i, name = i + 1, "python"
    if not 0 <= i < len(toks) or not (name in ("", "env", "uv") or name.startswith("python")):
        return "unsure", n
    if os.path.basename(toks[i]) not in known:      # another program (`timeout 5 python3 …/x.py`) with a path to our file name behind it
        n = _named(cmd, known, path=True)
        return ("unsure", n) if n else None
    p = _path(toks[i])
    if not p:
        return "unsure", n
    who = _owner(p, own)
    # ⚠`x.py && other`, a redirect or a second line: cutting the entry would drop the person's half too.
    if who == "ours" and ("\n" in cmd or any(hook_managed._unsure(t) for t in toks[i + 1:])):
        who = "unsure"
    return who, n if who == "unsure" else p


def scan(hooks, known, own):
    """{"ours": [(event, group index, hook index, path)], "foreign": [(event, path)], "unsure": [(event, name)]}"""
    out = {"ours": [], "foreign": [], "unsure": []}
    for ev, groups in (hooks.items() if isinstance(hooks, dict) else ()):
        for gi, g in enumerate(groups if isinstance(groups, list) else ()):
            hs = g.get("hooks") if isinstance(g, dict) else None
            for hi, h in enumerate(hs if isinstance(hs, list) else ()):
                v = classify(h, known, own) if isinstance(h, dict) else None
                if v:
                    out[v[0]].append((ev, gi, hi, v[1]) if v[0] == "ours" else (ev, v[1]))
    return out


# ---- one settings.json ----

def _twice(raw):
    """True when an object inside the `hooks` value repeats a key: the parsed form dropped one of them, so a rewrite would lose it."""
    def pairs(kv):
        if len({k for k, _v in kv}) != len(kv):
            raise ValueError("repeated key")
        return dict(kv)
    text = raw.decode("utf-8-sig")
    m = cc_settings._members(text)
    try:
        for x in (m[1] if m else ()):
            if x[0] == "hooks":
                json.loads(text[x[3]:x[4]], object_pairs_hook=pairs)
    except ValueError:
        return True
    return False


def _hooks_span(text):
    return next((x[1], x[4]) for x in cc_settings._members(text)[1] if x[0] == "hooks")


def _preview_of(raw, new, d, ours, path):
    """What the person sees of one edit: a diff of the `hooks` member, or the removed entries when it shares a line with another key.
    ⚠Only the text of that member goes in: a file on one line holds `env` values on every line of a whole-file diff."""
    a, b = raw.decode("utf-8-sig"), new.decode("utf-8-sig")
    (a1, a2), (b1, b2) = _hooks_span(a), _hooks_span(b)
    lead, rest = re.split(r"[\r\n]", a[:a1])[-1], re.split(r"[\r\n]", a[a2:])[0]
    if lead.strip() not in ("", "{") or rest.strip() not in ("", ",", "}"):
        return "".join("  - %s: %s\n" % (ev, d["hooks"][ev][gi]["hooks"][hi]["command"].strip()) for ev, gi, hi, _p in ours)
    pad, off = "" if lead.strip() else lead, a.count("\n", 0, a1)
    old, cur = pad + a[a1:a2], pad + b[b1:b2]
    every = set(range(max(len(hook_connect._lines(old)), len(hook_connect._lines(cur)))))
    return re.sub(r"(?m)^@@ -(\d+),(\d+) \+(\d+),(\d+) @@$", lambda m: "@@ -%d,%s +%d,%s @@" % (
        int(m.group(1)) + off, m.group(2), int(m.group(3)) + off, m.group(4)), hook_connect._diff(old, cur, path, every, every))


def plan(path, known, own):
    """What to do with one settings.json: {found, raw, new, diff, bad}; bad = "" · "broken" · "symlink" · "unsafe". Writes nothing."""
    out = {"path": path, "found": scan(None, known, own), "raw": None, "new": None, "diff": "", "bad": "", "env": {}}
    if not os.path.isfile(path):
        return out
    raw, d, err = hook_connect._read(path)
    if d is None:
        out["bad"] = "broken" if err else ""
        return out
    out["raw"], out["env"], out["found"] = raw, d.get("env"), scan(d.get("hooks"), known, own)
    if not out["found"]["ours"]:
        return out
    if os.path.islink(path):
        out["bad"] = "symlink"
        return out
    try:
        res = None if _twice(raw) else hook_remove.cut(raw, d, [x[:3] for x in out["found"]["ours"]], path)
    except ValueError:      # a lone surrogate cannot be encoded back
        res = None
    if res is None:
        out["bad"] = "unsafe"
    else:
        out["new"], out["diff"] = res[0], _preview_of(raw, res[0], d, out["found"]["ours"], path)
    return out


def _is_default(d):
    return os.path.realpath(d) == os.path.realpath(os.path.join(claude_roots.SCAN_HOME, ".claude"))


def _recorded():
    """Config folders that sessions recorded at their start (hooks/invite_notice.py): the only trace of an account outside ~/.claude-*."""
    recs = []
    try:
        with os.scandir(claude_roots.ACCT_DIR) as it:
            for e in it:
                try:
                    recs.append((e.stat().st_mtime, e.name))
                except OSError:
                    continue
    except OSError:
        return []
    return sorted({claude_roots._acct_rec(n) for _t, n in sorted(recs, reverse=True)[:SR_ACCT_MAX]} - {""})


def _is_account(d):
    """True for the account folders this command may edit: ~/.claude, ~/.claude-*, or a folder that holds its own `.claude.json`.
    ⚠A project's .claude is never one, whoever names it: a relative CLAUDE_CONFIG_DIR=.claude is recorded as <project>/.claude, and
    Claude Code even keeps a .claude.json there. `projects/` or a settings.json proves nothing (~/.gemini has one)."""
    if _is_default(d):
        return True
    real = os.path.realpath(d)
    if any(os.path.basename(p).lower() == ".claude" for p in (d, real)):
        return False
    if os.path.basename(d).startswith(".claude-") and os.path.realpath(os.path.dirname(d)) == os.path.realpath(claude_roots.SCAN_HOME):
        return True
    if any(os.path.lexists(os.path.join(os.path.dirname(p), ".git")) for p in (d, real)):
        return False
    try:
        return stat.S_ISREG(os.lstat(os.path.join(d, ".claude.json")).st_mode)
    except OSError:
        return False


def folders():
    """(account folders, primary first; other folders some source named, never written).
    claude_roots.accounts() leaves out a folder without projects/, and its hooks run all the same."""
    home = claude_roots.SCAN_HOME
    try:
        extra = sorted(n for n in os.listdir(home) if n.startswith(".claude-"))
    except OSError:
        extra = []
    dirs = [a["dir"] for a in claude_roots.accounts()] + [os.path.join(home, ".claude")]
    dirs += [d for d in [os.path.join(home, n) for n in extra] + _recorded() if any(os.path.isfile(os.path.join(d, f)) for f in SR_FILES)]
    good, other, seen = [], [], set()
    for d in map(os.path.abspath, dirs):
        rp = os.path.realpath(d)
        if rp not in seen:
            seen.add(rp)
            (good if _is_account(d) else other).append(d)
    return good, other


def _settings_of(dirs):
    """{account folder: its settings.json}, each real file once. ⚠The plain path wins over a link to it: links are not written."""
    pick = {}
    for d in dirs:
        p = os.path.join(d, "settings.json")
        rp = os.path.realpath(p)
        if rp not in pick or (os.path.islink(pick[rp][1]) and not os.path.islink(p)):
            pick[rp] = (d, p)
    return dict(pick.values())


# ---- MCP registration ----

def mcp_state(path, name="chouette", files=(SR_MCP,)):
    """User-scope server `name` of one .claude.json: "" · "ours" · "other" · "unread". ⚠No other value of that file is kept."""
    try:
        d = json.loads(config.read_text(path))
        ms = d.get("mcpServers")
        e = ms.get(name) if isinstance(ms, dict) else None
    except (FileNotFoundError, NotADirectoryError):
        return ""
    except (OSError, ValueError, AttributeError, RecursionError):
        return "unread"
    if e is None:
        return ""
    return "ours" if isinstance(e, dict) and _runs(e, files) else "other"


def _old_mcp(path):
    return mcp_state(path, SR_OLD, SR_OLD_MCP) == "ours"


def _runs(e, files):
    """True when the command or an argument of MCP server entry `e` is one of the script `files`."""
    words = [e.get("command")] + (e["args"] if isinstance(e.get("args"), list) else [])
    return any(isinstance(w, str) and re.split(r"[\\/]", w)[-1] in files for w in words)


def _mcp_files(d):
    """[(user config file, CLAUDE_CONFIG_DIR value or None = unset)] of an account folder.
    ⚠~/.claude has two: Claude Code reads ~/.claude.json with the variable unset, but ~/.claude/.claude.json when it is set to ~/.claude."""
    own = [(os.path.join(d, ".claude.json"), d)]
    return [(os.path.join(claude_roots.SCAN_HOME, ".claude.json"), None)] + own if _is_default(d) else own


def _cmd(cli, d, args, many):
    """Command line to paste for account `d` (None = the default account, variable unset)."""
    line = "claude " + " ".join(args)
    setvar = bool(os.environ.get("CLAUDE_CONFIG_DIR"))
    if cli.IS_WIN:      # ⚠$env: stays set for the next line too, so the default account clears it
        if d is None:
            return "$env:CLAUDE_CONFIG_DIR = $null; " + line if setvar or many else line
        return "$env:CLAUDE_CONFIG_DIR = '%s'; %s" % (d.replace("'", "''"), line)
    if d is None:
        return "env -u CLAUDE_CONFIG_DIR " + line if setvar else line
    return "CLAUDE_CONFIG_DIR=%s %s" % (cli._shq(d), line)


def _mcp_remove(cli, claude, path, d):
    """None when `path` no longer holds our registration, else the return code (None from a failed start reads as "?")."""
    env = {k: v for k, v in os.environ.items() if k != "CLAUDE_CONFIG_DIR"}
    if d is not None:
        env["CLAUDE_CONFIG_DIR"] = d
    try:
        rc = cli._sub_run([claude] + list(SR_REMOVE), stdin=subprocess.DEVNULL, capture_output=True, env=env, timeout=60).returncode
    except (OSError, subprocess.SubprocessError):
        rc = "?"
    return None if mcp_state(path) in ("", "other") else rc


# ---- what stays: read-only ----

def _env_left(env):
    env = env if isinstance(env, dict) else {}
    v = env.get(cc_settings.OTEL_KEY)
    return [k for k in ("MAILBOX_DIR",) if k in env] + \
        ([cc_settings.OTEL_KEY] if isinstance(v, str) and cc_settings._OTEL_RE.fullmatch(v) else [])


def other_clis():
    """Files of other CLIs that hold Chouette entries («Connect» in the viewer), paths only."""
    out = []
    files, fs = hook_connect._files(), hook_connect_pi._files()
    for p in list(files.values()) + [os.path.join(os.path.dirname(files["cursor"]), "mcp.json"), fs["mcp"]]:
        if os.path.isfile(p):
            raw, d, _err = hook_connect._read(p)
            if d is None:      # unparsable: the file name is all there is to go by
                hit = any(n.encode() in (raw or b"") for n in hook_connect.OURS + SR_MCP_ANY)
            else:
                ms = d.get("mcpServers")
                hit = hook_connect._has_ours(d.get("hooks")) or any(
                    isinstance(e, dict) and _runs(e, SR_MCP_ANY) for e in (ms.values() if isinstance(ms, dict) else ()))
            if hit:
                out.append(p)
    return out + ([fs["ts"]] if os.path.lexists(fs["ts"]) else [])


# ---- the command ----

def _refused(dirs, done, known, own):
    """[(file, [what of ours it holds])] of folders that are no account folder; `done` = real files handled as an account's. Read-only."""
    out = []
    for d in dirs:
        for f in SR_FILES:
            p = os.path.join(d, f)
            if not os.path.isfile(p) or os.path.realpath(p) in done:
                continue
            if f == ".claude.json":
                found = (["mcpServers: chouette"] if mcp_state(p) == "ours" else []) + (["mcpServers: " + SR_OLD] if _old_mcp(p) else [])
            else:
                pl = plan(p, known, own)
                found = ["%s: %s" % (x[0], x[-1]) for x in pl["found"]["ours"] + pl["found"]["unsure"]]
                if pl["bad"] == "broken":
                    n = _named((hook_connect._read(p)[0] or b"").decode("utf-8", "replace"), known)
                    found = [n] if n else []
            if found:
                out.append((p, found))
    return out


def _survey(cli):
    """([{dir, set: settings.json plan or None, local: settings.local.json plan, mcp: [(config file, dir, state)],
    old: [(config file, dir)] with a server under the old name}] per account, _refused())"""
    known, own = names(cli.ASSET_DIR), os.path.join(cli.ASSET_DIR, "hooks")
    dirs, other = folders()
    files = _settings_of(dirs)
    out = []
    for d in dirs:
        loc = plan(os.path.join(d, "settings.local.json"), known, own)
        mcp = [(p, e, mcp_state(p)) for p, e in _mcp_files(d)]
        out.append({"dir": d, "set": plan(files[d], known, own) if d in files else None, "local": loc, "mcp": [m for m in mcp if m[2]],
                    "old": [(p, e) for p, e in _mcp_files(d) if _old_mcp(p)]})
    return out, _refused(other, {os.path.realpath(p) for p in files.values()}, known, own)


def _preview(cli, rows, refused, claude, clis):
    """Print what would go, what is skipped and what stays. -> (anything to do, anything skipped)"""
    t, many = cli.t, len(rows) > 1
    todo = skipped = False
    for r in rows:
        s, lf = r["set"], r["local"]["found"]
        lines = []
        if s:
            f = s["found"]
            if s["bad"]:
                skipped = True
                lines.append(t("r_" + s["bad"], s["path"]))
            elif s["new"] is not None:
                todo = True
                lines += [t("r_hooks", s["path"], len(f["ours"])), s["diff"]]
            if f["unsure"]:
                skipped = True
                lines.append(t("r_hand", s["path"]))
                lines += ["  %s: %s" % x for x in f["unsure"]]
            lines += [t("r_foreign", ev, p) for ev, p in f["foreign"]]
        if lf["ours"] or lf["unsure"]:
            skipped = True
            lines.append(t("r_hand", r["local"]["path"]))
            lines += ["  %s: %s" % (x[0], x[-1]) for x in lf["ours"] + lf["unsure"]]
        elif r["local"]["bad"]:
            skipped = True
            lines.append(t("r_broken", r["local"]["path"]))
        for p, d, st in r["mcp"]:
            cmd = _cmd(cli, d, SR_REMOVE, many)
            if st == "ours" and claude:
                todo = True
                lines.append(t("r_mcp_run", cmd))
            elif st == "other":
                lines.append(t("r_mcp_other", p))
            else:
                skipped = True
                lines.append(t("r_mcp_noclaude", cmd) if st == "ours" else t("r_mcp_unread", p, cmd))
        skipped = skipped or bool(r["old"])      # named by _left
        print("== " + r["dir"])
        print("\n".join(lines) if lines else t("r_clean"))
    for p, found in refused:
        skipped = True
        print("\n".join([t("r_notacct", p)] + ["  " + x for x in found]))
    left = _left(cli, rows, many) + ["- " + t("r_cli", p) for p in clis]
    if left:
        print("\n".join(["", t("r_left")] + left))
    print("\n" + t("r_more") + "\n")
    return todo, skipped


def _left(cli, rows, many):
    """Lines for what an account folder keeps: the plugin (also when it is turned off), an MCP server under the old name and `env` lines."""
    out = []
    for r in rows:
        d = None if _is_default(r["dir"]) else r["dir"]
        for sc in sorted({s if s in cli.PROJECT_SCOPES else "" for s in cli.plugin_scopes(r["dir"], off=True)}):
            un = ("plugin", "uninstall", "chouette@chouette") + (("--scope", sc) if sc else ())
            out.append("- " + cli.t("r_plugin_proj" if sc else "r_plugin", r["dir"]))
            out += ["    " + _cmd(cli, d, a, many) for a in (un, ("plugin", "marketplace", "remove", "chouette"))]
        for p, e in r["old"]:
            out += ["- MCP `%s` — %s:" % (SR_OLD, p), "    " + _cmd(cli, e, ("mcp", "remove", SR_OLD, "-s", "user"), many)]
        for pl in (r["set"], r["local"]):
            out += ["- " + cli.t("r_env", k, pl["path"]) for k in _env_left(pl["env"])] if pl else []
    return out


def _act(cli, r, claude, many):
    """Remove from one account: hooks first, then MCP. -> (anything removed, anything failed)"""
    t, s = cli.t, r["set"]
    done = failed = False
    if s and s["new"] is not None:
        with hook_connect._LOCK:
            code, bak = hook_connect._write("claude", s["path"], s["raw"], s["new"])
        if code == 200:
            done = True
            print(t("w_backup", bak))
            print(t("r_wrote", s["path"], len(s["found"]["ours"])))
        else:
            failed = True
            why = str(bak["err"]).format(**bak.get("vars", {}))
            print(t("r_changed", s["path"]) if code == 409 else t("r_fail", s["path"], why))
    for p, d, st in r["mcp"]:
        if st != "ours" or not claude or mcp_state(p) != "ours":      # two accounts may share one file through a link
            continue
        rc = _mcp_remove(cli, claude, p, d)
        done, failed = done or rc is None, failed or rc is not None
        print(t("r_mcp_ok", p) if rc is None else t("r_mcp_fail", rc, _cmd(cli, d, SR_REMOVE, many)))
    return done, failed


def run(cli, yes=False):
    """`setup-claude --remove`; 0 = nothing of ours is left in the account folders, 1 = something was skipped, failed or not confirmed."""
    t = cli.t
    claude = cli._which("claude")
    (rows, refused), clis = _survey(cli), other_clis()
    todo, skipped = _preview(cli, rows, refused, claude, clis)
    if not todo:
        print(t("r_partial") if skipped else t("r_nothing"))
        if clis and not skipped:
            print(t("r_clis_first"))
        return 1 if skipped else 0
    if not yes:
        if not cli._isatty():
            print(t("r_notty"))
            return 1
        sys.stdout.flush()
        try:
            ans = cli._input(t("r_ask"))
        except (EOFError, KeyboardInterrupt):
            print()
            ans = ""
        if ans.strip().lower() not in ("y", "yes"):
            print(t("r_cancel"))
            return 1
    res = [_act(cli, r, claude, len(rows) > 1) for r in rows]
    if any(d for d, _f in res):
        print(t("r_restart"))
    if skipped or any(f for _d, f in res):
        print(t("r_partial"))
        return 1
    print(t("r_clis_first" if clis else "r_delete"))     # those hooks run this code too
    return 0
