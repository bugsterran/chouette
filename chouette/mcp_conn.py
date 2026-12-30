"""Token tab «Connections»: the MCP servers one session can load, with that session's own evidence (GET /api/mcp-conn).

⚠Metadata only: server names, scope, transport, status words, error codes and counts leave this module.
  Config values (command/args/env/url/headers), Claude Code failure text and Codex `arguments`/`result`/`error`
  are never read into a result.
⚠Files only: never runs `claude mcp`, `pi mcp list` or an MCP server, never connects to one (AGENTS.md rule 7).
Claude Code: config from `toolinv._raw_items` + per-session evidence from `toolidx.session_mcp`; the same two reads
  feed `kinds` (skills + slash commands, agents, hook events: names · scope · abbreviated path · matcher · counts).
Codex: config.toml `[mcp_servers.*]` names + the session's rollout `item_completed` McpToolCall items (server/status only).
pi: mcp.json names + per-server calls from the Chouette pi extension (`ext_store.ext_mcp`; pi's session file shows
  only `codemode`). ok/fail needs the extension's `is_error` flag; a hook-less row or an older extension = unknown.
pi/Codex/Gemini `kinds`: `toolinv_ext.session_items` (CLI home + the session's project); no per-item call source, so n/last null.
Gemini: settings.json mcpServers (user · project) + extension gemini-extension.json, off = in `mcp.excluded` (union)
  or outside `mcp.allowed` (intersection; `plat_gemini.mcp_on`); no call or
  connect record is read, so every server is unknown with n null and counts false.
"""
import glob
import json
import os
import re
import threading
import time

from chouette import ctxsrc, ext_store, plat_codex, plat_gemini, plat_pi, toolidx, toolinv, toolinv_ext
from chouette import agents, bgtasks   # ⚠called through the module so test patches on boot_time/_agent_meta/_ended_turn apply
from chouette.claude_roots import projects_dirs
from chouette.gitinfo import _git_root
from chouette.sessions import sessions_rows
from chouette.transcript import iso_epoch

MC_DAYS = 30                 # Claude Code evidence window (same default as the Tools tab)
MC_TTL_S = 10                # per-session result cache; the page polls
MC_CACHE_N = 64              # cached session results / Codex rollout files kept
MC_NAME_MAX = 120
MC_JSON_MAX = 1 << 20        # mcp.json / trust.json bytes read at most (larger -> treated as unreadable)
MC_PLATS = ("cc", "cx", "pi", "gm")
MC_SCOPES = ("project", "user", "plugin", "managed", "cloud", "seen")
MC_STATES = ("ok", "fail", "auth", "unknown")
MC_KINDS = ("skill", "agent", "hook")   # `kinds` block; the Skills chip also holds slash commands (kind cmd)
MC_KIND_MAX = 150            # nodes per kind; used items are kept first, `more` = dropped count
MC_SUB_MAX, MC_FILE_MAX = 20, 10   # hook node: hookName rows · configured entries listed
_NAME_OK = re.compile(r"[^\x00-\x1f\x7f]{1,%d}" % MC_NAME_MAX)
# "body": sid -> (computed at, body) · "cx": rollout path -> {"sz", "off", "ev": {call id: (server, ok, ts)}}
_MC_CACHE = {"body": {}, "cx": {}}
_MC_LOCK = threading.Lock()
_now = time.time


def _cap_put(d, k, v):
    if k not in d and len(d) >= MC_CACHE_N:
        d.pop(next(iter(d)))
    d[k] = v


def _read_json(p):
    try:
        d = json.loads(ctxsrc.read_text(p, errors="replace", encoding="utf-8", cap=MC_JSON_MAX))
    except (OSError, ValueError):
        return {}
    return d if isinstance(d, dict) else {}


def _transport(e):
    t = e.get("type") if isinstance(e, dict) else None
    if t in ("stdio", "http", "sse"):
        return t
    if not isinstance(e, dict):
        return ""
    return "stdio" if isinstance(e.get("command"), str) else "http" if isinstance(e.get("url"), str) else ""


