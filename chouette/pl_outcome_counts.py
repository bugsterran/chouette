"""Pipeline «Result layer» counts body, verdict and sentences, split out of `pl_outcome` (pure, no files, no git).

`counts(oc)` strips an `outcome()` body to what the API may carry, `verdict(oc)` picks one `OC_VERDICT` id,
`sentences(gate, oc)` renders `OC_SENT`. `pl_outcome` re-exports every name here.
"""
import math

OC_TITLE_MAX = 80
OC_SS_MAX = 32                 # stages kept per row / per «Stage cost» table
# English source of every result-layer sentence (panel: web/js/48i via TV; report: scripts/pl_report.py).
OC_SENT = {
    "gate": "Gate: {g} of {m} gates confirmed able to fail",
    "proc": "Procedure: {runs} runs, {jump} order violations blocked",
    # ⚠n is a sample (newest OC_PASS_MAX), not the whole window: «newest» says so here and in fx/fx1/fxp.
    "result": "Result: {broke} of the newest {n} checked passes broke later",
    "resultu": "Result: {broke} of the newest {n} checked passes broke later, not checked {u} "
               "(no commit {nc} · not in history {oh} · git did not answer {ng})",
    # ⚠No checked pass is unknown, never «0/0» (= web PLE_OC result0/result0u)
    "result0": "Result: no pass checked yet",
    "result0u": "Result: no pass checked, not checked {u} (no commit {nc} · not in history {oh} · git did not answer {ng})",
    # ⚠Keyed twice: web PLE_OC.lb/lb0/lbp carry the same text (k/n beside each %: a bare % hides how few runs it rests on).
    "lb": "Review or verify loop-backs: {cur}% of runs ({ck}/{cn}, last 30 days) vs {prev}% ({pk}/{pn}, 30 days before)",
    "lb1": "Review or verify loop-backs: {cur}% of runs ({ck}/{cn}, last 30 days), no earlier data",
    # ⚠No runs in the last 30 days is unknown, never «0% (0/0)» against the earlier window.
    "lbp": "Review or verify loop-backs: no runs in the last 30 days vs {prev}% ({pk}/{pn}, 30 days before)",
    # ⚠Keyed twice: web PLE_OC.fx/fx1/fxp; the «7» (OC_FIX_S) is also spelled in the ko dictionary -- change all three.
    "fx": "Fixed again within 7 days: {cur}% of runs ({ck} of the newest {cn} runs, last 30 days) "
          "vs {prev}% ({pk} of the newest {pn} runs, 30 days before)",
    "fx1": "Fixed again within 7 days: {cur}% of runs ({ck} of the newest {cn} runs, last 30 days), no earlier data",
    "fxp": "Fixed again within 7 days: no runs in the last 30 days vs {prev}% ({pk} of the newest {pn} runs, 30 days before)",
    "fxc": "Fixed again within 7 days: not fully checked yet",   # `fxcut`, also in PLE_OC and the ko dictionary
    "rep": "Latest report {date} · {path}",
    "norep": "No report yet",
}
# R1 loop-back rise that flags a pipeline: >= max(OC_LB_RISE_MIN_PP, OC_LB_RISE_SD x the chance spread of the two windows).
# ★2026-11-13 26 days of this repo's runs: chance spread (2 sd) of two 30-day windows = change 11pp, bug-fix 7pp,
# verify 26pp, quick-fix 0 -- one fixed 15pp flagged verify on noise and missed bug-fix doubling 13% -> 25%.
OC_LB_RISE_MIN_PP = 5
OC_LB_RISE_SD = 2
# R1 one verdict per pipeline, English source. ⚠Keyed twice: web PLE_VD carries the same sentences; change both.
# ⚠pl_too_few spells OC_VERDICT_MIN_RUNS as «5» here, in PLE_VD and in the ko dictionary; change all three with it.
OC_VERDICT = {
    "pl_broke": "A pass from this pipeline broke later.",
    "pl_refix": "Fixes after passes rose sharply against the 30 days before.",
    "pl_too_few": "Fewer than 5 runs in the last 30 days, too few to judge.",
    "pl_loopback": "Review or verify loop-backs rose sharply against the 30 days before.",
    "healthy": "No pass broke, enough runs, loop-backs steady.",
    "pl_unknown": "Not enough data to judge.",
}
OC_VERDICT_MIN_RUNS = 5


