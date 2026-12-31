# Structure

**English** · [Korean](STRUCTURE.ko.md)

![Architecture diagram](images/structure-arch-en.png)

The Structure tab shows a project in two modes: «Architecture» (the default) and «Size». How to use the screen: [GUIDE](GUIDE.md#read-the-code-structure).
Chouette uses metadata only (names, paths, lines, counts) and never edits or writes into the project. Code opens only when you click.

## How the diagram is made

```mermaid
flowchart LR
  R[Target repo] -- read only --> P
  subgraph A["arch-map (session)"]
    direction LR
    P[Plan] --> M[Draw modules] --> F[Draw flows] --> V{Verify gate}
  end
  V -. below 70% or schema error · once .-> M
  V -- verified diagram --> S[(Diagram store)]
  S -- read only --> U[Chouette screen]
```

- An agent in your session draws the diagram; Chouette only reads the verified result and shows it.
- The request button in the tab («Generate diagram» · «Update diagram» · «Redraw») sends the request to a session you pick as a DM, after a preview.
- A diagram older than HEAD is shown as outdated.

## What a diagram contains

```mermaid
flowchart LR
  E([Entry HTTP·CLI·hook]) -- serve --> API[API] -- call --> SV[Service]
  SV -- read --> D[(Data)]
  SV -- write --> D
  SV -. event .-> Q[(Queue)]
  linkStyle 2 stroke:#8b5cf6
  linkStyle 3 stroke:#f59e0b
```

- Modules sit in layers (entry → UI → API → service → domain → shared → infra → data), grouped inside each layer.
- Edges: `import`, `call`, `config`, `di`, plus `read`/`write`/`serve`/`event`. Lines: call solid, read violet, write amber, event dashed. Every edge cites `file:line:symbol`.
- Flows: one per entry point (HTTP route, CLI command, job, event, hook, MCP tool), up to 40, 40 steps each. A flow starts at its entry's handler and adds the module's other handlers; when entries share a module, those go into the first flow only, and past 40 steps the shallowest are kept.
- Data path: a store's detail lists the entry points whose flow writes it («Written by») or reads it («Read by»). A flow counts when a module named in one of its verified steps has a verified `write`/`read` edge to the store; a route through an estimated step or edge is marked «estimate». Click a row to open that flow. A store no flow reaches says «No entry point reaches this store»; maps without flows have no such section.

## How it is checked

- Each cited file is re-read at the diagram's commit. The symbol must sit within ±2 lines and belong to the edge's source module; unproven edges are dropped.
- At least 70% of edges must pass the gate. `config`, `di` and `event` edges are always shown as estimated.
- ⚠An unproven flow step is marked but never changes the gate. Two quality checks can still fail it: `label-target` (edge labels that only repeat the target's name) and `entry-dup` (flows that share one entry).

## Security checks

The `security-checks` pipeline shows gitleaks, npm audit, osv-scanner, grype, semgrep, bandit and trivy findings in the issues window («Top issues N»). syft writes a CycloneDX SBOM (`arch/<key>/<HEAD>/sbom.cdx.json`, the scanner line shows «ran · N components») and grype checks it for CVEs; grype rows show «package version». The top of the window sums the run: CVE · SAST · Secret · Config counts, severity totals, the grype vulnerability DB build time, and one «upgrade X to Y resolves N» line per vulnerable package (machine-generated from the fix versions). trivy checks Dockerfiles by default; base images only with `--images` («Include images»). A check requested from the viewer skips test code (`--no-tests`; «Include test code» turns that off); the script itself includes it. When skipped, the results show «Test code excluded · N files». ⚠Secret values are never stored.

Its second stage, «Threat model review», has a model review the code against the repo's threat model (`.oss-scanner/threat_model.md` or `threat_model.md`) and logs findings to `security-log.jsonl`. These findings are model-generated and unverified. Without a threat model the stage prints one line pointing to `templates/oss-scanner/` and reviews with a default lens (authz bypass, injection, secrets, SSRF, unsafe files).

## Size

- A line-count treemap of functions per area. «Code» switches main / all / tests, «Color» the colouring.
- A click opens the code, its diff and its test pair.
- Test pairs: Python, Java, Kotlin, JS/TS, Go, C/C++ and C#. Other languages, a new plug-in included, have no pairing rules of their own.
- Languages: Java, Kotlin, Python, JS/TS, Go, JSP built in; C/C++, C#, PHP, Ruby, Rust, Svelte as plug-ins ([add a language](EXTENDING.md#language-plug-in)).

<details>
<summary>Internals — store, map.json v2, API, files</summary>

### Screen

The overview stacks one horizontal band per layer, with a box per group inside each band and one box per kind of external
(db, auth, api, jar). The line legend sits under the toolbar. Drag the empty background to move around; a click on a module
still selects it. The minimap in the bottom-right corner shows the whole map and the visible part; click or drag it to jump; «Hide minimap» folds it to a chip.

### Pipeline

`.claude/pipelines/arch-map.json`: Plan → Draw modules → Draw flows → Verify (`scripts/arch_verify.py --last`; on failure, back to Draw modules once) → Draw overview → Verify overview (`scripts/arch_brief.py --last`; on failure, back to Draw overview once). A failed overview never invalidates the verified map.
The plan names an architecture style (layered, hexagonal, …). Edges that break it are listed, not hidden.

### Overview (arch-brief)

`.claude/pipelines/arch-brief.json`: Prepare → Draw overview → Verify. arch-map already ends with these steps; arch-brief redraws only the overview. Runs on a finished arch-map result of the same commit; without one, Prepare stops and says to run arch-map first.
The agent writes `brief.json` v2, a figure of how the system is built: its name and one line on what it is; users and 1-2 screens on top; the system box with 3-7 components (each with a note and a one-line role; domain packages share one component) and 2-4 design principles, each citing a `file:line`; and 1-4 external systems (every store, the main DB included), each listing 1-3 uses. Every arrow says what crosses and cites verified map edges; a legend table gives each box's role. There is no request sequence or route table. `scripts/arch_brief.py --last` fails on a cap overrun, a store module outside the externals, an unlabelled arrow or one without a verified edge joining its boxes, a principle whose `file:line` is missing at the commit, or a v1 overview; on pass it writes `brief.html` (one self-contained file) next to `map.json`. Viewer: «Export HTML › Simple» opens it (the HEAD commit's, else the shown older map's, marked with how far HEAD moved); without one it is greyed out. «Export HTML › Detailed» downloads the module map.

**Ask the session to draw.** With the map at HEAD, «Export HTML › Ask the session to draw» previews a mailbox request to a live session working in that repository (none: the menu says so instead). It sends only after «Confirm — send». The request names the repository and commit, the store folder (write only `brief.json` there; `map.json` and `verify.json` are reference only), the `brief.json` format and the gate `scripts/arch_brief.py --check --repo <repo> --commit <commit> --by <session id>`; the session decides what is core from its own analysis and reruns the gate until it passes. The row under the header goes from Sent to Done when the new overview passes, and «Simple» then opens it, signed «drawn by <session id>». `brief.json` may carry an optional `layout` (box x, y, width and height, arrow bend points, label positions; numbers only): the overview is then drawn at those coordinates, and the gate refuses overlapping boxes, arrow ends off a box border, labels over boxes or lines, and anything outside the figure. Without `layout` the automatic layout is used.

### Check rules

`scripts/arch_verify.py` reads files with `git show <commit>:<file>`, never the working tree. Symbol within ±2 lines (`ARCH_K`), gate 70% (`ARCH_GATE_MIN`); `chouette/arch_quality.py` can fail it too.
Flows (`chouette/arch_flow.py`) check every step the same way, but an unproven step never changes the edge rate, the gate's exit code or `map.md`.

### Store

`<data dir>/arch/<repo hash>/<commit>/` (`plan.json`, `map.json`, `verify.json`, `flows.json`, `flows.verify.json`, `map.md`, `brief.json`, `brief.html`).

### Security checks

`scripts/arch_checks.py --repo <repo> --category security [--offline] [--dev] [--images] [--no-tests]` writes `checks-security.json`: rule, `file:line`, package only (dependency findings add optional `cve`: up to 3 CVE aliases, shown next to the GHSA rule; the finding key stays the rule).
Each run also writes one Markdown report, `arch/<key>/security-report-YYYYMMDD-HHMM.md` (newest 10 kept): tool status, findings, triage, delta since the previous scan, and the `scripts/deps_audit.py` lines when the repo is this Chouette checkout (`--dev` adds the dev tooling).
For a Maven repo with a `pom.xml`, syft looks up versions managed by parent POMs / BOMs on Maven Central (through the same reachability probe); no build tool (Maven, Gradle) is ever run. Offline, syft still runs and the row says «Maven versions not resolved (offline)»; a Gradle build without `gradle.lockfile` shows «transitive dependencies not resolved».
⚠Secret values and matched text are never stored; advisory lookups (and semgrep registry packs when there is no local config) run online by default; offline or `--offline` = skipped, never «0 issues».

### map.json v2

`v: 2` adds layers and data flow; `v: 1` diagrams keep the old rules (the new keys are refused there).
A diagram without layers draws the older call-depth layout and says «No layers — redraw the diagram».

- `groups`: 1–40 `{id, name, layer?}`. Every module needs a `layer` (`entry`, `ui`, `api`, `service`, `domain`, `data`,
  `infra`, `shared`) and a `group` from that list; optional `summary` (one line, ≤120) and `owns` (store ids, ≤20).
- Module kinds add `entry` (ext `http|hook|mcp|cli|file|job`, layer `entry`) and `store` (ext `store|file|queue|db`,
  layer `data`). Neither owns repo files.
- Edge kinds add `read`/`write` (to a store; evidence in the `from` module), `serve` (from an entry; evidence in the `to`
  module) and `event` (always estimated). These skip the «defined in target» check.
- A `role` must match its layer (`web`→`api`, `view`/`viewmodel`→`ui`, `service`/`app`→`service`,
  `domain`/`model`/`port`→`domain`, `data`→`data`, `adapter`→`infra`, `shared`→`shared`).

### API

`GET /api/arch?path=<repo>` returns the newest verified diagram of an allowed repo: `v`, `groups`, modules, passed edges,
`style`, `dev`, `flows`, `stale`.

### Files

`chouette/arch_map.py` (`/api/arch`) · `arch_track.py` (runs in progress) · `arch_verify.py` (edge check, store) · `arch_sym.py` (symbol definitions) · `arch_flow.py` (flows) · `arch_schema.py` (map.json format) ·
`structure.py`, `structure_scan.py`, `structure_lang*.py`, `structure_plug.py` (treemap) · `structure_tree.py`
(source window) · `structure_blame.py` + `web/js/81l-structure-blame.js` (hover blame in the source window, read-only) · `arch_checks.py` (security check results) · `web/js/80`–`84k-structure*.js`, `web/js/84l`–`84l6-structure-arch-*.js` (security checks, run requests), `84m`/`84m2` («Export HTML») ·
`scripts/arch_checks.py` (security check runner).

</details>
