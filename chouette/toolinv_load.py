"""«Tools» Load: per-session bytes a tool adds (frontmatter name + description, hook_additional_context per run),
plus the frontmatter reader and the Load sums. Split out of `toolinv` unchanged (line cap); `toolinv` re-exports these.

⚠Hook Load is a byte length from toolidx `hookctx:` records, never the injected text.
"""
import os
import re
from chouette import ctxsrc

HOOKCTX = "hookctx:"             # toolidx key prefix of hook_additional_context records (byte length only)
_SHA_MAX = 4096                  # entry cap of _LOAD_MEMO (and toolinv._SHA_MEMO); cleared past it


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
