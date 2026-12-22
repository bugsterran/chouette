"""Pure helpers for toolidx (no toolidx globals; knobs and key index come in as arguments): packed-array codec, cache path
spelling, hook digest, id sort, streamed save rows, record -> events, cache row -> entry, window counts, one session's evidence."""
import base64
import contextlib
import hashlib
import heapq
import json
import os
import re
import sys
import tempfile
import time
from array import array
from chouette import bus

TI_NAME_MAX = 120            # keys are names, not text — cap anything odd
_ERR_RE = re.compile(r"[A-Z_]{1,24}")
_SRV_RE = re.compile(r"[^A-Za-z0-9_-]")   # config name -> tool-name prefix form (`claude.ai X` -> `claude_ai_X`)
_AUTH_TOOLS = frozenset(("authenticate", "complete_authentication"))   # all a connector exposes before sign-in
# A skill also runs when an agent is told «Follow the X skill» and opens its SKILL.md with Read instead of the Skill
# tool; without this such a skill shows zero use and looks safe to archive. Only the skill name is kept (rule 1).
# ⚠User/project skills only (`.claude*/skills/<n>/SKILL.md`): plugin skills run through Skill, and a Read under
#   plugins/ is usually browsing a marketplace copy. A Read to edit a skill also counts — accepted, rare.
_SKILL_READ_RE = re.compile(r"/\.claude[^/]*/skills/([a-z0-9-]{1,60})/SKILL\.md$")
_HOOK_TYPES = {"hook_success": "hook:", "hook_additional_context": "hookctx:"}   # ⚠one run writes both records: kept apart, not summed
_CMD_RE = re.compile(r"<command-name>/?([^<\s]{1,120})</command-name>")
_INF = float("inf")


def _num(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def _arr(code, s):
    """base64 little-endian bytes -> array; ValueError on a bad string or a length that is not whole items."""
    if type(s) is not str:
        raise ValueError("arr")
    a = array(code)
    a.frombytes(base64.b64decode(s, validate=True))
    if sys.byteorder == "big":
        a.byteswap()
    return a


def _b64(a):
    if sys.byteorder == "big":
        a = array(a.typecode, a)
        a.byteswap()
    return base64.b64encode(a.tobytes()).decode("ascii")


def _canon(fp, pre, rpre):
    """Cache row path -> the current root spelling `pre` when it is the same file under another spelling
    (CLAUDE_CONFIG_DIR alias or symlink; `rpre` = realpath of the root); otherwise unchanged."""
    if fp.startswith(pre):
        return fp
    rp = os.path.realpath(fp)
    return pre + rp[len(rpre):] if rp.startswith(rpre) else fp


def _merge_sorted(arrays, chunk):
    """Id arrays -> (one sorted array("q"), set of ids seen twice+), via sorted runs of ~`chunk` ids + heapq.merge.
    ⚠Never `sorted()` every id at once (★#26, 1.5M ids: peak 77 -> 25 MB traced, 1.19 -> 1.30 s)."""
    runs, buf = [], array("q")
    for a in arrays:
        buf.extend(a)
        if len(buf) >= chunk:
            runs.append(array("q", sorted(buf)))
            buf = array("q")
    if buf:
        runs.append(array("q", sorted(buf)))
    del buf
    out, dup, prev = array("q"), set(), None
    for x in heapq.merge(*runs):
        if x == prev:
            dup.add(x)
        out.append(x)
        prev = x
    return out, dup


def _write_rows(path, rows, prefix):
    """Stream `rows` (str, one per line) to a 0600 tmp in `path`'s folder and swap it in like `bus._atomic_write`.
    ⚠Never join/encode the whole snapshot (★2026-10-25 #26: join 50.3 MB + encode ~50 MB on a ~50 MB cache,
    save peak 265 MB traced vs ~110 MB before it; boot RSS peak 317-442 MB at t~3.6 s). On failure tmp is removed, error re-raised."""
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path) or ".", prefix=prefix)
    try:
        with os.fdopen(fd, "wb") as f:
            for ln in rows:
                f.write(ln.encode("utf-8"))
                f.write(b"\n")
        for i in range(bus._ATOMIC_TRIES):
            try:
                os.replace(tmp, path)
                return
            except PermissionError:     # ⚠Windows: target open elsewhere
                if i == bus._ATOMIC_TRIES - 1:
                    raise
                time.sleep(bus._ATOMIC_WAIT)
    except BaseException:
        with contextlib.suppress(OSError):     # tmp already gone; the original error is re-raised
            os.unlink(tmp)
        raise


