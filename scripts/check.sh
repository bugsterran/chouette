#!/bin/bash
# Single gate runner: check.sh [--fast|--full]  (default --full). Fail-fast; last line is PASS or FAIL.
# --fast skips the unit tests (except tests/test_arch.py, the row key-set and repo-rule tests, and tests that name a changed file) and the screen check (pre-commit hook).
set -u
MODE=full
case "${1:-}" in
  --fast) MODE=fast ;;
  --full|"") MODE=full ;;
  *) echo "usage: $0 [--fast|--full]" >&2; exit 2 ;;
esac
cd "$(dirname "$0")/.." || exit 2
PY=/usr/bin/python3            # ⚠launchd runs 3.9.6; another python lets newer syntax slip through
TMP=$(mktemp -d "${TMPDIR:-/tmp}/chouette-check.XXXXXX")
T0=$(date +%s)
S0=$T0; nf=0
# Evidence: one JSON line per run (scripts/evidence_rec.py). ⚠ bash $HOME is the user's home, not Chouette's HOME.
EV="${CHOUETTE_EVIDENCE:-${MAILBOX_DIR:-$HOME/.mailbox-mcp}/evidence.jsonl}"
export CHOUETTE_EV_SCREEN="$TMP/screen.json"
VERDICT=""   # set only in fail() and right before the PASS echo
finish() {
  local rc=$? head st dirty=0
  # ⚠A run stopped midway is unknown: no row (an rc 0 row read as a passed gate; a red one would pair with the next PASS as a catch).
  if [ -z "$VERDICT" ]; then
    [ "$rc" -ne 0 ] || rc=1
    echo "STOPPED ($MODE) before a verdict — not recorded; logs: $TMP"
    exit "$rc"
  fi
  trap '' INT TERM HUP   # the verdict is out: finish its row
  head=$(git rev-parse --short HEAD 2>/dev/null)
  # ⚠'' = git gave no answer (recorded as null), never «clean»
  if st=$(git status --porcelain --untracked-files=no 2>/dev/null); then [ -z "$st" ] || dirty=1; else dirty=""; fi
  local a=("$EV" "$MODE" "$rc" "$PWD" "$head" "$dirty" "$TMP/steps.tsv")
  [ -f "$TMP/screen.json" ] && a+=("$TMP/screen.json")
  "$PY" scripts/evidence_rec.py "${a[@]}" >/dev/null 2>&1 || true
  [ "$rc" -eq 0 ] && rm -rf "$TMP"   # logs stay on FAIL
  exit "$rc"
}
trap finish EXIT
trap 'exit 130' INT; trap 'exit 143' TERM; trap 'exit 129' HUP
# rec <name> <rc>: step row from $n / $nf, timed since the previous step
rec()  { printf '%s\t%s\t%s\t%s\t%s\n' "$1" "$2" "${n:-0}" "${nf:-0}" "$(( $(date +%s) - S0 ))" >>"$TMP/steps.tsv"; S0=$(date +%s); n=0; nf=0; }
ok()   { rec "$1" 0; printf '  ok    %-10s %s\n' "$1" "$2"; }
fail() { [ "${nf:-0}" -gt 0 ] || nf=1; VERDICT=fail; rec "$1" 1; printf '  FAIL  %-10s %s\n' "$1" "$2"; echo "FAIL ($MODE) at $1 — $(( $(date +%s) - T0 ))s; logs: $TMP"; exit 1; }
# need <step> <what> <count>: a 0 (or non-numeric) count means nothing was checked — never read it as 0 problems
need() { case "$3" in ''|*[!0-9]*) fail "$1" "EMPTY: $2 — nothing was checked" ;; esac; [ "$3" -gt 0 ] || fail "$1" "EMPTY: $2 — nothing was checked"; }

