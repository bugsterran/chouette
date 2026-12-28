"""Launcher, Claude Code hooks: the hook set to connect, what settings.json already runs, the merge and splice of its `hooks` member.
⚠chouette/approve.py imports this too: never import the viewer package at module level."""
import json
import os
import re
import subprocess
import sys

import chouette_cli_base as B

_PLUGIN_CMD = re.compile(r'^sh "\$\{CLAUDE_PLUGIN_ROOT\}/hooks/pyrun\.sh" "\$\{CLAUDE_PLUGIN_ROOT\}/hooks/([\w.-]+\.py)"$')


def setup_hooks(python, code=B.ASSET_DIR):
    """The plugin's hook set (plugin/hooks/hooks.json, built by scripts/build_plugin.py) with this clone's paths.
    ⚠Derived, not hand-copied: a hand-kept list here missed mailbox_wake and the pipeline hooks."""
    with open(os.path.join(code, "plugin", "hooks", "hooks.json"), encoding="utf-8") as f:
        src = json.load(f)

    def fix(h):
        h = dict(h)
        m = _PLUGIN_CMD.fullmatch(h.get("command") or "")
        if m:
            h["command"] = "%s %s" % (B._shq(python), B._shq(os.path.join(code, "hooks", m.group(1))))
        return h
    return {"hooks": {ev: [dict(g, hooks=[fix(h) for h in g.get("hooks", [])]) for g in groups]
                      for ev, groups in src.get("hooks", {}).items()}}


def _probe_exe(python):
    try:
        r = subprocess.run([python, "-c", "import sys; print(sys.executable)"], stdin=subprocess.DEVNULL,
                           capture_output=True, text=True, timeout=10)
        return r.stdout.strip() if r.returncode == 0 else ""
    except (OSError, subprocess.SubprocessError):
        return ""


def setup_python(exe=None, probe=_probe_exe, doc="/usr/bin/python3"):
    """The interpreter path to print: the documented /usr/bin/python3 when it runs this same interpreter (macOS only).
    ⚠On macOS sys.executable is the CommandLineTools/Xcode path behind the /usr/bin shim; that path moves with xcode-select."""
    exe = exe if exe is not None else (sys.executable or "python3")
    if not B.IS_MAC or exe == doc or not os.path.exists(doc):
        return exe
    real = probe(doc)
    try:
        return doc if real and os.path.samefile(real, exe) else exe
    except OSError:
        return exe


def claude_home():
    from chouette import config as _scfg    # lazy: the launcher must not pull the viewer package at import
    return _scfg.claude_home()


def plugin_scopes(home, off=False):
    """Scopes of the enabled `chouette@...` plugin installs with an existing installPath in this account's registry; `off` = disabled ones too."""
    def load(p):
        try:
            with open(p, encoding="utf-8") as f:
                v = json.load(f)
            return v if isinstance(v, dict) else {}
        except (OSError, ValueError):
            return {}
    reg = load(os.path.join(home, "plugins", "installed_plugins.json")).get("plugins")
    en = {}
    for name in ("settings.json", "settings.local.json"):
        e = load(os.path.join(home, name)).get("enabledPlugins")
        if isinstance(e, dict):
            en.update(e)
    out = []
    for k, insts in (reg.items() if isinstance(reg, dict) else ()):
        if str(k).partition("@")[0] != "chouette" or (en.get(k, True) is False and not off):   # missing key = enabled
            continue
        for inst in insts if isinstance(insts, list) else ():
            ip = inst.get("installPath") if isinstance(inst, dict) else None
            if isinstance(ip, str) and os.path.isdir(ip):
                out.append(inst.get("scope"))
    return out


PROJECT_SCOPES = ("project", "local")     # on in one project only: the account-wide hooks are still missing


def plugin_installed(home):
    """True when the plugin is installed for all projects (any scope but a project one; unknown counts)."""
    return any(s not in PROJECT_SCOPES for s in plugin_scopes(home))


def _hook_rows(hooks):
    """[(event, matcher, command)] of a `hooks` value of any shape."""
    return [(ev, g.get("matcher"), h["command"]) for ev, groups in (hooks.items() if isinstance(hooks, dict) else ())
            for g in (groups if isinstance(groups, list) else ()) if isinstance(g, dict)
            for h in (g.get("hooks") if isinstance(g.get("hooks"), list) else ())
            if isinstance(h, dict) and isinstance(h.get("command"), str)]


def _tools(m):
    """Tool names a plain matcher lists, or None for any other form."""
    return set(m.split("|")) if isinstance(m, str) and re.fullmatch(r"[\w|-]+", m) else None


