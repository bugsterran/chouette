"""Reads the exit code that a command printed for its own test run: `npm test > log 2>&1; echo "exit $?"`.

verdict(cmd, text, part, run)   text, part: output_of() of ev_hook · run: evf_shell.find() of the command
  "pass"  every test run printed 0, and no other line shows a failure or that no test ran
  "fail"  a run printed another code, and it is the run's own
  "red"   a run printed another code that can come from something else (`timeout`, a filter, a command before it) or that says it
          ran no test: no pass
  None    nothing is known: the caller keeps its verdict
gate(cmd, text, part, spot)     spot: that of one evf_shell.gate_runs() entry · "pass" | "fail" | None for a declared pipeline gate. Its
  contract is the exit code alone, so what its output says is not asked.

⚠A wrong "pass" is the worst error. A shape that is not listed here must stay None.
⚠The code counts only in the line its echo printed: that line must be in the output once, and nothing else may end like it.
⚠Metadata only (AGENTS.md rule 1): only these words leave this module, never the code or a piece of the text.
Pure: no I/O, never raises, linear time. Stdlib only, Python 3.9.
"""
import os
import re
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.append(_HERE)
import evf_shell   # noqa: E402
import evf_sum   # noqa: E402

MAX_RUNS = 8
MAX_LINE = 400   # start of a line that is matched against the fail markers
_PIPE, _NEXT = ("op", "|"), ("op", ";")
# As evf_shell writes them: `$?` · `${PIPESTATUS[0]}` · `${pipestatus[1]}` · `$pipestatus[1]`.
# ⚠The shell is not known. In the other one each but `$?` prints nothing or `[1]`, so no digits match (`printf %d` makes them a 0).
_MARK = re.compile(r"\0(?:\(([?01])\)|\{pipestatus\}\[1\])")
_ECHO_OPT = re.compile(r"-[neE]+")
_DIGITS = re.compile(r"[0-9]{1,3}\Z")
_TAIL = re.compile(r"(?:-n ?-?|-|--lines=)[1-9][0-9]*")   # ⚠not `-c`: it can cut the line of the code
_TEE_OPT = re.compile(r"-[ai]+|--append")
_GREP_ENDS = re.compile(r"-[A-Za-ln-pr-z]*[qm]|--(?:quiet|silent|max-count)")
# A count of failed tests in any wording, for a tool that evf_sum does not know. Turns a pass into None, never into a fail.
_FAILS = re.compile(r"(?i)(?<![\d,.])[1-9](?:[\d,]{0,12}\d)? (?:[a-z]{1,20} ){0,2}fail(?:ed|ures?|ing|s)?\b"
                    r"|\bfail(?:ed|ures?|ing|s)?(?: tests?)? {0,8}[:=]? {0,8}[1-9]|--- FAIL", re.ASCII)
_FUNC = re.compile(r"(?<![^\s;&|(){}])([^\s;&|(){}'\"]+)\s*\(\s*\)")   # the name of a shell function
_OUT = ((">&", "1"), (">&", "2"))   # redirects that stay in the output of the call


def _template(words):
    """(text before the code, text after it, True for `$?`) of the line that an echo or printf command prints, or None."""
    if any(isinstance(w, evf_shell.Loose) for w in words):   # ⚠zsh ends the line at `echo == $? ==`, and `***` prints file names
        return None
    name, args = words[0], words[1:]
    if name == "echo":
        k = next((k for k, w in enumerate(args) if not _ECHO_OPT.fullmatch(w)), len(args))
        if any("n" in w for w in args[:k]):
            return None
        line = " ".join(args[k:])
    elif name == "printf" and args and args[0].endswith(("\\n", "\n")):
        line = args[0]
        if "%" in line:
            spec = re.search("%[sd]", line)
            if line.count("%") != 1 or not spec or "\0" in line or len(args) != 2 or not _MARK.fullmatch(args[1]) \
                    or spec.group() == "%d" and args[1] != "\0(?)":   # ⚠%d prints 0 for the spelling that the shell does not know
                return None
            line = line[:spec.start()] + args[1] + line[spec.end():]
        elif len(args) != 1:
            return None
    else:
        return None
    m = _MARK.search(line)
    if not m or line.count("\0") != 1:   # ⚠`$(...)` before `$?` replaces the code
        return None
    a, b = line[:m.start()], line[m.end():]
    if "\\" in a.replace("\\n", "") + b.replace("\\n", "") or name == "echo" and "\\n" in b:   # ⚠bash prints `\n` as it stands
        return None
    a, b = a.replace("\\n", "\n").rpartition("\n")[2], b.replace("\\n", "\n").partition("\n")[0]
    if a[-1:].isdigit() or b[:1].isdigit():
        return None
    a, b, own = a.lstrip(), b.rstrip(), m.group(1) == "?"
    return (a, b, own) if a or b or own else None


