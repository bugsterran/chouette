"""Test summary reader for ev_hook: `read(text, cut, runs, gradle, part, gap, own)` -> (res, passed, failed, skipped).

res is "pass", "fail" or "unknown"; each number is an int, or None when the output does not tell it. Unknown has three Nones.
A fail may have passed None (`tail -1` of unittest shows only the failures).
⚠go counts packages, never tests: the viewer compares the sizes of two runs. A go run with lines missing has passed None.
`zero(text, cut, runs, gradle)` -> True when the output says that no test ran (all skipped, none found). `read` calls that unknown.
`idle(text, rc, name)` -> True when a failed run of the tool `name` proves that it ran no test (tool missing, nothing to test).
`runner(text, names, cut)` -> the test tool as one fixed word, or None when the command and the output do not tell it for sure.
Formats: vitest, jest, node:test (spec, TAP), pytest, unittest, Gradle, Maven, go, cargo, cargo-nextest; mocha: failures only.
⚠Metadata only (AGENTS.md rule 1): only fixed words, ints and None leave this module, never a piece of the text.
⚠A false pass is the worst error: a pass needs passed >= 1, no failure, no fail marker and output that was not cut.
  Only exception: Gradle prints no count of passed tests, so its build line gives a pass or fail with three Nones (_builds).
Pure: no I/O, never raises. Stdlib only, Python 3.9.
"""
import re

MAX_CHARS = 64 * 1024
MAX_LINES = 600
MAX_LINE = 400
UNKNOWN = ("unknown", None, None, None)
PASS = ("pass", None, None, None)   # its size is not known


def _rx(p):
    return re.compile(p, re.ASCII)   # ⚠without ASCII, \d takes digits of other scripts


_ANSI = _rx(r"\x1b(?:\[[0-?]{0,64}[ -/]{0,8}[@-~]|\][^\x07\x1b]{0,400}(?:\x07|\x1b\\)|[()][0-9A-B]|[=>78M])")
_N = r"\d{1,9}"
_LOG = r"(?:\[(?:INFO|WARNING|ERROR)\] )?"   # Maven prefix

# vitest: `Tests  1 failed | 2 passed (3)`; jest: `Tests:       1 failed, 2 passed, 3 total`
_VT_LIST = r"(%s [a-z ]{1,20}(?: \| %s [a-z ]{1,20}){0,8}) \((%s)\)" % (_N, _N, _N)
_JEST_LIST = r"(%s [a-z]{1,20}(?:, %s [a-z]{1,20}){0,8}), (?:%s of )?(%s) total" % (_N, _N, _N, _N)   # `2 of 5`: not all suites ran
_VITEST = _rx(r"Tests +" + _VT_LIST)
_JEST = _rx(r"Tests: +" + _JEST_LIST)
_SUITE_LINE = _rx(r"Test Files +\d|Test Suites: +\d")
_VT_SUITES = _rx(r"Test Files +" + _VT_LIST)
_JEST_SUITES = _rx(r"Test Suites: +" + _JEST_LIST)
_VT_END = _rx(r"(?:Start at|Duration) +\d")
_PYTEST = _rx(r"(?:=+ )?(%s [a-z]{1,20}(?: [a-z]{1,20})?(?:, %s [a-z]{1,20}(?: [a-z]{1,20})?){0,12})"
              r" in [\d.]{1,20} ?s(?:econds)?(?: \([^()]{1,40}\))?(?: =+)?" % (_N, _N))
