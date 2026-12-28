"""pl_flow findings form (`form: "findings"`): a review stage is not left while a finding lacks its evidence. Count only, never the text."""
import os
import re

import plf_base
import plf_store
import plf_stage

# One finding of a review report: `- file:line | rule, or input -> wrong result | `diff excerpt` | ...`.
# Without a colon, or in mixed case, only a heading alone on its line (a count may follow): «Blocking: none of these ...» is prose.
FORM_HEAD = re.compile(r"[#* ]*(?:(?:NON-?)?BLOCKING(?: ?\([^)]*\))?\**:\**\s*"
                       r"|(?i:(?:NON-?)?BLOCKING)[ *]*(?:(?:\([^)]*\)|[-\u2013\u2014]? ?\d+)[ *]*)?(?::[ *]*)?\Z)(.*)")
FORM_SAID = re.compile(r"(?i)[#* ]*(?:NON-?)?BLOCKING[ *]*(?:\(([^)]*)\)|[-\u2013\u2014]? ?(\d+))[ *:]*")   # the count on such a heading
FORM_VERDICT = re.compile(r"(?i)[#*_ ]*VERDICT[*_: ]*")   # its word may stand on the next line
FORM_ITEM = re.compile(r"(\s*)(?:[-*]|\d+[.)])\s+(.*)")
# ⚠Whole line, closed list: a start match read «None-check missing» as «none».
FORM_NONE = re.compile(r"(?i)[\s*_`(]*(?:0|none(?: found)?|nothing(?: found)?|n/?a|no (?:(?:non-?)?blocking )?(?:findings?|issues?)(?: found)?"
                       r"|(?:(?:\ud574\ub2f9|\uc9c0\uc801)(?: ?\uc0ac\ud56d)? ?)?\uc5c6(?:\uc74c|\uc2b5\ub2c8\ub2e4))[\s*_`).]*")
# «None in scope. Checked: ...» is a note like the lines after «none»: a finding only when it names a place.
FORM_NOTE = re.compile(r"(?i)[\s*_`(]*none in scope[*_`]*(?:\s*[.:;,(\u2014].*| - .*)?")
FORM_LABEL = re.compile(r"(?i)[*_]*(?:excerpt|diff|code|quote|snippet)[*_]*:[*_]*\s*")   # only right before a fence
FORM_FENCE = re.compile(r"\s*(`{3,}|~{3,})[^`]*")
# No extension needed: LICENSE:3, .githooks/pre-commit:12. ⚠Starts only at a token start: anything looser backtracks on a long token.
FORM_AT = re.compile(r"(?<![\w./\\-])[\w./\\-]+:\d+")
FORM_QUOTE = re.compile(r"`[^`]+`")
FORM_WHY = re.compile(r"->|\u2192|AGENTS\.md|(?i:\brules? ?\d)")
FORM_KEY = "finding(s) lack evidence"
FORM_DENY = ("%s: %d " + FORM_KEY + ". Each needs file:line, the rule («rule 3») or «input -> wrong result» outside code, and a `quoted excerpt`; "
             "a section without findings is written «- none». "
             "SendMessage that reviewer ([pl:%s/%s]) to complete or drop them; a finding without these is a nit. "
             "Reviewer gone: a Bash described [pl-skip:%s/%s] <reason> waives this check for the current pass.")


def _closes(ln, mark):
    """True when `ln` is a bare fence line that closes `mark`."""
    x = ln.strip()
    return len(x) >= len(mark) and not x.strip(mark[0])


def _items(txt):
    """Findings under the BLOCKING / NONBLOCKING headings, each with its wrapped lines. Deeper bullets belong to their finding;
    a fence is quoted into the finding before it, its lines are never findings."""
    lines, out, cur, on, ind, none, num, wrap, i, last = txt.splitlines(), [], None, False, None, False, None, "", 0, ""
    while i < len(lines):
        ln = lines[i]
        i += 1
        f, h, m = FORM_FENCE.fullmatch(ln), FORM_HEAD.fullmatch(ln), FORM_ITEM.fullmatch(ln)
        if h and ":" not in ln and FORM_VERDICT.fullmatch(last):
            h = None
        last = ln if ln.strip() else last
        if f and not on:   # ⚠a whole report may sit in one fence: outside a section a fence hides nothing
            wrap = "" if wrap and _closes(ln, wrap) else wrap or f.group(1)
        elif f:
            end = next((j for j in range(i, len(lines)) if _closes(lines[j], f.group(1))), None)
            if end is None and wrap and _closes(ln, wrap):   # the end of that outer fence, not a quote
                on, wrap = False, ""
                continue
            if cur:
                cur += ["`%s`" % x.replace("`", " ").strip() for x in lines[i:end] if x.strip("` \t")]
            i = len(lines) if end is None else end + 1
        elif h or on and m and (ind is None or len(m.group(1)) <= ind):
            if h:
                said = FORM_SAID.fullmatch(ln)
                on, ind, none, num, cur = True, None, bool(said and FORM_NONE.fullmatch(said.group(1) or said.group(2) or "")), None, None
            else:
                ind = len(m.group(1))
            x = h.group(1) if h else m.group(2)
            if h and re.fullmatch(r"0*[1-9]\d*[\s*_.]*", x):   # a count: stands for one finding until a real one follows
                num = (False, [x])
                out.append(num)
            elif x or not h:
                cur = [x]
                none = none or bool(FORM_NONE.fullmatch(x) or FORM_NOTE.fullmatch(x))
                if not FORM_NONE.fullmatch(x):
                    if num and (not none or FORM_AT.search(x)):
                        out.remove(num)
                        num = None
                    out.append((none, cur))
        elif not ln.strip() or cur and FORM_LABEL.fullmatch(ln) and i < len(lines) and FORM_FENCE.fullmatch(lines[i]):
            continue
        elif on and ind is not None and (ln[0].isspace() or ln[0] == "`"):
            cur.append(ln.strip())
        else:   # ⚠Any other plain line ends the findings: read past it, «checked, fine» notes counted as findings and refused good reports
            on = False
    # After «none» a line is a note («Checked all routes») unless it names a place.
    return [x for none, x in ((n, " ".join(c)) for n, c in out) if not none or FORM_AT.search(x)]


def _full(x):
    """True when finding `x` has all three parts. ⚠A `max:1` inside the excerpt is not a location."""
    head, _p, rest = x.partition("|")
    at = [m.group(0) for s in (head, FORM_QUOTE.sub(" ", rest)) for m in FORM_AT.finditer(s) if re.search(r"[A-Za-z_]", m.group(0))]
    why = FORM_QUOTE.sub(lambda m: m.group(0) if m.group(0) == "`AGENTS.md`" else " ", x)   # ⚠a `->` in quoted code is not a reason
    return bool(at and FORM_WHY.search(why) and any(at[0] not in q for q in FORM_QUOTE.findall(x)))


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
