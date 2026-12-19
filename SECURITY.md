# Security

**English** · [Korean](SECURITY.ko.md)

Chouette is a local monitor plus a control relay. Everything it does, and how to turn each part off.

## Model

- **Local only.** The server binds `127.0.0.1` (hard-coded). Nothing listens on other interfaces, and no CORS header is sent.
- **Host check on every request.** Only `127.0.0.1:<port>` and `localhost:<port>` are accepted — a DNS-rebinding guard.
- **Origin check on POST.** A browser POST from another origin gets 403. Requests without `Origin` (OTel export, curl, local hooks) pass, because browsers always attach `Origin` to cross-origin POSTs.
- **Cross-site GET refused too.** `/api/*` GETs with `Sec-Fetch-Site: cross-site` get 403 (a cross-site page could otherwise trigger side-effecting/expensive calls via `<img>`); same-site and header-less requests (curl, hooks, MCP) pass.
- **No auth beyond loopback.** Any local process, or another OS user on the same machine, can call the API. Browsers are kept out by the Host, Origin and `Sec-Fetch-Site` checks, and the page refuses to be framed (`frame-ancestors 'none'`, `X-Frame-Options: DENY`).
- **Work-log endpoints are same-user only on macOS.** `/api/session/work`, `/api/agent/work` and `/api/ext/work` return transcript tails, so they return 403 unless the client end of the loopback connection belongs to a process of the viewer's own OS user (checked with `/usr/sbin/lsof`; a missing or slow `lsof` also means 403).
  ⚠ On other OSes those endpoints are still readable by any local process, including another user's `curl`. On every OS the rest of `/api` stays unauthenticated, and the `/work` HTML shell is served to anyone local.
- **No process-spawning endpoints**, except the opt-in branch operations below. No request from the page runs a shell or a session.
- **Mailbox DMs only to registered ids** (`identity.json`), never to a guessed name.
- The only outbound request is the optional quota lookup to `api.anthropic.com`, using the Claude Code OAuth token (macOS keychain; Windows and Linux: `<config dir>/.credentials.json`).
- **Dev scripts, not the viewer:** `scripts/arch_checks.py --category security` and `scripts/deps_audit.py` query free advisory sources (OSV.dev, npm, semgrep registry, endoflife.date) when you run them — package names and versions only; `--offline` skips them, and an unreachable network is reported as skipped, never as clean.
- **Paid quota probe — off by default.** With `quota_probe: true` (or `CHOUETTE_QUOTA_PROBE=1`), while the lookup returns 429 the viewer sends one Haiku request to `api.anthropic.com/v1/messages` every 120 s with the same token (`max_tokens 1`, about $0.00002 each, billed to that account) and reads only the rate-limit headers; the body is discarded.
- ⚠ **Terms of use.** The quota lookup and the paid probe reuse the Claude Code sign-in token outside Claude Code. Anthropic's terms may restrict use of subscription credentials by third-party tools. The lookup only reads usage; the probe sends inference requests with that token — leave it off unless you accept that risk. Both can be turned off (`quota_lookup: false`, `quota_probe: false`).

## What it never does

- **No telemetry.** Nothing about you or your sessions leaves the machine (the one exception is the quota lookup above).
- **Conversation content never reaches the page or the MCP tools.** Only metadata: path, session id, model, the agent's one-line task label. The single exception is the work log, which opens only on click. The leak scan and the tests enforce this.
- **No git writes outside the opt-in branch operations.** Every git call goes through `git_argv` (writes: `git_write_argv`), with `core.fsmonitor=false` and `core.hooksPath=/dev/null`. The `gitops` feature is off by default on public installs. When on, it runs only a fixed argv allow-list (`chouette/git_ops.py`), never through a shell, after a command preview and your confirm, and only from the viewer's own Origin. Each run is logged to `~/.mailbox-mcp/gitops.jsonl`. Switch, merge, rebase, pull and stash run only when no live session works in that folder; otherwise the request goes to the session through the mailbox. A push confirm names the remote and the branch. Force push, `reset --hard`, `clean`, `branch -D` and rewriting pushed history are never offered and are refused by the server.
- **No direct CLI control.** No pty, no stdin injection, no send-keys, no spawn or kill of sessions. Instructions go through the mailbox, and only after you preview and confirm them.

## What it does that a security review may ask about

