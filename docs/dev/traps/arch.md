# Traps — Structure tab (Architecture · Size)

Conventions (entry shape, `★` `⚠` `⇒`, `§N`, `:NNNN`): [TRAPS.md](../TRAPS.md). Newest first within an area; new traps go at the top of their area.

## Structure tab (Architecture · Size)

- **An evidence click on an older map opened unrelated code** (`structure_evline.py` `map_line`, 81 `strPopOpenRel`; ★2027-01-02: the line had moved for 1,424 of 2,914 evidence entries on three maps 99 to 148 commits old, and was changed for 172).
  - Cause: the recorded line number was used on the current file.
  - ⇒ The click sends the commit of the map, the server maps that one line, and the popup says moved, changed (code as of the commit) or not checked. Not certain = not checked.
  - ⚠Not difflib: 125 s on 3,000 half-repeated lines, and more wrong positions on repeated lines. ⚠Not `_git_run_capped`: it decodes with replacement, so two different CP949 lines compare equal.
  - ⚠Send the commit of the **painted** map (`#feed`._arj), not `ARCH.cache`: a held repaint leaves old rows beside a newer map.
  - ⚠`show C:rel` is relative to the repository top: read `C:./rel`, and only with `.git` in the project folder itself, or a same-named top file is read.
  - ⚠A repeated line (`}`) that only one side reaches, and that stands twice there, is not checked: a function put in below ends the same way.
  - ⚠Security rows never get the code as of the scan (`noold=1`; gitleaks rows send no commit at all): it would show a removed secret, whatever the tool.
  - ⚠«Whole file» drops the cached text (`strTreeFc`) first: the line was found in the file as it is now. Tests: `tests/test_structure_evline.py`, `tests/test_struct_evline_js.py`.
- **A short outage turned a good map into «Not built» and «No security check yet» on Overview** (`84j-structure-arch.js` `archFetch`, `49b-overview-cards.js` `ovArchPoll`; ★2027-01-01: 5 of 5 demo repos, still wrong 80 s after «Connected»).
  - Cause: any reply was stored over `ARCH.cache`, and Overview asked again only after 300 s.
  - ⇒ a network error, a cut-off reply or HTTP 5xx carries `net:1`, sets `ARCH.fail[p]` and never replaces an ok map; retry after `OV_ARCH_RETRY` (20 s).
  - ⚠A server refusal (`ok:false` JSON, any 4xx) must still replace the map.
  - ⚠A failed load reads «Could not load», never «Not built» or «No security check yet».

- **Tab in the map's toolbar threw a scrolled map to its top** (79d `scroll-padding-top` · `scroll-margin-top`).
  - Cause: the sticky bars sit inside the scroll padding that keeps map elements clear of them, so focus on a bar control scrolled to «uncover» it. ★Demo, 1920 and 1100: 300 → 0; now stays 300.
  - ⇒ The bars' own controls cancel the padding with a negative `scroll-margin-top`. ⚠Keep both numbers equal, and keep the padding: without it a map edge hides under the header.
  - Same toolbar, Dial-up BBS below an 860px bar: the dot font undid the `font-size:0` that hides «Flows», and the select ran under «Sequence diagram» (97d `text-indent`, as the lit count). ★1100 en: 18 of 22 points hit, now 22. Below 700px the lit count is hidden too, or «Legend» is pushed out (★real map, 616px pane: 57px ko, 65px en). ⚠Do not wrap the bar: it moves the map.
  - «Clear flow» removes its own button: `archFlowBtn` holds the focus on the «Flows» select. Test: `tests/test_struct_arch_js.py`.
- **A pinned edge jumped to another edge on a rebuilt map** (84j `archOpSync` · `archOpMove`).
  - Cause: `ARCH.op` stores an edge index (or `f<flow>.<step>`), and a rebuilt map numbers its edges anew.
  - ⇒ `archPaint` renumbers the pin by from / to / kind (label only when that is not unique) against the map it was last painted from, or clears it.
  - ⚠Before `sig`, and not while `archEdHold` waits: the rows on screen still have the old numbers. Test: `tests/test_struct_arch_edfind_js.py`.
- **An `@import`ed sheet that does not end cleanly broke the sheet importing it** (`tpl_html.css_closed`, `structure_preview._imported`).
  - Cause: the sheet is pasted in as text, so an open rule, comment or string ran into the next rule and a stray `}` ended the `@media print{` around it.
  - ⇒ `css_closed` closes what is open the way a browser does at the end of a file, and ends an unfinished rule with `;{}`. ★2026-12-23 against headless Chrome: 79 hand-made pages, 0 differences; 1,350 pages with random sheets, 7 (6 = an unclosed `<![CDATA[`, which `_css` blanks; 1 = a leading `-->` inside `@media`).
  - ⚠A stray `}` becomes `)`, not `\7d ` or nothing: in `} a, b{…}` a browser drops the whole rule, and with `\7d ` `b` still matched. A closer counts only against the innermost open bracket, which also keeps it linear (512 KB: at most 0.5 s).
- **One preview window dropped the other's reply** (81j `strTplSend`).
  - Cause: one POST counter for all windows, so an edit in window B made window A's newest reply look old.
  - ⇒ The counter lives on the window's own `ui` (`ui.seq`).
  - ⚠Keep the check itself: within one window an older reply must not paint over a newer edit.
- **The preview applied `alternate` and `disabled` stylesheet links** (`tpl_html.link_applies`).
  - Cause: any `rel` with the word `stylesheet` was inlined.
  - ⇒ Such a link is skipped, and it does not count as «The page links it itself».
  - ⚠`disabled` works by presence: `disabled="false"` is disabled too.

- **Search box loses the Korean syllable on repaint** (84je `archEdHold` · `compositionend`, 84j `archPaint`).
  - Cause: a repaint replaces the input, or a write to its value, while an IME composition is open: the syllable is committed half-typed or dropped.
  - ⇒ Typing rewrites only the count line and the list. `archPaint` returns before it writes `_arj` / `_arsig` while a composition is open in the focused box; 250 ms after the end one `paintStruct()` runs.
  - ⚠Never repaint inside `compositionend`: the next syllable starts its composition in the same keystroke.
  - ⚠The hold needs the box focused, and `focusin` / a plain `input` drop a stale flag: a lost `compositionend` must not freeze the view.
  - ⚠`ARCH.q` is not in archPaint's sig; a pin whose row left the list is cleared (`archEdPin`), else the map stays lit with no row to unpin. Clearing it also resets `box._arsig`: with the old sig kept, pinning the same row again skipped the repaint.
  - ⚠A map reload that waited leaves old edge indexes on screen: a click on a row or the map then paints first and opens nothing. Test: `tests/test_struct_arch_edfind_js.py`.

- **Narrow header chips fold to one line with «+N»** (84j `archChipsHtml` · `archChipFit`, 79 `@media (max-width:1439px)`).
  - Cause: below 1440px the header badges wrapped onto several lines and the legend took another row above the map.
  - ⇒ `.archchc` clips to one chip row; `archChipFit` counts chips whose `offsetTop` is >4px below the first row and writes «+N» / «Less» (2 passes: the shown button can push one more chip down). Warning chips (`.strbg-dvf`, `.strbg-archcki`) get `order:-1`. The legend hides behind «Legend» (`data-arlg`). At 1440+ `.archchips`/`.archchc` are `display:contents`, so the wide header is unchanged.
  - ⚠Observe `.archchips`, never `.archchc`: the button text resizes `.archchc` and the observer loops. Re-`observe()` of a watched node re-fires it, so only a new node is observed.
  - ⚠No layout (`offsetWidth` 0: wide `display:contents`, hidden view) keeps the button hidden — never «+0».
  - ⚠`ARCH.chx` / `ARCH.leg` are not in archPaint's sig: the click flips them in place (no `paintStruct`, zoom and scroll stay); the next real paint reads them. Test: `tests/test_struct_arch_narrow_js.py`.

- **An «Architecture» request finished off-tab stayed open** (84jc `archTick` · `archSentFin` · `ARCH.done`).
  - Cause: `archTick` re-read the map only on the architecture view, so a request finished while the person was on Pipelines never closed and nothing said it was ready.
  - ⇒ The request part polls on any view (run end in SESS `plrun` → one fetch, else one per `ARCH_POLL_MS`, never while `ARCH.load`); `archSentFin` sets `ARCH.done` — Structure tab dot (92) until that view opens, then a line above the map until ×.
  - ⚠No toast, bell entry or OS/browser notification — the dot and the line are the whole signal.
  - ⚠No fetch while `document.hidden`; at most one `/api/arch` per 30 s per open request. Test: `tests/test_struct_arch_js.py` `test_R1_offtab_request_closes`.

- **Switching project or tests filter closes the cell panel** (`web/js/81-structure-panel.js` `strPickProj` · `#strtf` onchange).
  - Cause: `strPan` holds the old snapshot's area/cell key; the new project or filter has no such key, so the panel stayed and read «This area does not exist at this point».
  - ⇒ Both reset `strPan = null` next to `strZoom = ''`.
  - ⚠The time slider (`strGo`) keeps the panel — there the key is the same and «does not exist at this point» is the true answer. Test: `tests/test_close_resets_child_js.py`.

- **A flow step with why `unchecked` is unknown, not failed** (`web/js/84k-structure-arch-flow.js` `archFlowSt`).
  - Cause: a stale `VERIFIER_V` or a missing verdict sets every step `ok:false, why:"unchecked"`; reading `!ok` as failure drew a whole repo's flows red with ✗.
  - ⇒ `archFlowSt` returns `ok` / `unk` / `bad`; only `bad` gets `.archfx`, a red rate and ✗; `unk` is «?» and a grey «Not checked» badge. Tooltips go through `archFlowWhy` (translated label, «Unknown reason» for an unknown code).
  - ⚠Never test `s.ok` alone for red, and never print `s.why` raw. Test: `tests/test_struct_arch_flow_unchecked_js.py`.

- **A session asked to draw the overview gates with `--check --commit`, never `--last`** (`scripts/arch_brief.py`, `arch_brief.ask_info`).
  - Cause: `--last` reads `ARCH_DIR/_brief_last.json`, which any other run's `--pre` rewrites; a drawing session could gate another repo or commit.
  - ⇒ The ask carries the store dir and commit; `--check --repo <p> --commit <sha> [--by <sid>]` reads and writes no pointer, `--by` uses `bus.RELAY_SID` and lands in `brief.ok.json` and the «drawn by» line.
  - ⚠A hand `layout` is checked only after the v2 content passes (`arch_brief_layout`); without it the automatic figure stays byte-identical (sha pinned in `tests/test_arch_brief_layout.py`). Test: `tests/test_arch_brief.py` `CheckCommitTest`.

- **Store «Data path» counts only modules named in a flow's ok steps** (`web/js/84jb-structure-arch-datapath.js` `archDataPath`).
  - Cause: flow steps are the only verified evidence that an entry point reaches a module; anything else is inference.
  - ⇒ A flow reaches store S when an ok step touches M and an ok `read`/`write` edge M->S exists; est edge or est step marks the route «estimate», one non-est route wins.
  - ⚠Do not walk the call graph from step modules to stores: it would list entry points no verified flow proves. Test: `tests/test_struct_arch_datapath_js.py`.

- **«Export HTML» › «Detailed» must inline computed styles, not copy CSS** (`web/js/84m2-structure-arch-export.js`).
  - Cause: the map's look comes from ancestor-scoped rules (`.archdg[data-fv] .mmdfl{visibility:hidden}`) and CSS variables (`--mmd-tx`); a copied stylesheet outside `.archtab` draws every hidden label and loses the theme.
  - ⇒ `archXInline` writes allow-listed computed props per element; `archXClean` drops script/style/foreignObject, on*/data-*/xmlns, non-`#` href and resets the root size to the viewBox (zoom 1x).
  - ⚠Never add the `.mmdsrc` source text or evidence lists to the file (rule 1); a new SVG style prop must join `ARCH_X_SVG` or the export loses it. Test: `tests/test_struct_arch_export_js.py`.

- **Warm-up idle never came with a tab open** (`structure.struct_mark_act`).
  - Cause: idle was «no GET/POST outside a path deny-list»; the work log (2.5 s), timeline drawer (5 s), diff rail and `/api/arch` (30 s) timers and MCP `/api/agent/*` were not listed, and shared paths cannot be split by path.
  - ⇒ Positive signal only: the page posts `/api/act` on pointerdown/keydown/wheel (≤ 1 per 10 s, `web/js/08-ui-kit.js` `actPing`) and page loads (`STRUCT_PAGE_PATHS`) mark; no other request does.
  - ⚠Do not mark from request paths again. `/api/act` needs the viewer Origin. Throttle stays well under `STRUCT_WARM_IDLE_S` (30). Test: `tests/test_struct_act.py`.

