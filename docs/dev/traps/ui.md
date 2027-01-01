# Traps — UI kit, CSS, layout, header, i18n

Conventions (entry shape, `★` `⚠` `⇒`, `§N`, `:NNNN`): [TRAPS.md](../TRAPS.md). Newest first within an area; new traps go at the top of their area.

## UI kit, CSS, layout, header, i18n

- ⚠**`border:0` in a base rule painted the line of a later `border-right:1px solid var(..)`** (`00-core.js` twin block). Chrome reads the reset back as colour `currentcolor`, style `none`; the twin copied that colour and outranks the rule with the `var()` (★2027-01-01, black: gutter line of the source editor and the line above «Ended sessions N» rgb(132,134,140), not rgb(37,38,41)).
  - ⇒ Both twin filters skip a side that is `currentcolor` and `none`. `tests/test_twin_vars_js.py`.
  - ⚠Do not twin `border … var()` as well: it changed 7 (black) and 13 (white) other kinds of element.

- ⚠**A stage sent back had the same border colour as any other stage** (`43-pipeline.css` `.plnd.pl-back`). `border-color:var(..)` gets no twin, so the stage-family border won; «done» and «failed» are plain hex and did show (★2027-01-01, demo: the family purple instead of `--pl-back`, black and white).
  - ⇒ Written as `html[data-ui=next] .plw .plnd.pl-back`, like `.pl-skip` and `.pl-run`.
  - ★Same day, all 10 tabs, black and white: no other hover or selected border loses this way.

- ⚠**A see-through dark custom property turned solid in the grey set** (`00b-ink.js` `inkOne`). Its kind is `js`, told from the lightness, so on the light ground the tour veil `--tour-dim` was read as text: all 6 steps black.
  - ⇒ The veil test comes before `js` is told apart; `look_check.mjs` reads the veil's alpha, because `GROUND` lists its box.

- ⚠**A text-size change needs `plAfterPaint`, not a repaint** (`90-settings.js` `setFs`). The graph is laid out from measured card heights; `lookFit`, `plPaint` and `plFitSoon` keep the old ones (★100 → 125%: cards overlapped by up to 24px, ~13 s in BBS).

- ⚠**A `<pre>` in the source popup styled by one class loses to `.dbody pre`** (`50-layout-feed.css` · `75c-structure-edit.css`). The edit box's line numbers took its margin, padding, border and 1.55 line-height and drifted from the text (★2027-01-01: 3px at line 1, 15px at line 20, 132px at line 200).
  - ⇒ Use two classes (`.sedw .sedg`) and set again everything `.dbody pre` sets. `tests/test_srcedit_gutter_css.py`.
  - ⚠Keep the gutter's bottom padding taller (24px): a horizontal scrollbar (~15px) shortens only the textarea, so the last numbers stop early.

- ⚠**A box that stays editable during its POST must not be emptied on the reply** (`10-feed` `send` · `47l` `mcpcSend` · `36` `wkcPost`). Text typed while the send was pending was erased.
  - ⇒ Clear only when the box still holds the sent text; the note box is set from the draft of the item it shows now.
  - ⚠The morph reuses the note box across picks, so A's typed text stayed under B and the next key saved it as B's draft: `paintMcpConn` syncs it after each morph and writes only on a difference (caret, IME).
  - ⚠Kept chat text keeps its reply target: without it the rest of a DM reply would go to the open room.

- ⚠**A window name built from a path needs `popName`** (`35c`). Non-ASCII letters all become `_`, so two Korean folder names of equal length shared one window and the second diff never opened.
  - ⇒ `popName` adds a hash of the raw text for non-ASCII or over-120 input. ⚠Short ASCII names carry none: tests and open windows rely on them.

- ⚠**A morph moves focus to another item when a list re-sorts** (`40c` `stodoRefocus`). Inputs are reused by position, so after Space the next Space ticked a different to-do.
  - ⇒ Track the focused box by (`data-todok`, `data-tdi`) and refocus it in `stodoAfter` with `preventScroll`.
  - ⚠Match the row key too (sessions of one repo show the same ids), and drop the hold on any focus move, or focus is pulled back.

- ⚠**A load gate also holds back a failed read** (`47-tools` `loadTools`, 60 s). The error row stayed with nothing to press.
  - ⇒ «Retry» calls `loadTools(true)`. ⚠Never retry from the paint: every poll repaints.

- ⚠**`--nx-t3` and accent text fall under 4.5:1 on a tinted state** (`41c` · `41d`: picked, open, used, error badge).
  - ⇒ On a tint use `--nx-t2` for sub text and `--nx-t1` for labels; `tests/test_mcpconn_tint_contrast_css.py` measures the four tones.
  - ⚠`.mcpck b` sets its own colour, so the picked count needs its own `.on b` rule.

- ⚠**A pane or fold for a tool Chouette does not ship is hidden only on a definite «not here»** (`90-settings.js` `paintCfg` · `47f` `hnSelfcheck`). A fresh install showed «Saver mode» with no hook behind it, and a clone-only command in a pipx install.
  - ⇒ `saverSwitch.hook` (`chouette/saver.py` `_saver_switch`) false drops the tab; `selfcheck.cmd` `""` (package install) drops an empty fold.
  - ⚠Compare with `=== false` / `=== ''`: null or a missing key (demo, state error, before the first poll) is unknown and keeps the pane.

- ⚠**Data with an expiry needs a repaint while the server is down** (`95-poll.js` `pollDown` · `49h` `ovVdData`). `ovPaint` ran only after a good poll, so a verdict past `OVVD_KEEP` stayed green beside «Disconnected» (★2026-12-27: 9 lines still shown at reply age 139–157 s).
  - ⇒ `pollDown` calls `ovPaint` on Overview, last and in its own `try`: a throw there must not hide «Disconnected».
  - ⚠Only after `STATE_IN`: before the first state `SESS` is empty and the page would say «no sessions».

- ⚠**A form message drawn below a long diff is off screen, and `plRefocus` does not scroll** (`48e` `plNewForm` · `plNewSend`). A refused «Confirm — create» looked like a dead button (★1920×1000: message at y 956–977, visible area ends at 960).
  - ⇒ The message is above the `<pre>` with `role=alert`; after a refusal it is brought in with `scrollIntoView({block: 'nearest'})`.
  - ⚠Keep it after the name check: the input handler writes into the first `.plnerr`.

- ⚠**Refocus after an «Undo» needs the reply first** (`48o` `plRecUndone`). Clearing the note before the forced poll removed the strip, so its «Ignore» did not exist yet and focus fell to `<body>`.
  - ⇒ The note stays (`note.pend`, «Undo» disabled) until the poll ends, and is cleared after a failed poll too.
  - ⚠Move focus only when it is on `<body>` or in the strip and the project is the same (`plRecFree`), and repaint with `plPaint(true)`: a plain `plPaint()` drops the focus of wherever the person went.

- ⚠**A tour text names a button in every state it can have** (`98b` `tourBody`; guard `TourDrift`). «Security issues N ↗» reads «Security check ↗» before the first results, and a project without a pipeline has no enabled «Edit».
  - ⇒ One sentence for both states. ⚠Do not branch on the DOM: the map can load after the bubble is drawn.

- ⚠**A poll morph must not run while an Overview divider is dragged** (`49-overview.js` `ovPaint` · `49g-overview-split.js` · 81i key `ovg`). The markup holds the last saved size, so a morph puts it back over the dragged one and can drop the captured grip.
  - ⇒ `ovPaint` skips the morph and the card refit while `body.dragging` is set; the first paint after release applies the new rows.
  - ⚠Saved sizes must be in `ovHtml`'s markup (`style`, class `ovhs`): set by hand on the node only, the next morph removes them.
  - ⚠`.ovside>:not(.ovtabs)` matches every added child (flex 1, 240px minimum): a new child needs its own later rule, as `.ovspg` has.
  - ⚠The height limits exist twice, `OVSP_MIN`/`OVSP_REST` in JS and `clamp()` in 63; `tests/test_overview_split_js.py` compares them.
  - ⚠`.ovg` has `align-items:start`: an absolute grip in it needs `align-self:stretch`, or it is 0px high.

- ⚠**The «Source» hover blame reads the hovered window's state, not `strPop`** (#293, `81l-structure-blame.js`). Several popup windows share one script; `strPop` is the active one, so a hover in another window would fetch blame for the wrong file.
  - ⇒ `strBlameWire` takes `body.ownerDocument.defaultView._sp || strPop` (overlay mode has no `_sp`) and appends `#srbltip` to that document.
  - ⚠The tip is `position:fixed`: a pane repaint (file switch, fold, «Edit») replaces the rows under it. ⇒ A MutationObserver on `.srtc` hides it; scroll, key, click and blur hide it too.
  - ⚠Cache key is `p\nfile\nsha`: after «Save» `srcEdConfirm` drops `strTreeFc`, the refetched file has a new sha and blame reloads. A reply whose sha differs is «changed since it was opened», never shown against the new lines.