# 1. py_compile — one interpreter for all files (one process per file cost ~6s); temp cache keeps repo __pycache__ untouched
# ⚠Root files, scripts/ and ext-hooks/ ship too: syntax that 3.9 lacks there escaped this gate when only named files were listed.
pyf=(); for f in *.py chouette/*.py mcp/*.py hooks/*.py scripts/*.py ext-hooks/*.py plugin/hooks/*.py plugins/*/scripts/*.py; do [ -f "$f" ] && pyf+=("$f"); done
n=${#pyf[@]}; need py_compile py_compile "$n"
PYTHONPYCACHEPREFIX="$TMP/pyc" "$PY" - "${pyf[@]}" >"$TMP/py.log" 2>&1 <<'EOF' || fail py_compile "$(tail -1 "$TMP/py.log")"
import sys, py_compile
bad = 0
for f in sys.argv[1:]:
    try:
        py_compile.compile(f, doraise=True)
    except py_compile.PyCompileError as e:
        bad += 1; print("%s:%s %s" % (f, getattr(e.exc_value, "lineno", "?"), e.msg.strip().splitlines()[-1]))
sys.exit(1 if bad else 0)
EOF
ok py_compile "$n files"

# 2. JS syntax — one node process; vm.Script compiles without running (same parse as a browser classic script)
jsf=(); for f in web/*.js web/js/*.js; do [ -f "$f" ] && jsf+=("$f"); done
n=${#jsf[@]}; need node "node files" "$n"
node -e '
const fs = require("fs"), vm = require("vm"); let bad = 0;
for (const f of process.argv.slice(1)) {
  try { new vm.Script(fs.readFileSync(f, "utf8"), { filename: f }); }
  catch (e) { bad++; const at = (e.stack || "").split("\n")[0]; console.log(at + " " + e.name + ": " + e.message); }
}
process.exit(bad ? 1 : 0);' "${jsf[@]}" >"$TMP/js.log" 2>&1 || fail node "$(tail -1 "$TMP/js.log")"
ok node "$n files"

# 3. bash -n
n=0; for f in *.sh scripts/*.sh .githooks/*; do
  [ -f "$f" ] || continue; case "$f" in *.sh|.githooks/*) ;; *) continue ;; esac; n=$((n+1))
  bash -n "$f" 2>>"$TMP/sh.log" || fail bash-n "$f ($(tail -1 "$TMP/sh.log"))"
done; need bash-n "bash -n files" "$n"; ok bash-n "$n files"

# 3b. pipeline JSON vs the fixed runner (schema + stage titles == runner meta.phases)
node scripts/pipeline_check.mjs >"$TMP/pipe.log" 2>&1 || { grep '^FAIL' "$TMP/pipe.log" | head -15; fail pipeline "$(tail -1 "$TMP/pipe.log")"; }
need pipeline pipelines "$(tail -1 "$TMP/pipe.log" | grep -oE '[0-9]+ pipeline' | grep -oE '^[0-9]+')"
ok pipeline "$(tail -1 "$TMP/pipe.log" | sed 's/^pipeline_check: //')"

# 3c. plugin VERSION bumped when plugin/ changed since the last release tag (Claude Code caches a plugin per version,
# so an unbumped plugin keeps the old hooks after `plugin update`).
# ⚠CI runs --version-check only on a tag push, so a missing bump surfaced only at release time; the pre-commit hook runs --fast.
# A clone with no v* tag at all (fresh fork) has nothing to compare with; every other unknown (shallow clone) fails.
if git describe --tags --abbrev=0 --match 'v[0-9]*' HEAD >/dev/null 2>&1; then
  $PY scripts/build_plugin.py --version-check >"$TMP/ver.log" 2>&1 || { head -5 "$TMP/ver.log"; fail version "$(tail -1 "$TMP/ver.log")"; }
  ok version "$(tail -1 "$TMP/ver.log")"
else
  ok version "skipped (no release tag v* in this clone)"
fi

# 3c. i18n: every T()/U() literal has its dictionary entry (a missing ko entry falls back to English silently).
#   ⚠--stage follows the English-source migration (A bridge · B web literals · D bridge removed); raise it when a stage lands.
node scripts/i18n_check.mjs --stage=D >"$TMP/i18n.log" 2>&1 || { grep '^FAIL' "$TMP/i18n.log" | head -15; fail i18n "$(tail -1 "$TMP/i18n.log")"; }
need i18n "T() literals" "$(tail -1 "$TMP/i18n.log" | grep -oE '[0-9]+ T literals' | grep -oE '^[0-9]+')"
need i18n "ko keys" "$(tail -1 "$TMP/i18n.log" | grep -oE '[0-9]+ ko keys' | grep -oE '^[0-9]+')"
ok i18n "$(tail -1 "$TMP/i18n.log" | sed 's/^i18n_check: //')"

# 4. PAGE assembly smoke
PYTHONPYCACHEPREFIX="$TMP/pyc" "$PY" - >"$TMP/page.log" 2>&1 <<'EOF' || fail page "$(tail -1 "$TMP/page.log")"
import sys; sys.path.insert(0, "tests"); sys.path.insert(0, ".")
from tests._load import load
cs = load()
p = cs.PAGE
assert isinstance(p, str) and len(p) > 10000, "PAGE too small"
assert "@@INCLUDE" not in p, "unresolved @@INCLUDE"
assert "__PAGE_BUILD__" not in p, "unreplaced __PAGE_BUILD__"
print("%d chars" % len(p))
EOF
ok page "$(tail -1 "$TMP/page.log")"

# 5. leak scan over shipped files
PYTHONPYCACHEPREFIX="$TMP/pyc" "$PY" scripts/leakscan.py >"$TMP/leak.log" 2>&1
rc=$?
if [ $rc -ne 0 ]; then grep -v '^leakscan:' "$TMP/leak.log" | head -30; fail leakscan "$(tail -1 "$TMP/leak.log")"; fi
need leakscan "shipped files" "$(tail -1 "$TMP/leak.log" | grep -oE '[0-9]+ shipped files' | grep -oE '^[0-9]+')"
ok leakscan "$(tail -1 "$TMP/leak.log" | sed 's/^leakscan: //')"

# 5b. structure rules (tests/test_arch.py, ~5s) in every mode — a module-ownership break must not wait for --full
PYTHONPYCACHEPREFIX="$TMP/pyc" TZ=UTC LC_ALL=C.UTF-8 "$PY" -m unittest tests.test_arch >"$TMP/arch.log" 2>&1
rc=$?
n=$(sed -n 's/^Ran \([0-9][0-9]*\) tests\{0,1\}.*/\1/p' "$TMP/arch.log" | tail -1)
[ $rc -eq 0 ] || fail arch "$(grep -m1 -E '^(FAIL|ERROR): ' "$TMP/arch.log" || tail -1 "$TMP/arch.log") (log $TMP/arch.log)"
need arch "tests/test_arch.py (Ran N)" "$n"
ok arch "$n tests"

