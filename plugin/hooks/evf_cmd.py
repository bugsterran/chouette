"""Which test/build/check/lint tool one simple shell command runs (its words, quotes and expansions already read by evf_shell).

unwrap(words)   (command without assignments and `env`/`time`/`timeout`..., timeout used)
tool(words)     (kind or None, folder argument or None) of an unwrapped command
runner(words)   word of RUNNERS for a test run that the command itself names, else None (`npm test`, `bun test`)
kind_of(words)  "test" | "check" | "build" | "lint" for one simple command, else None
is_gradle(words)   True for an unwrapped Gradle command that prints a build result line
sure_gradle(words) True for one that names a task known to run tests (_GRADLE_SURE)
may_gradle(words)  True for a command that may start Gradle itself (`xargs ./gradlew x`)
picks_go(words)    True for an unwrapped `go test` with `-run` or `-skip`: it runs a part of each package
Pure. Stdlib only, Python 3.9.
"""
import re

# Written to evidence rows and compared by the viewer. ⚠chouette/harness_evidence.py EV_RUNNERS is a copy (pinned by test_ev_run_rows.py).
RUNNERS = ("pytest", "unittest", "jest", "vitest", "mocha", "playwright", "node", "go", "cargo", "gradle", "maven")
ASSIGN = re.compile(r"[A-Za-z_]\w*\+?=")
_NOT_RUN = re.compile(r"--watch(?!(?:All)?=false$).*|--help|-h|--version|--list.*|--collect-only|--co|--dry-run|--ui|--init|--showConfig"
                      r"|--fixtures|--markers|--setup-plan|--no-run|--clearCache")
_SCRIPT = re.compile(r"(test|build|check|lint)(?:[:_.-](.+))?")   # npm script names: test, test:unit, build-lib
_SCRIPT_NOT = re.compile(r"(?:^|[:_.-])(?:watch|ui|dev|serve|server|setup|clean|install|deps|open|list|help|up|down)(?:$|[:_.-])")
# ⚠`assembleAndroidTest`, `testJar` only build: read as a test, their green build is a false pass.
_GRADLE_TEST = re.compile(r"(?!clean|compile|(?:assemble|bundle|package|process|generate|merge|lint|install|uninstall)(?![a-z])|\w*(?:Classes|Jar)$)"
                          r"(?:test(?:[A-Z]\w*)?|\w+Tests?)")
# ⚠An allow-list: `checkstyleTest`, `javaPreCompileDebugUnitTest` match the pattern above and run no test. Only these names may
#   turn a green build line into a pass; a name missing here costs an unknown, never a false pass.
_GRADLE_SURE = re.compile(r"test(?:[A-Z]\w*UnitTest)?|connected(?:[A-Z]\w*)?AndroidTest|jvmTest"
                          r"|(?:unit|integration|functional|acceptance|e2e|smoke|contract)Tests?")
_GO_PICK = re.compile(r"--?(?:test\.)?(?:run|skip)(?:=|\Z)")
_GRADLE_IDLE = ("-t", "--continuous", "-m", "-v", "-?", "--status", "--stop", "help", "tasks")
_GRADLE_MUTE = ("--stop", "--status", "--version", "-v", "--help", "-h", "-?")   # no build line
_STARTS = ("sudo", "doas", "env", "xargs", "parallel", "watch", "ssh", "docker", "bash", "sh", "zsh", "make")
_MVN_SKIP = re.compile(r"-D(?:skipTests|skipITs|maven\.test\.skip)(?:=true)?")
# Options that take a value in the next word, per command.
_WRAP = {
    "env": ("-u", "--unset"), "timeout": ("-k", "-s", "--kill-after", "--signal"), "gtimeout": ("-k", "-s"), "nice": ("-n",),
    "time": (), "nohup": (), "command": (), "exec": ("-a",), "caffeinate": ("-t", "-w"), "stdbuf": ("-i", "-o", "-e"), "noglob": ()}