def _plug_name(root):
    """Plugin name from its install dir (cache/<market>/<plugin>/<version>/ -> <plugin>); same rule as harness."""
    pn = os.path.basename(root.rstrip(os.sep)) if root else ""
    if re.match(r"^\d", pn):
        pn = os.path.basename(os.path.dirname(root.rstrip(os.sep)))
    return pn[:MC_NAME_MAX]


def _row(nm, scope, plug, tr, on, state="unknown", err="", at=0, n=None, last=None):
    return {"name": nm, "scope": scope, "plug": plug, "transport": tr, "on": bool(on), "state": state,
            "err": err, "at": int(at), "n": n, "last": last}


def _cc_state(keys, st, auth):
    """(state, err, at) from the key whose evidence is newest; no evidence = unknown, never ok."""
    best = None
    for k in keys:
        h = st.get(k)
        if not h:
            continue
        s = h.get("status")
        at = h.get("fail_at") if s == "fail" else auth.get(k, 0) if s == "auth" else h.get("ok_at")
        if s in ("ok", "fail", "auth") and (best is None or int(at or 0) > best[2]):
            best = (s, h.get("err") or "" if s == "fail" else "", int(at or 0))
    return best or ("unknown", "", 0)


def _loadable(it, cw):
    """Item a session in realpath `cw` loads: user · managed · enabled plugin · project whose proj is exactly cwd (every kind)."""
    return bool(it["scope"] in ("user", "managed") or (it["scope"] == "plugin" and it["on"])
                or (it["scope"] == "project" and cw and it["proj"] and os.path.realpath(it["proj"]) == cw))


def _cc(ev, raw, cwd):
    uses, st, auth = ev.get("uses") or {}, ev.get("st") or {}, ev.get("auth") or {}
    cw = os.path.realpath(cwd) if cwd else ""
    rank = {"project": 0, "user": 1, "plugin": 2}
    items = [it for it in raw if it["kind"] == "mcp" and _loadable(it, cw)]
    rows, used, names = [], set(), set()
    for it in sorted(items, key=lambda x: rank.get(x["scope"], 3)):   # ⚠project config wins over a user server of that name
        nm = str(it["name"])[:MC_NAME_MAX]
        plug = _plug_name(os.path.dirname(it["file"])) if it["scope"] == "plugin" else ""
        if not plug and nm in names:
            continue
        names.add(nm)
        keys = toolinv.mcp_keys(nm, plug)
        used.update(keys)
        n = sum(int((uses.get(k) or {}).get("n") or 0) for k in keys)
        last = max(int((uses.get(k) or {}).get("last") or 0) for k in keys)
        rows.append(_row(nm, it["scope"], plug, _transport(it.get("entry")), it["on"], *_cc_state(keys, st, auth), n=n, last=last))
    for k in sorted((set(uses) | set(st)) - used):   # evidence of a server not configured for this cwd
        nm = k[4:]
        u = uses.get(k) or {}
        rows.append(_row(nm, "cloud" if nm.startswith("claude_ai_") else "seen", "", "", True, *_cc_state([k], st, auth),
                         n=int(u.get("n") or 0), last=int(u.get("last") or 0)))
    return rows, bool(ev.get("scanning")), True


def _sum(use, keys):
    us = [use.get(k) or {} for k in keys]
    return sum(int(u.get("n") or 0) for u in us), max([int(u.get("last") or 0) for u in us] or [0])