_ITEM = _rx(r"(%s) ([a-z]+(?: [a-z]+)?)" % _N)
_NODE = _rx(r"(?:#|\u2139) (tests|suites|pass|fail|cancelled|skipped|todo) (%s)" % _N)
_NODE_ORDER = ("tests", "suites", "pass", "fail", "cancelled", "skipped", "todo")   # as printed
_UT_RAN = _rx(r"Ran (%s) tests? in [\d.]{1,20}s" % _N)
_UT_END = _rx(r"(OK|FAILED)(?: \(([a-z]+(?: [a-z]+)?=%s(?:, [a-z]+(?: [a-z]+)?=%s){0,8})\))?" % (_N, _N))
_UT_ITEM = _rx(r"([a-z]+(?: [a-z]+)?)=(%s)" % _N)
_GRADLE = _rx(r"(%s) tests? completed, (%s) failed(?:, (%s) skipped)?" % (_N, _N, _N))
_MAVEN = _rx(_LOG + r"Tests run: (%s), Failures: (%s), Errors: (%s), Skipped: (%s)(?:, Flakes: %s)?" % ((_N,) * 5))
_MVN_OK = _rx(_LOG + r"BUILD SUCCESS")
_CARGO = _rx(r"test result: (?:ok|FAILED)\. (%s) passed; (%s) failed; (%s) ignored;.{0,120}" % ((_N,) * 3))
_CARGO_RERUN = _rx(r"error: (?:doc)?test failed, to rerun")
_NEXTEST = _rx(r"Summary \[ {0,9}[\d.]{1,20}s\] (%s)(?:/(%s))? tests? run: (.{1,200})" % (_N, _N))
_NX_NOTE = _rx(r" \([^()]{1,120}\)")   # `3 passed (1 slow, 1 flaky)`
_NX_ITEM = _rx(r"(%s) (passed|failed|exec failed|timed out|skipped)" % _N)
_MOCHA_RED = _rx(r"(%s) failing" % _N)
_GO_TEST = _rx(r"--- (PASS|FAIL|SKIP): \S+ \([\d.]+s\)")
_GO_PKG = _rx(r"(?:(ok  )\t(\S+)\t(?:[\d.]+s|\(cached\))(?!.*\[no tests to run\]).*|FAIL\t(\S+)(?:\t[\d.]+s| \[(?:build|setup) failed\]))")

# Each of these turns a pass into unknown, never anything into a fail. Tested with match() on the stripped line.
_BAD = _rx(
    r"FAIL(?:ED|URE)?\b"
    r"|not ok \d"
    r"|(?:Test Files +|Test Suites: +|Snapshots:? +).{0,80}?\b[1-9]\d* failed"
    r"|(?:Type )?Errors +[1-9]\d* errors?\b|\S+ (?:Unhandled (?:Error|Rejection)|Startup Error|Failed (?:Suites|Tests) \d)|No test(?: file)?s found"
    r"|" + _LOG + r"(?:BUILD FAIL|There are test failures|Failed to execute goal|Tests run: .{0,40}(?:Failures|Errors): [1-9])"
    r"|> Task \S+ FAILED"
    r"|test result: FAILED|Coverage failure: "
    r"|npm (?:ERR!|error)|\S{0,4} ?(?:ELIFECYCLE|ERR_PNPM)|error Command failed"
    r"|error(?:\[E\d+\])?: |panic: |make(?:\[\d+\])?: \*\*\*"
    r"|(?:#|\u2139) Error: "   # node:test coverage threshold
    r"|ImportError while loading conftest|ERROR: file or directory not found|(?:=+ )?no tests ran|Error: Cannot find module"
    r"|Node\.js v\d+\.\d+\.\d+$"   # last line of a node script that threw
    r"|(?:\S{0,60}sh|\(eval\)): ?.{0,120}(?:command not found|: not found$)"
    r"|(?:ERROR: )?(?:Jest: |Coverage for ).{0,200}threshold"
    r"|!{4,} \S"   # pytest stopped early (Interrupted, KeyboardInterrupt, -x)
)
# A red exit code echoed anywhere in a line: `test exit: 1`, `rc=1 done`, `=== exit 1 ===`. Same effect as _BAD, but search().
_EXIT = _rx(r"(?i)(?<![a-z])(?:exit(?:ed)?|rc)(?: with)?(?:[ _-]?(?:code|status))?(?: ?[:=] ?[1-9]\d{0,2}(?![\w.])| ?[1-9]\d{0,2}\W{0,40}$)")

# zero(): lines and words that say no test ran.
_Z_NONE = _rx(r"No test(?: file)?s found(?:, exiting with code 0| related to files changed since .{1,80})|(?:=+ )?no tests ran in [\d.]{1,20}s(?: =+)?"
              r"|Tests: +0 total|Tests +no tests|Summary \[ {0,9}[\d.]{1,20}s\] 0 tests run: 0 passed(?:, \d{1,9} skipped)?")
_Z_GO = _rx(r"\?   \t\S+\t\[no test files\]|ok  \t\S+\t.{0,120}\[no tests to run\]")
_Z_MVN = _rx(_LOG + r"No tests to run\.")
_Z_WORDS = ("skipped", "deselected", "todo", "warning", "warnings")   # ⚠not xfailed: such a test ran
_Z_RAN = _rx(r"[1-9][\d,]{0,12} {1,3}pass|[1-9]\d{0,8} measured;")   # a runner read() does not know (mocha `10 passing`), cargo benches
_Z_BUILD = _rx(r"BUILD SUCCESSFUL\b")   # ⚠Gradle prints no count of passed tests

