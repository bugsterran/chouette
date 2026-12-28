"""pl_flow findings form (`form: "findings"`): a review stage is not left while a finding lacks its evidence. Count only, never the text."""
import os
import re

import plf_base
import plf_store
import plf_stage

# One finding of a review report: `- file:line | rule, or input -> wrong result | `diff excerpt` | ...`.
FORM_HEAD = re.compile(r"[#* ]*(?:NON-?)?BLOCKING(?: ?\([^)]*\))?\**:\**\s*(.*)")
FORM_ITEM = re.compile(r"(\s*)(?:[-*]|\d+[.)])\s+(.*)")
FORM_NONE = re.compile(r"(?i)\(?(?:none|\uc5c6\uc74c)\b.*")
# No extension needed: LICENSE:3, .githooks/pre-commit:12. ⚠Starts only at a token start: anything looser backtracks on a long token.
FORM_AT = re.compile(r"(?<![\w./\\-])[\w./\\-]+:\d+")
FORM_QUOTE = re.compile(r"`[^`]+`")
FORM_WHY = re.compile(r"->|\u2192|AGENTS\.md|(?i:\brules? ?\d)")
FORM_KEY = "finding(s) lack evidence"
FORM_DENY = ("%s: %d " + FORM_KEY + ". Each needs file:line, the rule («rule 3») or «input -> wrong result», and a `quoted excerpt`. "
             "SendMessage that reviewer ([pl:%s/%s]) to complete or drop them; a finding without these is a nit. "
             "Reviewer gone: a Bash described [pl-skip:%s/%s] <reason> waives this check for the current pass.")


def _items(txt):
    """Findings under the BLOCKING / NONBLOCKING headings, each with its wrapped lines. Deeper bullets belong to their finding."""
    out, on, ind = [], False, None
    for ln in txt.splitlines():
        h, m = FORM_HEAD.fullmatch(ln), FORM_ITEM.fullmatch(ln)
        if h:
            on, ind = True, None
            if h.group(1):
                out.append(h.group(1))
        elif not ln.strip():
            continue
        elif on and m and (ind is None or len(m.group(1)) <= ind):
            ind = len(m.group(1))
            out.append(m.group(2))
        elif on and ind is not None and (ln[0].isspace() or ln[0] == "`"):
            out[-1] += " " + ln.strip()
        else:   # ⚠Any other plain line ends the findings: read past it, «checked, fine» notes counted as findings and refused good reports
            on = False
    return [x for x in out if not FORM_NONE.fullmatch(x)]


def _full(x):
    """True when finding `x` has all three parts. ⚠A `max:1` inside the excerpt is not a location."""
    head, _p, rest = x.partition("|")
    at = [m.group(0) for s in (head, FORM_QUOTE.sub(" ", rest)) for m in FORM_AT.finditer(s) if re.search(r"[A-Za-z_]", m.group(0))]
    return bool(at and FORM_WHY.search(x) and any(at[0] not in q for q in FORM_QUOTE.findall(x)))


def _form_bad(txt):
    """Number of findings in a review report that lack file:line, a rule or scenario, or a quoted excerpt."""
    return sum(not _full(x) for x in _items(txt))


def _form_open(r, title):
    """Findings without evidence in the current pass of `title`. ⚠A report not readable yet counts 0: unknown never blocks."""
    n, p, tp = 0, (r.get("vp") or {}).get(title), plf_base._TP
    for aid in set(p["a"]) if tp and isinstance(p, dict) and isinstance(p.get("a"), list) else ():
        try:   # ⚠per report: one missing transcript must not hide another reviewer's findings
            if plf_stage._AG_ID.fullmatch(aid):
                n += _form_bad(plf_stage._final_text(os.path.join(tp[0][:-len(".jsonl")], "subagents", "agent-%s.jsonl" % aid)) or "")
        except Exception:
            continue
    return n


def why(st, r, name, title):
    """Deny reason when a Pre of `title` would leave a findings stage whose reports are incomplete, else None. Changes nothing."""
    c = plf_store._idx(st, r["cur"])
    if c < 0 or title == r["cur"] or st[c].get("form") != "findings" or r.get("fw") == r["cur"]:
        return None
    bad = _form_open(r, r["cur"])
    return FORM_DENY % (r["cur"], bad, name, r["cur"], name, r["cur"]) if bad else None


def waive(st, r, title):
    """`[pl-skip:]` on the current findings stage: its form check is off until a new pass. True when `r` changed."""
    c = plf_store._idx(st, title)
    if c < 0 or title != r.get("cur") or st[c].get("form") != "findings" or r.get("fw") == title:
        return False
    r["fw"] = title
    return True