def _md_rows(items, use, pre):
    """Skill/cmd (pre "skill:") or agent (pre "agent:") rows, one per name: project > user > plugin, skill before cmd.
    Keys = toolinv ukey + ukeys (+ the skill/cmd mirror). Keys of no loadable item: `skill:`/`agent:` -> scope seen;
    `cmd:` dropped (built-ins such as /clear). ⚠Names, scope, abbreviated path and counts only — never file text."""
    rows, names, used, sk = [], set(), set(), pre == "skill:"
    for it in sorted(items, key=lambda x: (MC_SCOPES.index(x["scope"]), x["kind"] != "skill")):
        nm = str(it["name"])[:MC_NAME_MAX]
        ks = [k for k in [it["ukey"]] + list(it.get("ukeys") or []) if k]
        ks = toolinv._mirror(ks) if sk else ks
        used.update(ks)
        if nm in names:
            continue
        names.add(nm)
        n, last = _sum(use, ks)
        r = {"name": nm, "scope": it["scope"], "plug": _plug_name(it["base"]) if it["scope"] == "plugin" else "",
             "path": toolinv._abbrev(it["path"]), "n": n, "last": last}
        rows.append(dict(r, kind=it["kind"]) if sk else _with_run(r, use, ks))
    for k in sorted(k for k in use if k.startswith(pre) and k not in used):
        nm = k[len(pre):][:MC_NAME_MAX]
        if nm in names or not _NAME_OK.fullmatch(nm or "\0"):
            continue
        names.add(nm)
        n, last = _sum(use, toolinv._mirror([k]) if sk else [k])
        r = {"name": nm, "scope": "seen", "plug": "", "path": "", "n": n, "last": last}
        rows.append(dict(r, kind="skill") if sk else _with_run(r, use, [k]))
    return rows


def _agent_run(row):
    """{agent:<type>: distinct running aids} for one session row. Running = an aid in the row's own `sub` list (the
    session list's judgment: retired · RUN_STALE_S · revive · dead session = []) whose log is not an ended turn and
    was written after boot. ⚠Never a log-mtime window: a resumed agent writes no new dispatch, and an ended one stayed
    «Live» for the whole window. Meta sidecar agentType + stat + the cached tail-shape check only — never log text."""
    sid = str(row.get("sid") or "")
    aids = set(s["aid"] for s in (row.get("sub") or [])
               if isinstance(s, dict) and isinstance(s.get("aid"), str) and s["aid"])
    if not (sid and aids):
        return {}
    dirs = [d for root in projects_dirs(toolidx.CLAUDE_PROJECTS)
            for d in glob.glob(os.path.join(glob.escape(root), "*", glob.escape(sid))) if os.path.isdir(d)]
    bt, seen = agents.boot_time(), {}
    for d in dirs:
        for m in agents._agent_meta(d).values():
            aid, ty, f = m.get("_id") or "", m.get("agentType"), m.get("_file") or ""
            if aid not in aids or not (isinstance(ty, str) and ty.strip()):
                continue
            try:
                mt = os.path.getmtime(f)
            except OSError:
                continue
            # ⚠`_retired` waits SUB_DONE_QUIET_S before dropping an ended turn from `sub`; checking it here closes that gap.
            if (bt and mt < bt) or bgtasks._ended_turn(f, mt):
                continue
            seen.setdefault("agent:" + ty.strip(), set()).add(aid)
    return dict((k, len(v)) for k, v in seen.items())


def _with_agent_run(ev, row):
    """`ev` with `run` (count of running agents, `_agent_run`) on this session's dispatched agent keys.
    ⚠New `kinds` dict: `ev["kinds"]` is shared with toolidx's per-session fallback cache."""
    run, kinds = _agent_run(row), ev.get("kinds") or {}
    return dict(ev, kinds=dict((k, dict(v, run=run[k]) if k in run else v) for k, v in kinds.items())) if run else ev


def _with_run(r, use, keys):
    """Agent row + `run` (agents of this type running now) only when > 0 — «Live» reads it, never a time window.
    ⚠`last` stays the dispatch time — the count text reads «N · ago» of it."""
    n = sum(int((use.get(k) or {}).get("run") or 0) for k in keys)
    return dict(r, run=n) if n > 0 else r