# idle(): (tools or None for all, exit code, True when the tool is missing, line that proves it). ⚠A load error, a crash and a bad config print none of these lines and stay a fail.
_I_BIN = (r"(?:[^\s:]{0,200}/)?(?:pytest|py\.test|python[\d.]*|coverage|uv|poetry|pdm|hatch|pipenv|rye|jest|vitest|mocha|playwright|node|tsx|npx|bunx|pnpx"
          r"|npm|pnpm|yarn|bun|go|cargo|gradlew?|mvnw?|mvnd)")
_I_JS = ("jest", "vitest", "mocha", "playwright")
_I_NPM = _rx(r"npm (?:error|ERR!|warn|WARN|notice)\b.*")
_I_BEGAN = _rx(r"(?:=+ )?test session starts|collected \d|RUN +v\d|PASS |> Task |\[INFO\] ")
_I_LINES = (
    (None, 127, True, _rx(r"(?:(?:[^\s:]{0,200}sh|\(eval\)|env|pyenv): ?(?:line \d+: |\d+: )?)?(?:(?:command not found|no such file or directory): " + _I_BIN
                    + r"|" + _I_BIN + r": (?:command not found|not found|No such file or directory))")),
    (("pytest",), 1, True, _rx(r".{0,300}python[\d.]*(?:\.exe)?: No module named (?:pytest|coverage)")),
    (_I_JS, 1, True, _rx(r"npm (?:error|ERR!) (?:could not determine executable to run|npx canceled due to missing packages and no YES option: .{1,300})")),
    (("jest", "vitest"), 1, False, _rx(r"No test(?: file)?s found, exiting with code 1")),
    (("pytest",), 4, False, _rx(r"ERROR: (?:file or directory )?not found: .{1,380}")),
    (("cargo",), 4, False, _rx(r"error: no tests to run")))   # nextest

# Gradle's own lines. ⚠The time is part of the match: Ant prints `BUILD SUCCESSFUL` alone.
_G_BUILD = _rx(r"BUILD (SUCCESSFUL|FAILED) in \d{1,9}(?:ms|[dhms])(?: \d{1,9}(?:ms|[dhms])){0,4}")
_G_TASK = _rx(r"> Task (:(?:[^\s:]{1,80}:){0,12})(\w{1,120})(?: (FAILED|UP-TO-DATE|FROM-CACHE|NO-SOURCE|SKIPPED))?")
_G_RED = _rx(r"(?:> )?There were failing tests\b")
_G_IDLE = ("NO-SOURCE", "SKIPPED")
# ⚠Copies of evf_cmd._GRADLE_TEST and _GRADLE_SURE (pinned by test_evf_sum.py): this module imports none of the others.
_G_TEST = re.compile(r"(?!clean|compile|(?:assemble|bundle|package|process|generate|merge|lint|install|uninstall)(?![a-z])|\w*(?:Classes|Jar)$)"
                     r"(?:test(?:[A-Z]\w*)?|\w+Tests?)")
_G_SURE = re.compile(r"test(?:[A-Z]\w*UnitTest)?|connected(?:[A-Z]\w*)?AndroidTest|jvmTest"
                     r"|(?:unit|integration|functional|acceptance|e2e|smoke|contract)Tests?")

# runner(): lines that only this tool prints. ⚠`# tests 3`, `# pass 3` and `# fail 0` do not name node:test: mocha and QUnit print them as TAP.
_R_NODE = _rx(r"\u2139 (?:tests|suites|pass|fail|cancelled|skipped|todo) %s|# (?:suites|cancelled|skipped) %s" % (_N, _N))
_R_MOCHA = _rx(_N + r" passing \(\d{1,9}(?:ms|[smhd])\)")
_R_PLAYWRIGHT = _rx(_N + r" passed \((?:\d{1,3}ms|\d{1,9}\.\d[smhd])\)")   # ⚠TestCafe prints `5 passed (3s)`, without the decimal
_R_CYPRESS = _rx(r"\(Run (?:Starting|Finished)\)")   # it prints mocha's summary; not a word of the list, so it only blocks
_R_PYTEST_LINE = _rx(r"=+ %s errors? in [\d.]{1,20}s.{0,60}|(?:=+ )?no tests ran in [\d.]{1,20}s(?: =+)?" % _N)
_R_FORMATS = (("vitest", _VITEST), ("vitest", _VT_SUITES), ("jest", _JEST), ("jest", _JEST_SUITES), ("node", _R_NODE), ("unittest", _UT_RAN),
              ("gradle", _GRADLE), ("maven", _MAVEN), ("go", _GO_TEST), ("go", _GO_PKG), ("cargo", _CARGO), ("cargo", _NEXTEST),
              ("mocha", _R_MOCHA), ("playwright", _R_PLAYWRIGHT), ("pytest", _R_PYTEST_LINE), ("", _R_CYPRESS))
