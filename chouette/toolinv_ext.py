"""«Tools» rows for pi, Codex and Gemini config (GET /api/tools, GET /api/tools/file) — read-only.

pi (`plat_pi.root()`): agents/*.md (+ <proj>/.pi/agents) · prompts/*.md · extensions/* · mcp.json · skills/*/SKILL.md.
Codex (`plat_codex.root()` + <proj>/.codex): skills (incl. .system) · prompts/*.md · hooks.json · config.toml mcp_servers.
Gemini (`plat_gemini.root()` + <proj>/.gemini): settings.json mcpServers/hooks · commands/*.toml · agents · skills · extensions.
⚠No write path resolves these ids: `toolinv.item_by_id` and every writer read `toolinv._raw_items` (Claude Code only).
⚠Usage counts come from Claude Code transcripts only, so these rows carry `uses: null` (unknown, never 0).
`session_items(plat, proj, kinds)` feeds mcp_conn «Session tools» for one pi/Codex/Gemini session (same readers, one project).
"""
import glob
import json
import os
import re

from chouette import ctxsrc, plat_codex, plat_gemini, plat_pi, toolinv
from chouette.redact import redact

EXT_PLATS = ("pi", "cx", "gm")        # row order after Claude Code
TOML_READ_MAX = 1 << 20               # same cap as plat_codex.toml_mcp
TOML_CONT_MAX = 200                   # continuation lines a multi-line array/table/string may take
_BARE = re.compile(r"[A-Za-z0-9_-]+")
_SCALAR = re.compile(r"[^\s,\]\}#]+")
_ESC = {"b": "\b", "t": "\t", "n": "\n", "f": "\f", "r": "\r", '"': '"', "\\": "\\"}
# ⚠chr() of a huge \U escape raises OverflowError and deep `[[[…` nesting RecursionError, not ValueError
_BAD = (ValueError, OverflowError, RecursionError)
# ⚠CLI homes keep plaintext credentials (unlike ~/.claude on macOS): never served, even through a symlink
SECRET_NAMES = ("auth.json", "oauth_creds.json", "mcp-auth.json", "google_accounts.json")
_WHOLE_MASK = ("http_headers", "env_http_headers", "bearer_token_env_var")   # Codex header/token fields


class _Eof(Exception):
    """The value continues on the next line."""


def _ws(s, i, nl):
    while i < len(s):
        c = s[i]
        if c in " \t\r" or (nl and c == "\n"):
            i += 1
        elif c == "#" and nl:
            j = s.find("\n", i)
            i = len(s) if j < 0 else j
        else:
            break
    return i


def _basic(s, i):
    out = []
    while i < len(s):
        c = s[i]
        if c == '"':
            return "".join(out), i + 1
        if c == "\n":
            raise ValueError("newline in string")
        if c == "\\" and i + 1 < len(s):
            e = s[i + 1]
            if e in _ESC:
                out.append(_ESC[e])
                i += 2
                continue
            if e in "uU":
                n = 4 if e == "u" else 8
                try:
                    cp = int(s[i + 2:i + 2 + n], 16)
                except ValueError:
                    raise ValueError("bad escape")
                # ⚠TOML allows scalar values only: a lone surrogate parsed fine but made the utf-8 encode in
                # toolinv._item_bytes raise, which dropped every pi/Codex/Gemini row from scan_all
                if 0xD800 <= cp <= 0xDFFF:
                    raise ValueError("bad escape")
                out.append(chr(cp))
                i += 2 + n
                continue
            raise ValueError("bad escape")
        out.append(c)
        i += 1
    raise _Eof()


def _key(s, i):
    """Dotted key -> (parts, i)."""
    parts = []
    while True:
        i = _ws(s, i, False)
        if i < len(s) and s[i] == '"':
            k, i = _basic(s, i + 1)
        elif i < len(s) and s[i] == "'":
            j = s.find("'", i + 1)
            if j < 0 or "\n" in s[i:j]:
                raise ValueError("bad key")
            k, i = s[i + 1:j], j + 1
        else:
            m = _BARE.match(s, i)
            if not m:
                raise ValueError("bad key")
            k, i = m.group(0), m.end()
        parts.append(k)
        i = _ws(s, i, False)
        if i < len(s) and s[i] == ".":
            i += 1
            continue
        return parts, i