def _hook_rows(items, use):
    """One node per hook event: configured entries (scope · path · matcher) + this session's runs per hookName.
    ⚠Counts `hook:` keys only — `hookc:`/`hookctx:` are the same run recorded again. Never the command or its output.
    ⚠No `hook:` record = n/last None: the CLI writes none for a silent hook, so 0 would claim it never ran.
    `off` (toolinv.mark_off code) per entry; on the node only when every configured entry is off, those past MC_FILE_MAX included."""
    evs, offs = {}, {}
    for it in sorted(items, key=lambda x: MC_SCOPES.index(x["scope"])):
        e, g = str(it["key"][1])[:MC_NAME_MAX], it.get("entry") or {}
        plug = _plug_name(os.path.dirname(os.path.dirname(it["file"]))) if it["scope"] == "plugin" else ""
        d = evs.setdefault(e, {"name": e, "scope": it["scope"], "plug": plug, "path": toolinv._abbrev(it["path"]),
                               "files": [], "subs": {}, "n": None, "last": None})
        m = g.get("matcher") if isinstance(g, dict) else None
        if len(d["files"]) < MC_FILE_MAX or it["scope"] == "managed":   # sorted last, so the cap would hide it first
            d["files"].append({"scope": it["scope"], "path": toolinv._abbrev(it["path"]),
                               "matcher": m[:MC_NAME_MAX] if isinstance(m, str) else "", **({"off": it["off"]} if it.get("off") else {})})
        offs.setdefault(e, []).append(it.get("off") or "")
    for e, why in offs.items():
        if all(why):
            evs[e]["off"] = why[0]
    for k, u in use.items():
        hn = k[5:][:MC_NAME_MAX]
        if not (k.startswith("hook:") and _NAME_OK.fullmatch(hn or "\0")):
            continue
        e = hn.partition(":")[0]
        d = evs.get(e) or evs.setdefault(e, {"name": e, "scope": "seen", "plug": "", "path": "", "files": [], "subs": {},
                                             "n": None, "last": None})
        n, last = int(u.get("n") or 0), int(u.get("last") or 0)
        d["n"], d["last"], d["subs"][hn] = (d["n"] or 0) + n, max(d["last"] or 0, last), {"name": hn, "n": n, "last": last}
    for d in evs.values():
        d["subs"] = sorted(d["subs"].values(), key=lambda s: (-s["n"], s["name"]))[:MC_SUB_MAX]
    return list(evs.values())


def _kind_cap(rows):
    """Display order (scope, plug, name) so nodes do not jump on a poll; past MC_KIND_MAX the used items stay, `more` = dropped."""
    rows.sort(key=lambda r: (MC_SCOPES.index(r["scope"]), r["plug"], r["name"].lower()))
    if len(rows) > MC_KIND_MAX:
        # stable: ties keep display order · ⚠pi/Codex n is None (unknown), and -None raises
        keep = set(id(r) for r in sorted(rows, key=lambda r: -(r["n"] or 0))[:MC_KIND_MAX])
        out = [r for r in rows if id(r) in keep]
        return {"supported": True, "items": out, "more": len(rows) - len(out)}
    return {"supported": True, "items": rows, "more": 0}


def _plug_on_dirs(acct=None):
    """realpaths of enabled plugin dirs. ⚠toolinv marks every plugin hook on (the Tools view), so the hook filter is here."""
    us = toolinv._read_json(os.path.join(acct or ctxsrc.CLAUDE_DIR, "settings.json"))
    return set(os.path.realpath(d) for _lb, d, on in toolinv._plugins(us, acct) if on)