# Lines that say a tool ran but do not prove which: (tools known to print it, line). They never name one, and block every other word.
# ⚠Without them `vitest run && playwright test` with every Playwright test red (`5 failed`, no time) reads as vitest alone.
_R_HINTS = ((("playwright",), _rx(_N + r" (?:failed|flaky|interrupted|skipped|did not run)|Error: No tests found.{0,80}")),
            (("playwright",), _rx(r"%s(?:/%s)? (?:passed|failed) \([^()]{1,20}\)" % (_N, _N))),   # also TestCafe
            (("mocha",), _rx(_N + r" (?:passing|failing|pending)")), (("node", "mocha"), _rx(r"# (?:tests|pass|fail) {1,3}" + _N)),
            (("pytest",), _rx(_N + r" errors? in [\d.]{1,20}s")), (("vitest",), _rx(r"No test files found.{0,80}")), (("jest",), _rx(r"No tests found.{0,80}")),
            ((), _rx(r"%s (?:pass|fail)|Ran %s tests? across .{1,80}|%s tests? (?:passed|failed).{0,80}" % (_N, _N, _N))),   # bun, ava
            ((), _rx(r"%s (?:specs?|examples?|runs), .{0,80}\bfailures?.{0,80}|(?:ok|FAILED) \| .{0,40}\b%s (?:passed|failed).{0,80}" % (_N, _N))),   # jasmine, rspec, deno
            ((), _rx(r"OK \(%s tests?, .{1,80}|Tests: %s, Assertions: .{1,120}" % (_N, _N))))   # phpunit
_R_PYTEST = ("passed", "failed", "skipped", "deselected", "xfailed", "xpassed")   # ⚠_PYTEST alone also takes `12 files changed in 3s`


def _lines(text, most=MAX_LINES):
    """Last lines of the text, bounded, without ANSI codes; a line redrawn with CR counts as its last state."""
    if len(text) > MAX_CHARS:
        text = text[-MAX_CHARS:].partition("\n")[2]   # ⚠the first line is a fragment: `12 passed` could read as `2 passed`
    out = []
    for ln in _ANSI.sub("", text).split("\n")[-most:]:
        ln = ln.rstrip().rpartition("\r")[2]
        if len(ln) <= MAX_LINE:
            out.append(ln)
    return out


def _add(a, b):
    return None if a is None or b is None else a + b


class _Sum(object):
    def __init__(self):
        self.n = (0, 0, 0)
        self.seen = set()
        self.found = 0      # summaries, a repeated one once
        self.runs = 0       # runs they prove: many go or cargo lines can come from one run
        self.weak = False   # a summary was found, but the part that could show a failure was not
        self.go = False
        self.each = False   # go, cargo: one line per package or binary, so a dropped line can be a red one

    def add(self, passed, failed, skipped, key=None, found=1, runs=None):
        """⚠key: an identical summary line printed again (tee + grep) is the same run."""
        if key is not None:
            if key in self.seen:
                return
            self.seen.add(key)
        self.found += found
        self.runs += found if runs is None else runs
        if passed is not None and passed < 0:
            passed = None   # unittest: subtests can fail or skip more often than there are tests
        self.n = tuple(_add(a, b) for a, b in zip(self.n, (passed, failed, skipped)))


def _items(s):
    """`1 failed, 2 passed, 1 skipped` -> (passed, failed, skipped). A pytest «error» is a red test or module: failed."""
    d = {}
    for n, word in _ITEM.findall(s):
        d[word] = d.get(word, 0) + int(n)
    return d.get("passed", 0), d.get("failed", 0) + d.get("error", 0) + d.get("errors", 0), d.get("skipped", 0)


def _whole(m):
    """⚠A run stopped early (`--bail`, jest `2 passed, 2 of 5 total`, vitest `2 passed (5)`) names fewer parts than its total."""
    return m is not None and sum(int(n) for n, _ in _ITEM.findall(m.group(1))) == int(m.group(2))


def _node(block, total):
    """One node:test counter block, maybe with lines filtered out by a grep or tail.
    ⚠A timed-out test counts as `cancelled` with `fail 0` and exit 1: a pass needs that line, or a `tests` total that leaves no room."""
    if "fail" not in block:
        total.weak = True
        return
    rest = None
    if "tests" in block and "pass" in block:
        rest = block["tests"] - sum(block.get(k, 0) for k in ("pass", "fail", "cancelled", "skipped", "todo"))
    if block.get("cancelled", rest) != 0:
        total.weak = True
    total.add(block.get("pass"), block["fail"], block.get("skipped", 0 if rest == 0 else None),
              ("node",) + tuple(sorted(block.items())))