def _covers(have, want):
    """True when a hook under matcher `have` also runs for everything `want` matches."""
    every = (None, "", "*", ".*")
    if have in every or have == want:
        return True
    a, b = _tools(have), _tools(want)
    return want not in every and a is not None and b is not None and b <= a


def _overlaps(a, b):
    """True when some tool certainly matches both. ⚠A real regex is not worked out: unknown is not a fault."""
    return _covers(a, b) or _covers(b, a) or bool((_tools(a) or set()) & (_tools(b) or set()))


def _script_name(command):
    m = re.search(r"([\w.-]+\.py)['\"]?$", command)
    return m.group(1) if m else ""


def _live_hooks(settings):
    """[(event, matcher, script name, command, Chouette folder, interpreter)] of the entries that certainly run a Chouette script now.
    ⚠Whose script it is comes from `--remove`'s own reading, so what is named here is what it takes out."""
    from chouette import setup_remove as sr    # lazy: the launcher must not pull the viewer package at import
    hooks = settings.get("hooks") if isinstance(settings, dict) else None
    out = []
    for ev, gi, hi, p in sr.scan(hooks, sr.names(B.ASSET_DIR), os.path.join(B.ASSET_DIR, "hooks"))["ours"]:
        g = hooks[ev][gi]
        h, name = g["hooks"][hi], os.path.basename(p)
        toks = sr.hook_managed.script_at(sr._literal(h["command"].strip()), own=True)[0]
        head = toks[:next((i for i, x in enumerate(toks) if os.path.basename(x) == name), 0)]
        # `if` narrows an entry to some calls, and a deleted Python runs nothing: neither may keep a working hook out.
        if h.get("if") or _no_file(p) or any(q and _no_file(q) for q in map(sr._path, head)):
            continue
        # ⚠`NAME=value` is left out of what gets printed: it may be a token.
        py = " ".join(x.translate(sr._UNLIT) for x in head if not sr.hook_managed._ASSIGN.match(x))
        out.append((ev, g.get("matcher"), name, h["command"], os.path.dirname(os.path.dirname(p)), py or name))
    return out


def merge_hooks(settings, hooks, held=None):
    """Copy of settings with every hook of `hooks` appended that no entry of its event runs yet under a covering matcher: the exact
    command, or a live Chouette copy of the script from any folder or Python (its (folder, Python) goes to the list `held`).
    ⚠The matcher counts: one script sits under several matchers of an event, and the command alone dropped three PreToolUse entries."""
    out, cur = dict(settings), dict(settings.get("hooks") or {})
    have, live = _hook_rows(cur), _live_hooks(settings)

    def runs(ev, m, c):
        if any(e == ev and hc == c and _covers(hm, m) for e, hm, hc in have):
            return True
        by = next((x for x in live if x[0] == ev and x[2] == _script_name(c) and _covers(x[1], m)), None)
        if by and held is not None:
            held.append(by[4:])
        return bool(by)
    for ev, groups in hooks.items():
        for g in groups:
            new = [h for h in g.get("hooks", []) if not runs(ev, g.get("matcher"), h.get("command") or "")]
            if new:
                cur[ev] = list(cur.get(ev) or []) + [dict(g, hooks=new)]
                out["hooks"] = cur
    return out


def doubled_hooks(settings, plugin=None):
    """How many Chouette hooks run twice for one event and an overlapping matcher: within settings.json, or beside the hook set `plugin`."""
    live = _live_hooks(settings)
    if plugin is not None:
        return sum(any(x[0] == ev and x[2] == _script_name(c) and _overlaps(x[1], m) for x in live) for ev, m, c in _hook_rows(plugin))

    def twin(a, b):      # ⚠the same command twice is not counted: Claude Code runs an identical handler once
        return a[0] == b[0] and a[2] == b[2] and a[3] != b[3] and _overlaps(a[1], b[1])
    return sum(any(twin(a, b) for b in live[i + 1:]) and not any(twin(a, b) for b in live[:i]) for i, a in enumerate(live))


def splice_hooks(raw, want):
    """settings.json bytes `raw` (None = no file) with only the `hooks` member set to want["hooks"], or None when the edit can't be
    proven to leave the rest alone (a repeated key, a lone surrogate)."""
    from chouette import cc_settings, hook_connect, setup_remove    # lazy: the launcher must not pull the viewer package at import
    bom = b"\xef\xbb\xbf" if raw and raw.startswith(b"\xef\xbb\xbf") else b""
    text = raw[len(bom):].decode("utf-8") if raw and raw.strip() else "{}\n"
    try:
        json.dumps(want, ensure_ascii=False).encode("utf-8")
        sp = None if setup_remove._twice(text.encode("utf-8")) else hook_connect._splice(text, [("hooks", want["hooks"])])
        if sp is None or json.loads(sp[0]) != want:
            return None
    except ValueError:
        return None
    new, spans = sp
    mem = cc_settings._members(text)[1]
    if mem:      # else `{}`: nothing around it to keep
        a, b = next(((x[1], x[4]) for x in mem if x[0] == "hooks"), (mem[-1][4], mem[-1][4]))
        if new[:a] != text[:a] or new[spans[0][1]:] != text[b:]:
            return None
    return bom + new.encode("utf-8")