def _cc_kinds(ev, raw, cwd, acct=None):
    """`kinds` block of a Claude Code session: skills (+ slash commands), agents and hook events it loads, with its own counts."""
    use, cw = ev.get("kinds") or {}, os.path.realpath(cwd) if cwd else ""
    items = [it for it in raw if it["kind"] in ("skill", "cmd", "agent", "hook") and _loadable(it, cw)
             and (it["kind"] == "hook" or it["on"])]   # skillOverrides off / chouette-off = not loadable
    if any(it["kind"] == "hook" and it["scope"] == "plugin" for it in items):
        on = _plug_on_dirs(acct)
        items = [it for it in items if not (it["kind"] == "hook" and it["scope"] == "plugin")
                 or os.path.realpath(os.path.dirname(os.path.dirname(it["file"]))) in on]
    return {"skill": _kind_cap(_md_rows([it for it in items if it["kind"] in ("skill", "cmd")], use, "skill:")),
            "agent": _kind_cap(_md_rows([it for it in items if it["kind"] == "agent"], use, "agent:")),
            "hook": _kind_cap(_hook_rows(toolinv.mark_off([it for it in items if it["kind"] == "hook"], cwd or "", acct), use))}


def _kinds_none():
    """Other CLIs, or a pi/Codex/Gemini inventory that failed to read: unknown, never an empty zero."""
    return dict((k, {"supported": False, "items": [], "more": 0}) for k in MC_KINDS)


def _ext_proj(cwd, sub):
    """Project dir a pi/Codex/Gemini session reads `<sub>` (".pi"/".codex"/".gemini") from: realpath of cwd, else of its git root; "" = none."""
    for p in ((cwd, _git_root(cwd)) if cwd else ()):
        rp = os.path.realpath(p) if p else ""
        if rp and os.path.isdir(os.path.join(rp, sub)):
            return rp
    return ""


def _ext_md(items, sk):
    """Skill+cmd (sk) or agent rows, one per name: project before user, skill before cmd. n/last None: no count source."""
    rows, names = [], set()
    for it in sorted(items, key=lambda x: (MC_SCOPES.index(x["scope"]), x["kind"] != "skill")):
        nm = str(it["name"])[:MC_NAME_MAX]
        if nm in names or not _NAME_OK.fullmatch(nm or "\0"):
            continue
        names.add(nm)
        r = {"name": nm, "scope": it["scope"], "plug": "", "path": toolinv._abbrev(it["path"]), "n": None, "last": None}
        rows.append(dict(r, kind=it["kind"]) if sk else r)
    return rows


def _ext_hooks(items):
    """Codex: one node per hooks.json event (configured groups as files). pi: one node per extension name.
    ⚠Not `_hook_rows` (pi extension rows have key == [], so key[1] raises) nor `_md_rows` (writes 0 counts).
    ⚠Name, scope, abbreviated path and matcher only — never the hook command or extension code."""
    evs = {}
    for it in sorted(items, key=lambda x: MC_SCOPES.index(x["scope"])):
        key = it.get("key") or []
        nm = str(it["name"] if it.get("ext") else key[1] if len(key) > 1 else "")[:MC_NAME_MAX]
        if not _NAME_OK.fullmatch(nm or "\0"):
            continue
        g = it.get("entry")
        m = g.get("matcher") if isinstance(g, dict) else None
        path = toolinv._abbrev(it["path"])
        d = evs.setdefault(nm, {"name": nm, "scope": it["scope"], "plug": "", "path": path, "files": [], "subs": [],
                                "n": None, "last": None})
        if len(d["files"]) < MC_FILE_MAX:
            d["files"].append({"scope": it["scope"], "path": path, "matcher": m[:MC_NAME_MAX] if isinstance(m, str) else ""})
    return list(evs.values())


def _ext_kinds(items):
    """`kinds` of a pi/Codex/Gemini session from toolinv_ext.session_items; `counts: False` = per-item calls are not recorded."""
    return {"skill": dict(_kind_cap(_ext_md([it for it in items if it["kind"] in ("skill", "cmd")], True)), counts=False),
            "agent": dict(_kind_cap(_ext_md([it for it in items if it["kind"] == "agent"], False)), counts=False),
            "hook": dict(_kind_cap(_ext_hooks([it for it in items if it["kind"] == "hook"])), counts=False)}