def _put(d, parts, v):
    for k in parts[:-1]:
        d = d.setdefault(k, {}) if isinstance(d.get(k, {}), dict) else {}
    d[parts[-1]] = v


def _val(s, i):
    i = _ws(s, i, False)
    if i >= len(s):
        raise _Eof()
    c = s[i]
    for q in ('"""', "'''"):
        if s.startswith(q, i):
            j = s.find(q, i + 3)
            if j < 0:
                raise _Eof()
            return s[i + 3:j].lstrip("\n"), j + 3
    if c == '"':
        return _basic(s, i + 1)
    if c == "'":
        j = s.find("'", i + 1)
        if j < 0 or "\n" in s[i:j]:
            raise ValueError("bad literal")
        return s[i + 1:j], j + 1
    if c in "[{":
        close, out = ("]", []) if c == "[" else ("}", {})
        i += 1
        while True:
            i = _ws(s, i, True)
            if i >= len(s):
                raise _Eof()
            if s[i] == close:
                return out, i + 1
            if c == "[":
                v, i = _val(s, i)
                out.append(v)
            else:
                k, i = _key(s, i)
                if i >= len(s) or s[i] != "=":
                    raise ValueError("bad inline table")
                v, i = _val(s, i + 1)
                _put(out, k, v)
            i = _ws(s, i, True)
            if i >= len(s):
                raise _Eof()
            if s[i] == ",":
                i += 1
            elif s[i] != close:
                raise ValueError("bad separator")
    m = _SCALAR.match(s, i)
    tok = m.group(0) if m else ""
    if tok in ("true", "false"):
        return tok == "true", m.end()
    try:
        return (float(tok.replace("_", "")) if any(x in tok for x in ".eE") and not tok.startswith("0x")
                else int(tok.replace("_", ""), 0)), m.end()
    except (ValueError, AttributeError):
        raise ValueError("unsupported value")


def _header(s):
    """`[a.b.c]` -> parts, or None (array of tables or unparsable)."""
    if s.startswith("[["):
        return None
    try:
        parts, i = _key(s, 1)
    except _BAD + (_Eof,):
        return None
    i = _ws(s, i, False)
    return parts if i < len(s) and s[i] == "]" else None


def _toml_mcp_entries(p):
    """{name: entry dict} from `[mcp_servers.<n>]` tables of a Codex config.toml — a small reader, not full TOML
    (3.9 has no tomllib). Sub-tables (`.env`, `.headers`, …) nest as dicts; a value it cannot read stays a raw string.
    ⚠Entries are for `mask_mcp` only (server-side); names follow `plat_codex.toml_mcp` (same 120-char cut).
    ⚠Inline form (`mcp_servers = { … }`) and dotted root keys are not read, like `toml_mcp`."""
    try:
        with open(p, "r", encoding="utf-8", errors="replace") as f:
            lines = f.read(TOML_READ_MAX).splitlines()
    except OSError:
        return {}
    out, cur, i = {}, None, 0
    while i < len(lines):
        s = lines[i].strip()
        i += 1
        if not s or s.startswith("#"):
            continue
        if s.startswith("["):
            h = _header(s)
            cur = None
            if h and h[0] == "mcp_servers" and len(h) in (2, 3):
                srv = out.setdefault(h[1][:120], {})
                cur = srv if len(h) == 2 else srv.setdefault(h[2], {})
                cur = cur if isinstance(cur, dict) else None
            continue
        try:
            k, j = _key(s, 0)
        except _BAD + (_Eof,):
            continue
        if j >= len(s) or s[j] != "=":
            continue
        buf, start, v = s[j + 1:], i, None
        while True:
            try:
                v = _val(buf, 0)[0]
                break
            except _Eof:
                # ⚠a multi-line array/string swallows its continuation lines, so they never read as keys or headers
                if i >= len(lines) or i - start >= TOML_CONT_MAX:
                    v = buf.split("\n", 1)[0].strip()
                    i = start
                    break
                buf += "\n" + lines[i]
                i += 1
            except _BAD:   # unreadable: the first line as a raw string (mask_mcp redacts it)
                first = buf.split("\n", 1)[0]
                v = first.strip() if first.lstrip().startswith(('"', "'")) else first.split("#", 1)[0].strip()
                i = start
                break
        if cur is not None:
            _put(cur, k, v)
    return out