def _no_file(p):
    """True only when `p` certainly does not exist: a denied read or a disk that is not attached now is not «gone»."""
    from chouette import setup_remove
    try:
        os.stat(p)
    except (FileNotFoundError, NotADirectoryError):
        return not (setup_remove._disk_off(p) or setup_remove._disk_off(os.path.realpath(p)))
    except (OSError, ValueError):
        pass
    return False


def _mcp_scripts(home, old=False):
    """Script paths of the user-scope MCP server `chouette` when it is Chouette's; `old` = the one under the project's former name."""
    from chouette import config, setup_remove as sr    # lazy: the launcher must not pull the viewer package at import
    name, files = (sr.SR_OLD, sr.SR_OLD_MCP) if old else ("chouette", (sr.SR_MCP,))
    out = []
    for f, _dir in sr._mcp_files(home):
        try:
            e = json.loads(config.read_text(f))["mcpServers"][name]
            words = [e.get("command")] + (e["args"] if isinstance(e.get("args"), list) else [])
        except (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError):
            continue
        out += [sr._path(w) for w in words if sr._runs({"command": w}, files)]
    return [p for p in out if p]


def _mcp_elsewhere(home):
    """The registered MCP server script when it is not this copy's, else ""."""
    own = os.path.realpath(os.path.join(B.ASSET_DIR, "mcp", "chouette_mcp.py"))
    ps = _mcp_scripts(home)
    return ps[0] if ps and not any(os.path.normcase(os.path.realpath(p)) == os.path.normcase(own) for p in ps) else ""


def gone_scripts(home):
    """([hook scripts], [MCP server scripts]) of Chouette that this account still runs although the file is gone (a deleted clone).
    Same reading as `--remove`, so whatever is named here is what it takes out."""
    from chouette import hook_connect, setup_remove as sr    # lazy: the launcher must not pull the viewer package at import
    d = hook_connect._read(os.path.join(home, "settings.json"))[1] or {}
    ours = sr.scan(d.get("hooks"), sr.names(B.ASSET_DIR), os.path.join(B.ASSET_DIR, "hooks"))["ours"]
    return sorted({x[3] for x in ours if _no_file(x[3])}), sorted({p for p in _mcp_scripts(home) + _mcp_scripts(home, old=True) if _no_file(p)})


def _gone_lines(home):
    """(hooks line or "", MCP line or "") for doctor and `--write`."""
    hooks, mcp = [ps and ps[0] + (" (+%d)" % (len(ps) - 1) if len(ps) > 1 else "") for ps in gone_scripts(home)]
    return (B.t("dr_hooks_gone", os.path.join(home, "settings.json"), hooks) if hooks else "",
            B.t("dr_mcp_gone", mcp) if mcp else "")


def _read_settings(home):
    try:
        with open(os.path.join(home, "settings.json"), encoding="utf-8-sig") as f:
            v = json.load(f)
        return v if isinstance(v, dict) else {}
    except (OSError, ValueError):
        return {}


def missing_hook_scripts(settings, want):
    """Script file names of `want` that settings.json does not run for one of their events and matchers.
    ⚠Any folder/interpreter: an exact-command match failed working setups whose hooks live elsewhere. But not another program's script
    of the same name, nor hook files copied without their tree (they crash on import): `--write` and `--remove` skip those too."""
    from chouette import setup_remove as sr    # lazy: the launcher must not pull the viewer package at import
    known, own = sr.names(B.ASSET_DIR), os.path.join(B.ASSET_DIR, "hooks")

    def foreign(c):
        return (sr.classify({"command": c}, known, own) or ("",))[0] == "foreign"
    have = _hook_rows(settings.get("hooks") if isinstance(settings, dict) else None)
    out = set()
    for ev, m, c in _hook_rows(want):
        n = _script_name(c)
        if n and not any(e == ev and _covers(hm, m) and re.search(r"(^|[\\/'\"\s])" + re.escape(n) + r"(['\"\s]|$)", hc)
                         and not foreign(hc) for e, hm, hc in have):
            out.add(n)
    return sorted(out)