_PY_RUN = {"uv": ("--with", "--python", "-p", "--project", "--extra", "--group", "--package", "--with-requirements", "--env-file"),
           "poetry": (), "pipenv": (), "pdm": (), "rye": ()}
_NPM_DIR = ("--prefix", "-C", "--dir", "--cwd")
_NPM_EACH = {"-r", "--recursive", "--workspaces", "-ws"}
_NPM_VAL = _NPM_DIR + ("-w", "--workspace", "--filter", "--filter-prod", "-F", "-p", "--package", "--loglevel")
_PNPM_VAL = _NPM_DIR + ("--filter", "--filter-prod", "-F", "-rF", "-wF", "--package", "--loglevel", "--reporter")   # ⚠`-w` is a flag there
_NPM_ONE = re.compile(r"\.|(?!.*\.\.)(?:@[\w.-]+/)?\w[\w.-]*")   # `--filter` with one package; `pkg...` adds the ones around it
# ⚠pnpm options proven to give one run (10.34 source), at most one filter or `-w` among them: `-w` adds the root to a filter.
_PNPM_ANY = r"(?:(?:--|-s|--silent|--fail-if-no-match)=|(?:-C|--dir|--prefix|--loglevel|--reporter)=[^-\n].*)\n"
_PNPM_ONCE = re.compile(r"(?:{0})*(?:(?:(?:-w|--workspace-root)=|(?:-F|--filter(?:-prod)?)=(?:{1}))\n(?:{0})*)?".format(_PNPM_ANY, _NPM_ONE.pattern))
_NODE_VAL = ("--import", "-r", "--require", "--loader", "--experimental-loader", "--env-file", "--conditions", "-C")
_GRADLE_VAL = ("-p", "--project-dir", "-I", "--init-script", "-b", "--build-file", "-c", "--settings-file", "-g",
               "--gradle-user-home", "--max-workers", "--console", "--tests", "--dependency", "--configuration",
               "--warning-mode", "--include-build", "--priority", "--args", "-P", "-D", "-x", "--exclude-task")
_MVN_VAL = ("-f", "--file", "-pl", "--projects", "-s", "--settings", "-gs", "-P", "--activate-profiles", "-T", "--threads",
            "-rf", "--resume-from", "-l", "--log-file", "-D", "--define", "-t", "-b")


def _base(w):
    return w.replace("\\", "/").rsplit("/", 1)[-1]


def _args(words, val):
    """(plain arguments, [(option, value or "")]) of `words`."""
    pos, opts, i = [], [], 0
    while i < len(words):
        w = words[i]
        i += 1
        if not w.startswith("-"):
            pos.append(w)
        elif w in val:
            opts.append((w, words[i] if i < len(words) else "\0()"))
            i += 1
        else:
            opts.append(tuple(w.partition("=")[::2]))
    return pos, opts


def _rest(words, val):
    """`words` without its leading options."""
    i = 0
    while i < len(words) and words[i].startswith("-"):
        i += 2 if words[i] in val else 1
    return words[i:]


def unwrap(words):
    """(command without assignments and `env`/`time`/`timeout`..., timeout used); ([], _) when it runs nothing."""
    limited = False
    while words:
        name = _base(words[0])
        if ASSIGN.match(words[0]):   # all of them in one cut: one list copy per assignment is quadratic
            words = words[next((i for i, w in enumerate(words) if not ASSIGN.match(w)), len(words)):]
        elif name in _WRAP:
            rest = _rest(words[1:], _WRAP[name])
            lead = words[1:len(words) - len(rest)]
            if name == "command" and lead or name == "env" and any(w[:2] in ("-S", "-C") for w in lead):
                return [], limited   # `command -v npm` only looks it up
            limited = limited or name.endswith("timeout")
            words = rest[1:] if name.endswith("timeout") else rest
        elif name in ("bash", "sh", "zsh") and _base("".join(words[1:2])) in ("gradlew", "mvnw"):
            words = words[1:]
        elif name in _PY_RUN and words[1:2] == ["run"]:
            words = ["python"] + words[2:] if words[2:3] == ["-m"] else _rest(words[2:], _PY_RUN[name])
        else:
            break
    return words, limited