def _ent_row(fp, ent, names):
    """Inverse of `_ent_from`: one compact JSON line (keys written once per file, events as packed arrays)."""
    loc = {}
    lk = array("I", [loc.setdefault(g, len(loc)) for g in ent["ki"]])
    keys = [names[g] for g in sorted(loc, key=loc.get)]
    return json.dumps([fp, ent["sz"], ent["off"], keys, _b64(ent["ids"]), _b64(ent["ts"]), _b64(lk),
                       ent["fail"], ent.get("conn", {}), dict((str(x), b) for x, b in (ent.get("hsz") or {}).items())],
                      separators=(",", ":"))


def _ent_ref(ent):
    """Lock-time view of `ent`: arrays by reference + their length (scans only append in place; `_trim` swaps in new arrays)."""
    ids, ts, ki, conn, hsz = ent["ids"], ent["ts"], ent["ki"], ent.get("conn"), ent.get("hsz")
    return (ent["sz"], ent["off"], ids, ts, ki, len(ids), len(ts), len(ki),
            dict(ent["fail"]) if ent["fail"] else None, dict(conn) if conn else None, dict(hsz) if hsz else None)


class _Rows(object):
    """Cache lines (`head`, then one per `_ent_ref`) rendered one at a time while `_write_rows` streams them.
    ⚠Rendering every row under the lock held the whole file as strings until the write ended (boot RSS peak, #30)."""
    __slots__ = ("refs", "head", "names")

    def __init__(self, refs, head, names):
        self.refs, self.head, self.names = refs, head, names

    def __iter__(self):
        yield self.head
        for fp, (sz, off, ids, ts, ki, ni, nt, nk, fail, conn, hsz) in self.refs:
            # grown after the lock was released: cut back to the locked state
            yield _ent_row(fp, {"sz": sz, "off": off, "ids": ids if len(ids) == ni else ids[:ni],
                                "ts": ts if len(ts) == nt else ts[:nt], "ki": ki if len(ki) == nk else ki[:nk],
                                "fail": fail or {}, "conn": conn or {}, "hsz": hsz or {}}, self.names)

    def __len__(self):
        return len(self.refs) + 1

    def __getitem__(self, i):
        return list(self)[i]


def hook_hash(cmd):
    """12-hex digest of a hook command — matches config to `hook_success.command` without keeping the text."""
    return hashlib.sha1(cmd.encode("utf-8", "replace"), usedforsecurity=False).hexdigest()[:12]  # nosemgrep: python.lang.security.insecure-hash-algorithms.insecure-hash-algorithm-sha1


def _ctx_bytes(d):
    """UTF-8 byte length of a `hook_additional_context` record's injected text, or None when its shape is unknown.
    ⚠Length only (rule 1): the text is measured here and never stored, indexed or returned."""
    a = d.get("attachment")
    if d.get("type") != "attachment" or not isinstance(a, dict) or a.get("type") != "hook_additional_context":
        return None
    c = a.get("content")
    parts = [c] if isinstance(c, str) else c if isinstance(c, list) and all(type(s) is str for s in c) else None
    return None if parts is None else sum(len(s.encode("utf-8", "surrogatepass")) for s in parts)


def hook_bytes(files, keys, cut):
    """{"hookctx:<hook>": {"n", "bytes"}} at/after `cut` over the entries `files`, one count per id hash (a resumed
    transcript copies the record; earliest copy wins). Only runs with a known size count, so bytes / n is the mean."""
    hk = frozenset(i for i, k in enumerate(keys) if k.startswith("hookctx:"))
    win = {}
    for ent in files:
        hsz = ent.get("hsz")
        if not hsz or ent["hi"] < cut:
            continue
        for x, t, g in zip(ent["ids"], ent["ts"], ent["ki"]):
            if g in hk and t >= cut and x in hsz and (x not in win or t < win[x][0]):
                win[x] = (t, g, hsz[x])
    out = {}
    for _t, g, b in win.values():
        r = out.setdefault(keys[g], {"n": 0, "bytes": 0})
        r["n"], r["bytes"] = r["n"] + 1, r["bytes"] + b
    return out


def _fails_of(d):
    """[(mcp key, errorCode)] reported failed by one record. ⚠Only `name`/`errorCode` are read — `error` is free text."""
    a = d.get("attachment")
    if d.get("type") != "attachment" or not isinstance(a, dict) or not isinstance(a.get("failedMcpServers"), list):
        return []
    out = []
    for s in a["failedMcpServers"]:
        nm = s.get("name") if isinstance(s, dict) else None
        if isinstance(nm, str) and nm.strip():
            code = str(s.get("errorCode") or "")[:24]
            out.append(("mcp:" + _SRV_RE.sub("_", nm.strip())[:TI_NAME_MAX - 4], code if _ERR_RE.fullmatch(code) else ""))
    return out


