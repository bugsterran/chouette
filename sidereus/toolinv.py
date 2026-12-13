"""«Tools» inventory — skills, agents, slash commands, MCP servers and hooks Claude Code loads (GET /api/tools).

Sources: ~/.claude/{skills,agents,commands,sidereus-off}, <proj>/.claude/{same}, installed plugins (read-only),
~/.claude.json + <proj>/.mcp.json MCP servers, settings `hooks`. Paths and roots are read from `ctxsrc` at call time.
⚠The list carries names, paths, sizes and usage counts only. `tool_file` returns one item's config text on click;
  MCP env/headers are always masked (`mask_mcp`) and hook commands go through `redact`.
"""
import copy
import difflib
import hashlib
import json
import os
import re
from sidereus import ctxsrc
from sidereus.redact import redact
from sidereus.work import _allowed_cwds
from sidereus.toolidx import tool_uses, hook_load, scanning
from sidereus.toolidx_fmt import _SRV_RE

KINDS = ("skill", "agent", "cmd", "mcp", "hook")
MASK = "••••"
TOOL_FILE_MAX = 256 * 1024       # same cap the write side enforces
NEAR_RATIO = 0.85                # difflib name similarity that earns the «Similar» flag
HOOKCTX = "hookctx:"             # toolidx key prefix of hook_additional_context records (byte length only)
_SECRET_KEY = re.compile(r"(?i)secret|token|key|passw(or)?d|auth|credential")
_MASK_KEYS = ("headersHelper",)   # runs a command that prints headers; its text carries the secret
_SECRET_FLAG = re.compile(r"(?i)^-{1,2}[a-z0-9_.-]*(key|token|secret|passw(or)?d|auth)[a-z0-9_.-]*$")


def _read_json(p):
    return ctxsrc._json_file(p)


def _sha(p):
    try:
        with open(p, "rb") as f:
            return hashlib.sha256(f.read()).hexdigest()
    except OSError:
        return ""


# List rows only: path -> ((mtime_ns, size), sha). ⚠Re-hashing every config file on each GET /api/tools
# cost 1.3-2.1 s while the tool-use scan competed for I/O; a stat is ~0.5 ms for ~340 files.
# tool_file keeps the exact _sha (one file, read anyway). Cleared past _SHA_MAX so it cannot grow unbounded.
_SHA_MEMO = {}
_SHA_MAX = 4096


def _list_sha(p):
    try:
        st = os.stat(p)
    except OSError:
        return ""
    k = (st.st_mtime_ns, st.st_size)
    hit = _SHA_MEMO.get(p)
    if hit and hit[0] == k:
        return hit[1]
    h = _sha(p)
    if len(_SHA_MEMO) >= _SHA_MAX:
        _SHA_MEMO.clear()
    _SHA_MEMO[p] = (k, h)
    return h


# path -> ((mtime_ns, size), (name bytes or None, description bytes)); bounded like _SHA_MEMO
_LOAD_MEMO = {}


def _front_bytes(p):
    try:
        st = os.stat(p)
    except OSError:
        return None
    k = (st.st_mtime_ns, st.st_size)
    hit = _LOAD_MEMO.get(p)
    if hit and hit[0] == k:
        return hit[1]
    f = _front(p)
    v = (_blen(f["name"]) if f.get("name") else None, _blen(f.get("description") or ""))
    if len(_LOAD_MEMO) >= _SHA_MAX:
        _LOAD_MEMO.clear()
    _LOAD_MEMO[p] = (k, v)
    return v


def _blen(s):
    return len(s.encode("utf-8", "surrogatepass"))


def md_load_bytes(it):
    """Bytes Claude Code puts in every session for a skill/agent/command: frontmatter name + description, or None.
    ⚠Not the file size: the body loads only when the tool is used. No `name` = the row name; no description = name only."""
    fb = _front_bytes(it["path"])
    if fb is None:
        return None
    return (fb[0] if fb[0] is not None else _blen(it["name"])) + fb[1]


def _hook_match(matcher, sub):
    """Claude Code matcher rule on a hook sub-name: empty/`*` matches all, else a full regex match (bad regex = literal)."""
    m = matcher if isinstance(matcher, str) else ""
    if m in ("", "*") or not sub:
        return True
    try:
        return re.fullmatch(m[:200], sub) is not None
    except re.error:
        return m == sub


