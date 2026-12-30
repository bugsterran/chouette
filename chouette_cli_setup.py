"""Launcher, `setup-claude` and `doctor`: the text to paste, --write, --remove (chouette/setup_remove.py) and the check lines."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import types

import chouette_cli_base as B
import chouette_cli_proc as P
import chouette_cli_service as S
import chouette_cli_hooks as H


def setup_claude_text(python, code=B.ASSET_DIR, mailbox_mcp=None):
    """Text of `setup-claude` (pure, prints only). Writing is `--write` (cmd_setup_write): confirm + backup first."""
    hooks = H.setup_hooks(python, code)
    # ⚠No `# note` lines: an interactive zsh runs a pasted `#` as a command. Notes are plain text, commands are indented.
    lines = [B.t("setup_mcp"),
             "  claude mcp add --scope user chouette -- %s %s" % (B._shq(python), B._shq(os.path.join(code, "mcp", "chouette_mcp.py")))]
    if mailbox_mcp:
        lines.append("  claude mcp add --scope user mailbox -- uv --directory %s run mailbox-mcp" % B._shq(mailbox_mcp))
    else:
        lines += [B.t("setup_nombx"), "  claude mcp add --scope user mailbox -- uv --directory <path-to-mailbox-mcp> run mailbox-mcp"]
    lines += ["", B.t("setup_hooks"), json.dumps(hooks, indent=2)]
    return "\n".join(lines)


_which = shutil.which      # tests replace these module attributes
_isatty = lambda: sys.stdin.isatty()   # noqa: E731
_input = input
_sub_run = subprocess.run


def mcp_add_argv(claude, python, code=B.ASSET_DIR, win=None):
    """`claude mcp add` argv. ⚠name before -e: --env is variadic and would swallow the name. Windows gets UTF-8 stdio:
    a cp949 console crashed the server on a non-ASCII dash."""
    argv = [claude, "mcp", "add", "--scope", "user", "chouette"]
    if B.IS_WIN if win is None else win:
        argv += ["-e", "PYTHONUTF8=1", "-e", "PYTHONIOENCODING=utf-8"]
    return argv + ["--", python, os.path.join(code, "mcp", "chouette_mcp.py")]


def _argv_text(argv):
    return " ".join(B._shq(a) for a in argv)


def _write_settings(path, data):
    """Atomic replace that keeps the original file mode."""
    d = os.path.dirname(path) or "."
    os.makedirs(d, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".settings.", suffix=".tmp", dir=d)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        if os.path.exists(path):
            shutil.copymode(path, tmp)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def _hooks_diff(old, new, path):
    """The settings.json diff to show. ⚠Only the `hooks` lines keep their strings: `env` and other keys may hold tokens."""
    from chouette import cc_settings, hook_connect    # lazy: the launcher must not pull the viewer package at import
    own = []
    for text in (old, new):
        m = cc_settings._members(text)
        own.append(hook_connect._lines_of(text, [(x[1], x[4]) for x in (m[1] if m else ()) if x[0] == "hooks"]))
    return hook_connect._diff(old, new, path, *own)


def cmd_setup_write(python, yes=False):
    """`setup-claude --write`: show the MCP command and the settings.json diff, confirm, back up, write, register."""
    home = H.claude_home()
    path = os.path.join(home, "settings.json")
    gone_hooks, gone_mcp = H._gone_lines(home)
    if gone_hooks:
        print(B.t("w_gone", gone_hooks))
    if gone_mcp:
        print(B.t("w_gone", B.t("dr_mcp") + ": " + gone_mcp))
    if H.plugin_installed(home):    # it ships the hooks and the MCP server: a second set would run twice
        print(B.t("w_plugin"))
        return 0
    if os.path.islink(path):
        print(B.t("w_symlink", path))
        return 1
    from chouette import hook_connect    # lazy: the launcher must not pull the viewer package at import
    raw, obj, err = hook_connect._read(path)
    if raw is None or not raw.strip():      # no file or an empty one; err stays set for an unreadable one
        obj = {}
    if err and (raw is None or raw.strip()):
        print(B.t("w_shape" if err.startswith("`hooks`") else "w_invalid", path))
        return 1
    if any(not isinstance(v, list) for v in obj.get("hooks", {}).values()):
        print(B.t("w_shape", path))
        return 1
    held = []
    want = H.merge_hooks(obj, H.setup_hooks(python)["hooks"], held)
    new_raw = raw if want == obj else H.splice_hooks(raw, want)
    if want != obj and new_raw is None:
        print(B.t("w_unsafe", path))
        return 1
    claude = _which("claude")
    add = mcp_add_argv(claude or "claude", python)
    have_mcp = False
    if claude:
        try:
            have_mcp = _sub_run([claude, "mcp", "get", "chouette"], stdin=subprocess.DEVNULL, capture_output=True,
                                timeout=30).returncode == 0
        except (OSError, subprocess.SubprocessError):
            have_mcp = False
    if not claude:
        print(B.t("w_no_claude", _argv_text(add)))
    elif have_mcp:
        at = H._mcp_elsewhere(home)
        print(B.t("w_mcp_have_at", at) if at else B.t("w_mcp_have"))
    else:
        print(B.t("w_mcp_run", _argv_text(add)))
    if H.plugin_scopes(home):    # only project installs get here: say it before asking
        print(B.t("w_plugin_proj"))
    for folder, py in sorted(set(held)):
        print(B.t("w_held", held.count((folder, py)), folder, py, python))
    if new_raw == raw:
        print(B.t("w_hooks_have", path))
    else:
        print(B.t("w_diff", path))
        print(_hooks_diff((raw or b"").decode("utf-8-sig"), new_raw.decode("utf-8-sig"), path))
    run_mcp = bool(claude) and not have_mcp
    if new_raw == raw and not run_mcp:
        print(B.t("w_nothing"))
        return 0 if claude else 1
    if not yes:
        if not _isatty():
            print(B.t("w_notty"))
            return 1
        try:
            ans = _input(B.t("w_ask"))
        except (EOFError, KeyboardInterrupt):     # Ctrl-D, Ctrl-C
            print()
            ans = ""
        if ans.strip().lower() not in ("y", "yes"):
            print(B.t("w_cancel"))
            return 1
    if new_raw != raw:
        if os.path.islink(path) or hook_connect._read(path)[0] != raw:      # edited while the question waited
            print(B.t("r_changed", path))
            return 1
        try:
            if raw is not None:
                bak = "%s.bak-%s" % (path, time.strftime("%Y%m%d-%H%M%S", time.localtime(B._now())))
                shutil.copy2(path, bak)
                print(B.t("w_backup", bak))
            _write_settings(path, new_raw)
        except OSError as e:      # read-only folder: the backup fails first, so nothing was touched
            print(B.t("r_fail", path, e.strerror or type(e).__name__))
            return 1
        print(B.t("w_wrote", path))
    rc = 0 if claude else 1
    if run_mcp:
        try:
            r = _sub_run(add, stdin=subprocess.DEVNULL, timeout=60).returncode
        except (OSError, subprocess.SubprocessError):
            r = None
        if r == 0:
            print(B.t("w_mcp_ok"))
        else:
            print(B.t("w_mcp_fail", r, _argv_text(add)))
            rc = 1
    return rc


def cmd_setup_claude(rest):
    if "--remove" in rest:
        if set(rest) - {"--remove", "--yes"}:     # it deletes: any other word is a mistake, not something to ignore
            print(B.t("usage"))
            return 2
        from chouette import setup_remove    # lazy: the launcher must not pull the viewer package at import
        # ⚠The names setup_remove reads as `cli.X`, read now so a replaced one is seen; a new one there is added here
        names = types.SimpleNamespace(
            IS_WIN=B.IS_WIN, ASSET_DIR=B.ASSET_DIR, t=B.t, _shq=B._shq,
            PROJECT_SCOPES=H.PROJECT_SCOPES, plugin_scopes=H.plugin_scopes,
            _which=_which, _isatty=_isatty, _input=_input, _sub_run=_sub_run)
        return setup_remove.run(names, "--yes" in rest)
    if "--write" in rest:
        return cmd_setup_write(H.setup_python(), "--yes" in rest)
    mbx = None
    if "--mailbox-mcp" in rest:
        try:
            mbx = os.path.abspath(os.path.expanduser(rest[rest.index("--mailbox-mcp") + 1]))
        except IndexError:
            print(B.t("usage"))
            return 2
        if not os.path.isdir(mbx):
            print(B.t("usage"))
            return 2
    if not B.IS_CLONE:
        print(B.t("setup_pkg"))
    print(setup_claude_text(H.setup_python(), B.ASSET_DIR, mbx))
    return 0


def doctor_checks(port, home, python, win=None, env=None, version=None):
    """[(name, ok, detail, fix)] for `doctor`; reads only (PATH, settings.json, .claude.json, plugin registry, the installed service, one GET on port)."""
    win = B.IS_WIN if win is None else win
    env = os.environ if env is None else env
    version = tuple(sys.version_info[:3]) if version is None else tuple(version)
    out = [(B.t("dr_python"), version >= (3, 9), ".".join(str(n) for n in version), B.t("dr_python_fix"))]
    for tool in ("git", "claude"):
        p = _which(tool)
        out.append((B.t("dr_" + tool), bool(p), p or B.t("dr_notfound"), B.t("dr_%s_fix" % tool)))
    spath = os.path.join(home, "settings.json")
    gone_hooks, gone_mcp = H._gone_lines(home)
    if gone_hooks:        # ⚠first, plugin or not: these entries block prompts whatever else is connected
        out.append((B.t("dr_hooks"), False, gone_hooks, B.t("dr_gone_fix")))
    elif H.plugin_installed(home):
        n = H.doubled_hooks(H._read_settings(home), H.setup_hooks(python)["hooks"])
        out.append((B.t("dr_hooks"), not n, B.t("dr_twice_plugin", spath, n) if n else B.t("dr_hooks_plugin"), B.t("dr_twice_plugin_fix")))
    else:
        cur = H._read_settings(home)
        n, miss = H.doubled_hooks(cur), H.missing_hook_scripts(cur, H.setup_hooks(python)["hooks"])
        if n:        # ⚠before «missing»: --write alone would leave the doubles in place
            out.append((B.t("dr_hooks"), False, B.t("dr_hooks_twice", spath, n), B.t("dr_twice_fix")))
        else:
            out.append((B.t("dr_hooks"), not miss, B.t("dr_hooks_none", spath) + " (" + ", ".join(miss) + ")" if miss else
                        B.t("dr_hooks_manual", spath), B.t("dr_hooks_fix")))
    if gone_mcp:
        out.append((B.t("dr_mcp"), False, gone_mcp, B.t("dr_gone_fix")))
    code = P.answering(port)
    # ⚠BUSY = bound and slow (a cold /api/state took 6.5 s); telling the user to `start` again would be wrong.
    taken = P.is_chouette(code) and not P.is_ours(port)    # a 200 from another data dir is not this install's viewer
    ok = (P.is_chouette(code) and not taken) or code == P.BUSY
    if taken:
        detail = B.t("dr_viewer_taken")
    elif code == P.BUSY:
        detail = B.t("st_busy")
    else:
        detail = B.t("answer", code) if ok else (B.t("dr_viewer_other", code) if code else B.t("st_none"))
    # ⚠a plain `start` serves the configured port, so another asked port is named
    start = B.t("dr_viewer_fix") if int(port) == P.configured_port() else S.start_cmd(int(port))
    out.append((B.t("dr_viewer"), ok, "http://127.0.0.1:%d — %s" % (int(port), detail),
                B.t("dr_viewer_taken_fix") if code else S.service_fix(int(port)) or start))
    if win:
        sp = env.get("CHOUETTE_PYTHON") or ""
        sp_ok = bool(sp) and (os.path.isfile(sp) or bool(_which(sp)))    # a command name (`py`) is the documented form
        out.append((B.t("dr_winpy"), sp_ok, (sp if sp_ok else B.t("dr_nofile", sp)) if sp else B.t("dr_unset"),
                    B.t("dr_winpy_fix")))
        p3 = _which("python3") or ""
        alias = "windowsapps" in p3.lower()     # ⚠the Store stub opens the Store instead of running a hook
        # pyrun.sh and .mcp.json use CHOUETTE_PYTHON first, so the alias only matters without it.
        out.append((B.t("dr_alias"), not alias or sp_ok, B.t("dr_alias_unused", p3) if alias and sp_ok
                    else (p3 or B.t("dr_notfound")), B.t("dr_alias_fix")))
    return out


def cmd_doctor(port=None):
    rows = doctor_checks(port or P.configured_port(), H.claude_home(), H.setup_python())
    for name, ok, detail, fix in rows:
        print(B.t("dr_line", "OK" if ok else "FAIL", name, detail) + ("" if ok else B.t("dr_fix", fix)))
    return 0 if all(r[1] for r in rows) else 1