def _js(words):
    """(kind, runner) of a JS test runner command (`vitest run x`)."""
    name = re.sub(r"(?:@.*|\.[cm]?js)$", "", _base("".join(words[:1])))
    pos = _args(words[1:], ("-c", "--config", "-t", "--testNamePattern", "--project", "--reporter"))[0]
    if name == "vitest":
        hit = not ("-w" in words or pos[:1] and pos[0] in ("watch", "dev", "list", "bench", "init"))
    else:
        hit = name in ("jest", "mocha") or name == "playwright" and pos[:1] == ["test"]
    return ("test", name) if hit else (None, None)


def _exec(words, lead=(), name="npx", val=_NPM_VAL):
    """(kind, runner) of `npx <words>` or `npm exec <words>`; lead: options that stand elsewhere.
    ⚠No runner, as for a script, when the tool can run once per package, each time with its own summary. npm has no `--filter`."""
    rest = _rest(words, val)
    kind, by = _js(rest)
    lead = words[:len(words) - len(rest)] + list(lead)
    opts = _args(lead, val)[1]
    if name == "pnpm":
        return kind, by if _PNPM_ONCE.fullmatch("".join("%s=%s\n" % o for o in opts)) else None
    flags = {k for k, _, v in (w.partition("=") for w in lead) if v != "false"}
    picks = [bool(_NPM_ONE.fullmatch(v)) for k, v in opts if k in ("--filter", "--filter-prod", "-F")]
    many = "--parallel" in flags or picks not in ([], [True])
    return kind, None if many and name != "npm" or _NPM_EACH & flags else by


def _npm(name, words):
    """(kind, folder, runner) of an npm/pnpm/yarn/bun command. A script does not say which tool it runs: no runner."""
    i, folder, val = 1, None, _PNPM_VAL if name == "pnpm" else _NPM_VAL
    while i < len(words):
        w = words[i]
        i += 1
        if w.startswith("-"):
            k, eq, v = w.partition("=")
            if k in val and not eq:
                v = words[i] if i < len(words) else "\0()"
                i += 1
            folder = v if k in _NPM_DIR else folder
        elif w == "workspace" and name == "yarn":
            i += 1
        elif w in ("exec", "dlx", "x"):
            # npm itself reads the options behind the tool name too, up to `--`
            kind, by = _exec(words[i:], words[1:(words + ["--"]).index("--") if name == "npm" else i - 1], name, val)
            return kind, folder, by
        elif w not in ("run", "run-script"):
            m = _SCRIPT.fullmatch(w)
            if m and not _SCRIPT_NOT.search(m.group(2) or ""):
                return m.group(1), folder, None
            kind, by = (None, None) if name == "npm" else _exec(words[i - 1:], words[1:i - 1], name, val)
            return kind, folder, by
    return None, folder, None


def _python(args):
    """(kind, runner) of `python <args>` (also `coverage run <args>`)."""
    i = 0
    while i < len(args) and args[i].startswith("-") and args[i] not in ("-m", "-c"):
        i += 2 if args[i] in ("-W", "-X", "--source", "--rcfile", "--omit", "--include") else 1
    args = args[i:]
    if args[:3] == ["-m", "coverage", "run"]:
        return _python(args[3:])
    if args[:1] == ["-m"] and args[1:2] in (["pytest"], ["py.test"]):
        return "test", "pytest"
    if args[:2] == ["-m", "unittest"] or args[1:2] == ["test"] and _base(args[0]) == "manage.py":
        return "test", "unittest"
    return None, None


def _tasks(pos, opts):
    """(task names of a Gradle command without their project and without the excluded ones, excluded names)"""
    left = [v.rsplit(":", 1)[-1] for k, v in opts if k in ("-x", "--exclude-task")]
    return [t for t in (p.rsplit(":", 1)[-1] for p in pos) if t not in left], left