def _conns_of(d):
    """Keys per server whose tools a `deferred_tools_delta` record adds: `mcp:<srv>` = connected at that time,
    `mcpauth:<srv>` = only its sign-in tools were added (a connector waiting for login — ⚠not a connect)."""
    a = d.get("attachment")
    if d.get("type") != "attachment" or not isinstance(a, dict) or a.get("type") != "deferred_tools_delta":
        return []
    by = {}
    for k in ("addedNames", "readdedNames"):
        for nm in a.get(k) if isinstance(a.get(k), list) else ():
            if isinstance(nm, str) and nm.startswith("mcp__") and nm[5:].split("__", 1)[0]:
                srv, _, tool = nm[5:].partition("__")
                by.setdefault(srv, set()).add(tool)
    out = set()
    for srv, tools in by.items():
        pre = "mcpauth:" if tools <= _AUTH_TOOLS else "mcp:"
        out.add(pre + srv[:TI_NAME_MAX - len(pre)])
    return sorted(out)


def mcp_agg(files, cut):
    """mcp_status body over the per-file cache entries `files` (pure; toolidx calls it under its lock).
    status: auth = a sign-in offer newer than the last failure and not older than the last call or connect; else fail / ok."""
    agg, auth = {}, {}
    for ent in files:
        calls = dict((k, ts) for k, ts in ent["mc"].items() if ts >= cut)   # newest call per file: same max as all calls >= cut
        for k, ts in ent.get("conn", {}).items():
            if ts >= cut and k.startswith("mcp:"):   # ⚠`mcpauth:` = sign-in tools only, not a connect
                calls[k] = max(calls.get(k, 0.0), ts)
            elif ts >= cut and k.startswith("mcpauth:"):
                a = "mcp:" + k.partition(":")[2]
                auth[a] = max(auth.get(a, 0.0), ts)
        fails = dict((k, v) for k, v in ent.get("fail", {}).items() if v[0] >= cut)
        for k in set(calls) | set(fails):
            c, f = calls.get(k, 0.0), fails.get(k, (0.0, ""))
            r = agg.setdefault(k, {"ok_at": 0.0, "fail_at": 0.0, "err": "", "sess": 0.0, "sfail": False})
            r["ok_at"] = max(r["ok_at"], c)
            if f[0] > r["fail_at"]:
                r["fail_at"], r["err"] = f[0], f[1]
            if max(c, f[0]) > r["sess"]:
                r["sess"], r["sfail"] = max(c, f[0]), f[0] > c
    out, none = {}, {"ok_at": 0.0, "fail_at": 0.0, "err": "", "sfail": False}
    for k in set(agg) | set(auth):
        r, a = agg.get(k, none), auth.get(k, 0.0)
        bad = r["fail_at"] > r["ok_at"] or r["sfail"]
        s = "auth" if a > r["fail_at"] and a >= r["ok_at"] else "fail" if bad else "ok"
        out[k] = {"status": s, "err": r["err"], "fail_at": int(r["fail_at"]), "ok_at": int(r["ok_at"])}
    return out


def sess_status(mc, conn, auth, fail):
    """Per-key state of one session from its newest call / connect / sign-in prompt / failure times (pure).
    fail = a failure newer than all three; auth = sign-in tools offered at/after the last connect with no later call."""
    st = {}
    for k in set(mc) | set(conn) | set(auth) | set(fail):
        c, o, a, f = mc.get(k, 0.0), conn.get(k, 0.0), auth.get(k, 0.0), fail.get(k, (0.0, ""))
        if f[0] > max(c, o, a) or not (c or o or a):
            s = "fail"
        elif a and a >= o and a >= c:
            s = "auth"
        else:
            s = "ok"
        st[k] = {"status": s, "err": f[1] if s == "fail" else "", "fail_at": int(f[0]), "ok_at": int(max(c, o))}
    return st