def hook_keys(ev, matcher, hl):
    """`hookctx:` keys of `hl` one hook group (event `ev`, `matcher`) can have produced.
    ⚠The record names the event (+ sub-name), never the command: every group on that event and matcher shares the key."""
    out = []
    for k in hl:
        e, _s, sub = k[len(HOOKCTX):].partition(":")
        if k.startswith(HOOKCTX) and e == str(ev) and _hook_match(matcher, sub):
            out.append(k)
    return frozenset(out)


def _size(p):
    try:
        return os.path.getsize(p)
    except OSError:
        return 0


def _abbrev(p):
    home = os.path.expanduser("~")
    return "~" + p[len(home):] if p == home or p.startswith(home + os.sep) else p


def make_id(kind, path, key=None):
    """Opaque id: kind + ":" + sha1(realpath) or sha1(file#keypath) — resolved only server-side."""
    src = os.path.realpath(path) + ("#" + json.dumps(list(key), ensure_ascii=False) if key else "")
    # nosemgrep: python.lang.security.insecure-hash-algorithms.insecure-hash-algorithm-sha1 -- opaque id, not security
    return kind + ":" + hashlib.sha1(src.encode("utf-8"), usedforsecurity=False).hexdigest()[:12]


def encodes(it):
    """False when an item's name or key holds a lone surrogate (json.loads accepts "\\ud800").
    ⚠Such an item is skipped like a TOML key with a bad escape: make_id and the utf-8 reply both raise on it."""
    try:
        (str(it.get("name") or "") + json.dumps(list(it.get("key") or []), ensure_ascii=False)).encode("utf-8")
        return True
    except UnicodeEncodeError:
        return False


def utf8_text(s):
    """s with each lone surrogate spelled as a backslash escape (\\ud800).
    ⚠json.loads keeps a lone surrogate inside a value; the detail popup text carried it into the utf-8 reply, which raised."""
    return s.encode("utf-8", "backslashreplace").decode("utf-8") if isinstance(s, str) else s


def mask_mcp(entry):
    """Deep copy of one MCP entry: `env`/`headers` values -> MASK, secret-flag args masked, args/url redacted."""
    out = copy.deepcopy(entry) if isinstance(entry, dict) else {}
    for k in ("env", "headers"):
        v = out.get(k)
        if isinstance(v, dict):
            out[k] = {str(n): MASK for n in v}
        elif v is not None:
            out[k] = MASK
    # ⚠args/url carry tokens too (--api-key X, ?token=): mask the value after a secret-looking flag, redact the rest
    args = out.get("args")
    if isinstance(args, list):
        masked, prev = [], ""
        for a in args:
            s = str(a) if not isinstance(a, str) else a
            masked.append(MASK if _SECRET_FLAG.match(prev) else redact(s))
            prev = s
        out["args"] = masked
    # ⚠Any other field may nest a secret (headersHelper, oauth.clientSecret): secret-named keys masked whole, strings redacted
    for k in list(out):
        if k not in ("env", "headers") and not (k == "args" and isinstance(args, list)):
            out[k] = MASK if _secret_key(k) else _mask_deep(out[k])
    return out


def _secret_key(k):
    return str(k) in _MASK_KEYS or bool(_SECRET_KEY.search(str(k)))


def _mask_deep(v):
    if isinstance(v, dict):
        return {k: (MASK if _secret_key(k) else _mask_deep(x)) for k, x in v.items()}
    if isinstance(v, list):
        return [_mask_deep(x) for x in v]
    return redact(v) if isinstance(v, str) else v


def _front(p):
    """`name`/`description` from a markdown frontmatter (first 4 KB only)."""
    try:
        head = ctxsrc.read_text(p, 4096, errors="replace")
    except OSError:
        return {}
    if not head.startswith("---"):
        return {}
    out, blk = {}, None
    for ln in head.split("\n")[1:]:
        if ln.strip() == "---":
            break
        if blk and ln[:1] in (" ", "\t"):   # YAML block scalar body (`description: |`): fold the indented lines into one
            out[blk] = (out[blk] + " " + ln.strip()).strip()
            continue
        blk = None
        k, sep, v = ln.partition(":")
        if sep and k.rstrip() in ("name", "description"):   # ⚠column-0 keys only: a nested `  name:` is not the agent's
            v = v.strip()
            if v in ("|", ">", "|-", ">-", "|+", ">+"):
                blk, v = k.rstrip(), ""
            out[k.rstrip()] = v.strip("\"'")
    return out