def _ext_session_kinds(plat, cwd, sub):
    items = toolinv_ext.session_items(plat, _ext_proj(cwd, sub))
    return _kinds_none() if items is None else _ext_kinds(items)


def _gm_transport(e):
    """⚠Same key-presence rule as plat_gemini._mcp_items (harness map): Gemini `url` is SSE, `httpUrl` is HTTP, so not `_transport`."""
    return "http" if "httpUrl" in e else "sse" if "url" in e else "stdio" if "command" in e else ""


def _gm_json(p):
    """A Gemini JSON config: {} when missing, None when it exists but is not a JSON object (half-written, unreadable,
    or JSONC with `//` comments, which Gemini itself accepts) — unknown, never an empty inventory."""
    if not os.path.exists(p):
        return {}
    try:
        d = json.loads(ctxsrc.read_text(p, errors="replace", cap=MC_JSON_MAX))   # same cap and BOM rule as plat_gemini._load_json
    except (OSError, ValueError):
        return None
    return d if isinstance(d, dict) else None


def _gm(cwd):
    """(servers, kinds, ok) of a Gemini session from one `toolinv_ext.session_items` read (user · project · extension).
    Gemini logs no per-server calls or connect results here, so every server is unknown with n/last None.
    ⚠Only name, scope, extension folder, transport word and on/off leave — never the entry (command/args/env/url/headers)."""
    proj, r = _ext_proj(cwd, ".gemini"), plat_gemini.root()
    cfgs = ([os.path.join(r, "settings.json")] + ([os.path.join(proj, ".gemini", "settings.json")] if proj else [])
            + sorted(glob.glob(os.path.join(r, "extensions", "*", "gemini-extension.json"))))
    parsed = [_gm_json(p) for p in cfgs]
    # ⚠plat_gemini._load_json reads an unparsable file as {}: here that would list no servers and show «0», so it is unknown
    if any(d is None for d in parsed):
        return [], _kinds_none(), False
    items = toolinv_ext.session_items("gm", proj, toolinv_ext.SESSION_KINDS + ("mcp",))
    if items is None:
        return [], _kinds_none(), False
    # Gemini applies every scope's mcp.excluded (union) and mcp.allowed (intersection) to every server, so on/off is
    # recomputed here: toolinv_ext (no single project) applies the project's lists to project servers only.
    # ⚠Not `it["on"] and ...`: an empty intersection lifts the limit, enabling servers the user list alone turned off.
    cf = [parsed[0]] + ([parsed[1]] if proj else [])
    ex, al = plat_gemini.mcp_excluded(*cf), plat_gemini.mcp_allowed(*cf)
    rows, seen = [], set()
    for it in sorted((x for x in items if x["kind"] == "mcp"), key=lambda x: MC_SCOPES.index(x["scope"])):   # project > user > plugin
        nm = str(it["name"])[:MC_NAME_MAX]
        if nm in seen or not _NAME_OK.fullmatch(nm or "\0"):
            continue
        seen.add(nm)
        plug = os.path.basename(os.path.dirname(it["file"]))[:MC_NAME_MAX] if it["scope"] == "plugin" else ""
        e = it.get("entry") if isinstance(it.get("entry"), dict) else {}
        rows.append(_row(nm, it["scope"], plug, _gm_transport(e), plat_gemini.mcp_on(it["name"], ex, al)))
    return rows, _ext_kinds([it for it in items if it["kind"] != "mcp"]), True


def _cx_files(sid):
    r = plat_codex.root()
    pats = (os.path.join(r, "sessions", "*", "*", "*", "rollout-*-%s.jsonl" % sid),
            os.path.join(r, "archived_sessions", "rollout-*-%s.jsonl" % sid),
            os.path.join(r, "archived_sessions", "*", "*", "*", "rollout-*-%s.jsonl" % sid))
    return sorted(set(p for pat in pats for p in glob.glob(pat)))


