"""Per-account quota burn (`quota_burn_acct`, `burn_use`): split from `burn` to keep it under the line cap; reads burn's caches, never writes them."""
import json
import time
from chouette.usage_index import acct_tokens
from chouette.quota_roots import _conf_path, quota_accounts, ring_last, row_usable, same_labels
from chouette import claude_roots, ui_prefs
from chouette.burn_calc import QBURN_WIN, _qb_forecast
from chouette.burn_hist import burn_est, est_fill, plan_cut
from chouette.burn import QBURN_TTL, _qburn_pts, quota_burn


_qb_acct = {}           # label -> (at, body): per-account burn cache, same QBURN_TTL


def _qb_num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def quota_burn_acct(label):
    """Burn body for a non-primary account `label` from its `quota_accounts()` row (label + percentages only)."""
    # Same account as the primary: no quota row of its own (`_targets` drops it), its 5h window is the primary's.
    if not any(r.get("label") == label for r in quota_accounts()) and label in same_labels():
        return quota_burn()
    now = time.time()
    c = _qb_acct.get(label)
    if c and now - c[0] < QBURN_TTL:
        return c[1]
    out = _qb_acct_body(label, now)
    _qb_acct[label] = (now, out)
    return out


def _qb_acct_body(label, now):
    row = next((r for r in quota_accounts() if r.get("label") == label), None)
    fh = (row or {}).get("five_hour") or {}
    pct, left = fh.get("pct"), fh.get("leftSec")
    if not row_usable(row) or not _qb_num(pct) or not _qb_num(left) or left <= 0:
        return {"ok": False, "why": "not measured"}
    pct = float(pct)
    pts = [(float(p[0]), float(p[1])) for p in fh.get("pts") or []]
    rate, over_at, ppct, praw = None, None, None, None
    if len(pts) >= 2:   # same 45-min slope as the primary (`_qb_forecast`); the ring holds only % steps
        r, raw, oa, n_obs = _qb_forecast(now, pts, pct, float(left))
        rate = round(r, 2)
        over_at = int(oa) if oa else None   # same as primary: at 100% it is the last row's time, even at rate 0
        ppct = None if n_obs < 2 else round(min(100.0, max(0.0, raw)), 1)   # ⚠same rule as `_qb_current` proj.pct
        praw = None if n_obs < 2 else round(raw, 1)
    elif pct >= 100:    # already full is a fact, not a forecast: no slope needed
        over_at = int(pts[-1][0] if pts else now)
    out ={"ok": True, "at": int(now), "acct": label,
           # pts/age/raw feed the modal curve; ⚠no start/reset/elapsed here (svLive would start using them)
           "cur": {"now_pct": round(pct, 1), "left": int(left), "rate_pph": rate,
                   "rate_src": "pts" if rate is not None else "not measured",
                   "age": row.get("age"), "pts": [[int(t), round(h, 1)] for t, h in pts]},
           "proj": {"pct": ppct, "raw": praw, "over_at": over_at,
                    "over_in": int(max(0, over_at - now)) if over_at else None}}
    wk = (row.get("seven_day") or {})
    if _qb_num(wk.get("pct")) and _qb_num(wk.get("leftSec")) and wk["leftSec"] > 0:
        out["wk"] = {"now_pct": round(float(wk["pct"]), 1), "left": int(wk["leftSec"])}
    # ⚠`used_acct` = acct_tokens hour-bucket sum (first hour pro rata): approximate, never `used_local` (exact sum)
    n5 = acct_tokens(label, now + int(left) - QBURN_WIN, now)
    n7 = acct_tokens(label, now + out["wk"]["left"] - 7 * 86400, now) if "wk" in out else 0
    if n5 > 0:
        out["cur"]["used_acct"] = int(n5)
    if n7 > 0:
        out["wk"]["used_acct"] = int(n7)
    key = _qb_acct_key(label)
    out["est"] = burn_est(out, key)   # same history est as the primary body; None when the key is unknown
    if out["est"] is None or plan_cut(key)[1]:
        # No history yet: this account's own window per-1% (plan_est, low). ⚠`head` stays on a copy — on the body it
        #   would flip saver_cap to conf high; never the primary's per-1% (plans sit 5-9x apart).
        tmp = dict(out, head=_qb_acct_win(out, n5, n7))
        est_fill(tmp, key)
        out["est"] = tmp["est"]
        if "est_why" in tmp:
            out["est_why"] = tmp["est_why"]
    return out


def _qb_acct_win(out, n5, n7):
    """`plan_est` inputs from this account's own tokens `n5`/`n7` since its 5h/7d window start (usage index), else None."""
    c, w = out["cur"], out.get("wk") or {}
    if n5 <= 0 or c["now_pct"] <= 0:
        return None
    hd = {"per_pct": int(n5 / c["now_pct"]), "src": "win", "wk": None}
    if w.get("now_pct", 0) >= 1:
        if n7 > 0:
            hd["wk"] = {"lim": int(n7 / w["now_pct"] * 100), "used": n7}
    return hd


def _qb_acct_key(label):
    """History key `uuid|plan` of a non-primary account from its own .claude.json; None when unknown.
    ⚠Always `uuid|plan`: `burn_hist._row` would otherwise resolve the plan from the primary's config or fall back
      to a plan-less legacy row."""
    d = next((r.get("dir") for r in claude_roots.accounts() if r.get("label") == label and not r.get("primary")), None)
    if not d:
        return None
    try:
        with open(_conf_path(d), encoding="utf-8") as f:
            oa = json.load(f).get("oauthAccount") or {}
        uid, plan = oa.get("accountUuid"), oa.get("userRateLimitTier") or oa.get("organizationType")   # = quota_local._plan_code
    except (OSError, ValueError, AttributeError):
        return None
    return "%s|%s" % (uid, plan) if isinstance(uid, str) and uid and isinstance(plan, str) and plan else None


def burn_use(now=None):
    """`{label, primary, src}` = the account the modal burndown and the saver cap follow (one decision for both).
    src "main": an explicit non-primary «Main account» (ui-prefs `mbMainAcct`) · "live": the account whose 5h log has
    the newest step inside a live window · "primary": tie / none live / single account. Metadata only."""
    now = time.time() if now is None else now
    acc = claude_roots.accounts()
    prim = next((r.get("label") for r in acc if r.get("primary")), "")
    # ⚠A root signed in to the primary's account is the primary's window, never a separate main/live account.
    others = {r.get("label") for r in acc if not r.get("primary") and r.get("label")} - same_labels(acc)
    if others:
        try:
            m = (ui_prefs.load() or {}).get("mbMainAcct")
        except Exception:
            m = None
        if isinstance(m, str) and m in others:
            return {"label": m, "primary": False, "src": "main"}
        best, bt = None, max((t for t, _h, r in _qburn_pts() if r > now), default=None)
        for lab, (r5, t) in ring_last().items():
            # ⚠strictly newer: a tie keeps the primary (single-account output unchanged)
            if lab in others and _qb_num(r5) and r5 > now and _qb_num(t) and (bt is None or t > bt):
                best, bt = lab, t
        if best:
            return {"label": best, "primary": False, "src": "live"}
    return {"label": prim, "primary": True, "src": "primary"}