def agent_name(p):
    """Agent id the Agent tool's subagent_type uses: frontmatter `name`, else the file name."""
    return _front(p).get("name") or os.path.splitext(os.path.basename(p))[0]


AGENT_DESC_MAX = 120


def agent_desc(p):
    """One-line frontmatter `description` (<= AGENT_DESC_MAX chars + «…»), or "".
    ⚠Most agent files use a block scalar (`description: |`); _front folds its indented body into one line."""
    d = " ".join((_front(p).get("description") or "").split())
    return d if len(d) <= AGENT_DESC_MAX else d[:AGENT_DESC_MAX].rstrip() + "…"


def known_projects():
    """~/.claude.json `projects` keys that are existing dirs + the cwds of sessions on screen (sorted, unique)."""
    pr = _read_json(ctxsrc.CLAUDE_JSON).get("projects")
    out = set(k for k in (pr if isinstance(pr, dict) else {}) if isinstance(k, str) and os.path.isabs(k) and os.path.isdir(k))
    try:
        # ⚠wait=0: sessions are only a bonus here; with no snapshot each call blocked 0.5 s (empty result is not cached),
        #   ★1.0 s of the first /api/tools after a restart (two calls). A late snapshot fills in on the next call.
        out |= set(k for k in _allowed_cwds(wait=0) if isinstance(k, str) and os.path.isabs(k) and os.path.isdir(k))
    except Exception:   # the session list is a bonus; the config keys alone still work
        return sorted(out)
    return sorted(out)


_SKILL_NAME = re.compile(r"[a-z0-9-]{1,60}")     # fullmatch only; same shape as a pipeline stage agent


def skill_names(proj):
    """[{name, scope}] of skills a pipeline stage may name: <proj>/.claude/skills first, then ~/.claude/skills.
    ⚠Names only (`<base>/skills/<n>/SKILL.md` exists) — SKILL.md is never read. sidereus-off and plugin skills are skipped."""
    out, seen = [], set()
    bases = ([("project", os.path.join(proj, ".claude"))] if proj else []) + [("user", ctxsrc.CLAUDE_DIR)]
    for scope, base in bases:
        d = os.path.join(base, "skills")
        try:
            names = sorted(os.listdir(d))
        except OSError:
            continue
        for n in names:
            if _SKILL_NAME.fullmatch(n) and n not in seen and os.path.isfile(os.path.join(d, n, "SKILL.md")):
                seen.add(n)
                out.append({"name": n, "scope": scope})
    return out


def _md_walk(d):
    """[(rel, abs)] of *.md under `d`, recursive and sorted."""
    out = []
    for base, dirs, files in os.walk(d):
        dirs.sort()
        for f in sorted(files):
            if f.endswith(".md"):
                p = os.path.join(base, f)
                out.append((os.path.relpath(p, d), p))
    return out


