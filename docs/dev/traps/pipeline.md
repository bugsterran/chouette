# Traps — Pipelines: runs, stage hooks, gates and evaluation

Conventions (entry shape, `★` `⚠` `⇒`, `§N`, `:NNNN`): [TRAPS.md](../TRAPS.md). Newest first within an area; new traps go at the top of their area.

## Runs, stage hooks and evaluation

- **A gate run with a log file left no result for its stage** (`hooks/evf_gate.py` · `evf_shell.gate_runs` · `evf_code.gate` · `ev_hook.near`, `_gates`).
  - Cause: only a call that was nothing but the gate text made a row (★30 days in other projects: 14 of 35 finished gated stages printed the code right after the gate instead).
  - ⇒ `gk` names the gate. A gate counts word for word and with its own code only; in doubt nothing is written.
  - ⚠`Loose` is a str: without the type check `pytest 'a*'` equals `pytest a*`. ⚠In a subfolder the same words test one package, so the run's folder must be the repo root. ⚠The event's cwd may be the folder after the call: with any `cd` in the line only an absolute target counts.
  - ⚠`A && B` as a gate is not passed by `A`: it counts only as the whole call.
  - ⚠A shell can end the line before the gate starts (`${X:?}`, `set -u`, `echo *.x` without a match in zsh, a syntax error, `status=1` or another read-only name, `export 1a=3`, `break` outside of a loop), and bash goes on with the next line: then code 1, or an earlier `exit 0` line, is not the gate's (`_may_abort`, `_plain`, `_bad_set`). ⚠Not any assignment: `LOG=x; <gate>` with code 1 is a real fail.
  - ⚠A gate behind `make a &&` may never have started, and the summary is that of `make a` (`_reached`). ⚠One broken pipeline file must not hide the gates of the others (`gates`).
  - ★2027-01-02 checked against real zsh and bash runs of generated lines: 160,608 shapes, 0 wrong, no older row changed (42,888 of them with read-only names, bad names or `break`: 928 wrong results without `_bad_set`).
  - ⚠Limits: with `noclobber` set in the user's shell profile a refused `> log` reads as a fail; a red gate whose log path holds an unread `$X` is not recorded while its green is.
  - Tests `test_ev_gate.py`, `test_evf_shell.py` `test_find_unchanged_by_gate_mode`, `test_evf_code.py` `test_gate_code`.
- **A test run that printed its own exit code stayed unknown** (`hooks/evf_code.py` `verdict` · `evf_shell.find` `spots` · `ev_hook._printed`).
  - Cause: `npm test > log; echo "exit $?"` shows no summary, and the code of the call is echo's (★6 days: 237 of 709 runs unknown, 63 with a printed code, 14 of them red).
  - ⇒ The code counts only when the `echo`/`printf` is the next command, its text holds that one marker, and the printed line stands alone in the output exactly once. Red beats a green summary; `0` beside a failure marker changes nothing.
  - ⚠Never read it after `&&`, `||`, an assignment or another command, and never beside a `$(…)`: that replaces `$?`, and a test that prints `exit 0` itself would be a false pass. Look-alike lines count with any code.
  - ⚠False passes found in review: after `a | b && npm test` a skipped test leaves the earlier pipe's `${PIPESTATUS[0]}`, so never read it behind `&&`/`||`; zsh keeps only the last code of `time a | b` in `pipestatus`; `printf "%d"` prints 0 for the spelling the other shell does not know, so read `%d` only with `$?`.
  - ⚠A red code that may be another command's (`timeout`, grep's 1, `tee` on a missing folder, 141, 126/127) is no fail, but takes a green summary back to `unknown`. `src` stays `sum`: the reader turns any other word into `unknown`.
  - ⚠Hooks are live while you save them: `evf_shell`, `evf_code`, `ev_hook` in this order, each by temp file + rename.
  - ⚠Limits: a script that hides its code (`jest; vitest run`) reads as a pass; a killed run (130, 143) as a fail; `R=$?; echo $R` and a line that is only `${PIPESTATUS[0]}` are not read (the other shell prints it empty).
  - Tests `test_evf_code.py`, `test_evf_shell.py` `test_spots`, `test_ev_hook.py` `test_printed_exit_code_row`, `test_uncertain_red_code_is_no_pass`.
- **The pipeline editor wrote other positions than its preview, and lost the keyboard place** (48 `plSave`, 48d `plPaintKeep`).
  - Cause: «Confirm» built the body a second time, after a window resize had re-wrapped the cards; each panel edit repaints with innerHTML, which drops focus to `<body>`.
  - ⇒ `PLS.diff.body` is what «Confirm» sends. Panel edits repaint through `plPaintKeep`.
  - ⚠Tab out of a text field fires `change` while `document.activeElement` is `<body>`: change the model at once, paint one tick later, or the control Tab goes to is already gone. ⚠Never use it for a poll repaint (`paintPipe` keeps focus there). Tests `tests/test_pipeline_edit_keep_js.py`.
- **A click on «Save» right after typing was lost** (48d `plPaintKeep`, `plHeldGo`, `PLPRESS` · 48 `paintPipe`).
  - Cause: the press blurs the field, `change` repaints and the pressed button is gone before the release. «Save» was also still disabled, as typing does not repaint.
  - ⇒ The model changes at once; the repaint is held (`PLHELD`) until the release and its click. Poll repaints wait for the release too. Typing turns «Save» on in place.
  - ⚠Keep every release path (`pointercancel`, window `blur`, `keydown`, `pointermove` with no button): an open `<select>` list may send no `pointerup`. ⚠A held repaint also waits while a panel `<select>` has focus, or its list closes. Tests `PressKeepsItsClick`.
- **Renaming a stage whose skill is not installed was refused; the preview glued the last line** (`pipeline.save`, `_old_titles`, `_diff`).
  - Cause: the «unchanged skill» check looked the stage up by its new title; `unified_diff` adds no line end when the file has no final newline.
  - ⇒ `_old_titles` takes the old title from the row's `was` (list save) or the stage order (dict save); `_diff` adds the «No newline at end of file» marker, in the preview only.
  - ⚠Ignore `was` while the old stage is still listed, else a new stage inherits an uninstalled skill. ⚠Split on "\n", not `splitlines`: JSON text may hold a raw U+2028. Tests `test_rename_*_uninstalled_skill`, `test_preview_marks_missing_final_newline`.
  - ⚠A title in goto, then or requireGates may be the old name (`RENAMED`): `plgFrom` maps it to the real title on load; never compare the raw file value.
- **«Fixed again» counted a fix in another part of the same file** (`chouette/pl_outcome_lines.py` · `pl_outcome._fixed`).
  - Cause: the rule compared file names, and large files are in most commits. ★2026-12-29, this repo, chouette-change: 28 of 30 runs by file, 16 of 30 by line.
  - ⇒ A fix counts when `git blame <F> ^<C>^@` gives commit C fewer lines than at `F^`. Answers are kept per (C, F, file) in `eval/<key>/fixlines.json`.
  - ⚠Failed blame is unknown, never 0 lines: only `ls-tree` with rc 0 and no output means the file is gone (`rev-parse F:f` gives rc 1 for both). Gone at `F^` and at F too = git does not find the printed name again (trailing space, U+2028, NFD): unknown. `^<C>^@`, not `<C>^..`: a root commit has no parent.
  - ⚠Blame prints author, subject and file name: only the commit id and line count leave the parser. A cut `outcome()` has `fxcut` instead of fx, is never «healthy» and is not memoized; the budget is read between pairs only, or one slow blame repeats forever.
  - Tests `tests/test_pl_outcome_lines.py`, `tests/test_pl_outcome.py` `test_r2_budget_spent` · `test_r2_unknown_run_left_out`.
- **A hook that imports a sibling can print an error at every subagent start** (`hooks/subagent_brief.py`).
  - Cause: a missing or broken `pipelines_brief.py` raises at import, and a closed stdout is flushed again at exit (a message on stderr, exit code 120).
  - ⇒ The import stands inside the `try`, `SystemExit` is caught too, and the `except` points stdout at `os.devnull` (`os.dup2`).
  - ⚠Do not move the import to the top of the file. Tests `test_odd_input_and_broken_sibling`, `test_closed_stdout_is_silent`.
- **A red run whose filter shows only a passing summary read as a pass** (`hooks/evf_shell.py` `find` `red_cut` · `ev_hook.handle` `hidden`).
  - Cause: `set -o pipefail; vitest run --coverage | grep Tests` below the coverage limit prints a green summary, and grep drops the reason. The exit code was the run's own and not 0, but only a command that stands alone was checked for that.
  - ⇒ The exit code beats the summary: when it is not 0 (a failed call or `returnCodeInterpretation`) and can come from a run with cut output (`red_cut`), a pass becomes `unknown`.
  - ⇒ `red_cut` = such a run, its pipe under pipefail, in the last list of the line, before an `exit`, under `set -e` or in the background. ⚠Not `own_ok`: that is False for `pytest a | tail; pytest b | tail`, whose last run gives the code.
  - ⚠Keep the cut output in that check: `npm test && git commit` with a failed commit has its whole output and stays a pass.
  - ⚠Cost: a green run that ends with 141 (`| head`), or whose later `&&` command fails, is `unknown` too when its output was cut.
  - ⚠A pass taken back this way still writes its row, also behind `a &&`: its summary proves that the run started, and without the row the older pass stays the newest.
  - ⚠`source`, `.` and `eval` before the run make errexit unknown, on purpose: the file may hold `set -e`. Cost: a green run is `unknown` when a later command fails.
  - ⚠`tee` and `cat` count as cut, on purpose: they hide nothing, but `evf_sum` does not know every reason (a bundle size limit). Same cost.
  - ⚠Limit, still a pass: a code handed on without `exit` (`pytest a | tail; test $? = 0`), and `exit ${PIPESTATUS[0]}` without pipefail.
  - Tests `test_red_cut`, `test_red_that_can_be_a_cut_runs_own_is_no_pass`, `test_pipefail_red_filtered_never_passes`, `test_red_after_another_command_leaves_a_row`, `test_red_under_errexit_that_is_not_known_is_no_pass`, `test_red_with_a_reason_the_reader_does_not_know_is_no_pass`, `test_failed_command_after_a_green_test_keeps_its_pass`.
- **A review finding under a heading without a colon was not checked** (`hooks/plf_form.py` `FORM_HEAD`).
  - Cause: the heading needed `BLOCKING:`, so the bullets under `## BLOCKING` or `### Blocking (2)` belonged to no section and an incomplete finding let the stage go on.
  - ⇒ Without a colon, or in mixed case, a heading counts when it is alone on its line; a count or a note in brackets may follow (★12-28: 2 more headings in 257 past reports, 1 count changed).
  - ⇒ A heading that says zero (`Blocking (0)`, `BLOCKING - 0`) is an empty section like `BLOCKING: 0`. A bare one right after a line with only `VERDICT` is the verdict, not a heading.
  - ⚠Text after the word makes it prose («BLOCKING issues were not found», «Blocking: none of these ...»): never widen it to that. Keep one repeat per run of `*` and spaces, two in a row backtrack. Tests `test_a_heading_without_a_colon`, `test_a_heading_that_says_zero_is_an_empty_section`, `test_a_verdict_on_two_lines_is_not_a_heading`.
- **A script with two tools behind a tail read as a pass** (`hooks/ev_hook.py` `_step`, `_hides`, `output_of`).
  - Cause: `npm test` names no tool, so one summary was enough. For `jest; vitest run` or `npm test --workspaces` with a red first part, `| tail -10` leaves only the green last summary, and that pass closed an earlier red.
  - ⇒ A pass read from a summary is `unknown` when a run without a known tool went through something that can hide lines (`tail`, `head`, `grep`, a file). `tee` and `cat` hide nothing and stay a pass; a red stays a red; `npx jest | tail` and `pytest | tail` stay a pass.
  - ⇒ `pnpm -r exec vitest run` and `--workspaces` run the tool once per package, so `evf_cmd._exec` gives them no name: the tool is named only when the command surely runs it once. ⚠For pnpm that is an allow-list (`_PNPM_ONCE`), never a list of bad spellings: `-w --filter a` runs twice, because `-w` adds the root. `| grep` shows the gap, `| tail` ends in pnpm's own error line. ⚠Only options before the tool count: `-r` behind it is vitest's own.
  - ⇒ The same holds, also without a pipe, when only the end of the output was read: a saved file over 64 KB, or 600 lines or more. `part` in `_step` is that one signal, shared with `zero` and `runner`.
  - ⚠Cost: about 4% of the summary passes become unknown, a green `npm test | tail -5` among them (★12-28, 30 days: 42 of 1,045; 0 more by output read in part). A `tee` run is unknown too when a command with a `$NAME` word on the same line is cut.
  - ⇒ `set pipefail`, `set -e pipefail` and `set -- pipefail` only set `$1`: `evf_shell._builtin` reads an option name only after `-o`/`+o`.
  - ⚠Limit: `set -o pipefail; npm test | tail` is a `check` row with rc 0 and stays green when the script hides its own exit code (`jest; vitest run`); so does `setopt pipefail` run in bash. Tests `test_pipefail_counts_only_when_the_shell_turns_it_on`, `test_pipefail_makes_the_exit_code_the_runs_own`, `test_script_behind_a_tail_is_never_a_pass`, `test_script_whose_output_was_read_in_part_is_never_a_pass`, `test_tool_run_once_per_package_is_read_as_a_script`.
- **A test tool that never ran left a red only that tool could clear** (`hooks/evf_sum.py` `idle` · `ev_hook._idle` · `evf_shell.find` `part`).
  - Cause: `pytest` exit 127 or «No module named pytest» was a fail named pytest, so a later unittest pass did not close it; exit 5 of `pytest -k typo` was a fail while its piped form was unknown.
  - ⇒ Such a call writes a `run` row with `res: unknown`, as the piped form does. It needs a tool named by the command, the exit code and the line that belong together (`_I_LINES`), the whole output and no fail marker.
  - ⚠Never decide on the exit code alone: `os._exit(5)` in a test gives pytest's exit 5 with no summary. Playwright's «No tests found» also follows a load error, so it stays a fail.
  - ⚠A pipeline gate string keeps its red: as a `run` row it would leave the gate's last green standing. `npm test` stays a fail too, a script can run more than one tool.
  - ⇒ go and cargo print one line per package, so after `head`, `grep` or a file (`part`) they give no pass. `tail`, `tee` and `cat` keep go's last line `FAIL`; for two runs in one group `tail` does not.
  - ⚠mocha: only «N failing» is read; its green run stays «count not known». Tests `test_ev_hook.py` `test_run_that_never_tested_is_not_a_fail`, `test_real_failure_stays_a_fail`.