- ⚠**Questions inside the «Source» popup are inline, never `uiConfirm`** (#287, `81k-structure-edit.js`). The popup is usually a child window; `uiConfirm` opens its `<dialog>` in the opener document, unseen, and the save waits forever.
  - ⇒ The save preview, «Ask the session», the 409 «Reload» bar and the unsaved-switch question are drawn in the popup's right pane (`srcEdPaint`, buttons `data-se` through 81d `strSrcClick`).
  - ⚠The editor textarea is built once per edit and mode (`dataset.k = se:<id>:<mode>`); rebuilding it on a poll repaint drops typed text, caret and scroll. Its keydown stops propagation, or the tree's arrows and Alt+←→ fire while typing.
  - ⚠Esc in the child window is caught by 81 `strPopShow`'s capture listener before the textarea sees it. ⇒ That listener and `strPopClose` (overlay Esc via 35c, ×, the branch badge) call `srcEdEsc` first: with unsaved text they show the inline «Discard the unsaved edits and close?» and keep the popup; the window close button gets `beforeunload`. Never call `w.close()` without that check.

- ⚠**A state word that wraps is recoloured, never given `.stat-w`** (#285, `41b-harness.css` `.hnvdr` · `85d-hookconn.css` `.hcl` · `85c-diag.css`). `.stat-w` forces `white-space:nowrap`, so a long harness reason or «Partly connected» label overflows its row at 900px.
  - ⇒ Replace a left stripe with `color:var(--stat-fail|--stat-warn)` on the existing element, in a rule scoped `html[data-ui=next]`; selection = background tone + `font-weight:600`.
  - ⚠Delete the stripe and any unscoped hex colour in the source rule. An unscoped rule gets a `#nxcss` twin (`00-core.js`) of the same specificity that comes later, so a scoped override loses to it.
  - A board card's state is a `.bdt b::before` dot using the same token as its column's `h4::before` dot; the palette chip stays tint-only (#291).
  - Test: `test_detemplate285_tools_css.py` · `test_detemplate291_rows_css.py` (branch, diff commit list, review note, board, file history).
- ⚠**A morph-patched host must carry `data-mkeep`** (`08-ui-kit.js` `morphKids` · `49-overview.js` `ovHtml` · `49d-overview-changes.js`). `ovPaint` morphs `#feed` every poll from markup where the «Changes» layer host `#ovcp` is empty, so without the marker each poll wiped the inline diff and the open line-comment editor.
  - ⇒ A node with `data-mkeep` on both sides gets its attributes synced and its children kept; its own painter (`ovcpPaint`) fills them and rebuilds a recreated host (tab switch).
  - ⚠Attributes are synced from markup, so the layer's open state (`on` class, `hidden`) must be in `ovHtml`'s markup; set it on the node by hand and the next poll reverts it.
  - ⚠Keep the host at a fixed child index: the last child of `.ovw`, outside `.ovg` (morph matches by position). The layer is file level only: a file another session also edited shows that session's lines too (Non-goal, no per-line attribution).
- ⚠**An `overflow-x:auto` strip also clips vertically** (2026-12-05). A non-`visible` overflow on one axis makes the other axis clip too, so chips inside the strip lost the top and bottom of their focus ring. ⇒ Pad the strip by the ring width (`41c-mcpconn.css` `.mcpcstrip` `padding:3px`). ⚠Do not set `overflow-y:visible` to fix it — it computes to `auto`.
- ⚠**Attention row Done/Later live in one right-pinned group** (2026-12-05, `17-attention.js` `attnRowHTML` · `62-attention.css`). Rows carry 3-7 buttons before them, so Done/Later drifted per row when the auto margin sat on the life text (`.atl`). ⇒ `.atl` (flex `1 1 0`, ellipsis) comes first, then `<span class=atk>` = Done · Later · ⋯ with `flex:none;margin-left:auto`; the menu (`.atm`, width 100%) wraps below. ≤1000px hides `.atl` and keeps the margin on `.atk`. ⚠Never put a button after `.atk` or give `.atl` an auto basis — it wraps the group to its own line. Test: `test_attention_row_align_js.py`.
- ⚠**Safari's IME commit Enter is not a send** (`10-feed.js` chat box · `17-attention.js` reply · `36-wkcompose.js` · `40c-sessions-todo.js` To-do add · `40-sessions.js` Cmd+K palette).
  - Cause: Safari fires the Enter that ends Korean/Japanese composition with `isComposing` false but `keyCode` 229, so an `!e.isComposing` guard alone sent a half-typed message.
  - ⇒ Every Enter-to-send handler also checks `e.keyCode !== 229` (`tests/test_ime_enter_send_js.py`).
  - ⚠Do not drop the `keyCode` check as "deprecated" — it is the only signal Safari gives; a new Enter-to-send box needs both guards.
- ⚠**Shared confirm (`08c-confirm.js`) listens on window capture, not on the dialog.** Document capture handlers (08-ui-kit popover outside-click/Esc, 41 drawer pointerdown, 42 hover Esc, 48e Esc) run before any listener on the dialog and would close panels behind it.
  - ⇒ `ucfKey`/`ucfPtr` stop propagation at window capture while open; Esc also `stopImmediatePropagation` + `preventDefault`.
  - ⚠`cfgBind` repaints `#cfgbox` while it is open and detaches the opener ⇒ `ucfDone` re-finds it by the `cfgFocusSel` selectors taken at open; close first (a modal makes the page inert, focus there is a no-op), resolve last.
- ⚠**Default tab is Pipelines, fallback stays Timeline.** Nothing saved / invalid opens `pipe` (05-i18n.js `mainView`), but `pipe` is feature-gated, so `time` remains the unhideable lock (`mpTabs`), the `setMainView`/`buildMv` fallback and the boot choice when `mbTabsOff` lists `pipe`. ⚠Do not make `pipe` the fallback or the lock — a feature-off pipe would open a 404 tab.
- ⚠**`.open` in 60-sessions.css was an unscoped pill rule** (2026-10-13, fixed). It matched any element with an `open` class: `#rail.open` got its border (1px shift) and `#alarm.open` painted alarm text gold. ⇒ Scoped to `span.open` (the «Awaiting reply» pill, 10-feed.js); the 93b-rail.css reset is gone. ⚠Never style a bare state class (`.open`, `.on`) globally — prefix it with its element/component.
- **Font sizes are rewritten in place once, last** (`fsApply`, 00-core.js). Every px `font-size` becomes `calc(max(12, ladder)px * var(--fs,1))`; px `line-height` below the new size becomes `max(Npx, 1.2em)`.
  - ⇒ call it only after `#nxcss`/`#nxlt` are appended; size math goes through `fsSize`.
  - ⚠Do not run the ladder or `fsApply` again: rules carry `calc()` afterwards and neither parses it (sizes stay unscaled).
  - ⚠Fixed-height text boxes clip at `--fs` 1.25: size them with `max(Npx, Nem)` or `calc(Npx * var(--fs,1))`, never smaller text. Below-12px exceptions go in `FS_KEEP` with a reason.
- ★**A plain `.x.on` can lose to its own base rule's next-UI twin** (2026-10-06: `.plovr.on` border computed transparent). 00-core.js re-emits `.x{border-color…}` as `html[data-ui=next] .x` (0,2,1), which outranks `.x.on` (0,2,0); the `.on` rule itself was not twinned.
  - ⇒ write the state selector as `.x.on,html[data-ui] .x.on` — higher weight, and the rewriter skips selectors containing `data-ui`. Backgrounds no longer need it (next entry); a `border` shorthand with `var()` still does.
- ★**A `background` shorthand holding `var()` reads empty from `r.style.backgroundColor`**, so the 00-core twin loop skipped `.x.on{background:var(--…)}` while `.x{background:none}` got its twin and won (★10-06 `.mdtask` checked fill 1.14:1 · ★2026-12-31 about 40 hover/selected fills never showed).
  - ⇒ such a rule is copied as written into `<style id=nxvar>`; the source CSS needs no `html[data-ui]` for its fill, except in a tie (`tests/test_twin_vars_js.py`).
  - ⚠Tie: `.x.y{background:none}` then `.x:hover{background:var(--…)}` have equal weight, and the plain twin (`#nxcss`, last) wins whatever the source order (★2026-12-31 `.plnagr:hover` in Overview and Pipelines). Write the losing selector as `html[data-ui=next][data-ui] …`: a single `html[data-ui]` weighs the same as a twin and still ties.
  - ⚠`#nxvar` stays before the page's first `<style>`: at the end it would win specificity ties against hand-written `html[data-ui]` rules. A window that copies the `<style>` texts must keep their order.
  - ⚠Rules inside `@media`/`@supports` get no twin: a `background` reset there needs `html[data-ui]`, or the twin of the rule it resets wins.
  - ⚠A `background` with `var()` plus a background longhand in the same rule (`.tlpst .tlpd`) reads empty from both getters and gets no twin.
  - ⚠A new hover/selected fill lowers text contrast: check the computed style on the rendered page in all four tones.
- **UI prefs are server-backed (`UIS`, app-head.js), not localStorage.** ⇒ read/write prefs via `UIS` or `lsGet`/`lsSet`; `tests/test_arch.py` refuses bare `localStorage` outside `88e-rvnotes.js`·`43-notify.js`. ⚠localStorage is kept as a rollback copy and only read once (`__UIP === null` migration) — never clear it. ⚠Pref writes from a page (tests, screen_check) reach the server file: stub `fetch` / pin `window.__UIP`.
- **«Reset display settings» wipes only the tab that pressed it.** Other open Chouette tabs keep their in-memory `UIS` and re-post any key they write afterwards (per-key last writer wins). ⚠Reload the other tabs after a reset; a 4xx batch is dropped (not retried), network/5xx failures are requeued.
- ⚠**Automation pages must not write the owner's prefs.** A playwright live check loads the real `ui-prefs.json`, and one stray click (status-bar popup primary row) removed `mbMainAcct`. ⇒ `UIS` (app-head.js) never posts when `navigator.webdriver === true` or the page was opened with `?nosave=1` (kept in sessionStorage `chouette.nosave` for the tab); changes stay in that page's memory. ⚠Use `?nosave=1` for every automated visit: MCP playwright browsers report `webdriver=false`. ⚠Do not move this check into callers — the single gate is the POST switch `on`.
- ★**Pipeline running animations hitched every poll** (2026-10-04). A live run changes the HTML each poll, so `paintPipe` rebuilds `.plw` and every CSS animation restarts at 0%.
  - ⇒ `paintPipe` sets `--plt = -performance.now() ms` on `.plw`; looping rules (`plbreath`·`tldot`·`plpulse` in 43-pipeline.css) use `animation-delay:var(--plt,0s)` — same phase after any rebuild.
  - ⚠A new looping animation inside `.plw` needs the same delay; one-shot ones (`plpop`) must not get it.
- **Pipeline stage colours are display-only**. Nodes, chevrons and catalog items read `plgHue(n)` = the stage's own `ui.color`, else its catalog group colour (`plgFam`).
  - ⚠Never write a preset colour into `ui.color` — it would be saved and outlive a rename. A user `ui.color` always wins.
  - ⚠New preset colours stay in relative luminance 0.13–0.30: that window keeps ≥3:1 against both dark and light panels.
- ★**Browsers never give an absolute folder path** (`<input type=file webkitdirectory>` = names only) ⇒ «Choose folder…» POSTs `/api/pick-folder` and the server opens the OS dialog (`pipeline_projects.pick_folder`, one at a time, Origin-guarded, fills the path only). ⚠The dialog opens behind the browser unless brought forward: Mac runs `choose folder` inside `tell application "System Events"` + `activate`; Windows uses a TopMost owner form. Mac shows dot-folders via `with invisibles`; Windows only with Explorer «Hidden items» on.
- ★**Pipeline canvas: «Arrange» keeps the zoom only if it marks the view touched** (2026-10-05: 80% → 100% on «Arrange», 6 stages showed 1 at 900px). `plGwFit` re-fits every untouched view after the paint. ⇒ `plFit(E, cv, true, true)` re-flows for `cw / z` and sets `E.touched`; saved positions fit the whole chain (≥ `PL_ZFIT` 40%); «Fit to view» = `plFit(E, cv, false)`. ⚠Leaving `touched` false brings the zoom snap back.
- ★**First paint wraps saved one-row positions that only fit below 80%** (2026-10-05, 6 stages: 900 → 53% 6/6 · 1100 → 74% 6/6 · 1440 → 79% 6/6, was 40% 3/6 · 5/6 · 59%). ⇒ `plWrapFirst`: `plWrapCols` tries every row count, keeps the largest whole-chain zoom; `E.laid` keeps the draft clean, `E.touched` stops `plGwFit` re-flowing it. «Arrange» / «Fit to view» use the same `plWrapBest` (Arrange keeps the zoom only while `plFitRaw` — loop lanes included — still fits). ⚠A second re-flow rule for either button brings back results smaller than the first paint.
- ★**48f folder browser swallows Escape while open** (2026-10-03, `48f-pipeline-browse.js` capture keydown). On purpose: other Esc handlers (code popup, drawer) would close the view underneath. ⚠Do not drop `stopPropagation` or the capture flag; Tab is trapped in the same handler (`plBrTrap`).
- ★**`input[type=search]{flex:1}` (45-saver-quota.css, specificity 0,1,1) beats a single class** (2026-09-29, «Source» tree filter). In a column flex it stretched the box to half the popup height. ⇒ scope with two classes (`.srtl .srtq`). ⚠Any new search input inside a flex column needs the same.
- ★**The toolbar search box lost focus on every keystroke** (2026-09-28 history filter). Cause: putting `value=` in markup drawn via `tbSlot`/`setHtml` changes the slot HTML on each input and triggers a repaint. ⇒ Draw markup without value, then fill `.value` (`85-history.js` paintHist).
- ★**Closed review drawer #rvpop and preview #rvq stayed visible** (2026-09-27 review). Cause: `#rvpop[hidden]{display:none}` had lower specificity than `html[data-ui=next] #rvpop{display:flex}` ⇒ the hidden rule also gets `html[data-ui=next]` (82-review.css:2). ⚠When writing a new popover rule that sets `display`, write its `[hidden]` rule with the same prefix.
- ★**One session-count basis `sesCount()`** (41-sesdrawer): open = not done, working = think · tool · waiting on subagents, idle = the rest. The header chips and «Sessions» number (`sesdrBadge`) read the same value.
- ★**Question waits and aborts counted as «idle»** (2026-09-24). ⇒ `sesCount().need` (ask · abort) = «Waiting on you» — same value in chips and header tooltip; sum = open. The activity line (42-activity `actRows`) uses the same classes — ask · abort are pills; waiting on background work (subagent + Bash background) is a running pill.
- ★**The session drawer ended 70px above the footer** (1024×700). Cause: `#sess{max-height:46vh}` (for the pinned column). ⇒ Drawer mode only: `max-height:none` + bottom `--sesdr-bot` (`sesdrPlace` computes it from `#sbar` top).
- ★**Scroll position lost on tab return**. Cause: `mvScrollBack` set it once before the async load → clamped on a short page. ⇒ Reapply via rAF for 4 s, stopping on user input (wheel · touch · pointer · key) or tab switch.
- ★**Numbers without units or legends** (2026-09-24 UX audit). Structure treemap «chouette 10,198» (no unit) · timeline hatching explained only in bar tooltips · drawer «opus-5» touching the scrollbar, looking clipped (1024).
  - ⇒ Treemap project/region labels use `U(n, <lines unit>)` (82-structure-canvas) · «asleep (sleep)» · «earlier records not read» chips in the axis row's empty name cell `.tllg` (74-timeline, adds 0 height; white in 91-light) · `#sess` gets `scrollbar-gutter:stable` + 6px (60-sessions.css).
  - ⇒ Token notation is one `fmtTok` (uppercase K/M/B) — 40b-sessions-list's `k` · the Korean 10^4-unit form of «1M» aligned. ⚠Never write new values in the Korean 10^4 unit (e.g. 300K as «30 × 10^4») (1 left in 45-tokens).
- ★**Switching tabs carried the scroll over** (2026-09-24 UX audit: chat 4136 → the token tab opened mid-table at 1965). Cause: all tabs share the single `#feed` scroller and `setMainView` never touched scrollTop.
  - ⇒ Record into `mvScroll[tab]` on leave and call `mvScrollBack()` right after painting (92-mainview-tabs) — a first-opened tab gets 0. Chat keeps its existing `toBottom`. Measured: chat 3744 → token 0 · token 600 → history 0 → token 600.
  - ⚠A new tab needs `mvScrollBack()` in its branch too.
- ★**The bottom bar was clipped** (2026-09-24, 2 external · 1440px). ⇒ `sbFit` hides whole items in `SB_STEPS` order (100% forecast → forecast at reset → `.sbtight` padding 10→6px, no text lost → duplicate «left ≈» token value → ext limit % → reset times → saver extras → ext cost + 7d «used» → ext «Today»). Ellipsis is the last resort.
  - ⚠«Today» drops last: it is what makes the ext number mean today. The pace-mode goal pill (+88 px) and ext costs (+64 px each) are never-dropped widths that pushed it out at 900 (2026-10-26). Known limit: goal pill + 3 ext costs is still ~10 px over at 900. Tests: `tests/test_sbar_steps_order.py`.
  - ★2026-10-08: after the 12px floor, 1100px was 4px short and dropped ext «today» (the label that gives the number its meaning); the padding step now absorbs that.
  - ⚠Never re-add fixed-width media rules to `.sbar` (e.g. hiding `.sb2` at `max-width:1400px`) — they hide even with room and break the priority.
- **The header activity strip `#actv` is removed** (42-activity · 94-activity.css). 42-activity renders only the needs-me pills of the rail «Attention» list `#rattnl` (red, same set as `attnRows().shown` badge rows); click → `actGo` → `sesdrReveal` + scroll/flash that session's drawer row `#attn .atr[data-aid]` (unfolds «+N more»/«N low-priority»), no row → `cpGo`; terminal jump stays on the drawer row's button. Hover = `#acthc`.
  - ⚠Metadata only: tools by **name** (`x.tool`) only — never put `x.targ` (command · file · pattern), task or reply on the pills or cards.
  - ⚠Do not bring the strip back into `.hrow`; `tests/test_header_no_activity_strip.py` fails on leftover strip code.
- ★**Left rail + one-row top bar** (2026-10-11). `<nav id=rail>` (56px icons · 208px open, pushes content at ≥1200px, overlays below · Cmd/Ctrl+B · `chouette.rail`) holds brand + `#dot`, «Attention» `#rattnl`, the `#mvw` views, bell · gear. Top bar `.hrow` (48px, nowrap) = `#vtitle` · `#todo` · `#sesb`.
  - ⚠The header squeeze ladder (`hdrFit`, `body.hf1..hf6`) is removed: with tabs out of the bar, `.hrow` stays 48px with no wrap or overflow at 900/1100/1440 (en, five `#todo` chips). Do not bring back width steps for the bar.
  - ⚠Collapsed rail labels (`.mvl` · `.rlab`) are clip-path visually-hidden, never `display:none` — `scripts/screen_check.mjs` reads tab names via `innerText`, which skips `display:none` text.
  - Toggle `#railtg` lives in `.rbrand`: open = borderless «‹» at the brand row's right end; collapsed = laid over the 28px mark, which swaps to «›» on hover/focus (expand = click the mark). Its name shows in `#railtip` right of the rail in both states. ⚠Keep the collapsed button exactly the mark's box (no shift) · the mark's moon tooltip shows only while open (the button covers it when collapsed) · do not put the toggle back in flow under the mark (read as a stray bordered box).
  - ⚠Needs-me pills render into `#rattnl` (rail); every pill selector (click · hover · `actTick` · `actHovShow` · drawer outside-click exceptions) targets `#rattnl`.
  - ⚠The collapsed rail's Attention badge `#rattnb` opens a **peek** (`railShow`, no `lsSet`) — it once called `railSet(true)`, saving `chouette.rail='1'` so the rail stayed open for good. The peek ends on an outside pointerdown, a jump from the list (`actGo` → `railPeekEnd`) or scrim/Esc. Only `railSet` (toggle · Cmd/Ctrl+B) writes the pref (92d-rail.js, test `test_rail_js.test_peek_keeps_saved_pref`).
- ★**Per-tab toolbar `#tbar`** (2026-09-24). **`#tbar` at the very end of the header (right above the body)**. The header does not scroll, so the toolbar is always visible (no sticky needed).
  - ⇒ Contract: one `<div class=tbs data-tb=<mainView>>` per tab inside `#tbar`. `applyMainView` shows only the current tab's. Tabs draw with `tbSet('<mainView>', html)` and bind directly to the returned slot (or global ids). An empty slot collapses the row (`:has`).
  - ⇒ Moved so far: chat (room · filter · thread · count · search · time order · view, static markup) · time (replay · refresh · range · `?`) · token (period day/week/month) · br (repo · ↻) · struct (session · project chips · ↻) · hist (search · last 7/14/30/90 days · loading) · retro (last 7/30 days · loading). Structure's colour axis, test toggle and replay bar stay in the body, attached to the legend/canvas.
  - ⚠struct · hist · retro slots are not in `index.html` — `tbSlot(k, html)` (80-structure) creates them after the last `.tbs` in `#tbar` on first paint and calls `tbSet`. If a static slot is added, `tbSlot` simply becomes `tbSet`.
  - ⇒ Threads: `thsFit` folds chips that do not fit into «+N» (the selected one stays) · click → full list in `#thpop` (max 60). At ≤900px the toolbar wraps to 2 lines.
  - ⚠`tbSet` does not rewrite identical html (keeps an open `<select>` and focus across poll repaints). Code that edits the DOM directly (`tlrp`) is reconciled on the next paint.
  - ⚠The timeline axis is sticky at `top:34px` — when controls left the view head and it became 31.7px, rows showed through the gap. ⇒ `.wvh.wvht:has(+ .tlaxr){min-height:34px}`.
  - ⚠Same family (2026-09-26): the work log's `.wvh` was 31.67px while `.aghd` is sticky at `top:66px` (=34+32), so log text showed through a 0.33px gap. ⇒ `.wvh:has(+ .aghd){box-sizing:border-box;min-height:32px}` (`40-tokens.css`). When changing a sticky head's height, check the `top` of the layer below.
- **One header→content divider** (2026-10-13). Cause: tab captions `.wvh.wvht` drew a second full-width rule under the header rule, and `.brep`/`.rcw` top padding doubled the 12px gap (24–26px).
  - ⇒ Only the header's `var(--nx-rule)` line, then `#feed`'s 12px. `.wvh.wvht{border-bottom-width:0}`; the timeline keeps its line as the axis top (`:has(+ .tlaxr)`). `.brep`/`.rcw` have no top padding.
  - ⇒ Sub-view switches (Pipelines «Pipelines | Harness report» via `tbSlot('pipe')`, Tools «Tools | Session tools» via `tbSlot('tools')`) go in `#tbar`, never in the body.
  - ⚠The sticky caption has no bottom edge while stuck (accepted); a new caption/toolbar row must not add its own rule.
- ★**Right session column → top-right drawer** (2026-09-24). Default is no column; the header «Session» button (`#sesb`, badge = running tool/think · needs-me sessions `attnBadgeN`) opens it. `#lstog` · `body.lsoff/lson` are gone.
  - ⇒ State `chouette.sespin` (1 = pinned = the old right column) · `chouette.sesdr` (1 = drawer open). Old `chouetteLsOff` is migrated once ('0' → pinned, else → drawer) then deleted. `chouette.wkside` shows only when pinned.
  - ⇒ Anything that goes to a row (`cpGo` · attention rows · top chips `#todo .td`) opens via `sesdrReveal()` first. Outside click is a capture `pointerdown` — correct even when a list repaint detaches the target.
  - ⚠Closed is `visibility:hidden` — `display:none` resets `#sess` scroll to 0. Poll repaints run even while closed.
  - ⚠Removing the outside-click exceptions (`#dpop` · `.cmdk` · `.cfgm` · `#alarm` · `#toasts` · `#sdrw`) closes the drawer the moment a diff or popup opened from it is clicked. Esc yields to windows on top, and `preventDefault` blocks the branch-detail Esc.
  - ⚠The drawer sits below `header .hrow` (`--sesdr-top`), not below the whole header.
  - ⇒ Size (09-27): default 640px · height fits content. Left · bottom · bottom-left handles (`#sesrz`, drag · arrows 24px · double-click/Home = default) → `chouette.sesdrsz` {w,h} (0 = default), w 420..min(1200, vw−32) · h (max-height) 240..vh−80. ⚠Handles are fixed siblings outside the aside — inside, they scroll up with it.
  - ⇒ 09-24 cleanup: removed 50's ≤1320px `.lside{display:none}` block (the 45 grid covered everything) · token/retro two-column split is `.split2` (50, #feed ≥1100px, left share `--split2-a`). Retro also emits `split2` (09-24) — ⚠do not delete 50's `.rtg.split2`: 87's default `.rtg` grid is a later file with equal specificity and beats a bare `.split2`. Also removed 60's ≤1000px `.wrap`/`#composein` grid (45 covers it) — only `aside{position:static;order:-1}` remains (removing it moves the feed at pinned 700px, measured by probe).
- ★**Token widget removed from the right panel** (2026-09-24 owner-approved: the right side is the session column only). Off (default) → `body:not(.wkside) .lside > .wku{display:none}` + `buildWku` empties `#wku`.
  - ⚠The donut can appear in the side panel and the token tab at once, so ↻ is a delegated `.wkr` click with no `id` — never revert to `getElementById('wkr')`.
  - ⚠Today's point on the token tab line chart = `tok + liveAdd`. If `WKU.at === WKR.at` use `WKU.liveAdd` (30 s refresh), else `WKR.liveAdd` (re-fetched, 60 s throttle).
- ★**Light theme** (2026-09-24). Settings → «Display» → **one background tone** (black · grey · blue · white · system) = `localStorage.mbTone` → `html[data-tone]`+`html[data-theme]` (before first paint in `app-head.js`; switching via `setTheme` · 90-settings).
  - System = OS light → white, OS dark → the last dark tone (`mbToneDk`, else black). The trial `mbTheme=light` is migrated once to `mbTone=white` and deleted.
  - ⚠Do not add a separate «theme» — it overlapped with background tone, so they were merged (2026-09-24).
  - «Screen style» (`mbLook` → `html[data-look=base|bbs]`, `97-look-bbs.css` + `lookSquare` in 90-settings) is shapes only. ⚠A look never holds a colour literal, except `97a-look-ink.css` (the two «BBS colors» sets); it uses the tone's variables (`tests/test_look_css.py`).
  - Tokens: `css/91-light.css` redefines `--nx-*` (body contrast ≥4.5). Hard-coded colours in old CSS are moved by the `#nxlt` twin (`lite()`) in `00-core.js` to `html[data-ui=next]:where([data-theme=light])`.
  - Colours drawn from JS (canvas · SVG attributes · inline style) use `thc(dark, light)` — on switch `setTheme` repaints the current tab and burndown.
  - ⚠New colours only via `var(--nx-*)` or `thc()`. The twin skips hard-coded colours in selectors containing `data-ui` → add an override in 91-light.
  - ⚠Keep `:where()` — the light twin must have the same specificity as the dark twin so cascade order holds (without it, it beats `html[data-ui=next] .x` rules).
  - ⚠Dark is byte-identical: `#nxcss` text 90,908 chars identical before/after (measured). Rules inside `@media` are skipped by both twins.
- ★**«no repository» flashed for 1–2 s on first load** (2026-09-23). Cause: `SESS=[]` before the first `/api/state` was drawn as «none» (branch-tab chips + `loadBr` error text).
  - ⇒ `STATE_IN` (00-core) turns on with the first state. Before that `loadBr` shows loading only; `poll()` calls `loadBr` again on the first state.
  - ⚠Any new screen that judges «none» from an empty array checks `STATE_IN` first.
- ⚠**Inline `style="left:%"` beats `.rgx i.a1{left:auto}`** (2026-09-23) — the last x-axis label stuck out 1px to the right, causing horizontal scroll on the token tab. ⇒ No inline `left` on the end label.
- ★**A parameter named `T` shadows i18n `T()`** (2026-09-23 · timeline cursor snapshot blank, console `T is not a function`). It broke the moment `T('…')` was used inside `tlCurSnap(T)`.
  - ⇒ The time argument is now `ts`. ⚠Never name a variable or argument `T` (`tlTokAt(T)` has no `T()` call, so still harmless).
- ★**`T()` cannot catch number+unit** (2026-09-23 · `Shown 3` + Korean people counter · a Korean «4 hours ago» remained in the English participant panel). `T()` keys on phrases, so it never sees `n + <Korean minutes unit>`.
  - ⇒ `U(n, <minutes unit>)` · `AGO(t)` · `LATER(t)` · `HM(min)` (next to `cntText`). `ago` · `agoAt` · `agoSec` · `fvAgo` · `bnDur` · `tlSumDur` already use them.
  - ⚠Korean output must stay byte-identical — never append `n` + a Korean counter word directly in a new place. Some all-Korean tooltips (`title`) remain.
  - ⇒ Sentences containing numbers branch whole: `LANG === 'en' ? English sentence : existing Korean expression` (timeline header · summary panel · name-cell tooltip, 09-23). Bar `title` («this segment …») is translated too.
  - ★09-24 full demo English sweep (text · title · aria · placeholder · hover cards · drawer · settings · work window): Hangul 4 → 2. Remaining: the token tab «(sub)» row (`45-tokens.js` does not go through `TN()`).
  - ⚠The server `type`/`desc` suffix ` · session <8 hex>` (English on the wire, `chouette/work.py`) is translated only at the tail by `wkLab()` (35b-worklog-view, `T('session')`) — it contains user data, so never pass it whole to `T()`.
- ★**The language pack keys on the Korean source text** (2026-09-23; Korean and English only).
  - `T(<Korean «Settings»>)` ⇒ `LANG==='ko'` returns the source as-is, `'en'` returns `I18N.en[<same key>]`, **else the source** (around `:12809`). An empty dictionary never breaks the screen.
  - ⚠**Never wrap fragments in `T()`** — pieces joined to numbers or HTML like the Korean counter words for items · cases · people break in English word order. Wrap **complete phrases** only (so «22 hours ago» · «300 cases» stay Korean on the English screen — not a defect).
  - ⚠**`T()` cannot reach static HTML** — header, `h2` and the send bar are dressed by JS in `hdrLang()` · `paintCompose()`. New static text must be added there too to switch to English.
  - ⚠When merging the dictionary by script, **a trailing comma on the last entry** and **real newlines inside keys** break `node --check` (both hit here). Keys must match the source `T()` argument **down to spaces and `…`**.
  - ⛔Code comments are English, but **Korean is the canonical screen text** — fill `I18N.en` only.
  - Sentences with numbers/HTML use `KE(koExpr, enExpr)` (05-i18n.js) — the ko argument is **the original expression unchanged**, so Korean bytes do not change. Extra dictionaries `06-i18n-{a..e}.js` · `06-i18n-q.js` («Preferences» strings) append via `Object.assign(I18N.en, …)` (after 05, before 08).
  - Measured 2026-09-24: 897 dictionary entries. English mode at 1440×900 across all tabs, KPI popovers, alarms, session drawer, settings, hover cards and work log: 0 UI Hangul chars (body and title; previously up to 41 body chars and 1,560 title chars per tab). The Korean screen rendered side by side with the old PAGE is line-for-line identical.
  - ★Server-built text (2026-09-24): the server keeps Korean and the **screen** translates — stored old cards translate too. When `T()` misses, `TRX()` (06-i18n-g.js pattern table: «Other N» · «(subagent)» · «Mailbox watch» · failure signatures · git/history/«failed (…)» errors) applies. Health-strip warnings: `hlMsg(w)` picks English by **`key`** and extracts only exception names and numbers from `msg`. In English the saver tooltip shows `main`+`sub` instead of the hook `head`.
    - ⚠Superseded by stage D (2026-10-08): `TRX_EN`/`HL_EN` are gone. Korean the server still sends goes through `srvEn()` (06-i18n-g.js) at the caller — when changing `_SIG_RULES` or burn row names, update `srvEn` too, or the Korean source shows on the English screen.
    - ★2026-09-24: `warn_once(key, msg, en=…)` — the server emits the English original with each warning. `viewer.err` is English; health entries carry `msg` (Korean as-is) + `msgEn`. `hlMsg` prefers `msgEn`, else the `HL_EN` path above (kept for now). ⚠New calls require `en=` — `tests/test_warn_en.py` enforces it via AST (no exceptions).
- ★**English source + `I18N.ko`** (2026-10-08, stage A of the migration). `T('Save')` = English as-is; Korean looks up `I18N.ko` (English → Korean); two Korean readings of one English text = `T('Clear', 'tidy')` → key `'Clear|tidy'`.
  - ⚠A missing ko entry shows English on the Korean screen with no error — `scripts/i18n_check.mjs` (`check.sh --fast`, `--stage=A|B|D`) is the only guard.
  - ⚠Korean mode now translates any `T(x)` whose `x` equals an English dictionary key — user data (names, tool names) must go through `TN()` or skip `T()`.
  - ★Stage D (2026-10-08): the bridge (`I18N.en`, `_legacy`, `i18nBridge`, `UNIT_EN`, `TRX_EN`, `HL_EN`) is removed; `T()` in English returns its input, `U()` takes English units only. `i18n_check --stage=D` fails on any bridge reference. Wire values the page compares verbatim (the Korean «Other» bucket, the Korean «cut off?» state, the Korean lvNm «weekly near limit», attention `why`, mailbox tags) stay Korean on purpose.
  - ⇒ Convert callers with `scripts/i18n_flip.mjs` (dry run lists the manual rest); equivalence = `tests/test_i18n_flip.py` against `tests/fixtures/i18n_legacy_en.json` + `screen_check.mjs --strict`.
    - Remaining Hangul is content: agent descriptions (`lab`), ack notes, message bodies/title tags, project names.
- ★**The palette (Cmd+K) finds sessions by `sid`, not cwd** (2026-09-23 · review finding).
  - `sessions()` is per transcript, so **one cwd can have several sessions** (`:8782` keeps old ones). Rows carry `data-ssid`; lookup is sid first, cwd second. The flash key `cpFlash` is `cpKey(x)` (`s:<sid>`) too.
  - ⚠Even when the row is found, if `.lside` is hidden (`@media max-width:1320px` · `body.dpop`) `scrollIntoView` **does nothing** ⇒ check `row.offsetParent` and explain via `note()`.
  - ⚠Clearing filters and sidebar collapse stays, but **say what was cleared via `note()`** — `saveFil()` persists, so a silent revert looks like lost settings.
  - ⚠In a popup (`ISPOP`) `cpOpen()` returns at once — `#cmdk` is outside `.wrap` so it would open, but the earlier-registered diff handler eats Esc and calls `window.close()`.
- ★**Descendant-selector trap — fourth time in this file** (2026-09-22).
  Cause: JS adds `run`/`warm` to **`.sxw`** (`:12490` · `:12526`) but CSS was `.sx.run .sd` · `.sx.warm .sd`. ★Measured **0** matches. Worse, 7 state colours (`.s-tool/.s-ask/.s-think/.s-abort/.s-wait/.s-done/.s-unknown .sd`) paint every `.sd`, so **fixing the selector still shows nothing**.
  ⇒ **Deleted** rather than revived — the dot (`.sd`) encodes **state only** (adding age puts two axes on one dot). The age signal is already `.sxw.idlelong .sx2`. The JS `warm` branch went too.
  ⚠`run` stays — `.sxw.run .sp` (bold project name) really uses it. ⚠Lowering specificity with `:where()` was **not the answer** (state colours still win). ⚠Before deleting, check other consumers with `grep -n "warm" chat_server.py`.
- ★**Secondary text grey is fixed by «palette», not «per spot»** (2026-09-21; secondary text was too faint overall).
  **24** neutral greys had sprawled and the floor sank to **2.03:1** (`.stbr` #3d4756) — raising spot by spot makes the tone patchy.
  ⇒ **Converged** to five steps (`#c3ccda` 10.9 > `#a8b3c4` 8.6 > `#8b95a7` 6.3 > `#7e8896` 5.3 > `#6b7688` 4.2 floor), raising everything one step while keeping the hierarchy (evidence comment above `.cnt`).
  ⚠**No new colours** — this consolidates, it does not add. ⚠**Never revert downward.** ⚠State colours (red · yellow · green · blue) and the estimate hierarchy (`.burn em`) are out of scope.
- ★**Saved views — restore is «set variables + call renders» as one unit** (2026-09-21). With six filter layers,
  the same combination was rebuilt by hand every time. `mbViews` (localStorage · `[{v:1,n,s}]` · max 12 · 16 state fields).
  - ⚠Changing DOM values without calling renders desyncs screen and state ⇒ `vwApply()` applies `saveFil()` · `fvSave()`
    then calls `buildRooms`/`buildTabs`/`buildSessions`/`full()`/`setMainView()`.
  - ⚠**One-off UI is not saved** (modals · scroll position · split ratio · alarm window) — restoring it surprises people.
  - ⚠Tag with `v:1`. If the format changes, do not silently drop old views — say so in one line.
  - A per-item `✕` cannot go inside `<option>`, so it is a **custom dropdown** (`#vwb`/`#vwpop`) — reverting to
    `select` loses the delete buttons.
- ★**Boot did not repaint the saved view — the tab was lit but the body was empty**
  (2026-09-09 · surfaced while adding the «daily» tab).
  - Boot was only `setTimeout(… applyMainView(); buildMv(); loadTl(true) …)`; **per-view entry lived only in
    `setMainView` (= tab click)**. So reloading with `localStorage.mbMainView` = `fail`
    left `#feed` at `feedLen 0` **forever.** The tab showed `on`, so it read as «is the server dead?».
  - ⚠**Do not assume «blank» is the same for every view.** Measured, `token` was not — the main poll (2.5 s)
    calls `loadWku()`, which ends with `if(mainView === 'token') paintToken()`, so it **paints itself on the first poll.**
    So `fail` (and `daily` at the time) were broken, and `token` was merely 2.5 s late.
  - ⇒ `bootView()`, called from the boot `setTimeout`. ⚠**Never substitute `setMainView(mainView)`** — its
    `fvMarkSeen()` marks failures as seen **on reload alone**, clearing the bell and tab badge. Badges must clear
    **only when the user clicks** the tab.
  - Repro: in the console `localStorage.mbMainView='fail'`, reload → `document.getElementById('feed').innerHTML.length`.
- ★**The «daily» tab was removed** (2026-09-21).
  - Cause: updates depended on **manually running** `/today`, so `summaries.json` stopped on 9/9 (last 3 of
    99 · 12-day gap). No cron/launchd, and summaries must be written by a model, so it cannot be automated.
  - Removed: backend `daily()` · `_daily_*` · `/api/daily` 137 lines · CSS `.dl*` 28 lines · JS `paintDaily` family
    97 lines · 1 tab. Data (`~/claude-daily/`) and backup (`backup/mailbox-20260921-141109.tar.gz`) were kept.
  - ⚠**Do not delete `_tx_cwd` (formerly `_daily_cwd`)** — the timeline uses it (`:2126`). `.wvh`/`.wvempty` CSS is
    shared with the «work log». Only these two were kept outside the daily block; the rest was removed.
  - ★**`cwd` is read from the «end» of the transcript** (measured 2026-09-09). `--resume` changes the folder —
    `8b12c025` started in the home directory and moved to `~/.mailbox-mcp` from 13:19. Reading the first line gives a false name.
- ★**Never leave «a spot that does nothing when clicked»** (2026-09-08).
  - `.tlr` had `cursor:pointer`, but the click handler was **only on the bar** —
    a pointer cursor that does nothing reads as broken.
  - ⇒ The name cell (`.tlnm[data-tlt]`) opens the same drawer. Target is **the running one first, else the last**
    (`pickIt`) — «what is it doing now» is this screen's question. Without a tid, nothing is bound.
  - ⚠The name-cell click needs `stopPropagation()` — otherwise it leaks into the time cursor's pin toggle.
- ★**Stale dimming (`html.agstale`) made held numbers unreadable** (2026-10-05, demo 900 light: opacity .45 + grayscale(.7) = 1.81-2.63:1). ⇒ opacity .8, no grayscale: min 3.24:1 light (`.sbok` 3.47) / 3.88:1 dark; «as of N s ago» carries the «old» signal. ⚠.7 still left light `.sbok` at 2.89:1 — do not go lower without re-measuring both themes.
- ★**Poll-time cell swaps dropped keyboard focus** — cells `replaceWith`'d on an HTML change lost focus within 2-3 s. ⇒ copy attributes + `innerHTML` onto the same node; ⚠skip `aria-expanded` (popAnchor/popHide own it on the live node). Same for Cmd+K: `cpOpen` keeps the opener, `cpClose` refocuses it (`preventScroll`, cpGo scrolls after).
- ★**Pipeline clicks dropped focus to BODY** (2026-10-05, «Standard templates» / «Open draft» / palette preset by keyboard). `plPaint` replaces `.plw` with innerHTML, so the pressed button no longer exists. ⇒ call `plRefocus(sel, ...)` (48d) after `plPaint()` with stable `data-` selectors: the opened panel's first control, else the same control. ⚠Palette presets must stay `<button>`. As `div draggable` they could only be dragged; Enter and click did nothing.
- **Agent labels showed the raw `[pl:…]` tag.** Cause: the row label is the raw Agent `description`/SendMessage `summary`, and pipeline linking (`plDescStage` · `plTagNames` · `wpRunOf`) reads the tag from the same raw `lab`/`desc`.
  - ⇒ `plStrip()` (00-core) only at display time — strips only the leading tag (including after «type: »). `test_pl_tag_strip_js`.
  - ⚠Stripping `lab`/`desc` on the server turns pipeline stage lights off. Never touch the source fields.
- ⚠**Header KPI strip removed** (`#kn`, former 56/56b). 5h/7d quota shows only in the status bar `#sbar`.
  - ⇒ `screen_check.mjs` / `readme_cdp.mjs` wait for first render on `#sbar` text; `screen_check` fails if `#kn` or `.kni` comes back.
  - ⇒ Each tab then waits for its own replies (`screen_check` `DRAWN`): «text is still» passed on a half-loaded tab under load. Popups have the same table (`DRAWN_POP`). ⚠A new request whose reply reaches a snapshot needs its condition there, not a higher tolerance or settle time. ⚠A condition only reads: painting for the page hid a reply that was never drawn.
  - ⚠`knQ` (55a), `sesCount` (41), `knUnc` (57) keep their `kn` names on purpose — tests and callers find them by name.
  - Server `extUsage[].rate10` stays in `state()` with no page reader; `fail1h` and `bgskip` were dropped from `state()` (no reader).
- **Tab content heads do not repeat the header title** (`#vtitle`). Timeline · Tokens · Tools · Insights · Pipelines · Structure · Branches heads keep only the caption (age, status, «Tool list»).
  - ⇒ caption-only `.wvh.wvht` keeps the titled row height via `.wvh.wvht:not(:has(>b))` (40-tokens.css); retro emits no `.tlhd` until it has an age.
  - ⚠Do not add the tab name back as a `<b>`; a head whose title narrows the scope («Subagent timeline», «Harness», «Board») stays. `test_tab_head_dedupe_a_js`.

## Filled fields: the edge must be a box-shadow (`90-main-ui.css` base field rule)

- Cause: the light-theme focus border rule in `95-focus` (0,3,1) and the late field-border rule in `90-main-ui.css` (0,2,2) set `border-color` on every field, so a transparent resting border never stays transparent.
- ⇒ A filled field uses `border:0` and draws its hairline / hover edge / focus edge with `box-shadow`.
- ★Hairline on the fill 3.07–3.26:1 in every tone and light; the fill alone is only 1.09–1.15:1 — do not drop the hairline.
- ⚠The select chevron is `!important`: `.tlsel`, `.straxw select` and `#cfgbox .cfgsel` set the `background` shorthand, which erases a plain chevron background-image.

## Running animations: compositor-only (`21-timeline-plrun.css`, `43-pipeline.css`)

- Cause: animating `background-position`, `box-shadow` or an `@property` forces a style recalc every frame.
- ★Demo, 25 s: timeline recalcs 1,569 -> 176, pipeline tab 1,584 -> 140 after moving to `transform`/`opacity` on `::before`/`::after` (2026-10-08).
- ⚠New running/pulse effects animate only `transform`/`opacity` on a pseudo-element; reduced-motion rules target that pseudo-element.
- ★Session dots (`60-sessions.css`, drawer open, 10 s isolated): `pl`/`pl2` box-shadow and `dots` content ~590 recalcs over base each -> ~22 (ring = scaled `::after`, dots = `clip-path` step reveal, composited in Chrome 154).
- ⚠Measure the session list with the drawer open: a closed drawer pauses its animations (`92-sessions-drawer.css`), and `Animation.play()` overrides that pause (false ~600 recalcs).
- ⚠`plpulse` (`43-pipeline.css`, SVG `stroke-dashoffset`, ~600 recalcs/10 s while a loop edge pulses) has no compositor path; left as is.

## Drag-resize: always `dragTrack()` (`08-ui-kit.js`)

- Cause: hand-rolled drags without pointer capture, `pointercancel` or a `!ev.buttons` end stayed stuck when released outside the window.
- ⚠New grips call `dragTrack(e, cap, onMove, onEnd)`; do not add a pointermove/pointerup pair by hand.

## Relative times: always `ago()` (`20`), clock text: `CLK` (`05-i18n.js`)

- Cause: per-screen rounding showed 90–119 s as «2 min» on one screen and «1 min» on another.
- ⚠`ago()` floors; `CLK` caches one `Intl.DateTimeFormat` per language — do not call `toLocaleTimeString` with options in a poll path.

## T() now translates in Korean mode too (`05-i18n.js`)

- Cause: with English source text, Korean mode looks every argument up in `I18N.ko`; before, Korean mode returned the argument unchanged.
- ⚠Never pass user data (stage ids, project/agent names) through `T()` — a name equal to a dictionary text gets translated. Use `TN()` for server placeholders only.
- ⚠Server/exception text through `T()` (`T(c.err)`, `T(e.message)`) is accepted, but it is translated in both languages now.

## Markdown images: hydrated after innerHTML (`00-core.js` mdLinks, `81d` strMdImgs)

- Cause: `md(src, 1)` builds an HTML string, so an `<img>` there would fetch before any path check and show a broken icon.
- ⇒ `mdLinks` marks only relative image URLs (no scheme, no leading `/`, image extension) as `span.mdimg[data-mdimg]`; `strMdImgs` runs right after `el.innerHTML` in `strTreePaintCode` and swaps in a DOM-built `img` only for a listed, non-secret file of 5 MB or less.
- ⚠Never build an `<img` string or inline svg (alt is user data); `img.onerror` puts the span back. Unmarked spans keep the bytes pinned in `tests/test_structure_follow_js.py`.

## Chat counter names the «Outside rooms» card (`92-mainview-tabs.js` rcPaint)

- Cause: the counter excluded the dm card, so «2 rooms» showed above three cards.
- ⇒ `nr` stays the room count; « + Outside rooms» is appended only while the dm card is in `show`.
- ⚠Do not count the dm card as a room — it is not a mailbox room.

## Demo start tab comes from a seeded pref (`ui_prefs.memory_only(seed)`)

- Cause: the demo has no prefs file, so it opened on Timeline like a first run.
- ⇒ `chat_server.main` `--demo` seeds `{"mbMainView": "pipe"}` into the memory store; the real viewer passes no seed and keeps Timeline.
- ⚠Never write the seed to `PATH` — the demo writes nothing to disk.

## Branch chip name has no % floor (`60-sessions.css` `.sx .sb .sbt`)

- Cause: `.sbt{min-width:min(6ch,100%)}` — the % resolves to 0 when the chip (`overflow:visible`) is sized, then to the chip width at layout; a short name («dev») took 6ch and the git state spilled over the account chip.
- ★Headless Chrome: «dev ↑20 ~2» sbt 47px in a 54px chip, 22px over `.sacb`; with `min-width:0` 19px, no overlap; long names unchanged.
- ⇒ `.sbt{min-width:0}`; the chip floor is `.sb{min-width:auto}` (content, capped by `max-width:150px`).
- ⚠Do not put a percentage `min-width` on a child of a box with `overflow:visible` and an automatic min size.

## Esc: menus clear their flags before later handlers run
- Cause: the menus' document keydown listeners (48b PLPSK/PLRV, 48d PLAPK) are registered first and null their flags on Esc; a later handler (48e plDraftEsc) saw no open menu and also closed the draft.
- ★Demo 10-21: draft + pass menu open, one Esc → both closed.
- ⇒ `plEscSnap` (capture phase, never stops the event) records `plMenuOpen()`; plDraftEsc/plEditEsc read that snapshot.
- ⚠Do not move plDraftEsc itself to capture: it would run before layers that preventDefault in bubble (48e new-menu, 48f browser).

## Map prefs from several tabs: patch one entry (`app-head.js` UIS.patch)
- Cause: each tab wrote the whole `mbAttnAck`/`mbAttnSnooze` map back, so the last tab's save dropped the other tab's acks; tabs never re-read prefs.
- ⇒ Per-entry `UIS.patch(key, sub, v|null)`; another tab's POST pings `BroadcastChannel('chouette-prefs')` and a changed `/api/state.uiRev` pulls; keys with a pending local write are not overwritten.
- ⚠Never `lsSetJson` a map that two tabs edit, and never prune by rewriting it — patch `null` per removed entry.

## Tab in the URL hash (`92-mainview-tabs.js` mvHashKey/mvHashSync)
- Cause: the open tab lived only in storage, so `/#structure` links and per-window tabs had no address.
- ⇒ Boot order is hash → this window's `tabOwn` → `mbStartView` → `mbMainView` → default; `setMainView` writes `#<name>` with `history.replaceState`; `hashchange` switches tab.
- ⚠`mvHashKey`/`mvHashOf` stay function declarations with the map inside — 05-i18n calls them before 92 runs (a top-level `const` is in TDZ).
- ⚠Popups (`/diff` `/work` `/brdiff`) never read or write the hash; a tab in `mbTabsOff` is refused even from the hash. Use `replaceState`, not `location.hash =` (one history entry per tab switch).

## One page, one namespace: a top-level function name must be unique across `web/js`
- Cause: a new `svSet` helper in 55 shadowed `async function svSet(body)` in 90-settings — the PAGE is one script, so the later declaration wins and every page threw on load.
- ⇒ Pick a new name after `grep -n "function <name>" web/js`; `tests/test_main_acct_redraw_js.py` fails on any duplicate top-level function name.
- ⚠`check.sh --fast` does not load the page — only `--full` (screen_check) shows the load-time exception.

## A fold summary holds no buttons or code chips
- Cause: inside `<summary>` every click toggles the `<details>`, so a button or a `user-select:all` code chip there cannot be used without folding the card.
- ⇒ Keep commands and controls in the body (47d runtime card: the brew `<code>` stays in the body; the summary is text and badges only).

## A state class must not reuse a component class name
- Cause: the folded «Working now» pane got class `plnc`, the node-chip class; `.plnc{nowrap;overflow:hidden}` then applied to the whole run pane (hidnote 964/776 px at 900).
- ⇒ State classes get their own name (`plmdf`); grep the CSS for the name before adding a class. Same family as the `data-term` / `data-plmode` attribute clashes.

## Layout changes that are not window resizes must refit the status bar
- Cause: the status bar refits only on `resize`; the rail toggle (Cmd+B) changes its width without one, so CLI cells stayed ellipsised until the next poll (~1.5 s).
- ⇒ `railApply` schedules one `buildSbar` on the next frame. ⚠Any new push-layout toggle needs the same call.

## Arrow-opened files must hand focus back to the list
- Cause: opening a file re-renders the pane (diff popup `diffShow` replaces `#dbody`; structure `strSrcShow` focuses the code pane), so the next arrow scrolled code or had no row to start from.
- ⇒ Arrows move the highlight at once and open after 250 ms of quiet (`strTreeOpenLater`, `dfListKey`); the open re-focuses the tree / picked row. ⚠Per-keypress opening re-renders the whole patch each time.

## Diff window list loses its scroll on open (sweep 18)
- Cause: `diffShow` rebuilds `#dbody` at scrollTop 0, so after an arrow-key or click open the picked row sat below the list edge (★row top 1750 vs list bottom 929).
- ⇒ `dfPickOpen` (35c) keeps the `.dfl` scrollTop across `diffShow`.
- ⚠Focus the picked row with preventScroll only; do not scrollIntoView (no auto-centre).
- ⚠Structure source tree: a mouse click on a file row hands focus back to `.srtt` too (81b click path), not only the arrow path — otherwise arrows scroll the code pane after a click.

## Source tree: the large-repo first fold must wait for an early filter (81b `strTreePaintList`)
- Cause: over 1500 files the first paint folds every folder; a filter typed while the list was loading had already cleared `dfShut`, so its matches ended up inside folded folders.
- ⇒ The fold runs only with an empty filter; `q.fresh` stays set until then, so clearing the filter starts folded.
- ⚠Do not drop the fold instead: a 20000-row paint stalls the child window.

## Timeline tab dot must count main sessions working without subagents
- Cause: the dot counted only `SESS[].sub`; a session working in its own turn (state `tool`/`think`, no subagent, no open run) lit no tab, so the screen looked idle.
- ⇒ `buildMv` (92) also counts `tool`/`think` sessions under 600 s idle; the tooltip names both counts.
- ⚠Keep the 600 s cut in step with the session list mute rule (40b) — a stale «working» row must not light the tab.

## Branch chip `.brh` collides with the section heading `.brh` (`web/css/80-branch.css`)
- Cause: `.brh` is both the HEAD-colour chip modifier and the section heading (`40-tokens.css`: `display:flex; margin-bottom:6px`), so the HEAD branch chip became a flex container, where `text-overflow:ellipsis` does not apply (★1100 px: 193 px name cut at 128 px with no ellipsis).
- ⇒ `.brf.brh` sets `display:inline-block; margin-bottom:0`. Side-pane commit rows: `.brdf[data-bpp] em` is `nowrap` + `flex:0 0 auto`, so «sha · age» never breaks mid-token (★was 39 px tall, two lines, at every width).
- ⚠Never put that `nowrap` on bare `.brdf em`. Worktree file rows (89 `data-wkd`) hold status + ⚠ + up to 4 owner chips in the same `em`, as adjacent spans with no break point (★4 chips = 315 px: path 0 px and row overflow in the 300 px pane). ⇒ `.brdf[data-wkd] em` is a wrapping flex box, `max-width:62%` (★path 106 px, no overflow).
- ⚠A new chip modifier must not reuse a layout class name; grep `web/css` for the bare class first.
- ★**`.tvwt td` nowrap outranks single-class cell rules (Tools table)** — `.tvwfs{white-space:normal}` lost, so flag chips hid behind an ellipsis (58 at 900 en) and paths lost their file name at the cut.
  ⇒ `.tvwt td.tvwp` / `.tvwt td.tvwfs` wrap (`41-tools.css`). ⚠A per-cell override needs `td.<class>` specificity.
- ★**Header room member strip: only the last member shrank** — an earlier long id clipped mid-word and hid the rest.
  ⇒ every `.rmw` shrinks with its own ellipsis, min 2.5em (`93-header-toolbar.css`). Participants room rows: owner column `minmax(0,max-content)`, name ≥ 80px (`90-main-ui.css`).
- ★**Shrinking alone is not enough: 8 members at 1440 sat at 31px each and still overflowed** — the last 2.5 members and the «+N» were clipped with no sign.
  ⇒ `rcFitMem` (`92-mainview-tabs.js`) measures at natural width (`.rmfit`), drops members from the end until the strip fits and counts them in `.rmmore` «+N»; a ResizeObserver on the toolbar and `#tabs` refits.
  ⚠Do not observe `.rooms` itself — the refit resizes it and re-triggers.

## Enter in the shared dialog's input must submit, not press «Cancel» (`web/js/08c-confirm.js`)
- Cause: `uiPrompt` reuses the confirm dialog, where «Cancel» holds initial focus and Enter keeps the button default; with no `<form>`, Enter in the input would do nothing, and a key handler keyed on focus could answer «Cancel».
- ⇒ `ucfKey` submits on Enter only while the input is focused in prompt mode (`preventDefault`, `ucfDone(true)`); the input, not «Cancel», gets initial focus.
- ⚠Skip Enter while `e.isComposing` or `keyCode === 229` (Safari): the Korean IME commit Enter would otherwise submit a half-typed syllable.
- ⚠Esc during composition only ends the composition (native `prompt()` did the same); closing dropped the typed text. The dialog `cancel` event has no `isComposing`, so the input's `data-ime` flag (compositionstart/end) answers there (`test_prompt_ime_escape_keeps_dialog`).
- ⚠Read `inp.value` before `close()` and clear it after; the typed value is set and read with `.value` only, never `innerHTML`.
- ⚠Chrome may close a modal `<dialog>` itself, with no `cancel`, after repeated prevented cancels (3rd Esc during IME composition). The typed prompt text is lost and this cannot be prevented.
  ⇒ a `close` listener only clears the stuck `UCF` (else every later dialog resolves «Cancel» as `ucf-busy`); it skips while `d.open`, since our own `close()` queues a close event that can land after a reopen (`test_forced_close_without_cancel_clears_state`).
- ⚠`ucfKey` uses `stopImmediatePropagation`, not `stopPropagation`: the 98b tour keydown is on the same window-capture target and would still run.

## Old Tools/Connections views redirect to the Tools tab by load order (`05-i18n.js` mainView · `47a-tools-tab.js` TLVIEW · `46-tokens-tab.js` · `48-pipeline.js` PLVIEW)
- Cause: «Tools» and «Connections» lived in the Tokens tab, then in Pipelines; a stored `chouette.tkview` or `chouette.plview` of `tools`/`conn` (or `#tokens`/`#pipelines` with it) must open that view in the Tools tab, but 46 deletes `chouette.tkview` and 48 rewrites a `tools`/`conn` `chouette.plview` to 'pipe' at load.
- ⇒ 05 resolves `mainView` to 'tools', sets `mvToolsMoved` and calls `tabSet('mbMainView','tools')`; 47a seeds `TLVIEW` from `mvToolsMoved`, never the old keys, and saves `chouette.tlview`.
- ⚠Without that `tabSet`, the stored tab stays 'token'/'pipe' and the old key is gone, so a second reload opens Tokens › Usage or Pipelines.
- ⚠Only 05 reads the old values; it must stay before 46 and 48. Reading them in any later file loses the redirect.

## The Config map in the Harness report repeats nothing of the report (`47b-harness.js` hnCfgHtml)
- Cause: standalone, `hnCfgHtml` paints its own `.hnw`, platform switch and «Check results» line; inside the report they would show twice, and two `.hnw` break every handler that takes `document.querySelector('.hnw')`.
- ⇒ The report calls `hnCfgHtml(proj, emb)` with `emb` set: only `.hncfgw` + `<details class=hncfg>` inside the report's `.hnw`; the report draws the switch and the check line once.
- ⚠Never drop `emb` from the report's call, and never add `.hnw`, `hnPlatSwitch` or `hnVdLine` to the `emb` branch.

## The Tools list loads the harness itself (`47-tools.js` paintTools → `47b-harness.js` hnLoad)
- Cause: list decorations (stage chips, check marks, «not installed» rows, the «Check results» line) come from `/api/harness`, which only the Harness report loaded; opening the Tools tab first left them empty for good.
- ⇒ `paintTools` calls `hnLoad(PLS.proj, false)` on every paint (cached per project, skipped when feature `harness` is off); no harness data still means plain rows.
- ⚠Do not rely on the Harness report having run first, and never show «not installed» or a zero count while the load is pending.

## A first reply must paint under a resting pointer (`47a-tools-tab.js` tlPaint `fill` · `47b-harness.js` hnLoad · `47g-harness-next.js` hnNxLoad)
- Cause: `tlPaint(true)` holds every poll repaint while a `.tvw [title]` cell is hovered, and the replies of `/api/harness` and `/api/verdict-guide` repaint as polls; with the pointer at rest the check results and «Next step» were loaded but never drawn.
- ⇒ Both loads pass `fill` when the reply brings content not shown before (first harness reply even when it failed, first good one after a failure, end of a `scanning` run, first non-empty guide per language); `fill` skips the hover hold only (`tests/test_tools_first_reply_js.py`).
- ⚠Do not pass `fill` for a refresh, a repeated failure, a state poll or a partial `scanning` reply (every 5 s): each rebuild closes the open tooltip.
- ⚠Do not replace it with a plain `tlPaint()`: that also skips the focus guard and drops keyboard focus to <body>.
- The Harness report has the same hold (`48-pipeline.js` paintPipe, `.hnw [title]:hover`) and takes the same `fill`; ⚠its focus, open `<select>` and drag holds still win over `fill`.

## A plugin without a listed item still needs a «Plugins» row (`chouette/toolinv_load.py` plugin_sums)
- Cause: the rows were summed from the item list only; an LSP-only plugin has no skill, agent, command, MCP or hook file, so it had no row and no «Enable» (★live 2026-12-23: `swift-lsp`, installed and off, was missing).
- ⇒ `/api/tools` passes `toolinv.plugin_states()` (installed_plugins.json + `enabledPlugins`); a plugin with no item gets `n` 0, `load` null (`test_plugin_without_items_is_listed`).
- ⚠Never build that list from items alone: what can be turned off must stay visible so it can be turned on.

## Claude Code skill/MCP check results live in the Tools list (`47-tools.js` tvwHn · `47b-harness.js` hnVdStep)
- Cause: «Check results» counts every harness row, but under Claude Code «Config map» no longer draws skill/MCP rows; the list rows carry them, joined by `tid` = Tools `id`.
- ⇒ `hnVdStep` searches the current view only (`.hncfgw` in the Harness report, `.tvw` in the Tools tab); past the last row `hnVdGo` hands off to the other view via `HN.vdPend`/`HN.vdTo` + `hnVdPendRun`; a flagged row with no list item (stage names an uninstalled skill, server missing from the list) is drawn as a `.tvwmiss` row so the count still has a target (`test_verdict_line_and_rows`).
- ⚠No harness data (not loaded, failed, feature off, another platform) = plain list rows, never «not installed».
- ⚠A hand-off switches tabs, and 92 `mvScrollBack` then re-applies that tab's saved scrollTop for up to 4 s, which undid the step's `scrollIntoView` (★live 2026-11-20: row at top 3269 while the feed showed 104–1040) ⇒ `hnVdStep` calls 92 `mvScrollStop()` right before it scrolls (`test_r3_step_ends_tab_scroll_restore`).

## A tab added after a saved tab order lands at its stock place (`90b-mypref.js` mpOrder)
- Cause: `mpOrder` appended every key missing from `mbTabs` last, so moving Tools in `MP_TABS` changed nothing on a screen whose order was saved before Tools existed.
- ⇒ A missing key goes right after its stock predecessor in the saved order; with no predecessor saved it is appended (`test_r1_old_saved_order_gets_tools_below_structure` · `test_tabs_normalise`).
- ⚠Shortcut digits follow the rail position (`buildMv` kbN): inserting a tab shifts every later tab's digit.

## Focus after a confirmed dialog that repaints (`08c-confirm.js` ucfRefocus)
- Cause: `ucfDone` focused the opener and then resolved; the caller's repaint after its `await` (`plPaint`, `loadTl`) removed that node, so focus fell to BODY.
- ⇒ After resolving, a capped window (one MutationObserver, 3 s) focuses the first enabled `sels` twin only while focus is on BODY/null (`test_refocus_twin_after_caller_repaint`).
- ⚠It ends on any focusin it did not cause, a pointerdown or a new dialog — never steal focus the person moved (`test_refocus_never_steals_and_ends`).
- ⚠Prompt mode keeps the input focused on presses on title/body text (`ucfPtrKeep`); confirm/alert keep text selectable.
- **The English demo showed a Korean stage name in a «pipeline · stage» chip** (`chouette/demo_tools.py`): a demo skill row named a short stage title that `PLG_NAMES.en` (06-i18n-w.js) does not map, while the real release pipeline's longer title is mapped.
  ⇒ Demo rows reuse real pipeline stage titles. Test `tests/test_demo_stage_names_en.py` checks every demo `"stage"` against `PLG_NAMES.en`.
  ⚠Do not rename demo stage titles to English — the Korean demo then shows English (same reason as the demo pipeline titles).

## A programmatic view switch closes popovers and the Remove-hook dialog (`92-mainview-tabs.js` mvCloseOverlays)
- Cause: UIPOPS popovers close only on outside click / Esc, so a switch with no click (digit shortcut, `setMainView` from code) left «Message preview» (#rvq) and the body-attached «Remove hook» dialog (HNRM) over the new tab.
- ⇒ `setMainView` calls `mvCloseOverlays` only when the view actually changes: every open UIPOPS entry gets `close(false)`, an open HNRM gets `hnRmClose()` with focus kept where it was (`test_switch_closes_popover_and_hookrm` · `test_same_view_closes_nothing`).
- ⚠Close before the new view's work, never after — a jump that opens a popover while switching (`hnVdGo`) must end with it open (`test_popover_opened_by_new_view_stays_open`). Diff windows are not UIPOPS and stay open.

## Closing Settings discards unsaved edits (`90-settings.js` cfgDropDrafts)
- Cause: feature toggles (MPF_PEND), mailbox watch (MW_PEND) and preference texts (MPDRAFT, MPERR) outlived `cfgClose`, so a reopen showed old edits and a «Changes ... Save/Undo» bar.
- ⇒ `cfgClose` calls `cfgDropDrafts` after hiding the modal; only an open modal is affected (`tests/test_cfg_close_drops_drafts_js.py`).
- ⚠Saved-result notes (MPF_NOTE · MW_NOTE · MPDONE) stay — they report a save that already happened. MPDRAFT is a `const`: empty it, never reassign.
- ⚠Drop an MPERR key only when MPDRAFT holds the same key. MPERR also carries post-save outcomes (3 s re-read «Not applied», OTEL, «Applied, but not to …», per-account notes) with MPDONE still 2; clearing all of it left the row on «Checking…» after a reopen.

## `--nx-info-bg` is a filled-button colour for white text (`85c-diag.css` .dxchip)
- Cause: the Diagnostics hook chip put `--nx-t1` on `--nx-info-bg` (#1f63da light) — ★2.63:1 light, 3.3:1 dark.
- ⇒ Text chips use a tint, `color-mix(in srgb, var(--nx-info) 14%, transparent)`, with `--nx-t1` (★11.57:1 light, 9.66:1 dark, blended over the panel).
- ⚠Pair `--nx-info-bg` only with an explicit `#fff` under `html[data-ui]` (the light twin remaps `#fff`); dots and bars without text are exempt.

## A post-save note in MPERR clears MPDONE (`90b-mypref.js` mpCcSetRun · mpAcctApplyRun)
- Cause: the 3 s re-read set MPERR («Not applied» / «Could not re-read») but left MPDONE at 2; typing, an unchanged Apply or `cfgDropDrafts` deleted the note and the row read «Checking…» for good.
- ⇒ Setting a re-read note deletes MPDONE[key] (`tests/test_mypref_js.py` ReRead).
- ⚠Every MPERR note is a thunk built at paint (`mpBadF` · `mpAppliedF` · `() => mpSrvErr(r)`); a pre-translated string stays in the old language after a switch. Read it through `mpErrTxt`; user data and server text stay outside T().

## Page overlays stacked or outlived a view switch (`92` `ovCloseAll`)
- Cause: #bell, #vwb and #gear stop propagation, so the alarm, saved views and UIPOPS popovers never saw each other's opener as an outside click; a mouse tab click re-renders its own button, so the `!document.contains(e.target)` guards skipped it too.
- ⇒ `ovCloseAll(keep)` closes UIPOPS, the alarm and saved views; every opener (bell, vwb, «?» help, timeline popovers, Settings) and `mvCloseOverlays` call it. Body menus in Pipelines are registered with `popReg`. Shortcuts stay off while the Quota modal is open; ⌘K does nothing over Settings. Test `tests/test_overlay_solo_js.py`.
- ⚠The alarm stays only while a control inside it has focus: `openAlarm` focuses `#alarm` itself, and counting that kept the alarm under help and across every view switch.

## Health strip «Unread» opened and closed the alarm in one click (`25` buildTodo `.td`)
- Cause: the cell called `openAlarm(true)` without stopping propagation, so the `95-poll` window outside-click listener saw a click outside `#alarm` with `alarmOpen` true and closed it.
- ⇒ The bell branch does what `#bell` does: `e.stopPropagation(); ovCloseAll('alarm'); openAlarm(true)` (`tests/test_todo_unread_alarm_js.py`).
- ⚠Any control outside `#alarm` that opens the alarm must stop propagation, or the same click closes it.

## «Session tools» kinds left the orbit (`47m` mcpcKindStage · `47k` mcpcSize)
- Cause: skills, agents and hooks drew on the MCP orbit; 150 items grew the stage to ~4200px at 900 and a ring said nothing about order, scope or the hook lifecycle.
- ⇒ `mcpcKindStage` = header + the per-kind view (47o/47p/47q, looked up with `typeof`, else `mcpcKindList`); `mcpcSize` returns the fit height for kinds; orbit, `mcpcGrowH` and drag-onto-core stay MCP-only (`tests/test_mcpconn_kinds_js.py` `test_R5_*`).
- ⚠Every kind item is a `<button data-mcpcn aria-pressed>` with one `st-*` class: the 47k click handler, the morph focus key and the side cards all key on `data-mcpcn`. No `draggable`, no inline position.
- ⚠Kind colours `--nx-k-*` (41c) are set for dark and light; ★lowest non-text contrast 12-04 dark 5.55 · light 4.89. A new kind needs both themes measured.

## «Session tools» session pick survives a poll without its row (`47k` mcpcKeep · `47l` mcpcSend)
- Cause: one `/api/state` answer without the picked session (or with it flickering to done) re-picked the top row, so the view jumped to another session with no input.
- ⇒ `mcpcKeep` draws the last-seen row in its last slot (`MCPC.lastAt`) for `MCPC_GONE_MS` (30 s); `mcpcSend` on such a kept row shows «This session is not live right now, so nothing was sent».
- ⚠Do not append the kept row (`rows.concat`): the picked chip moved to the end of the strip and back on every flicker.

## «Session tools» picked chip jumped to the front of the strip (`47k` mcpcStripOrder · mcpcReveal)
- Cause: the strip sorted the pick first so it stayed in view on one scrolling line; every click moved the pressed chip to the start.
- ⇒ Order is attention (needs-response, FYI) then input order; the pick keeps its slot. `mcpcReveal` scrolls only as far as needed to show the picked chip, on a new pick or a freshly built strip (`tests/test_mcpconn_js.py` `test_R5_*`).
- ⇒ While the view stays open `mcpcStripHold` keeps every chip's slot (`MCPC.order`); new sessions go last; a freshly built view sorts again.
- ⚠Do not reveal on every poll: polls keep the person's sideways scroll. Do not reset `scrollLeft` on click.
- ⚠Do not sort on every poll: `/api/state` lists sessions by state then recency and attention changes, so chips moved with no input.

## «Session tools» unused items failed contrast (`41c`–`41f` `.st-unused`)
- Cause: unused hooks, skills, agents and the fallback list faded the whole element with `opacity:.45`; ★measured 1.94–2.63:1 (agent count «0», hook «Active» mark, skill chips, agent names), below 4.5:1.
- ⇒ Muted by colour: text goes to `--nx-t3` (★≥4.5:1 on `--nx-panel` in dark, grey, blue and light), no opacity; the legend swatch follows (`tests/test_mcpconn_unused_contrast_css.py`).
- ⚠Never put opacity on an `.st-unused` element: it fades text too, and no text colour can win it back. `.dim` (filtered out) keeps its opacity on purpose.

## Cmd+K palette groups repaint after async loads (`40d` cpGroupsHtml · cpWarm)
- Cause: pipeline and tool lists load after the palette opens; an index-kept selection jumped to another row on the repaint, and a list still null read as an empty group.
- ⇒ `cpPaint` keeps the selection by `cpRowKey` (session `cpKey`, else `cpk:key`); a null list shows «Loading…», a failed one «Could not load»; `cpWarm` retries 20 × 400 ms while a load started elsewhere is still in flight (`tests/test_palette_groups_js.py`).
- ⚠Group headers and «+n more» carry no `data-i` and never enter `cpRows`: ↑/↓ and the click handler index `cpRows` directly.
- ⚠Search only names and metadata: pipeline `use`/`rules`/stage task and tool file text stay out of every `hay` (rule 1).

## One Esc closes one layer: the Cmd+K palette and «Saved views» (`40-sessions.js` cpEsc · `97-saved-views.js` vwEsc)
- Cause: every layer has its own document keydown listener, so file order decided who saw Esc: one press closed the palette and Alerts or «Run» together, or only the status-bar popover under the palette.
- ⇒ `cpEsc` listens on window capture and stops the event while the palette is open; `vwEsc` is document capture like the 08-ui-kit popovers.
- ⚠The shared dialog (08c) must register first on window capture or it loses its Esc to the palette (`tests/test_overlay_solo_js.py` takes the order from the page).
- ⚠Do not put «Saved views» in `popReg`: its opener calls `ovCloseAll('vw')` right after opening and would close it again.

## Preferences with two pages open (`15-alarms.js` apolSync · `20-session-state.js` sessFilSync · `41-sesdrawer.js` sesdrSave · `90g-pref-sync.js` prefSync)
- Cause: a preference read once at load and written back whole put the other page's old fields back (alert level, drawer pin, session filter).
- ⇒ Re-read it in `UIS.onChange`, or write only the key that changed.
- ⚠An `onChange` listener never writes a preference: two pages would answer each other for ever (`tests/test_prefs_two_pages_js.py`).
- ⇒ Display preferences are applied by the receiving page in place (`prefSync`, `setLang`/`setLook`/`setFs` with `quiet`), with no reload.
- ⚠A repaint waits while a field it would rebuild holds uncommitted text, during IME input, an open select, a press or a drag. Exempt fields are listed by name (`PSY_KEEP`); add one only when no repaint rebuilds it, or when its text is stored on input and its own repaint puts it back.
- ⚠A search box filled from a variable without `value=` differs from `defaultValue` for as long as it has text (`#histq`): counted, it would hold the change for ever, also after a reload.
- ⚠A press counts only for button 0 and ends on a move without a button, a key or window blur too: a menu or a native select popup swallows the release.
- ⚠Closed popovers and hidden toolbars keep their old text in the DOM (`PSY_SHUT`): counted, they would hold the change for ever.

## `kbHold` after hiding the focused node (`97` vwApply · `98b` tourEnd)
- Cause: an element hidden with `hidden` or `display:none` stays `document.activeElement` until the next frame; `kbHold` sees focus outside BODY and gives up, then focus falls to BODY.
- ⇒ `blur()` the hidden node first. A node removed by `innerHTML` needs nothing.

## Demo values come from one hash stream (`chouette/demo_data.py` `_Seq`)
- Cause: demo_data and demo_git still drew from `random.Random` under `# nosec B311` after demo.py moved to the SHA-256 `_Seq`.
- ⇒ `_Seq` (randint · choice · sample) lives in demo_data; demo.py and demo_git import it. Values changed, so the demo screen baseline was refreshed.
- ⚠Never add `random` to a demo module — `tests/test_demo_data.py` `test_demo_modules_use_no_prng`.
- ⚠Demo scanner counts (`n`, trivy-image `fixable`/`waiting`) are derived from their `top` items (`chouette/demo_rel.py`); a count with no items makes the security window header disagree with the list (`tests/test_demo_sec_images.py`).

## A Settings pane that reads `MPSRV` stays on «Loading…» (`90b` `mpSrvLoad` · `90d` `mwMount`)
- Cause: `mpSrvLoad` repaints only for categories in its guard (`me`/`sv`/`ft`) and `mwMount` mounts «Mailbox watch» only for `CFGCAT === 'ft'`; a pane outside them gets no repaint when the load ends.
- ⇒ Any new pane that renders `MPSRV` data is added to both checks (`tests/test_settings_ft_pane_js.py`).
- ⚠Do not render it as empty on a null `MPSRV`: show «Loading…» or the error line.
- ⚠«Preferences» must fit 1920×900 without scrolling (★live 12-15, two accounts: ko 687 vs 666 px with the file path on its own line; en 680 vs 654 with the «Account» row stacked; after both fixes content ends at ko 616/666, en 633/654). The path stays on the intro's tooltip (`tests/test_settings_js.py` `test_pref_pane_slim`) and «Account» stays inline until «Per account» is on; en has ~5 px left, so measure the live pane before adding a row.

## Overview is tab 1, so every shortcut digit shifted (`90b` MP_TABS · `98-a11y` · `92` buildMv kbN)
- Cause: the shortcut digit is the rail position; Overview at index 0 moved Pipelines to 2 and made the stock row 10 tabs.
- ⇒ Digit 0 opens the 10th tab and the tab tooltip names it; `mpOrder` puts a missing stock-first key first, so orders saved before Overview get it at the top, the rest unchanged (`tests/test_overview_tab_js.py`).
- ⚠An 11th tab gets no digit: add it after 'chat' or drop a tab, and update the «1–N» help label.
- ⚠Overview has no `TAB_FEAT` entry and is the empty-storage default; 'time' stays the feature-off fallback and the unhideable tab.

## Overview stayed blank after a tab round trip (`49-overview.js` ovPaint · `08` setHtml `_sh`)
- Cause: other tabs write `#feed.innerHTML` without clearing `setHtml`'s `_sh`, so after ov -> token -> ov an unchanged Overview was skipped and the old tab stayed on screen.
- ⇒ `ovPaint` drops `_sh` when `#feed` no longer starts with `.ovw`.
- ⚠Any view that paints `#feed` through `setHtml` needs the same check; skip-on-same is only safe while the node still holds that view.

## Overview card lost its path and model strip under a now line (`63-overview.css` `.ovw .plnow` · `.ovsh`)
- Cause: the now-line rule was copied from the Pipelines list, where `flex:0 0 100%` wraps it in a row; in the fixed-height column `.ovsh` the 100% basis took the card height and the overflow-hidden `.ovpath`/`.ovs2` shrank to 0.
- ⇒ Every line in the card is `flex:none`; only the now line inside the wrapping `.plnagr` row keeps `flex:0 0 100%` (`tests/test_overview_js.py` `test_r3_fixed_card_lines_never_shrink`).
- ⚠Do not copy a row-wrap flex rule into a column flexbox; a `flex-basis` there sets height, not width.

## Overview card height set on `.ovw` reset on every changed poll (`49-overview.js` ovFit · `08` morphHtml)
- Cause: `morphKids` removes every attribute the new HTML lacks, so an inline `style` (`--ovch`) on `.ovw` vanished on the next changed poll and the cards jumped back to 152px.
- ⇒ `ovFit` writes `--ovfit` on `#feed` (never morphed itself); CSS reads `.ovw{--ovch:var(--ovfit,152px)}`. Refit only on resize and card-count change (`test_codechg_r8_not_recomputed_on_tick`).
- ⚠State a morphed subtree must keep goes on the container, in the HTML, or in a body-level node (the R7 stage popover `#ovtkp`); `scrollTop` survives only because the `.ovc` node is reused.

## Overview card cut its chip line when every head line was present (`63-overview.css` `.ovsl` · `.ovc` · `.ovsa`)
- Cause: a fixed 170px row, while run + now + verdict + chips + subagents need more (★demo acme-web 235-255px, invoice-pdf 191-211px).
- ⇒ Rows are `minmax(var(--ovch),1fr)` and `.ovsa` counts as one 24px row: every card takes the height the fullest one needs; more subagent rows still scroll inside the card.
- ⚠Not `auto` instead of `1fr`: rows then differ in height, which `screen_check.mjs` refuses. Do not raise `OV_FIT_MIN` for a new line either; it would hold the height when no card is full.

## A control inside the Overview head button (`49-overview.js` ovSessCard · `98-a11y`)
- Cause: «Changes» and the focusable stage track cannot sit in the `.ovsh` button (no nested controls), but the head must still open the work log on a click anywhere.
- ⇒ `.ovhd` wraps the button and the lines and carries the same `data-ovcwd`; it has `tabindex=-1`, because `cursor:pointer` alone makes 98-a11y mark it `role=button` around the real button. `ovClick` finds `[data-ovdiff]` first and 49b stops it before the work popup.
- ⚠The «N files» chip fetch is the 3000-row `/api/filehist`: Overview calls `fhLoad` at most once per 120 s whatever the result (40e refetches on every call after a failure).

## Overview working ring must be a border-box background, not a `::before` (`63-overview.css` `.ovc-act` · `ovspin`)
- Cause: `.ovc` scrolls inside (`overflow-y:auto`), so an absolutely placed ring layer scrolls away with the content.
- ⇒ `border:1.5px solid transparent` + a `conic-gradient(from var(--ovsa), …)` on `border-box` under a plain `--nx-panel` `padding-box` layer (no inside tint); `--ovsa` is an `@property <angle>` that animates 0 → 360deg, so one bright arc runs round the border like a spinner. Without `@property` the arc stands still. Reduced motion = a still `--stat-work-edge` border; needs-you + working = red border, no ring.
- ⚠Never a one-side border or inset shadow for state: `scripts/screen_check.mjs` R5 scan and `tests/test_detemplate_ov_css.py` fail on it.

## The Korean word for «Overview» is two labels (`06-i18n-zzzl-ovtab.js` 'Overview' · arch-brief strings)
- Cause: the tab key `'Overview'` and the arch-brief strings («Draw overview»/«Verify overview» in `06-i18n-w.js`, `06-i18n-zzn-brief.js`, 84jc) used the same Korean word, so a global rename would retitle the arch-map pipeline too.
- ⇒ Rename only the `'Overview'` key (tab button, its tooltip, «Start view»); `tests/test_overview_tab_js.py` `test_r5_ko_tab_label_dashboard_arch_overview_kept` pins the kept arch strings.
- ⚠Never search-and-replace a Korean word across `06-i18n-*`; change the English key that owns the label.

## Overview «Repos» chips read `crepos`, never `repos`/`wrepos` (write_repos `card_repos` · 49 `ovRepoGroups`)
- Cause: `repos` takes every path a Bash command mentions (a grep, cat or `git log` adds a repo) and `wrepos` maps a script with no literal path to the cwd (`_Implicit`), so the card listed repos the session never worked in (★5 of 5 dim chips on a live card were Bash-only mentions).
- ⇒ Row `crepos` = [[root, "w"|"t"]]: "t" = a Read/Edit/Write/MultiEdit/NotebookEdit (pi edit/write) path, "w" = an explicit, non-ignored write; roots are `repos` strings, so a chip's «Changes» stays in the allow-list (`tests/test_card_repos.py`).
- ⚠The card lists "w" only (`ovRepoGroups` filters): a repo the session merely read is review, not work, and read as noise; "t" stays in `crepos` for other readers.
- ⚠Do not narrow `repos`/`wrepos` instead — they feed the diff allow-list, the drawer and the Timeline. ⚠No `crepos` (scan not finished) shows no line and no badge, never a fallback to `repos`.
- ⚠A root whose directory is gone (a subagent worktree removed after its run) is left out of `crepos` (`_isdir`, 60 s memo, re-asked per bucket): `repoMain` cannot read its `.git`, so it showed as a separate ✎ chip whose «Changes» opened a missing folder.
- ⚠Chip names use `ovRepoName`, a port of `ident._proj_name` (card title rule: `proj2/admin`, not `admin`); `OV_GENERIC_DIRS` must stay equal to `ident.GENERIC_DIRS` (parity test). Do not switch back to `ovProjName` (basename only).

## A repo written only through git is a "w" chip (write_shell `_git` → `_GitW`)
- Cause: a git write verb (`git -C ../b commit`, `cd ../b && git merge`) returned `_Implicit`, so `session_ewrepos` dropped it and a card never listed a second repo the session only committed to (★live session: 3 of 3 targets in its second repo were `_Implicit`).
- ⇒ `_git` returns `_GitW`: explicit (in `crepos` as "w") and linked without `check-ignore`, since a commit writes the repo even from an ignored cwd; `write_targets` dedupe lets a later write replace an equal `_Implicit` (`tests/test_card_repos.py` `test_git_c_commit_in_other_repo_is_written`).
- ⚠Keep `_Implicit` for the literal-less script and `xargs` cwd fallbacks: they may write git-ignored data and must not make a "w" chip.

## A repo written through a shell variable had no chip (write_shell `_Vars` · `_expand`)
- Cause: `_abs` drops a word with `$`, so `R=/repo; cd $R; mv $T hooks/x.py` had no target and an unknown cwd; a session whose subagents edited only that way showed no «Repos» line (★2026-12-23 live: 5 files changed, `crepos` []).
- ⇒ `write_targets` keeps the variables of one command line and replaces `$X`/`${X}` when X has one plain value; a subshell restores them (`tests/test_write_repos.py` TRUE/FALSE tables).
- ⚠Unknown stays unresolved: command substitution, whitespace or glob, `||`, a conditional second value, `for`/`read`/`unset`, over `WR_VAR_MAX`. Never guess a value: a false chip is worse than a missing one.

## A shell variable named a repo the command never wrote (write_shell_vars `_Vars` · write_shell_words `_flatten`)
- Cause: only the first command after `then`/`do` counted as conditional, `X+=`/`read`/`source`/`eval` kept the old value, and quotes were gone before `$X` was replaced (★2026-12-23: `if x; then echo; R=C; fi; touch $R/f` showed C, bash wrote B).
- ⇒ Each block is a frame: what it assigns is known inside and unknown after it; a `$` in single quotes or `\$` becomes `_LIT` and only the nested shell expands it (★4,230 random scripts compared with real bash: 1 false repo, in a script where `((` is ambiguous; 111,544 recorded commands: 54 lose a target, `tests/test_write_repos.py` KEPT/UNSURE).
- ⚠`a && X=1` is certain only to the end of that list unless every command before it is in `_SURE`; dropping `_SURE` loses the `cd /repo && X=…` form (★655 recorded commands instead of 54).
- ⚠Over `WR_NEST_MAX` open blocks, `WR_VARS_MAX` names or the loop look-ahead budget every variable is unknown (`give_up`); without it nested blocks were cubic (★800 levels, 10 KB: 7.8 s).
- ⚠Limits: no chip for an exported variable inside `bash -c '…'`, for a name a function also sets, or for a value set before `source`/`eval`; still a wrong value after `((X=2))`, a `;&` case branch, and a function defined before a `source` that changes its variable.

## «Config file … is too large» named no project and came once per base name (ctxsrc `_json_file`)
- Cause: the `warn_once` key was the base name, so the second `settings.local.json` over the cap was silent.
- ⇒ The key is a hash of the real path and the text shows the last four parts (`…/repo/.claude/settings.local.json`, `~` for home).
- ⚠Never put the full path in the key or in `vars`: both go out in `/api/state`.

## Two plugins of one name looked identical in Tools › Plugins (47 `tvwPlugins`)
- Cause: the cell showed only `name`, while a plugin is `name@marketplace`.
- ⇒ A name listed twice shows its `id`; every cell's title is the `id`.
- ⚠Do not show the `id` on every row: the cell is nowrap + ellipsis and the marketplace pushes the name out.

## Overview «Repos» chips: `REPO_MAIN` keys are row strings, values are realpaths (49 `ovRepoGroups`)
- Cause: state `repoMain` maps the repo string exactly as it appears in a row's `repos` to its main checkout's realpath; a main checkout reached through a symlink never equals that realpath.
- ⇒ Look up by the raw row string, compare by `ovRepoNorm` (40bb rule); the own repo's whole group (cwd-prefix repos + `wt.main || wt.root` only when cwd is inside `wt.root`) is excluded, so a worktree session never lists its main checkout. ⚠A non-git cwd gets `wt` from `repos[0]` (gitinfo `repos_wt`): excluding by `wt` alone hid the repo it worked in.
- ⚠Never treat an unknown kind as «touched only» (chips stay `ovrp-u`), and never resort the chips by anything that changes per poll (a focused chip would retarget).

## Overview «Repos» chip branch = the HEAD file, read on every state build (git_wt `repo_heads` · 49 `ovRepoLine`)
- Cause: a branch kept on the session row, in the 60 s `_RM` memo or in `git_branch` (20 s, one fork per repo, "" when detached) stays old after a switch.
- ⇒ State `repoHead` {written `crepos` root: branch or sha7}: `.git` dir or `gitdir:` file → `HEAD`, no fork, no memo (★23 µs per repo, 2026-12-22); an unknown repo has no key and its chip shows no branch.
- ⚠Never a row field: rows come from the sessions snapshot. ⚠Keep the branch out of `g.lab`: chips sort by it.
- ⚠HEAD is untrusted: regular file only, ≤1024 bytes, printable branch name or hex id, nothing else leaves the server.
- ⚠A reftable repo holds only the placeholder `refs/heads/.invalid` there, so it shows no branch.

## Ended sessions read as rows whose files are missing (49d `ovcpTreeHtml`)
- Cause: a session row was only its To-do label with the time and «Ended» at the end of the same text, so a long label cut both; ended rows followed the open session's file list with no chevron or break.
- ⇒ Live sessions are listed; ended ones sit behind «Ended sessions N» (`OVCP.ended`), a selected one always shows. Time is its own `flex:none` cell, the chevron follows `aria-expanded`.
- ⚠Never append a state or a time to a label that can be cut; the tooltip alone does not carry it.
- Test: `test_overview_changes_js.py` (`ended_behind_one_row` · `time_outside_the_cut_label` · `chevron_folds_its_files`).

## A tree row's file was lost before the «Changes» list arrived (49d `ovcpCur` · `OVCP.pick`)
- Cause: `ovcpCur` reset `OVCP.pick` whenever the picked file was not in `OVCP.d`, and `OVCP.d` is still null right after a tree «View diff» click, so the layer fell back to the auto-pick.
- ⇒ `ovcpCur` leaves `OVCP.pick` alone while `OVCP.d` is null; it only drops a pick that the arrived list does not hold (`scripts/screen_check.mjs` checks `.ovcpi.on[data-ovcpp]` = the clicked row).
- ⚠Do not "simplify" the null guard away: every first open from the tree goes through that window.

## The «Changes» layer closed in the same click that opened it (49d `OVCP_KEEP`)
- Cause: the outside-click handler sees the box click after `ovcpSelectFile` opened the layer; a target outside `OVCP_KEEP` counts as outside and closes it again.
- ⇒ `OVCP_KEEP` holds `.ovw .ovgr` (the 49e «Changes» box; in place of the removed opener `.ovw .ovcpo`).
- ⚠Any new control that opens the layer must be added to `OVCP_KEEP` in the same change.

## Overview «Changes» box file click (49e `ovgOpen`)
- Cause: the box is the Timeline rail (repo `ck` + path, `own[]` sids), the 49d layer lists a session's or project's files from the index; a rail file whose owner is outside the group, a CLI file history never records, or absent from the index opens an empty layer.
- ⇒ Owner sid in the group (main first) that `ovcpCan` and the index lists (unknown index = tried) whose `?sid=` list holds the file → `ovcpSelectFile`; else the index project whose `?root=` list holds it → `ovcpSelectRoot(root, el, {root: <list root>, rel: p})`; else the diff window (`tlgRailOpen`), only once the index is known or no group session can use the layer. ★Demo: `validation/rules.ts` is dirty in the rail but not in the session's list; picking it anyway showed `Form.tsx` (the auto pick).
- ⚠Never fall back to the diff window on an unloaded index, never use a sid from another group, never build a selector from the path (focus return matches `data-ck` + `data-p`).
- ⚠A failed index reply (`{ok:false}`) counts as known: it lists no project, so treating it as «not loaded» left the click doing nothing. A list reply that lands after the layer was opened, closed or re-pointed (open flag + `ovcpKey()` changed, e.g. a card chip) is dropped, never applied.

## Overview side column sized to the whole window after a scrolled resize (49 `ovFit` · `ovTop0`)
- Cause: `--ovsdt` / `--ovfit` read the viewport `getBoundingClientRect().top`; a refit (resize, card count change) while the feed was scrolled clamped it to 0, so the column became 100vh − 24px and the tree bottom sat under the fold at scroll top.
- ⇒ `ovTop0` adds every ancestor's `scrollTop` back, so a refit measures the top the column has at scroll start.
- ⚠Never measure a layout top for a CSS size from the raw viewport rect.

## File/folder icons: brand paths verbatim, `.ftic` only, contrast per theme (`07-file-icons.js` · `07b-file-brands.js`)
- Cause: brand marks carry their owners' licenses; simple-icons 16.32.0 lists `openjdk` BSD-3-Clause, `rust` CC-BY-SA-4.0 and `git` CC-BY-3.0, so those three are drawn glyphs instead.
- ⇒ `FI_BRAND` paths are copied unchanged from the package (CC0-1.0 or MIT only); the slug set must equal the NOTICES «File-type icons» list (`tests/test_file_icons_js.py`). Hues live in `07-file-icons.css`, one lightness/chroma pair per theme.
- ⚠Never hand-edit or retype a path. Never style the `.fic` class (removed) — icons are `.ftic`/`.ftdir`. ★Every hue measured ≥4.8:1 dark and ≥3.7:1 light against all row backgrounds incl. `.on`; re-measure both themes after any colour change.
- ⚠`FI_BRAND` is declared in 07b, after 07: read it inside a function only; a top-level read in 07 throws (TDZ).

## Sessions drawer row: toggle vs. controls (40b `sessXRow` · `sessClick`)
- Cause: the row is a summary that expands in place, but it also holds «Work log» and the terminal ›_, and the expanded card holds the to-do, pipeline, subagent and ↻ controls; a row-level role=button would nest them.
- ⇒ The toggle is its own `<button class=sxrb aria-expanded>` with the controls as siblings; `sessClick` toggles only inside `.sxr` and skips `[data-term]` and any other button; the expanded keys live in UIS `chouette.sesx`, so a poll morph keeps focus and state.
- ⚠Do not give `.sxr` or the card lines `cursor:pointer`: 98-a11y would mark them role=button around real buttons (92 sets `.sxw > :is(.sx,.sx2,.sq)` back to `cursor:auto`).
- ⚠The working ring is a still `box-shadow` inset, never an animated border: the drawer lists every live session at once.

## Overview tab badge with only a spoken part (49b `ovBadgeHtml` · 49f `ovFdSay`)
- Cause: findings add to the Pipelines tab's aria-label even when no run badge exists; a badge object with no `txt`/`dot` drew an empty 16px capsule.
- ⇒ `ovBadgeHtml` draws nothing unless the badge has `txt` or `dot`; the `say` part still reaches the tab's aria-label.
- ⚠Findings render after `ovPipeBody`, never before: ★2026-12-22, 5 open findings (two lines each) left one run row visible at 1920x1080 because the panel is capped at 50% height.
- ⚠A failed first load shows «Could not load» under the repo name (`FD.fail`), never an empty block: absent reads as «no findings». A cached reply stays, and the retry comes after `FD_TTL`.
- ⚠Findings keys are per repo: `FD.open` is `proj + '\n' + k` (the server key hashes pipeline/stage/id, not the repo).

## Harness report: an unknown count must not draw as 0 or as a claim (47b `hnUnchecked` · `hnWin` · `hnDirty`, 47e `late`, harness_flow `guards`)
- Cause: «Held 0» with nothing checked, «no commit» for a commit just past the run window, one «since» over three sources, and guard counts from plmark alone (★2026-12-22, 7 days: 39 runs / 6 denies against 97 / 14 in the run ledger) each stated more than the source held.
- ⇒ `checked` 0 with catches → «–»; card `late` → «commit not attributed» and no «no guarding test»; `hnWin` names the window per source; `guards` = ledger rows + plmark runs the ledger lacks; `dirty` null → «changes not checked».
- ⚠Match ledger and plmark runs on `t0` alone: `pl_outcome.ledger()` may list a renamed pipeline under its new name, so (name, t0) would count it twice.
- ⚠A missing server key (`over` · `qwhy` · `tdef` · `bg` · `def` · `chars` · `checked` · `since`) keeps the earlier text; only a present null or 0 is «unknown».
- ⚠`gate`/`skipgate` deny codes are hidden at 0: they fire only when a pipeline sets `requireGates`.

## History: tokens and cost left the row when the cell named an unpriced amount (60-sessions.css `.hsrp`)
- Cause: button and token cell wrap together by a fixed 108px margin and pull-back, and «+N tokens without a price» is wider than that, so a wrapped cell started left of the row.
- ⇒ Only such a cell shares one `inline-flex` box (`.hsrp`) with its button (85 `paintHist`); every other row keeps the fixed margin.
- ⚠Text added to the `<em>` token cell needs the box too: the pull-back only holds up to about 100px (★24 unpriced rows: 13 cut at 1100 en and 900 ko before, 0 after).

## Warnings strip `#hlb`: a click acts on one warning, after the double-click interval (25 `hlDrop`)
- Cause: `click` fires before the second press of a double-click, so acting at once dismissed every warning while the person was selecting a word of the command; the unseen ones («+N more») were muted for `WARN_MUTE_S` too.
- ⇒ `detail` 1 waits `HL_DBL_MS` and the next press cancels it; a press that moved over 4px is a drag, even when nothing got selected; the timer holds the warning shown at the click and matches it by key, because each poll replaces `HLTH`.
- ⚠Do not POST a key that is no longer in `HLTH.warns`: the server would mute the next occurrence of a warning that had already cleared.

## «Stage cost» notes ran over the next column (44-pipeline-eval.css `.pleeff .pleci`)
- Cause: the table has a fixed layout and `nowrap` number cells, so «n of m runs known» beside the number spilled into the next column (seen at 1440).
- ⇒ The note is a block under its number and wraps. ⚠Do not let the whole cell wrap: «1h 9m» breaks in two.

## «BBS colors» (`mbInk` → `html[data-ink]`, `97a-look-ink.css` · `00b-ink.js` · 90 `lookRules`)
- Cause: variables alone do not move the page: the sheets hold ~3,200 colour literals, so `inkSheet` rewrites the rules that hold one (★2026-12-31: 2,187 of 9,818 in blue, 2,551 in grey, 35 ms) and undoes it from the saved rule text.
- ⚠Order (`lookRules`): square corners on, then the set on; set off, then square off. Reversed, the undo writes square corners into «Default».
- ⚠`data-ink` is always written (`none` too): name `blue` and `grey`, never a bare `[data-ink]`.
- ⚠97 sets the variables of `.hrow` in a list with ids, so the grey title line needs an id in its selector (`header:not(#tbar) .hrow`). A role inside it is not the page's.
- ⚠A colour drawn by JS goes through `thc()` or `inkOf()`, else it keeps the old tone; `color-mix()` of variables and colour names are not seen by the pass, so they need a rule in 97a. So do colours in `@keyframes` (rewritten neither here nor by the light twins of 00-core; `test_ink_keyframe_colours_are_known` lists them) and a low-alpha wash over the page (it comes out opaque: `body.svon`). A dark see-through veil behind a dialog stays as it is.
- ⇒ A pulse of a text colour (`svpulseb`): leave 0%/100% out so the colour of the element holds, and take the peak from a variable that `[data-theme=light]` sets (★2027-01-01, white tone: 1.04:1 before, 4.87:1 or more after).
- ⚠An inverted box (picked, hovered) is `background:var(--lk-inv,var(--nx-t1))`, never plain `--nx-t1`: the grey set gives `--lk-inv` the blue of the title line, and a box without it stays black there. Do not define it for the page in general: it would take the page's t1 into the title line.
- ⚠`mbTone`/`mbToneDk` are never written by a set; `data-tone` is `black` under one, so do not read the stored tone from the page.
- ⇒ `look_check.mjs` reports `ground outside the set` and drawn text on its shape; a ground that stays on purpose goes in its `GROUND` list with a reason.

## «Screen style» Dial-up BBS (`97*-look-bbs*.css` · 90 `lookSquare` · `lookFit`)
- Cause: a dot font is sharp at 16px only, and `fsSize` (00-core) rewrites every plain px or `var()` font size with `* var(--fs)`. ⇒ Write `calc(16px)`, which it leaves alone.
- Corners are squared by setting each px/`var()` radius rule to 0 in the CSSOM, so `50%` dots stay round and «Default» gets every value back. ⚠`<style>` textContent does not carry CSSOM edits: a window written from it (81 `strPopWrite`, 84l) is squared again by `strWinTheme`.
- ⚠Head labels sit on the box border: `overflow` other than visible on `.ovc`, `.ovtabs` or `.ovgr > .tlgrp` cuts them.
- ⚠Keep the 12px `.ovside` gap: the drag grips and 49g `OVSP_REST` count on it.
- ⚠Text that sat on `--nx-panel` is on `--nx-bg` here: ★the inline green burn chip (`.sbn`) fell to 4.49:1 in the white tone. ⇒ `97` gives `--stat-ok` to the chips `.sbn`, `.wkrb` and `.wkrh > i` whose inline style holds `1a7f6a`. ⚠Change that green in `burnBand` (20-session-state) or `BAND` (45-tokens) and the rule no longer matches.
- ⚠A hover ground on a toggle list skips the selected one (`:not(.on,[aria-pressed=true]):hover`): with its inverted text it was 1.06-1.17:1.
- The font rule covers all text except drawings: one KEEP list (`svg`, `canvas`, `.plcv`, `.tlb`, …) in `97-look-bbs.css`; `look_check.mjs` reads it from the restore rule and `tests/test_look_css.py` pins it. ⚠A new drawing that is zoomed or sizes boxes from its text goes in every copy in the sheet and in the test. A drawing sits in a dotted parent, so the zero-weight `:where()` rule gives it the page font back; without it the treemap turns dotted.
- ⚠Never put the dot font on `body`: `82-structure-canvas.js` `strFontOf` reads its size to scale the treemap text.
- Lines and grounds change by role: on `body`, `--nx-rule`/`--nx-panel`/`--nx-ok`/`--nx-err` point at `--nx-field`/`--nx-bg`/`--stat-ok`/`--stat-fail` (★ok 4.40:1 in white and err 4.01:1 in grey on `--nx-hover` otherwise). Overview, `.hrow`, rail and status bar take the tone's own values back from `--lk-*`; `#ovcp` inside `.ovw` does not. A variable built on `html` (`--seg-bd`, `--pop-bd`) is already resolved there, so it is set again on `body`.
- ⚠The 22px line-height rule names `#rail` and `#sbar` in its `:not()`, which also puts it over id rules: an exception needs an id in its selector.
- ⚠A shared button is stripped of its fill, so white text needs the fill back: `.archok` everywhere, `.plsv` only inside `.plact`/`.pltop`/`.plnames`/`.pltpl`, where 43-pipeline sets `#fff`.
- ⚠Keep `grid-auto-rows:1fr` on `.ovsl`: `auto` gives card rows different heights.
- ⚠The `97*` sheets load last and win every specificity tie. Taking a fill away also has to answer for what an older rule drew for that fill: ★«Confirm — send» was white on `--nx-bg` (1.09:1), and inset focus rings on inverted boxes fell to 1.05-2.52:1. ⇒ `look_check.mjs` part a opens the request form and focuses these controls.
- ⚠A window with its own copy of the sheet follows a switch only through `popTheme` (90): `strWins` and `ARCH_CW.w`. Add a new one there.
- ⚠A style switch leaves the status bar's HTML the same, so `buildSbar` skips `sbFit`. ⇒ `lookFit` clears `.sbh` and calls `sbFit` itself; clearing `_sh` instead would replace every node of the bar. It also refits the drawer and the Timeline and sends one `resize`, which the canvas, MCP graph, Branches and Structure already refit on.
- Overview cards carry group names and marked parts (`.ovdl`, `.ovdn`, `.nln`/`.nlg`/`.nle`) that only this style shows. ⚠A new `<span>` inside a `.tlnm` row takes the 10.5px grey of `.tlnm span` in the default style too: give it `inherit` (43c) and compare the default look per text node, not per line.
- ⚠Do not dim a subagent row with opacity (`.plnagr.quiet` at .55 was 2.3-2.7:1): its text takes `--nx-t3`, only the logo fades.

## Insights «Frequent failures» grew past its column (`40-tokens.css` `.rtsg` · `86-retro.js` `rtSigs`)
- Cause: an auto-layout table grows with a nowrap cell; `max-width:520px` on the cell left it wider than a narrow column (★754 px in 724 px at 1440).
- ⇒ The table is `min(100%,820px)` and the cell shrinks (`max-width:0`); only `.rtsn` gets the ellipsis.
- ⚠Keep the chip outside `.rtsn`, or the ellipsis cuts it. ⚠Not 100% wide: at 1920 Type sat 1487 px from the name.