def _md(plat, kind, scope, proj, name, p, root):
    return dict(plat=plat, kind=kind, scope=scope, proj=proj, name=name, path=p, file=p, key=[], on=True,
                entry=None, root=root)


def _tag(plat, root, rows, proj=""):
    """Claude-shaped toolinv rows (mcp/hook) -> extra rows of `plat` (key path kept for the id)."""
    for r in rows:
        r.update(plat=plat, root=root, proj=proj)
    return rows


def _skills(plat, scope, proj, d, root, pat=("skills", "*", "SKILL.md")):
    return [_md(plat, "skill", scope, proj, os.path.basename(os.path.dirname(p)), p, root)
            for p in sorted(glob.glob(os.path.join(d, *pat)))]


def _pi(projs):
    r, k = plat_pi.root(), plat_pi.KEY
    out = [_md(k, "agent", "user", "", toolinv.agent_name(p), p, r) for p in sorted(glob.glob(os.path.join(r, "agents", "*.md")))]
    for proj in projs:
        out += [_md(k, "agent", "project", proj, toolinv.agent_name(p), p, r)
                for p in sorted(glob.glob(os.path.join(proj, ".pi", "agents", "*.md")))]
    out += [_md(k, "cmd", "user", "", os.path.basename(p)[:-3], p, r) for p in sorted(glob.glob(os.path.join(r, "prompts", "*.md")))]
    ed = os.path.join(r, "extensions")
    try:
        names = sorted(os.listdir(ed))
    except OSError:
        names = []
    for n in names:
        p = os.path.join(ed, n)
        if os.path.isdir(p):   # a folder extension loads from its index.ts
            p = os.path.join(p, "index.ts")
            nm = n
        else:
            nm = os.path.splitext(n)[0]
            if os.path.splitext(n)[1] not in (".ts", ".js"):
                continue
        if os.path.isfile(p):
            out.append(dict(_md(k, "hook", "user", "", nm, p, r), ext=True))
    mj = os.path.join(r, "mcp.json")
    out += _tag(k, r, toolinv._mcp_items(mj, ["mcpServers"], plat_gemini._load_json(mj).get("mcpServers"), "user", ""))
    return out + _skills(k, "user", "", r, r)


def _codex(projs):
    r, k = plat_codex.root(), plat_codex.KEY
    out = _skills(k, "user", "", r, r) + _skills(k, "user", "", r, r, ("skills", ".system", "*", "SKILL.md"))
    out += [_md(k, "cmd", "user", "", os.path.basename(p)[:-3], p, r) for p in sorted(glob.glob(os.path.join(r, "prompts", "*.md")))]
    hj = os.path.join(r, "hooks.json")
    # ⚠Shown on even when `[hooks.state]` has not approved the entry: approval lives in Codex's own state, not here
    out += _tag(k, r, toolinv._hook_items(hj, plat_gemini._load_json(hj).get("hooks"), "user", ""))
    home_rc = os.path.realpath(r)
    for scope, proj, d in [("user", "", r)] + [("project", p, os.path.join(p, ".codex")) for p in projs]:
        if scope == "project" and os.path.realpath(d) == home_rc:
            continue
        cfg = os.path.join(d, "config.toml")
        ent = _toml_mcp_entries(cfg) if os.path.isfile(cfg) else {}
        for nm, _tr, on in plat_codex.toml_mcp(cfg):   # names and on/off from the same reader the harness map uses
            out.append(dict(plat=k, kind="mcp", scope=scope, proj=proj, name=nm, path=cfg, file=cfg,
                            key=["mcp_servers", nm], on=on, entry=ent.get(nm, {}), root=r))
        if scope == "project":
            out += _skills(k, scope, proj, d, r)
    return out