def _md_items(base, scope, proj, overrides, prefix="", ro=False, plug_on=True):
    """skill/agent/cmd items under one `.claude`-like dir (`base`), including sidereus-off parked files."""
    out = []
    sk = os.path.join(base, "skills")
    try:
        names = sorted(os.listdir(sk))
    except OSError:
        names = []
    for n in names:
        p = os.path.join(sk, n, "SKILL.md")
        if os.path.isfile(p):
            on = plug_on and (ro or overrides.get(n) != "off")
            out.append(dict(kind="skill", scope=scope, proj=proj, name=prefix + n, path=p, file=p, key=[],
                            on=on, ro=ro, base=base, rel=n, ukey="skill:" + prefix + n))
    for kind, sub in (("agent", "agents"), ("cmd", "commands")):
        for off, d in ((False, os.path.join(base, sub)), (True, os.path.join(base, "sidereus-off", sub))):
            if off and ro:
                continue
            for rel, p in _md_walk(d):
                if kind == "agent":
                    # ⚠Plugins ship agent templates/docs under agents/; only frontmatter-named files are agents
                    if scope == "plugin" and not _front(p):
                        continue
                    nm = agent_name(p)
                else:
                    nm = os.path.splitext(rel)[0].replace(os.sep, ":")
                    # Plugin command that shadows its own skill = one tool: fold into the skill row, uses summed
                    sk_row = next((x for x in out if x["kind"] == "skill" and x["rel"] == nm), None) if scope == "plugin" else None
                    if sk_row is not None:
                        sk_row.setdefault("ukeys", []).append(kind + ":" + prefix + nm)
                        continue
                out.append(dict(kind=kind, scope=scope, proj=proj, name=prefix + nm, path=p, file=p, key=[],
                                on=plug_on and not off, ro=ro, base=base, rel=rel, ukey=kind + ":" + prefix + nm))
    return out


def mcp_keys(nm, plug=""):
    """toolidx keys of one configured server: config name, plugin form, sanitized tool-name form (`a.b` -> `a_b`).
    ⚠Deduped: scan_items sums every key, so a name with nothing to sanitize would count twice. Single source:
    mcp_conn and harness._mcp_rows call this."""
    ks = ["mcp:" + nm] + (["mcp:plugin_%s_%s" % (plug, nm)] if plug else []) + ["mcp:" + _SRV_RE.sub("_", nm)]
    return list(dict.fromkeys(ks))


def _mcp_items(file, key, servers, scope, proj, disabled=(), ro=False, on=True, plug=""):
    out = []
    for n in sorted(servers if isinstance(servers, dict) else {}):
        ks = mcp_keys(str(n), plug)
        out.append(dict(kind="mcp", scope=scope, proj=proj, name=str(n), path=file, file=file,
                        key=list(key) + [n], on=on and n not in disabled, ro=ro, entry=servers[n],
                        ukey=ks[0], ukeys=ks[1:], plug=plug))
    return out


def _hook_items(file, hooks, scope, proj, ro=False, on=True, plug=""):
    # A disabled plugin's hooks.json stays on disk but Claude Code does not load it, so plugin hooks take the plugin's flag.
    out = []
    for ev in sorted(hooks if isinstance(hooks, dict) else {}):
        for i, g in enumerate(hooks[ev] if isinstance(hooks[ev], list) else []):
            if not isinstance(g, dict):
                continue
            m = g.get("matcher")
            nm = str(ev) + (" " + str(m) if isinstance(m, str) and m else "")
            out.append(dict(kind="hook", scope=scope, proj=proj, name=nm, path=file, file=file,
                            key=["hooks", ev, i], on=on, ro=ro, entry=g, ukey="", plug=plug))
    return out


def plugin_on(en, k):
    """Enabled state of plugin id `k` in an enabledPlugins dict: a missing key is enabled (one rule for the list and the toggle)."""
    return bool(en.get(k, True))


def _registry():
    reg = _read_json(os.path.join(ctxsrc.CLAUDE_DIR, "plugins", "installed_plugins.json")).get("plugins")
    return reg if isinstance(reg, dict) else {}


def installed_ids():
    """Plugin ids (`name@marketplace`) listed in installed_plugins.json."""
    return set(k for k in _registry() if isinstance(k, str))


def _plugin_list(user_settings):
    """Installed plugins: [(id, label, install dir, enabled)]."""
    reg = _registry()
    en = user_settings.get("enabledPlugins") if isinstance(user_settings.get("enabledPlugins"), dict) else {}
    out = []
    for k in sorted(reg):
        for inst in (reg[k] if isinstance(reg[k], list) else []):
            d = inst.get("installPath") if isinstance(inst, dict) else None
            if isinstance(d, str) and os.path.isdir(d):
                out.append((str(k), str(k).split("@", 1)[0], d, plugin_on(en, k)))
                break
    return out


def _plugins(user_settings):
    """Installed plugins: [(label, install dir, enabled)] (mcp_conn unpacks three)."""
    return [(lb, d, on) for _k, lb, d, on in _plugin_list(user_settings)]


