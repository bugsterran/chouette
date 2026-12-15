"""One-shot `claude <subcommand>` processes are not sessions (no free live path slot); session forms still count."""
import unittest

from tests._load import sidereus

ident = sidereus("ident")
lp = sidereus("live_probe")

EXE = "/opt/homebrew/lib/node_modules/@anthropic-ai/claude-code/bin/claude.exe"
SID = "5a49e0bd-4bba-4d70-ac6a-fbcb75395c75"


class Subcommands(unittest.TestCase):
    def test_one_shot_subcommands_rejected(self):
        for cmd in ("claude agents --json", EXE + " agents --json", r"C:\npm\claude-code\bin\claude.exe agents --json",
                    "claude mcp list", "claude doctor", "claude update", "claude plugin list", "claude auth status",
                    "claude setup-token", "claude config get", "claude install stable", "claude logs ab12",
                    "claude stop ab12", "claude daemon run", "claude attach ab12", EXE + " attach \"fix tests\""):
            self.assertFalse(ident.is_claude_argv(cmd), cmd)

    def test_session_forms_accepted(self):
        for cmd in ("claude", EXE, "claude --resume " + SID, "claude -c", "claude --continue", "claude -p hi",
                    "claude --print summarize agents", "claude --bg", "claude --model opus fix the agents list",
                    "claude fix the tests", "claude agentsx", "claude --agents {}", "claude --model opus attach the logs",
                    EXE + " --session-id %s --fork-session --resume /p/old.jsonl" % SID):
            self.assertTrue(ident.is_claude_argv(cmd), cmd)

    def test_live_probe_reexport_is_the_same_rule(self):
        self.assertIs(lp.is_claude_argv, ident.is_claude_argv)


if __name__ == "__main__":
    unittest.main()