# 5c. row key-set tests (~0.3s) in every mode — a key added to one session-row producer (rollout, hook-event, demo)
#   but not the others passed --fast and broke only under --full.
PYTHONPYCACHEPREFIX="$TMP/pyc" TZ=UTC LC_ALL=C.UTF-8 "$PY" -m unittest tests.test_ext_rollout tests.test_demo_data >"$TMP/rows.log" 2>&1
rc=$?
n=$(sed -n 's/^Ran \([0-9][0-9]*\) tests\{0,1\}.*/\1/p' "$TMP/rows.log" | tail -1)
[ $rc -eq 0 ] || fail rows "$(grep -m1 -E '^(FAIL|ERROR): ' "$TMP/rows.log" || tail -1 "$TMP/rows.log") (log $TMP/rows.log)"
need rows "row key-set tests (Ran N)" "$n"
ok rows "$n tests"

# 5d. repo-rule tests (~4s) in every mode — open() without encoding=, a server line without its ko entry or a non-English
#   warning passed --fast and sent a finished run back from the verify stage (★2026-12: 3 of its 8 loop-backs).
PYTHONPYCACHEPREFIX="$TMP/pyc" TZ=UTC LC_ALL=C.UTF-8 "$PY" -m unittest tests.test_open_encoding tests.test_i18n_srv1 tests.test_warn_en >"$TMP/rules.log" 2>&1
rc=$?
n=$(sed -n 's/^Ran \([0-9][0-9]*\) tests\{0,1\}.*/\1/p' "$TMP/rules.log" | tail -1)
[ $rc -eq 0 ] || fail rules "$(grep -m1 -E '^(FAIL|ERROR): ' "$TMP/rules.log" || tail -1 "$TMP/rules.log") (log $TMP/rules.log)"
need rules "repo-rule tests (Ran N)" "$n"
ok rules "$n tests"