def _gemini(projs):
    r, k = plat_gemini.root(), plat_gemini.KEY
    ld = plat_gemini._load_json
    us = os.path.join(r, "settings.json")
    u = ld(us)

    def _hooks_on(*cfgs):   # first config that sets hooksConfig.enabled wins (project over user), like harness_items
        hc = [c.get("hooksConfig") for c in cfgs if isinstance(c.get("hooksConfig"), dict) and "enabled" in c["hooksConfig"]]
        return bool(hc) and hc[0].get("enabled") is True

    _excl = plat_gemini.mcp_excluded

    def _off(servers, ex, al):   # names Gemini will not load: excluded, or outside the consolidated allow-list
        return set(n for n in (servers if isinstance(servers, dict) else {}) if not plat_gemini.mcp_on(n, ex, al))

    ex_u, al_u = _excl(u), plat_gemini.mcp_allowed(u)
    out = _tag(k, r, toolinv._hook_items(us, u.get("hooks"), "user", "", on=_hooks_on(u)))
    out += _tag(k, r, toolinv._mcp_items(us, ["mcpServers"], u.get("mcpServers"), "user", "",
                                         disabled=_off(u.get("mcpServers"), ex_u, al_u)))
    dirs = [("user", "", r)]
    home_rc = os.path.realpath(r)
    for proj in projs:
        d = os.path.join(proj, ".gemini")
        if os.path.realpath(d) == home_rc:
            continue
        ps = os.path.join(d, "settings.json")
        p = ld(ps)
        out += _tag(k, r, toolinv._hook_items(ps, p.get("hooks"), "project", proj, on=_hooks_on(p, u)), proj)
        out += _tag(k, r, toolinv._mcp_items(ps, ["mcpServers"], p.get("mcpServers"), "project", proj,
                                             disabled=_off(p.get("mcpServers"), ex_u | _excl(p), plat_gemini.mcp_allowed(u, p))), proj)
        dirs.append(("project", proj, d))
    for f in sorted(glob.glob(os.path.join(r, "extensions", "*", "gemini-extension.json"))):
        ext_dir = os.path.dirname(f)
        pn = os.path.basename(ext_dir)[:80]
        ms = ld(f).get("mcpServers")
        out += _tag(k, r, toolinv._mcp_items(f, ["mcpServers"], ms, "plugin", "", disabled=_off(ms, ex_u, al_u)))
        base = os.path.join(ext_dir, "commands")
        out += [_md(k, "cmd", "plugin", "", pn + ":" + os.path.relpath(c, base)[:-5].replace(os.sep, ":"), c, ext_dir)
                for c in sorted(glob.glob(os.path.join(base, "**", "*.toml"), recursive=True))]
    for scope, proj, d in dirs:
        base = os.path.join(d, "commands")
        out += [_md(k, "cmd", scope, proj, os.path.relpath(c, base)[:-5].replace(os.sep, ":"), c, r)
                for c in sorted(glob.glob(os.path.join(base, "**", "*.toml"), recursive=True))]
        out += _skills(k, scope, proj, d, r)
        out += [_md(k, "agent", scope, proj, toolinv.agent_name(a), a, r) for a in sorted(glob.glob(os.path.join(d, "agents", "*.md")))]
    return out


SESSION_KINDS = ("skill", "cmd", "agent", "hook")


def session_items(plat, proj, kinds=SESSION_KINDS):
    """Items of `kinds` one pi ("pi"), Codex ("cx") or Gemini ("gm") session loads: the CLI home + `proj` ("" = home only).
    Gemini passes kinds + ("mcp",) so its servers come from the same single read (mcp items keep `entry`: server-side only).
    ⚠None on any failure, so mcp_conn shows unknown instead of an empty (zero) inventory."""
    fn = {"pi": _pi, "cx": _codex, "gm": _gemini}.get(plat)
    if fn is None:
        return None
    try:
        return [it for it in _listable(fn([proj] if proj else [])) if it["kind"] in kinds]
    except Exception:
        return None


def _listable(items):
    """⚠Drop rows whose file resolves to a credential file: serving refuses it, but the row alone leaked its size/tokens."""
    return [it for it in items if not _secret_file(it["path"])]


def _raw_ext():
    """Every pi/Codex/Gemini item with its private fields (file, key, entry, root). Deduped by id."""
    projs = toolinv.known_projects()
    items = []
    for fn in (_pi, _codex, _gemini):
        try:
            items += fn(projs)
        except Exception:   # ⚠one unreadable CLI config drops that platform only, never the Claude Code rows
            continue
    out, seen = [], set()
    for it in _listable(items):
        if not toolinv.encodes(it):
            continue
        it["id"] = toolinv.make_id(it["kind"], it["file"], ["@" + it["plat"]] + list(it["key"]))
        if it["id"] not in seen:
            seen.add(it["id"])
            out.append(it)
    return out