def _int(v):
    return max(0, min(10 ** 6, v)) if isinstance(v, int) and not isinstance(v, bool) else 0


def _title(v):
    return v[:OC_TITLE_MAX] if isinstance(v, str) else ""


def _tok(v):
    return min(v, 10 ** 12) if isinstance(v, int) and not isinstance(v, bool) and v >= 0 else None   # ⚠not _int: a stage tops 10**6 tokens


def _sec(v):
    return _int(v) if _tok(v) is not None else None   # None = unknown time (hook `sec: null`); a real 0 stays 0


def _bud_tok(v):
    return v if _tok(v) is not None and v >= 1 else None


def counts(oc):
    """outcome() without the per-PASS list (what the API may carry), or None. `eff` = stage titles and numbers only."""
    if not isinstance(oc, dict):
        return None
    p, lb, r = oc.get("proc") or {}, oc.get("lb") or {}, oc.get("result") or {}
    ef = oc.get("eff") if isinstance(oc.get("eff"), dict) else {}
    eff = {_title(t): {"n": _int(e.get("n")), "sec": _sec(e.get("sec")), "tok": _tok(e.get("tok")), "tn": _int(e.get("tn"))}
           for t, e in list(ef.items())[:OC_SS_MAX] if _title(t) and isinstance(e, dict) and _int(e.get("n"))}
    for t, e in ef.items():   # sn = runs with known seconds; absent on an older body stays absent (unknown), never 0
        if _title(t) in eff and _tok(e.get("sn")) is not None:
            eff[_title(t)]["sn"] = min(_int(e["sn"]), eff[_title(t)]["n"])
    nk = lambda d: {"n": _int((d or {}).get("n")), "k": min(_int((d or {}).get("k")), _int((d or {}).get("n")))}
    n = _int(r.get("n"))
    res = {"n": n, "broke": _int(r.get("broke")), "fixed": min(_int(r.get("fixed")), n),
           "unchecked": _int(r.get("unchecked")), "partial": r.get("partial") is True}
    u = r.get("uc")
    # same rule; a body without uc keeps the plain line (unknown reasons are not zeros); clamped to sum <= unchecked
    if res["unchecked"] and isinstance(u, dict):
        left, res["uc"] = res["unchecked"], {}
        for k in ("nocommit", "offlog", "git"):
            res["uc"][k] = min(_int(u.get(k)), left)
            left -= res["uc"][k]
    fx = oc.get("fx") if isinstance(oc.get("fx"), dict) else {}
    out = {"proc": {"runs": _int(p.get("runs")), "jump": _int(p.get("jump"))},
           "lb": {"cur": nk(lb.get("cur")), "prev": nk(lb.get("prev"))}, "result": res}
    if nk(fx.get("cur"))["n"] or nk(fx.get("prev"))["n"]:   # absent when both windows are unknown (earlier body shape)
        out["fx"] = {"cur": nk(fx.get("cur")), "prev": nk(fx.get("prev"))}
    if oc.get("fxcut") is True:   # the line checks of fx were cut: unknown yet, not «no runs»
        out["fxcut"] = True
    if eff:   # absent when empty: rows without per-stage data keep the earlier body shape
        out["eff"] = eff
    co = oc.get("cost") if isinstance(oc.get("cost"), dict) else {}
    sh = co.get("share") if isinstance(co.get("share"), dict) else {}
    la = co.get("last") if isinstance(co.get("last"), dict) else {}
    if co:   # same «absent when empty» rule as eff
        out["cost"] = {"share": {_title(t): min(100, _int(v)) for t, v in sh.items() if _title(t) in eff},
                       "med": _tok(co.get("med")), "mn": _int(co.get("mn")),
                       "last": {"tok": _tok(la.get("tok")), "sec": _sec(la.get("sec"))}}
        bd = co.get("bud")
        if isinstance(bd, dict) and _bud_tok(bd.get("tok")) is not None:   # absent without a budget: no budget text at all
            out["cost"]["bud"] = {"tok": bd["tok"], "over": min(_int(bd.get("over")), _int(bd.get("m"))), "m": _int(bd.get("m"))}
    out["verdict"] = _verdict(out)
    return out