def _key_of(block):
    """tool_use block -> usage key, or "" when it is not a tracked tool."""
    nm = str(block.get("name") or "")
    inp = block.get("input") if isinstance(block.get("input"), dict) else {}
    if nm.startswith("mcp__"):
        srv, _, tool = nm[5:].partition("__")   # ⚠a sign-in tool call is not call evidence: own `mcpauth:` key
        return ("mcpauth:" if tool in _AUTH_TOOLS else "mcp:") + srv if srv else ""
    if nm == "Skill":
        sk = inp.get("skill") or inp.get("command")
        return "skill:" + str(sk).lstrip("/") if isinstance(sk, str) and sk.strip() else ""
    if nm == "Read":
        fp = inp.get("file_path")
        m = _SKILL_READ_RE.search(fp) if isinstance(fp, str) and "/plugins/" not in fp else None
        return "skill:" + m.group(1) if m else ""
    if nm in ("Task", "Agent"):
        st = inp.get("subagent_type")
        return "agent:" + (st if isinstance(st, str) and st.strip() else "general-purpose")
    return ""


def _line_events(d):
    """[(event id, key)] of one transcript record — tool_use ids for tools, the record uuid for slash commands."""
    msg = d.get("message") if isinstance(d.get("message"), dict) else {}
    c = msg.get("content")
    out = []
    a = d.get("attachment")
    if d.get("type") == "attachment" and isinstance(a, dict):
        pre, hn = _HOOK_TYPES.get(a.get("type")), a.get("hookName")
        if pre and isinstance(hn, str) and hn.strip() and d.get("uuid"):
            out.append(("hook#" + str(d["uuid"]), (pre + hn.strip())[:TI_NAME_MAX]))
            # Per-hook runs: the configured command string, kept only as a one-way hash (`hook_hash`).
            if pre == "hook:" and isinstance(a.get("command"), str) and a["command"]:
                out.append(("hookc#" + str(d["uuid"]), "hookc:%s#%s" % (hn.strip()[:TI_NAME_MAX - 20], hook_hash(a["command"]))))
        return out
    if d.get("type") == "assistant" and isinstance(c, list):
        for b in c:
            if isinstance(b, dict) and b.get("type") == "tool_use" and b.get("id"):
                k = _key_of(b)
                if k:
                    out.append((str(b["id"]), k[:TI_NAME_MAX]))
    elif d.get("type") == "user" and isinstance(c, str) and "<command-name>" in c and d.get("uuid"):
        m = _CMD_RE.search(c)
        if m:
            out.append(("cmd#" + str(d["uuid"]), "cmd:" + m.group(1)))
    return out


def _new_ent(sz=-1, off=0):
    return {"sz": sz, "off": off, "ids": array("q"), "ts": array("d"), "ki": array("I"),
            "lo": _INF, "hi": -_INF, "mc": {}, "fail": {}, "conn": {}, "hsz": {}}   # hsz: id hash -> hookctx bytes


def _hid(eid):
    """Event id -> signed 64-bit hash (★1.5M ids: collision odds ~1e-7; a str id cost ~105 B, this 8 B in an array)."""
    return int.from_bytes(hashlib.blake2b(eid.encode("utf-8", "replace"), digest_size=8).digest(), "little", signed=True)


def _trim(ent, cut):
    """Drop events older than `cut` (they count in no window). True when something was dropped."""
    if ent["lo"] >= cut:
        return False
    keep = [i for i, t in enumerate(ent["ts"]) if t >= cut]
    for f, code in (("ids", "q"), ("ts", "d"), ("ki", "I")):
        ent[f] = array(code, map(ent[f].__getitem__, keep))
    ent["lo"], ent["hi"] = (min(ent["ts"]), ent["hi"]) if keep else (_INF, -_INF)
    if ent.get("hsz"):      # sizes of dropped events go with them
        live = set(ent["ids"])
        ent["hsz"] = dict((x, b) for x, b in ent["hsz"].items() if x in live)
    return True


