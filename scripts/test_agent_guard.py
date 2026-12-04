"""What agent_guard.py lets through and what it refuses, called as Claude Code calls it.

    python3 scripts/test_agent_guard.py
"""
import json, subprocess, sys, tempfile, unittest
from pathlib import Path

GUARD = Path(__file__).resolve().parent / "agent_guard.py"
# Identifying details, built at run time so this tracked file passes check-public.sh.
HOME_PATH = "/" + "Users/bob/x"
TAILNET_HOST = "host.tail1234" + ".ts" + ".net"


def run(tool, **args):
    p = subprocess.run([sys.executable, str(GUARD), "pre"], input=json.dumps({"tool_name": tool, "tool_input": args}),
                       capture_output=True, text=True)
    return p.returncode, p.stderr


class Guard(unittest.TestCase):
    def refused(self, tool, **args):
        rc, err = run(tool, **args)
        self.assertEqual(rc, 2, f"{args} was let through")
        self.assertIn("Blocked", err)

    def allowed(self, tool, **args):
        rc, err = run(tool, **args)
        self.assertEqual(rc, 0, f"{args} was refused: {err}")

    def test_key_and_token(self):
        for c in ["cat ~/.config/llm-server/api-key", "head -1 /opt/x/.config/llm-server/api-key | pbcopy",
                  "cat ~/.cache/huggingface/token", '. scripts/lib.sh; echo "$(key)"', '. scripts/lib.sh; cat "$KEY_FILE"',
                  '. scripts/lib.sh; echo "$(key)"; curl_hdr "Authorization: Bearer $(key)" -s http://x',
                  'KEY=$(key); curl -H "Authorization: Bearer $KEY" http://127.0.0.1:8000/v1/models']:
            self.refused("Bash", command=c)
        self.refused("Read", file_path="/opt/x/.config/llm-server/api-key")
        for c in ['. scripts/lib.sh; curl_hdr "Authorization: Bearer $(key)" -s http://127.0.0.1:8000/v1/models',
                  '. scripts/lib.sh; http_code http://127.0.0.1:8000/v1/models "$(key)"', "sudo sh scripts/verify.sh",
                  "grep -n KEYS bench/bench.py", "git log --oneline"]:
            self.allowed("Bash", command=c)

    def test_hand_started_server(self):
        for c in ['~/.mlx-serve/builds/26.11.4-x/mlx-serve --model m --port 8001 &',
                  'nohup "$MLX_SERVE_BIN" --port 8001 >log 2>&1 &', "cd /tmp && /opt/x/mlx-serve --port 8001",
                  "FOO=1 ./mlx-serve --port 8001"]:
            self.refused("Bash", command=c)
        for c in ["pgrep -x mlx-serve", "ls ~/.mlx-serve/builds", "python3 bench/bench.py serve bench/configs/control.json",
                  "sh bench/window.sh name configs/control.json", "tail -f ~/Library/Logs/llm-server/mlx-serve.log",
                  "launchctl print gui/501/com.llmserver.mlx-serve"]:
            self.allowed("Bash", command=c)

    def test_publish(self):
        self.refused("Bash", command=f'gh pr create --title t --body "from {HOME_PATH}"')
        with tempfile.NamedTemporaryFile("w", suffix=".md", delete=False) as f:
            f.write(f"reach it at {TAILNET_HOST}\n")
        self.refused("Bash", command=f"gh release create r6 --notes-file {f.name}")
        self.allowed("Bash", command='gh pr create --title t --body "on <machine>.<tailnet>.ts.net"')
        self.allowed("Bash", command="gh pr view 76")

    def test_messages_are_text(self):
        """A commit message or PR body may name the key file: quoted heredoc text is never run."""
        self.allowed("Bash", command="git commit -q -F - <<'EOF'\nA read of $KEY_FILE outside lib.sh now fails\nEOF")
        self.allowed("Bash", command="gh pr comment 76 --body-file - <<'EOF'\nkey() and $KEY_FILE\nEOF")
        self.refused("Bash", command=f"gh pr comment 76 --body-file - <<'EOF'\nfrom {HOME_PATH}\nEOF")
        self.allowed("Bash", command=f"sed -i '' 's#gh pr create --body \"{HOME_PATH}\"#x#' notes.txt")
        self.allowed("Bash", command="cd x && git add -A && git commit -q -F - <<'EOF'\nfails a read of $KEY_FILE\nEOF\ngit log -1")
        self.refused("Bash", command="git commit -q -F - <<'EOF'\nmsg\nEOF\ncat \"$KEY_FILE\"")
        self.refused("Bash", command='git commit -m "x"; cat "$KEY_FILE"')
        self.refused("Bash", command="cat <<'EOF'\n$(key)\nEOF\necho \"$(key)\"")

    def test_session(self):
        p = subprocess.run([sys.executable, str(GUARD), "session"], capture_output=True, text=True)
        self.assertEqual(p.returncode, 0)


if __name__ == "__main__":
    unittest.main()