def _unittest(ran, m, total):
    d = {k: int(n) for k, n in _UT_ITEM.findall(m.group(2) or "")}
    red = d.get("failures", 0) + d.get("errors", 0) + d.get("unexpected successes", 0)
    skipped = d.get("skipped", 0)
    if ran is None:
        if red:   # a bare `OK` proves nothing, `FAILED (failures=2)` does
            total.add(None, red, skipped, ("unittest", m.group(0)))
        return
    total.add(int(ran.group(1)) - red - skipped - d.get("expected failures", 0), red, skipped,
              ("unittest", ran.group(0), m.group(0)))


def _go(lines, total):
    """Packages only, each once, with and without -v: a count of tests would not compare with a run of the same packages without -v.
    Skipped tests are not counted: without -v go does not print them."""
    tests, seen, pkgs, times = [], set(), {}, {}
    for ln in lines:
        m = _GO_TEST.fullmatch(ln)
        if m:
            tests.append(m.group(1))
            continue
        m = _GO_PKG.fullmatch(ln)
        if m:
            name = m.group(2) or m.group(3)
            times[name] = times.get(name, 0) + (ln not in seen)
            seen.add(ln)
            pkgs[name] = pkgs.get(name, True) and bool(m.group(1))
    if not tests and not pkgs:
        return
    total.each = total.go = True
    good, red = sum(pkgs.values()), tests.count("FAIL")
    runs = max(times.values(), default=0)   # ⚠one run prints a package once, so its packages prove no second run
    bad = len(pkgs) - good
    if red and not bad:
        total.add(None, red, None)   # the line of the failed package is not in view
    elif not pkgs:
        total.weak = True
        total.add(0, 0, None)
    elif not bad and tests and tests.count("SKIP") == len(tests):   # -v, nothing ran
        total.add(0, 0, None, found=len(seen), runs=runs)
    else:
        total.add(good, bad, None, found=len(seen), runs=runs)


def _nextest(m, total):
    """One cargo-nextest `Summary` line; returns its failures. `4/10 tests run` = stopped early: a red has the size of the whole
    run, and without a failure the rest is not known."""
    ran, of = int(m.group(1)), int(m.group(2) or m.group(1))
    d, odd = {}, False
    for x in _NX_NOTE.sub("", m.group(3)).split(", "):
        it = _NX_ITEM.fullmatch(x)
        if it:
            d[it.group(2)] = int(it.group(1))
        odd = odd or not it
    good, red = d.get("passed", 0), d.get("failed", 0) + d.get("exec failed", 0) + d.get("timed out", 0)
    odd = odd or ran != good + red or of < ran
    if not red and (odd or m.group(2)):
        total.weak = True
    total.add(None if odd else of - red, red, d.get("skipped", 0), ("nextest", m.group()))
    return red


def _cargo(crates, nextest, lines, total):
    """`test result` lines as (line, indented), one per test binary. nextest: failures of its summary, None without one.
    ⚠nextest runs each test in its own process and prints the output of some: such a line holds one test, which its summary counts."""
    lone = False
    if nextest is not None:
        flat = [(m, int(m.group(1)) + int(m.group(2)) == 1) for m, inner in crates if not inner]
        crates = [(m, one) for m, one in flat if not one]
        lone = nextest == 0 and any(one and m.group(2) == "1" for m, one in flat) and not any(int(m.group(2)) for m, _ in crates)
    for m, _ in crates:
        total.each = True
        total.add(*(int(x) for x in m.groups()), runs=0)
    total.runs += bool(crates)   # ⚠one line per test binary: two runs cannot be told from one
    if lone and any(_CARGO_RERUN.match(ln) for ln in lines):   # one red doctest, not a test that nextest ran again: only cargo prints this
        good, red, skipped = total.n
        total.n = (good - 1 if good else good, _add(red, 1), skipped)   # it may be in the size already


def _tested(tasks):
    """True: a test task of one build ran · "?": only tasks that may run no test (_G_SURE) did · False: those shown had nothing
    to run · None: none is shown."""
    idle = [p for p, _, label in tasks if label in _G_IDLE]
    # ⚠A task that only groups others (`:test` on Android, `:allTests`) is UP-TO-DATE also when each of them had NO-SOURCE.
    ran = [name for own, name, label in tasks
           if label not in _G_IDLE and not ((label == "UP-TO-DATE" or name == "allTests") and any(p.startswith(own) for p in idle))]
    if ran:
        return True if any(_G_SURE.fullmatch(x) for x in ran) else "?"
    return False if tasks else None