def _raw_items():
    """Every item with its private fields (file, key, entry, base, rel). Deduped by id."""
    cd = ctxsrc.CLAUDE_DIR
    us_path = os.path.join(cd, "settings.json")
    us = _read_json(us_path)
    ov = us.get("skillOverrides") if isinstance(us.get("skillOverrides"), dict) else {}
    items = _md_items(cd, "user", "", ov)
    cj = _read_json(ctxsrc.CLAUDE_JSON)
    items += _mcp_items(ctxsrc.CLAUDE_JSON, ["mcpServers"], cj.get("mcpServers"), "user", "")
    items += _hook_items(us_path, us.get("hooks"), "user", "")
    ul = os.path.join(cd, "settings.local.json")
    items += _hook_items(ul, _read_json(ul).get("hooks"), "user", "", ro=True)
    cjp = cj.get("projects") if isinstance(cj.get("projects"), dict) else {}
    home_rc = os.path.realpath(cd)
    for proj in known_projects():
        base = os.path.join(proj, ".claude")
        if os.path.realpath(base) == home_rc:
            continue
        loc_path = os.path.join(base, "settings.local.json")
        loc = _read_json(loc_path)
        pov = loc.get("skillOverrides") if isinstance(loc.get("skillOverrides"), dict) else {}
        items += _md_items(base, "project", proj, pov)
        pj = cjp.get(proj) if isinstance(cjp.get(proj), dict) else {}
        items += _mcp_items(ctxsrc.CLAUDE_JSON, ["projects", proj, "mcpServers"], pj.get("mcpServers"), "project", proj)
        dis = set(x for v in (loc.get("disabledMcpjsonServers"), pj.get("disabledMcpjsonServers"))
                  for x in (v if isinstance(v, list) else []) if isinstance(x, str))   # ⚠a non-list value is ignored, not a crash
        mj = os.path.join(proj, ".mcp.json")
        items += _mcp_items(mj, ["mcpServers"], _read_json(mj).get("mcpServers"), "project", proj, disabled=dis)
        sp = os.path.join(base, "settings.json")
        items += _hook_items(sp, _read_json(sp).get("hooks"), "project", proj, ro=True)
        items += _hook_items(loc_path, loc.get("hooks"), "project", proj)
    for pid, label, d, on in _plugin_list(us):
        pi = _md_items(d, "plugin", "", {}, prefix=label + ":", ro=True, plug_on=on)
        mj = os.path.join(d, ".mcp.json")
        pi += _mcp_items(mj, ["mcpServers"], _read_json(mj).get("mcpServers"), "plugin", "", ro=True, on=on, plug=label)
        hj = os.path.join(d, "hooks", "hooks.json")
        pi += _hook_items(hj, _read_json(hj).get("hooks"), "plugin", "", ro=True, on=on, plug=label)
        items += [dict(x, plug=label, plugId=pid) for x in pi]   # plugId = the enabledPlugins key «Disable»/«Enable» writes
    out, seen = [], set()
    for it in items:
        if not encodes(it):
            continue
        it["id"] = make_id(it["kind"], it["file"], it["key"])
        if it["id"] not in seen:
            seen.add(it["id"])
            out.append(it)
    return out


def item_by_id(item_id):
    """Private item dict (kind, scope, name, path, file, key, proj, on, ro, base, rel, entry) or None."""
    if not isinstance(item_id, str) or ":" not in item_id or item_id.split(":", 1)[0] not in KINDS:
        return None
    for it in _raw_items():
        if it["id"] == item_id:
            return it
    return None


def _item_bytes(it):
    if it["kind"] in ("mcp", "hook"):
        # ⚠surrogatepass: json.loads accepts a lone "\ud800" in any JSON config; a strict encode raised here,
        # outside every per-platform guard, and dropped all Claude Code (scan_items) or extra-CLI (scan_all) rows.
        return len(json.dumps(it.get("entry"), ensure_ascii=False).encode("utf-8", "surrogatepass"))
    return _size(it["path"])