| # | Behaviour | Where | Why | Turn off |
|---|---|---|---|---|
| 1 | Reads the Claude Code OAuth token from the macOS keychain (`security find-generic-password`) and sends it as a Bearer header to `api.anthropic.com/api/oauth/usage`. The token is never logged, stored or shown. Each extra signed-in config root (several accounts) is looked up the same way: its own keychain service (`Claude Code-credentials-<sha256 of the dir>[:8]`, checked by exit code before `-w` reads it), else `<root>/.credentials.json`. On Windows and Linux the primary's token comes from `<config dir>/.credentials.json` (`~/.claude/` or `CLAUDE_CONFIG_DIR`; regular file up to 64 KB only, symlinks refused, never written), used only for `api.anthropic.com`. | `chouette/quota.py`, `chouette/quota_fetch.py`, `chouette/quota_roots.py` | 5h/7d quota cards, «Other accounts» lines and the saver pace | `"quota_lookup": false` or `CHOUETTE_QUOTA_LOOKUP=0` (quota cards go blank) |
| 2 | Paid probe: while the usage API returns 429, one Haiku call (`max_tokens 1`) every 120 s reads the credit ratio from response headers. | `chouette/quota.py` | credit line | Off by default (`quota_probe`) |
| 3 | Runs a fixed AppleScript (tty passed as an argument) to bring an iTerm2 or Terminal tab to the front. It never types into it. | `chouette/term.py` | go-to-terminal button | Settings > Terminal > `off` |
| 4 | Holds `caffeinate` while sessions are working, so the Mac does not idle-sleep. | `chouette/awake.py` | a sleeping Mac stops the sessions | `"keep_awake": false` |
| 5 | Writes Claude Code config: project `.claude/pipelines/*.json` (stage agent/model only) and two keys of `~/.claude/settings.json` (`autoCompactEnabled`, `autoCompactWindow`). Each write shows a diff preview and needs confirmation. The old file is backed up first, and the viewer Origin is required. Paths outside the allow-list are refused. Skills, agents, commands, MCP servers and hooks are shown read-only (MCP `env` values masked); nothing writes them. | `chouette/pipeline.py`, `chouette/cc_settings.py` | edit pipelines and auto-compact from the viewer | do not use those editors; nothing is written otherwise |
| 6 | Reads transcripts under `~/.claude/projects/`, locally, to derive metadata. | `chouette/sessions.py` and others | the monitor itself | this is the product |
| 7 | Read-only system commands: `ps`, `lsof`, `sysctl`, `pmset`, `git`, `ccusage` (optional). | `chouette/live*.py`, `chouette/gitinfo.py`, `chouette/burn_usage.py` | live-session detection, sleep gaps, git views, daily totals | — |
| 8 | Git branch operations (fetch, create/delete a merged branch, tag, switch, merge, rebase, pull, stash, push, abort) from the Branches panel: fixed argv allow-list, no shell, preview + confirm, viewer Origin, log in `gitops.jsonl`. Refused: force push, `reset --hard`, `clean`, `branch -D`, rewriting pushed history. | `chouette/git_ops.py`, `chouette/git_write.py` | manage branches without leaving the viewer | Off by default on public installs (feature `gitops`) |

Settings go in `config.local.json` ([docs/CONFIG.md](docs/CONFIG.md)); restart the viewer afterwards.

## Security tools

`scripts/arch_checks.py --category security` uses these scanners when they are installed. Settings > Diagnostics > «Security tools» shows which ones are found on `PATH` and their version, read from the install's files; Chouette never runs or installs them. «Copy» only puts the command on the clipboard.

Each run writes one Markdown report, `arch/<key>/security-report-YYYYMMDD-HHMM.md` under `~/.mailbox-mcp` (the newest 10 are kept): each scanner's status (ok, skipped — offline, missing, failed) and counts, findings as rule id · `file:line` · severity (+ package), triage state, what is new or gone since the previous scan, and — only when the target is this Chouette checkout — the dependency and runtime audit (`scripts/deps_audit.py`; `--dev` adds Node, Chrome and browser drivers). The report never holds tool messages, secret values or AI review text.