def _builds(lines, gradle):
    """(word, builds whose test tasks had nothing to run) from Gradle's build lines; word: "pass" | "fail" | "none" (no test ran) | None.
    gradle = (Gradle commands of the call or None, all of them are test runs), as evf_shell.find() gives it.
    ⚠A build line does not name its command: `assemble; test | tail -1` may show only the first one's. So a pass needs one
    line per command, and a red line is the tests' only when every command is a test run."""
    n, pure = gradle
    builds, tasks, red, lost = {}, [], False, False
    for raw in lines:
        ln = raw.strip()
        m = _G_TASK.fullmatch(ln)
        if m:
            if _G_TEST.fullmatch(m.group(2)) and not m.group(1).startswith(":buildSrc:"):
                tasks.append(m.groups())
            continue
        if _G_BUILD.fullmatch(ln):   # printed again (tee + grep): the same build
            builds.setdefault(ln, []).extend(tasks)
            tasks = []
        elif _G_RED.match(ln):
            red = True
        elif ln.endswith(" FAILED") or " > " in ln and " FAILED" in ln:   # one test; a green build after it retried or ignores it
            lost = True
    if n is not None and len(builds) > n:
        return None, 0
    if red or any(b.startswith("BUILD FAILED") for b in builds):
        return "fail" if pure else None, 0
    if lost or n is None or len(builds) != n:
        return None, 0
    if n == 1:   # `test | tail -1; grep Task log`: the task lines can stand below the build line
        tasks = [t for b in builds.values() for t in b] + tasks
        builds = {}
    said = [_tested(t) for t in list(builds.values()) + [tasks]]
    if "?" in said:
        return None, 0
    idle = said.count(False)
    return "pass" if not idle else None if True in said else "none", idle


def _read(text, cut, runs, gradle=None, part=False, gap=0, own=False):
    lines = _lines(text)
    total, block, ran, crates, nextest = _Sum(), {}, None, [], None
    web = suites = open_ = mvn = built = bad = False
    for raw in lines:
        ln = raw.strip()
        if not ln:
            continue
        m = _NODE.fullmatch(ln)
        if m:
            at = _NODE_ORDER.index(m.group(1))
            if block and at <= max(_NODE_ORDER.index(k) for k in block):   # the next run's block
                _node(block, total)
                block = {}
            block[m.group(1)] = int(m.group(2))
            continue
        if block:
            _node(block, total)
            block = {}
        m = _UT_END.fullmatch(ln)
        if m:
            bad = bad or m.group(1) == "FAILED"
            _unittest(ran, m, total)
            ran = None
            continue
        ran = _UT_RAN.fullmatch(ln)   # only blank lines may stand between it and OK/FAILED
        if ran:
            continue
        if _BAD.match(ln) or _EXIT.search(ln):
            bad = True
        if _SUITE_LINE.match(ln):
            suites = True
            if not _whole(_VT_SUITES.fullmatch(ln) or _JEST_SUITES.fullmatch(ln)):
                total.weak = True
            continue
        if _VT_END.match(ln):
            open_ = False
            continue
        if _MVN_OK.fullmatch(ln):
            built = True
            total.add(0, 0, 0)   # ⚠one per run: the totals are one per module
            continue
        m = _VITEST.fullmatch(ln)
        if m and ("web", ln) not in total.seen:
            open_ = True
        m = m or _JEST.fullmatch(ln)
        if m:
            web = True
            total.weak = total.weak or not _whole(m)
            total.add(*_items(m.group(1)), key=("web", ln))
            continue
        m = _PYTEST.fullmatch(ln)
        if m:
            total.add(*_items(m.group(1)), key=("pytest", ln))
            continue
        # ⚠Two modules can have equal totals: these three are summed without a key.
        m = _GRADLE.fullmatch(ln)
        if m:
            n, red, skipped = int(m.group(1)), int(m.group(2)), int(m.group(3) or 0)
            total.add(n - red - skipped, red, skipped)
            continue
        m = _MAVEN.fullmatch(ln)
        if m:
            mvn = True
            n, f, e, skipped = (int(x) for x in m.groups())
            total.add(n - f - e - skipped, f + e, skipped, found=0)
            continue
        m = _CARGO.fullmatch(ln)
        if m:
            crates.append((m, raw[:1] in (" ", "\t")))
            continue
        m = _NEXTEST.fullmatch(ln)
        if m:
            nextest = (nextest or 0) + _nextest(m, total)
            continue
        m = _MOCHA_RED.fullmatch(ln)
        if m:
            total.add(None, int(m.group(1)), None, ("mocha", ln))
    if block:
        _node(block, total)
    _cargo(crates, nextest, lines, total)
    _go(_lines(text, MAX_CHARS) if text.count("\n") >= MAX_LINES else lines, total)   # -v prints far more lines than packages
    late = gap == 2 or len(text) > MAX_CHARS
    passed, failed, skipped = total.n
    if failed:
        # ⚠A package may be missing: a red read too small ends at a pass that is too small.
        if total.go and (cut or gap or late):
            passed = None
        return "fail", passed, failed, skipped
    word = _builds(lines, gradle)[0] if gradle else None
    if word == "fail":
        return "fail", None, None, None
    # ⚠A grep or tail can hide the line that shows the failure: a test file that did not load is only in the line above `Tests`,
    # vitest's unhandled errors only between `Tests` and `Start at`, a Maven module that did not compile only in BUILD FAILURE.
    if (web and not suites) or open_ or (mvn and not built) or (part and total.each):
        total.weak = True
    if word == "pass" and not (cut or bad or total.weak or total.found or runs is None):
        return PASS
    # ⚠Two runs in one call and one summary: the other run died without one (`pytest a | tail -5; pytest b | tail -5`).
    if cut or bad or total.weak or not passed or runs is None or (total.found if own else total.runs) < runs:
        return UNKNOWN
    return PASS if total.go and late else ("pass", passed, failed, skipped)