- **Idle warm-up cells run in a child process** (issue #19 · `structure._struct_warm_spawn`, `chouette/structure_warm.py`).
  - Cause: a warm scan's peak memory stayed in the viewer heap; the child returns it to the OS on exit and the screen reads its disk cache entry.
  - ⇒ One `python -m chouette.structure_warm <root> <tests>` per cell, `STRUCT_WARM_CHILD_TIMEOUT_S` = 180; fail/timeout = one `struct-warm-child` soft warning, retried after `STRUCT_WARM_CYCLE_S`; the screen still computes in-process.
  - ⚠Child stderr is DEVNULL: its own `warn_once` lines are lost — debug by running the module by hand. `_git_slot` is per process, so a child's git calls do not share the viewer's slots.
  - ⚠Tests must patch `_struct_warm_spawn` (or `subprocess.run`) before running `_struct_warm_loop`, or they spawn a real process (`tests/test_structure_warm_child.py`).

- ★**Structure blob cache grew the viewer 235 -> 715 MB in ~35 min** (issue #17 · 111 decoded blobs = 573 MB, ~5 MB each).
  - Cause: disk hits in `_struct_git_tree`/`_struct_plain`/`_struct_tar` stored into `_struct_blob_cache` uncapped; warm-up loads every cell from disk. Cap was 200 (~1 GB).
  - ⇒ Every write goes through `structure_scan._struct_blob_put` (oldest evicted past `STRUCT_BCACHE_N` = 32, one cell's points + slack); the disk copy stays the durable cache.
  - ⚠Never write `_struct_blob_cache[...]` directly — `tests/test_structure_blob_cap.py`.
  - ★Entries are gzip'd disk-encoded bytes (~450 KB vs ~5.1 MB decoded, bound ~163 -> ~15 MB); read/write only via `structure_snap._struct_mem_get`/`_struct_mem_put`.
- **Security «Request fix» re-ran arch-map, so the badge never refreshed** (84l `archChkFixBody`, `archChkTopBtn`).
  - Cause: the fix DM told the session to re-run arch-map, which never writes `checks-security.json`; the badge also ignored `security.stale`.
  - ★2026-10-21: live `.mailbox-mcp` scan 1c32777 vs HEAD 1868bd7 → «⚠ Security 50», border-style dashed; fix preview ends with the security-checks command.
  - ⇒ The DM is now a `security-fix` run request (`archChkFixBody`, header as `archChkRunBody`); its re-scan stage runs security-checks' scanner. A stale scan gets ⚠, a dashed border (`strbg-cut`) and «Scanned commit … · HEAD now …».
  - ⚠The fix request must name security-fix (re-scan = `arch_checks.py --category security`), not arch-map. Keep the severity colour on a stale badge.
- **«Request fix» left no trace after a page reload** (84l `archChkFixSend` · `archChkFixRecHtml`, `pl_reqs`).
  - Cause: the sent line lived only in the window state `S.sent`.
  - ⇒ The DM carries `plreq` pipeline `security-fix` + `keys` (old `checks-fix` records still render); `pl_reqs` records it and the window shows it with the ACK receipt when `S.sent` is empty.
  - ⚠`checks-fix` is in `pl_reqs.PLAIN`, `security-fix` is not (an exclude-list: `_state` also sees other pipeline names): it must never write or lift a `plstop` marker. Rows are capped per pipeline so fix DMs do not hide run rows.

- **Focus-view edge label pill cut at the SVG's right edge** (84j4 `archFocusPills`).
  - Cause: the pill (`mmdTw(t) + 8` wide) was centred on the narrow badge rect `mmdFlPlace` placed; near the right side it ran past `L.w`.
  - ⇒ Clamp the pill centre into `[w/2 + 2, L.w - w/2 - 2]`; a pill wider than the SVG is left-aligned at 2.
  - ⚠Don't centre a wide pill on the narrow badge without clamping, and don't widen the layout instead (R3 above `archFocusStrip`).

- **Arch-map quality thresholds come from two maps only** (`chouette/arch_quality.py` `QUAL_*`).
  - Cause: a map can pass every evidence check and still say nothing — copied flows, labels that repeat the target name.
  - ★2026-10-20: Codex map FAIL (flow pair Jaccard 0.949, label-target 165/179 = 0.92, 1 duplicate entry); Claude map PASS (J 0.705, 1/355 = 0.003).
  - ⇒ Fail on label-target (>= 3 edges and >= 25%) and entry-dup; flow-overlap (J >= 0.80, flows with >= 3 pairs) only warns. Re-measure before moving a threshold.
  - ⚠flow-overlap stays a warning: two entries sharing one long downstream chain (GET /items, GET /items/{id}) reach J 0.80 legitimately and have no fix.
  - ⚠Never fail on accessor names (`getX`/`setX` calls): real cross-module getters exist, so accessor-call stays a warning.
- ⚠**An unquoted SVG attribute right before `/>` swallows the slash** (2026-10-09). `ry=5/>` parses as `ry="5/"` and logs «Expected length» on every paint (arch legend swatches). ⇒ Put a space before `/>` or quote the value. The demo had no arch map, so only the live console showed it.
- ⚠**`ast.parse` on a user's repo prints SyntaxWarning to viewer.err on Python 3.12+** (2026-10-13). Invalid escapes like `"\{"` in the analysed project's own files surfaced as `<unknown>:26: SyntaxWarning`. ⇒ structure_lang and arch_verify parse with the pseudo-filename `<user-src>`, and a module-level `filterwarnings("ignore", SyntaxWarning, module="<user-src>$")` silences only those. ⚠Not `catch_warnings` — it is not thread-safe. Test: `test_user_src_warnings.py`.
- **Anything new drawn by `archPaint` must join its paint signature** (`84j` `archPaint` `sig`, `84l2` `archReqSig`).
  - Cause: the poll repaints every state; an unchanged `sig` keeps the cached DOM, so a field not in it (request record state/stage, stop preview) never repaints.
  - ⇒ Add the rendered value to `sig` (84l2 rows go through `archReqSig`).
  - ⚠Guard calls into 84l/84l2 with `typeof`: `tests/test_struct_arch_js.py` loads 84j without them.
- **A Chouette stop also blocks a hand-started run of that pipeline for 30 min** (`hooks/pl_guard.py` `STOP_PENDING_S`).
  - Cause: with no open run, the marker `DATA_DIR/plstop/<sid>.json` denies any tagged dispatch of that pipeline until it expires — the stop may arrive before the run opens.
  - ⇒ A new Chouette request for that pipeline lifts it (`pl_reqs.record`); the deny text names the request id.
- **Band index comes from `archBandPlan`, never `ARCH_LAYERS.indexOf(m.layer)`** (`84j2` `archBandPlan`/`archBandSrc`/`archBandFix`, `84j4` `archFocusPlan`/`archFocusBuild`).
  - Cause: feature-package maps spread one feature over five layer bands; loc styles (`feature-pkgs` · `apps` · ...) draw 4 bands L0 Entry · L1 Client · L2 Server (Code with no client) · L3 Stores, then Lx.
  - ⇒ Every band index, title and hover tip goes through the plan (`of` · `lbl` · `tip`); `bp.n` is the external band. `archKey` adds `\tloc` so cached layer-mode drawings are not reused.
  - ⚠Layer styles and a missing style must emit byte-identical source (stored screens); no plan passed = old layer path, no band tips. Band titles ≤ 28 chars.
- **Layered view: cross-band lines must enter the target top, not its sides** (`81g` `mmdRouteAll` `bandPens`, `81g0` `G.spen`/`G.tpen`).
  - Cause: with free node ports a side entry (`RR_SIDEIN` 2) was cheaper than the turn into a top port (`RR_TURN` 3), so a hub's callers bussed into its left/right sides.
  - ⇒ Both ends in `pass` bands: other band below → source bottom only, target top only (reverse for above); same band → sides when rows overlap, else by relative y. No route with strict ports → target ports relaxed, then both, before the elbow fallback.
  - ⚠A group inside a pass band needs `PORTGAP` (16px, `81e` `mmdLayout`) more under its title: with 8px a first-row box under a wider title had no top port (★real focus Security/auth → Main RDB entered the left side); 8 extra still failed, 24 pushed the 1100 focus hub past the first screen (406 > 400).
  - ⚠Graphs without `pass` must route byte-for-byte as before (`tests/test_mermaid_band_ports_js.py`); reset `G.spen` per edge and after the loop.
- **An in-band hub sits on its own sub-row, not mid-row** (`84j2` `archBandHubs`/`archBandSrc` H rows, `81e` `.sub` title check).
  - Cause: an entry serves the shell and every screen, so all are front and 81f pins them to rank 0; the shell (≥ 3 same-band callers) landed mid-row and same-row lines took side ports.
  - ⇒ `Hb<i>r0`/`r1` (band) or `Hg<n>r0`/`r1` (group box): others in r0, hubs in r1, LR parent stacks them (oneLayer, cls `archhrow`, invisible). No hub = source bytes unchanged.
  - ⚠Never drop the 81e `.sub` check: without it the band title sits centred over r0's member columns and lines into them fall back to side entry. It walks into r0's group boxes too (their members take lines from above).
  - ⚠Hubs go one row per level (a hub another hub in the same container calls drops a row): one shared r1 sent the hub -> hub line sideways.
  - ⚠A hub's cycle partners (same container, reached from the hub and reaching it back) share its row: left in r0, the closing edge climbed back up (★real SPA shell -> a screen line, ~1000px).
- **«Not on a traced flow» sub-fold keys must be in both Expand all and the unpin check** (`84j6` `archEdTreeClick`).
  - Cause: Other rows sit under two folds (`p\tother` and `p\tother.w` / `p\tother.c`); a key missing from Expand all leaves rows hidden, missing from the unpin check leaves the map lit with no visible row.
  - ⇒ Expand all sets `other`, `other.w`, `other.c`; a pinned Other row unpins when `other` or its own sub-fold goes open → closed.
  - ⚠`data-aet` values `other.w`/`other.c` must not reach the numeric flow-pin branch (`/^\d+$/`).
- **A tree flow node lights through `archFlowSet`, not `ARCH.op`** (`84j6` `archEdTreeClick`, `archEdTreeHtml` `o.lit`).
  - Cause: pinning `ARCH.op = p\tf<n>` lit the map while the «Flows» select, «Clear flow» and «Sequence diagram» read `ARCH.lit`, so they disagreed.
  - ⇒ The node calls the select's setter (`archFlowSet(p, lit === id ? '' : id)`) and is `.on` iff `ARCH.lit.flow` is its id; steps still pin via `ARCH.op`.
  - ⚠Do not pin flow nodes in `ARCH.op` again — Clear / select '' would leave the tree node lit.
- **Fix-request recipient: `repos` sessions are tier 1 «Uses this repo», never tier 0** (`84l` `archChkFixCands`).
  - Cause: `repos` lists every repo a session touched, so treating it as «This project» put unrelated sessions on top; excluding it left the button dead when no session ran in the repo.
  - ⇒ Tiers 0 cwd/under/worktree · 1 `repos` · 2 other live cc sessions; the DM body names the target repo (`Target repository: <p>`); last pick per repo in `chouette.ckfix`.
  - ⚠Never move `repos` into tier 0, and never start a session — live sessions only.
- **Module «Files» list takes the path from the map, not the request** (`chouette/arch_map.py` `files`).
  - Cause: a client-sent path or commit would let any request list any tree of an allowed repo, and a git pathspec turns `:`/`-`/glob text into magic.
  - ⇒ Only `path` + module `id` come in; the path is read from the newest re-validated map, checked by `_mod_prefix`, and matched in Python (`rel == p or rel.startswith(p + "/")`) against a cached `ls-tree`.
  - ⚠Never pass the module path to git (no pathspec) — `chouette` would also match `chouette2/` with a bare `startswith`.
- **map.json v2 rules switch on `v`** (`chouette/arch_schema.py` `_groups_errors`/`_mod_v2_errors`).
  - Cause: v1 maps must stay valid byte-for-byte, so v2 keys (groups, layer, group, summary, owns) and kinds (entry/store, read/write/serve/event) count as unknown when `v` is 1.
  - ⇒ v2 checks live only in the v2 branch; `owner_of` takes read/write evidence from `from` and serve evidence from `to`.
  - ⚠entry/store modules own no repo files, so read/write starting at an entry, or serve ending at a store, can never pass the owner check — the schema now refuses them with a reason (read/write must start, serve must end, at a kind:module).
  - ⚠A list-valued `id`/`kind`/`from`/`to` raised TypeError (set/dict lookup) out of `schema_errors`; it is now refused as «must be a string» first.
  - ⚠Schema checks live in `arch_schema.py` (split off `arch_verify.py` at the 620-line cap, `tests/test_arch.py` PY_FILE_CAP); `arch_verify` re-exports its names — add schema rules there, not in `arch_verify`.
- **Grid router lives in 81g0, not 84b** (`web/js/81g0-structure-grid-router.js`, used by 81g mermaid edges).
  - Cause: 81g routes with `relGridOf`/`relRoute`/`relLanes`/`relOccMark`/`relOrthoD`/`relSimp`/`RR_C`, which lived in the removed relations file 84b.
  - ⇒ The router closure moved unchanged to 81g0. `81g-` sorts before `81g0`, so 81g runs first and reads `RR_C` and the router only inside functions.
  - ⚠Never read `RR_C` or call a router function at 81g's top level — it is undefined there.
  - ⚠A* costs are Float32 (`B.g`): compare fractional costs through `Math.fround`, or states are discarded and the route falls back to a curve (★2026-09-27).
  - ⚠`relOrthoD(p, hit)`: the S-curve over a short jog cuts corners the orthogonal route went around (★2026-10-05: 66 lines through other cards) — pass `hit` when boxes can sit beside the jog.
- **Architecture overview: entries on top — v1 maps only** (`84j` `archRanks` → `g.rankFix`, 81f `mmdFixed`). Layered v2 maps rank by band (`84j2` `archBandFix`).
  - Cause: `mmdRank` slid sources and sinks to whatever layer packed best, so entry modules were not on the top row.
  - ⇒ The overview passes fixed ranks: DFS back edges ignored, longest path from entries, External box one below; sinks are not pinned.
  - ⚠Every root item (nodes and the `xg` box) needs a finite rank, or 81f silently drops `rankFix` and the old layout returns.
  - ★2026-10-12 `mmdQuality` self-map with fixed ranks: 2 crossings, 912×874 (was 2, 1160×700); pinning sinks to the bottom measured 2 → 6, so it was not adopted. Demo shop map 0 → 0.
- **Layer bands are pass-through walls** (`84j2` `archBandFix` sets `g.sgs[L*].pass`; 81g router + `mmdQuality`).
  - Cause: a band is a subgraph, so every line between two non-adjacent layers counted as crossing a box and the router walled it off.
  - ⇒ `pass` bands are skipped as walls and as box hits; band titles, group boxes and nodes stay walls.
  - ⚠Bands stay `direction TB`: in an LR block 81f ranks along x, so unlinked groups stacked in one column (★2026-10-14 self-map 1795×6581 vs 5012×2204).
  - ⚠Every root item needs a rank (bands only) or 81f drops `rankFix`.
  - ★2026-10-14 self-map (95 modules, 110 drawn pairs), after the tag-mode `mmdLabels` skip: banded 232ms layout (was 2084ms), 0 box hits, ~859-874 crossings (uncross is time-limited) vs v1 path 155 crossings, 97ms (was 225ms) — long read/write lines down to the data band dominate.
- **Flow entry nodes use `en<n>` keys, never `m<i>`** (84k `archFlowEntries`, 84j2 `archBandSrc`).
  - Cause: `archDgClick`, `archChkPaint` and `archMmd` tips index `mods` by `+key.slice(1)`; an `m`-style key would hit a real module.
  - ⇒ Entry nodes are `en<n>`; `archDgClick` acts only on `/^m\d+$/`; `archLitSet` rebuilds the same keys with `ARCH.tests`.
  - ★2026-10-14 self-map (95 modules, 8 flows → 8 entries): crossings 822 → 814, box hits 0 → 0, width 4969 → 7029px (one L0 row; full labels were 7596px, so node labels are cut at 24 chars).
  - ⇒ With entries, L0 turns `direction LR` and holds one pass-through row `Ek<k>r<r>` (≤ 8, `.archerow`) per kind (http · hook · event · job · cli · mcp · file · other); entry modules join their `ext` row, groups set `TB` back — ~257px per entry made 40 entries ~15k px wide. ⚠No entries: old bytes.
  - ⚠Rows stack in kind order only through the opt-in 81f `mmdPlace` `one` (sg flag `oneLayer`): one layer, source order, each row centred in the entry band, title centred. 81f is the shared placer, so never make it the default — without it an edge between two rows ranks them side by side and kinds interleave by neighbour position.
  - ★2026-10-15 real store (64 modules, 22 flows, style feature-pkgs = location bands as the viewer draws it), left edge → centred: overview crossings 248 → 241, box hits 0 → 0; focus on its security filter module 6 / 0 unchanged. (Layer bands, style dropped: 256 → 254, box hits 19 → 25.)
- **Dependency direction ≠ request order** (84j2 `archFront`, 81f `mmdPlace` `front`, 79 `data-k=uses`).
  - Cause: every controller calls the request filter (`f1 → security`), so ranking by call direction drew the filter under the controllers it runs before.
  - ⇒ Front modules = not entry/external, with a passed `serve` edge from a kind-entry module or a flow's first step on them. 81f puts every front module of a block on rank 0 — one shared row even when one calls another (★real store: two rows, y 928 / 1006, before) — and ranks the rest with edges into front modules reversed (ranking only, arrows unchanged); module → front call pairs draw as thin dashed `uses`. Layer mode lifts a front module below the api band into it; location mode keeps its band.
  - ⚠Opt-in through `g.front` (set by `archBandFix` only when a front module is drawn): a map with no such `serve` keeps its bytes.
  - ⇒ Bands share one vertical centre axis (81e `g.axis`, root block only, set by `archBandFix`); focus passes the hub (`g.axisHub`) so it sits on the axis instead of its band's centre. ★real store overview 278 → 217 crossings, box hits 0 → 0, width 2670 → 2626.
  - ★2026-10-15 same real store, location bands: overview crossings 241 → 278, box hits 0 → 0, width 2662 → 2670; focus on the security filter crossings 6 → 1, box hits 0 → 0, width 1713 → 1469.
- **Arch map edges need a hit path** (84j `archDgClick`, 81e `mmdSvg`, 79 `.mmdhit`).
  - Cause: a 1.1px edge stroke is nearly impossible to click.
  - ⇒ Tag mode puts a transparent 10px `.mmdhit` copy of each line (same `d`) first in its `.mmdfe` group; a click maps `data-f`/`data-t` to the first passed edge and toggles `ARCH.op`.
  - ⚠Tag mode only — untagged `mmdSvg` output is sha256-pinned (`test_svg_untagged_pinned`); do not add it to the shared path.
- **Picker popover vs. the morphed toolbar** (2026-10-08, 80 `paintStruct`, 08b).
  - Cause: `#tbstruct` is patched by index (`morphHtml`); a poll that changed the node count beside the opener would turn it into another node and drop its focus/`aria-expanded`.
  - ⇒ Picker markup is a fixed `<b>` · combobox button (08b `ppComboHtml`), and the patch is skipped while `#ppop` is open.
  - ⚠Do not add a variable-length node list beside the button or remove the open-popover skip.
- **Arch hover dims with opacity** (2026-10-07, 84j `archHovPaint`).
  - Cause: like `.reldim`, hover-only dimming needs the rest of the map pushed back.
  - ⇒ `svg.archdim` uses opacity only while the pointer is on the map; colours are class-only on the cached SVG.
  - ⚠Never copy it into an always-on state (contrast 4.5:1). ⚠Never rebuild innerHTML on hover — it resets `.archmap` scroll.
- **Arch path/flow highlight uses its own classes** (2026-10-14, 84j3 `archLitPaint`, 79 `svg.arlitdim`).
  - Cause: hover clears `.arn`/`.archdim` on pointer-out (`archHovPaint(svg, null)`), so a highlight sharing them vanished on the first mouse move.
  - ⇒ `.arlit` on nodes/edges + `svg.arlitdim`, re-applied after every paint and fill (`archLitNow`); hover rules win while the pointer is on the map.
  - ⚠Always-on state: colour only, no opacity (contrast 4.5:1). ⚠Do not reuse the hover classes.
- **Overview reduce may hide cross-layer pairs; the detail panel lists them** (84j `archReduce`, 84j3 `archNbrTree`). ★2026-10-14 self-map: keeping them = 3000 crossings / 133 box hits (was 726 / 0) — ⚠do not exempt them from the reduction.
- **Edge-row hover state is `var ARCH_EVL`, not `let`** (84j5; 84j3 `archLitQ` reads it).
  - Cause: all `web/js` files are one inline script; 84j3 runs before 84j5, and a `let` read in its TDZ throws.
  - ⇒ Keep `var`. 84j5 adds a second capture-phase `scroll` listener on `.archmap` (marker `.archoff`) next to 84k's count one; each throttles with its own rAF.
  - ⚠Neither may scroll; a stale `ARCH.op`/hover index after a refetch falls back to lit flow / scope in `archLitQ`.
- **Arch minimap: clone once per svg key, rAF on scroll, sit outside `.archmap`** (84j7, 79c `.archmm`). ⚠Re-cloning on scroll/hover stalls large maps; inside `.archmap` a press starts the drag-pan; `.archmap` is pinned to grid cell 1/1 or the overlay pushes it to the next cell.
- **Arch map scrolls once per map identity, never per svg key** (84j7 `archMmFirst`, `ARCH_MM.seen`). ⚠The svg key changes with selection / full / lit — keying the first scroll on it moves the view on clicks; only an overview at scroll 0,0 moves, and a hidden (zero-size) paint is not marked seen.
- **Focus view centres its hub once per focus identity** (84j7 `archMmFirst`/`archMmHub`, 84j `.archdg[data-hub]`). Overview only since the focus view moved to the HTML layer (84j9); that layer never centres.
  - Cause: the focus view is a new map that kept the overview scroll and never anchored, so the clicked module jumped (★1100: (209,387) → (293,543)).
  - ⇒ First sight of map + focused module (`ARCH_MM.seen['f\t'…]`): left = hub `[data-p]` centre, top = archMmAnchor rule; no hub element = archMmAnchor on the map rect. Whatever the inherited scroll.
  - ⚠Key it on the focus identity, not the svg key (fv/lit/fit change it); it also marks the overview seen so going back never centres.
- **First sight centres the map horizontally; vertically it centres only a map that fits** (84j7 `archMmAnchor`).
  - Cause: centring a map taller than the view put its middle on screen and clipped the Entry band (top row) out of sight; anchoring it top-left instead lost the centred first view.
  - ⇒ left = map centre (bands share one centre axis); top = centred when the map fits below the sticky `.archtop`, else map.y − its height.
  - ⚠Do not centre a tall map vertically, and do not drop the horizontal centre; clicks, expands, lit flows and polls still never scroll.
- **Arch map scroll is kept per project; the toolbar is sticky** (2026-10-14, 84j `archPaint` `box._arp`, 79 `.archtop`).
  - Cause: the repaint copied `.archmap` scroll from whatever was on screen, so project B opened at A's scroll (★2424, 949); bar/legend scrolled away on a ★4865×2438 banded map.
  - ⇒ Scroll is copied only when `box._arp` is the same project; bar, «No layers» notice and legend sit in one sticky `.archtop` (top/left = minus the scroller padding).
  - ⚠Do not drop the same-project keep — poll repaints and clicks must not move the view.
- **Arch focus view fits a room measured from `.archmap`** (2026-10-14, 84j `archFitOf`, 81f `mmdPlace` room) — overview only now: the focus view is the HTML layer (84j9), which wraps rows instead of fitting a room.
  - Cause: the room is `.archmap` offsetWidth/Height. It is bounded only because `.archbody` is flex `1 1 auto` with `min-height:0`.
  - ⇒ Only spacing grows (row gap at most 120, layer gap at most 480). Room is in 20px buckets, so a refit happens only when the bucket changes; resize is debounced 160ms. ★demo 1440×900: 570×218 → 936×458, boxHits 0.
  - ⚠If that parent ever sizes to its content, a bigger drawing grows the room, which grows the drawing again: a loop. ⚠Do not use clientWidth/Height (a scrollbar would flip the bucket).
- **Arch focus out-edge labels piled up at the hub** (2026-10-14, 81e `mmdFlPlace`, 84j `g.flHead`) — v1 maps only (v2 focus hides labels until hover).
  - Cause: label anchor = 16px along the first run (the tail); every out-edge's tail is the hub, so all labels competed for the hub stub. Fallback badges also ignored placed labels.
  - ⇒ Focus sets `g.flHead = me`; its out-edges anchor 28px before the head. Badges take the nearest free candidate first. ★6-out test graph: overlaps 2 -> 0, label-on-other-line 7 -> 0, badges 1 -> 0.
  - ⚠Do not set `flHead` in the overview or anchor in-edges at the head — their tails differ, and the overview SVG must stay byte-equal.
  - Badge with no free candidate fell back to the anchor, ignoring nodes and labels (★m20: ① covered m19 by 7px) · ⇒ slide along the edge (4px steps) first, anchor last · ⚠never move the candidate-first order, or no-overlap badges shift.
  - ⚠With `flHead`, in-edge labels are placed before out-edge labels. In edge order, head-anchored out-labels took the in-labels' spots by each caller. ★self-map m0: 20/37 in-labels moved, 4 badges; with in-labels first, 6 moved, 0 badges.
- **Arch focus keeps the bands; labels hover-only** (2026-10-14, 84j4 `archFocusSrc`, 79 `.archdg[data-fv]`). Mermaid focus only — the HTML layer (84j9) keeps the bands as rows and the hover-only badges; see «Focus view drawn as HTML rows».
  - Cause: the LR star dropped the layer bands, so a focused module lost where it sits; every edge label drawn at once piled up at the hub.
  - ⇒ v2 focus redraws the clicked module + direct neighbours inside the top-level bands and group boxes; infra/shared neighbours fold into one `ifx` chip (n>=2). Labels show only as lit flow step numbers (`.arlit`) or on edge hover: box hover = no text (edges lit only), edge hover = that one pill (`.arhe`, solid).
  - ⚠Do not reduce focus pairs (`archReduce`) — the focus view is where every direct edge is shown.
  - ⚠Do not fold externals into the chip — they are the store end of flows, and a lit flow would end on a hidden node.
- **Focus width needs a layout-and-shrink loop — row packing alone overflows** (2026-10-14, 84j4 `archFocusSrc`).
  - Cause: long-edge dummies and barycentre offsets widen rows after packing. ★rows that fit drew 844px in a 680px room.
  - ⇒ `archFocusSrc` lays out, then shrinks the row budget and retries (max 4 tries, memoised).
  - ⚠Do not drop the loop for a pure row-packing estimate.
- **A wrapped caller rank pushes the hub off the first screen** (2026-10-14, 84j4 `archFocusBuild` `hubTop`).
  - Cause: the shrinking row budget also wrapped the rank above the hub inside its own band; a mutual neighbour (calls and is called) stayed in that rank. ★1100 pane: hub box 851-881, first screen ends at 860.
  - ⇒ Ranks above the hub keep the full room; if still too wide, mutual neighbours move below the hub (hub listed first so the renderer's DFS cycle break starts at it, plus `hub ~~~ m`). ★svg hub y 456 -> 382 (= 1440's).
  - ⚠The invisible edge alone does not move them — the renderer's cycle break keeps the mutual one above unless the hub comes first in the source.
  - ⚠The limit is the map pane bottom (~819 at 860 high), not 860, and the chrome above the svg counts as much as the layout: the svg scale is 1:1, so svg y + svg top = screen y. The path wrapping to 2 lines (+28px at 1100) and the «Source text» row (25px) kept the hub at 824-854. ⇒ 79 `.archpath` nowrap (only the group crumb shrinks to «…») and the focus `.mmdbar` floats (height 0, `align-items:flex-start` or the button stretches to 0). ★hub 792/824/748 -> 767/771/723 (900/1100/1440). ⚠Superseded for the bar: once the zoom group joined it, the floating bar covered the first band at 900/1100, so 79d gives the focus bar its own row (+~25px); the hub margin is now that much thinner — re-measure on a real map if the path chrome grows. The focus `.mmdbar` rule now applies to the overview only (focus = HTML layer, 84j9).
- **Arch overview hover ≠ all neighbours** (2026-10-07, 84j `archReduce`).
  - Cause: the overview drops implied pairs (★self-map crossings 109 -> 2), and hover reads edges from the drawn SVG.
  - ⇒ Bar hint counts the hidden pairs; «All edges» (`ARCH.full`) or a click (focus view) shows every direct edge.
  - ⚠Do not reduce the focus view or feed reduced pairs to the edge list / in-out counts.
- **pl_model `ag` chosen by index hid agents** (2026-10-07, `pl_runs.py`).
  - Cause: `i < 2` — two newer ended runs took both slots, so the open run behind them showed no agents.
  - ⇒ `ag` goes to the newest 3 open runs + the newest ended run (by status, not index).
- **Arch map: a missing file read as an empty file** (2026-10-07, `arch_verify`).
  - Cause: `_git_run_capped` hides the exit code, so `git show <commit>:<missing>` returns "" like an empty file.
  - ⇒ The commit's file set comes from one `ls-tree -r --name-only -z`; a path outside it is `nofile` before any `show`.
  - ⚠Mermaid node ids in map.md are `n0..nN`, never module ids — `.`/`-` in an id are read as edge syntax.
  - ⚠Evidence counts only inside the edge's owner module (`from`; `to` when `from` is external; plan.json globs, else `path`) — symbol-only matching passed 48/48 live.
  - ⚠Labels swap `" | < > # & \`` for look-alikes, never `#NN;` entities — the page's flowchart parser (81e) shows those raw.
  - ⚠`arch_map` copies `ARCH_DIR` by value: tests patch `arch_map.ARCH_DIR` and `arch_verify.ARCH_DIR` separately.
  - ⚠`arch_track` (runs) holds its own `ARCH_DIR` copy too: a run test that patches only `arch_map.ARCH_DIR` reads the live store and can pass vacuously. It reads `CHOUETTE_ROOT`/`_REQ_SRC` as `arch_map.<name>` at call time — never from-import them.
- **Check runner: spawning and stored fields** (`arch_checks`, `scripts/arch_checks.py`).
  - ⚠Chouette never runs a tool (rule 7): `chouette/arch_checks.py` has no subprocess; only the pipeline runner spawns, in its own process group (killed whole on timeout).
  - ⚠Only file / line / rule / severity (+ package) are stored — `checks_errors` refuses unknown keys and `load_checks` re-drops bad rules and `..` paths.
  - ⚠`--category security` is required: without it the runner and gate exit 1 (the lint category was removed; an old gate must not pass on nothing).
- **Security checks: secrets and network** (`sec_checks`, `scripts/arch_checks.py --category security`).
  - Cause: a gitleaks report carries `Secret` / `Match` / `Line` (redacted or not); npm audit and osv-scanner fail without network and would read as «0 advisories».
  - ⇒ `parse_gitleaks` reads `RuleID` / `File` / `StartLine` only; the report sits in the runner's temp dir and `take_report` deletes it in `finally`. Advisory tools (and semgrep registry packs, never `--config auto` — refused with `--metrics=off`) run unless the probe fails or `--offline`; a DNS/connect error is `skipped`.
  - ⚠Never store, log or relay `Secret` / `Match` / `Line` / message (bandit: `code`, `issue_text`) — not even in `why`.
  - ⚠gitleaks writes `[]` even when it read nothing: «did work» needs its `scanned ~N bytes` with N > 0, else files 0 (gate EMPTY).
- **Arch flows must not move the gate** (`arch_flow`, `scripts/arch_verify.py`).
  - Cause: flows ride the same gate run as edges; a flow error or failing step could flip the pipeline's onFail loop.
  - ⇒ `AF.run` only returns a suffix ("" without flows.json or with an invalid map); the CLI wraps it so any exception only changes the suffix.
  - ⚠Never fold flow steps into `rate` or `rc`. ⚠In the page's sequence diagram, `data-i` = step index + 1 (item 0 is the entry arrow).
- **Arch map: broad globs and undefined symbols passed edges** (2026-10-07, `arch_verify`).
  - Cause: a file matched by two modules' globs (or `**`) backed edges of either; an X->Y import/call passed on any symbol present in X.
  - ⇒ Files owned by >= 2 modules are `contested` (why `overlap`, reported in verify.json); module->module import/call needs the symbol defined in `to` (path component, else `git grep` + definition-line regex; why `nodef`).
  - ⚠Config/DI and external ends are exempt — HTTP / cross-language wiring must be drawn as kind=config. ⚠A git grep error means not defined (fail-closed).
  - ★A URL symbol (`/codebook`, `://`) skips `nodef` and the edge is estimated (`is_route`, `est_of`): without it a real Spring + frontend project map went 73/73 → 59/73, all 14 drops being real FE→BE HTTP calls.
- **Arch flow HTTP hop proved nothing about the BE route** (`arch_flow.verify_flows`, why `noroute`).
  - Cause: a module->module step with a URL symbol skipped `nodef`, so any FE call passed to any BE module.
  - ⇒ Such a step needs `to_evidence` (the BE mapping line, a file owned by `to` only); `_be_routes` joins class/`prefix=` prefixes with method paths within ±ARCH_K and `route_match` compares from the end.
  - ⚠The suffix match is a heuristic (base paths, params, open `/x/` + id tails), not router resolution. ⚠Express mounts (`app.use('/api', router)`) in another file are not resolved.
  - Stores drawn before this check have no FE->BE steps, so nothing regresses; redraw the map to get them.
- **Arch `nodef` missed class attributes, import aliases and file names** (2026-10-12, `arch_sym.defined_in`).
  - ★9/87 flow steps of the Chouette map were false `nodef`: `_GET_ROUTES` (class-body attr), `pipeline_save` (`save as pipeline_save`), `index.html` (cut to `html`).
  - ⇒ (`ast`, .py only, unparsable = no) class-body Assign/AnnAssign/def counts; an import `X as sym` in the evidence file checks `X` in `to` only when its module is a file of `to`; a symbol equal to an owned file's name/path is defined.
  - ⚠Shared by map edges and flow steps (`defined_or_alias`) — change it once. Negative tests: undefined attr, alias to a missing name, file not in `to`.
  - ★Java (a Spring Boot + Lombok repo, 2026-10-15): of undeclared call names used >= 3 times ~54% were record components, ~1.4% Lombok, the rest JDK calls. ⇒ `.java` files of `to`: a record component counts only if the evidence file names the record type (`ev`); `getX`/`isX`/`setX` need field `x` + @Getter/@Data/@Value (@Setter/@Data) on class or field; `builder` needs @Builder; Lombok too needs the evidence file to name the class, and `AccessLevel.NONE` turns the accessor off. ⚠Without the type-name check `list.size()` / `obj.getId()` / `WebClient.builder()` pass on any record / @Data / @Builder class.
- **Any `chouette/structure_lang_*.py` becomes a language plug-in** (2026-10-05, `structure_plug.plug_load`, filename glob).
  - Cause: plug-ins are found by name, not by an import list, and imported while `structure_scan` is still loading.
  - ⇒ Name helper modules anything else; a plug-in imports only modules earlier than `structure_scan`. A failing one is skipped with a warning.
  - ⚠Never name a non-plug-in file `structure_lang_<x>.py`; it is executed at import and its exts join `STRUCT_EXTS`.
- **A template `preview` plug-in renders the body only — escaping is its job, sandboxing is not** (2026-12-19, `structure_lang_jsp`, `tpl_el`).
  - Cause: the plug-in turns repo text + a person-typed mock into HTML; one unescaped value path is an injection into the popup's iframe.
  - ⇒ Every EL value goes through `_esc` (html.escape) except `<c:out escapeXml="false">`; `Safe` marks only already-escaped text (fn:escapeXml, captured bodies). The envelope/CSP/`inert` stay in `tpl_html`.
  - ⚠`structure_lang.py` handles `.jsp` before plug-ins, so registering `.jsp` must not add a `scan` (treemap stays one cell). Loops/steps/output are capped (`LOOP_MAX`, `STEPS_MAX`, `OUT_MAX`) — never iterate an unclamped `end`.
- **A JSP include fragment broke the preview from its first custom tag in an attribute** (2026-12-20, `tpl_jsp_parse.JspDoc._tag`).
  - Cause: a fragment has no `<%@ taglib %>` (its includer declares them), so `<my:x key="a"/>` inside `title="..."` was text and its quotes flipped the start-tag quote state for the rest of the file.
  - ⇒ Inside an HTML start tag (`hs is not None`) an undeclared prefix is parsed as an action tag (rendered as nothing there, one note per prefix).
  - ⚠Outside a tag an undeclared prefix stays text — `<p:x>` there may be real markup (XML, SVG namespaces).
- **C/C++ `#if` parses only the first branch** (2026-10-05, `structure_lang_c`).
  - Cause: both branches of `#if/#else` often open the same block (`{` twice, one `}`), so reading both breaks brace depth.
  - ⇒ The first branch is kept (`#if 0` / `#if false` hand it to the next), the other branches are blanked (lines kept).
  - ⚠Declarations only in an `#else` branch are missing from the treemap — expected, not a bug.
- **Kotlin `enum class X` became a node named «class»** (2026-10-05, `structure_lang._JAVA_CLSDECL`/`_java_scan`).
  - Cause: the keyword alternation matched `enum` and took `class` as the name — ★9 duplicate «class» nodes in 3 files of one Android repo. The method scan also dropped newlines (`Marker\ndata` → one token) and took the first decl in a `;`-less Kotlin header.
  - ⇒ Lookahead `(?!(?:class|interface)\b)` so the match lands on `class X` (the `enum\s+$` prefix check sets the kind); newline adds a space to the scan buffer; the last decl before `{` owns the body.
  - ⚠Do not add `enum`/`data`/`annotation` etc. as decl keywords — they are modifiers before `class`.
- **A settings row that has no effect in the current state is disabled, not hidden** (2026-10-05, `web/js/90-settings.js` `cfgSet(..., dis)`).
  - Cause: «Also when this tab is visible» with session alerts off, and the target burn rate outside «Auto», were clickable and did nothing.
  - ⇒ Pass the reason as `dis`: the row dims, its controls are disabled, the reason is the title. Internal-path rows (hook folder, port, compact history) live under the «Advanced» fold (`chouette.cfgadv`).
  - ⚠Never drop the pref key when moving or relabelling a row — only layout and labels change.
- ★**81h `mmdSeqSvg` object 4th arg is for the 84k arch flows only** (2026-10-02; 84k passes `{tag: 1, fit: 0.75}`).
  - Cause: the same renderer draws the markdown preview (81e); md preview output is pinned by tests.
  - ⇒ Extra looks are opt-in by an object 4th argument; no tag and `tag = 1` stay byte-identical.
  - ⚠Never pass the object from 81e — md preview must stay byte-identical.
- ★**81e `mmdSvg(g, L, key, tag)` 4th arg is for the 84j arch diagram only** (2026-10-02: edges in `<g class=mmdfe data-c>`, nodes `data-p` / `<title>`, `box3d` subgraphs, shape `comp`).
  - Cause: the md preview draws with the same function; its output is pinned (FLOW/ARCH sha256 in `tests/test_structure_mermaid_js.py`).
  - ⇒ Hooks only when `tag` is truthy. `L.edges` carry no model index, so `data-c` is found by the edge's from/to — callers make one edge per pair.
  - ⚠Never pass `tag` from `mmdBlock`. ⚠Path and label are wrapped separately (same `data-c`) so labels stay above lines and nodes.
  - ⚠`box3d` subgraphs draw the title at the left: `mmdLayout` moves the title wall (`tr`) to match — a centred wall let lines cross the drawn name.
  - Tag mode places labels itself (`mmdFlPlace`, not 81g's on-line pill): beside a run, clear of nodes/titles/labels/bounds; none free = number badge + legend column (viewBox widened).
    - Each step (pill spots · badge spots · slide) first takes a spot clear of other edges' lines too (a pill on another line reads as its label), else a plain free spot. ⚠Do not make the line check hard — it would turn pills into badges.
- ★**md split scroll anchors are separate `.mdln` markers, not attributes** (2026-09-29, `web/js/00-core.js` `md(src, doc, ln)`). Tests pin `md(text,1)` output byte-for-byte (`<h1>…</h1>`), so a `data-ln` on block tags broke them. ⇒ Only the split view passes `ln`; each block gets a zero-height `<i class=mdln data-ln=N>` before it. ⚠Never add attributes to md()'s block tags; chat and doc output must stay identical.
- ★**md split scroll stopped at 0.969** (2026-09-29, `web/js/81c-structure-fold.js` `strMdPairs`). An anchor below a pane's max scrollTop is unreachable, and it made the `end >= last` check drop the scroll-end pair. ⇒ Compute `end` first; keep only anchors strictly below it on both panes. ⚠Always append the end pair, or bottom never maps to bottom.
- ★**Split grip arrows also moved the tree selection** (2026-10-21, `web/js/81i-structure-split.js` `strSplitKey`). The `.srt` grip sits inside the file tree, and 81b `strTreeKey` also handles ArrowLeft/Right. ⇒ `strSplitKey` runs in the capture phase and calls `stopPropagation` on keys it handles. ⚠Do not move it to the bubble phase and do not drop `stopPropagation`.
- ★**Structure «tests only» filter left the screen stuck empty** (2026-09-25; in a project with no tests the code-filter select itself was not drawn, so there was no way back). ⇒ Code filter `#strtf` and colour `#strax` (web/js/80-structure.js:443,449) live in `head()` (80-structure.js:454), which draws every state: loading/error/empty. ⚠Even when adding a new structure state branch, never draw outside `head()` — the select goes missing.
- Code filter `tests=0|1|only` is **server mode** (`_struct_tmode`, structure_scan.py:61) — the server applies area sums and the cell cap. It is part of the cache key (`STRUCT_RULES_VER`+`_struct_tmode`, structure_snap.py:51). ⚠Do not revert to client-only filtering — it disagrees with the server aggregates.
- ★**Right after reconnect the structure tab did not switch to another session** (2026-09-25; `bootView` drew before the first `/api/state` (SESS=[]) and nothing redrew it afterwards). ⇒ `poll()` (95-poll.js:23) redraws the structure tab only when `strSessKey() !== strSessSig` (80-structure.js:248,249,419). ⚠Never redraw on every poll without the session-key comparison — open cells and scroll flicker.
- ★**Structure tab `cat-file --batch` feeds stdin from a thread and is killed at the deadline (`STRUCT_GIT_TIMEOUT`×3)** (2026-09-25 review). Writing every sha before reading filled git's stdout pipe and the write blocked forever (★measured: 18k sha/738KB blocked · 3k passed) — it holds a git slot (cap 3), so 3 of them starve all viewer git. ⇒ A failed git step (slot wait, deadline) is not put in `_struct_blob_cache`; a result with a failed step is returned as `incomplete` for this response only and not written to the memory/disk «out» cache (in a quiet repo the key does not change, so incomplete history survived restarts). Test `tests/test_structure_git_batch.py`.
- ★**«source / test» pair in the structure panel** (2026-09-23).
  - `/api/structure/pair?path=&file=` → `structure_pair()` (`chouette/structure.py`) · pure matcher `_struct_pair_match()` (`chouette/structure_pairing.py`). Rules by strength: `mirror` (`src/main`↔`src/test`) · `dir` (same/child folder·`__tests__`) · `name` (`test_x`·`x_test`·`.test/.spec`·`FooTest(s)/IT`) · `ref` only when no name match exists (top 5 · dimmed on screen). `ref` is **real references only**: py = import statements + real calls like `chouette("usage")` after `tokenize` strips strings and comments · java/kt = a used `import <FQCN>` or a same-package word use outside comments/strings · js/ts = resolved import/require paths (`./`·`@/`).
  - ⚠Do not revert to loose `\bName\b`/quote matching — a `"usage"` inside a string was picked as a pair (`_struct_pair_targets`).
  - ★**ref order = use count** (2026-09-24). Cause: ordering only by via (import>package) put a config test (2 uses) at the top for a controller in a Spring repo.
    - ⇒ `_struct_pair_targets(..., uses)` counts the names a reference binds (java class name · py import/alias·`S = chouette("x")` · js import name) in the code minus import statements. Sort by `-uses` (ties keep the old order), then top 5. Screen «reference · import · N times».
    - ⚠The count only orders; it does not decide pairing — a reference with 0 uses stays.
  - Screen: `.strpr` list under the function-cell panel (`strPairBox`) → click opens the split popup `.strsp` (main code left · test right, `strPop.pair`). Independent of the test toggle.
  - ⚠Path confinement is the same `_struct_src_root`·`_struct_src_rel` as `/api/structure/src` — never remove it. ⚠Current tree only (not past snapshots) · 400-line cap per column (`STRUCT_SRC_MAX_LINES`). ⚠`.go` is outside `STRUCT_EXTS`, so it has rules but never appears in the list.
  - ★Measured: `chouette/usage.py`→`tests/test_quota_who.py` (ref) · `…/src/main/…Controller.java`→`…/src/test/…ControllerTest.java` (mirror) · `x.ts`→`x.test.ts` (dir). A Spring repo's main java 1,146 = mirror 122 · name 113 · ref 690 · none 221; 10 sampled refs, 0 false positives (all really used in code — but they are «tests that use it», not «that class's dedicated test»). ref fallback = ~55ms per source (cap 1,500 tests).
- ★**The structure tab shows code and changes** (2026-09-22).
  - New API `/api/structure/src` (`structure_src()`). The point in time is read as-is from git `show <rev>:<file>` · tar/bak · current file, in that order; **if unavailable it says so: current file + `exact:false` + screen text** (never pretend). Cap 400 lines (★measured 588-line function) · disk cache only for immutable points (`kind="src"`).
  - ⛔**Never remove path confinement — without it this is arbitrary file read.** ① allow-list is `_struct_warm_targets()` only ② reject `..`·absolute paths·unknown extensions ③ final `realpath` check that it is inside the project (symlinks are caught here). ★Measured rejections: `../../etc/passwd` · `/etc/passwd` · `path=/etc` · `path=/Users/<user>/<workspace>`.
  - The body is in **popup `#spop`**, not the panel (same convention as `#dpop`: `body.spop` · ✕ · Esc). It is outside `.wrap`, so the 2.5 s poll cannot erase it. ⚠While the popup is up the canvas width reads 0, so **redraw on close**.
  - ⚠Without `min-height` on `.strpn`, at 400px the list **collapses to 21px** and disappears (★measured content 133px). The diff table is the same `table.sbs.uni` as the work log (`strEdRows` uses the same algorithm as `editRows` :13135, 600-row cap — **never fix only one side**).
- ★**Structure code/changes open in a real window, not a modal** (2026-09-22).
  - ⇒ `strPopOpen` opens it with `window.open` and copies the main document's `<style>` in (there is no separate CSS file). Drawing targets the document chosen by `strPopDoc()`.
  - ⚠If the popup is blocked it falls back to the old overlay `#spop` — do not delete that markup.
- ★**Cells changed at this point get a blue border** (2026-09-22). Gold stays «new cell» as before.
  - ⇒ When `strLastOf(a,f) === strSi(a)`, cell border `#5aa9e6`; the child list gets a «changed at this point» badge (`.strfl u.chg`).
- ★**The treemap was one colour and clicking a cell meant nothing** (2026-09-22).
  Cause: the only colour axis was churn, and **0 edits was 73.1% in Chouette · 87.5% in repo-B · 83.2% in repo-A**. One of the largest cells, «+N more» (area cap 60), had a dead click.
  ⇒ ① the server attaches `last` (snapshot index of last change) per function and the default axis is **«recent change»** (`STR_AGE` = ratio **relative** to the previous snapshot · colour ramp stays `STR_COL`, legend text follows the axis) ② group-cell click = drill into that area + `?full=1` (`STRUCT_FULL_FNS`=400) ③ function-cell click = metadata panel (`file:line`·line count·churn·last change·line-count sparkline).
  ★Measured by canvas pixels, darkest colour **33.8% (edit count) → 19.4% (recent change)** · «Other» drill-down 60 cells → 227 (0 groups). ⚠Do not lift the cap on the full screen — repo-A 13,485 functions = 22MB response.
  ⚠**Never put source bodies in the panel** (rule 1: metadata only). ⚠Area drill-down was kept and only function cells moved to the panel — merging them removes the way to see a large area large.
- ★**The structure cache was memory-only, so every restart was fully cold — disk cache + idle warm-up** (2026-09-22).
  ⇒ `~/.mailbox-mcp/struct-cache/*.json.gz` (temp file + `os.replace`). Three kinds: immutable snapshots (`blob` = git sha·tar·bak) · per-file parse of the current tree (`fcache`) · final response (`out`). Cap 200MB/30 days; cleanup only in the warm-up thread. `_struct_warm_loop()` warms the union of session `cwd`+`repos` **one at a time** and adds `warm` to the response.
  ⚠Mix the versions (`STRUCT_DISK_VER`·`STRUCT_RULES_VER`) and the plug-in hash (`STRUCT_PLUG_SIG`) **into the filename hash** — with only an in-body `rv` check, two versions overwrite the same file in turn and neither hits. ⚠Warm-up «idle» counts human input only (see the `/api/act` entry above). ⚠Read failures are silently ignored and recomputed.
  ★Measured cold → new process: Chouette 2.49→0.01s · repo-B 4.50→0.05s · repo-A 4.14→0.05s. `total`, top areas and churn distribution all identical. Editing one file re-parses **only that 1 file** (0.12s). Cache for 6 projects 4.4MB.
- ★**Every commit made the structure view cold again** (2026-12-23, `structure_snap._struct_git`): first open after a commit 6.2 s, with all snapshots already on disk 0.35 s.
  Cause: the 10 points were spread evenly over the last 400 commits; that window slides by one per commit, so 7-8 picks changed and each was parsed again (0.6-1.2 s each).
  ⇒ `_struct_pick`: newest + every step-th commit counted from the root (`rev-list --count` only when the log window is full). ★60 commits in each of 4 repos: 440-450 parses → 60.
  ⚠Do not go back to spreading over the window, even to keep its oldest commit. The view now has 9-10 points for a long history, 6 or more otherwise. Tests `tests/test_structure_pick.py`.
- ★**Vendor name lists and tests swamped the structure — split by content and added `?tests=`** (2026-09-22).
  Cause: the name/version rule caught only `ace-builds-1.2.6`, so repo-A's `template/js` 18,434 lines (jindo·FusionCharts·dhtmlX) rose to the top areas; in repo-B `src/test` 111,052 lines beat `src/main` 96,315 for 1st and 2nd.
  ⇒ `_struct_vendor_blob()` = **content check** (longest line 500 · mean 200 · over 4,000 lines · licence header in the first 40 lines) + `_struct_is_test()` = path/filename. `/api/structure?tests=0|1` (**default 0**); with `tests=1` areas carry `test:true`. Every snap has `excluded{vendor,vendorLines,test,testLines}`.
  ⚠The content check is **js/ts family only** — generated JSP and large Java are the real code. Keep the name/path rules alongside it.
  ⚠When rules change, bump `STRUCT_RULES_VER` — it is in the cache key (with `tests`). ★Measured tests=0: repo-A `template/js` 18,434→4,714 (2.2%) · `test/*` gone from repo-B's top · Chouette 19,574 unchanged.
- ★**The structure parser missed the «main language» — added `.java`·`.jsp`, dropped static vendor js** (2026-09-22).
  Cause: extensions were only `.py/.js/.ts/.tsx/.jsx`, so repo-B's java 1,675 · repo-A's java 1,352 + jsp 400 were dropped wholesale. ★repo-A's 562,705 lines were almost all vendor js like `ace-builds`, hence churn 0 for 99.5% (87.2% after the fix).
  ⇒ ① `_java_scan()` = brace-depth scanner (names are **`Class.method`** · on breakage only that file is dropped and counted in `snap.skipped`) ② `.jsp/.jspf/.tag` = **one file = one cell** ③ `STRUCT_VENDOR_VER` (`<name>-<version>` directories) excludes 1,409 js files (36.7MB).
  ⚠Vendor exclusion is **js family only** — `lib` in `.java` is a package name, and `src/lib`·`src/assets` are app code (14 repo-B `frontend/src/lib/*.ts` files were lost).
  ⚠Do not revert `STRUCT_DIR_MAX_SHARE` to 0.7 — `src/main/java/com/<company>/…` collapses into two cells, `main` and `test`. ★Cold: Chouette 2.4s · repo-B 6.9s · repo-A 4.6s (minutes before vendor exclusion).
- ★**Structure project chips select «one only»** (2026-09-22).
  ⇒ Chip `onclick` **replaces** rather than toggles (`strOn = [p]`). `strOn` is still an array, but holds one.
  ⚠The merged path in `strBuild()` (`merged:true`) is **not used now** — keep it (for when multi-select is needed).
- ★**The structure treemap is a single `<canvas>` — do not revert to DOM cells** (2026-09-22).
  Cause: 380 cells (★measured in Chouette) and playback redraws everything every 0.6 s — creating elements runs layout that many times. ★canvas measured frame median 0.30ms · max 0.70ms (380 cells · dpr 2).
  ⇒ `paintStruct` (structure tab = `mainView 'struct'`) emits only the shell as HTML; `strSquarify` (own implementation · no library) → `strLayout` (outer = area · inner = function) → `strDraw` draws cells. Hover uses a **reverse coordinate index** over `strRects` (scan from the end so function cells are on top).
  ⚠If `area.more` (functions omitted by the 60 cap) is not drawn as a «+N more» cell, the area sum disagrees with `area.lines` · ⚠`snap.partial` is drawn with a dashed border (otherwise a step reads as «growth») · ⚠the target list uses **only `cwd` paths** from `SESS` — conversation content never goes on this screen.
  ⚠`/api/structure` is 2–4 s cold — responses go in `strCache[path]` and the slider/playback read only the cache (do not hang it on the poll).
- ★**Never hard-code the canvas height — give it all remaining vertical space** (2026-09-22).
  Cause: fixed `STR_H = 470` drew the canvas at 1696×**470** and left 710px idle below it (★measured feed 1180px).
  ⇒ The structure tab is a vertical flex `.strtab` — header, two chip rows, exclusion line, legend, slider are fixed; only `.strwrap` is `flex:1` (floor 320px · **no cap**). `strDraw` reads `clientHeight` every render and a `ResizeObserver` (coalesced into one rAF) redraws. ★Measured viewport 600/900/1200 → 318/544/844px (= feed − fixed 181 − border 2).
  ⚠In a hidden tab `clientHeight` is 0 — **return without drawing** (drawing at 0 collapses the canvas). ⚠CSS height and `cv.height` are separate (`cv.height = H*dpr` + `setTransform(dpr…)`; at dpr 2, 856×844 → 1712×1688).
  ⚠The «Include tests» toggle value is **part of the `strCache` key** (`path\n0|1`) — without it, toggling shows the old result. Excluded counts show `snap.excluded` as one header line (omitted for old servers without the key).
- ★**A session's repos are already in `sessions[].repos` — never collect only `cwd`** (2026-09-22).
  ⚠An earlier note saying «`repos` is empty» was **wrong** (★measured: all 4 sessions had 1–2 each). Check `curl -s .../api/state` yourself before changing it.
  ⇒ Two chip rows: top = session (+all) · bottom = union of `cwd`+`repos` (multi-toggle). With several on, `strBuild()` merges into **3 levels** (project → area → function); with one, the response object is used as-is, **2 levels unchanged** (no regression — 17,268 cell coordinates compared, 0 mismatches).
  ⚠Snapshot times differ per project — the time axis is the **union**, each project shows «latest at or before that time» (step-wise). Before a project's first snapshot, **omit it rather than draw 0** (it did not exist yet).
  ⚠Cold is 1.5–4 s per project — call `strFetch` **in parallel** and draw as each arrives (waiting for all leaves the screen blank that long).
- ★**Cutting time-series sources to «latest N» makes churn all 0 — sample evenly along the time axis** (2026-09-22).
  Cause: the 10 `backup/*.tar.gz` all covered 70 minutes of one day (08:11~09:21). Drawing 20 days from them gave churn 0 for 356 of 365 functions (97.5%).
  ⇒ `backup/old-baks/*.bak-*` (37 plain files · 9/02~) joined the candidates and `_struct_spread()` picks 20 by **farthest-point sampling**. ★Result: churn 0 for 66.3% · max 8. Labelled ones (`bak-rooms-073308`) have no date in the name, so mtime is used.
  ⚠`old-baks` hold only `chat_server.py`, so `total` at that point is not the whole project — told apart by snap `partial`·`files` (threshold **90% of the current tree's file count**).
  ⚠Do not use «closest to evenly spaced target times» — targets in empty stretches collapse onto one point and duplicate, and filling gaps from the front ends up picking only the dense stretch. ⚠`_struct_label` adds the year when years differ (otherwise multi-year commits read jumbled, `9/25 → 5/24`).
- ★**Drill-down (`full=1`) never folds `rest` into «Other N files»** (2026-10-05: inside chouette the «Other 90 files» cell, 6272 lines, did nothing on click).
  - Cause: `strClick` drills only once (`strFull` already 1), and `_struct_rest` still folded past 40 files, so the cell had no deeper level.
  - ⇒ `_struct_group` passes `len(tail)` as the rest cap when `maxf > STRUCT_MAX_FNS`. ★chouette: 41 rest entries → 130, 9.5KB → 55KB per area (`tests/test_structure_rest.py`).
  - ⚠Keep the 40-file cap on the full screen — every area would carry every file.
- ★**Drill-down list starts folded, inside the map** (2026-10-05: the open list's 3/5 share cut the map 499 → 188px; a folded card as its own row still cost 73px). ⇒ `.strpnC` is rendered inside `.strwrap` on the zoomed area's 20px header band (80-structure.js) — map 575/535/531px before and after at 900/1100/1440; «Show list» (`chouette.strpnl`). ⚠The `:has(.strpnL)` split rule must skip `.strpnC`, or the folded panel still takes 3/5.
- **«Architecture» request done = a map with a new commit, not «a map exists»** (84j `archSentDone`).
  - Cause: a request sent from a «stale» map already has modules on screen; «has modules» would close it at once.
  - ⇒ `ARCH.sent.base` keeps the commit on screen at send ('' when empty); done = modules + commit ≠ base. Completion sets `ARCH.done` (tab dot + line above the map), no notice.
  - ⚠Not `toast(c)`: card toasts are server bell history and their click posts a read key to `/api/cards/read`.
- **arch-map runs from a project with its own pipelines leave no `plrun`** (`chouette/arch_track.py` `runs`, `48h-pipeline-chouette.js`).
  - Cause: `hooks/plf_store.py` `_project` never borrows another project's pipelines when the cwd has its own, so arch-map (defined in the Chouette repo) gets no runs.json entry.
  - ⇒ Chouette derives the run from live `[pl:arch-map/…]` stage tags (sub · plm · Agent targ) + the pending store dir → state `archRun`.
  - ⚠Do not «fix» it by writing pipeline files into the user's project.
- **A finished arch-map run kept showing «Analysing · 4/4 · Verify»** (`chouette/arch_track.py` `_finished`).
  - Cause: the orchestrating session stays busy with other work, so its signs (closed run's plm, lingering labels) plus the 180s carry-over kept the run alive; nothing looked at the gate result.
  - ⇒ A run ends once the target store has a verify.json newer than every start sign of the run, and the run record closed after it or no tagged subagent / Agent call is live. The carry-over skips such runs.
  - ⚠Do not compare against the fallback t0 (`now` on first sight): only real start signs (plrun t0, sub age, pending plan.json, carried t0) may keep a run alive past a result.
- **Issues window `chouette_checks` runs its events through the opener** (`web/js/84l-structure-arch-checks.js` `ARCH_CW_JS` → `archChkWinEv`).
  - Cause: the window is about:blank written by the viewer; a row click opens the code popup with `window.open`, which needs the clicked window's user activation.
  - ⇒ A script inside the window forwards click/change/keydown to `opener.archChkWinEv(e, window)`; the handler acts only when `ARCH_CW.w === w`. Repaint is `innerHTML`, so `archChkWinPaint` saves and restores the list `scrollTop`.
  - ⚠Do not attach parent-realm listeners to the window's document instead — the code popup can be blocked. ⚠Any new repaint path must keep the scroll restore.
- **Deleted worktrees left project chips behind** (Structure · Pipelines · mail-watch lists all read `80 strProjList`).
  - Cause: sessions keep their `cwd`/`repos` after the folder is removed, so every old worktree stayed a chip.
  - ⇒ `/api/state` `projGone` (`chouette/state.py` `proj_gone`, isdir memo per path `PROJ_DIR_TTL_S` 30 s) → `PROJ_GONE`; `strProjList`/`strDefProj` skip those paths, a selected gone project re-picks the default (Structure) or the first listed one (Pipelines).
  - ⚠Filter chips only — session rows, timeline and history keep the gone folder's sessions.
- **Architecture map back from another tab sat at the top-left** (84j `archPaint`, 84j7 `archMmKeep`·`archMmPos`).
  - Cause: every main tab paints into the shared `#feed`; returning rebuilds `.archmap` at 0,0, `keep('.archmap')` finds no old node, and `archMmFirst` never re-centres a seen view.
  - ⇒ The capture scroll listener stores `[scrollTop, scrollLeft]` per view key (`archMmVk`: map identity + focused module); `archPaint` restores it when no `.archmap` is in the DOM, before `archDiagram` copies `box._arsm`.
  - ⚠Record on every scroll event, not inside the rAF throttle — the last position before leaving must win.
  - ⚠A view-key change (focus → overview) must also take the saved entry (`archMmPick`): the carried `.archmap` scroll is the other view's.
- **Map provenance (platform · model · session) must not be forgeable by the drawing model** (`chouette/arch_prov.py`).
  - Cause: the agent may write anything under `arch/<key>/<commit>/`; a self-declared model there proves nothing.
  - ⇒ Stored in `arch-prov/<key>/<commit>.json` (written only by Chouette), sid from the run Chouette tracked, models observed in transcripts (`message.model` · Codex `turn_context`), bound to verify.json mtime (±2 s).
  - Fallback after a restart: exactly one plmark arch-map run whose session `cwd` is the repo (or its store dir) covering verify.json mtime, within `PROV_LATE_S` (6 h). ⚠Not runs.json `proj` — that is the pipeline owner (the Chouette repo).
  - Capture also runs from the `runs()` gap loop: a run usually ends with no live sign left, so `_finished` alone missed it.
  - ⚠Unknown is never guessed: zero/several candidates, a sid in two accounts, or a vt mismatch -> `prov: null`. ⚠Never read map.json or files under the store dir for it.
- **Cross-repo arch-map runs showed «Drawn by: unknown»** (`arch_prov._targets` · `_run_of` · `_tagged`).
  - Cause: the late match compared only the run's `cwd` (the requesting repo, not the target); an open run's `t1` is the verify stage start, so verify.json a minute later fell outside `t1 + 5 s`; a session whose cwd owns pipelines keeps no arch-map run in runs.json at all.
  - ⇒ The sid's page request (`pl_reqs.req_repo`, passed in as `req` by `arch_map._prov`) also names the target; an open run's window ends at its newest tagged agent end; with no run, one requested session's `[pl:arch-map/…]` agents spanning vt (earlier stages joined back within `PROV_GAP_S`).
  - ⚠No request for the repo -> never credited, even when a session's agents span vt at the same time.
- ★**Warm-up filled the structure result memory cache** (issue #17 · `_struct_out_cache` ~55 MB live, bound ~126 MB; one repo pair 25.0 + 20.8 MB).
  - Cause: `_struct_warm_loop` called `structure()` like a screen request, so warm-loop order decided which of the `STRUCT_CACHE_N` cells stayed in memory.
  - ⇒ Warm-up calls `structure(..., mem=False)`: disk write only, memory neither filled nor touched; the next screen request is a disk hit (no rebuild).
  - ⚠Do not drop `mem=False` from the warm call — `tests/test_structure_warm_cache.py`.
- ⚠**A drill-down click must not move the clicked node** (UX sweep 2026-10-26: first-sight hub centring moved it up to 195 px). Click anchor and pad now apply to the overview only; the HTML focus layer (84j9) opens without scrolling.
  - ⇒ `archDgClick` records the node's spot (`archMmAt`); `archMmFirst` scrolls so the new hub keeps it (`archMmStay`); short focus content gets a top/bottom pad (`ARCH_MM.pad`, re-applied on repaint). Centring is only the fallback when no click anchor exists.
  - ⚠Do not re-centre on first sight — `tests/test_struct_arch_minimap_js.py` `DrillDownKeepsClickedNode`.
- ⚠**A focused control can land under the sticky `.archtop` header** — browsers ignore sticky headers when scrolling a focused element into view.
  - ⇒ `.archmap{scroll-padding-top:var(--archtop-h)}` (`web/css/79-structure-arch.css`; header measured 87 px at 900/1100/1440)
  - ⚠Keep it — `scripts/screen_check.mjs` keyboard walk (Tab ×30 per tab) fails with `focus hidden: tab struct … (covered by div.archleg)` without it.

## Map opened at 0,0 after a project switch (`84j archPaint`, `84j7 archMmPick`)

- Cause: the saved per-view scroll (`ARCH_MM.pos`) was picked only when `same` (same project); `archMmFirst` skips maps already seen, so a seen map reached from another project kept no scroll at all.
- ⇒ run `archMmPick` without `same`; only the carried old-scroll key (`od`) still needs `same`.
- ⚠Live checks: the page reloads itself after a restart (new build), which resets `ARCH_MM` mid-test and reads like the bug — compare `performance.timeOrigin` before and after.

## Deviation filter bypasses the flow tree (`84j archDevListHtml`)

- Cause: inside the flow tree's steps (84j6) a deviating edge never showed its `.archdev` reason badge.
- ⇒ the «N outside {s} flow» filter renders its own flat list (`archDevListHtml`), not `archEdTreeHtml`.
- ⚠Do not route the filtered list back through the tree — `tests/test_struct_arch_devfilter_js.py` `test_R2_R3_filtered_list`.

## Band title walls an edge into a member's top (`81e-structure-mermaid.js`)

- Cause: a centred band title sits over the top-centre port of a member box, so the router treats it as a wall and detours or drops the edge through the title.
- ⇒ the title moves left/right off the entry column, or the band widens; `relSmooth` jogs a side-held end onto the side-centre port only when it is >2 cells off.
- ⚠Do not apply the side-centre jog to every edge — ★ARCHITECTURE.md crossings rose 15→20 — `tests/test_mermaid_band_ports_js.py`.

## Edge through band titles and boxes when a group spans a band (`81g mmdRouteAll`)

- Cause: a non-pass group spanning almost a whole pass band is walled for edges from other groups, so the only way is the outer margin; relRoute runs out of `RR_POPS` on every pass and the `mmdRoute` elbow fallback ignores every wall (titles, boxes).
- ⇒ after the relaxed-port retries, a still-null route retries once with group interiors open (`blk.set(base)`: node boxes and titles stay walls) before the elbow. ★real project map: title/box hits 4 → 0, crossings 107 → 112; ARCHITECTURE.md crossings 15 → 15.
- ⚠Do not drop to the elbow first, and do not open interiors for routes that already succeed — `tests/test_mermaid_band_ports_js.py` `test_band_wide_group_routes_clear_of_titles_and_boxes`.

## Clock caps in the mermaid router gave different routes per run (`81g mmdRouteAll` `MMD_BUDGET`, `mmdUncross` `MMD_UNCROSS`)

- Cause: routing stopped at 600 ms (`performance.now`) and `mmdUncross` at 120 ms (`Date.now`); ★live overview (120 nodes · 27 subgraphs · 132 edges) hit the 120 ms cap on every run (uncapped 14.4 s), so the same map drew different routes per run and machine, and the first Structure paint was one ~400 ms task.
- ⇒ `MMD_UNCROSS` = 14000 `mmdCross` calls, checked before each call; pair counts cached in a matrix; strict bounding-box prefilter in `mmdCross`. ★node: mmdUncross 122 → 35 ms, mmdRouteAll 183 → 95 ms, crossings 1359 → 1349; uncapped output byte-identical to the old code (2.5 s).
- ⇒ `MMD_BUDGET` = 2e6 relRoute heap pops (`G.pops`, added by 81g0 `relRoute`), checked per edge as before; over it the remaining edges get the `mmdRoute` elbow. ★pops: overview 115,843 (5.8%), full mode 354 edges 1,321,109 (66%, ~360 ms), ARCHITECTURE.md 4,014, demo layered map 211.
- ⚠Never put a clock read back in `mmdRouteAll` or `mmdUncross`, and keep the prefilter strict (`<`: touching boxes run the exact test) — `tests/test_mermaid_uncross_js.py`.

## Zoom lost or scroll clamped on repaint (`84j8 archZmApply`)

- Cause: every repaint re-emits the cached 1x svg string (`ARCH.svg[k]`); restoring the scroll onto that smaller svg clamps it.
- ⇒ `archZmApply(slot)` re-applies the stored zoom right after the `innerHTML` (archPaint and the archDiagram fill), before `archScrollPut`.
- ⚠Do not move it after `archScrollPut`, and never select bare `svg.mmdsvg` — the `.archmm` minimap clone has that class too — `tests/test_struct_arch_zoom_js.py`.
- ⚠Zoom bar scrolled away vertically: `.archmap` is the scroller and the opaque sticky `.archtop` covers its top, so `.mmdbar` `top:0` sits hidden behind it. ⇒ `top:calc(var(--archtop-sh) - 6px)`, `--archtop-sh` = live `.archtop` height set by `archZmTop` (ResizeObserver, re-observed per repaint).
- ⚠Ctrl/⌘+wheel zoom slid the spot away: the svg grows from its top-left corner. ⇒ 81e `mmdZoomAnchor` shifts the nearest scrolling ancestor by the cursor point's drift (live: < 1px at 182% -> 122%) — `tests/test_mmd_wheel_anchor_js.py`.

## Overview arrow cites an edge that does not join its boxes (`arch_brief.check`)

- Cause: an arrow between two domain boxes can cite a real, verified map edge whose ends sit in other boxes; the figure then shows a link the code does not have.
- ⇒ each cited edge index must be `ok` in verify.json and its `from`/`to` must be in the arrow's from-box/to-box modules; an unreadable commit tree reads «tree unreadable», never «file missing».
- ⚠Do not accept an edge by index alone or in either direction — `tests/test_arch_brief.py` `test_arrow_edge_not_joining_boxes`.

## «Export HTML» menu link opens no tab (84m `[data-arxc]`)

- Cause: removing or repainting the menu inside the click on its `<a target=_blank>` disconnects the link before its navigation runs, so no tab opens.
- ⇒ close the menu on `setTimeout(archXClose, 0)`, after the default action.
- ⚠Do not close it synchronously or call paintStruct in that click handler.
- ⚠The menu wrapper is a span inside `.wvh`: 40-tokens `.wvh span{overflow:hidden}` clips the absolute `.archxm` (invisible, unclickable) ⇒ `.wvh .archxw{overflow:visible}`.

## Flow step to a dict route table fails as «noroute» (`arch_flow.ROUTE_LINE_RE`)

- Cause: only decorator and `.get(`-style lines were route lines, so a step citing `_GET_ROUTES = {"/api/state": _g_state, ...}` had no BE route.
- ⇒ a quoted leading-slash key after `{`, `,` or line start followed by `:` is a route; only the keys are taken (`_DICT_KEY_RE`).
- ⚠Do not take every path literal on such a line — a ternary `? "/a" : "/b"` or a path value `"k": "/v"` is not a route (`tests/test_archflow.py` `test_be_routes_dict_table`).

## Flow step to `@GetMapping(PATH)` fails as «noroute» (`arch_flow._be_routes`)

- Cause: only string literals on a mapping line were paths; a constant argument was unknown. ★2026-11-13 a Spring repo's stored flows: 22/23, the one failure a `@GetMapping(PATH)` step; with the fix 23/23.
- ⇒ A bare identifier argument (method or class mapping) resolves through `_consts`: a path constant assigned once in the same file, on a non-route line.
- ⚠Never resolve a qualified name (`Api.PATH`), a name assigned two different paths, or a named-arg key (`value =`) — a guessed path lets a wrong route match. Unresolved stays unknown, never "" (`test_be_routes_same_file_constant`).

## Stored flow verdicts outlive a verifier fix (`arch_flow.VERIFIER_V`, `load_flows`)

- Cause: `flows.verify.json` was trusted when only `commit` matched, so a store written before the `_be_routes` constant fix kept showing «noroute» for a step that now passes.
- ⇒ `run()` writes `vv: VERIFIER_V`; `load_flows` reads a verdict with `vv` absent or different as «unchecked» until the gate is re-run.
- ⚠Bump `VERIFIER_V` with every change to `why()`/`http_ok`/`_be_routes` or any rule that changes a verdict (`test_load_flows_ignores_old_verifier_version`).

## Focus layer must not repaint the overview behind it (`84j archPaint`, `84j3 archLyHtml`)

- Cause: the focus view used to replace the overview in `.archmap`, so closing it re-laid the map out and lost its zoom/scroll.
- ⇒ the overview is always built as with no module focused (own tests/ents/bp/key, `.archmap inert`); the focus is `.archly` after it, its own scroller `.archlym` (reset to 0,0 on a new focus id). ×, Esc and the backdrop all call `archLyClose`, which restores `ARCH.scope`/`ARCH.lit` from `ARCH.ly0` (taken when the layer opened from the overview).
- ⚠Do not pass `sel` into the overview's key, source or `.archtop`: one byte of difference re-lays it out (`tests/test_struct_arch_js.py` `test_overview_unchanged_under_layer`).
- ⚠≤1060px the detail popover shares cell 1/1 with the layer: keep `.archly~.archdetp` above it (79e).

## Focus view drawn as HTML rows (`84j9 archFhHtml`/`archFhRoute`, 79f)

- Cause: Mermaid laid the focus out by call depth with long-edge dummies, so lines ran through boxes and piled up (★live 67-module repo, one screen module + its 32-step flow lit: 14 boxes, 49 crossings).
- ⇒ HTML rows per band ordered by first step · in · hub · out; orthogonal connectors in row gaps (per-gap lane order from stub constraints, `archFhLanes`) and side gutters for runs over 2+ rows (inner = shorter, then far end). ★synthetic dbuser shape (14 modules, 32 steps, 5 rows): 17 crossings, 0 box hits at 1100 and 900.
- ⚠No flow lit = hub edges only; never draw unrelated modules. A reverse pair shares one line (one crossing, not two).
- ⚠Gaps are sized from `need` and re-measured (wrapping moves with the gutter padding): do not drop the measure → route loop or lanes squeeze into one line.
- ⚠Keep boxes one fixed height and rows/boxes unpositioned — sub-rows are split by offsetTop against `.archfh`.

## Focus connectors get one port per end (`84j9 archFhPaths`, `archFhQuality.overlaps`)
- Cause: every end sat on the side centre, so a hub's in-edge from the row above and out-edge to it shared one vertical (★repro: 23px drawn twice); the strict crossing test never counts collinear runs, so quality read 0/0.
- ⇒ Ends on one (box, side) are spread at `x + w*(i+1)/(n+1)`, sorted by the far end's x (gutter ends: the gutter x); the same port x feeds the lane stubs. `archFhQuality` counts `overlaps` (collinear axis runs from different lines > 0.5px). ★dbuser shape at 1100/900: crossings 17 → 27, overlaps 54 → 0 (the old count hid crossings inside shared stubs).
- ⚠Do not go back to `cx()` for ends; do not drop `overlaps` from the tests — crossings alone cannot see this.
- Two-way pair: b → a reused the a → b line (arrow heads on both ends); in/out colours differ, so on screen it was still one line drawn over another. ⇒ each direction routes on its own; straight neighbours split by ±`ARCH_FH.RV`; ports of one gap (row r bottom, row r+1 top) closer than 3px are nudged 6px. ★dbuser: crossings 27 → 31, overlaps 1 → 0.
- ⚠Do not merge reverse edges onto one path again.
- Gap nudge also pushed a box's own spread ports onto its clamped right edge (★real shape, 47px hub: 5 ends on one x, overlaps 28). ⇒ nudge only against other boxes' ports, alternate ±6px, keep the spread x when no slot is free.

## Focus hub band splits into callers / hub / callees (`84j9 archFhPlan` `r.sp`)
- Cause: a band holding the hub drew in one line, so every hub link was a U-turn through the gap above (stacked lanes; direction readable only at the arrow head).
- ⇒ `r.sp = [callers only, [hub], rest]`; 84j9 renders `.archfh-bx.sp` with one `.archfh-sr` flex group per part; `archFhMeasure` still splits lines by offsetTop, so routing is unchanged. v1 (no bands) already has In / Out rows and is not split.
- Stacked boxes in adjacent rows still bent (spread ports rarely share an x). ⇒ `archFhPaths` moves one end's port over the other when it lies inside that box (6px in) and no port is within 6px (same side) / 3px (same gap): a straight vertical. ⚠Gutter links keep their bends.
- Many links on one side read as a comb of arrow heads. ⇒ `archFhPaths` bundles 3+ adjacent-row links on one (box, side) with the same direction and kind (`data-k` + dashed): one port, one gap lane (one `it()` item), so they merge on one run into one trunk. `archFhQuality` skips overlaps inside one `p.bd`. ⚠A box right under the port joins the bundle: left out, its straight line crossed the run. ⚠Gutter links never bundle.
- Badged links on one trunk: a lit flow badges every link, so a hub's 3+ same-kind links bundled into one vertical run and the badge pass stacked their numbers in pairs beside it (no line to tell them apart). Also the gap nudge (±6px) landed ~1px from a sibling port on a crowded side. ⇒ a link with a badge (`lab`, from `.mmdfl` in `archFhRoute`) never bundles; a nudge must stay half a spread step from every sibling slot, else a quarter step, else the spread x. ★hub with 2 in + 9 out: shared vertical runs 28 → 0, min gap 16px; real lit shape crossings 31 → 0, shared runs 67 → 0; dbuser crossings 30 → 30, min gap 3.6 → 4.1px.
  ⚠Do not let badged links bundle again. ⚠Ports cannot spread past the box: a 47px hub with 19 ends keeps ~2px gaps (width is the layout's).
- ⚠Two-way and flow-only neighbours go below (a module both calling and called is not «a caller only»). ⚠The test `LAY` stand-in must start a line per `r.sp` part, or tests route a layout the page never draws.

## Focus layer: one zoom, modal focus, light colours (sweep 18)
- Cause: 84j3 CSS zoom and an 84j9 transform scale both handled `.archly [data-arz]` (one "+" = ~1.56x); the dialog never took focus (Tab left it); `--fh-c*` hues were dark-tuned only (★light 1.93 / 2.86 / 2.16:1).
- ⇒ Layer zoom lives only in 84j3 `archLyZoom`. 84ja `archLyFocus` moves focus to × only when a repaint dropped it to body; `archLyTab` cycles Tab inside. Light theme overrides `--fh-c*` (≥3:1).
- ⚠Never pull focus back from outside the layer (≤1060px detail popover) on repaint. ⚠Never add a second zoom in 84j9.
- ⚠`.archly-t>.archbar` keeps a min-width: with 0 the legend squeezed it to 37px at 1920.
- ⚠It also keeps `flex-basis:100%` (sweep 19): `container-type:inline-size` gives it ~0 intrinsic width, so with `auto` a long legend shared the row and squeezed the bar to 372px at 1920 (flow select capped at 160px, In/Out on a second line) while 900 looked fine. The bar owns its row; legend and zoom wrap below.

## Focus step badges overlap each other (`84j9 archFhHtml` badge, `archFhRoute`)
- Cause: a lit flow shows full step labels (several calls, ★~300px) on close lanes; sliding only inside the badge's own short (or bundle-shared) run found no free spot, so badges stacked over each other and the boxes.
- ⇒ Badge text is cut at 28 chars (`archFocusCut`), full label in the badge `<title>`; when the run has no free spot, the badge goes beside the path's own vertical runs (longest first).
- ⚠Never pass the uncut label to the badge width: the rect is sized from the shown text.
- Arrow heads grew with the line (default `markerUnits=strokeWidth`: ★1.1 → 1.8 → 2.2px lines gave 7.7 → 12.6 → 15.4px heads on hover). ⇒ `#archfh-ah` uses `markerUnits=userSpaceOnUse` 8px; lines still thicken on hover. ⚠Do not drop `markerUnits`.

## Focus view left the bottom of a tall screen empty (`84j9 archFhFill`)
- Cause: row gaps were sized only for the lanes they carry (min 28px band, 14px sub-row); ★1920×1080, a 3-band focus used 560px of a 734px pane.
- ⇒ After routing, `archFhFill` measures the free height under the map in its scrolling box (`.archlym`) and `archFhGap` splits it over the row gaps (none under 24px, cap 120px per gap); lanes are spaced by gap height, so lines spread too.
- ⚠Only vertical gaps grow; node sizes and badges stay. A box that already scrolls keeps the tight layout. `need` has one entry past the last row — skip it (no band).

## Crowded focus box drew its runs ~2px apart (`84j9 archFhPaths` wd, `archFhWiden`)
- Cause: ports spread over the box's own width (`w / (n + 1)`); a narrow hub with many unbundled ends (badged links, mixed kinds) got ~2px steps, so runs read as one thick line.
- ⇒ `archFhPaths` returns `wd` = `(ports on the busiest side + 1) * ARCH_FH.PS` (10px) per box; `archFhRoute` sets that as `min-width` (past the CSS `max-width:220px`) and re-measures. ★12 badged ends on a 60px box: step 4.6px → 10px.
- ⚠Only grows: a box whose ports already fit keeps its size. Bundled links count as one port.

## arch-map run ended at verify.json while its overview stages still ran (`chouette/arch_track.py` `_late_titles`, `_end_at`)
- Cause: arch-map now ends with Draw overview / Verify overview; the run-end checks (`_finished`, stage gap, `_closed_by_result`) treated verify.json as the end, so the run vanished (and «Simple» stayed absent) mid-overview.
- ⇒ From the arch_verify-gated stage on, a run ends only on a `brief.ok.json` newer than verify.json; a pipeline file without later stages keeps ending on verify.json. Provenance and request closure still use verify.json.
- ⚠Never make the overview gate a map gate: a failed overview leaves the verified map valid.

## Overview figure stacked labels and runs on top of each other (`chouette/arch_brief_html.py` `_plan`, `_geom`, `routes`)
- Cause: lanes came from the global arrow index (3 lanes 4px apart, labels 13px tall), same-row neighbours drew side to side with a 92-125px label over a 28px gap, and every arrow attached at a side mid-point.
- ⇒ Each arrow owns one lane per gap it uses, 16px apart, and the gap grows to fit; same-row arrows go around the row through the less used gap; attach points spread along the side ordered by where the line heads; a label slides along its run to skip other arrows' verticals. ★9 boxes / 24 arrows: label/label 17 → 0, label/box 8 → 0, runs within 4px 39 → 0, shared arrowheads 13 → 0; height 646 → 1032.
- ⚠Never share a lane between arrows in one gap: a label's free band is exactly its lane's 16px, and no box may sit within 18px of a lane.
- ⇒ `_order` sorts each gap's lanes by stub-over-run/label crossings; first-row top attach points and vertical lanes stay past the band title (`_title_w`); a label with no free run spot sits beside its own vertical (a taller gap frees nothing: stubs span the gap). ★same brief: labels crossed 1 → 0, band titles struck 2/4 → 0, segment crossings 55 → 35, height 1032 unchanged.

## «Simple» off while an older map had a passed brief (`chouette/arch_map.py` `load`, `web/js/84m-structure-arch-brief.js` `archXMenu`)
- Cause: `brief` was looked up for HEAD only, so a map a few commits behind showed «Simple» disabled although its own commit's brief.html had passed the gate.
- ⇒ `load` falls back to the shown map commit's brief when HEAD has none; the menu item adds «HEAD is N commits ahead» like «Detailed». New overview requests still need the map at HEAD.
- ⚠Do not stamp the served brief.html: its bytes must equal the gate's sha256, so the commit note lives in the menu only. Tests `test_older_map_offers_its_own_brief`, `test_older_map_brief_link_says_head_moved`.

## Overview page scrolled sideways at 900px (`chouette/arch_brief_html.py` CSS `td.ev`)
- Cause: `td.ev` had `white-space: nowrap`; an evidence `file:line` is one unbreakable token, so the auto-layout decision table could not shrink below it. ★900px viewport: scrollWidth 935 → 900.
- ⇒ `td.ev` uses `overflow-wrap: anywhere` with normal wrapping (needs both; either alone kept 935).
- ⚠Stored briefs keep the old CSS until regenerated: served bytes must match the gate's sha256 (`chouette/arch_map.py` `_brief_bytes`), so never patch a stored brief.html in place.

## Overview figure scrolled sideways inside .fig at 900px (`chouette/arch_brief_html.py` CSS `svg`)
- Cause: `svg { min-width: 900px }` is wider than the `.fig` inner width at a 900px viewport (900 - 32 padding - 2 border = 866), so the figure scrolled inside its box.
- ⇒ `min-width: 840px` — still stops the 1200-wide viewBox shrinking to unreadable text on phones.
- ⚠Keep min-width at or below 866 while main padding and the 900px floor stay; `tests/test_arch_brief_html.py` checks it. Stored briefs keep the old CSS until regenerated.
- Covers v1 and v2: `chouette/arch_brief_html_v2.py` had the same `min-width: 900px` (★900 width: `.fig` scrollWidth 900 > clientWidth 866) ⇒ 840px, checked by `tests/test_arch_brief_html_v2.py`.

## Overview bands and arrows said nothing (`chouette/arch_brief.py` `check`, `chouette/arch_brief_html.py` `figure`)
- Cause: the overview's language and naming were left to the model; one band held one same-named box and 7 of 24 arrows repeated "auth and mail".
- ⇒ The gate refuses a band whose only box has its name (strip + casefold) and 4+ arrows into one box with the same label; a shared dependency goes in the band's `note` (<=80), drawn under the band name.
- ⚠A note-less brief must render byte-identical (CSS rule and taller head only with a note): stored brief.html is sha256-gated.

## Overview v2 principle evidence: unreadable tree is unknown, not missing (`chouette/arch_brief_v2.py` `_ev_errors`)
- Cause: each design principle cites a file:line at the commit; a git timeout or unreadable tree used to read like a missing file.
- ⇒ One helper `_ev_errors` checks every {file, line} evidence (v2 principles and v1 route rows): unsafe path · «commit tree unreadable» · «not in the commit» · «unreadable» · «outside 1..N».
- ⚠Never fold tree None into «not in the commit»; v1 error strings must stay byte-identical. Tests `test_r4_unreadable_tree_is_unknown_not_missing`, `test_evidence_strings_unchanged_via_helper`.

## Overview v1 render bytes are sha-gated (`chouette/arch_brief.py` `render`, `chouette/arch_brief_html.py`)
- Cause: stored brief.html files are served only when their bytes match the gate's `brief.ok.json` sha256; any v1 renderer change breaks every stored v1 brief.
- ⇒ v2 lives in `arch_brief_v2` / `arch_brief_html_v2`; `arch_brief.render` dispatches on `v` and the v1 path stays `arch_brief_html.render`. `brief.ok.json` stays `{v:1, sha256, commit}` for both. The gate refuses a new v1 brief.json («redraw as v2»): it would skip the v2 rules.
- ⚠Never touch the v1 path for a v2 need. `tests/test_arch_brief.py` `V1GoldenTest` pins the v1 sha.

## arch-brief request record lost its row and «Stop» (`web/js/84m-structure-arch-brief.js` `archBriefPl`)
- Cause: «Ask the session to draw» moved the Structure slot to `brief-ask` records only; an `arch-brief` pipeline-file request (Pipelines «Run», or one sent from Structure before) had no row, so no «Stop».
- ⇒ The slot shows whichever record is live (then the newer); a live `arch-brief` record also blocks a new ask (`archBriefBusy`), and `archXSig` watches both.
- ★`tests/test_struct_arch_brief_js.py` `test_arch_brief_pipeline_record_keeps_row_and_stop`.

## Framework chips cut at 80 chars and split inside parentheses (`chouette/arch_verify.py` `FW_MAX`, `web/js/84j-structure-arch.js` `archFwParts`)
- Cause: plan.arch `framework` was cut to 79 chars + «…» before verify.json, so the last chip read «J…» at any width; the splitter also split on commas inside «Head (a, b)».
- ⇒ `FW_MAX` is 200 (still a cap on model output); `archFwParts` splits only at paren depth 0 and turns «Head (a, b)» into Head, a, b. A store verified under the old cap shows plan.json's full string (`arch_map._full_fw`) only when it extends the stored prefix.
- ⚠Nested or unbalanced parentheses stay one chip, never dropped. ★`test_framework_parts_respect_parentheses`, `test_style_framework_cut_by_old_cap_reads_plan`.

## «Source text» on then off threw a wide map to its left edge (`web/js/81e-structure-mermaid.js` `mmdScrollSave`)
- Cause: hiding `.mmdv` shrinks its scroller (`.archmap`), so the browser clamps scrollLeft/scrollTop to 0 and nothing put them back.
- ⇒ The click handler saves the scroll of `.mmdv` and its nearest scrolling ancestor before the class toggle and restores both when the source closes. ★`test_source_toggle_keeps_scroll` 466 → 0 → 466.
- ⚠Save before `classList.toggle`: after it the values are already clamped.

## Open «Source text» closed by itself when any session started, ended or changed order (`web/js/84j8-structure-arch-zoom.js` `archSrcKeep`, `archSrcPut`)
- Cause: archPaint's `sig` holds the request candidates (sessions of every project), and the repaint draws the cached html, whose toggle is off; the open state lived only on the replaced `.mmd` node.
- ⇒ archPaint reads the open diagrams before the rebuild and reopens the same archKey after it; the scroll saved by the toggle (`_mmdsc`) is pointed at the new elements. ★`test_open_source_survives_repaint`.
- ⚠Do not take the candidates out of `sig`: the request button uses them.
- ⚠Reopen after `archZmApply` and before `archScrollPut`: the open source has another scroll range.
- ⚠Same project only: two checkouts of one commit share the archKey.

## Module names in flow steps and edge rows were cut with no way to read them (`84j6` `archEdTreeHtml`, `84j` `archEdgeRow`)
- Cause: `.archen b` and `.archel` use an ellipsis but had no title.
- ⇒ Both `<b>` and `.archel` carry the full text as title. ⚠Module names and labels are agent data: esc() in the attribute too.

## Minimap clone was a Tab stop inside aria-hidden (`web/js/98-a11y.js` `a11yOne`)
- Cause: a11yOne marks every cursor:pointer element, and the minimap's cloned svg has that cursor.
- ⇒ a11yOne skips anything under `[aria-hidden="true"]`.
- ⚠Do not drop the cursor or put a tabindex on the clone. A control that needs the keyboard must not sit inside aria-hidden.

## «Size» drew a blank canvas and «0 lines» for a project with no code (`web/js/80-structure.js` `paintStruct`)
- Cause: only an empty `snaps` list was caught; snapshots whose `areas` are empty went on to the canvas.
- ⇒ When no snapshot has an area with lines, the «No structure to read» message shows with the selects and the «Excluded» line of the last snapshot.
- ⚠Test all snapshots, not the shown one: an empty early snapshot must still draw. The slider's name is `aria-label` «Snapshot».

## Keyboard focus on the map was lost when any session started or ended (`web/js/84j-structure-arch.js` `archPaint`, `web/js/84j8-structure-arch-zoom.js` `archFocKeep`, `archFocPut`)
- Cause: the repaint replaces `box.innerHTML`, and 98-a11y `a11yRestore` tracks only `data-kb` / role=button nodes, so a native button ended on `<body>`; with the focus layer open `archLyFocus` then took the × button.
- ⇒ archPaint takes `a11yKey` of the focused control before the rebuild (map and flow view) and focuses the same one after `archScrollPut`, before `archLyFocus`. ★`ArchFocusKept`.
- ⚠Not on `lyNew` (an opened layer takes the focus itself) and not for the search box (`archEdCaret` restores it with its caret).
- ⚠`a11yKey` counts over the whole document: the map and the layer both have `[data-arz]` buttons, so never look the control up inside one of them.

## «← Off screen» showed for an edge in plain view (`web/js/84j5-structure-arch-evlit.js` `archOffMark`)
- Cause: an open «Source text» hides the drawing, so edge rects are 0,0,0,0 and `archOffPos` reads them as off to the left; closing it at scroll 0,0 sends no scroll event, so the marker stayed.
- ⇒ `archOffMark` shows no marker while the map's source is open, and a click on `.archmap .mmdtg` runs it again. ★`test_marker_follows_source_toggle`.
- ⚠The click listener must load after the 81e toggle (file order): before it, the rects are those of the old state.
- The «n lit · m off-screen» line (`84k` `archLitCount`) had the same cause: it hides while the source is open and the same click counts again. ★Live map at 1440: 9 off-screen became 10 and stayed after closing.
- ⚠Anything new that measures `.archdg svg` must check `.archdg .mmd.src` first.

## «Next lit» and the zoom buttons worked on the hidden drawing while «Source text» was open (`web/js/84j8-structure-arch-zoom.js` `archSrcOff`)
- Cause: same 0,0,0,0 rects. «Next lit» scrolled the source to its top and passed a module nobody saw; a zoom kept no centre, so closing the source showed another spot. ★Live 1440: source scroll 300 → 0, 2 modules passed, zoomed node out of view.
- The minimap press did nothing for the same reason (`84j7` `archMmGo`); it closes the source too. ★`test_minimap_press_closes_open_source_first`.
- ⇒ Both close the source first through the 81e toggle (it restores the scroll), then act on the drawing. ★`test_next_lit_closes_open_source_first`, `test_click_closes_open_source_first`.
- ⚠Close it by the toggle's click, never by removing `.src`: the saved scroll, `aria-pressed` and the 84j5 recount hang on that click.

## The map came back at the scroll of its «Source text» after another tab (`web/js/84j7-structure-arch-minimap.js` `archMmKeep`)
- Cause: the source and the map share the `.archmap` scroller, and every scroll was kept as the map's. ★Live 1440: left 4417 → 0, 17 of 17 lit modules off-screen.
- ⇒ `archMmKeep` keeps nothing while the source is open. ★`test_open_source_scroll_is_not_kept`.

## «All edges», «Tests» or a rebuilt map with «Source text» open put the map at the source's scroll (`web/js/84j-structure-arch.js` `archPaint`)
- Cause: these change the archKey, so the source is not reopened, but the scroll carried over the repaint was the source's; the next scroll event kept it. ★Live 1440: [200,300] → [900,0].
- ⇒ When the source will not reopen, archPaint carries the map's own spot from the toggle's saved scroll (`84j8` `archSrcSpot`). ★`test_repaint_with_another_key_keeps_map_spot_under_open_source`.
- ⚠«Will reopen» = same archKey and the drawing still in `ARCH.svg`; only then is the source's scroll the right one to carry.
- ⚠`archSrcKeep` must run before `archMmPick`, which fills `box._arsm` for a drawing that comes a frame later.

## Old-format focus layer: the drawing took its «Source text» scroll, and the zoom buttons did nothing (`84j` `archPaint`, `web/css/79e-structure-arch-layer.css`)
- Cause: only the overview scroll got the `archSrcSpot` correction; `.archlym` kept the source's when a rebuilt map or «Tests» changed the archKey. ★1440: 40 → 1335 (900: 1671; old map replaced by a v2 one: 1620).
- ⇒ archPaint reads the layer drawing's own spot before the rebuild and uses it when the source is not open after `archSrcPut`. ★`test_layer_repaint_with_another_key_keeps_drawing_spot_under_open_source`.
- ⚠Same archKey: the source reopens and its own scroll is the right one.
- Zoom: `archMmd` puts `.archzm` in every bar, but `archLyZoom` needs `[data-fh]` and the 84j8 click needs `.archmap`. ⇒ hidden inside `.archlym`; Ctrl/⌘+wheel still zooms. ★`test_no_zoom_buttons_in_old_format_layer`.
- ⚠Do not hide `.archly .archzm`: the v2 layer's working buttons are in `.archly-t`.

## «Source text» on the map began with «mermaidflowchart TB» (`web/css/75-structure.css`)
- Cause: `codeBlock` prints the language as `<span class=cl>` before the code, and the rules that place it need `.bd` (chat, document preview); the map has no `.bd`.
- ⇒ `.archtab :is(.mmdsrc,.mmdno) pre.cb .cl` places it at the top right and out of a selection.
- ⚠A new place that prints `codeBlock` outside `.bd` needs its own label rule.