- **A jest pass closed a pytest red** (`hooks/evf_cmd.py` `RUNNERS` · `ev_hook._step` · `harness_evidence.other_runner` · `findings_runs.fold`, `_merge` · `sess_verdict._last` · `harness_trail._pairs` · `harness_flow._gate`).
  - Cause: rows did not name the test tool, so a larger pass of any tool closed a red (★30 days, 118 repos: 12 of 292 closing passes were another tool's).
  - ⇒ The test step carries `runner` (★known for 98.2% of 3,387 runs). Two different known runners never pair. If either side has none they pair as before (★0 known reds closed that way), so a full `check.sh` pass, which has none, still closes a red.
  - ⚠A tool that was replaced (jest by vitest) leaves its red open: a big enough pass without a runner, «Ignore» or 30 days end it.
  - ⚠Hooks are live while you save them: replace `evf_cmd`, `evf_sum`, `evf_shell`, `evf_code`, `ev_hook` in this order, each by temp file + rename. Any other order breaks an import or a key, and rows are lost without an error.
  - ⚠`_merge` matches twins on `cell[:5]`: a server not yet restarted archives new rows without the word, and matching all six items would store each run twice. A cell has 5 items when the word is not known, else 6.
  - ⚠`EV_RUNNERS` is a copy of `evf_cmd.RUNNERS`, pinned by `tests/test_ev_run_rows.py`; a word outside the list is dropped by the reader.
- **A go or nextest red closed on a pass that was too small, or never** (`hooks/evf_sum.py` `_go`, `_cargo`, `_nextest` · `evf_cmd.picks_go` · `evf_shell.find` `pick` · `ev_hook._step`).
  - Cause: the sizes of two runs did not compare. `go test -v` counted tests, without `-v` packages; the nextest summary was not read, only the `test result` line it prints for each failed test.
  - ⇒ go counts packages, each once, from the whole text (`-v` fills 600 lines). nextest `4/10 tests run` counts 10; beside its summary a `test result` line counts only when it is not indented and holds more than one test: nextest runs each test in its own process, so what it prints of one always holds one. One red doctest is still a failure when cargo's `error: (doc)test failed, to rerun` is there.
  - ⇒ No size (`n` null or 0, result kept): `go test -run` or `-skip`; a go red with lines missing (`tail`, `grep`, a file, an error text over 9,900 characters); a go run read from the middle. ⚠Exit code 0 with such a red must keep `res: "fail"`, or it reads «passed, count not known».
  - ⚠Known limit: cargo stops at the first failing binary, so its red can be recorded too small: a pass of at least that size closes it, and below half the usual size it is not listed. ⚠Do not «fix» it by dropping the size: an ordinary cargo red → full pass then reads as an unproven gate in `sess_verdict`, and reds stay open after the same command passed (`-p core` after a `--workspace` pass, or one test removed).
  - ⚠Limits: a full `go test -v` pass whose output is cut (over 64 KB) has no size, so the red stays open until a run without `-v` · `go test -json` is not read · a red without a size and without an earlier counted pass closes on any pass · nextest runs no doctests, so its pass can be smaller than one of `cargo test`.
  - ⚠Known limit, a false close: with exactly one doctest in the repo, its `0 passed; 1 failed` line looks like a test that nextest printed. nextest and that doctest both red → a pass of nextest alone closes it, and a full pass of both does not (replayed 2026-12-28). Two or more doctests are read right.
  - ⚠Known limit: when the whole output is indented (`npm test | sed 's/^/  /'`), a red `cargo test --doc` beside a green nextest summary is not seen; with exit code 0 it reads as passed.
  - Tests `test_evf_sum.py` `test_go_*`, `test_nextest*` · `test_ev_hook.py` `test_ordinary_red_then_full_pass`, `test_go_red_closes_at_the_same_packages`, `test_nextest_*`, `test_script_with_nextest_and_red_doctests`, `test_exit_code_0_with_a_red_go_or_cargo_is_no_pass`.
- **A dead run beside a green go or cargo run read as passed** (`hooks/evf_sum.py` `_Sum.runs`, `_go`, `_cargo` · `ev_hook._step` `own`).
  - Cause: «every run owes a summary» counted go package lines and cargo test binaries, so two packages of one go run stood in for a pytest that died before its summary (★2026-12-29).
  - ⇒ `runs` counts what the lines prove: go = the most distinct lines of one package, all cargo lines = 1. The stored size stays in packages. With an exit code that is the runs' own (`rc == 0`), `found` is enough.
  - ⚠Never pass `own` for the 0 of `a | tail; b | tail`: it is the last `tail`'s. ⚠Two green go or cargo runs behind a `tail` now read unknown.
  - nextest with no tests: `0 tests run: 0 passed` is `zero`; exit 4 with `error: no tests to run` is unknown, not red. ⚠Format not checked against a real nextest.
  - Tests `test_evf_sum.py` `test_lines_of_one_run_do_not_prove_two` · `test_ev_hook.py` `test_dead_run_beside_a_green_go_or_cargo`, `test_two_green_go_runs_with_their_own_exit_code_close_a_red`.
- **A cut Gradle test run was always unknown, and a red one could read green** (`hooks/evf_sum.py` `_builds` · `evf_shell.find` `gradle` · `ev_hook._step` · `sess_verdict._result` · `findings_runs._cell` · 47b `hnRunRow`, `hnRes`).
  - Cause: Gradle prints no count of passed tests; and `ignoreFailures` gives exit code 0 with failed tests, whose counts the hook dropped, so the row read «passed, count not known».
  - ⇒ The result comes from `BUILD SUCCESSFUL|FAILED in <time>` with null counts. A pass needs one distinct line per Gradle command of the call: `assemble; test | tail -1` shows only the first one's line.
  - ⇒ Exit code 0 with failed tests keeps `rc` and the counts, or `res: "fail"` when Gradle printed none (stderr dropped); session card, Findings and «Gate runs» call it unknown, 48f names it after «gate PASS». The commit gate and `harness_trail` still read `rc`.
  - ⚠Only `_GRADLE_SURE` names may turn a build line into a result: `checkstyleTest`, `javaPreCompileDebugUnitTest` look like tests and run none. A reject list missed one each time. Lost to unknown: `allTests`, `jsTest`, native Kotlin and managed-device tasks, `testDebug`, `apiTest`.
  - ⚠On Android `:test` only groups others and is UP-TO-DATE when each has NO-SOURCE: beside such a task UP-TO-DATE proves nothing.
  - ⚠Still a false pass: `tail` hides NO-SOURCE, a skip property or an ignoreFailures notice · a `checkstyleTest` with its own exit code 0 · the run's own line is hidden and one full line comes from an old log, `$(...)` or a script.
  - ⚠Limits: such a pass never closes a finding of known size (30 days or «Ignore» do) · a compile error reads «Tests failed» · `-q` and Gradle before 4 stay unknown · old rows are not read again.
  - ⚠`_GRADLE_TEST` and `_GRADLE_SURE` have copies in `evf_sum`, pinned by `test_evf_sum.py`. Narrowing the kind `test` would drop own-exit-code rows, reds included.
- **A run that tested nothing read as a green pass** (`hooks/evf_sum.py` `zero` · `hooks/ev_hook.py` `_step` · `findings_runs._cell` · 47b `hnRes` · 48f `plEvLine`).
  - Cause: the writer puts `n 0` for «count not known», so all skipped, «No tests found» and Gradle's `BUILD SUCCESSFUL` left the same step, and it could close a red.
  - ⇒ The step of such a run carries `zero: true` (written only when true): no PASS badge in «Gate runs», «no tests ran» on the stage card, and in the findings archive the letter `u`.
  - ⚠`n 0` without `zero` stays «passed, count not known», as do all rows older than this change. `rc` stays 0: a gate must not block a repo that has no tests.
  - ⚠When in doubt no mark: `zero` needs one no-tests summary per run, nothing that passed in any wording (`10 passing`), for Gradle a NO-SOURCE or SKIPPED label on every test task shown, and the whole output (a saved large output is read from its end only).
  - ⚠mocha's `0 passing` is not read and stays «passed, count not known». Tests `test_evf_sum.py` `test_zero*`, `test_ev_hook.py` `test_zero_*`.
- **Almost no test run left evidence, and one busy repo erased the others' rows** (`hooks/ev_hook.py`, `hooks/evf_shell.py` · `evf_cmd.py` · `evf_sum.py` · `evf_store.py`).
  - Cause: agents run `npm test | tail -5` or `a; npm test; b`, so the call's exit code is not the run's (★2026-12-25, 14 days, other repos: 2 of 1,969 recognised runs owned it). The writer kept the newest 200 rows of all repos together.
  - ⇒ Such a run is a kind `run` row: `res` from the printed summary, ⚠never an `rc` key (an old reader takes a missing rc under `check` for a FAIL). `evf_store.trim` cuts only the repo just written.
  - ⚠A pass read from a summary is never gate evidence. When in doubt the row says `unknown`, and `own_ok`/`own_fail` of `evf_shell.find` stay False.
  - ⚠False greens found in review: two runs and one summary (`pytest a | tail -5; pytest b | tail -5`, the first died in conftest), `timeout 60 go test ./... | tail` cut off after a green package, a node:test coverage threshold (`Error:` after the counters). ⇒ `find()` returns `runs` (one summary owed each; a loop = None) and `limited`; new markers go into `evf_sum._BAD`.
  - ⚠A plain command equal to a pipeline `gate` keeps its `rc` whatever evf_shell says: without it a red `timeout 600 npm test` was a `run` row while its green stayed a `check`, so the evidence leaned green.
  - ⚠`repo` can hold command text (`npm --prefix '<words>' test`): the row is written only if that folder exists, asked after the call because the command may create it.
  - ⚠Claude Code turns exit 1 of a last `grep`/`diff` into a success with `returnCodeInterpretation`: in `npm test && grep x y` that 1 can be the test's, so such a call has no rc of its own.
  - ⚠Large output: `stdout` is the first 30,000 bytes only (★805 of 805 cut outputs: 29,952 or more), so the summary at the end is missing. The end is read from `persistedOutputPath`, only under the transcript's folder; without it a pass is `unknown`.
  - ⚠A checkout or plugin older than this change still cuts the shared file to 200 rows for all repos, until it is updated.
  - ⚠Caps and `group()` live in `evf_store.py`; `chouette/harness_evidence.py` holds a copy for `floor`. Change both (`tests/test_ev_run_rows.py`, `tests/test_evf_store.py`).
- **Harness report numbers came from the wrong source** (`harness_trail.report` · `harness_cost` · `harness_flow._disk_runs` · `harness_person`).
  - Cause: a gate runs before the commit, so nearly every PASS is «uncommitted» and read «unchecked»; «Gate time» summed whole stages with a `gate` (★2026-12-22: 14 h, the recorded steps add up to 3.9 h); 40 runs files were read across all projects; «Bug-fix runs» counted the whole ledger next to 5 days of «caught».
  - ⇒ `harness_plat._landing` hands `report()` the commit each such PASS landed in (`pl_outcome._resolve`); gate time = `steps[].secs` of the check rows; runs files are cut by age, then 200; `person(since=report since)`. ★Same day, live: held 11 of 18, was 0.
  - ⚠The ledger row is written after the PASS: the report cache key holds the runs (`land_key`), or «unchecked» freezes until the next commit. `harness_trail` must not import `pl_outcome` (cycle).
  - ⚠`harness_evidence` reads a missing `secs` as 0: a one-step row at 0 is unknown, never 0 s. The hook stamps `r` on the last deny of a burst only (`harness_cost._resumed`).
  - ⚠`evidence.jsonl` keeps the last 200 rows of a busy repo (★5.4 days), less than the 7-day window: from `EV_KEEP` rows of that repo on, `scan()` returns its oldest row's time as `floor` and the figure shows «≥».
- **A loop-back from a gated stage was always counted as a caught gate failure** (`hooks/plf_order.py` `pre`, `_gate_catch`).
  - Cause: `gc` was raised by the declared loop-back alone (★12-22: a full gate passed, a review finding sent the run back, and the hook said «gate failed»).
  - ⇒ The stage's newest gate row of this pass decides, for a loop-back and for a declared `|fail` (`plf_ledger._gate_results`): rc != 0 = a catch, rc 0 = none.
  - ⚠No row = unknown: not counted, and the hook says the result is not known. Ledger rows written before this keep their `gc`; they cannot be told apart.
- **A run's `end` proves no pass** (`web/js/48j-pipeline-now.js`, `chouette/pl_outcome.py` `_unlink` · `_resolve`).
  - Cause: the server stamps `end` on idle, resting and stopped runs too, and older hooks closed a replaced run at the next run's `t0`, so its last stage held idle time (★one stage read 41327 s).
  - ⇒ A finished state comes from 48n `visitVerdict` (unknown definition = «Ended»); `_unlink` sets those last-stage seconds to None and keeps `end`.
  - ⚠A PASS commit 60-900 s after the end counts only when `_owner` returns that very run. A loop-back rate needs a review or verify stage with `onFail`, else it is unknown, never 0%.
- **A rollback right after a PASS was missed once 50 more commits landed** (`chouette/harness_trail.py` `_git_state`).
  - Cause: `git log -n 50 <pass>..HEAD` lists the newest 50, so the commits next to the PASS fell off first, and no match read as «held». ★2026-12-22 this repo: 27 of 78 PASS heads had more than 50 later commits.
  - ⇒ `TR_LOG_MAX` 2000 (★8 ms for 51 rows, 9 ms for all 1140 commits); one extra row is asked for, and a cut list without a match returns «no git answer», which `states()` · `landed()` · `report()` show as unchecked.
  - ⚠Never read «not found» in a capped list as «did not happen». Test: `tests/test_harness_trail.py` `test_long_history_after_pass`.
- **Result layer facts nobody checked read as good news** (`pl_outcome._result` · `pl_outcome_counts._verdict` · `pl_eval.graded_summary` · 48n `visitVdLab`).
  - Cause: `harness_trail.states()` skips git for a PASS recorded with uncommitted changes, and `_result` still counted it (★2026-12-22 audit: all 22 counted commits); «healthy» was the fallback with 0 checked passes; `m` counted stages without a gate; an ended run was labelled «gate passed» with no gate on it.
  - ⇒ Such a PASS counts only after `harness_trail.landed()` answered for its landing commit, else `uc.git`; `healthy` needs a checked pass and loop-back runs in both windows, else `pl_unknown`; `m` = stages with a gate; the visit label is «finished».
  - ⚠A commit that left history (`gone`: amend, rebase) is «not in history», never «broke». Evidence `dirty: null` = git gave no answer: unchecked, and its red breaks no earlier PASS; only a missing key reads clean (`harness_evidence.dirty_of`, one rule for every reader).
  - ⚠A session closed after the last stage writes no ledger row (★release 4 rows, 12 runs in 30 days): `ledger()` adds those from `plmark/`; `findings._rows` and `pl_judge._rows` do not, they need fields only a real row has.
  - ⚠Ledger file order is not `end` order (a replaced run is written late): `ledger()` sorts. A renamed pipeline is mapped on read by `eval/<key>/alias.json`; `pl_judge._rows` reads the file itself and calls `aliases()` too. `findings._rows` maps too; finding ids hash the pipeline name, so ⚠marks stored under an old name are read through `findings._old_keys` / `_renamed` and moved to the new key on the next write — without that the «ignored» marks (★7) are orphaned. `tests/test_pl_outcome.py` `test_a4_*` · `test_a8_*` · `test_b17_*` · `test_b18_*`.
- **A half-landed multi-file hook edit turns the guards off in every running session** (`hooks/pl_flow.py` · `hooks/plf_*.py` · `hooks/pl_mark.py`).
  - Cause: sessions run `hooks/` straight from this folder, and the entry is fail-open: with a sibling missing or broken it prints nothing and exits 0. ★2026-12-22, mixed versions run by hand: old `pl_mark.py` + split `pl_flow.py` let an untagged Agent through (`known_pipelines` had moved, so its nudge raised); new `pl_mark.py` + old `pl_flow.py` still denied it.
  - ⇒ Build the edit in a clone and run the full gate there, then land it file by file (`cp` to a temp name, `mv -f`): new `plf_*.py`, then `pl_mark.py`, then `pl_flow.py`. Roll back in reverse: `pl_flow.py`, then `pl_mark.py`; unused siblings can stay.
  - ⚠The order is for a name moving out of the entry: before any other multi-file edit, run the mixed pairs once and pick the order that keeps the deny. In the new `pl_mark.py` + old `pl_flow.py` moment a denied Bash tag still lights «main».
  - ⚠A `git checkout`, `pull` or `stash` here across the split writes files in name order (`pl_flow.py` before `plf_*`), so guards are off meanwhile. `tests/test_pl_flow.py` `test_missing_sibling_fails_open` pins fail-open, `tests/test_arch.py` `test_plf_modules` the module names.
- **A stage agent's actual model can only be read from its transcript tail** (`pl_runs._ag_model` · `_meta_ags` · row `mo`).
  - Cause: the Agent call records only the requested model; the model that ran is `message.model` on the subagent's assistant lines. ★2026-12-15, 300 subagent files: the last such line sat ≤ 28,238 B from the end (median 11,166), every file had one, no agent used two models.
  - ⇒ Read the newest `PLR_MODEL_TAIL` 64 KB, take the last assistant `message.model` (skip `<synthetic>`), keep it for good once found; a miss re-reads only when (mtime, size) changes. Expected = row `mo` (`[pl-model:` override) else the stage `model`.
  - ⚠Missing = unknown, never a mismatch. A SendMessage continuation copy drops `m` (it ran under its own stage's expectation). `past` has no `mo` (the hook does not archive `models`), so past runs show no mark. Display only — never deny or loop back on it. `tests/test_pl_runs_model.py`.

- **A 60-day «fixed again» baseline read from evidence rows was always empty** (`pl_outcome._fx` · `_log` · `counts`).
  - Cause: the writer trims `evidence.jsonl` to 200 rows past 400 (per repo since `hooks/evf_store.py`, all repos together before); ★2026-12-13 oldest row 9.95 days, 281 rows, while the ledger held 97 earlier `chouette-change` runs. A 500-commit log cap also cut the earlier window (989 commits in 60 days).
  - ⇒ `fx` counts ledger runs owning a code commit (runs whose 7 days elapsed); prev is unknown when the ledger's oldest row ends after now − 60 d; `OC_LOG_MAX` 1500; `counts()` clamps k ≤ n — k > n made the pooled share > 1 and `math.sqrt` raised ValueError.
  - ⚠Never build a 60-day rate on `evidence.jsonl`. `log == []` is git answering «nothing landed», not a git miss; only `None` is. The «7» is also spelled in web `PLE_OC` and the ko dictionary. `tests/test_pl_outcome.py` `test_r1_r2_fx_windows_from_ledger` · `test_spawn_count_both_windows`.
- **A run's 5th rest dropped its oldest gap** (hooks/plf_stage.py `GP_MAX` · `pl_runs.PLR_GP_MAX` · `pl_outcome.OC_GP_MAX`).
  - Cause: `gp` kept the newest 4, so the 5th rest of one run lost the oldest gap and run time counted those 6 h+ as work again.
  - ⇒ All three caps are 16; each gap is > `IDLE_S`, so an overflow needs > 4 idle days in one run.
  - ⚠Keep the three caps equal: a smaller reader cap drops gaps the hook kept. Never merge two gaps on overflow — the work between them would hide its commits from `harness_flow`. `tests/test_pl_flow.py` `test_R1_five_rests_keep_every_gap`.
- **A run continued after resting counted the rest as run time and the rest's work as its own** (`pl_runs` · `harness_flow` · `pl_outcome`).
  - Cause: the hook keeps an idle run open on its next stage, so `end - t0` and the window `[t0-5, end+60]` spanned the idle hours and took the same session's gate rows and commits from then.
  - ⇒ The hook records each rest in run/ledger `gp: [[from, to], ...]` (≤ 16); `run_cost` last `sec` subtracts the gaps clipped to `[t0, end]`, `harness_flow._flow`/`_heads` drop rows and commits with `a+60 < ts < b-5`, and `_edit` diffs around each rest (`_segs`; `b` not placeable in time = unknown, never the uncut a..b).
  - ⇒ `pl_model` reads files up to `PLR_REST_S` (7 d, = `HF_KEEP_S`; bounds how long an abandoned file is read) and lists an un-ended, unstopped run idle past `PLR_KEEP_S` with `rest: true` (never when cur = hook `fin`/`tail`: a finished last stage has no next stage); past entries and every other `_load_doc` caller keep 6 h. Files past 6 h parse once per (mtime, size).
  - ⚠t0 is never rewritten (rid = t0): the screen finds the same run when it resumes. Subtract `gp` instead of moving t0.
  - ⚠The view-side `PLR_OPEN_S` close still sets a resting row's `end` (= its last activity); `rest` comes only from the raw run having no `end`/`stop`. `tests/test_pl_runs.py` `test_R3_resting_listed_and_marked` · `test_R4_resumed_same_rid`, `test_harness_flow.py` `test_R2_gap_rows_not_attributed`, `test_pl_outcome.py` `test_R1_last_sec_excludes_gap`.
- **An idle run was dropped mid-flow and its next stage denied as a jump** (hooks/plf_store.py `_is_open` · hooks/plf_stage.py `_run_of`).
  - Cause: `t1` moves only on an allowed Pre, so an overnight gap or one stage agent running past `IDLE_S` (6 h) archived the run, opened an empty one and denied the next stage with «You skipped <every earlier stage>».
  - ⇒ An un-ended idle run stays open when the incoming title legally continues it (the exact rule is the next entry) and is not the first stage; `_run_of`, `_boundary`, `_declare` and the `_keep_proj` project lookup share that rule.
  - ⚠Never let the first stage or a jump continue an idle run: the first stage is a new request, a jump still gets a fresh run and the deny. `tests/test_pl_flow.py` `test_idle_run_continues_on_next_stage`.
- **A stale run absorbed a new request starting at a middle stage** (hooks/plf_store.py `_is_open`).
  - Cause: `_jumped` returns [] for any title at or before `cur`, so an idle run continued on a backward non-first title and the skipped earlier stages were no longer denied.
  - ⇒ An idle run stays open only for a forward step with `_jumped` empty, cur's onFail `goto` or the pending `ret`, or `cur` itself while `inflight[cur]` > 0.
  - ⚠Never use «`_jumped` is empty» alone as «continues the run» for titles at or before `cur`. `test_idle_run_backward_middle_stage_opens_new_run`, `test_idle_run_loop_back_continues`.

- **A dirty-tree FAIL marked every earlier PASS «broke»** (chouette/harness_trail.py `_evidence_state`).
  - Cause: any later same-mode FAIL on an overlapping step broke a PASS, including a FAIL run on uncommitted work of the next change. ★2026-11-16: all 54 `full` PASSes of 30 days read «broke» from one dirty `screen` FAIL (head a68160f4, before its baseline update), so `pl_outcome` gave `pl_broke` for chouette-change, chouette-bugfix and quick-fix.
  - ⇒ A FAIL row with `dirty` True is skipped: it neither breaks a PASS nor turns «refixed» back into «broke»; a clean FAIL keeps the old rule.
  - ⚠Never count a dirty FAIL against an earlier PASS — it tests code that PASS never saw. `tests/test_harness_trail.py` `test_dirty_fail_does_not_break_clean_pass`.

- **Stage `effort` is enforced only on direct runs** (hooks/pl_flow.py · `.claude/workflows/*.js`).
  - An effort mismatch is denied and logged under deny code `model` (no new code), so harness_flow and report counts keep their meaning.
  - ⚠The Workflow runner does not pass effort (`agent()` opts do not document it); only a pipeline run directly with the Agent tool gets the stage effort.
  - ⚠Never add a separate deny code for effort without updating every deny-code count in the same change.

- **Pipeline verdict sentences are keyed twice** (chouette/pl_outcome_counts.py `OC_VERDICT` · web `PLE_VD`).
  - Cause: the weekly report writes the English sentence from `OC_VERDICT`; the panel shows its own copy keyed by the same id.
  - ⇒ Change an id or sentence in both places in one change; guides live in `docs/verdicts/<id>.md` (+ `.ko.md`), `healthy` has none.
  - ⚠`pl_too_few` writes `OC_VERDICT_MIN_RUNS` as the literal «5» in `OC_VERDICT`, `PLE_VD` and `I18N.ko`; change the constant and all three sentences together.
  - ⚠Missing earlier runs (`prev.n` 0) is unknown, never a 0% baseline for the loop-back rise. `tests/test_pl_outcome_verdict.py`.

- **A pi run never closed: `[pl-end:...]` sat on a later line of a multi-line bash command** (hooks/plf_base.py · pl_mark.py `mark_match`).
  - Cause: `MARK` matches only at the command start, so `cd …\n…\necho "[pl-end:security-checks/<last>]"` left `end` 0, no ledger row, no report.
  - ⇒ `mark_match` also takes a later line that is `echo`/`printf` of a marker (heredoc bodies skipped; first marker wins); the pi request text (84j · 84l) asks for each marker as its own single-line command.
  - ⇒ One-line commands too (`cd X; echo "[pl:..]"`): each line is split on top-level `;` `&&` `||` (`_segs`, quotes respected) and every segment after line 1's first gets the same `echo`/`printf` rule; piped args (`a | grep "[pl:"`) never count.
  - ⇒ The quote state carries across lines: a segment that starts inside a quote opened on an earlier line (a multi-line `git commit -m "…"` body) is text. A heredoc starts only at an unquoted `<<` outside `$((..))` — `echo "a <<EOF"` used to hide every later marker.
  - ⚠Never accept a bare, `#` or mid-text marker on later lines (`grep "[pl:"`, doc text); keep the block identical in both hooks. `tests/test_pl_multiline_mark.py`.
- **A run whose last stage was skipped never closed on its tagged commit** (hooks/plf_order.py `_commit_close`): a commit tagged at a stage with a next stage is treated as mid-run (release: tag, then deploy), and a `[pl-skip:]`-declared stage still counted as that next stage.
  - ⇒ Stages in `skipok` are passed over when looking for the next stage; an untagged main commit already closed. `test_tagged_commit_closes_when_rest_is_skipped`.
  - ⚠A `[pl:-]` commit never closes a run by design — commit run work with the run's tag or untagged.

- **Evaluation «Ask AI» left no trace after a page reload** (48i `plEvalFixSend` · `plEvalFixRec`, `pl_reqs`).
  - Cause: the sent line lived only in `PLEVAL_S.sent`.
  - ⇒ The DM carries `plreq` pipeline `eval-fix` + `name`; `pl_reqs` records it (PLAIN: sent/gone, no run, no stop marker) and the panel shows it with the ACK receipt when `S.sent` is empty, also after the suggestions are gone.
  - ⚠One project holds several pipelines: match the row by `name`, never take the newest `eval-fix` of the repo (`archReqLast`). The view cap counts per (pipeline, name).

- ⚠**`codex exec` hangs on an open non-TTY stdin** (★2026-10-21, codex-cli 0.163.0). From a Claude Bash call it waited 10+ min with no output and no rollout file; with `< /dev/null` it finished in about a minute. ⇒ The «Cross-review (Codex)» template task (`chouette/pipeline_new.py` `_CROSS_TASK`) runs it with `< /dev/null` and ends with `[pl-end:<name>/<stage>]` (a last `main` stage otherwise leaves the run open). ⚠Never drop `< /dev/null` from the command. Test: `test_create_cross_review_keeps_main_r1`.

- **`_touched` lowercases the whole tool-input blob on Windows** (hooks/plf_store.py `_pkey`).
  - Cause: inputs mix `\` and `/` (`~/x` expands onto a `C:\` home) and Windows paths ignore case, so `C:\u\agent` never matched `c:/u/agent/docs`.
  - ⇒ Both the blob and each owner path go through `_pkey` (`\`→`/`, lower) on Windows only; POSIX is unchanged.
  - ⚠The result is a membership test only. Never return or show the `_pkey` form; the owner path is returned in its original spelling.

- ★**A subagent's `git commit` must not close the pipeline run** (2026-10-08). Hook events from inside a subagent carry the parent's `session_id` plus `agent_id`; `_commit_close` (hooks/pl_flow.py) took a stage agent committing its own slice as the end of the change and set `end`, so the timeline showed «Stopped · Implement» while that agent was still running.
  - ⇒ `_commit_close` returns when `agent_id` is present; only the main agent's commit closes a run. Test: `test_subagent_commit_keeps_run_open`.
- ⚠**A subagent's commit stamps its own stage, not `cur`** (2026-10-09). A slice agent of Implement that commits after the run moved to Verify put `cm` on Verify. ⇒ `_cm_stage`: stage whose `ag` lists the `agent_id` (SendMessage `to`, or a background launch's `agentId` — structured key first, regex fallback), else the single stage whose pipeline `agent` == `agent_type` (running one preferred), else `cur`. ⚠`agent_type` on subagent hook events is not seen in repo fixtures — `.get()` only, falls back to `cur`. ⚠The receipt is matched JSON-dumped: a letter before `agentId` blocks the match (`subagentId`) unless it is an escape (`\nagentId` reads `nagentId`). Tests: `test_subagent_commit_*`, `test_bg_*`.
- ⚠**Red check on Windows: node_modules is a junction, never recurse into it** (2026-10-13). Without admin/Developer Mode `os.symlink` fails, so `pl_eval._link_dir` falls back to `mklink /J`; cleanup must not delete through it into the real repo's node_modules. `shutil.rmtree` stops at junctions since Python 3.8 — keep `_rmtree` on rmtree, never a hand-rolled walk. Neither link works ⇒ the red check reports skip («node_modules not linked»), not a crash.
- ⚠**Evidence `head` is a short sha, `_head()` is full** (2026-10-13). `check.sh` records `git rev-parse --short`, the eval code reads the full sha. ⇒ `pl_eval.agreement` matches commits by prefix. ⚠`flaky()` still compares exactly and only works because every evidence row is short — switch it to the same prefix match before any producer records a full sha.
- ⚠**Pipeline «Arrange» left the chain near the top** (2026-10-13). It called `plWrapBest(E, cv, true)` without `ctr`, so `plFit` kept its top anchor (`ch/6`) and never ran `plCentre`. ⇒ «Arrange» passes `ctr` like «Fit to view» (48d-pipeline-cv-input.js); the zoom is still kept (`keepZ`). ⚠`plCentre` centres an axis only when the graph fits on it — a taller chain still starts at the top.
- ⚠**Run attached to the wrong project when both repos have the same pipeline name** (2026-10-14). `hooks/plf_store.py` `_project()` ranked by stage/agent fit and used cwd only as a tie-break, so a cd'd repo beat the cwd repo for a shared pipeline name. ⇒ Order is now cwd or its git root (file existence, not cached `.dirs`) → open run's keep → newest cd target; the shared «session pipeline dirs» block reads multiple cds in one command newest-first. ⚠Never put fit scoring ahead of cwd. Test: `tests/test_pl_session_dirs.py`.

## Stage lighting and run tracking

Moved from «Sessions: state, subagents, external CLIs».

- ⚠**«Working now» put an untagged subagent under the open run** (48j `plNowAgents` listed every live sub). ⇒ `plNowAgentRows`: only a sub whose `[pl:]` tag names the open run goes in the run group (`plnagrn`); never use liveness or a time window as evidence. Test: `test_untagged_sub_not_under_open_run`.
- **A running pipeline row drew another session's abandoned run** (`48b` `plLiveRun`, `hooks/plf_store.py` `_known_owner`/`_touched`).
  - Cause: `plLiveRun` took any project session's `plrun`; a tagged session with no run record (cwd without pipelines, so `pl_flow` recorded nothing) showed a 2 h old run (done, end=0).
  - ⇒ While a session carries a live `[pl:name/]` tag only its own `plrun` counts; with none, the tag alone lights its stage. `pl_flow` finds the home among known projects owning the file, narrowed by paths in the transcript tail.
  - ⚠A pipeline name alone is ambiguous (bugfix.json had 3 owners) — never pick a home by name without the session's touched paths.
- **Run on another project's same-name pipeline drew the others as wait** (2026-10-14; `48-pipeline.js` `plHomes` fit scoring, `48b-pipeline-run.js` `plLiveRun` stand-in).
  - Cause: client fit scoring ignored `plrun.proj`; the tag-only stand-in then drew the other projects' stages as wait.
  - ⇒ `plHomes` returns the recorded `plrun.proj` before scoring; `plLiveRun` drops sessions whose run of that name has another `proj`. Scoring only places runs with no project.
- ★**Pipeline direct-mode lit nothing for untagged subagents** (2026-10-01; a session outside Chouette ran a `bugfix` pipeline untagged).
  - Cause: lighting required `[pl:<name>/<title>]` in the label; sessions outside Chouette's AGENTS.md never tag.
  - ⇒ superseded by stage inference (next entry).
- ★**Inferred stages lit every stage sharing an agent** (2026-10-05; the Verify / Final verify stages both `chouette-verifier`, a stray reviewer lit the Review stage alone).
  - Cause: the untagged fallback mapped an agentType to all its stages, with no run start and no per-agent memory.
  - ⇒ `plAssign` (`web/js/48b-pipeline-run.js`): tag wins; one stage per aid, fixed once seen (SendMessage keeps the aid); new aid = first candidate after the highest seen stage, else latest at/before it; a run starts only on the first stage's type or 2+ types; owner tie → tab pick or nothing; `inf` marks «Estimated». `tests/test_pipeline_run.py`, `test_pipeline_live.py`.
  - ⚠Any `[pl:` text in a label disables inference (other pipeline, `[pl:-]`); `main`/generic types are never inferred.
  - ⇒ superseded by plrun (see «Client-side run stitching drifted from the hook record» below; server `chouette/pl_runs.pl_model`).
- ★**Pipeline stages the MAIN agent runs never lit** (2026-10-01).
  - Cause: lighting read only subagent labels (`SESS[].sub`); the main agent has none.
  - ⇒ hook `~/.claude/hooks/pl-mark.py` writes `DATA_DIR/plmark/<sid>.json` on a `[pl:<name>/<stage>]` Bash description; `agents.plm_of` → row `plm` (≤ `PLM_LIVE_S` 120 s old) → 48b `plSubsOf` adds it as sub `main: [pl:…]`, id `main:<sid>`. `tests/test_plmark.py`.
  - ⚠Only `name`/`title`/`age` reach the page — never the file's `cwd` or anything else. `main` never uses the agent-type fallback.
  - ⚠Shell-marker marks (`"hold": 1`, non-Claude CLIs) get no per-tool refresh — 120 s would drop a running stage; they live `PLM_HOLD_S` (45 min = `plf_base.LOST_S`) and `ext_rows` attaches the same `plm`.
- ★**A pipeline created mid-session was never tagged** (2026-10-06, `db-migration.json` added after session start; Chouette lit nothing). Cause: the tag guidance came only from the SessionStart brief.
  - ⇒ `hooks/pipelines_brief.py` also runs on UserPromptSubmit and re-briefs when names/stage titles change (hashes in `plbrief/<sid>`); `hooks/pl_mark.py` denies the first untagged Agent/Task per session in a pipeline project (`plbrief/<sid>.nudged`). Tests `test_pipelines_brief.py`, `test_pl_mark_hook.py`.
  - ⚠No marker written = no deny, or every dispatch would be blocked. `[pl:-]` counts as tagged; the «Apply» (enforce) toggle off silences both.
- ★**Stage hand-off hook cannot live on SubagentStop** (2026-10-06): SubagentStop carries no description (no `[pl:]` tag) and cannot add context to the main agent.
  - ⇒ `hooks/pl_flow.py` on PostToolUse of `Task|Agent|SendMessage` (tag from description/summary); run state in `plmark/<sid>.runs.json`.
  - ⚠Never write `plmark/<sid>.json` from it — `agents.plm_of` reads that name as the main agent's live mark.
  - ⚠A background dispatch's Post fires at launch and is the only Post it gets: it decrements `inflight[title]` (skipping it leaked the count) but never marks the stage done; stale counts are dropped when the run moves to another stage.
- ★**Pipeline hooks looked only at the session's cwd** (2026-10-06): a session launched in one repo worked in another repo (2 pipelines) and got no brief, nudge or hand-off; its dispatches went untagged or `[pl:-]`.
  - ⇒ `session_dirs` (same block in `pl_mark.py`·`plf_base.py`·`pipelines_brief.py`, test compares): cwd (alone if it has pipelines), else git roots with pipelines the session moved into in the transcript tail (256 KB: Bash `cd` targets · entry `cwd`), cached `plbrief/<sid>.dirs` 60 s. `tests/test_pl_session_dirs.py`.
  - ⚠Paths only read/written or seen in output never count — a session reading another repo's files got its pipelines. The mailbox data dir is never a resolved project (every session touches it). ⚠`pl_flow` is not cwd-first: when several projects own `<name>.json` (live: two repos with a `bugfix` pipeline of different stages — one file skip-denied a stage) it picks by fit (stage title +1, stage agent == `subagent_type` +2, cwd breaks ties) and keeps it in `runs[name].proj`. No `transcript_path` = cwd only.
- ★**A deny-once skip guard let skips through unrecorded** (2026-10-06): the retry passed, so a stage was skipped with no record, and wrong agents/models and untagged SendMessage ran unchecked.
  - ⇒ `plf_order.pre` denies every undeclared jump; Bash `[pl-skip:<name>/<stage>] <reason>` declares one (stage title only stored), `[pl-model:<name>/<stage>=<model>]` overrides the model, `[pl-agent:<name>/<stage>=<agent>]` the subagent_type. Agent/Task must use the stage agent (general-purpose if not installed) and model (omitted = mismatch); unknown stage title denied; untagged SendMessage denied while a run was touched < `LOST_S`. Outcome `runs[name].st` = `{title: {s: run|done|skip|fail, t0, t1, n}}`. `tests/test_pl_flow.py`.
  - ⚠«Apply» (enforce) off silences every deny; other CLIs never deny (jump recorded as skip). Untagged Agent/Task stays with `pl_mark` nudge — no double deny.
- **Skipping a loop-back's return stage re-listed stages that already ran** (`plf_store._jumped`): after a review FAIL (onFail `then` = final verify), skipping the final verify and dispatching the live check was denied «You skipped verify, review».
  - Cause: a skip declaration only adds to `skipok`; `cur` stays at implement, and the check measured from `cur`.
  - ⇒ When `ret` is in `skipok` and after `cur`, the check starts at `ret`. `tests/test_pl_flow.py` `test_skipped_return_stage_*`.
  - ⚠A loop-back to stage `g` (`pre` backward move, `end` FAIL) drops `skipok` entries at index ≥ `g` (`_reopen`): a round-1 skip must be declared again. `st[t]["s"]` skip marks stay. A return-stage skip declared after the loop-back still counts.
- **`plf_stage._mark` rebuilds `st[t]` from scratch**: a stage key with no carry line there vanishes on the next outcome change (`ag`·`m`·`p0`/`k`·`ps`·`cm` each have one).
  - ⇒ a new per-stage key gets a carry line in `_mark` plus a test that `_mark` done/back/fail/skip-after-run keeps it. `ps` = closed earlier passes `[{a, b, s}]` (≤ `PS_MAX` 6, appended in `pre`'s new-pass branch); `pl_runs._passes` drops the whole list on one bad entry so pass numbers never shift.
- **Commit times `cm` must survive `_mark`**: `_commit_close` stamps `st[cur].cm` (≤ `CM_MAX` 4, newest last) on every non-dry-run `git commit` Pre, then the stage's own Post marks it done — without the carry the stamp vanished at once.
  - ⇒ carry line in `_mark`; subagent commits (`agent_id`) only stamp, main stamps and closes. `pl_runs` keeps numbers only; `plPass` shows a commit only inside `[p.a-5, cap)`. ⚠No git spawn in the hook. Test: `edge-subagent-commit` cp 4 (`cm` kept after done).
- **A closed run swallowed stages that ran, so the next stage was denied «You skipped …»** (2 denies in one session, 2026-10-14).
  - Cause 1: `_commit_close` closed every open run of the commit's repo; arch-map's file lives in Chouette but drives another repo, so an unrelated `[pl:-]` commit here ended it mid-run. Cause 2: the closed-run Bash branch in `_flow` (no new run, only `t1` moves) also caught a run closed on an earlier stage, so main's next-run Bash mark for its own first stage was dropped.
  - ⇒ `[pl:-]` commits close nothing, `[pl:<name>/…]` closes only `<name>`; the closed-run branch needs the last stage (`_plain_next < 0`). Tests: `test_outside_commit_keeps_run_open`, `test_main_stage_bash_after_closed_run_counts`.
- **A tagged commit at a middle stage closed the run, so the next stage was denied as a jump** (release v0.8.1, 2026-10-26: the tag stage committed, the deploy stage then ran under `[pl:-]`).
  - ⇒ `_commit_close`: main's `[pl:<name>/<stage>]` commit at a stage with a plain next stage only stamps `cm`; untagged or last-stage commits still close. Tests: `test_tagged_commit_mid_pipeline_keeps_next_stage`, `test_outside_commit_keeps_run_open`.
- **Reload kept stage lights but lost the agents** (run table 0 rows, node click → session popup). ⇒ 48b `plPlrAgents` adds `plr[].ag` aids to PLSEEN every poll. ⚠It never sets `live`/`ep`/`infA` and skips when a stage started >60 s after the record (a newer run would inherit the old agents).
  - ⇒ superseded by plrun (see «Client-side run stitching drifted from the hook record» below; server `chouette/pl_runs.pl_model`).
- **The retry dot keyed on the target's retry flashed every loop into that target** (two onFail edges into one stage both lit, whichever fired). ⇒ 48b `plPlrOverlay` copies `plr[].lb` to `lt[target].from = {source: n}`; 48d `plEdgesSvg` marks `.plel.fired` (solid) and fires the dot only on the edge whose own `n` grew (`E.seenRt`). Badge «↺ 1 from Verify · …» per source. `tests/test_pipeline_run.py` `LoopBack`.
  - ⚠Do not key the dot or the solid style on `lt[target].retry` again.
- **Renamed stage title Final verify → Re-verify (Korean stage titles)** (2026-10-09). Old tags, other projects' files and stored runs still carry the old title.
  - ⇒ One old→new map, copied where titles are compared: `hooks/plf_base.py` `RENAMED` (tags + file stages/onFail), `chouette/pipeline_rules.py` `RENAMED` (one object; `pipeline_schema`, `pl_runs`, `pl_reqs`, `state_v1` import it: validation · run keys, lb, cur, plm, sub tags), runner `.claude/workflows/pipeline.js` `RENAMED` (in-memory, before validate), 48c `plTk` (page lookups). `tests/test_stage_rename.py` keeps the remaining copies (hook, runner, 48c) equal; `tests/test_pipeline_rules.py` pins the chouette side to one object.
  - ⚠A run open across the rename keeps its old keys inside the hook's runs.json (cur, skipok, loops); only display maps them. Files are never rewritten automatically.
  - ⇒ superseded by plrun (see «Client-side run stitching drifted from the hook record» below; server `chouette/pl_runs.pl_model`).
- **Client-side run stitching drifted from the hook record** (inferred «Estimated» stages, faded previous run, per-row hide, PLSEEN/PLPREV rebuilt per tab). ⇒ the server builds one model, row `plrun` (`chouette/pl_runs.pl_model`); 48b `plPrLt` only renders it, the loop-back pulse keys on `from[source]` while the target is `run`.
  - ⚠A stage absent from `plrun` = wait. Never re-add client stitching (seen maps, agent-type inference, record overlays) — fix the server model instead.

## Schema, gates and evaluation

Moved from «Platform, config, launcher, tests and tooling».

- **One malformed pipeline file took down the Pipelines tab and the Harness report** (`pipeline.suggest(std=True)`, `pl_scorecard._gates`, `pl_eval_view.pl_eval`).
  - Cause: `_read_pipe` returns whatever JSON holds, and these three walked `stages` of a file that `validate` had not passed: a list, a number, `null`, a stage that is no object or an `agent` that is a list raised (HTTP 500, no file named).
  - ⇒ Read stages of an unvalidated file through `pipeline.dict_stages(P)`; check a value's type before using it as a key. `_row` names the error.
  - ⚠The runner's validate block throws on a `null` file and on a `null` first stage: `scripts/pipeline_check.mjs` catches both before calling it.
  - Tests `test_malformed_file_is_an_error_row`, `tests/test_pipeline_check_bad_files.py`.
- **A model the Agent tool accepts could not be set on a stage** (`pipeline_rules.MODELS` · runner `MODELS` · 48c `PLG_MODELS` · `demo_tools`).
  - Cause: the stage model list is four literal copies and `fable` was in none, so a file naming it was refused as `stages[i].model`.
  - ⇒ Add a model to all four, plus the error text in `pipeline_schema` and the runner and the prompt in 48e. Test `test_every_model_list_is_the_same`.
  - ⚠The list holds CLI aliases, not model ids: only a value the Agent tool's `model` accepts.

- **Stage agent `Explore` refused the whole pipeline file** (2026-10-07, `pipeline_schema._AGENT`).
  - Cause: the agent rule was `^[a-z0-9-]{1,60}$`; built-in agent types are capitalised (`Explore`, `Plan`).
  - ⇒ Agent: `^[A-Za-z0-9][A-Za-z0-9_-]{0,59}$` in schema · 48c canvas check · preset fallback · `.claude/workflows/pipeline.js`. Skill names stay lowercase (`_SKILL`).
  - ⚠The four copies must change together — one strict copy re-breaks the file on save or on run.
- **Red check of a checks-* gate is not its rc** (`scripts/pl_eval.py redcheck`, `chouette/pl_eval.py`).
  - Cause: `arch_checks.py --verify` exits 0 when findings exist (it only fails EMPTY / schema), so rc≠0 never shows the break was seen.
  - ⇒ checks-* red = the injected item is in the temp clone's checks file; `fast`/`full` red = gate rc≠0. Missing tool or timeout = skip, never pass; any change to the target's HEAD/status = fail «target changed».
  - ⚠Holdout secrecy is by convention only: ids live in `eval/<key>/seeds.json` (0600) and leave it as counts (`holdout {n, caught}`) — never print, store or serve a holdout id.
- **Gate → mode table lives in three places** (`pipeline_schema.GATE_MODES`, `hooks/pl_guard.py GATE_MODES`, runner validate block in `.claude/workflows/pipeline.js`).
  - Cause: the hook must run without importing `chouette/`, and the runner is plain JS; one drifted regex makes the editor, the validator and the hook disagree on which gates are graded and which evidence counts.
  - ⇒ `tests/test_pl_guard.py` pins all three equal. ⚠A new gate mode = edit all three in one change.
- **Eval endpoint returns 400, not 404, for an unknown project** (`chouette/pl_eval_view.py`, demo `_demo_eval`).
  - Cause: the page reads a 404 as «feature off» and hides the view.
  - ⚠Keep 400 for bad input in any new pipeline sub-endpoint.

## Run-end auto score fires before the commit lands (`hooks/pl_flow.py`, `scripts/pl_eval.py score --auto`)

- Cause: a run closed by `git commit` is closed on the commit's PreToolUse — HEAD is still the old commit, and the commit may be denied or cancelled.
- ⇒ The hook passes `--since <Pre time>`; the scorer sleeps, waits while `index.lock` exists, and scores only if HEAD's commit time >= since.
- ⇒ Claim `eval/<key>/<commit>/auto-<name>` holds «run» then «done»; a «run» older than `AUTO_STALE_S` (crashed) is retaken.
- ⚠Never read HEAD in the hook to compare: the scorer may start after a fast commit already landed.

## Current stage stays «run» while the session works on something else (`chouette/pl_runs.py` `_close_stale`)

- Cause: session activity `act == "run"` is session-wide (any tool use), so a cur stage with no tagged agent or marker stayed lit forever.
- ⇒ `pl_model` passes the row's last evidence (run t1, stage t1, finished agent t1); older than `PLR_STALE_S` (600 s) the cur stage is «hold» `why: "idle"`.
- ⚠A live tagged agent or the main marker still skips the check — never drop the `any(a.get("run"))` guard in front of it.

## Orchestrator stage `agent: "main"` (`hooks/pipelines_brief.py`, chouette-change Requirements stage)

- Cause: `pipelines_brief.BUILTIN` lacked `"main"`, so the session brief listed «missing agents: main» for a stage the orchestrator runs itself.
- ⇒ `main` is a built-in agent name there, as in `plf_base.NO_AGENT`.
- ⚠Every chouette-change run does the Requirements stage (Bash `[pl:chouette-change/<Requirements stage title>]`) or declares `[pl-skip:chouette-change/<Requirements stage title>] <reason>` first — `pl_flow` denies an undeclared jump to the Design stage.

## Template copy turned `main` into general-purpose (`chouette/pipeline_new.py` `_from_template`)

- Cause: `_from_template` replaced every agent missing from the project with general-purpose, so the «Cross-review (Codex)» orchestrator stage became a subagent stage.
- ⇒ `main` is kept like `general-purpose` (same as `plf_base.NO_AGENT`). Test: `test_create_cross_review_keeps_main_r1`.
- ⚠Do not drop `main` from the keep list: a subagent would get a `codex exec` task meant for the orchestrator (its guard makes it FAIL `unrelated`).
- ⚠`_from_other` (copy from another project) needs the same keep list — it had its own loop and turned `main` into general-purpose. Test: `test_import_from_other_keeps_main`.

## Runs folded into one slot (`hooks/plf_stage.py` `_boundary`, `_run_of`)

- Cause: a run was replaced only when ended or idle 6 h, so a new change tagged at the first stage folded into the previous run and carried its stage marks and passes.
- ⇒ A tagged Pre (or `[pl-skip:]`) of the first stage while the open run is past it closes that run (cur «run» → done, `end`), and `_run_of` opens a fresh one. The replaced run goes to runs.json `past[name]` (oldest first, `PAST_MAX` 5, only `st lb cur end t0 t1`).
- ⚠Not a boundary: a re-mark at cur, or a declared loop-back to the first stage (cur's `onFail.goto` or pending `ret`) — those stay in one run.
- ⚠Runs already folded on disk are not split retroactively.

## Harness flow: window by run time, not by row count (`harness_flow.py`, `harness_evidence.scan`)

- Cause: the flow got the newest 120 evidence rows, so a run older than those rows showed empty gate/edit nodes as if nothing ran.
- ⇒ `scan()` passes every row of the repo (≤ `EV_SCAN_MAX`); each run takes [t0-5, (end|t1)+60]. Edit/commit fall back to runs.json `h0`/`h1` and `commits()`.
- ⚠`floor` > 0 = the repo's older rows may have been cut: a run starting below it is `why: "window"` (outside the read), never «no record».

## Live tagged agent skipped as «earlier run» (`pl_runs.pl_model`)

- Cause: a stage absent from runs.json (hook wrote nothing after a skip) is lit from the live `sub` row, but an aid present in `byname` was always taken as an earlier run's agent.
- ⇒ skip only when none of its agents' start values (`b`) falls in the run window [t0-5, now+5]. `tests/test_pl_runs.py`.
- ⚠Unexplained: `hooks/pl_flow.py` did not save runs.json after the skip although `_flow` in memory produces the stage; suspect the silent return on `_Lock` failure.
- Diagnostic: each silent exit of `_flow` and each exception `main()` re-raises appends `<iso> <event> <tool> <code>` to `plmark/<sid>.why` (codes `no-project` · `no-stages` · `apply-off` · `lock` · `post-no-run` · `post-ended` · `exc:<Type>`; capped at 32 KB, written only if `plmark/` exists).
- ⚠Metadata only — never tool input; `LOCK_WAIT_S` 2.0 < `LOCK_STALE_S` 5.0, so a waiter gives up before a stale lock can be taken over.

## Background Bash from an earlier run lit a later stage (`pl_runs.pl_model`)

- ★2026-10-28: run at the verify stage (qa, 3 min) while the live-check stage showed «running · 5 h» — a tagged dev-server Bash from the previous run, started 315 min earlier.
- Cause: `bgs` rows stay open until a completion notice (`parse.py` `_running_bg`), which a server Bash never sends; the earlier-run guard looks up meta by aid/tid, which bg rows lack.
- ⇒ skip an aid-less row whose start (now - 60*min) is before `r["t0"] - PLR_AG_SLACK_S`. `tests/test_pl_runs_open.py` (`test_bg_row_from_earlier_run_ignored` + control).
- ⚠Do not apply the start check to rows with an aid: a continued subagent keeps its first start time and would drop out (3 tests in `test_pl_runs.py`).

## Pipelines tab: no side-by-side layout on wide screens (`web/css/43-pipeline.css`, 48d `PL_SPLIT`)

- Cause: above a 1220px container the stage panel and palette moved beside the canvas, so the canvas was narrower at 1440 than at 1100 and a pipeline that fit in one row wrapped.
- ⇒ below 1600px canvas (full width) stacks over palette (left, 220–360px) + stage panel (right, rest of the width, 2 field columns from ~710px, one-line fields ≤420px); one row-resize handle `.plgh`, height in `chouette.plpanh`, double-click = 420.
- ★Demo 4-stage pipeline, headless (2026-10-16): canvas 816 / 1016 / 1356 px at 900 / 1100 / 1440, one row at each (80% / 100% / 100%).
- ⚠Do not put the stage panel beside the canvas; it costs canvas width exactly where there is the most room.
- ⇒ Only the palette may sit beside it, and only at ≥1600px (`@media`, 280px column spanning all rows): the canvas loses 286px (≈1230px at 1600, still above 1100's 1016). ⚠Lowering the breakpoint toward 1440 brings back the narrower-than-1100 canvas.

## Pipelines tab head row: comboboxes under the poll, menu inside `.plw` (48 `plPickHtml`/`paintPipe`, 48e `plNewBtn`, 48h `plBorrowChips`)

- Cause: the head row is rebuilt on poll; a native `<select>` closed under it, and a menu item lost focus. Item handlers return early outside `.plw`, so a menu in a body-level popover would do nothing.
- ⇒ Project and pipeline pickers are both 08b `ppComboHtml` (`data-ppk` `pl` / `plsel`); the list is `#ppop` outside `.plw`, so a repaint keeps it open and `ppPick` refocuses the new button. «+ New ▾» renders inside `.plw`; an outside click removes it without a repaint.
- ⇒ Borrowed pipelines are head-row chips only while `plBorrowLv` reports a live run; the server lists ended runs too.
- ⚠Refocus/kbHold targets are `[data-ppk="plsel"]`; `data-plsel` no longer exists. `.plhead` is taken by the canvas arrowheads: the row is `.pltop`.
- ★Demo headless (2026-10-17): row height 30px, one row at 900 / 1100 / 1440 (ko, en).

## «Working now» list beside the canvas (48j `plNowList`/`plNowWrap`/`plNowPick`, 74b `tlSessNmB`, 81i split `plmd`)

- Cause: a block whose size follows the live session count shifts the canvas on every poll (the earlier top strip did this until pinned to 26px).
- ⇒ `aside.plnl` is always rendered with a fixed width (the saved split, or the collapsed rail); only its contents change with the sessions.
- ⇒ `paintPipe` skips while the split is being dragged, so a poll never rebuilds the handle under the pointer.
- ⇒ Collapsed, it is a rail of status dots, not hidden; a dot click expands and picks that session.
- ⇒ Watch canvas | result pane | «Running N» card take shares of the free height (48k `plWatchFit`, ls `chouette.plwv`, two grips), never their content; the card is always present.
- ⚠The «pipeline file not found» note sat 19px under the fold of the «Running N» card at every height (2027-01-01, ★187px and 255px boxes). Cause: `.plov` had `min-height:100%` and the note follows it in the same box. ⇒ `.plwov` is a flex column, `.plov` is `flex:1 0 auto`. ⚠Never a full-height child in a box that has siblings.
- ⇒ Subagents appear only as the session's live subagent tree (48j `plNowAgents`, max 6 + «+N more»); no per-row Timeline link.
- ⚠Never size the list by its content or render it only when sessions exist.
- ⇒ Child CLI runs (`x.gms`) sit under the card as `plNowGms` rows (no `data-pntid`: click = parent run, no popup); «parallel ×N» and `plNowSt` read one predicate, 40b `gmsLive`/`gmsRun` (deduped by child sid, only `g.run` counts). ⚠Never count `gms` elsewhere or show ×0. Test: `tests/test_pl_now_gms_js.py`.
- Cause: the live «now» line's elapsed («12s» → «15s») was in the Pipelines HTML, so every 2.5 s poll failed `box._plw === h` and rebuilt the list — the hovered `.plnow` title tooltip dropped, and the rail label `#plnltip` kept the hover-start `data-pnls`.
- ⇒ The poll HTML carries the bare line (48ja `nowlHtml`, `nowlTxt(…, bare)`, 48j `plNowRailTxt(x, true)`); 48ja `nowlRefresh` fills elapsed text, title and `data-pnls` in place on every `paintPipe` (before the skip/hold returns and after a rebuild), and 48j `plNowTipSync` re-reads the open rail label by row key (`data-nlk`).
- ⚠Never put a ticking value (age, ageSec, countdown) into the Pipelines HTML or a row's title/aria-label — update it in place. Test: `test_poll_with_only_elapsed_changed_keeps_html`, `test_refresh_updates_line_and_open_rail_tip_in_place`.

## Watch/Edit split (48k `PLMODE`/`plModeSet`/`plWatchOn`, 48h `plRO`)

- Cause: Watch reuses the canvas read-only, so every edit guard has to stop there as it does for a borrowed pipeline.
- ⇒ 48h `plRO()` is true in Watch as well as for a borrowed pipeline. Any new canvas/panel handler that writes must check `plRO()`, never `p.from` — except a handler that switches to Edit itself (48i «Fix it myself» checks `p.from`, then calls `plModeSet`).
- ⇒ Edit renders byte-identical output to the tab before the split; Watch only adds around it.
- ⇒ «Gates n/m» + «Evaluation» come from one helper (48 `plCovEval`) in both modes; Watch shows the panel under its head row.
- ⚠Watch is the landing view: leaving gate evidence / Evaluation to Edit hid them from the default screen. Do not drop them from Watch again.
- ⇒ Leaving Edit with unsaved edits keeps them in memory (`PLS.g`, • mark, «Unsaved changes — Edit to save» in Watch).
- ⚠«Get started» (48l) in Watch is one line (`.plstf`, «Show list» opens it for the session): ★the full list took ~100px and left the canvas 220-246px at 900/1100, row 2 cut 54px under the 70% zoom floor. Do not render it full in Watch again.
- ⚠A reload still loses unsaved edits; Watch never saves. The tour (98b) never switches the mode: in Edit its 'pl-live' step drops.

## Canvas row height follows the graph (48d `plCvNeed`/`plGwFit`, 43 `--plcvh`)

- Cause: the canvas row was a fixed clamp(360px, 62vh, 700px), so at 1440x900 a one-row chain left the stage panel (Custom, the default) below the fold.
- ⇒ `plCvNeed(G, cw, vh)` = graph height at min(1, width-fit) zoom + 8px, clamped to [200, 62vh]; `plGwFit` sets `--plcvh` = need + toolbar strip every pass (cards grow on later paints), floor = row + 6 + 420. The changed canvas height re-fits through `plFitKey`.
- ⚠A dragged split (`chouette.plpanh`) drops `--plcvh` so the canvas row stays flexible; do not pin both rows in px (the leftover height would sit empty).
- ⚠Stage-name input: placeholder is the short «Stage name»; the long hint is its `title` (it clipped as a placeholder).


## «Result layer» sentences are keyed twice (48i `PLE_OC`, `pl_outcome_counts.OC_SENT`)

- Cause: the panel renders the sentences itself from counts; the report renders them in Python. Same English text, two places.
- ⇒ `PLE_OC` values are the `OC_SENT` templates verbatim (each is also an `I18N.ko` key); numbers go in `vars`, never through `T()`. Percentages round half up in JS (`Math.round`).
- ⚠Rewording one side breaks the ko lookup or makes panel and report disagree; change both and `06-i18n-zx-eval.js` together (`tests/test_pl_outcome_js.py` checks the key list).

## Pipelines tab dot lagged the Timeline (48 `plTagNames`)

- Cause: the tab took run names only from live tags (Workflow row, `[pl:]` subagent label, `plm`); subagent labels come through `agents._agent_meta` (TTL 20 s), so a run showed 10–20 s after the Timeline, which reads `plrun`.
- ⇒ `plTagNames` also adds open `plrun` runs (`!r.end && plPrLive(r)`); the project is still picked by `plHomes` (`r.proj` first), so one run lands in one project.
- ⚠Do not add ended runs or bypass `plHomes`: the dot would stay after the run or show in every repo of the session.

## `[pl-none]` state lives in its own file (`hooks/plf_none.py` `_none_decl`/`_none_gate`)

- Cause: the declaration and the once-per-session edit/commit deny need a per-session flag; `<sid>.json` is read by `agents.plm_of` as the main marker and `.runs.json` by `pl_runs`.
- ⇒ `plmark/<sid>.none.json` = `{v, cat, t}` or `{v, nudge}` only; `nudge` is saved before the deny prints (same order as `_nudge`).
- ⚠Never merge it into `<sid>.json` or `.runs.json` · never store the description · a deny printed before a failed save would deny every edit.
- ⚠The gate resolves the project from the edited file (walk up to its git root) or, for a commit, cwd / its git root — never `session_dirs`: a repo merely `cd`'d into earlier lent its pipelines to edits in a repo without any.
- Each declaration also appends `{v, proj, cat, t}` to `plmark/none-log.jsonl` (`_none_log`; project = `_none_proj`, none resolved = no line); `pl_runs.pl_none_counts(days)` reads its tail as `{proj: {cat: n}}`.
  - ⚠The append takes the same `_Lock` as `_none_trim` (read → tmp → replace); without it an append between read and replace lands in the old file and is lost. Lock wait ≤ `LOCK_WAIT_S`, then append anyway (fail-open).
- ⚠Category, time and project path only — never the description. The append is fail-silent (a log error must not block the tool); over 256 KB or with a first line past 90 days it is rewritten to recent lines.
- The 3rd `no-fit` of a project in 7 days (main session, this one counted from the log tail) adds Pre additionalContext offering a draft pipeline (`_none_nudge`); `plmark/none-nudge.json` `{proj: t}` keeps it to once per project per 7 days. ⚠One JSON object per Pre: `main` buffers the flow's stdout while a nudge is pending; `_none_emit` merges into a context-only PreToolUse object, passes a deny or unparseable output through unchanged, and stamps only when the nudge is printed.

## A clone's own repo is a «self-only» project (`pipeline_projects.project_list` · 48 `plLoadProjs`)

- ⚠`allowed_projects()` always adds `CODE_DIR` on a clone, so a fresh clone listed only it and the tab opened its developer pipelines (arch-map) instead of the empty state. ⇒ The list marks it `self_only` unless history, «+ Add project» or a live session's cwd/repos also name it; the default pick skips it and the picker sorts it last.
- ⚠Never drop it from the allow-list, and never flag it when a session runs there — the developer's default would change.
- The picker row says «(built-in)» (48 `plChips` note); with no project and no session `plBody` adds the next step (start a session, or `chouette start --demo`) under «Pick a project».

## First-open canvas fit went stale when cards grew (48d `plGwFit` · `plSizeKey`)

- Cause: the first paint fits 184px cards; the live run (status pill, gate/commit line) lands on a later paint and widens them (★2026-10-22, 1100 demo: 184 -> 252px, drawn width 814 > canvas 799 at 88%). `fitK` holds only canvas size + stage count, so no refit ran.
- ⇒ `E.szK` (measured `wd`/`ht`) also triggers the untouched refit, but only while `E.first`.
- ⚠Never let card size refit after `E.first` is cleared (node click, «Working now» pick): a poll would move a view the person acted on. No fit/centre call from click, select or expand handlers.
- ★Exception, our own wrap (`E.laid`, untouched) with nothing selected (2026-11-13, 1100x900: n1 300px → 1 column; shrink to 184 after a click stayed 1 column, `plgPush` never pulls back) ⇒ re-flows with `plWrapBest`; while `E.sel` is set the stale `E.szK` defers it to the first `plGwFit` after deselect. ⚠Saved positions keep the `E.first`-only rule.

## Marks need words; targets need 24px

- ⚠A bare mark (`↺n`, «Unverified», short hash) carries `title` + `aria-label` in words (`Sent back here {n} times`, `Pass {k} of this stage — …`, `Commit made in this stage: <hash>`); the visible text stays as is. The pass picker reads «pass k ▾» in words: `↺` on the same node already means «sent back», one glyph for two meanings read as a loop count.
- ⚠Clickable marks are at least 24x24px (WCAG 2.5.8), and a state is named by its word, never by colour or mark alone.

## An open run with no closer stayed «running» 6 h (`pl_runs.pl_model` · `hooks/plf_stage.py` `_skip_ends`)

- Cause: `end` is written only by a foreground last-stage Post, `[pl-end:]`, a commit or `_boundary`; main's push-only tail, a background last stage and skipped tails never close, and `PLR_KEEP_S` kept them listed for 6 h. A background stage also stays `run` (its Post is only the launch receipt), so skipping the rest wrote no ledger row and Findings kept a fixed item as recurring.
- ⇒ The viewer shows an `end`-0 run ended at its last evidence after `PLR_OPEN_S` (30 min) with no live agent / bg task / main marker of that run; the hook ends a run when a skip leaves only skipped stages after a finished cur, or after a background cur whose agents and judge passes all have a final report (`_agents_ended`; cur is marked done before the ledger row).
- ⚠Never close on an unknown agent id, transcript or judge side: the ledger row is written once. A trailing thinking/text record with `stop_reason: "tool_use"` is mid-turn, not a report.
- ⚠Never close by age alone: a background arch-map stage agent runs > 30 min. Never write `runs.json` from the viewer.
- ⚠Agent rows are collected only for the newest `PLR_MODEL_AG_RUNS` (3) open runs; older open runs still get a cheap `_PLR_TAG` match against live sub/bgs rows (`row["_live"]`, popped before output) — without it a 4th run with a live tagged bg stage auto-ended at 30 min.

## Following live runs: reload opens the newest working run only when no working run is shown (48j `plNowFollow`)

- Cause: every run is «new» to an empty seen set on the first poll; seeding only left a reload on an idle pipeline while a run was working.
- ⇒ First call: a viewed working run is kept; otherwise the newest working run is picked, then `PLNOW_SEEN` is filled. Edit / diff / past-run views keep updating it, so returning to Watch does not jump.
- ⚠Never jump away from a viewed working run, on reload or later. Working = a stage `o === 'run'` (plPrLive) or a stage `t1` within `PLNOW_GRACE` 120 s; an open run whose stages all wait is not working (it held the selection while another run ran).
- ⚠Never plPaint / plFit from the follow step: the poll paint shows the pick, and the view must not move on its own.

## Watch selection follows the running stage only if it was running at pick time (48k `plWatchFollow`)

- ⇒ `E.wsel {id, arm}` is set when `E.sel` changes: armed only if that stage was `run` then. Armed + the stage left `run` + exactly one other stage `run` → select it (loop-back included).
- ⚠A gap with nothing running keeps it armed (between two stages); 2+ running (fan-out) disarms; 2+ live runs (`PLNOW_SEEN` keys) or a past run (`PLS.runSel`) never move it.
- ⚠`wsel.rk` = viewed run key (48k `plWRunKey`): a new run, or no stage `run`/`wait` left, disarms — never follow into another run. A pick that cannot be judged (no lt, past run, 2+ live runs) is never armed later.
- ⚠`PLNOW_SEEN` belongs to 48j: read only. Selection only — never plPaint / plFit / pan; never in Edit (48d calls it only when `plWatchFor(p)`).

## Agent description line must not size the card (48d `.plnad` · 48k `.plwad`/`.plphd`)

- ⚠The card is `width:max-content` (184..320); a plain nowrap description would push every card with a description to 320 and move edges and «Arrange». `.plnad` is `width:0;min-width:100%` + ellipsis so it takes the width the other lines set. Descriptions are agent-file data: `esc()` in text and `title`, never `T()`.

## Stage agent «now» line is the tool name only (48k `plAgNowLine`)

- Cause: `sub.now` is `_agent_last` — the tool name, plus « · description» for Agent/Task.
- ⇒ The result pane cuts it at the first « · » client-side and shows `name · elapsed`, or `Idle · <ago>` past `PLNOW_QUIET`; no `title` on the line.
- ⚠Never show the suffix or any tool input there (rule 1); the tool name is data: `esc()`, never `T()`.

## Hook cost counts are per firing, not per hook (`otel_hooks._ohx` · `harness_verdict` `slow` / `no_effect`)
- Cause: OTel `num_blocking`, `stdout_chars`, `stderr_chars` and `total_duration_ms` cover every hook that ran in one firing, combined.
- ⇒ `slow` shows the time with «k hooks combined»; `no_effect` needs every counted firing measured with 0 blocks and 0 output.
- ⚠A silent hook that shares its firings with a printing hook is never flagged `no_effect` — do not «fix» this by splitting the output.
- ⚠`_ohx` shares `OHN_CAP` with `_ohn`, so its counts are lower bounds; a firing missing any of the attributes raises only `_ohn` (cost stays «not measured», never clean).
- ⚠Only the two booleans leave `otel._otel_ingest`; never store the `*_chars` sizes.

## Hook run counts: transcripts miss silent hooks, OTel does not (`otel_hooks.hook_fires` · `harness_verdict` `never_ran`)
- Cause: `hook_success` is written only for runs that printed, so a transcript count of 0 cannot prove a hook unused.
- Fix: OTel `hook_execution_complete` fires once per firing with `hook_name` = `Event:<tool or source>`; every hook whose matcher fits that subject ran, so per-hook counts come from matching stored `Event:subject` keys.
- ⚠MCP tools arrive as `mcp_tool` (unless OTEL_LOG_TOOL_DETAILS=1) and SubagentStart/Stop carry no subject: a specific matcher there is ambiguous → keep the transcript count, never claim 0.
- ⚠Counts are global across projects (session id is never stored); a project-scope hook's 0 is still a real 0.
- ★**PreCompact, PostCompact and Notification hooks showed «did not run in 31 days» while running** (2026-12-22: 181 compactions in the transcripts, 0 firings of the three in 32 days of OTel, 0 transcript hook records). Cause: the CLI sends no `hook_execution_complete` for them (SessionEnd neither).
  - ⇒ `hook_fires` returns None for an event type the store never saw → «?», no `never_ran`. Data-driven: if a CLI version starts sending them, counts appear by themselves. `tests/test_otel_hooks.py`.
  - ⚠A 0 is claimed only for an event type that has reported at least once; do not hard-code the event list.
- ⚠A 0 (and `never_ran`) needs ≥ 3 covered days (`HN_FIRE_MIN_D` · `VD_FIRE_MIN_D`) — coverage starts the day the store first saw a firing; before that a silent hook stays «?».

## A guard deny that is not saved shows «Blocked 0» (`hooks/pl_guard.py` `_commit`/`_skip` · `plf_store._deny_save`)
- Cause: pl_guard denied a commit before a required gate (and a `[pl-skip:]` of a required gate) but never wrote it to runs.json, so the Harness guard node read 0.
- Fix: both go through `flow._deny_save` with codes `gate` / `skipgate`; a failed save never lifts the deny.
- ⚠A new deny code goes in three allow-lists: `plf_store.DENY_CODES`, `harness_flow.HF_DENY_CODES`, `pl_outcome.OC_DENY_CODES` (else dropped from result-layer counts), plus an `HN_FD` label.
- ★Caught by the end-to-end replay set `tests/test_harness_e2e.py` (2026-10-26).

## A run that no hook event ends stays «Running» (`plf_order.post` `fin` · `pl_runs.pl_model` · `pl_guard._skip_stops`)
- Cause: a bg last stage returns before its agent finishes, and main's own Bash-marked stage is never denied by a Stop. In both cases `end` stayed 0 until PLR_OPEN_S (30 min), and plReq read «Running»/«Stopping».
- Fix: the bg Post on the last stage stamps `fin`. pl_model ends that run at its agents' latest finish once none of them still runs. A `[pl-skip:]` of a run with an active Stop marker ends it (cur done, `stop`/`end`). Later skips of the remaining stages are a no-op.
- ⚠Without a Stop, skips never end a run whose cur is still `run`: main may declare skips up front and then do the stage.
- ⚠A skip after a stopped end must not open a fresh run. That run has no cur, so it stayed open for 6 h.

## Strict mode can lock its own switch (`plf_strict._strict` · `plf_none._none_gate`)
- Cause: with `_policy.json` `{"enforce": "writes"}` every edit and main commit with no open run is denied, including edits to `_policy.json` and the pipeline files themselves.
- Fix: open a run first (`[pl:quick-fix/<stage>]` or any pipeline), or escape: turn «Apply» off for the project, or edit `_policy.json` by hand outside Claude.
- ⚠Deny every time on purpose: the deny-once nudge let a plain retry edit with no run. Never stamp `.none.json` in strict mode.
- ⚠Subagents check only for an un-ended run (no IDLE_S): a long stage must not be cut off mid-way.
- ⚠`STRICT_GRACE_S` (15 min) after a run of the session ended still passes: a foreground last stage sets `end`, so the ship commit comes after it. Tags alone never pass in strict mode.
- ⚠A `"readonly": true` run (review) is skipped in both loops: without it an open review licensed main's edits. A missing/unreadable file counts as not readonly.
- ⚠Shell writes (`>` `>>` `tee` `sed -i` into the repo) are denied with no run; the check is a heuristic, `python -c`/`cp`/`mv` pass.

## A security-fix request locks a repo with no pipelines (`plf_strict._fix_gate` · `_fix_req`)
- Cause: the request's repo usually has no `.claude/pipelines`, so `_none_gate` returned before any check and edits ran with no run.
- Fix: `_fix_gate` runs first in `_none_gate`; an open `security-fix` request in `plreq.json` (< 24 h, no `stop`/`closed`) denies edits, commits and shell writes in that git root until a `security-fix` run of the session is open (or ended < `STRICT_GRACE_S`).
- ⚠The run matches by name only: the pipeline file lives in the Chouette home and runs with `--repo`, so its `proj` is the home.
- ⚠`[pl-none]`, the nudge stamp and «Apply» off never lift it; only «Stop», `closed`, 24 h, or the recipient's run (t0 >= `at`) with its review stage done do.
- ⚠`closed` is stamped only while a viewer tab polls `/api/state`, so the hook reads the recipient's runs.json itself.
- ⚠Fail open on any read/parse error: this hook runs for every Claude Code session on the machine.

## A gating security-fix request needs its own «Stop» (84l2 `archReqFixStopOk` · `archChkStopSend` · 84l `archChkFixGateHtml`)
- Cause: «Stop» lifts the gate, but the window offered it nowhere: `archReqStopOk` allows only run/stopping, and a sent or gone request (no run) still denies edits for 24 h.
- ⇒ `archReqFixStopOk` = server `gates` + state sent/run/gone; the newest line and each earlier gate line get «Stop» → preview → confirm → the existing stop `plreq`. Once the server record of this tab's send arrives (at ≥ send − 60 s) it replaces the send line, so the newest request gets «Stop» too.
- ⚠Never widen `archReqStopOk` for this: arch-map rows would offer «Stop» on a request with no run.
- ⚠`ARCH_CW.stopped` hides the button after a sent stop until the poll drops `gates`; without it a second click relays a second stop DM. Tests `test_r1_stop_on_every_gating_line` · `test_r2_stop_preview_confirm_posts_once`.
- ⚠Gate lines skip only the id the record line rendered, never «the newest row»: `archReqLast` drops a gone row after 1 h while `gates` holds 24 h (`test_r1_old_gone_newest_still_gets_a_gate_line`).
- ⚠No «Stop» on a request whose session has a newer unstopped security-fix request: the stop marker is per session + pipeline (`hooks/pl_guard.py` `_stop_active` ignores `of`) and would kill the newer request's run. That run's review lifts the older gate (`test_r2_no_stop_under_newer_request_of_same_session`).

## Stage card «gate FAIL» line opens its Harness incident (48f `data-plevf` · 48 `plGoHarness`)
- Cause: the line sits inside a draggable, selectable `.plnd`; a bubbling handler let the click also start a drag or select the stage.
- Fix: pointerdown/click/keydown listeners in capture phase on `.plnd [data-plevf]` call `stopPropagation` (same as 48b `.plpass`), then `plGoHarness("mode|ts")`.
- ⚠Only 48d passes `link`; 74c timeline and 48k mode panel pass none, so their HTML stays byte-identical. Harness off → no link attributes.
- ⚠Leaving «Pipelines» saves `#feed` scrollTop in `PLS.pipeTop`; returning restores it in `requestAnimationFrame` after the repaint (the rebuild resets it to 0).

## Harness report «Found by a person first» joins a cached report (`harness_plat._results` · `harness_person`)
- Cause: `harness_trail.report()` returns the dict it keeps in `_TR_CACHE`; writing `counts.person` into it changes every later cache hit.
- Fix: `_results` (and the demo) build `dict(rep, counts=dict(rep["counts"], person=n), person=p)` — a copy, never an in-place update.
- ⚠Only `"catch": "person"` files count (validate rejects any other value); every ledger row is an ended run.
- ⚠Commit window = [t0, min(end + 900 s, next ledger row t0)]: without the next-run cap a following run's commits land on this card.
- ⚠Git is hash + commit time + `--name-only`; names outside `tests/` are dropped while parsing, so they never reach the page.

## CI evidence from `gh run watch|view` (`hooks/ev_hook.py` `_CI` · `harness_trail.report` checkpoint `ci`)
- Cause: without `--exit-status` gh exits 0 on a red run, so the rc says nothing.
- Fix: only `gh run watch|view ... --exit-status` writes a kind `ci` row (`rc` · repo · head); `-R`/`--repo` is refused because the row's head comes from the cwd repo.
- ⚠`head` is the local HEAD at watch time: watching a run of an older push labels it with the wrong commit.
- ⚠`gh run view --exit-status` on an in-progress run may exit 0 — a «green» that has not finished.
- ⚠`recent()` drops ci rows (stage labels, gate-FAIL line); `trail()`/`states()` ignore them; only `report()` reads them.

## Guard self-check: whose commit, and a build without the replay set (`scripts/harness_selfcheck.py` · `harness_selfcheck`)
- Cause: the table reads one file for every project, and `tests/` may be stripped from a shipped build.
- Fix: `head` is the Chouette checkout the guards ran from; `stale` compares it with that checkout's HEAD, never the picked project. No fixtures → the runner prints «replay set not found», exits 2 and writes nothing.
- ⚠Do not label the table with the Harness project's commit, and do not let the viewer run the replay to refresh it.
- ⚠`stale` compares the HEAD sha only: a dirty worktree is not flagged, and a new commit shows up to 30 s late (`HSC_HEAD_TTL` memo).

## Harness «Gate cost» reads blocks it cannot fully explain (`harness_cost`)
- Cause: the inputs were never logged for this view — no strict-off record, no resume time on older runs, and other CLIs skip stages for themselves.
- Fix: count what is known and keep the rest as «unknown» (pending / no resume), never as complied.
- ⚠An automatic skip on another CLI (`plf_store._jumped`) is a `skip` stage, so a block followed by it reads «Overridden».
- ⚠Strict off = `_policy.json` mtime while its content is not `{"enforce":"writes"}`; a deleted file leaves no time and overrides nothing.
- ⚠`dl[].r` (resume) is written only by hooks that ship with this view: blocks from before read «unknown» for up to 7 days.

## Result layer «fix followed» on every PASS (`pl_outcome` · `fix_pipes`)
- Cause: shared registry and doc files (`refactor/STAGE3.md`, `docs/HOOKS*.md`, screen baselines) sit in most commits, so any later commit «shared a file» and every PASS read «fix followed».
- Fix: count a later commit only when the ledger attributes it to a `"catch": "person"` run (not the PASS's own run) and it shares a code file with the PASS commit.
- ★2026-11-01, this repo, 30 days: 12 flagged → 1; all 12 were unrelated features, the 1 is 1c0160ea → e0639a02.
- ⚠Do not bring back the «common file» rule or count doc/test files: the signal fires on every PASS again.

## Run ledger per-stage `ss` and subagent tokens (`plf_ledger._stage_summary` · `_stage_tokens`)
- Cause: a runs.jsonl row had only run totals, so stage cost and time were not comparable across runs; a token count of 0 for a stage the main agent ran read as «free».
- Fix: row `ss` = `{title: {s: done|skip|back|fail, sec, n, tok}}` (≤ 32 stages, `run` → done, `sec` = `ps` passes + current pass); `tok` = `"usage"` lines stamped in [t0, end] of `[pl:<name>/<title>]`-tagged subagents, deduped by (message.id, requestId), same sum as `usage_index._uidx_scan`.
- ⚠`tok: null` = unknown (main-run stage `m`, no transcript, a file over `TOK_FILE_MAX`, scan over `TOK_BUDGET_S` 0.3 s) — never write 0 for it; skip stages carry no `tok`; rows without `ss` are older rows.
- ⚠The scan runs inside the live hook at run end: keep it fail-silent and counts-only (no text from the transcript or the meta description).
- ★2026-11-02, synthetic 8 agents × 2 MB (every line a `"usage"` line, worst case): 82–254 ms added per ledger row (4 runs), inside the 0.3 s budget.

## A continued agent's whole log was counted in every later run (`plf_ledger._jsonl_tokens`)
- Cause: one agent keeps one log over all runs and nothing filtered its lines by time (★2026-12-23: 12 of 63 recent rows too high, worst 5.8x; a security-fix run read 3,610,631 for 995,465).
- Fix: only lines stamped in [t0, end] count, a reply repeated across t0 stays with the earlier run, and files are picked by the log's mtime, since the CLI rewrites `meta.json` after the last line.
- ⚠Never filter by the meta mtime and never write 0 for an agent with no line in the run (null = unknown), nor a number for a `nosec` stage (its agent wrote on after `end`, so the span holds a part of it); rows written before the fix stay as they are. `tests/test_pl_flow_tokens.py` `test_r2_one_agent_over_two_runs_counted_per_run`.

## Run cost share / median / last run (`pl_outcome.run_cost`)
- Cause: summing stage tok with null read as 0 makes an all-unknown run a «0-token run» and pulls the median down.
- Fix: a run total = its known non-skip tok only; a run with none known is left out of `med`/`mn`; `last.tok` null and share `{}` show «—».
- ⚠A run with some stages unknown still counts with its known part (a lower bound); `mn` says how many runs the median covers.

## Denied stage still lit «main»; long stage titles (`pl_mark` · `pl_flow.bash_denied` · `TITLE_MAX`)
- Cause: `pl_mark` wrote `plmark` from the Bash tag alone, in the same PreToolUse where `pl_flow` denied the jump, so a stage that never ran lit «main» for 2 min. A stage title over 40 chars can never match the tag regex `{1,40}`, and the Post hint taught that unmatchable tag.
- Fix: `pl_mark` asks `pl_flow.bash_denied()` (read-only, same run logic, fail → «not denied») before writing. The Post hint names an over-40 title and its length instead of printing a tag.
- ⚠A Bash carrying both `[pl-...]` and `[pl:]` and `pl_guard` denies are not checked — still marked.
- ⚠Keep `plugin/hooks/` byte-identical to `hooks/` (test checks it).

## Picked run replaced by the newest after a reload (`48j plNowFollow`, `48b plViewRun`)

- Cause: `nowSid`/`runSel` were memory only, and the first follow ran before sessions and project data loaded, so the newest live run overwrote the pick.
- ⇒ both persist per project (`48 plProjPref`: `chouette.plnowsid`, `chouette.plrunsel`); follow and `plViewRun` validate the restored pick only once the data is in.
- ⚠Do not clear the pick before sessions load — `tests/test_pl_now_js.py`, `tests/test_pipeline_sel_proj_js.py`.

## Red check on a pipx/uv install; gates outside GATE_MODES (`pl_eval_view.redcheck_cmd` · `scripts/pl_eval.py` mode `rc`)
- Cause: the copied command named `<site-packages>/chouette/_bundle/scripts/pl_eval.py`, a path a session has no reason to trust or find; and `npm test`-style gates had no mode, so every red check said «gate mode not graded».
- Fix: install = `chouette redcheck …` (`chouette_cli.cmd_redcheck` runs the bundled script, same interpreter, no shell); clone keeps the script path. A gate with no evidence mode is red-checked as `rc`: one syntax break appended to the first file of the repo's most common language (.py/.js/.ts/.go/.rs/.java) in the temp clone, pass = gate rc ≠ 0.
- ⚠`rc` lives only in redcheck.json and the red row's step name — never add it to `GATE_MODES` or `evidence_rec.MODES` (graded runs would then expect evidence rows the gate never writes).
- ⚠`chouette redcheck` is dispatched before the `--help` check, or its own flags would print the launcher usage.

## Red check `rc` false pass on an always-failing gate (`scripts/pl_eval.py` `_red_gate` · `pipeline._red_counts`)
- Cause: `rc` judged only the broken clone, so a gate that always fails (wrong command, broken test, missing pytest) recorded «pass», and the «Red-check the gate» step counted any record (skip/fail too).
- Fix: every rc-judged mode (`rc`, `fast`, `full`) runs the gate on the clean clone first; rc ≠ 0 there = skip «gate fails on a clean clone». Row `red` counts only verdict «pass».
- ⚠Never judge a red check from the broken run alone — `tests/test_pl_eval_rc_clean_first.py`.

## Red check of an `A && B` gate always skipped (`scripts/pl_eval.py` `_split_and` · `_run_all`)
- Cause: any shell token meant skip «gate is not one plain command», so the fix gate of `quick-fix` and `chouette-bugfix` could never be red-checked and «red check needed» never cleared.
- Fix: parts joined by `&&` run one by one without a shell, stop at the first non-zero rc and share one deadline; every part's tool must exist.
- ⚠Other operators, `cd`-like builtins and a multi-part checks-* gate stay skip. A pass proves the gate as a whole catches a break, not each command.

## «Start with recommended setup» reply shape and blank gate (`chouette/pipeline_starter.py` · `web/js/48l-pipeline-start.js`)
- Cause: the client printed `files` rows ({rel, state}) with `String()` and read a `written` list the server never sends; a blank gate got 400 though the input says «Empty — the gate is left out»; a dry error replaced the whole form.
- Fix: show `rel`, build the saved message from rows with `state === 'written'`; a sent blank `gate` = no gate (missing key = detected); an error renders under the form with Confirm disabled.
- ⚠Do not drop the `gate` key client-side when blank — the server would fall back to the detected command. JS test stubs must return the real server shape (`tests/test_pl_starter_preview_r6_js.py`).

## Starter gate guessed pytest (`chouette/pipeline_starter.py` `detect_test`)
- Cause: a `tests/` folder or any `pyproject.toml` returned `python3 -m pytest -q`, so unittest, JS and Go repos got a gate that cannot run.
- Fix: pytest only on explicit config — `pytest.ini`, `conftest.py` (root or `tests/`), `[tool.pytest` in `pyproject.toml`, `[tool:pytest]` in `setup.cfg`, `[pytest]` in `tox.ini`; else undetected and the person types the gate (blank = no gate).
- ⚠Never infer a runner from folder names or a bare manifest (`tests/test_pipeline_starter_r6.py`).

## Fix gates enforce structure rules and the trap entry (`scripts/check.sh` step `arch` · `scripts/trap_check.py`)
- Cause: `tests/test_arch.py` ran only in `--full`, and a behaviour fix could pass the fix stage with no trap entry; both were patched by hand after review.
- Fix: `--fast` runs `tests.test_arch` after leakscan (13 tests ≈5 s, «Ran N» via `need`). The quick-fix and chouette-bugfix fix stages gate on `scripts/check.sh --fast && /usr/bin/python3 scripts/trap_check.py`: a changed `chouette/*.py` (untracked counts) without a changed `docs/dev/traps/*.md` = FAIL.
- ⚠A git error is FAIL «unknown», never PASS (`tests/test_trap_check.py`). Keep `check.sh --fast` first in the compound gate — `GATE_MODES` grades it as `fast` by that substring. A deleted trap file (porcelain `D`) is not an entry.
- `--fast` step `related` runs the test files that name a changed file (`tests/run_parallel.py --only`, 4 jobs; ★2026-12-29: 659 tests in 46 files, gate 40 → 41 s, serial 79 s). ⚠A break that shows only in a test that does not name the file still waits for `--full`.
- ⚠Evidence limit: check.sh writes its `fast` row (rc 0) before trap_check runs, so a trap_check FAIL leaves no failing row and pl_eval/scorecard still read the gate as held. Do not make trap_check write a `fast` row — a pass and a fail on one clean commit marks `fast` flaky (`pl_eval.flaky`).

## Auto-backgrounded gate recorded as a pass (`hooks/ev_hook.py` `handle`)
- Cause: Claude Code moves a long foreground Bash to the background (background subagents: after 3 min) with no `run_in_background` in the input; PostToolUse then fired with no exit code and the hook wrote rc 0.
- Fix: a PostToolUse response carrying `backgroundTaskId` writes no row (result unknown), same as an interrupted run.
- ★2026-11-05: 1,009 of 2,277 backgrounded Bash calls in local transcripts were auto-moved (195 with `subagentCapApplied`).
- ⚠Never treat a backgrounded response as rc 0; keep `hooks/` and `plugin/hooks/` copies identical (`tests/test_ev_hook.py`).

## Watch: viewed run ended and the view moved nowhere (`web/js/48j-pipeline-now.js` `plNowFollow`)
- Cause: the fallback after the viewed run ended looked only at working runs (`plNowWorking`); an open run on «hold» or idle past `PLNOW_GRACE` was skipped, and `PLNOW_VKEY` was then wiped, so a later resume did not jump either.
- Fix: no working run left → newest open run (live session, `!r.end`, the same rule as the «Working now» row `plNowRun`); with nothing open the ended key stays pending (`PLNOW_VEND` = the view it was kept at) until a run appears or the person picks another view.
- ⚠Working runs keep priority; the open fallback fires only for an ended viewed run, never for an idle one (it would pick itself). `tests/test_pl_now_js.py` `test_n`..`test_q`.

## Watch: a new run that opened without a working stage was never followed (`48j` `plNowFollow`)
- Cause: new-run follow read only working runs (`cur`); a run opening on «hold» or with no stage recorded yet (main doing its first stage unmarked) stayed off-screen while nothing else worked.
- Fix: after working runs, the newest open run not in `PLNOW_OSEEN` (open keys of the last poll) is picked.
- ⚠First call (reload) seeds `PLNOW_OSEEN` with every open run, so a restored pick is not replaced by an old idle run. `test_r`.

## Watch result pane cut its last line through the glyphs (`web/js/48k-pipeline-mode.js` `plWatchFit`)
- Cause: the pane height comes from shares only (`plWSizes` → `--plwph`), so the clip edge falls anywhere; ★1440x900: pane 160px, a text line at 153.6–168.6 was cut.
- Fix: `plWSnap` after the last `plWApply` moves the edge up to the top of any text line box it crosses (`Range.getClientRects`) and gives the freed px to the Running card, so the total stays; capped at `PLW_SNAP_MAX` 32px and the pane min, skipped while dragging.
- ⚠Never round the pane to a fixed px step (27px was tried): line heights vary. `tests/test_pl_watch_snap_js.py`.

## Stage cards on one row not aligned (`web/js/48c-pipeline-graph.js` `plgRows`)
- Cause: rows grouped a card only within ±8px of the row's first card top, and a drop saved raw y; hand-dragged tops 24/35/52 split into two rows, so `plgAlign` never centred them. Status pills hang from each card's top, so centred cards of different heights put them at different y.
- Fix: rows group by middle line against the row's running mean (`PLG_ROWTOL` 30); a drop snaps to the nearest row's middle within `PLG_H/2` (`plgSnapY`) and writes back the aligned y like x; pills are lifted by `--plcd` (`plgChipDy`) to the row's top.
- ⚠Rows are ≥196px apart (`plgRowH`); do not raise the tolerance toward that. `tests/test_pipeline_graph.py` `test_hand_dragged_tops_one_row`.

## Weekly report: only the first pipeline to close each week got one (`scripts/pl_report.py` · `pl_outcome.latest_report`)
- Cause: reports were `eval/<key>/reports/<date>.md`, one folder per repo, and `--auto` skipped while any report in it was under 7 days old; ★11-06 real data: chouette-change had no report since 10-25 because quick-fix closed first each week.
- Fix: `reports/<pipeline>/<date>.md` (`report_dir`), and `latest_report(proj, name)` reads only that pipeline; a flat report from before still counts when its first line is `# Pipeline report: <name>`.
- ⚠Never key the cadence by repo again. `tests/test_pl_report_cli.py` `test_auto_cadence_per_pipeline` · `test_auto_reads_legacy_flat_report`.

## Evidence: a linked worktree's session got 400 «unknown project» on every load (`harness_plat.harness_evidence_only`)
- Cause: the timeline drawer passes a session's worktree path (`s.repos[0]`) and `_proj_ok` is an exact match on `allowed_projects()`, which lists only the main repo.
- Fix: this read-only route also accepts `proj` when `gitinfo._wt_main(proj)` passes `_proj_ok` (same as `git_view._repo_ok`); evidence is still read for the given path (its own git root).
- ⚠Do not widen `_proj_ok` itself — it also guards `pipeline_del` and other write routes. `tests/test_harness_plat.py` `test_evidence_only_accepts_worktree_of_allowed_repo`.

## Builtin runs: proj = definition dir, repo = filing dir (`hooks/plf_ledger.py` `_run_repo` · `chouette/pl_runs.py`)
- Cause: security-fix/security-checks live in the code dir, so `proj` (where `<name>.json` was found) filed a run on another repo's admin session under the Chouette project: ledger, report and `plrun` row.
- Fix: at run start a builtin run gets `repo` once (newest open, fresh plreq.json entry for this sid and pipeline sent after the sid's previous run of it ended, else the cwd git root unless it is a code dir); ledger, `_head`, commit match, `_autoscore` row `proj` and `harness_flow._disk_runs` use `repo or proj`; `scripts/pl_report.py` accepts the code dir's builtin pf.
- ⚠Never resolve stages, readonly or «Apply» from `repo`, and never spawn `pl_eval` for a builtin (its gates would run in the code dir); nothing is written in the target repo. `tests/test_pl_flow_builtin_repo.py`.

## Saved card layout followed the window width (`web/js/48-pipeline.js` `plSaveStages`)
- Cause: display wraps (`plWrapBest` from `plGwFit`/`plWrapFirst`/`plAfterPaint`) write `ui` into `E.G` and re-key `E.base`, so any later edit (model, agent) saved the wrapped rows; ★5 stages at y=24 on a 640px canvas were saved as several rows.
- Fix: `E.placed` is set only by a card drag that moved (incl. pushed or drop-inserted cards), «Arrange» or a stage insert (it shifts later cards) (`plPlaced`); without it each file stage (matched by `t0`) posts its file `ui` (colour from the draft), new stages keep their computed `ui`.
- ⚠Never set `E.placed` from a fit or wrap, and never carry it in `plViewCarry` (load, save and «Undo» start unset). `tests/test_pipeline_view_keep_js.py` `test_save_after_display_wrap_keeps_file_ui`.

## Watch clipped the lower wrapped rows at <=1440 (48d `plWatchLay`/`plGwFit`/`plFit` · 48k `plWatchFit`/`plWSizes`)
- Cause: Watch sized the canvas from the saved shares, took the need from the current layout and fitted at `plZFloor()` (1 at >=1100) or for height alone; ★900px high: 1440 verify canvas 307 / need 486; 1100 bugfix stayed one row at 100% in 598x281, cards 53/279px past the right edge; 1440 change (938x419) 7+1 columns at 70%, a card 173px past the edge (earlier a height-only fit gave 3 columns at 39%).
- Fix: `plWatchLay(G, cw, H, pick)` picks columns, zoom and need in one pass over H = the largest canvas (A - pane min - card min - strip): the column count with the largest min(1, width fit, height fit) (ties keep fewer rows); under `PL_ZWATCH` 0.7 it takes 0.7 with the most columns readable at 0.7 and H, the rest pans. `plWrapCols(.., wt)` and `plFit` read it; the zoom is never above the width fit.
- ⚠Never take the Watch need from the current wrap (it never grew the canvas for 2 rows), never fit below `PL_ZWATCH` or past the right edge, never write the need into `chouette.plwv`; outside Watch nothing changes. `tests/test_pipeline_canvas_height_js.py` `test_watch_fixtures_fit_both_axes`.
- ⚠After a grip drag/key on this page load (`plWSave` sets `PLWUSER`, memory only; `plWReset` clears it) the need minimum is off: the person's split wins and only the zoom fits the canvas they set. `test_watch_grip_resize_wins_over_the_need`.

## Loop-back verdict threshold is per pipeline, not one fixed rise (`pl_outcome_counts.lb_rise_pp`)
- Cause: one fixed 15pp rise for every pipeline. ★2026-11-13 26 days of runs: chance spread (2 sd) between two 30-day windows = change 11pp · bug-fix 7pp · verify 26pp · quick-fix 0, so verify flagged on noise and a bug-fix doubling (13% -> 25%) passed.
- ⇒ Flag when the rise >= max(`OC_LB_RISE_MIN_PP` 5, `OC_LB_RISE_SD` 2 x sd), sd from the pooled share and both run counts. Still pure and deterministic; tests pin the bug-fix and verify sized cases.
- ⚠No earlier runs stays unknown (healthy), never a 0% baseline. The guide `docs/verdicts/pl_loopback(.ko).md` states the rule — change it with the constants.

## A stage effort locked out clients that send no `effort` (`hooks/plf_store.py` `_fit` · `hooks/plf_base.py` `EFFORT_TAG`)
- Cause: a missing `effort` in the Agent input reads as "(none)" = mismatch, and `[pl-effort:]` took only the 5 levels; ★33 shipped stages set effort, so an Agent tool without the parameter was denied on every one of them.
- Fix: `[pl-effort:<name>/<stage>=inherit]` stores `inherit`, which `_fit` drops (not in `EFFORTS`) = that stage is not checked for this run; the deny reason names it.
- ⚠Never treat a missing `effort` key as unchecked by default (a model could skip the stage effort silently). `tests/test_pl_flow.py` `test_effort_inherit_unchecks_stage`.

## Loop-back after a passing review (`hooks/plf_stage.py` `_verdict_pass`)
- Cause: nothing tied the `onFail.goto` loop-back to the review result, so the orchestrator went back to implement for minors. ★11-09..11-13: 5 of 17 review loop-backs in 22 chouette-change runs went back on a CLEAN/PASS review to fix minors.
- Fix: `pre()` denies the goto (deny code `verdict`) when every agent of the current pass (`r["vp"][stage]` = ids `a` + returned dispatches `n`, both counted at Post) ends with `VERDICT: CLEAN|PASS` (last line of the SubagentHandback message or final text, tail of `subagents/agent-<id>.jsonl`); a new round (entered from another stage, or after back/fail/skip) drops the old ids.
- ⚠Unknown is never a pass: id count != dispatches, no transcript, still running, an unanswered SendMessage prompt or no verdict line allows the loop-back. Never store the report text, only the ids and count. Never count `n` at Pre: a refused or re-sent dispatch gets Pre but no Post (★live: every Agent call refused once by the auto-mode classifier left n=4 for 2 ids, so a CLEAN+CLEAN review still looped back). `vp` stays out of `r["st"]` (`_mark` rebuilds it). `tests/test_pl_flow_verdict.py`.
- ⚠The caller records every `pre()` deny reason; only the exact `VERDICT_DENY % r["cur"]` text is `verdict`, the rest is `jump`. Recording it as `jump` showed a correct refusal as «Stage jump» and inflated the jump count. A new deny code goes into `DENY_CODES`, `HF_DENY_CODES`, `OC_DENY_CODES` and web `HN_GD` (+ ko) together (`tests/test_pl_guard.py` `test_deny_codes_equal`).

## A continued background agent kept its run open for good (`hooks/plf_stage.py` `_vp_note` · `_agents_ended`)
- Cause: Agent a1 then SendMessage a1 in one stage pass gives `vp` n=2 for one id, and `_agents_ended` needed id count == n, so `[pl-skip:]` of the remaining stages never set `end` nor wrote the ledger row.
- Fix: a repeat of an id already in `a` is also counted in `vp[stage].rep`, and `_agents_ended` compares the ids with n - rep (no key = 0); a second id, a Post without an id or an unanswered continuation still keeps the run open.
- Cause: `pl_guard._missing` wanted `s == "done"`, but a background stage stays `run`, so a commit was refused after its gate had passed.
- ⇒ A `run` stage counts once `_agents_ended`; its rc=0 evidence is still required. ⚠Unknown (no log, no id) stays «not passed».
- ⚠`_agents_ended` knows returned dispatches only: with two parallel agents a commit passed once the first was back. ⇒ `pl_guard._ran_out` also needs `inflight` 0, after `_pend_prune` (a refused dispatch never returns). `tests/test_pl_guard.py` `test_parallel_stage_waits_for_the_agent_still_running`.
- ⚠Never lower `n` and never read `rep` in `_verdict_pass`: a BLOCKING reviewer continued to CLEAN in the same round must stay unknown = loop-back allowed. `tests/test_pl_flow_judge.py` `test_bg_stage_continued_agent_answered_closes_run` · `tests/test_pl_flow_verdict.py` `test_same_round_continuation_stays_unknown`.

## Skips declared before the background agent ended left the run open (`hooks/plf_order.py` `_settle`)
- Cause: `_skip_ends` was asked only when a `[pl-skip:]` arrived, and no event tells this hook that a background agent ended, so skips that came first never closed the run nor wrote its row.
- Fix: main's cc Pre asks again and closes the run at the agent's last transcript write (`_agents_end_t`), not at the time of that call, once that write is over `IDLE_S` (6 h) old; the pipeline's next request writes the row the same way (`_boundary` · `_close_replaced`, `_rest_end`); a session with no further call keeps the run open for the viewer's idle close.
- ⚠Never settle a run whose cur is the last stage (main's commit closes it and is stamped on it; ★2026-12-23 replay of recorded open runs: 27 of 45 closed only without this check), on a call tagged for that run (it continues the stage), on a subagent's call or on a `git commit` (`_commit_close` owns it and stamps `cm`). `tests/test_pl_flow_judge.py` `test_rest_skipped_before_agent_ended_closes_when_idle`.

## A quiet agent was taken for a finished run (`hooks/plf_order.py` `_settle` · `plf_stage._rest_end` · `plf_ledger._gate_until`)
- Cause: `_settle` closed the run at main's first untagged call after the agent's last text, but that agent may resume on its own background task (★109 of 1,723 stage agents) or be continued or judged, so a `git status` lifted `requireGates`, denied the resumed agent's edit and commit, and refused the next SendMessage as a jump.
- Fix: it closes only after `IDLE_S` without a write, when `_is_open` is false for main anyway; the row's `end` stays the agent's last write, and a stage with no gate row by then takes the one main ran later (next entry).
- ⚠Never end a run on an agent's final text alone before `IDLE_S`, unless the same pipeline's next request replaces it. `tests/test_pl_flow_judge.py` `test_failed_required_gate_denies_commit_after_an_untagged_call` · `test_continued_or_judged_after_an_untagged_call` · `test_resumed_background_agent_edits_and_commits` · `test_idle_close_counts_the_gate_main_ran_after_the_agent`.

## Another run's gate decided a closed run's `gr` (`hooks/plf_ledger.py` `_gate_until`)
- Cause: a run closed hours after its `end` read every row of that mode in the repo up to 6 h past `end`, and evidence rows name no session, so another run's red replaced this run's pass and became a finding.
- Fix: the newest row at or before `end` decides; only without one a later row counts, within `LOST_S` (45 min) and before any other run in that repo (all sessions) starts or moves.
- ⚠Leave the stage out (unknown) when another run was open at `end`, a runs file is unreadable, or the later rows disagree; a session without any run leaves no trace, so never widen that span. `tests/test_pl_flow_judge.py` `test_gate_before_the_end_beats_any_later_row` · `test_gate_of_a_run_open_at_the_end_is_not_this_runs` · `test_gate_of_another_sessions_later_run_is_not_this_runs`.

## A refused continuation kept the run open for ever (`hooks/plf_stage.py` `_skip_ends`)
- Cause: a refused SendMessage gets a Pre and no Post, and `_skip_ends` read `inflight` 1 without taking it back (`_pend_prune`).
- Fix: it prunes first, and after `LOST_S` without activity takes back every pending id, because the refusal may lie outside the 1 MB transcript tail by then.
- ⚠Never prune before the check that all later stages are skipped: an idle run with a stage left is continued only while its cur has work in flight (`_is_open`). `test_refused_continuation_does_not_keep_the_run_open`.

## Refused dispatch left in the stage count (`hooks/plf_stage.py` `_pend_prune`)
- Cause: `pre()` raises `st[stage].n` and `inflight` for every dispatch Pre; a call refused before it ran (auto-mode classifier, permission, another hook) gets no Post, so the ledger counted the refused try and its re-send (★11-14 live: n=4 for 2 reviewers), and the real Post kept `inflight` at 1 and withheld «PASS → next» for up to LOST_S.
- Fix: a dispatch Pre records `[tool_use_id, stage]` in `r["pend"]`; its Post removes it, then prunes: reads the session transcript tail (1 MB) and takes back every pending id that already has a `tool_result` line (n and inflight minus 1) before `post()` counts what is left. The next Pre and `_ledger_add` prune again as the fallback.
- Why Post is safe: a call's result line is written after its own Post hooks in ★7456/7456 Agent/Task/SendMessage calls (transcripts, 40 days); 0/4846 normal sibling pairs had a result on disk before that sibling's own Post. At the last successful sibling's Post the refused result was already on disk in 59/61 batches (foreground 48/49, median gap 2.6 s; background 11/12); the refused call was last in 59/86 refused pairs, so a Pre-only prune withheld «PASS → next» until LOST_S.
- ⚠Drop the caller's own id (`_pend_done`) before the prune. No transcript, no id or id not in the tail = keep the count. Store ids and titles only, never the result text. `tests/test_pl_flow_pend.py`.

## Refused last-stage Pres closed the run on the re-send (`hooks/plf_stage.py` `_boundary` · `_reissue`)
- Cause: the auto-mode classifier refuses an Agent call after its Pre hook ran, so `pre()` moved cur with no Post. In a baseline → plan → refactor → verify → review run, refused Pres for verify then review left cur on the last stage; the re-sent verify tag read as a new request, `_boundary` closed the run and the fresh run denied it as skipping baseline, plan and refactor.
- ⇒ `_reissue`: a backward tag whose stage was Pre'd within LOST_S, with no returned dispatch (`vp[x].n`) and no main marker (`m`) from it through cur, keeps the run. Tests `tests/test_pl_flow.py` `test_refused_last_stages_reissue_keeps_run` · `test_*_backward_tag_*`.
- ⚠`inflight` cannot tell a re-send apart (`pre()` clears it on every stage change). Never count a Pre as «came back».
- ⚠The refused stages keep their marks: the passed-over cur is marked «back», and the re-sent stage starts pass k+1.

## A Post lost to the run-file lock flipped the review verdict (`hooks/pl_flow.py` `_flow` · `hooks/plf_store.py` `_Lock`)
- Cause: a PostToolUse that could not take `<sid>.runs.json.lock` within `LOCK_WAIT_S` (2 s) logged `lock` and recorded nothing. The verdict pass (`vp` ids `a`, count `n`) is counted only at Post, so a lost BLOCKING reviewer Post left a=[CLEAN id], n=1: `_verdict_pass` read a pass and denied a valid loop-back, and `_pend_prune` then took the lost call back as refused. ★0 `lock` lines in 32 plmark/<sid>.why files since 2026-10-16, so latent.
- Fix: Post opens `_Lock(path, POST_LOCK_WAIT_S)` (3 s); Pre and every other caller keep `LOCK_WAIT_S`. A holder that keeps the lock past 3 s still loses the Post (bounded, not eliminated). A lock older than `LOCK_STALE_S` is still taken over inside the wait.
- ⚠Budget = wait + interpreter start (`START_MAX_S` 1.5 s, Windows, `plugin/hooks/pyrun.sh`) + work after the lock, inside the 5 s hook timeout. A first cut at 4.5 s could be killed while holding the lock: `_Lock.__exit__` never runs, the lockfile stays until `LOCK_STALE_S` and every Pre fails open meanwhile. Never raise the wait without that sum; `test_post_lock_wait_fits_hook_timeout` pins it. `tests/test_pl_flow_pend.py` `test_post_outwaits_a_live_lock_holder`.

## Run-period permission mode (`parse_pmode.pmode_spans` · `pl_runs.pl_pm`)
- Cause: `permissionMode` is written only on prompt lines, and a pipeline usually runs inside one turn, so lines stamped inside the run window are rare; counting only in-window lines showed nothing for most runs.
- Fix: a mode is in effect from its prompt until the next prompt's mode ([first_i, first_{i+1}), last one open-ended); a run gets every no-prompt mode whose interval overlaps [t0, end|now].
- ⚠Filter to no-prompt modes inside `pl_pm`, never before: dropping a «default» span stretched the earlier bypass span over runs it never covered. A last prompt beyond the 8 MB scan (or the 64-span cap) is unknown, so nothing is shown, never «default». `tests/test_pl_runs_pm.py`.

## «Since your last visit»: one `seen` for every tab, absolute times only (`web/js/48n-pipeline-visit.js` `visitTick`)
- Cause: `seen` lives in localStorage `chouette.visit`, shared by every tab of the browser; any visible tab refreshes it (≤30 s), so a gap means no tab was visible for 10 min — a hidden tab returning while another stayed open shows nothing, by design.
- ⇒ The hide/pagehide write runs only after this tab's first visible tick, and pagehide skips a tab that was already hidden: either one moved `seen` past an absence nobody had seen yet.
- ⚠Strip text uses hh:mm only. A relative «N min ago» changes every poll, so `paintPipe`'s unchanged-HTML skip never fires and the Watch view rebuilds (closing selects, dropping hover tooltips) every 2.5 s. `tests/test_visit_strip_js.py`.
- ⚠«finished» (verdict `pass`) needs a run with a stamped `end`, no `stop`, and `cur` = the definition's last stage done|skip (`visitVerdict`); «every stage done» passed a run stopped at stage 2 of 6, because `_close_stale` closes a stopped cur stage as done. No loaded definition = unknown.
- ⇒ Archived (past) runs are judged the same way since `hooks/plf_stage.py` `_archive` always writes `stop` (0 = not stopped); `pl_runs` sends `stop: null` for entries archived before that (no key), and those stay unknown. ⚠Never judge a past run by its t1 fallback: an idle-replaced run has no `end`, so it is dated but not proven finished. `tests/test_visit_strip_js.py` `test_r1_past_run_with_stop_key_counts_pass_and_its_commits`.
- Cause: a run click opened another session's live run of the same name: `plOvSid`/`plLiveRun` (48b) prefer any live run, and `plViewRun` drops a `runSel` whose sid differs from that live run, so an ended session's run (head or past) never showed.
- ⇒ `visitGo` sets `PLS.runSel = {sid, name, rid, cur, pin: true}` for head and past items; `plViewRun` serves a pin from `plPinRun` (that session's own plrun row, head or past by rid) before `plLiveRun`. The run picker keeps the pin on that session; «Back to current», another pick/project, or the row/rid leaving SESS ends it.
- ⚠The «drop on a new live rid» rule stays for head-menu picks only; never apply it to a pin, or the live session wins again. `tests/test_pl_visit_pin_js.py`.
- Cause: `plOvPick` sets `nowSid` from `plOvSid`, which falls back to another live session running the same name, so «Working now» marked that session while the canvas showed the pinned one.
- ⇒ `visitGo` sets `nowSid` to the pinned sid only when it is in `plNowLive`, else ''; «Back to current» from a pin (48b `plBackCur`) marks the live run's session again, and so does `plViewRun` when the pinned row leaves SESS. `test_working_now_mark_follows_the_pin`, `test_pin_dropped_by_a_gone_session_marks_the_live_one`.
- Cause: the run verdict exists twice — 48n `visitVerdict` (strip) and `state_v1.verdict` (`GET /api/v1/state` `sessions[].runs`); state_v1 reads definitions itself (`V1_DEFS`, `_def_dirs`) because it may not import `pipeline`.
- ⇒ Change both together with `tests/fixtures/verdict_vectors.json`, the shared vector table both sides must pass.
- ⚠state_v1 `_def_ok` mirrors the `pipeline_schema.validate` subset that gates titles (v, name = stem, title, defaults, stage title/agent/uniqueness) and skips a CODE_DIR builtin as `pipeline._listed` does; a server more lenient than the strip answered pass where it said unknown. Still differs: optional stage keys, custom-stage `task` and `guards` are not checked (server can still be more lenient there), and hints are not limited to known projects nor is the «first known project» fallback used. Never import `pipeline`/`pipeline_schema` into state_v1 (feature_couplings); its building blocks (`NAME`, `AGENT`, `MODELS`, `EFFORTS`, `RENAMED`, `JS_WS`, `ulen`, `is_int`) are the `chouette/pipeline_rules.py` objects, so only the rule subset can drift. `tests/test_state_v1.py` `test_def_ok_never_more_lenient_than_schema`, `tests/test_pipeline_rules.py`.

## Run token budget (`pipeline_schema.budget_tok` → `pl_outcome.outcome(tok_budget=)` → `counts()["cost"]["bud"]`)
- Cause: `outcome()` is memoised on HEAD, evidence, ledger mtime and a 10-min bucket; a budget edit changes none of them.
- ⇒ The budget is part of the `_OC_MEMO` key, else the old «of budget» line stays up to 10 min.
- ⚠Over-budget counts runs with any known tok only: an all-unknown run is never «over»; a partly unknown run counts its known part (lower bound), same as `run_cost` med.
- ⚠pl_outcome never imports `pipeline`/`pipeline_schema` (STAGE3 order): the budget arrives as a plain int from `pl_eval_view`. No budget = no `bud` key, so the panel shows no budget text. `tests/test_pl_budget.py`.

## A schema constant a core module needs (`chouette/pipeline_rules.py`)
- Cause: core modules (`pl_runs`, `pl_reqs`, `state_v1`, `pl_outcome`, `harness_cost`, `harness_flow`) may not import the feature-owned `pipeline_schema` (test_arch feature_couplings), so each kept its own copy of `RENAMED`/`NAME`/`MODELS`/... and only value-equality tests kept them in step.
- ⇒ `pipeline_rules` (no chouette imports, in no feature manifest) owns them; `pipeline_schema` and the core modules import the same objects. `tests/test_pipeline_rules.py` pins identity.
- ⚠A schema constant a core module needs is moved into `pipeline_rules`, never copied; the only copies left are `hooks/plf_base.py`, the runner and 48c (outside the chouette package). `tests/test_pipeline_rules.py` `test_no_name_copy` fails on another `[a-z0-9-]{1,40}` pattern under `chouette/`.
- ⚠Check a run name with `NAME.fullmatch`, never `re.match(r"^...$")`: `$` also matches before a trailing "\n", so `pl_runs.pl_runs_of` and `harness_flow._parse` accepted a run keyed `"ok\n"`. `test_trailing_newline_name_refused`.

## Stage links by keyboard (`48d-pipeline-canvas.js` `plPanel` · `48d-pipeline-cv-input.js`)
- ⇒ «Next stage» and «Loop back to» call `plgConnect`, the function the port drag uses; «none» removes that link.
- ⚠Apply by the button, never on `change`: a closed select can send `change` on each arrow key, and `plgConnect` drops the neighbours' edges every time.
- ⚠The pick lives in `E.lk` until applied, or a poll repaint resets it.

## Stage «Delete» and file «Delete» share no attribute (`48d-pipeline-canvas.js`)
- Cause: the stage inspector «Delete» used `data-pldel`, the file delete's attribute; two document click listeners (`48-pipeline.js` → `plDelete`, `48d-pipeline-cv-input.js` → `plDelSel`) both fired, so deleting a stage also opened the whole-file «Delete pipeline» preview.
- ⇒ Inspector buttons use `data-plsdel`. Test `tests/test_pipeline_stage_del_js.py` (old code: one click reached both).
- ⚠A new button handled by a document-level listener gets its own `data-*` name; never reuse one another listener matches.

## Orchestrator stage agents are not missing agents (`chouette/harness_verdict.py`)
- Cause: `_ref_vd` flagged agent `main` (a stage the main agent runs itself) as `ref_missing`; it was half of the live «bad» count.
- ⇒ `VD_NO_AGENT = ("main", "claude")` skipped for agents only (a skill named `main` is still checked); a test pins it to `hooks/plf_base.py` `NO_AGENT`.

## Template gallery left open in Watch (`48e` `PLSTD` · `48k` `plModeSet`)
- Cause: «Start from a template» draws from the global `PLSTD` through `plNewForm`, which `plWatchBody` also renders; closing Edit cleared only `PLS.diff`/`PLS.del`, so the gallery stayed above the Watch canvas.
- ⇒ `plModeSet('watch')` and the create-success path in `plNewSend` set `PLSTD = false`. Test `tests/test_pl_mode_js.py` `test_watch_closes_template_gallery`.
- ⚠An Edit-only panel flag that a Watch render path can reach is reset in `plModeSet`, not only by its own toggle.

## Child state outlived its parent (`48k` `plModeSet` · `48` `plProjGo`/`plSetView`)
- Cause: «+ New pipeline»/«Ask AI for a draft» (`PLNEW`/`PLDRAFT`) stayed in Watch with «Confirm — create/send»; a typed run request (`PLRUN`) followed into another project's same-named pipeline (48b `plRunPanel` matches by name only); the 47i «Remove hook» dialog (`HNRM`, on body) stayed over other views.
- ⇒ `plModeSet('watch')` nulls `PLNEW`/`PLDRAFT`; `plProjGo` nulls `PLRUN`; `plSetView` leaving Harness calls `hnRmClose()`. Tests `tests/test_pl_mode_js.py` `test_watch_closes_new_and_draft_forms_keeps_run` · `test_proj_switch_drops_run_request` · `test_leaving_harness_closes_hook_remove_dialog`.
- ⚠State a panel draws from a global is reset where its parent (mode, project, view) closes; `PLRUN` stays across Watch/Edit on the same project.

## «+ New ▾» start panels shown together (`48e` `[data-pldnew]` · `[data-plstd]`)
- Cause: «Ask AI for a draft» cleared only `PLNEW`, and «Start from a template» only toggled `PLSTD`; alternating them left the AI draft form and the template gallery open at once.
- ⇒ Every start opener goes through `plStartOnly(keep)` (48e): New/Import, AI draft, gallery, Workflow pick, arch-map chip, «Start with recommended setup». Write previews are one at a time too: Save/Delete/Run/edit close each other (`plRunDrop`, 48b). Tests `tests/test_pipeline_empty_tpl_js.py` `test_start_panels_close_each_other` · `tests/test_pipeline_panels_solo_js.py`.
- ⚠`[data-plstdsave]` opens `PLNEW` with the gallery still open on purpose (the saved card stays marked); only the four menu starts are exclusive.

## Demo Workflow run behind a 400 project (`chouette/demo_http.py` → `demo_tools._demo_pipelines`)
- Cause: the demo Workflow run belongs to the «search» session (docs-site folder), but demo `/api/pipelines` accepted only the web and bill folders; «Working now» opened that folder, got 400 "unknown project", and `plBody` stopped at `!d.ok` before the Workflow body.
- ⇒ `_demo_pipelines(..., unlisted=(search cwd,))` answers it 200 with no pipelines, kept out of `projects`. Test `tests/test_demo_pipelines_wf.py`.
- ⚠Any demo folder a session row can open in Pipelines must answer 200; adding it to `projects` instead changes the demo project chips.

## Head chip label names what it counts (`48` `plCovEval` · `48i` `plEvalCov`)
- Cause: the server count (red-checked gates) replaced the editor count (gate commands) under the same «Gates n/m» label, so «Gates 0/4» read as «no gates».
- ⇒ `plEvalCov` sets `cov.src = 'red'` only when `graded` is present and the file is saved; `plCovEval` then shows «Red-checked n/m» with its own tooltip. Tests `tests/test_pipeline_gatecov_js.py` · `tests/test_pl_eval_view.py`.
- ⚠Missing/unknown `graded` or unsaved gate edits keep «Gates n/m»; never print «Red-checked 0/m» for an unknown count.
- ⚠«gate not red-checked k» (`data-plevred`) only opens the panel, never toggles; it is in the `popReg` inside list, or the outside-click close would fire first.

## Pipeline list never refreshed in an open tab (48 `plRefresh`/`plEditHold` · 35e `wpOrderStale`)
- Cause: `PLS.data` has no expiry of its own, so a file edited on disk never reached an open tab; Pipelines read «3/3 done» while Timeline showed the added stage running.
- ⇒ Background refetch goes through `plRefresh` (30 s, `PL_STALE_MS`) from `plPoll` and Timeline `tlPlOne`; the popup's `WPPL` order refetches on the same 30 s. Test `tests/test_pipeline_fresh_js.py`.
- ⚠Never refetch past `plEditHold` (Edit mode, unsaved edits, Save/Delete preview, New/draft form, drag); a failed refetch keeps the old list. A list that is itself failed has nothing to hold: `plStale` asks again after 5 s (30 s after a 4xx), in Edit mode too.
- ⚠`plEnt` rebuilds a clean entry on a new sha; an entry with unsaved edits stays on its old sha, and `plSave` posts `E.sha`, so «Save» gives the 409 instead of the draft going away unseen. After a write `E.base` is keyed again before `plLoad`, or the entry would stay unsaved on the old sha for good. Undo or Cancel after a 409 (`E.conflict`) loads the list again. Tests `tests/test_pipeline_edit_keep_js.py`.
- ⚠`plLoadProjs` asks a failed project list again, at most every 5 s (`PL_PROJS_RETRY`): it runs inside each paint and ends with one, so without the pause a failing fetch loops. 404 = feature off, never asked again. A failed list must not pick a default project or clear `PLS.pend`. Tests `ProjectListRetry` in `tests/test_pipeline_pend_js.py`.
- ⚠`plLoad(…, keep)` repaints with `plPaint(true)` (poll guards). A plain `plPaint()` rebuilt an open Run panel when the list changed: the request box lost focus mid-typing and an open model select closed (`plEditHold` does not cover `PLRUN`).
- ⚠The «Ask AI for a draft» re-list in `plPoll` (every 20 s for 10 min) also loads with `keep`. A plain `plLoad(p, true)` repainted each time even with no change, dropping Run-panel focus and replacing an Edit in progress.

## Judge passes are not stage dispatches (`hooks/plf_judge.py` `_judge` · `_judge_row` · `hooks/plf_base.py` `JUDGE_TAG`)
- Cause: a judge scores a stage report but must not move, count or block the run, so it cannot carry the stage tag `[pl:]`.
- Fix: `[pl-judge:<name>/<stage>=a|b]` is its own tag; Pre denies a misfit (writes nothing), Post stores only the agent id in `jg`; the ledger row `jd` holds rubric ids + y/n per pass or a `JD_WHY` code.
- ⚠A description with both tags is denied. Never add a judge deny to `DENY_CODES` (pl_outcome and harness_flow mirror it) or let a judge pass touch cur/st/inflight/vp/pend.
- ⚠`jd` is read once at run end: a pass still running then stays «running» for good.
- ⚠Evaluation panel (`web/js/48i` `plEvalPanel`): a judged stage with no pass yet (`llm: {why: none}`) shows the «LLM judge» column but is not evaluation data — «No evaluation yet» still shows (`tests/test_pl_eval_judge_js.py`).
- ⚠Judge tokens fall outside «Stage cost»: `_stage_tokens` counts `[pl:]`-tagged agents only.
- ⚠`hooks/pl_mark.py` `nudge` lets an Agent/Task pass only on a whole `TAG`/`JUDGE_TAG` match or `[pl:-]`, never a prefix: pl_flow treats a misshapen tag (`[pl-judge:x/y]`, `[pl:x]`) as untagged and leaves the deny to pl_mark, so a prefix check let it through both. The patterns are pinned equal to pl_flow's (`tests/test_pl_mark_hook.py`).

## Findings «since the request» counts only runs started after it (`chouette/findings.py` `fold` · `_after` · 49f `fdSince`)
- Cause: a run open at the request can end after it, and one gate run emits both a fail and a pass, so counting by `end` or by event credits the fix with old work or counts a run twice.
- ⇒ `af = {p, f, last, part, ok}` (`hf` = the same since `hq.at`): only runs with `req.at < t0 < end`, or whose gate last ran after the request (ledger `gt`), one result per run (last event wins, as the state word). A new request restarts the counts.
- ⚠`t0 == end` is the `_rows` fallback for a missing start: unknown, not counted. No `gc`, a judge why-code or a single «y» pass is neither pass nor fail.
- ⚠A pipeline run can stay open for hours (★12-28: a push run 15:06 to 17:42, request 15:56, gate red again 17:00), so `t0` alone hid the failed re-run and the row said «waiting for a re-run». A row without `gt` whose fail ended after the request claims neither.
- ⚠A gate can run again after its run ended: the run is closed at its last stage's end while the ledger reads gate records up to the close. ⇒ `_after` and `_fail` time a gate result by the later of `end` and `gt`; by `end` alone the result was dropped, and a red gate after «Ignore» stayed hidden.
- ⚠`part` = the request is older than the 30-day read: say «last 30 days», and draw no result when none is scored — never «no scored re-run yet».
- ⚠★2026-12-22 the rubric text of `risk-traps` began to accept «accepted: <reason>»; the ledger keeps ids and y/n only, so scores before and after are not strictly comparable. Never rename the id. Tests `tests/test_findings.py` · `tests/test_findings_js.py`.

## How far a finding's request got: unknown is null (`chouette/findings.py` `_track` · `chouette/bus.py` `relay_seen` · `mailbox_core.ack_fold` `ht`)
- Cause: a sent request showed its send time only; receipts, commits and the pass sat in three stores, and a passed item left Overview at once.
- ⇒ `tr.<req|hq|ck>.got` = first `hooked` time, else the recipient's `ack`; 0 only when the message was found and has no receipt at all. `cs` = commits after the request on every local branch. `ok` = end of the first pass no later fail undid.
- ⚠A lone `delivered` receipt may be a watcher notice: null, never «not delivered yet». A read error, a git miss or no matching message is null too, never 0.
- ⚠`ok` also takes a run that was open at the request; `p`/`f` do not. Merging the two rules makes that pass vanish from Overview or counts old work.
- ⚠A mark without `mid` takes the nearest message within 5 s before it: ★2026-12-28 two gate requests to one mailbox were 3.2 s apart; all 7 stored marks matched.
- ⚠Never call `_track` from `_items`: `set_item` runs that under `_LOCK`, and git would hold it. Tests `tests/test_findings_track.py`.

## Finding lines never read as a deny (`hooks/plf_stage.py` `_gate_catch` · `hooks/plf_judge.py` `_judge_fd` · `hooks/plf_stage.py` `_fd_emit` · `r["gc"]`/`r["fn"]`)
- Cause: `_flow` returned `bool(out)` on Pre, and every Pre output used to be a deny; a gate-catch note on the loop-back Pre would make `_main` skip `_none_clear`/`_commit_close` as if the call were refused.
- ⇒ `denied` is taken before `_fd_emit` merges the line; a note is sent once per item per run (`r["fn"]` keys `g|<title>` · `u|<title>` (unknown gate result) · `j|<title>|<id>`); the ledger row always carries `gc` (`{}` = no gate failed) and `sid`.
- ⚠Only a stage with a `gate` counts; an ungated review loop-back is not a gate catch. A background judge pass is still running at its Post, so it gets no line (the ledger `jd` at run end still files it). pi is not in `EMIT`: counted, nothing printed.
- ⚠Lines name stage, pipeline and rubric ids only — never tool input or report text. Test `tests/test_pl_flow_findings.py`.

## Harness: viewer-wide blocks never sit in a project's report (47b `hnGlobal` · 47d `hnRuntime` · 47f `hnSelfcheck`)
- Cause: `runtime` and `selfcheck` from `/api/harness` describe the viewer itself (`harness_plat.py` reads `arch_verify.ARCH_DIR` / `CODE_DIR`), yet were drawn inside each project's «What the gates caught» box as `.hnrun` cards, so switching project looked like nothing changed.
- ⇒ `hnGlobal` draws both under a labelled «Chouette viewer (all projects)» section after the project's blocks; runtime items are plain `.hnrti` rows. The self-check's per-project real-run counts (47f `hnSkReal`) stay inside `.hnrep`; «Hook overhead» (the one all-projects cost figure) carries «(all projects)».
- ⚠Never put Chouette-global data inside `.hnrep` (or any per-project block) without a global label, and never reuse `.hnrun` for it. Test `tests/test_harness_global_js.py`.

## Harness summary counts are filters: one «again» set, verdict by word (47b `hnTiles` · `HN_AGAIN` · `HN_TILE` · `HN_TRS` · 41b `.hnrepn.on`)
- Cause: the counts were tiles with a coloured top border and the cards had a red side stripe; a pressed rule with `border-color` beat the tile colour, and the stripe was the only «broke» signal.
- ⇒ The counts are one sentence of buttons; `.hnrepn.on` = underline only (no border, fill or box-shadow). `HN_AGAIN` (broke/refixed/reverted, mirrors `harness_trail.py` `again` + `reverted`) is the one source for the count, the `HN.tile` filter and the `.hnng` row class; the row's verdict colour comes from the `.stat-w.is-*` tone in `HN_TRS`, not a stripe.
- ⚠Never re-list those states elsewhere (the count and the rows drift apart), and never bring back `.hnrun.hnng`/`.hnrepn-*` border colours: R5 scans for them. Tests `test_harness_js.py` `test_again_cards_red` · `test_tiles_are_toggle_buttons` · `test_detemplate_r4_css.py`.
- ⚠`HN.tile` and `HN.cp` are never both set (each click clears the other; `hnGo` clears both), else the list can be empty with no pressed control to undo it.

- **A retry with [pl-model:] made earlier passes show a false «≠»** (48d `plModelMis`, 48b `plPrLt` `xo` · `plPass` `past`).
  - Cause: the hook keeps only the latest model override per stage, and the card compared every pass's agents with it.
  - ⇒ The default view compares only agents started in the current pass (from `p0` when earlier passes exist); a picked earlier pass under an override compares nothing.
  - ⚠Do not compare a past pass against `mo`: its expectation at that time is not recorded. Test `test_retry_with_model_override_marks_only_matching_pass`.

- **A pipeline result stayed old after the ledger was rewritten** (`pl_outcome._fstamp`, memo `_OC_MEMO`, also the alias stamp in `harness_person`).
  - Cause: the memo key had the ledger and alias mtime only; two writes in one clock tick (Windows, about 16 ms) with the same run ends gave the same key. Seen as a CI failure on Windows 3.12 (`0 != 30`), green on a re-run.
  - ⇒ The key holds `(mtime, size)` of both files.
  - ⚠Never key a cache on mtime alone. Test `test_same_mtime_rewrite_is_not_served_from_the_memo`.

- **A finished stage agent read «done · 0s»** (`pl_runs._ag_by_name`).
  - Cause: the CLI rewrites `agent-*.meta.json` each time the agent ends, so its mtime is the last end, not the start (★12-23: 75 of 84 agents).
  - ⇒ `b` = min(meta mtime, log birth time); run windows use `b`, and agents continued from an earlier run come from the stage's `ids`.
  - ⚠Keep `t0` = meta mtime: `arch_prov` reads it. ⚠Never use the first log record as the start (inherited, older).
  - ⚠A continued agent with no write since the stage start is not listed: it would count as a finished review (`_review_done`). Linux has no birth time and still shows the old value.
  - ⚠In the page data an agent's `t0` is the real start: to ask «did it work in this pass» also check `run` / `t1` (`plModelMis`, `plPass`), with no 5 s margin on `t1`, because an agent often ends just before the next pass opens. Test `test_latest_pass_compares_continued_agents`.

- **A complete or clean review report was sent back** (`plf_form._items` · `_full`).
  - Cause: «none» was matched at the start of a line only (`0`, «No findings.» refused, «None-check missing» accepted), a code fence ended the finding and its `- x` lines read as findings, and a `->` inside quoted code passed as the reason.
  - ⇒ `FORM_NONE` is a closed list on the whole line; a fence is quoted into the finding before it; the reason is searched outside quotes. After «none», a line counts only when it names file:line.
  - ⚠A report may sit whole inside one fence: a fence before the first heading hides nothing, and its closing mark is no quote. ⚠Of the sentences only «None in scope …» is a note; any other («None found under …») is refused on purpose, the message names `- none` (★12-28: 2 of 112 past reports).
  - A bare number on the heading is a count: it stands for one finding until a finding line follows. A label line («Excerpt:», closed list `FORM_LABEL`) right before a fence keeps the section open. Tests `tests/test_pl_flow_form.py`.

- **«Running N» left out open runs the dashboard counted** (48b `plOverview` · `plOvOpen`).
  - Cause: rows came from `plLiveProjs` only, which drops a run between stages (no tag, no `run` stage) and one whose pipeline file no known project owns.
  - ⇒ `plOvOpen` adds every `ovRuns(...).open` entry (49b, the dashboard's rule) that has no row yet, matched by name and project or session id; without a file it draws the run's recorded stages.
  - ⚠Do not loosen `plTagNames` / `plPrLive` / `plLiveProjs` for this: they also feed the tab dot, the project chips, Structure and `plProjSess`.
  - ⚠Resolve the project with `plHomes`, then `plAway`: the entry's own folder gives a run launched from elsewhere a second row. Tests `test_open_run_*` and `test_live_run_is_not_listed_twice` in `tests/test_pipeline_run.py`.