def _cx_scan(p, size):
    """New McpToolCall completions of one rollout since the last read (call under _MC_LOCK).
    ⚠Only payload.item.id (dedup key) / server / status and the line timestamp are read; arguments/result/error are not."""
    c = _MC_CACHE["cx"].get(p)
    if c is None or size < c["off"]:
        c = {"sz": -1, "off": 0, "ev": {}}
    if size != c["sz"]:
        with open(p, "rb") as f:
            f.seek(c["off"])
            raw = f.read(max(0, size - c["off"]))
        end = raw.rfind(b"\n") + 1
        for ln in raw[:end].split(b"\n"):
            if b'"McpToolCall"' not in ln or b'"item_completed"' not in ln:
                continue
            try:
                d = json.loads(ln)
            except ValueError:
                continue
            pl = d.get("payload") if isinstance(d, dict) else None
            it = pl.get("item") if isinstance(pl, dict) else None
            if not (isinstance(it, dict) and pl.get("type") == "item_completed" and it.get("type") == "McpToolCall"):
                continue
            srv, status, cid = it.get("server"), it.get("status"), it.get("id")
            if isinstance(srv, str) and _NAME_OK.fullmatch(srv.strip() or "\0") and status in ("completed", "failed"):
                key = cid if isinstance(cid, str) and cid else "%s#%d" % (p, c["off"] + raw.find(ln))
                c["ev"][key[:200]] = (srv.strip(), status == "completed", iso_epoch(d.get("timestamp"), 0.0))
        c["off"] += end
        c["sz"] = size if end == len(raw) else -1
    _cap_put(_MC_CACHE["cx"], p, c)
    return c["ev"]


def _cx(sid, cwd):
    if not plat_codex._SID_CH.fullmatch(sid):
        return [], False, False
    ev, whole, files = {}, True, _cx_files(sid)
    for p in files:
        try:
            size = os.path.getsize(p)
            if size > plat_codex.SCAN_MAX:
                whole = False          # ⚠skipped file: counts unknown, never a short count
                continue
            with _MC_LOCK:
                ev.update(_cx_scan(p, size))     # same call id in a live + archived copy counts once
        except OSError:
            whole = False
    counts = whole and bool(files)     # no rollout found = counts unknown, not zero
    agg = {}
    for srv, ok, ts in ev.values():
        a = agg.setdefault(srv, [0, 0.0, True])
        a[0] += 1
        if ts >= a[1]:
            a[1], a[2] = ts, ok
    r = plat_codex.root()
    rows, seen = [], set()
    cfgs = [("project", os.path.join(cwd, ".codex", "config.toml"))] if cwd else []
    for scope, cfg in cfgs + [("user", os.path.join(r, "config.toml"))]:
        for nm, tr, on in plat_codex.toml_mcp(cfg):
            if nm in seen:
                continue
            seen.add(nm)
            rows.append(_cx_row(nm, scope, tr, on, agg.get(nm), counts))
    for nm in sorted(set(agg) - seen):
        rows.append(_cx_row(nm[:MC_NAME_MAX], "seen", "", True, agg[nm], counts))
    return rows, False, counts


def _cx_row(nm, scope, tr, on, a, counts):
    if not a:   # configured, never called: Codex logs no startup connect, so unchecked
        return _row(nm, scope, "", tr, on, n=0 if counts else None, last=None)
    return _row(nm, scope, "", tr, on, "ok" if a[2] else "fail", "", a[1], a[0] if counts else None, int(a[1]))


def _pi_trusted(r, cwd):
    tr = _read_json(os.path.join(r, "trust.json"))
    want = set(os.path.realpath(x) for x in (cwd, _git_root(cwd)) if x)
    return any(v is True and isinstance(k, str) and os.path.isabs(k) and os.path.realpath(k) in want for k, v in tr.items())


