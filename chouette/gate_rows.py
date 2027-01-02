"""Results of the gates a project declares now, for the gate words of pipeline stages: `view(proj)` (part of GET /api/harness/evidence).

A result belongs to a gate by its key (hash of the `gate` string). hooks/ev_hook.py writes keys (`gk`) on its rows; a row of
scripts/check.sh or arch_checks.py has only a mode, so the gates that are that one command get it here. The browser compares keys only.
⚠A row that names no declared gate is left out: the evidence does not say which gate it was.
⚠Metadata only: rows leave through harness_evidence._row's whitelist; gate strings never leave, only their hash.
"""
import hashlib
import re

from chouette import harness_evidence as he, pipeline
from chouette.pipeline_schema import gate_mode

GR_MAX = 60        # rows sent, newest first
GR_KEYS_MAX = 8    # keys of one row (= evf_gate.MAX_KEYS)
GR_KEY = re.compile(r"[0-9a-f]{12}")
# More than one command, or a changed exit code. ⚠= evf_gate._self_recording: a gate only one side takes for a self-recording one never gets a result.
GR_NOT_ONE = re.compile(r"[;&|<>()$`\n]")


def gate_key(gate):
    """Name of a declared `gate` string in an evidence row. ⚠Same formula as hooks/evf_gate.py key(): change both."""
    return hashlib.sha256(gate.strip().encode("utf-8", "surrogatepass")).hexdigest()[:12]


def self_mode(gate):
    """Evidence mode whose rows are this gate's own result, or None. ⚠gate_mode() searches, so it also matches
    `check.sh --fast && X`, and a fast row says nothing about X."""
    return None if GR_NOT_ONE.search(gate) or gate.lstrip().startswith("!") else gate_mode(gate)


def _safe(f, *a):
    """f(*a), or None when it raises. ⚠Repo files are untrusted: deep nesting raises RecursionError out of json, and one bad file must not hide the rest."""
    try:
        return f(*a)
    except Exception:  # noqa: BLE001
        return None


def _text(s):
    """Can this name go into the JSON reply? ⚠A lone surrogate ("\\ud800" is valid JSON) does not encode and would fail the whole reply."""
    try:
        return isinstance(s, str) and bool(s.encode("utf-8"))
    except UnicodeEncodeError:
        return False


def stages(proj):
    """{pipeline name: {stage title: gate string}} of the project's own files and the built-ins that run on it. A file that cannot be read is skipped.
    ⚠A lent built-in's gate runs in its owner's folder and its row names that repo, not this project: only self-recording gates, whose
    rows name the checked repo, are listed. The rest would read «not recorded» for ever."""
    own = set(pipeline._names(proj))
    dirs = dict(_safe(pipeline._bi_owner) or {})
    dirs.update((n, proj) for n in own)   # an own file of that name wins
    out = {}
    for n, d in sorted(dirs.items()):
        for s in pipeline.dict_stages((_safe(pipeline._read_pipe, d, n) or (None, None))[1]) if _text(n) else ():
            t, g = s.get("title"), s.get("gate")
            if _text(t) and isinstance(g, str) and g.strip() and (n in own or self_mode(g)):
                out.setdefault(n, {}).setdefault(t, g)
    return out


def _keys(d):
    v = d.get("gk")
    return {k for k in v[:GR_KEYS_MAX] if isinstance(k, str) and GR_KEY.fullmatch(k)} if isinstance(v, list) else set()


def _row(d, repos, known, modes):
    """Whitelisted result of a declared gate from one parsed line, or None."""
    if d.get("kind") == he.EV_GATE:
        if d.get("v") != 1 or d.get("res") not in he.EV_RES:
            return None
        head = d.get("head")
        row, gk = {"kind": he.EV_GATE, "ts": he._ts(d.get("ts")), "res": d["res"],
                   "head": head if isinstance(head, str) and he.EV_HEAD.fullmatch(head) else ""}, _keys(d)
    else:
        row = he._row(d, repos, ("check",))
        if not row or row["rc"] is None:   # ⚠no exit code proves nothing, and the browser reads it as FAIL
            return None
        gk = _keys(d) | modes.get(row["mode"], set())
    gk &= known
    return dict(row, gk=sorted(gk)) if gk and row["ts"] else None


def _rerun(d, repos, known):
    """{"ts", "res", "gk"} of a `run` row that names a declared gate, or None: the gate ran, but its exit code was lost and `res` is only what the output said."""
    row = he._row(d, repos, (he.EV_RUN,))
    gk = _keys(d) & known if row and row["ts"] and row["res"] in he.EV_RES else None
    return {"ts": row["ts"], "res": row["res"], "gk": sorted(gk)} if gk else None


def view(proj):
    """{"gates": {pipeline: {title: key}}, "gate": results of those gates newest first (≤ GR_MAX), "gate_rerun": later runs of them whose
    exit code was lost, newest first, "gate_since": ts up to which a result may be missing, 0 = none ever was}.
    ⚠A stage that began before `gate_since` is unknown, not «not recorded». ⚠A rerun is no result: never PASS or FAIL, and not counted in GR_MAX."""
    gates, modes = {}, {}
    for n, st in stages(proj).items():
        gates[n] = {t: gate_key(g) for t, g in st.items()}
        for g in st.values():
            m = self_mode(g)
            if m:
                modes.setdefault(m, set()).add(gate_key(g))
    known = {k for st in gates.values() for k in st.values()}
    repos, p, out = he.repos_of(proj), he.parsed(he.EV_FILE), []
    again = []
    since = he._floor(p, repos)
    for _i, d in sorted((x for k in ("repos", "gates") for r in repos for x in p[k].get(r, ())), key=lambda x: -x[0]):
        if d.get("kind") == he.EV_RUN:
            again += [x for x in (_rerun(d, repos, known),) if x]
            continue
        r = _row(d, repos, known, modes)
        if r and len(out) == GR_MAX:
            since = max(since, out[-1]["ts"])
            break
        if r:
            out.append(r)
    return {"gates": gates, "gate": out, "gate_rerun": again, "gate_since": since}


def safe_view(proj):
    """view(), or an empty one when it fails: the evidence and commits of the same reply must survive."""
    return _safe(view, proj) or {"gates": {}, "gate": [], "gate_rerun": [], "gate_since": 0}