# 5e. --fast only: tests that name a changed file (--full runs all) — `tests` failed --full most often (★2026-12: 4 of 11).
if [ $MODE = fast ]; then
  { git diff --name-only HEAD; git ls-files --others --exclude-standard; } 2>/dev/null | sort -u >"$TMP/changed.txt"
  # Clean tree: check the commits since the nearest of origin/HEAD and origin/dev (neither there = nothing to compare).
  # ⚠Not @{upstream} (empty after a push to the fork), and not on a dirty tree: the pre-commit hook would rerun every unpushed commit's tests.
  if [ ! -s "$TMP/changed.txt" ]; then
    base=""; bn=""
    for r in HEAD dev; do
      b=$(git merge-base HEAD "refs/remotes/origin/$r" 2>/dev/null) && c=$(git rev-list --count "$b..HEAD" 2>/dev/null) || continue
      if [ -z "$bn" ] || [ "$c" -lt "$bn" ]; then base=$b; bn=$c; fi
    done
    [ -z "$base" ] || git diff --name-only "$base" HEAD >"$TMP/changed.txt" 2>/dev/null
  fi
  # ⚠plugin/ stays out: byte copies of hooks/ and mcp/
  grep -E '^((chouette|hooks|ext-hooks|scripts|mcp|plugins|web)/.*|[^/]+)\.(py|js|mjs)$' "$TMP/changed.txt" | sed 's#.*/##; s/\.[a-z]*$//' >"$TMP/stems.txt"
  rel=(); while IFS= read -r f; do [ -f "$f" ] && rel+=("$f"); done < <(
    { grep -E '^tests/test_[^/]*\.py$' "$TMP/changed.txt"
      sed -n -e 's#^docs/verdicts/.*#tests/test_verdict_guide.py#p' -e 's#^features/.*#tests/test_features.py#p' \
        -e 's#^tests/fixtures/adapters/.*#tests/test_adapter_contract.py#p' "$TMP/changed.txt"
      # A document names no test: run the ones that read documents (~1s), so a docs change needs no full run before a commit.
      grep -q '\.md$' "$TMP/changed.txt" && printf 'tests/test_%s.py\n' no_hangul_docs docs_paste extending_docs no_old_name review_templates git_rule7_doc
      [ -s "$TMP/stems.txt" ] && grep -lwFf "$TMP/stems.txt" tests/test_*.py; } | sort -u)
  if [ ${#rel[@]} -eq 0 ]; then
    ok related "skipped (no test names a changed file)"
  else
    # 4 jobs: several implementers may run this gate at once
    PYTHONPYCACHEPREFIX="$TMP/pyc" TZ=UTC LC_ALL=C.UTF-8 PYTHONIOENCODING=utf-8 TESTS_JOBS="${TESTS_JOBS:-4}" "$PY" tests/run_parallel.py --only "${rel[@]}" >"$TMP/related.log" 2>&1
    rc=$?
    n=$(sed -n 's/^Ran \([0-9][0-9]*\) tests\{0,1\}.*/\1/p' "$TMP/related.log" | tail -1)
    [ $rc -eq 0 ] || { grep -E '^(FAIL|ERROR): ' "$TMP/related.log" | sort -u | head -30; fail related "log $TMP/related.log"; }
    need related "related tests (Ran N)" "$n"
    ok related "$n tests in ${#rel[@]} files"
  fi
fi

# 6a. screen check before the unit tests — the most frequent --full failure, so it surfaces in seconds, not after ~200s
if [ $MODE = full ] && [ -f scripts/screen_check.mjs ]; then
  node scripts/screen_check.mjs >"$TMP/screen.log" 2>&1
  rc=$?
  n=$(grep -cE '^(PASS|FAIL) [0-9]+-' "$TMP/screen.log"); nf=$(grep -cE '^FAIL [0-9]+-' "$TMP/screen.log")
  [ $rc -eq 0 ] || { tail -15 "$TMP/screen.log"; fail screen "exit $rc (log $TMP/screen.log)"; }
  need screen "screen PASS/FAIL lines" "$n"
  ok screen "$(tail -1 "$TMP/screen.log")"
fi

# 6b. performance budgets on an own --demo server (scripts/perf_budget.py; RSS · warm/cold /api/state · agents spawns)
if [ $MODE = full ] && [ -f scripts/perf_budget.py ]; then
  PYTHONPYCACHEPREFIX="$TMP/pyc" "$PY" scripts/perf_budget.py >"$TMP/perf.log" 2>&1
  rc=$?
  n=$(tail -1 "$TMP/perf.log" | grep -oE '^perf_budget: [0-9]+ budgets' | grep -oE '[0-9]+')
  nf=$(tail -1 "$TMP/perf.log" | grep -oE '[0-9]+ over' | grep -oE '^[0-9]+')
  [ $rc -eq 0 ] || fail perf "$(tail -1 "$TMP/perf.log")"
  need perf "perf budgets measured" "$n"
  ok perf "$(tail -1 "$TMP/perf.log" | sed 's/^perf_budget: //')"
fi

# 6. unit tests
if [ $MODE = full ]; then
  PYTHONPYCACHEPREFIX="$TMP/pyc" bash tests/run.sh >"$TMP/tests.log" 2>&1
  rc=$?
  sum=$(grep -E '^(Ran [0-9]+ tests|OK|FAILED)' "$TMP/tests.log" | tail -2 | tr '\n' ' ')   # parallel run: last two = combined
  n=$(sed -n 's/^Ran \([0-9][0-9]*\) tests\{0,1\}.*/\1/p' "$TMP/tests.log" | tail -1)
  nf=$(( $(sed -n 's/^FAILED (.*failures=\([0-9][0-9]*\).*/\1/p' "$TMP/tests.log" | tail -1) + $(sed -n 's/^FAILED (.*errors=\([0-9][0-9]*\).*/\1/p' "$TMP/tests.log" | tail -1) + 0 ))
  if [ $rc -ne 0 ]; then
    grep -E '^(FAIL|ERROR): ' "$TMP/tests.log" | sort -u | head -30
    fail tests "$sum(log $TMP/tests.log)"
  fi
  need tests "unit tests (Ran N)" "$n"
  ok tests "$sum"
fi

# 6c. unit tests again on the newest python 3.12+ on PATH (skipped when none is installed)
# ⚠/usr/bin/python3 3.9.6 swallows errors newer builds raise (os.path.realpath on a NUL path dropped every external
#   row on 3.12+/Windows): CI was red on every OS for two days while the 3.9-only gate stayed green.
if [ $MODE = full ]; then
  PYN=""; for c in python3.15 python3.14 python3.13 python3.12; do command -v "$c" >/dev/null 2>&1 && { PYN=$(command -v "$c"); break; }; done
  if [ -z "$PYN" ]; then
    rec tests-new 0; printf '  skip  %-10s %s\n' tests-new "no python 3.12+ on PATH"
  else
    PYTHONPYCACHEPREFIX="$TMP/pyc-new" PYTHON="$PYN" bash tests/run.sh >"$TMP/tests-new.log" 2>&1
    rc=$?
    sum=$(grep -E '^(Ran [0-9]+ tests|OK|FAILED)' "$TMP/tests-new.log" | tail -2 | tr '\n' ' ')
    n=$(sed -n 's/^Ran \([0-9][0-9]*\) tests\{0,1\}.*/\1/p' "$TMP/tests-new.log" | tail -1)
    nf=$(( $(sed -n 's/^FAILED (.*failures=\([0-9][0-9]*\).*/\1/p' "$TMP/tests-new.log" | tail -1) + $(sed -n 's/^FAILED (.*errors=\([0-9][0-9]*\).*/\1/p' "$TMP/tests-new.log" | tail -1) + 0 ))
    if [ $rc -ne 0 ]; then
      grep -E '^(FAIL|ERROR): ' "$TMP/tests-new.log" | sort -u | head -30
      fail tests-new "$(basename "$PYN"): $sum(log $TMP/tests-new.log)"
    fi
    need tests-new "unit tests on $(basename "$PYN") (Ran N)" "$n"
    ok tests-new "$(basename "$PYN"): $sum"
  fi
fi

VERDICT=pass
echo "PASS ($MODE) — $(( $(date +%s) - T0 ))s"