def _flags(rows):
    by = {}
    for r in rows:
        by.setdefault(r["kind"], []).append(r)
    for kind, rs in by.items():
        cnt = {}
        for r in rs:
            cnt[r["name"]] = cnt.get(r["name"], 0) + 1
        names = sorted(cnt)
        low, near, sm = [n.lower() for n in names], set(), difflib.SequenceMatcher(None)
        # ⚠Same pairs as ratio(a, b) for a before b: ratio() is not symmetric, so `a` stays seq1. seq2 is set once per `b`
        #   (difflib caches its index) and the documented upper bounds skip most pairs: ★14,661 pairs 0.24 -> 0.02 s per call.
        for j, b in enumerate(low):
            sm.set_seq2(b)
            for i in range(j):
                sm.set_seq1(low[i])
                if sm.real_quick_ratio() >= NEAR_RATIO and sm.quick_ratio() >= NEAR_RATIO and sm.ratio() >= NEAR_RATIO:
                    near.update((names[i], names[j]))
        for r in rs:
            f = []
            if kind != "hook" and r["on"] and not r["uses"]:
                f.append("unused")
            if cnt[r["name"]] > 1:
                f.append("dup")
            if r["name"] in near:
                f.append("near")
            r["flags"] = f
    # Claude Code loads one agent per name, project .claude/agents over ~/.claude/agents (plugin agents are
    # namespaced, so they never collide). Only the user row is marked: in the listed projects it is not the one used.
    # Skills are left out: their documented order is the reverse (personal over project).
    by_proj = {}
    for r in by.get("agent", []):
        if r["scope"] == "project" and r["on"] and r["proj"]:
            by_proj.setdefault(r["name"], []).append(r["proj"])
    for r in by.get("agent", []):
        if r["scope"] == "user" and r["on"] and r["name"] in by_proj:
            r["flags"].append("shadow")
            r["shadowBy"] = sorted(set(by_proj[r["name"]]))


def scan_items(days=30):
    """Public rows for GET /api/tools: names, paths (~-abbreviated), sizes, usage — no config text."""
    uses = tool_uses(days)
    try:
        hl = hook_load(days)
    except Exception:   # ⚠unknown, not 0: a failed read leaves hook Load null
        hl = None
    if scanning(days) or not isinstance(hl, dict):
        hl = None   # ⚠partial index: a hook Load of 0 would read as «injects nothing»
    else:
        hl = {k: v for k, v in hl.items() if isinstance(k, str) and isinstance(v, dict)}
    shas = {}
    rows, hks = [], []
    for it in _raw_items():
        us = [uses.get(k) or {} for k in [it["ukey"]] + it.get("ukeys", []) if k]
        u = {"n": sum(int(x.get("n") or 0) for x in us), "last": max([int(x.get("last") or 0) for x in us] or [0])}
        n = _item_bytes(it)
        if it["file"] not in shas:
            shas[it["file"]] = _list_sha(it["file"])
        rows.append({"id": it["id"], "kind": it["kind"], "name": it["name"], "scope": it["scope"],
                     "proj": _abbrev(it["proj"]) if it["proj"] else "", "path": _abbrev(it["path"]),
                     "bytes": n, "tok": ctxsrc._tok(n), "on": it["on"], "ro": it["ro"],
                     "uses": int(u.get("n") or 0), "last": int(u.get("last") or 0), "sha": shas[it["file"]],
                     "load": None, "loadB": None, "loadPart": None, "plug": it.get("plug") or "", "plugId": it.get("plugId") or ""})
        if it["kind"] in ("skill", "agent", "cmd"):
            b = md_load_bytes(it)
            rows[-1].update(loadB=b, load=None if b is None else ctxsrc._tok(b), loadPart=None if b is None else ctxsrc._tok(b))
        elif it["kind"] == "hook" and hl is not None:
            ks = hook_keys(it["key"][1], it["entry"].get("matcher"), hl)
            hks.append((rows[-1], ks))
            n = sum(int(hl[k].get("n") or 0) for k in ks)
            b = int(round(sum(int(hl[k].get("bytes") or 0) for k in ks) / n)) if n > 0 else 0
            rows[-1].update(loadB=b, load=ctxsrc._tok(b))
    _parts(hks, hl)
    _flags(rows)
    rows.sort(key=lambda r: (KINDS.index(r["kind"]), r["scope"], r["name"].lower(), r["path"]))
    return rows