def _gradle(args):
    pos, opts = _args(args, _GRADLE_VAL)
    if any(a in _GRADLE_IDLE for a in pos + [k for k, _ in opts]):
        return None, None
    tasks, left = _tasks(pos, opts)
    kind = "test" if any(_GRADLE_TEST.fullmatch(t) for t in tasks) else \
        "check" if "check" in tasks and "test" not in left else "build" if "build" in tasks else None
    return kind, next((v for k, v in opts if k in ("-p", "--project-dir")), None)


def _name(words):
    return re.sub(r"\.(?:cmd|exe|bat)$", "", _base("".join(words[:1])))


def is_gradle(words):
    """True when an unwrapped command is a Gradle call that prints `BUILD SUCCESSFUL|FAILED`, whatever its tasks."""
    return _name(words) in ("gradle", "gradlew") and not any(k in _GRADLE_MUTE for k, _ in _args(words[1:], _GRADLE_VAL)[1])


def sure_gradle(words):
    return is_gradle(words) and any(_GRADLE_SURE.fullmatch(t) for t in _tasks(*_args(words[1:], _GRADLE_VAL))[0])


def may_gradle(words):
    return _name(words) in _STARTS and any("gradle" in w for w in words[1:])


def picks_go(words):
    return _name(words) == "go" and _tool(words)[0] == "test" and any(_GO_PICK.match(a) for a in words[1:])


def _mvn(args):
    pos, opts = _args(args, _MVN_VAL)
    if "-v" in args or any(_MVN_SKIP.fullmatch(a) for a in args + ["-D" + v for k, v in opts if k == "-D"]):
        return None, None
    f = next((v for k, v in opts if k in ("-f", "--file")), None)
    kind = "test" if "test" in pos or "surefire:test" in pos else "check" if "verify" in pos or "integration-test" in pos else None
    return kind, f + "/.." if f and f.endswith(".xml") else f


def _tool(words):
    """(kind or None, folder argument or None, runner or None) of an unwrapped command."""
    if not words or any(_NOT_RUN.fullmatch(a) for a in words[1:]):
        return None, None, None
    name, args = _name(words), words[1:]
    if name in ("gradle", "gradlew"):
        return _gradle(args) + ("gradle",)
    if name in ("mvn", "mvnw", "mvnd"):
        return _mvn(args) + ("maven",)
    if name in ("npm", "pnpm", "yarn", "bun"):
        return _npm(name, words)
    if name in ("npx", "bunx", "pnpx"):
        kind, by = _exec(args)
        return kind, None, by
    if name in ("pytest", "py.test"):
        return "test", None, "pytest"
    if re.fullmatch(r"python[\d.]*", name):
        kind, by = _python(args)
        return kind, None, by
    if name == "coverage":
        kind, by = _python(args[1:]) if args[:1] == ["run"] else (None, None)
        return kind, None, by
    if name in ("node", "tsx"):
        rest = _rest(args, _NODE_VAL)
        kind, by = ("test", "node") if "--test" in args[:len(args) - len(rest)] else _js(rest)
        return kind, None, by
    if name == "go":
        folder = args[1] if args[:1] == ["-C"] and len(args) > 1 else None
        args = args[2:] if folder else args
        idle = any(re.fullmatch(r"-c|-n|--?list(?:=.*)?", a) for a in args)   # -c only compiles
        return "test" if args[:1] == ["test"] and not idle else None, folder, "go"
    if name == "cargo":
        pos, opts = _args([a for a in args if a[:1] != "+"], ("--manifest-path", "--color", "--config", "-Z"))
        sub = "test" if pos[:2] == ["nextest", "run"] else "".join(pos[:1])
        return sub if sub in ("test", "build") else None, next((v + "/.." for k, v in opts if k == "--manifest-path"), None), "cargo"
    kind, by = _js(words)
    return kind, None, by


def tool(words):
    """(kind or None, folder argument or None) of an unwrapped command."""
    return _tool(words)[:2]


def runner(words):
    kind, _, by = _tool(words)
    return by if kind == "test" else None


def kind_of(words):
    return tool(unwrap(list(words))[0])[0]