def _zero_items(m):
    return all(word in _Z_WORDS or not int(n) for n, word in _ITEM.findall(m.group(1)))


def _zero_node(b):
    return b.get("pass") == 0 and b.get("fail") == 0 and not b.get("cancelled") and b.get("tests") == b.get("skipped", 0) + b.get("todo", 0)


def _zero(text, cut, runs, gradle=None):
    if cut or runs is None or len(text) > MAX_CHARS or text.count("\n") >= MAX_LINES or _Z_RAN.search(_ANSI.sub("", text)):
        return False   # ⚠a long text is read in part: the tests that ran can be in the other part
    if gradle:
        lines = [ln.strip() for ln in _lines(text)]
        word, idle = _builds(lines, gradle)
        return word == "none" and idle >= max(runs, 1) and _read(text, cut, runs) == UNKNOWN \
            and not any(_BAD.match(ln) or _EXIT.search(ln) or _GRADLE.fullmatch(ln) for ln in lines)
    seen, blocks, ran, skip, mvn, built = set(), [], 0, False, False, 0   # seen: zero summaries, a repeated one once
    for raw in _lines(text):
        ln = raw.strip()
        m = _NODE.fullmatch(ln)
        if m:
            if not blocks or m.group(1) in blocks[-1]:
                blocks.append({})
            blocks[-1][m.group(1)] = int(m.group(2))
            continue
        if not ln:
            continue
        m = _UT_END.fullmatch(ln)
        if ran:   # unittest: `Ran 3 tests` needs `OK (skipped=3)`
            if not m or m.group(2) != "skipped=%d" % ran:
                return False
            seen.add(("unittest", ran))
            ran = 0
            continue
        m = _UT_RAN.fullmatch(ln)
        if m:
            ran = int(m.group(1))
            if not ran:
                seen.add("unittest")
            continue
        if _Z_NONE.fullmatch(ln) or _Z_GO.fullmatch(ln):
            seen.add(ln)
            continue
        if _BAD.match(ln) or _EXIT.search(ln) or _Z_BUILD.match(ln) or _GRADLE.fullmatch(ln):
            return False
        if _MVN_OK.fullmatch(ln):
            built += 1
            continue
        m = _MAVEN.fullmatch(ln)
        if m or _Z_MVN.fullmatch(ln):
            if m and m.group(1) != m.group(4):
                return False
            mvn = True
            continue
        m = _VITEST.fullmatch(ln) or _JEST.fullmatch(ln)
        if m and not _whole(m):
            return False
        m = m or _PYTEST.fullmatch(ln)
        if m:
            if not _zero_items(m):
                return False
            seen.add(ln)
            continue
        m = _CARGO.fullmatch(ln)
        if m:
            if int(m.group(1)) or int(m.group(2)):
                return False
            seen.add(("cargo", len(seen)))   # two crates can have equal lines
            continue
        m = _GO_TEST.fullmatch(ln)
        if m:
            if m.group(1) != "SKIP":
                return False
            skip = True
            continue
        if _GO_PKG.fullmatch(ln):
            if not skip:   # -v prints the tests of a package above its line
                return False
            seen.add(ln)
            skip = False
    if ran or not all(_zero_node(b) for b in blocks) or bool(built) != mvn:
        return False
    return len(seen) + len({tuple(sorted(b.items())) for b in blocks}) + built >= max(runs, 1)