def _pi_row(nm, scope, tr, on, h, counts):
    """ok/fail = the newer of the extension's last ok / failed end; calls without an end flag stay unknown."""
    ok, fl = float(h.get("ok_at") or 0), float(h.get("fail_at") or 0)
    st = "fail" if fl > ok else "ok" if ok else "unknown"
    n = int(h.get("n") or 0) if counts else None
    last = int(h["last"]) if h.get("last") else None
    return _row(nm, scope, "", tr, on, st, "", max(ok, fl), n, last)


def _pi(sid, cwd):
    use, since = ext_store.ext_mcp("pi", sid)     # from the Chouette pi extension; a hook-less row has none
    counts, use = use is not None, use or {}
    r = plat_pi.root()
    srcs = [("user", os.path.join(r, "mcp.json"))]
    if cwd and _pi_trusted(r, cwd):     # pi loads a project mcp.json only after the folder is trusted
        srcs.insert(0, ("project", os.path.join(cwd, ".pi", "mcp.json")))
    rows, seen = [], set()
    for scope, p in srcs:
        ms = _read_json(p).get("mcpServers")
        for nm in sorted(ms if isinstance(ms, dict) else {}):
            if not (isinstance(nm, str) and _NAME_OK.fullmatch(nm)) or nm in seen:
                continue
            seen.add(nm)
            e = ms[nm] if isinstance(ms[nm], dict) else {}
            rows.append(_pi_row(nm, scope, _transport(e), not (e.get("disabled") is True or e.get("enabled") is False),
                                use.get(nm) or {}, counts))
    for nm in sorted(use):              # called but not in a readable mcp.json
        if nm not in seen and _NAME_OK.fullmatch(nm):
            rows.append(_pi_row(nm, "seen", "", True, use[nm], counts))
    return rows, False, counts, since


def conn(sid):
    """Body of GET /api/mcp-conn?sid= — only a session on screen; other CLIs (and a Gemini config read that failed)
    answer supported:false."""
    sid = sid if isinstance(sid, str) and 0 < len(sid) <= 80 else ""
    row = next((r for r in sessions_rows() if sid and r.get("sid") == sid), None)
    if row is None:
        return {"ok": False, "msg": "Only sessions shown on screen can be opened.", "vars": {}}
    now = _now()
    hit = _MC_CACHE["body"].get(sid)
    if hit and 0 <= now - hit[0] < MC_TTL_S:
        return dict(hit[1], now=int(now))
    plat, cwd = str(row.get("plat") or ""), str(row.get("cwd") or "")
    servers, scanning, counts, since, kinds, ok = [], False, False, 0, _kinds_none(), True
    if plat == "cc":
        acct = row.get("acctDir") or None   # set for a non-primary Claude account only
        ev, raw = toolidx.session_mcp(sid, now - MC_DAYS * 86400, now), toolinv._raw_items(acct)   # one read each for every kind
        ev = _with_agent_run(ev, row)
        servers, scanning, counts = _cc(ev, raw, cwd)
        kinds = _cc_kinds(ev, raw, cwd, acct)
    elif plat == "cx":
        servers, scanning, counts = _cx(sid, cwd)
        kinds = _ext_session_kinds("cx", cwd, ".codex")
    elif plat == "pi":
        servers, scanning, counts, since = _pi(sid, cwd)
        kinds = _ext_session_kinds("pi", cwd, ".pi")
    elif plat == "gm":
        servers, kinds, ok = _gm(cwd)   # counts stays False: no per-server call source
    servers.sort(key=lambda s: (MC_SCOPES.index(s["scope"]), s["plug"], s["name"].lower()))
    body = {"ok": True, "now": int(now), "sid": sid, "plat": plat, "supported": plat in MC_PLATS and ok, "counts": counts,
            "since": since,   # >0: counts began then, not at session start (pi record from an older viewer)
            "scanning": scanning, "checked": int(now), "servers": servers,
            "totals": dict((k, sum(1 for s in servers if s["state"] == k)) for k in MC_STATES), "kinds": kinds}
    if not scanning:
        _cap_put(_MC_CACHE["body"], sid, (now, body))
    return body