def _line(lines, a, b, own):
    """(code, line number) of the only line that ends with a + code + b, when that is the whole line; else None."""
    other = () if own else tuple(" ".join(x.split()) for x in (a + b, a + "[1]" + b))   # from the shell that does not know the name
    hits = []
    for k, ln in enumerate(lines):
        m = _DIGITS.search(ln[:len(ln) - len(b)][-3:]) if ln.endswith(b) else None
        if m:
            left = ln[:len(ln) - len(b) - len(m.group())]
            if left.endswith(a):
                hits.append((m.group() if left == a else "", k))
        elif other and " ".join(ln.split()).endswith(other):
            return None
    if len(hits) != 1 or not hits[0][0]:
        return None
    code = int(hits[0][0])
    return (code, hits[0][1]) if code <= 255 and str(code) == hits[0][0] else None


def _stops(words):
    """True for a filter that can end before its input does: the run then fails on a closed pipe."""
    name = os.path.basename("".join(words[:1]))
    return name == "head" or name in ("grep", "egrep", "fgrep", "rg") and any(_GREP_ENDS.match(w) for w in words[1:])


def _through(words, last=True, tee=True):
    """True for a `tail`, `tee` or `cat` that hands on the last line it reads and nothing else. tee=False: also not a `tee` with a target.
    last=False: more output follows that line, so a tail can drop it."""
    name, args = os.path.basename("".join(words[:1])), words[1:]
    if name == "tail":
        return last and (not args or len(args) < 3 and bool(_TAIL.fullmatch(" ".join(args))))
    if name == "tee":
        return all(_TEE_OPT.fullmatch(w) or tee and not w.startswith("-") for w in args)
    return name == "cat" and not args   # ⚠`cat old` prints an older line, not what it is fed


def _shown(ev, i, reds, last=True):
    """True when what event i prints is in the output of the call."""
    while all(r in _OUT for r in reds):
        if ev[i + 1] != _PIPE:
            return True
        i += 2
        if ev[i][0] != "cmd" or not _through(ev[i][1], last):
            return False
        reds = ev[i][2]
    return False


def _spot(ev, groups, spot, lines):
    """(code, line number, True when a code other than 0 is the run's own) of one run, or None."""
    i, filters, closed = spot["i"], [], False
    timed = "time" in ev[i][1]
    if not spot["clean"] or ev[max(0, i - 1):i] == [_PIPE]:
        return None
    while ev[i + 1:i + 2] == [_PIPE]:
        i += 2
        if ev[i][0] != "cmd":
            return None
        timed = timed or "time" in ev[i][1]
        filters.append((evf_shell.unwrap(ev[i][1])[0], ev[i][2]))
    while ev[i + 1][0] == "close":
        i, closed = i + 1, True
        at = groups[i]
        if ev[i + 1:i + 2] == [_PIPE] or ev[max(0, at - 1):at] == [_PIPE]:
            return None
    j = i + 2
    # ⚠Only `;` or a newline: an echo behind `&&` or `||` may not run, and the test can print the same line itself.
    if ev[i + 1] != _NEXT or ev[j][0] != "cmd" or ev[j][3] or not ev[j][1]:
        return None
    t = _template(ev[j][1])
    if t and not t[2] and timed and filters:   # ⚠zsh: `time a | b` leaves only the code of `b` in pipestatus
        return None
    # ⚠`ls | grep x && npm test; echo ${PIPESTATUS[0]}`: with no match that is the 0 of `ls`, and no test ran
    if not t or (filters and not spot["pipefail"] if t[2] else closed or spot["joined"]) or not _shown(ev, j, ev[j][2]):
        return None
    for end, at in groups.items():
        if at < j < end:
            # ⚠`{ npm test; echo $?; cat log; } | tail`: the tail can drop the real line and keep one of the log
            if not _shown(ev, end, ev[end][1], all(e[0] == "close" or e == _NEXT for e in ev[j + 1:end])):
                return None
    got = _line(lines, *t)
    if not got:
        return None
    code = got[0]
    # ⚠Under pipefail the 1 can be the filter's: grep without a match, a file that `tail` or `tee` cannot open
    unsure = not spot["red"] or code == 141 or code in (126, 127) and spot["by"] or any(_stops(w) for w, _ in filters) \
        or t[2] and not all(_through(w, tee=False) and all(r in _OUT for r in reds) for w, reds in filters)
    return code, got[1], not unsure