def zero(text, cut=False, runs=1, gradle=None):
    """True when every run in `text` says that it ran no test. ⚠In doubt False: the caller then keeps «passed, count not known»."""
    try:
        return isinstance(text, str) and _zero(text, cut, runs, gradle)
    except Exception:  # noqa: BLE001 — a hook must never trap a session
        return False


def _idle(text, rc, name):
    if len(text) > MAX_CHARS or text.count("\n") >= MAX_LINES or _Z_RAN.search(_ANSI.sub("", text)) or _read(text, False, 1) != UNKNOWN:
        return False
    if rc == 5:   # ⚠a test that ends the process with 5 prints no summary
        return name in ("pytest", "unittest") and _zero(text, False, 1)
    lines = [ln.strip() for ln in _lines(text)]
    for tools, code, missing, rx in _I_LINES:
        if rc == code and (tools is None or name in tools) and any(rx.fullmatch(ln) for ln in lines):
            rest = [ln for ln in lines if not (rx.fullmatch(ln) or _Z_NONE.fullmatch(ln) or name in _I_JS and _I_NPM.fullmatch(ln))]
            return not any(_BAD.match(ln) or _EXIT.search(ln) or missing and _I_BEGAN.match(ln) for ln in rest)
    return False


def idle(text, rc, name):
    """True when a run that failed with exit code `rc` ran no test. text: its whole output; name: its tool, as the command names it.
    ⚠In doubt False: the caller then keeps the fail."""
    try:
        return bool(name) and isinstance(text, str) and _idle(text, rc, name)
    except Exception:  # noqa: BLE001 — a hook must never trap a session
        return False


def read(text, cut=False, runs=1, gradle=None, part=False, gap=0, own=False):
    """Counts of the test summaries in `text`. cut=True: the end of the output is missing, so only a failure counts.
    runs: how many test runs printed into it, each owes a summary for a pass; None = not known, so never a pass.
    gradle: `gradle` of evf_shell.find(); None = build lines are not read.
    part: `part` of evf_shell.find(): a line can be missing, so go and cargo lines give no pass.
    gap: 1 = a pipe can have dropped lines above the end (`tail`), so a go fail has no size; 2 = the text starts in the middle of the output,
    so a go pass has none either.
    own: the exit code says that every run passed, so go and cargo lines that prove one run only do for several."""
    try:
        return _read(text, cut, runs, gradle, part, gap, own) if isinstance(text, str) else UNKNOWN
    except Exception:  # noqa: BLE001 — a hook must never trap a session
        return UNKNOWN


def _formats(text):
    """(tools whose summary lines are in the text; "" = one that is not in the list, [owners of a line that proves no tool])."""
    seen, hints = set(), set()
    for raw in _lines(text):
        ln = raw.strip()
        if not ln:
            continue
        seen.update(word for word, rx in _R_FORMATS if word not in seen and rx.fullmatch(ln))
        m = _PYTEST.fullmatch(ln)
        if m and any(word in _R_PYTEST for _, word in _ITEM.findall(m.group(1))):
            seen.add("pytest")
        m = _UT_END.fullmatch(ln)
        if m and m.group(2):
            seen.add("unittest")
        hints.update(own for own, rx in _R_HINTS if own not in hints and rx.fullmatch(ln))
    return seen, hints


def runner(text, names, cut=False):
    """The tool that ran every test run of the call, or None. names: `names` of evf_shell.find().
    cut=True: the text may miss a part of the output. ⚠A script can run two tools and `| tail` shows only the last one: `jest && vitest`
    is jest when red and vitest when green, so its red would never close. Then only the command can name the tool.
    ⚠In doubt None: the viewer compares two known words, and a wrong one keeps a red open or closes another tool's."""
    try:
        if len(set(names)) != 1 or names[0] is None and len(names) != 1:
            return None
        if not names[0] and (cut or len(text) > MAX_CHARS or text.count("\n") >= MAX_LINES):   # _lines() reads the end only
            return None
        seen, hints = _formats(text)
        if any(not (seen | {names[0]}).intersection(own) for own in hints):
            return None
        if names[0]:
            return names[0] if seen <= {names[0]} else None
        return seen.pop() or None if len(seen) == 1 else None
    except Exception:  # noqa: BLE001 — a hook must never trap a session
        return None
