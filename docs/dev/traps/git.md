# Traps — Branch tab, git and history

Conventions (entry shape, `★` `⚠` `⇒`, `§N`, `:NNNN`): [TRAPS.md](../TRAPS.md). Newest first within an area; new traps go at the top of their area.

## Branch tab, board, git and worktrees

- **`chouette_file_peers` must know a file by its real name, and never guess «clean»** (`agent_brief._spots`, `_uncommitted`).
  - Cause: `_edit_target` is None under `_BUILD_DIRS`, so a tracked, changed file in `build/` or `vendor/` read «not in git»; the edit index and git status hold resolved paths, so a path typed through a symlinked folder read «edited by 0 unit(s)».
  - ⇒ The root falls back to `_git_root`; listed by git = uncommitted, not listed in a build folder = null. Editors and state are also looked up under the realpath (folder resolved, and a symlink's target).
  - ⇒ The other way round too: the index keeps the spelling a session typed, so an edit made under a link name is looked up in `file_owner.real_index` (★2027-01-02: 8 of 1,600 paths edited in 30 days were link names).
    - Cause: two sessions editing one file, one through a link, gave no «Conflict» in Attention or the Changes rail, and Branches named one editor.
    - The review queue (`review._owned`) dropped a file edited through a linked file or subfolder, and listed one work tree twice when both names of the repo were used. ⇒ It reads `real_index()` too; items are keyed by the real root.
    - ⚠Look a file up in `real_index()` with `real_path()` of the repo root, never in `index()`: its keys are what each session typed. Tests `TestLinkNames`, `test_rail_owners.py`, `test_review.py` `LinkNames`.
  - ⚠A link that leaves the typed path's own repo is not followed: no git call, no editors of the target, state null.
  - ⚠Do not shrink `_BUILD_DIRS` for this: steps, review and conflicts use it. Letter case on macOS stays open (realpath keeps the typed case).
  - Tests `tests/test_agent_brief.py` `TestFileRealNames`.

- **A SHA-256 repo needs its own empty tree in `--attr-source`** (`git_filters.local`, `gitinfo.git_argv`, `gitinfo.empty_tree`).
  - Cause: the empty tree id was the SHA-1 one everywhere. ★2026-12-24, git 2.43.2, `git init --object-format=sha256`: `status`, `show`, `diff` and `blame` exit 128 «bad --attr-source or GIT_ATTR_SOURCE», so the row had no branch and no dirty count; patterns capped at 40 hex refused full 64-hex ids.
  - ⇒ `local(cwd)` reads `extensions.objectFormat` from the config files it already scans (no git process); `git_argv` swaps only the id, and the argv of a SHA-1 repo is unchanged. The unborn diff base (`work_base`, rail) comes from `empty_tree(cwd)`. Fields that take a full `%H` accept 4–64 hex.
  - ⚠Do not drop `--attr-source` as a fallback: the work tree's `.gitattributes` would then run the user's own filters.
  - ⚠The format is that of the nearest usable git dir (`_usable`, common dir `config`), not a union over the parent folders as for filter names: a SHA-1 repo inside a SHA-256 one (or the reverse) would die. A `.git` without a valid HEAD, `objects` and `refs` is skipped, as git does.
  - ⚠A new empty-tree use calls `empty_tree(cwd)`, never the constant. Tests `tests/test_git_sha256.py`.

- **Hover blame must not read a failed blame as «uncommitted»** (`chouette/structure_blame.py`, `/api/structure/blame`).
  - Cause: `_git_run_capped` returns no exit code, and a failed `git blame` prints nothing; an untracked or staged-new file fails with «no such path in HEAD»; `:(literal)` is not accepted as the blame path.
  - ⇒ Ranges must cover lines 1..n exactly, else `why: "git"`; status `A` skips blame (all lines work tree); blame takes the bare rel after `--`, `log -1` takes `:(literal)rel`.
  - ⚠`-c blame.ignoreRevsFile=` stays: a repo setting naming a missing file makes every blame fail. Clean filters do not run (`--attr-source` empty tree), same as the other reads.
  - ⚠Uncommitted lines are attributed per file (file history has no line ranges); a failed `log -1` gives `since: null` and the 7-day window, never «No recorded session».

- **File history must not trust a requested path or the file_owner tail** (`chouette/file_hist.py`, `/api/filehist/file`).
  - Cause: file_owner keeps 24 h from a 1 MB tail, so a restart or a long transcript lost older edits; a path from the query would reach git for any file on disk.
  - ⇒ Own 7-day store (DATA_DIR/file-hist, full reads from saved offsets, 256 MB per pass, `partial` until every file reached its end); `path` must be an exact store key (normpath), else 404; git gets `:(literal)<rel>`, wait=0, 3 s timeout, 60 s cache.
  - ⚠Records first, offsets second: a crash re-reads and the key (tool_use id + path; pi: sid|aid|t|p) drops repeats. Never key on the transcript file alone — a resumed session copies lines into a new file.
  - ⚠pi keys use the line's entry `id` (sid|id|lid|aid|p), not sid|aid|t|p: timestamps are whole seconds, so two same-second edits of one file read in different chunks or passes got one key and the second was dropped. A line with no `id` keeps the old key. Test `test_pi_same_second_edits_in_two_passes_both_kept`.
  - ⚠The Cmd+K list is cached 60 s, so a file can leave the 7-day store before its panel opens: `/api/filehist/file` 404 is «No edits in the last 7 days» (40e `st: 'gone'`), never «Could not load». Test `test_aged_out_404_reads_no_edits_not_could_not_load`.
  - ⚠«No edits in the last 7 days» was also the answer for a file changed only through Bash (★2027-01-02: 143 of 614 files committed here in 7 days were known, 475 with `bashEditDiff`).
    - ⇒ `chouette/file_bash.py` keeps the paths and times of `bashEditDiff` in memory and joins them by real path (a link may have another file name) for the two `/api/filehist` routes. A change names a session only when it is sure; else the reply has `maybe` (a time) and no session.
    - ⚠Not sure: `shared`, `unavailable`, a git verb that moves the tree, a command whose start is not known, another session's edit tool at work during the command (`write_repos.edit_clash`; an edit counts from its call to its result, since a slow one is called before the command and writes inside it; `structuredPatch` marks a successful result), another session's or agent's Bash change of that file at the same time (`_shared`, this history only).
    - ⚠After a restart everything is read again: an unknown path is 503 (40e `st: 'wait'`, «still being read») until the first full pass, never 404. Do not save these records to DATA_DIR/file-hist or hand them to another reader of `file_hist`. Test `tests/test_file_bash.py`.
  - ⚠A jump to a recent edit pins the Timeline cursor near the right edge, under the right-docked 640px panel: the panel closes when it covers `#tlcur`/`#tlcurp` (40e `fhCovers`), not only below 1280px. Test `test_wide_jump_closes_panel_when_it_covers_the_cursor`.
  - ⚠A git timeout, busy slot or error is `commits: null` (unknown), never `[]`. Inputs (old_string/new_string/content) are parsed and dropped; only an allow-listed tuple is stored. Test `tests/test_file_hist.py`.

- **Written roots must not edit the cached `repos` list** (`write_repos.merge_written`).
  - Cause: `gitinfo.session_repos` returns the list held in `_REPO_CACHE`; appending written roots to it in place grows the cache on every poll and leaks roots into later rows.
  - ⇒ `merge_written(repos, wr)` appends unseen roots to a copy; each `wrepos` entry is the `repos` string of the same realpath (the client compares strings, no realpath).
  - ⚠Never `repos.append`/`extend` a list returned by `session_repos` or `cwd_git`. An absent `wrepos` key means unknown; `[]` means the session wrote nothing. Test `tests/test_write_repos.py`.
  - ⚠Written roots widen the allow-list, so `_root_of` keeps `_PATH_RE`'s home-parent bound. An explicit target that is git-ignored in its repo does not link that repo (★an arch-map subagent writing ignored `~/.mailbox-mcp/arch/...` linked this repo and its 19 dirty files); a failed check still links.

- **Leaving the Board ends «Select» mode** (`web/js/88b-board.js` `brBoard(false)`).
  - Cause: `bdSelOn`/`bdSel`/`bdSelMenu` (88f) outlived the board, so ticks and «Relay ▾» came back when it reopened.
  - ⇒ `brBoard(false)` resets all three; `brBoard(true)` and the poll repaint (`brBoardPaint`) leave them alone.
  - ⚠Do not reset in `brBoardPaint` — a poll would drop the person's picks mid-selection. Test: `tests/test_close_resets_child_js.py`.

- ★**External CLI sessions never reached the Branches repo picker** (2026-11-16 · pi in a git repo on a feature branch was missing). Cause: `ext_rows`, `ext_rollout_rows` and `ext_presence._row` hard-coded `branch: ""`, `repos: []`, `git: ""` and no `wt`; `brRepos` (88) lists a cwd only with `branch`, plus `repos`.
  - ⇒ All three call `gitinfo.cwd_git(cwd, branch, fp)`: `git_branch` · `_git_state` · cwd root, plus for pi the session file (`plat_pi.path_ok`) through `session_repos`, whose `_tool_inputs` also reads pi `toolCall` edit/write `path` (relative ones joined to cwd) · `wt` by the shared `repos_wt` rule. No git fork for an empty or missing cwd. Tests `tests/test_ext_repos.py` · `tests/test_branch_repopick_js.py`.
  - ⚠A new external row builder must call `cwd_git` too, and every ext row (and demo `GEM_ROW` / `_nohook_row`) keeps the `wt` key. pi read/bash paths are not edits and stay out; only the path is kept, never arguments' content.
- ★**«Closes #N» in a dev commit closes an issue early or hits the wrong one** (2026-11-04). Cause: GitHub acts on closing keywords when the commit reaches `main`, and a Chouette to-do number written as `#64` names an unrelated issue.
  - ⇒ `.githooks/commit-msg` → `scripts/commit_msg_check.py check(msg, staged)`: closing keywords (`close[sd]`/`fix(e[sd])`/`resolve[sd]`, optional `:` and `owner/repo`) are allowed only when `CHANGELOG.md` is staged (the release commit); otherwise «use Refs #N». Comment lines (`#…`) are ignored as git does. The regex lives only there.
  - ⚠`commit -v` puts the diff after the scissors line `# --- >8 ---`; cut there first, or a staged `+Fixes #3` is refused. A message-only `--amend` of the release commit stages nothing ⇒ with an empty stage, HEAD's files (`diff-tree -r HEAD`) count. Test `tests/test_commit_msg_check.py`.
  - ⚠A hook file without the executable bit is skipped silently — `scripts/install-hooks.sh` re-runs `chmod +x .githooks/*`. ⚠`git commit --no-verify` bypasses it; the hook is a guard, not enforcement.
- ★**Diff window «Include untracked files» (`untr=1`) is opt-in and capped** (2026-10-17). Cause: the blanket untracked list once buried real changes under build/ and logs (08-25 decision).
  - ⇒ `git_diff(..., untr="1")` appends `_untracked_patch` for at most `DIFF_UNTR_MAX` = 40 status paths, only for scope `work` or `b:<sha>`; pref `chouette.dfUntr` (35c).
  - ⚠Each path still goes through `_untracked_patch` (literal pathspec · realpath inside root · no symlink · `ls-files --others` · 1 MB read cap). Keep the `git_rail` import lazy — git_rail imports git_view.
  - ⚠Secret-named files (`_secret_name`: `.env`/`.env.*` except example/sample/template, `*.pem .key .p12 .pfx`, `id_*` private keys, `.netrc .npmrc .pypirc`, `credentials(.json)`) are never read: one added hunk line «(contents hidden: secret file)». Cause: an untracked `.env` is often not ignored yet and was shown in full. Keep the `---`/`+++`/`@@` lines — without them the note renders as an unchanged row.
  - ⚠«Since session start» / «vs main / master» ask `view=rail&base=start|remote` once and load `b:<sha>`; no base back = «Uncommitted», never «All». A repo tab click re-asks — a baseline sha belongs to one repo.
- ★**Picker listed a repo the server refused («This repository is not in the list»)** (2026-10-15, 403 on `/api/branches`). Cause: the picker (`brRepos`) collects repos from every session row, while `_branch_ok` used `_allowed_cwds()`, which keeps one row per cwd and drops repos of earlier sessions in it ⇒ `_branch_ok` builds its set from every `sessions_rows()` row, like `git_diff`. ⚠The picker and the server gate must derive the repo set from the same rows; never gate repos through `_allowed_cwds()`. Test `tests/test_branch_allow_rows.py`.
- ★**Committed but unpushed files showed as «Conflict»** (2026-09-25, `base=remote`). Cause: the `git_rail` conflict check looked only at status presence, so committed files matched ⇒ `_status_tracked` (git_rail.py:244) makes only **uncommitted** files conflict candidates (same rule as file_owner.conflicts). ⚠Copy this rule into any new conflict check — never judge by status presence alone.
- ★**file_owner edit counts accumulated for life** (2026-09-25). Numbers never dropped as sessions aged, so «who edited most» was meaningless ⇒ `_FO_N` keeps edit timestamps (cap 500) and counts only within the `FO_KEEP_S` (24h) window (file_owner.py:137).
- ★**The viewer's `git status` rewrote the watched repo's `.git/index`** (2026-09-25 review; index mtime changed after a stat-only `touch` · unchanged with the flag). While writing it holds `index.lock`, so an agent's `git add`/`commit` can fail with «index.lock: File exists» ⇒ every git process runs with `gitinfo.git_env()` (`GIT_OPTIONAL_LOCKS=0`) — `_git_run` uses it, and direct spawns (structure · structure_snap) pass `env=git_env()`. ⚠New git calls use `_git_run` or add `env=git_env()`. Test `tests/test_git_optional_locks.py`.
- **`git diff` rewrites `.git/index` even with `GIT_OPTIONAL_LOCKS=0`** (★2026-12-23, git 2.43: index inode changed after a stat-only touch).
  - ⇒ `_git_run` and `_git_run_capped` give `git diff` a throwaway copy of the index (`git_filters.own_index`, `GIT_INDEX_FILE`) with the index's own mtime (git re-reads only files as new as the index). ⚠The repo controls that file: regular files up to `INDEX_MAX` only, else git reads the real one under its timeout; the folder comes from `rev-parse --absolute-git-dir`, not from a look at the files. Tests `tests/test_git_optional_locks.py`.
  - ⚠Not `-c diff.autoRefreshIndex=false`: `--raw` and `--name-only` then list every touched file, and a touched binary shows as changed everywhere. ⚠A new spawn of `git diff` against the work tree goes through these two functions.
- ★**A git slot miss is never cached** (2026-09-25 review). Polling `_git_state` waited 1.5 s per slot, so state() grew with the cwd count (10 ≈ 15 s), and the failure value `""` was cached 20 s, making chips look clean; warm-up overwrote a good cache with a «0 worktrees» result that had swallowed a `worktree list` timeout ⇒ `_git_state` uses `wait=0` and returns the previous value on a miss (no cache write) · `branch_graph` does not cache if any sub-call hit `TimeoutExpired` (`miss`) (warm = keep the previous entry; user request = answer once, uncached) · `_br_seen_note` file writes happen inside the lock. ⚠Even when the «extras» fallback `except Exception` swallows a timeout, record it in `miss`. Test `tests/test_git_slot_miss.py`.
- ★**Parallel work = copy only** (2026-09-24, `docs/PARALLEL-WORK.md`). Branch tab «＋ Parallel work» → `cd '<main>' && claude -w <name> --tmux`; a non-main worktree card with no session, «Cleanup cmd» → `git -C '<main>' worktree remove '<path>'` (89-branch-worktree `brPw*` · `brWrmHtml`, strings 06-i18n-f).
  - ⚠Only names matching `^[a-z0-9._-]+$` are copied (the pasted command is parsed by a shell). Paths always single-quoted via `brQ`. An existing worktree name or local branch `<name>`/`worktree-<name>` only warns.
  - ⚠No run endpoint, POST or `--force`. Uncommitted changes only warn; git is left to refuse. `tests/test_parallel_work.py` (node).
  - ⚠`setTheme`'s `full()` overwrites `#feed` with chat even on the branch tab (existing defect · if this form vanishes, this is why).
- ★**Parallel work = git-flow by default** (2026-09-24). Form kind (feature · bugfix · release · hotfix) + name → `git -C '<main>' worktree add '<main>.wt/<kind>-<name>' -b '<prefix><name>' '<base>' && cd … && claude`. Last option «claude -w (from HEAD)».
  - Server `chouette/git_view.py flow_parse` (one `git config --get-regexp '^gitflow\.'`, inside the `branch_graph` cache) → payload `flow`. develop = configured value or local `develop`, else null → form «no develop — branching from main».
  - Card ↑↓ base = `wt_base`: feature/bugfix → develop, release/hotfix → master (+PR «main · develop»), otherwise the main checkout's branch. ⚠If the base is not a **local** branch, the old rule applies (no fetch).
  - ⚠Names starting/ending with `.`, containing `..` or `.lock` are refused by git → blocked before copying. Tests `tests/test_gitflow.py` · `test_parallel_work.py`.
  - ★**develop/main only on a remote** (fresh clone): `flow_info` uses `for-each-ref refs/remotes/*/<name>` to take `origin/…` (else the first remote by name) as base (`devRemote` · `mstRemote`). PR targets are bare names (`develop` · `main`); commands add `--no-track`; form «no local branch — branching from remote {m}».
- ★**Branch tab «work unit» = worktree ↔ session** (2026-09-23 · Paseo 1:1 model). Server `_worktrees` (third git call in branch_graph) · session row `wt`=`_wt_of` (root · main · name) · `/api/git/wtfiles` (uncommitted, `_branch_ok`).
  - ⇒ Screen `brWtHtml` (sessions per worktree above the list) · `brWuHtml` (session+sub → `wkPopup`, recent commit → `brJump`, file → `loadDiff`) · sidebar chip `worktree: <name>` → `brWuJump`.
  - ⇒ «open all work logs» `brWuOpenAll` → `/work?…&lay=&more=cwd\ttid\n…` (1 · h2 · c3 · g4, max 4). ⚠Layout lives in memory only — never overwrite `mbWtLayout`.
  - ⚠Compare paths with `brNorm` — the server uses realpath (`/private/tmp`), session cwd may be `/tmp`. Matching is **longest prefix** — the main checkout contains `.claude/worktrees/*`.
  - ⚠Sessions sharing a cwd open as `sess:<cwd>|<sid>` (`brSessTid`). Poll hook `brWtTick` does not repaint while the mouse is over the pane (it swallows a click in progress).
  - ★**Work-unit signal line** (2026-09-24 · the layer that differs from Paseo). Server `chouette/git_wt.py` `wt_signals` (`wtSig` · `wtTok` · `wtStaleDays` on the branch_graph result, sharing the 20s cache) · screen `brWtMeta` · `brWtOrder` · `brWtAttn`.
    - Tokens = `byc` (5-min buckets keyed by sid · subagents already carry the parent sid) → `_sid_roots` (sessions() rows + `_WT_SID` memory) → `_wt_pick` longest prefix. Share % denominator = the whole current cycle (`quota_who` start).
    - Today = `_WT_DAY` copies byc buckets (byc keeps only ~5h) — 60s folder thread (started on first call). ⚠If coverage starts after midnight, show `~` (`dayPartial`).
    - Health = per worktree `status -uno` + `rev-list --left-right --count <main branch>...HEAD` (no fetch, first `WT_HEALTH_MAX`=12 only) · last commit = for-each-ref ts. Stale = 0 running sessions + `chg` older than `WT_STALE_DAYS` (7) days.
    - Sort = attention score → running sessions → recent activity. ⚠`wt_sort_key` (py, tested) and `brWtOrder` (js) are the same rule — never change one alone. Attention chip click → `cpGo`.
    - ⚠Use `sessions()` — `_allowed_cwds()` has one row per cwd, so other sids in the same cwd drop out.
    - ★Rows use the poll's `sessions_snapshot(WT_SNAP_S=60)` — calling directly costs 0.25–1s per miss (measured 09-24: miss 913→54ms · only the first call with no poll ~0.95s sync).
  - ★**Remote freshness** (2026-09-24; on a repo hosted on a private Git server, stale remote info went unnoticed). Server `remote_info` → `remote:[{name,host,local,fetchAt}]` · `fetchStaleH` (24) — reads files only (0 git calls, sharing the 20s cache).
    - fetchAt = max FETCH_HEAD mtime (common dir + `worktrees/*/`) · ⚠FETCH_HEAD is per-worktree. The common dir is resolved via the `.git` file → `commondir`. None → `null` = never fetched.
    - ⚠Only the host is sent (`user:token@` and path stripped; local paths `local:true`) — it appears on the page.
    - Screen: header «remote origin · last fetch N days ago» + copy «fetch cmd» (Chouette never fetches). Past 24h upstream ↑↓ fades (`brSgHtml` `.brsgo`) with the reference time in the tooltip.
    - ⚠The worktree card's ↑↓ vs base branch (`brWtMeta`) uses local refs and does not fade.
  - Timeline session-row name tooltip shows `worktree: <name> · <root>` (not for main) — `74-timeline.js` `tlWtOf` (SESS `wt`, cwd ⊂ root match · no server addition).
  - ★**Uncommitted file owner · conflict risk** (2026-09-24). `chouette/file_owner.py` incrementally scans Edit/Write/MultiEdit/NotebookEdit `file_path` in session + subagent transcripts (per-file offset, 10s TTL, 24h retention, first read last 1MB) → `/api/git/owners?cwd=` (git reuses `wt_files`).
    - Owner unit = (parent sid, aid) — aid is the subagent id or `main`. Live unit = session row not done + subagent still in row `sub` (reuses the bgtasks completion rule).
    - Screen: per-session sid8 chips in the file line `<em>` (`brWoHtml`, ended sessions faded) · an uncommitted file edited by 2+ live units within 30 min (`FO_CONFLICT_S`) gets ⚠.
    - attention `conflict` 85 pts (below question wait 90) — one signal on the last editor's row: within one session «conflict risk · N files · subagents a, b» (description ≤24 chars); across sessions «sessions a, b».
    - ★Sibling subagents count too (measured 09-24: all 16 co-edited files were agents of one session b12214b1). Main editing after an agent finished is not a conflict.
    - ⚠Edits via Bash (sed -i · > · heredoc) are invisible — guessing from command text is too loose to blame a session. Untracked (-uno) files excluded.
    - Cause: `wt_files` cut its list at 300 for the Branches panel, so `_dirty` took every later changed file for clean (★2026-12-31: file 350 of 400), in `chouette_file_peers` and in the conflict signal.
      - ⇒ `wt_files` returns the whole list; only the route `_g_wtfiles` cuts to `WT_FILES_MAX`. ⚠Never cut a list another module looks a file up in.
      - ⚠`uncommitted: null` = no answer, not «outside git»: `brief_file` sends `git` for that, and a repo no session touched is refused by `_branch_ok`.
    - ⚠Tests swap `attention._conflicts` — otherwise attention() reads live transcripts.
- ★**Module global `_LOG_FMT` was defined twice; the later one (branch graph) overwrote the earlier (diff)** (2026-09-23). The diff screen's unpushed/pushed lists were always empty (git `ambiguous argument`).
  - ⇒ Graph side renamed `_BR_LOG_FMT`. ⚠In a single file nobody catches global name clashes — check a new global with `grep -n "^name ="` first.
- ★**In the branch panel the current branch is marked by name colour, weight and a `HEAD` tag** (2026-09-23).
  - Previously only the `L` badge colour (`brh`) differed; one 10px badge was invisible in a 43-branch list. ⇒ Row gets `.hd` + `<span class=brhd>HEAD</span>`.
  - ⚠Local/remote is a separate distinction — graph: filled chip (local) / outline only (remote); panel: `L`/`R` badges. Never merge the three into one colour.
- ★**Branch list = folder tree** (2026-09-23, SourceTree style). `brTreeModel`→`brTreeHtml` (groups «local» · «remote <remote>», folders by `/`) · `brTreeSet` · `brTreeKey` (Enter · ←→↑↓).
  - ★With default expansion keyed only on 7 days, a repo with only old branches (44 branches, all 14+ days) showed closed folders plus one `L+R main` line and read as «remote only · no branches» (2026-09-23). ⇒ A group with no hot folder opens its first-level folders (`auto`) · `tests/test_branch_tree.py`.
  - Default expansion: folders containing HEAD, a worktree or activity within 7 days. User expansion in `localStorage['chouette.brtree.'+repo]`; merge (`L+R` badge, default ON) in `chouette.brmerge`.
  - ⚠The list is rebuilt inside `brPanBody` every time (not the old `brPanList` string cache) — the polling repaint (`brPanPaint`) carries scroll and focus over.
- ★**Branch graph (`br` tab) lanes are bounded by «one lane = one awaited sha»** (2026-09-23).
  - The pure function `brLanes()` stores **exactly one** awaited sha per lane in `act[j]` ⇒ two commits can never share a lane at the same point. Only the first parent inherits the lane; second and later parents (merges) open new lanes — measured 80 commits · 28 merges → 3 lanes; 12 concurrent branches → 2.
  - ★Update (2026-09-23): several lanes may await **the same first parent** ⇒ forks bend only on the row just above the parent, merges only on the row just below the merge (edge `lane/via/plane`). Long diagonals are gone; a large repo's lanes went 6→8.
  - Drawing: lane cap 14 (`CAP`) · line 2px · dot r4.8 · merge = hollow ring · HEAD gold ring. Hover (`brHl`) marks only the first-parent path `.hl`, the rest `.dim` — class changes only (no relayout).
  - ⚠`var()` does not work in SVG presentation attributes (`stroke=`) — put tone variables in `style`.
  - ⚠**Overlap between lines converging on the same parent is not a violation** (a join has one vertex). Without this exception the overlap check fails valid graphs — 3 false positives at first.
  - ⚠When `detached`, `head` is a **7-char sha**, not a branch name ⇒ never match chips on `name === head` (`hdName` stays empty). `origin/HEAD` is removed by the server; draw as if absent.
  - ⚠**No polling** — only on tab open and `↻`. Only when `SESS` is empty right after boot and the repo picker is empty does it retry **once** after 1.2 s (`brRetry`). 403 (outside the list) · 400 (missing path) also read the body and show the reason in one line.
- ★**Branch tab commit detail swaps the right panel** (2026-09-23).
  - Cause: row click only set `.on` (15% background · faint border); a branch tip beyond 80 commits only showed a toast.
  - ⇒ `/api/git/commit?repo&sha[&path]` → `git_commit()`. Rows, branches and parent links all go `brJump→brOpen`, also beyond 80. Esc · `←` closes.
  - ⚠No inline expansion — a row height off `BR_RH` misaligns the SVG lanes. Only the panel repaints via `brPanPaint()`.
  - ⚠`path` goes to git only when it is in that commit's numstat list. sha is hex 4-64, repo via `_branch_ok`.
  - ⚠The selection's left bar is a `box-shadow` — the `?ui=next` twin CSS changes only bg/border/outline colours, so it stays visible regardless of tone.
- ★**Never define a function with the same name twice — `_git_root`** (2026-09-21). Two versions existed at `:1472` and `:1621`,
  and in Python **the later one wins** — editing the earlier one does nothing.
  ⇒ Removed the earlier one (`.git` directory only · 8 levels up · `_ROOT_CACHE`). The live one accepts
  worktrees (`.git` is a file) and has no climb limit. ⚠Before editing, count definitions with `grep -n "^def name"`.
- ★**A git-root miss is cached for 30 s, never forever and never not at all — `gitinfo._git_root` · `ident._proj_root`**
  Cause: a miss cached forever hid a later `git init`/clone above the cwd until restart (Branches picker, project name);
  an uncached miss walked the fs per row on every poll (`_proj_root` ~42 call sites, `cwd_git` per external row).
  ⇒ Hits stay in `_GITROOT`/`_PROJ_ROOT` (no TTL); a miss goes to `_GITROOT_MISS`/`_PROJ_MISS` stamped with a
  30 s monotonic bucket (`GITROOT_MISS_TTL`/`PROJ_MISS_TTL`). `tests/test_gitinfo_root_symlink.py` · `tests/test_proj_root.py`.
  ⚠Do not drop either miss cache, and do not make it permanent.
- ★**A late `git init` reached an idle session's row after 229.9 s, not 30 s — `session_repos` cache hit · `brPoll`**
  Cause: a hit on unchanged transcript mtime returned cached roots without re-asking `_git_root(cwd)`; an open Branches tab retried «No git repository» only once.
  ⇒ A hit whose cached own root is empty re-asks `_git_root(cwd)` and puts it first; `brPoll` calls `loadBr` while `brRepo` is empty. `tests/test_session_repos_late_init.py` · `tests/test_branch_poll_js.py`.
  ⚠Do not change `GIT_NOREPO_TTL` (300 s) for this, and do not let `brPoll` fetch once a repo is chosen.
- ★**Session repo roots dedupe by realpath in `session_repos` only (`_drop_same`)**
  ⚠Not in `_git_root`/`ident._git_walk` — callers rely on symlink-prefixed paths; the kept string is the cwd's spelling.
- ★**`pi_abs_path` joins a relative path to any absolute cwd**
  ⚠The home filter stays in `_rel_paths` (repo allow-list), not in file ownership.
- ★**`_tool_inputs` sorts a pi path as absolute by `/`·`~` or `os.path.isabs`**
  ⚠Prefix-only put a Windows `C:\...` path in the cwd-relative slot (★CI windows 3.9/3.12 `test_subagent_child_paths_reach_tool_inputs` red on 2b3ea7cd). Keep `isabs`.
- ★**Session git marks take a single `status --branch` — `_git_state()` (`chouette/gitinfo.py`)**
  (2026-09-21 · found while measuring `_ps_snap()` above). Each session called `status --porcelain -uno` and
  `rev-list --count @{u}..HEAD` separately: **12 forks per refresh** (6 sessions × 2).
  ⇒ ①The unpushed count is already in the `--branch` header `## main...origin/main [ahead 3, behind 1]`, one call.
  ②`returncode != 0` (not a repo) is remembered long via `GIT_NOREPO_TTL=300`. Measured 12→6; normal 20 s cycle **12→5**
  (⚠`.mailbox-mcp` itself is not a repo). Same 6 repos measured directly 99ms → **51ms**.
  - ⚠**Do not touch the mark formula** — `↑ahead ~dirty`. It shipped after confirming **identical output in 16 cases**: ahead · ahead+behind · no upstream · detached ·
    worktree (`.git` is a file) · bare · non-repo.
  - ⚠Forget to drop the `--branch` header (the **first line**, starting `##`) from the dirty count and every repo shows `~1`.

## History and retro tabs

- ★**History row = session title + branch** (2026-09-24; an id alone cannot tell sessions apart). Titles come only from Claude Code records — `custom-title` (/rename) > `ai-title` (/resume auto title), latest of each. Branch = latest `gitBranch` (excluding `HEAD`). id goes in the tooltip; no title → id as before.
  - The token index scan (`usage._uidx_meta`) picks them up in the same pass and stores entry `tc` · `ti` · `br`. Old caches (no `tv`) read only the last 2MB once (`_uidx_meta_probe`). Cold 560MB 1.27 → 1.53s.
  - ⚠**Never use the first user prompt as a fallback title** — conversation text would reach the page (metadata-only rule). No title → id.
  - ⚠`gitBranch` is searched only in the first/last 4KB of a line (measured 143k lines, all within · full find is +46%). Test `tests/test_hist_title.py`.
- ★**«Insights» (retro) tab** (2026-09-23 · `retro`) — server `chouette/retro.py` `retro(days)` → `GET /api/retro?days=7|30` · screen `web/js/86-retro.js` + `web/css/87-retro.css`.
  - Failure trend (stacked bars per day/kind + frequent signatures + `toolStats` failing tools) · weekly summary (weeks start Monday) · tokens per commit (per project).
  - Sources: tokens/sessions = `history(days)` · failures = `_fail_events()` (graded there — never regrade) · commits = one `git log --branches --no-merges -- .` per project (shortest cwd).
  - Measured (module load): cold 7 days 1.65s · 30 days 2.76s · warm 0ms (120 s cache, one lock prevents duplicate aggregation). Not attached to `state()`.
  - ★**30-day failures under-counted** (2026-09-24). Cause: the failure scan's file cap (main 60 · sub 400) read only 453 of 1,030 files in the 30-day window (08-28 7 → actually 50 · 09-01 23 → 116).
    - ⇒ `retro()` uses `_fail_events(h, capped=False)` — every file with mtime in the window. The failure tab and alerts keep the cap. Per-file offset accumulation (`_FAIL_OFF`) is the cache; no extra cache.
    - Measured: 30 days cold 5.82s (~4.6s with the cap) · warm 0.15s. 0 files reached the per-file `FAIL_KEEP` 4000, so no «partial» marker.
    - ⚠Never use `capped=False` in the failure tab or `_fail_loop` — that is the 2.5s poll path. `toolStats` counts since server start.
  - ★**Range-switch loading indicator** (2026-09-24). Cause: for the ~3s of a 7↔30 switch the old range's charts stayed, with only a faint «reading…» by the tab.
    - ⇒ While `retroBusy`, the body becomes a `.strload` box (same pattern as branch/structure tabs) and the pressed range button (`retroWant`) lights.
  - ★**Width fixed at 980px** (2026-09-24). Cause: `.rtw{max-width:980px}` dated from the right session column; with the drawer closed at 1440, ~430px on the right was empty.
    - ⇒ Full width + `.rtg.split2` two columns (failure trend | failing tools · weekly summary | tokens per commit). Split via **container query** `@container (min-width:1100px)` — one column when a pinned column shrinks `#feed`.
    - ⚠Do not switch to a viewport media query — pinned at 1440, feed 908px would go two-column and squash tables. `.brd` is one line + ellipsis (360px) + title.
    - Measured: 1440 closed two-column 750/625 · 1280 two-column 663/553 · 1000 and pinned (1440/1280) one column · horizontal overflow 0.
    - The token tab had the same cause (`.brep{max-width:1080px;margin:0 auto}`) ⇒ full width + `.bsp.on` two columns (composition · model | project · subagents · price table | compaction window), same container query 1100px. The branch tab (`br`) was already full width.
  - ★**«Activity by hour» is capped by bysrc retention** (2026-10-14 · `otel._otel_src_heat`, `rtHeat`). Source = `otel-bysrc` 5-min buckets, kept `OTEL_SRC_KEEP` = 8 days.
    - ⇒ A 30-day view holds at most 8 days; the header names the collection start via `rtPer(r, max(from, since))`.
    - ⚠Do not read it as a 30-day pattern, and do not widen retention just for this card — the file grows with every bucket.
  - ★**Per-account OTel cards** (2026-10-15 · `chouette/otel_acct.py`, `retro(days, acct, key)`). Account = `claude_roots._acct_rec(sid)` (SessionStart record) → label; primary = key `""`. Only the label is stored — never email, account uuid or config path.
    - ⚠No record (sessions started before the hook, or no `session.id`) = unknown: not stored, counts only under All (`_otel_stat.acctUnk`). Do not fall back to `acct_of(sid, None)` — it returns the primary silently.
    - ⚠Keys are labels: renaming an extra account orphans its history under the old label (no back-fill, no migration).
    - ⚠«Tools failing most» (`tools`, memory since server start) stays All under a pick — it has no per-day or per-account source.
    - ⚠Records before `acctSince` have no account, so a pick under-counts those days; the screen says so in one line. `since` is per account (first add); old files fall back to the top-level `since`.
    - ⚠Lock order is fixed: `otel._otel_lock` → `otel_acct._oa_lock` (adds run under `_otel_lock`). otel_acct must never take `_otel_lock` — the reverse order deadlocks.
    - Unknown sids are memoised for `OA_MISS_S` (60 s), then retried, so a new session resolves once its SessionStart record appears.
  - ⚠A sha found in two projects (worktree · subfolder) counts once in day/week totals, once per project row. Not git = `commits:null` → «—».
- ★**«More» raises the day count only after a successful load** (2026-09-23).
  - `loadHist(force, want)` — raising `histDays` first makes only the header say "last 90 days" over a stale `HIST`. ⚠While `histBusy` it returns `false` and the caller reports via `note()` (previously the click was silently dropped).
- ★**The «History» tab is drawn from `usage-index.json`** (2026-09-23 · common ADE feature — Conductor Archive · Codex task history).
  - The list (`sessions()`) cuts at `max_age_h=12`, so **ended sessions older than 12 hours vanish entirely** — `history()` (`/api/history?days=N`) covers the rest. Folded by date × session, 60 s cache (measured cold 0.07 s · 7 days 32 rows).
  - ⚠Do not write a new scanner — that index already holds hourly buckets for every transcript (incremental 0.05 s).
  - ⚠Resolution is **hourly** — minute-level start/end is not in this source. So duration is `hours` (number of active hours).
  - ⚠External CLI sessions are not loaded from `ext-sessions.json` (pruned at 24h). ★Since 2026-09-24 Gemini is loaded from its own chat files (`ext.gemini_chats`, (size, mtime) cache · time · id · model · tokens only) as a **separate `gm` block** per date — project = `tmp/<dir>/.project_root`, else `projectHash`=sha256(path) reverse-mapped via `projects.json` keys. Gemini stores no title, so the id is shown.
    - ⚠Never mix `gm` into Claude `rows`/totals — `retro()` sums those rows as-is. Only the screen (85-history) interleaves them by end time.
  - ⚠Some paths cannot be recovered from the slug (`.` also becomes `-`) ⇒ `_cwd_probe()` extracts **only the `cwd` field** from the transcript. Conversation is not read.
- ★**Clicking a history row expands the session's work units (main + subagents); clicking an item opens the `/work` popup** (2026-09-24).
  - Source `history_units(sid)` (`/api/history/units?sid=`, `chouette/history.py`, 30 s cache): tokens = usage index, times = file create/modify times, kind/description = `subagents/*.meta.json`, tool count = `_agent_tools` (incremental cache).
  - Main session length = `histActive(hours)` → «active about N h» (09-24, previously «N hour slots»). ⚠The source is hourly buckets, so minutes are impossible — keep «about».
  - ⚠The main page is **metadata only** — content appears only in the existing `/work` popup (`wkPopup`). The main transcript is not read, so its tool count is `None` (no estimating).
  - Ended sessions: `session_work`/`agent_work` allow a cwd outside the list via `_past_row(cwd, sid)` (only when the transcript is under the `_slug(cwd)` folder). Agent tid is `<toolUseId>|<sid>` → `workUrl` passes `&sid=`.
  - ⚠Requests without a sid still allow only the on-screen list — never widen the allow range to cwd alone.

## Leaks in pushed history (`.githooks/pre-push` → `scripts/leakscan.py --pre-push`)
- Cause: pre-commit scans only the working tree; a secret added then removed inside the pushed range, a `--no-verify` commit, a commit message or a private author e-mail reached the remote unchecked.
- Fix: pre-push reruns the tree scan, then scans each outgoing commit (`rev-list` from the pre-push stdin; new ref = `--not --remotes`): added lines of shipped files (`.distignore` via `check-ignore --no-index`), message, `%ae`/`%ce`.
- ★2026-11-05: full history (573 commits) gives 28 `ident` hits, all private project words in commit messages already on origin/dev; future pushes scan only outgoing commits.
- ⇒ Private repo/org names that no git identity yields: `git config --local --add leakscan.ident <word>` (one value per word, kept out of tracked files; `config_words`).
- ⚠`git push --no-verify` bypasses it; a hit means fix the commit before pushing, not add `leakscan: allow` to a message.

## Worktree gitdir match on Windows (`gitinfo._wt_split`)
- Cause: `_wt_main` searched the literal `/.git/worktrees/` in a `realpath` result; Windows realpath uses backslashes, so every worktree read as "not a worktree" (harness evidence 400, `git_view._repo_ok` refused worktrees).
- ⇒ `_wt_split(g, pm=os.path)` builds the marker from `pm.sep`; test `tests/test_wt_split_sep.py` runs it with `ntpath`.
- ⚠Never hard-code `/` when matching a `realpath`/`abspath` result; build it from `os.sep`/`os.path.join`.

## Session branch chip from a stale transcript (`gitinfo.git_branch`)
- Cause: the row took `gitBranch` from the transcript; Claude Code keeps an isolation worktree's `worktree-agent-<id>` there after the session is back in the main checkout, so the chip paired main's live `↑1 ~2` with another branch's name.
- ⇒ `git_branch(cwd, fallback)` reads the branch from the `## ` header of the same cached `status --branch` call (no extra fork); the transcript value is used only when git never answered. Test `tests/test_git_branch_live.py`.
- ⚠A detached HEAD returns "", never the transcript name.

## CI wait hint after a push (`scripts/ci_push_hook.py`)
- Cause: the hint was built from the raw push command: the branch went unquoted into a shell line the session runs (git ref names allow `$(...)` and backticks), `-o ci.skip origin dev` read «origin» as the branch, `:old` (delete) asked for a CI wait, and `cd /other && git push` resolved the sha in the event cwd.
- ⇒ `shlex.quote(branch)` in the suggested command; values of `-o`/`--push-option`/`--repo`/`--receive-pack`/`--exec` are skipped; a refspec starting with `:` is no branch push; `pushed_dir` follows `git -C d` or the last `cd d` before the push and gives no hint when that toplevel is not this repo.
- ⚠Never return None for every `cd`/`-C` push: `cd <this repo> && git push` is the common shape and must still hint. `tests/test_ci_push_hook.py`.
- ⇒ Shell forms the dir must follow like the shell: `+:old` is a delete too; a relative `-C` joins the earlier `cd`; a `cd` in a subshell closed before the push is ignored; `$VAR` is expanded; bare `cd` = home. ★Before, each of these dropped the hint for a push of this repo (or asked for a deleted branch).
- Cause: separators were searched in the raw command, so `git commit -m "fix; cd /x" && git push` read as a push run in /x; a backtick in the branch name ended the single-backtick code span and cut the command the session runs.
- ⇒ Patterns are matched on `_mask` (quoted and escaped characters replaced, same length) and words taken from the raw text at the same offsets; `_code` fences with one backtick more than the longest run inside.
- ⚠Never search the raw text again or shorten the mask: the offsets only line up while both strings have the same length.
- Cause: `git push ... | tail` exits 0 when the push fails (status of the last command), so `is_error` stayed false and the session was sent to wait on CI for a commit that never left.
- ⇒ git's own failure lines in stdout/stderr (`error: ` · `fatal: ` · `! [rejected]` · `! [remote rejected]`) also mean no hint.
- Cause: `^v\d` read branches like `v2-redesign` as tags, an auto-backgrounded push (`backgroundTaskId`, no result yet) was announced as pushed, and `git push origin a b` hinted only `a`.
- ⇒ A tag is version-shaped (`^v\d+\.\d+`); `backgroundTaskId` means no hint; `pushed_branches` returns every branch and each gets its own hint line.
- ⚠Match the `error: ` prefix only: a localized git keeps it but translates «failed to push» (★a ko-locale push refused by the pre-push leak scan was announced as «Pushed»).
- ⚠Do not drop the `is_error` check for this: a push that fails before printing (killed, timeout) has only the status.

## A stash showed as commits (`file_hist._commits` · `commit_link._cl_log` · `git.branch_graph`)
- Cause: `git log --all` walks `refs/stash` too, so one stash added its «WIP on …», «index on …» and untracked-files commits to file history and the Branches graph.
- ⇒ `--exclude=refs/stash --all`, in this order: `--exclude` applies only to the `--all` after it.
- ⚠Do not replace `--all` with `--branches --remotes HEAD`: commits held by a tag alone vanish, and `HEAD` fails on an unborn branch.

## A forked session owned its parent's edits (`file_hist_scan._cc_line` · `file_owner._edits`)
- Cause: a forked session's transcript starts with copies of its parent's lines. File history reads the newest file first and keeps one record per tool_use id, so after a cold scan the parent's edits belonged to the fork; `file_owner` listed both sessions as editors of one file (a false conflict).
- ⇒ Skip lines with `forkedFrom`; the parent's own transcript still holds them (★2026-12-29: 3,016 transcripts, 2 copied edits, both marked).
- ⚠Do not rely on the tool_use id alone: it stops double counting, not the wrong owner.

## Overview «N files» counts (`file_hist.files_list` `by_sid`)
- Cause: `files` is cut at `FH_LIST_MAX` rows, so a per-session count taken from that list undercounts a session whose files fell past the cut.
- ⇒ `by_sid` counts distinct files per sid over every in-window record before the cut (subagent edits under the parent sid, empty sids skipped).
- ⚠Only Claude Code and pi edits are recorded: a Codex/Gemini/Cursor/Copilot row has no `by_sid` entry, which means unknown, never «0 files».

## «Changes» worktree groups (`session_changes._groups`)
- Cause: a main checkout nobody edited has no file-history records, so it is never a project — yet its worktrees must still nest under one row named after it.
- ⇒ The group key is derived from recorded worktrees only (`git_wt.main_of` of a recorded root, realpath-matched, ≥ 2 members); a main without records answers `?root=` only as that key, with no git call and no repo entry of its own.
- ⚠Never take the main path from the request or add it to the `/api/git/diff` allow-list: the request only picks a key the records produced.

## Branch operations (`git_write`, feature `gitops`)
- **`git worktree list` names the git dir as the main work folder** in a submodule or a `--separate-git-dir` checkout (`git_wtlist`, ★git 2.43.2).
  - Cause: git only strips a trailing `/.git` from the common dir, so every operation was refused there and the card showed the internal folder.
  - ⇒ `_main_dir` replaces that entry with the checkout whose own `.git` file names this git dir; if none is provable the entry is left out and `held` keeps its branch. The write lock is per common git dir (inode), so all work folders share it.
  - ⚠Never trust `core.worktree` alone: a repo's config could name any folder, and a confirmed switch would write there.
  - ⚠Never return an entry with path `""`: every folder starts with it. ⚠A timed-out config read is unknown, never «unset».
  - ⚠Read the key with `--git-dir=<git dir>`: `--local` from a linked tree misses it after `git sparse-checkout` (moved to `config.worktree`), and `-C <git dir>` under `safe.bareRepository=explicit` skips the repo config, so a set key reads as unset (exit 1).
- ⚠Compare folders with `_same` (`samefile`), never as strings: on a case-insensitive disk git keeps the old spelling after a rename (`sub` → `SUB`, ★2026-12-24), so a live session there was missed and `switch` ran. A gone folder is no match; any other error is busy.
- Cause: a copied `--separate-git-dir` checkout keeps the `.git` file of its original, so both folders share one HEAD; liveness compared folders only and a `switch` in the copy moved the original's HEAD under its live session (★2026-12-29).
  - ⇒ `_live_in` also counts a session whose folder uses the same git dir (`_uses`); an unreadable `.git` is busy.
  - ⚠Do not refuse the copy in `_main_dir` instead: with `core.worktree` unset nothing tells it from the original.
- Cause: `git worktree add -f` puts one branch in two folders; merge, pull, rebase and rebase abort move the shared ref, so HEAD of the other folder moved under its live session (★2026-12-29).
  - ⇒ `_peers` adds every other folder on that branch (`_branches`: checked-out ref, or `head-name` in a rebase, where HEAD is detached) and every linked git dir without a folder in the list (moved with `mv`: «prunable», or still listed when locked; a gone locked folder must not read as unknown). A list at `WT_MAX` or an unreadable HEAD is unknown = busy.
  - ⚠Compare branches without letter case: on a case-insensitive disk `Main` and `main` are one ref file. ⚠Switch, stash and `merge --abort` do not move the branch: do not add them.
  - ⚠But every work folder shares one stash list: a `pop` took the entry another session had pushed after the preview (★2026-12-29). ⇒ The token of a pop holds the sha of `refs/stash`; a new top is 409 `moved`.
- Cause: git compares branch names exactly, also in `packed-refs`, while a case-insensitive disk has one loose file for `s2` and `S2`: creating `S2` moved a session on `s2`, and deleting `side` removed the branch of one on `Side` (★2026-12-29).
  - ⇒ Where `<common dir>/head` exists (`_one_case`), a new name is compared with all of `refs/heads` and a deleted one with the checked-out names, without letter case. ⚠On other disks the two are separate branches: keep the exact compare.
- Cause: liveness took the session's top level from `_wt_of`, which stops at an empty or broken `.git` that git walks past, and climbs a symlinked cwd by its name.
  - ⇒ `gitinfo.git_tops` lists each folder holding a `.git` up to the first usable one, for the path and its realpath. Usable (★git 2.43.2): `HEAD` = `ref: refs/…` or a sha, plus `objects` and `refs` (in the `commondir` if there is one); a `.git` file must name such a folder.
  - ⚠Never use it for an allow-list, and do not make `_git_walk` do this: both would open more folders to diff and structure.
- Cause: before the first session list `sessions_rows()` is `[]`, and `live_cwds()` leaves out processes bound to a session id, so for up to 40 s after a start every folder counted as free (★2026-12-29).
  - ⇒ `_live_in` takes `sessions_cached()` and treats «not fresh» as unknown; `_unlisted` adds the folders where the running sessions known by id work now (the list can be older than the session). Both live in `live_dirs`; `srcedit` shares `_unlisted` and has its own `_live_in` (path overlap).
  - ⚠Never decide «free» from `sessions_rows()` or from empty `live_cwds()` paths alone.
- Cause: the guards read the poll's liveness: a `ps` that exits 1 without output counted as «no process», a list up to 2 s old missed a session started after the preview, and a cwd kept per pid for 60 s missed a folder moved with `mv` or `git worktree move` (★2026-12-29).
  - ⇒ `_ps_snap` raises on a non-zero exit or no rows. The guards call `live.live_cwds_now`: `ps` and `lsof` run in that call, and a failure or a running claude without a known cwd is unknown. ⚠Never give a guard `live_cwds()`: it answers a failed lookup with the last value for 30 s.
  - ⚠After that call read `live.guard_seen()`, never `_live_sids`, `_live_pid_cwd` or `agent_view()`: a poll that began earlier may publish an older list in between, and the raw view is empty while `claude agents` is unknown (★reproduced 2026-12-30).
  - ⚠A `claude -c` process stands for a session only when that session cannot be located otherwise: matched for every id, a parked `claude -c` kept its folder busy until it was closed.
  - ⚠A process of another user has no readable cwd (`os.kill` = EPERM): count it and every folder is busy for good. ⚠Do not add every claude process either: a parked terminal or the spawner of a job is no session.
  - ⚠Off macOS there is no `ps`/`lsof`: a moved folder is seen only as far as `claude agents` updates its own cwd, and a list that no longer matches the session registry is unknown. Rows of other CLIs give only the cwd they recorded.
- Cause: `sessions()` stops at 40 rows; past that a running session lost its row and with it `repos`, so the repo it edited outside its cwd counted as free (★2026-12-29).
  - ⇒ A transcript whose id is `sid_alive` keeps its row past the cap.
- Cause: a row's `repos` climbs each path as typed, so a session in A that wrote into B through a symlink (`A/lib -> B/src`) left B free for both guards (★2027-01-02: 9 of 1,603 paths edited in 30 days went through a link, none into another repo).
  - ⇒ The write scan also keeps the git root of each target's realpath, and `write_repos.linked_row` puts those that `repos` lacks on the row as `lrepos`, which only `live_dirs._row_in` and `srcedit._row_in` read.
  - ⚠Never add them to `repos`, `wrepos` or `crepos`, and do not make `_git_root` follow links: `repos` is the allow-list for diff, branches and structure, so a link would open a folder to view. Test `tests/test_linked_repos.py`.
  - ⚠Open: a path is resolved once, when its line is scanned; one command that makes a link and writes through it can be scanned before the link exists, and that repo stays free.
- ⚠A `commondir` file inside a repo's own `.git` makes git write another repo's refs: a `merge` moved its branch (★2026-12-24). ⇒ `_one_repo` refuses unless the requested repo and the work folder have the same common git dir.
- Cause: `git worktree list` prints a linked folder as it was spelled at `worktree add`; after a rename in letter case only, its card and token share found no session.
  - ⇒ `ident._disk_name` takes the on-disk name (macOS `F_GETPATH`; Windows `realpath` already returns it) in `_worktrees`, `_wt_of` and `git_write._folder` alike: with only one of them, a request under the old name was refused. ⚠The folder's own spelling wins, never a lowercase compare: two folders may differ only in case on a case-sensitive disk.
- Cause: the poll skipped the pane while commit details were open, so an ended session still left «Ask the session».
  - ⇒ `brOpsDetStale` compares only the operation rows and repaints on a change. ⚠Never compare the whole details html there: the relative times change and a repaint drops the text selection.
- ⚠`brMsg(400)` is written for reading a repo («Unreadable path»); a refused operation goes through `brOpsErr`.
- Cause: writes run with `GIT_WRITE_OPTS`, not `GIT_SAFE_OPTS` — `--attr-source=<empty tree>` would make checkout/merge ignore the repo's `.gitattributes` (eol). Filter/merge drivers stay off because the repo-local config gate refuses any key that runs a program.
- ⇒ Every write goes `git_ops.build()` → op checks → token → `_final_argv` (prefix equal to `git_write_argv(dir, [])`, tail through `deny()`) → `_spawn`. Liveness `None` (no rows, no process list) is busy.
- ⚠`abort` kind `stashpop` (`reset --merge`) is allowed only after Chouette's own conflicting `stash pop` on a clean tree (`_POP_CONFLICT`, in memory): after a restart the person resolves it in the session.
- ⚠`core.hooksPath`/`core.fsmonitor` are not in the gate: the `-c` overrides already neutralise them, and refusing them would block every husky repo.
- ⚠Signing would run a program from any config level (`gpg.program`, `gpg.ssh.defaultKeyCommand`): `GIT_WRITE_OPTS` pins `tag.gpgSign=false`/`commit.gpgSign=false`, and the gate also refuses every repo-local `gpg.*program|command` key.
- ⚠Push to a local path or `file://` runs the target repo's hooks: the resolved `remote get-url --push` must be a network URL (`git_ops.push_url_ok`), and push argv adds `-c protocol.file.allow=never`.
- ⚠Repo-local `core.worktree` (`.git/config` or `config.worktree`) moves the checkout target while `worktree list` still prints the repo folder: a confirmed switch wrote into another folder. ⇒ `_own_tree` refuses work-folder ops unless `rev-parse --is-inside-work-tree --show-prefix` says the folder is the top. Not in `_EXEC_KEYS`: every submodule sets the key.
- Cause: the confirm preview was shlex-quoted (`git -C 'C:\…'`); cmd.exe keeps single quotes, so a preview pasted into cmd failed.
- ⇒ `git_ops.display` uses `subprocess.list2cmdline` on Windows (double quotes only where needed); POSIX keeps shlex quoting. Display only — nothing runs through a shell.

## Half-read git answers (`structure_snap._struct_git_tree`, `git_view`, `session_changes._stat`)
- Cause: reads never fetch, so in a partial clone `ls-tree` exits 128 with no output and git 2.43 `cat-file --batch` dies without a «missing» line; the empty tree was drawn as 0 lines / 0 files and cached for good (★2026-12-23, 7 of 9 Size points).
- ⇒ Any non-zero exit, early end or short body raises `OSError`: the point is left out (`incomplete`), nothing is cached, and the next request asks git again without parsing. `STRUCT_RULES_VER` 12 drops the entries already on disk.
- ⚠Never `break` out of the `cat-file` loop or read an `ls-tree` answer before its exit code.
- Cause: `git show --no-patch` reads the commit's tree, which a `--filter=tree:0` clone lacks, so commit details showed only «git show failed».
- ⇒ The message and author come from `log -1`; the file list alone says it is missing.
- Cause: with a work-tree file named `HEAD`, git refuses `HEAD` as ambiguous (exit 128, both 2.43 and 2.54): «git failed» in the diff window, no commits in the rail, the run reports and the request state.
- ⇒ `git_diff`, `_commits` and the `log` calls of `harness_person`, `pl_outcome` and `pl_reqs` always end the revisions with `--`. ⚠Every new `diff`/`log`/`show` call with a revision needs it too.
- Cause: a repo without a commit has no `HEAD`, so the Changes list said «git failed» while the rail listed the files.
- ⇒ `git_view.work_base` gives the empty tree there, for the list, the diff window and the full expand.
- ⚠A broken `HEAD` fails `rev-parse` the same way; only `status` (`branch.head (unknown)`) tells them apart, and it must stay an error, not «every file is new».
- Cause: the Size view counted `tool-trash/` (Chouette's own backups) as source when the viewer runs from a clone.
- ⇒ `tool-trash` is in `STRUCT_SKIP`. Tests: `test_git_partial_clone.py` · `test_structure_git_batch.py` · `test_session_changes.py` `NoCommitYet`.