def ext_rows():
    """Public rows for the extra platforms (same keys as toolinv.scan_items + `plat`)."""
    shas, rows = {}, []
    for it in _raw_ext():
        n = toolinv._size(it["path"]) if it.get("ext") else toolinv._item_bytes(it)   # a pi extension is a file, not an entry
        if it["file"] not in shas:
            shas[it["file"]] = toolinv._list_sha(it["file"])
        rows.append({"id": it["id"], "kind": it["kind"], "name": it["name"], "scope": it["scope"],
                     "proj": toolinv._abbrev(it["proj"]) if it["proj"] else "", "path": toolinv._abbrev(it["path"]),
                     "bytes": n, "tok": ctxsrc._tok(n), "on": it["on"], "ro": True,
                     "uses": None, "last": 0, "sha": shas[it["file"]], "plat": it["plat"]})
    for p in EXT_PLATS:
        sub = [r for r in rows if r["plat"] == p]
        toolinv._flags(sub)
        for r in sub:
            # ⚠no usage source (unknown, not unused); Claude Code's project-over-user agent rule is not theirs
            r["flags"] = [f for f in r["flags"] if f not in ("unused", "shadow")]
            r.pop("shadowBy", None)
    rows.sort(key=lambda r: (toolinv.KINDS.index(r["kind"]), EXT_PLATS.index(r["plat"]), r["scope"],
                             r["name"].lower(), r["path"]))
    return rows


def _premask(entry):
    """Codex header/token fields masked whole before mask_mcp (which keeps non-secret-named header values)."""
    out = dict(entry) if isinstance(entry, dict) else {}
    for k in _WHOLE_MASK:
        if k in out:
            v = out[k]
            out[k] = {str(n): toolinv.MASK for n in v} if isinstance(v, dict) else toolinv.MASK
    return out


def _secret_file(p):
    b = os.path.basename(os.path.realpath(p)).lower()
    return b in SECRET_NAMES or b.endswith(".sqlite")


def scan_all(days=30):
    """Claude Code rows (toolinv.scan_items, unchanged) followed by pi/Codex/Gemini rows."""
    rows = toolinv.scan_items(days)
    try:
        return rows + ext_rows()
    except Exception:   # ⚠the Claude Code rows must still load
        return rows


def tool_file_all(item_id):
    """(code, body) for GET /api/tools/file: an extra id here (masked like Claude Code), else toolinv.tool_file."""
    if not isinstance(item_id, str) or item_id.split(":", 1)[0] not in toolinv.KINDS:
        return 404, {"ok": False, "msg": "No such item."}
    try:
        it = next((x for x in _raw_ext() if x["id"] == item_id), None)
    except Exception:   # ⚠a broken extra config must not block Claude Code ids
        it = None
    if it is None:
        return toolinv.tool_file(item_id)
    try:
        mt = os.stat(it["file"]).st_mtime
    except OSError:
        return 404, {"ok": False, "msg": "File not found."}
    if it["kind"] == "mcp":
        text = json.dumps(toolinv.mask_mcp(_premask(it["entry"])), ensure_ascii=False, indent=2)
    elif it["kind"] == "hook" and not it.get("ext"):
        text = toolinv.hook_text(it["key"][1], it["entry"])
    else:
        # ⚠per-scope root: a repo symlink into the CLI home (auth files) must not resolve inside an allowed root
        if _secret_file(it["path"]):
            return 404, {"ok": False, "msg": "File not found."}
        code, text = toolinv.file_text(it["path"], [it["proj"] if it["scope"] == "project" else it["root"]])
        if code != 200:
            return code, text
        if it.get("ext"):   # ⚠a pi extension is code: tokens pasted into it are redacted like hook commands
            text = redact(text)
    return 200, {"ok": True, "id": it["id"], "kind": it["kind"], "text": toolinv.utf8_text(text), "sha": toolinv._sha(it["file"]), "mtime": mt}