def _parts(hks, hl):
    """`loadPart` (tokens) = a hook row's share of the totals: each `hookctx:` key's average bytes per run split evenly
    among the on rows that claim it, so every key counts once in any sum. ⚠Key sets overlap (no matcher vs `startup`):
    grouping by equal sets double-counted. An off row is priced as one more claimant (it stays out of `load_total`)."""
    claim = {}
    for r, ks in hks:
        for k in ks if r["on"] else ():
            claim[k] = claim.get(k, 0) + 1
    for r, ks in hks:
        b = 0.0
        for k in ks:
            n = int(hl[k].get("n") or 0)
            if n > 0:
                b += int(hl[k].get("bytes") or 0) / n / max(1, claim.get(k, 0) + (0 if r["on"] else 1))
        r["loadPart"] = round(b / ctxsrc.CTX_BYTES_PER_TOK, 2)


def _load_sum(rows):
    """Sum of `loadPart` over rows with a known Load, rounded; None when none is known (unknown is not 0)."""
    ls = [r["loadPart"] for r in rows if r.get("loadPart") is not None]
    return int(round(sum(ls))) if ls else None


def load_total(rows):
    """Load of every on row (a disabled plugin's rows are off, so excluded)."""
    return _load_sum([r for r in rows if r.get("on")])


def plugin_sums(rows):
    """[{name, id, on, n, load, uses}] per plugin, sorted: item count, Load sum (off rows included), 30-day uses sum.
    ⚠Keyed by (label, id): one label from two marketplaces is two plugins, each toggled by its own id."""
    by = {}
    for r in rows:
        if r.get("plug"):
            by.setdefault((r["plug"], r.get("plugId") or ""), []).append(r)
    return [{"name": p, "id": pid, "on": any(r.get("on") for r in rs), "n": len(rs), "load": _load_sum(rs),
             "uses": sum(int(r.get("uses") or 0) for r in rs)} for (p, pid), rs in sorted(by.items())]


def hook_text(ev, g):
    """One hook group as text: event, matcher, redacted commands (shared with toolinv_ext)."""
    lines = ["event: " + str(ev), "matcher: " + str(g.get("matcher") or "")]
    for h in (g.get("hooks") if isinstance(g.get("hooks"), list) else []):
        if isinstance(h, dict):
            lines.append("command: " + redact(str(h.get("command") or h.get("type") or "")))
    return "\n".join(lines)


def file_text(path, roots, max_bytes=TOOL_FILE_MAX):
    """(200, text) or (code, error body). ⚠A symlinked file may point anywhere: served only when its real path is
    inside one of `roots`, never a transcript (.jsonl), never over `max_bytes`."""
    rp = os.path.realpath(path)
    rr = [os.path.realpath(x) for x in roots if x]
    if rp.endswith(".jsonl") or not any(rp == r or rp.startswith(r.rstrip(os.sep) + os.sep) for r in rr):
        return 404, {"ok": False, "msg": "File not found."}
    if _size(path) > max_bytes:
        return 413, {"ok": False, "msg": "The file is too large."}
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return 200, f.read()
    except OSError:
        return 404, {"ok": False, "msg": "File not found."}


def tool_file(item_id):
    """(code, body) for GET /api/tools/file — one item's text: .md as is, MCP masked, hook redacted."""
    it = item_by_id(item_id)
    if not it:
        return 404, {"ok": False, "msg": "No such item."}
    try:
        mt = os.stat(it["file"]).st_mtime
    except OSError:
        return 404, {"ok": False, "msg": "File not found."}
    if it["kind"] == "mcp":
        text = json.dumps(mask_mcp(it["entry"]), ensure_ascii=False, indent=2)
    elif it["kind"] == "hook":
        text = hook_text(it["key"][1], it["entry"])
    else:
        # Serve only inside ~/.claude or the item's project
        code, text = file_text(it["path"], [ctxsrc.CLAUDE_DIR, it["proj"]])
        if code != 200:
            return code, text
    return 200, {"ok": True, "id": it["id"], "kind": it["kind"], "text": utf8_text(text), "sha": _sha(it["file"]), "mtime": mt}