def _ent_from(row, kid, cut=-_INF):
    """One cache line `[path, sz, off, [keys], ids, ts, ki, fail, conn, hsz?]` -> (path, entry); ValueError when malformed.
    `kid` = key -> global key index (toolidx `_kid`). Events older than `cut` are dropped. hsz = {str(id hash): bytes}.
    ⚠Full type check — a wrong inner type would crash every count and the warm thread."""
    if not (isinstance(row, list) and len(row) in (9, 10) and isinstance(row[0], str)):
        raise ValueError("row")
    fp, sz, off, keys, ids, ts, lk, fail, conn = row[:9]
    hraw = row[9] if len(row) == 10 else {}
    if not (type(sz) is int and type(off) is int and off >= 0 and isinstance(keys, list)
            and all(type(k) is str for k in keys) and isinstance(fail, dict) and isinstance(conn, dict)
            and isinstance(hraw, dict) and all(type(b) is int and b >= 0 for b in hraw.values())):
        raise ValueError("entry")
    hsz = dict((int(x), b) for x, b in hraw.items())    # ValueError on a non-numeric id
    if not all(-(1 << 63) <= x < (1 << 63) for x in hsz):
        raise ValueError("hsz")
    ids, ts, lk = _arr("q", ids), _arr("d", ts), _arr("I", lk)
    if not (len(ids) == len(ts) == len(lk) and (not lk or max(lk) < len(keys))):
        raise ValueError("ev")
    if not (all(isinstance(v, list) and len(v) == 2 and _num(v[0]) and isinstance(v[1], str) for v in fail.values())
            and all(_num(v) for v in conn.values())):
        raise ValueError("fail/conn")
    ent = _new_ent(sz, off)
    ent["fail"], ent["conn"], ent["hsz"] = dict((k, tuple(v)) for k, v in fail.items()), conn, hsz
    gk = [kid(k) for k in keys]
    ent["ids"], ent["ts"], ent["ki"] = ids, ts, array("I", map(gk.__getitem__, lk))
    if ts:
        ent["lo"], ent["hi"] = min(ts), max(ts)
    _trim(ent, cut)
    mcp, mc = dict((g, k) for g, k in zip(gk, keys) if k.startswith("mcp:")), ent["mc"]
    for t, g in zip(ent["ts"], ent["ki"]) if mcp else ():
        if g in mcp and t > mc.get(mcp[g], 0.0):
            mc[mcp[g]] = t
    return fp, ent


def merged_dups(files, dup):
    """id hash -> (ts, key index) over the entries `files` for the ids in `dup` only, earliest copy wins.
    ⚠Not a copy of every event: ids in one file are counted straight from the file arrays by `count_of`."""
    win = {}
    if not dup:
        return win
    for ent in files:
        if dup.isdisjoint(ent["ids"]):
            continue
        for x, t, k in zip(ent["ids"], ent["ts"], ent["ki"]):
            if x in dup:
                w = win.get(x)
                if w is None or t < w[0]:
                    win[x] = (t, k)
    return win


def count_of(files, dup, keys, merged, days, now):
    """{key: {"n", "last"}} for events at/after the window start; ids in `dup` come from `merged` only
    (`keys` = key index -> key). ⚠No `sorted()` here: tests/test_toolidx.py swaps this module's `sorted` to catch a full sort during `_reindex`."""
    cut = now - days * 86400
    n, hi = {}, {}

    def add(rows):
        for t, k in rows:
            if t >= cut:
                n[k] = n.get(k, 0) + 1
                if t > hi.get(k, -_INF):
                    hi[k] = t
    for ent in files:
        if ent["hi"] < cut:
            continue
        if dup and not dup.isdisjoint(ent["ids"]):
            add((t, k) for x, t, k in zip(ent["ids"], ent["ts"], ent["ki"]) if x not in dup)
        else:
            add(zip(ent["ts"], ent["ki"]))
    add(merged.values())
    return dict((keys[k], {"n": c, "last": max(0, int(hi[k]))}) for k, c in n.items())


def sess_evidence(files, keys, sid, cut, pre):
    """{"uses", "kinds", "st", "auth"} of session `sid` from `files` (path -> entry): its transcript + subagent files,
    deduped by id, at/after `cut`, keys starting with one of `pre`."""
    sub, seen, uses, kinds, mc, conn, auth, fail = os.sep + sid + os.sep + "subagents" + os.sep, set(), {}, {}, {}, {}, {}, {}
    for fp, e in files.items():
        if os.path.basename(fp) != sid + ".jsonl" and sub not in fp:
            continue
        for x, t, g in zip(e["ids"], e["ts"], e["ki"]):
            k = keys[g]
            if t >= cut and k.startswith(pre) and x not in seen:   # ⚠a subagent file may repeat a parent id
                seen.add(x)
                m = k.startswith("mcp:")
                u = (uses if m else kinds).setdefault(k, {"n": 0, "last": 0})
                u["n"], u["last"] = u["n"] + 1, max(u["last"], int(t))
                if m:
                    mc[k] = max(mc.get(k, 0.0), t)
        for k, t in e.get("conn", {}).items():
            m, k = (auth if k.startswith("mcpauth:") else conn), "mcp:" + k.partition(":")[2]
            if t >= cut:
                m[k] = max(m.get(k, 0.0), t)
        for k, v in e.get("fail", {}).items():
            if v[0] >= cut and v[0] >= fail.get(k, (0.0, ""))[0]:
                fail[k] = v
    return {"uses": uses, "kinds": kinds, "st": sess_status(mc, conn, auth, fail), "auth": dict((k, int(t)) for k, t in auth.items())}
