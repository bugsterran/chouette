#!/usr/bin/env python3
"""SubagentStart hook: gives a subagent the test-run line that pipelines_brief.py gives the main session at SessionStart.

Text and conditions (a git repo, Chouette's evidence hook on) are owned by pipelines_brief.py.
⚠Fixed text only: nothing from the input is printed, and no state is written.
⚠Never blocks a subagent: any failure prints nothing, also not to stderr, and exits 0. Stdlib only, Python 3.9.
"""
import json
import os
import sys


def main():
    try:
        here = os.path.dirname(os.path.abspath(__file__))
        if here not in sys.path:
            sys.path.insert(0, here)
        import pipelines_brief as B   # ⚠inside the try: a missing or broken sibling must stay silent
        data = json.loads(sys.stdin.read())
        if isinstance(data, dict) and data.get("hook_event_name") == "SubagentStart" and B._pipefail_line(data.get("cwd")):
            sys.stdout.write(json.dumps({"hookSpecificOutput": {"hookEventName": "SubagentStart",
                                                                "additionalContext": B.PIPEFAIL_SUB}}))
            sys.stdout.flush()
    except (Exception, SystemExit):
        try:   # ⚠else a closed pipe is flushed again at exit: a message on stderr and exit code 120
            os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
        except Exception:
            pass
    return 0


if __name__ == "__main__":
    for _s in (sys.stdin, sys.stdout):   # ⚠Windows pipes default to the ANSI codepage; hook JSON is UTF-8
        try:
            _s.reconfigure(encoding="utf-8")
        except Exception:
            pass
    sys.exit(main())
