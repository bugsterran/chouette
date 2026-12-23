"""Pipeline schema building blocks shared by the pipeline feature and core modules: name/agent patterns, model/effort
lists, the renamed-title map and the runner's JS string helpers. Pure: no I/O, no chouette imports, in no feature manifest,
so core modules (pl_runs, pl_reqs, state_v1) import it without coupling to pipeline_schema (test_arch feature_couplings).
"""
import re

# ⚠Must equal the runner's MODELS (validate block, `.claude/workflows/pipeline.js`).
MODELS = ("inherit", "fable", "opus", "sonnet", "haiku")
# Claude Code reasoning effort per stage/default; optional. ⚠Same literal as the runner's EFFORTS (validate block).
EFFORTS = ("low", "medium", "high", "xhigh", "max")
# Renamed recommended titles (old -> new): legacy files and runs keep matching. ⚠Same map in hooks/plf_base.py, the runner and 48c PL_RENAMED.
RENAMED = {"\ucd5c\uc885 \uac80\uc99d": "\uc7ac\uac80\uc99d"}
NAME = re.compile(r"[a-z0-9-]{1,40}")      # ⚠fullmatch only: Python `$` also matches before a trailing "\n"
AGENT = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,59}")   # built-in agent types are capitalised (Explore, Plan)
# ⚠Mirrors the runner's validate block: JS `.length` counts UTF-16 units and `.trim()` strips its own whitespace set.
JS_WS = "\t\n\v\f\r \u00a0\u1680\u2000\u2001\u2002\u2003\u2004\u2005\u2006\u2007\u2008\u2009\u200a\u2028\u2029\u202f\u205f\u3000\ufeff"


def ulen(x):
    """JS `.length` of str `x` (UTF-16 code units)."""
    return len(x.encode("utf-16-le", "surrogatepass")) // 2


def is_int(x, lo, hi):
    """JS Number.isInteger(x) && lo <= x <= hi (bool excluded, 2.0 counts)."""
    if isinstance(x, bool) or not isinstance(x, (int, float)):
        return False
    return float(x).is_integer() and lo <= x <= hi