def _verdict(c):
    """R1 on a counts() body: first match of broke, refix rise, too few runs, loop-back rise; else healthy, or pl_unknown
    when no pass was checked, a loop-back window is empty (no review stage, no runs) or the fixed-again checks were cut.
    ⚠A cut may hide a refix rise from pl_too_few and pl_loopback too: both stay, their sentences are true either way and
    the fixed-again line next to them says it was not fully checked."""
    r = c["result"]
    if r["broke"] >= 1:
        return "pl_broke"
    cur, prv = (c.get("fx") or {"cur": {"n": 0}, "prev": {"n": 0}}).values()   # R2: same rise rule as loop-backs
    if cur["n"] and prv["n"] and _pct(cur) - _pct(prv) >= lb_rise_pp(cur, prv):   # ⚠no earlier runs is unknown
        return "pl_refix"
    if c["proc"]["runs"] < OC_VERDICT_MIN_RUNS:
        return "pl_too_few"
    cur, prev = c["lb"]["cur"], c["lb"]["prev"]
    if prev["n"] and cur["n"] and _pct(cur) - _pct(prev) >= lb_rise_pp(cur, prev):   # ⚠no earlier runs is unknown, never a 0% baseline
        return "pl_loopback"
    return "healthy" if r["n"] and cur["n"] and prev["n"] and not c.get("fxcut") else "pl_unknown"   # ⚠healthy claims all these facts, each must be known


def lb_rise_pp(cur, prev):
    """Loop-back rise (pp) that counts as real for these two windows: max(OC_LB_RISE_MIN_PP, OC_LB_RISE_SD x sd) where
    sd = 100 * sqrt(p(1-p)(1/n_cur + 1/n_prev)), p pooled over both. Few runs widen it; a 0% or 100% pool leaves the floor."""
    n = cur["n"] + prev["n"]
    p = (cur["k"] + prev["k"]) / n if n else 0
    sd = 100 * math.sqrt(p * (1 - p) * (1 / cur["n"] + 1 / prev["n"])) if cur["n"] and prev["n"] else 0
    return max(OC_LB_RISE_MIN_PP, OC_LB_RISE_SD * sd)


def verdict(oc):
    """R1 verdict id (a key of OC_VERDICT) of an outcome() or counts() body; pure."""
    return (counts(oc) or counts({}))["verdict"]


def _pct(nk):
    return int(nk["k"] * 100 / nk["n"] + 0.5) if nk["n"] else 0   # round half up, same as the panel's Math.round


def _result_sent(r):
    """«Result» line of a counts() result; with unchecked PASSes it names how many per reason (R3)."""
    uc = r.get("uc")
    if not uc:
        return OC_SENT["result" if r["n"] else "result0"].format(**r)
    return OC_SENT["resultu" if r["n"] else "result0u"].format(u=r["unchecked"], nc=uc["nocommit"], oh=uc["offlog"], ng=uc["git"], **r)


def sentences(gate, oc, lang="en"):
    """Result-layer fact sentences (OC_SENT, English) in panel order; the gate line drops with no gated stage (or an
    unknown count), fixed-again / loop-back lines with no runs.
    `lang` is reserved: the report is English, the panel translates the same keys through I18N."""
    g = gate if isinstance(gate, dict) else {}
    c = counts(oc) or counts({})
    out = [OC_SENT["gate"].format(g=_int(g.get("n")), m=_int(g["m"]))] if _int(g.get("m")) else []
    out += [OC_SENT["proc"].format(**c["proc"]), _result_sent(c["result"])]
    out += [OC_SENT["fxc"]] if c.get("fxcut") else []
    for key in ("fx", "lb")[0 if "fx" in c and not c.get("fxcut") else 1:]:   # fixed-again line right after «Result»; none with no runs
        cur, prev = c[key]["cur"], c[key]["prev"]
        v = dict(cur=_pct(cur), prev=_pct(prev), ck=cur["k"], cn=cur["n"], pk=prev["k"], pn=prev["n"])
        if prev["n"] or cur["n"]:
            out.append(OC_SENT[key + ("p" if not cur["n"] else "" if prev["n"] else "1")].format(**v))
    return out