def _red(ln):
    ln = ln.strip()
    return evf_sum._BAD.match(ln[:MAX_LINE]) or evf_sum._EXIT.search(ln) or evf_sum._G_RED.match(ln) or " FAILED" in ln or _FAILS.search(ln)


def _open(cmd, spots):
    """(events, groups, spots) of a line whose printed codes may be read, else None."""
    ev, groups, stack = evf_shell.segments(cmd) + [("end",)] * 3, {}, []   # groups: index of a close event -> index of its open event
    for k, e in enumerate(ev):
        # `exec` replaces the shell or its output; an alias can stand for the test; a `pipestatus` the command sets itself is no code in bash
        if e[0] == "cmd" and (e[1][:1] in (["exec"], ["alias"]) or "".join(e[1][:1]).startswith("pipestatus")):
            return None
        # ⚠`((exit 3); pytest a); npx jest; echo $?`: read as arithmetic, so the run inside is not in `spots`
        if e[0] == "cmd" and "".join(e[1][:1]).startswith("\0("):
            return None
        if e[0] == "open":
            stack.append(k)
        elif e[0] == "close":
            groups[k] = stack.pop()
    # ⚠`npm() { command npm "$@" | tail; }; npm test; echo $?`: the code of `tail`
    own = set(_FUNC.findall(cmd))
    if own and own.intersection(w for ws in [("echo", "printf", "tail", "tee", "cat")] + [ev[s["i"]][1] for s in spots] for w in ws):
        return None
    if any(e[0] == "cmd" and e[1][:1] == ["setopt"] for e in ev):   # ⚠an error in bash, where `$?` then stays the filter's
        spots = [dict(s, pipefail=False) for s in spots]
    return ev, groups, spots


def _lines(text):
    return [ln.strip() for ln in evf_sum._ANSI.sub("", text).split("\n")]


def _verdict(cmd, text, part, run):
    spots = run["spots"]
    if part or not spots or len(spots) > MAX_RUNS:
        return None
    seen = _open(cmd, spots)
    if not seen:
        return None
    (ev, groups, spots), lines = seen, _lines(text)
    got = [_spot(ev, groups, s, lines) for s in spots]
    own = {g[1] for g in got if g}
    rest = [ln for k, ln in enumerate(lines) if k not in own]
    reds = [g for g in got if g and g[0]]
    if reds:
        idle = len(spots) == 1 and evf_sum.idle("\n".join(rest), reds[0][0], spots[0]["by"])
        return "fail" if not idle and any(sure for _, _, sure in reds) else "red"
    if None in got or not all(s["tests"] for s in spots) or any(_red(x) for ln in rest for x in ln.split("\r")) or evf_sum.zero("\n".join(rest), False, run["runs"], run["gradle"]):
        return None
    return "pass"


def gate(cmd, text, part, spot):
    """See the module text. ⚠In doubt None."""
    try:
        seen = None if part else _open(cmd, [spot])
        got = seen and _spot(seen[0], seen[1], seen[2][0], _lines(text))
        return None if not got else "pass" if got[0] == 0 else "fail" if got[2] else None
    except Exception:  # noqa: BLE001 — a hook must never trap a session
        return None


def verdict(cmd, text, part, run):
    """See the module text. ⚠In doubt None."""
    try:
        return _verdict(cmd, text, part, run)
    except Exception:  # noqa: BLE001 — a hook must never trap a session
        return None