| Tool | What it catches | Install (macOS · Windows) | Needs network? |
|---|---|---|---|
| `gitleaks` | Secrets committed to the repo (API keys, tokens, passwords) | `brew install gitleaks` · `winget install Gitleaks.Gitleaks` | no |
| `semgrep` | Risky code patterns such as injection or unsafe calls, in many languages | `brew install semgrep` · `pip install semgrep` | only for registry rules (a local `.semgrep.yml` runs offline too, and with the registry rules when online) |
| `bandit` | Common security issues in Python code | `brew install bandit` · `pip install bandit` | no |
| `osv-scanner` | Known vulnerabilities in dependencies, read from lockfiles | `brew install osv-scanner` · `winget install Google.OSVScanner` | yes |
| `npm` | Known vulnerabilities in npm packages (npm audit) | `brew install node` · `winget install OpenJS.NodeJS.LTS` | yes |
| `trivy` | Dockerfile misconfigurations; with --images, known vulnerabilities in base images | `brew install trivy` · `winget install AquaSecurity.Trivy` | only for `--images` (vulnerability DB and registry) |
| `syft` | Software bill of materials (CycloneDX SBOM) of the packages in the repo | `brew install syft` · `winget install Anchore.Syft` | only for `pom.xml` (Maven Central POMs for parent/BOM versions) |
| `grype` | Known vulnerabilities in the SBOM packages, with the version that fixes them | `brew install grype` · `winget install Anchore.Grype` | yes (vulnerability DB) |

### SBOM and dependency CVEs (syft, grype)

- syft writes a CycloneDX SBOM of the commit's tracked files to `arch/<key>/<HEAD>/sbom.cdx.json` under `~/.mailbox-mcp`; the Security view shows only its component count. grype matches that SBOM and stores file · package · version · CVE id · severity · fix version, never advisory text.
- No build tool (Maven, Gradle) is ever run: it would execute the repo's build code. For a `pom.xml`, syft looks up parent and BOM POMs on Maven Central (online only, after the same reachability probe) to fill in managed versions. Offline, syft still runs and the row says the Maven versions were not resolved. A Gradle build without `gradle.lockfile` shows «transitive dependencies not resolved».
- grype needs its vulnerability DB: offline, or when the DB cannot be loaded, it is «skipped», never «0 issues».

### Spring Boot and Spring Cloud

- When a `pom.xml` or `build.gradle(.kts)` names spring-boot or spring-cloud, semgrep also runs the rules shipped in `templates/semgrep/spring-rules.json` — offline too, with no registry. They flag actuator endpoints exposed over HTTP (`*`, env, heapdump, gateway, …), the gateway actuator endpoint, Swagger / springdoc / springfox left on, Spring Security `permitAll()` or `web.ignoring()` on actuator, Swagger or every path, and error responses that always include the stack trace or message. Each finding is `file:line` · rule id · one-line reason.
- Not covered: springdoc left on only because no key turns it off, values set through environment variables, and the Kotlin security DSL.
- A Spring build file that osv-scanner read no dependencies for gets its own «not checked» row, never a silent 0. API keys in `application*.yml` / `.properties` are found by gitleaks.

### Container images (trivy)

- By default trivy only checks Dockerfiles (`trivy config`). Base images are scanned only with `--images`, or with «Include images» ticked in the run-request preview.
- `--images` scans each Dockerfile `FROM` image and each compose `image:` — the local Docker daemon first, then the registry. Results are grouped per base image: fixable high/critical CVEs (⇒ replace the base image) and «waiting» ones with no fix yet. A CVE shared by several images is listed once with its image count.
- Private registries use your own `docker login`; trivy reads it. Chouette never asks for, reads or stores credentials, never builds images and never starts containers. A failed login or a missing image is a «failed» row with the reason, never a clean result.
- Behind a firewall, point trivy at a mirror with `TRIVY_DB_REPOSITORY` / `TRIVY_CHECKS_BUNDLE_REPOSITORY`; the runner passes your environment through.

## Reporting a problem

Please report privately through GitHub private vulnerability reporting (the repo's Security tab → "Report a vulnerability") rather than in a public issue. Include what you ran, what you saw,
and the commit you tested.
The threat model and scanner image for [Anthropic OSS Scanner](https://github.com/anthropics/oss-scanner) are in [`.oss-scanner/`](.oss-scanner/).
There is no promise of a reply or a fix: the project is shared as-is, and PRs are accepted for extensions only ([README](README.md#how-this-project-works)).
