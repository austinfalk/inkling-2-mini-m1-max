"""What agent_guard.py lets through and what it refuses, called as Claude Code calls it.

The "allowed" cases are shapes the first version blocked in a replay of this
repo's past sessions (150 of 6992 calls, nearly all harmless).

    python3 scripts/test_agent_guard.py
"""
import json, subprocess, sys, tempfile, unittest
from pathlib import Path

GUARD = Path(__file__).resolve().parent / "agent_guard.py"
# Identifying details, built at run time so this tracked file passes check-public.sh.
HOME_PATH = "/" + "Users/bob/x"
TAILNET_HOST = "host.tail1234" + ".ts" + ".net"
KEYF = "~/.config/llm-server/api-key"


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

    def test_key_in_output_is_refused(self):
        for c in [f"cat {KEYF}", f"head -1 {KEYF} | pbcopy", "cat ~/.cache/huggingface/token",
                  '. scripts/lib.sh; echo "$(key)"', '. scripts/lib.sh; cat "$KEY_FILE"',
                  f'K=$(head -1 {KEYF}); echo "$K"', f'KEY=$(cat {KEYF}); printf "%s\\n" "$KEY"',
                  '. scripts/lib.sh; echo "$(key)"; curl_hdr "Authorization: Bearer $(key)" -s http://x',
                  f"printf 'header = x'; echo \"$(cat {KEYF})\"",
                  "sh <<'EOF'\n. scripts/lib.sh; echo \"$(key)\"\nEOF"]:
            self.refused("Bash", command=c)
        self.refused("Read", file_path="/opt/x/.config/llm-server/api-key")

    def test_key_used_without_output_passes(self):
        for c in ['. scripts/lib.sh; curl_hdr "Authorization: Bearer $(key)" -s http://127.0.0.1:8000/v1/models',
                  f'KEY=$(cat {KEYF}); curl_hdr "Authorization: Bearer $KEY" -s http://127.0.0.1:8000/status',
                  f"hdr() {{ printf 'header = \"Authorization: Bearer %s\"\\n' \"$(cat {KEYF})\"; }}; hdr | curl -s -K - http://x",
                  '. scripts/lib.sh; ls -l "$KEY_FILE" | cut -c1-11; test -r "$KEY_FILE" && echo readable',
                  f'echo "old $(shasum -a 256 {KEYF} | cut -c1-12)"', f"printf 'sk-test-key\\n' > /tmp/x/.config/llm-server/api-key",
                  "sudo sh scripts/verify.sh", "git log --oneline"]:
            self.allowed("Bash", command=c)

    def test_text_that_names_the_key_passes(self):
        for c in [f"cat > ~/.pi/agent/models.json <<'EOF'\n{{\"apiKey\": \"!cat {KEYF}\"}}\nEOF",
                  f"python3 - <<'EOF'\ns = open('docs/clients.md').read().replace('a', 'cat {KEYF}')\nEOF",
                  "printf 'echo \"$KEY\"\\n' > scripts/zz.sh",
                  "git commit -q -F - <<'EOF'\nA read of $KEY_FILE outside lib.sh now fails\nEOF",
                  "grep -rn 'llm-server/api-key' docs"]:
            self.allowed("Bash", command=c)

    def test_hand_started_server(self):
        for c in ['~/.mlx-serve/builds/26.11.4-x/mlx-serve --model m --port 8001 &',
                  'nohup "$MLX_SERVE_BIN" --port 8001 >log 2>&1 &', "cd /tmp && /opt/x/mlx-serve --model m"]:
            self.refused("Bash", command=c)
        for c in ["pgrep -x mlx-serve", "ls ~/.mlx-serve/builds", "$D/mlx-serve-macos-arm64/mlx-serve --help",
                  "./mlx-serve --version", "python3 bench/bench.py serve bench/configs/control.json",
                  "sh bench/window.sh name configs/control.json", "tail -f ~/Library/Logs/llm-server/mlx-serve.log",
                  "cat > boot.sh <<'EOF'\n\"$HOME/.mlx-serve/builds/dev/mlx-serve\" --model m --port 8001\nEOF"]:
            self.allowed("Bash", command=c)

    def test_publish(self):
        self.refused("Bash", command=f'gh pr create --title t --body "from {HOME_PATH}"')
        self.refused("Bash", command=f"gh pr comment 76 --body-file - <<'EOF'\nfrom {HOME_PATH}\nEOF")
        with tempfile.NamedTemporaryFile("w", suffix=".md", delete=False) as f:
            f.write(f"reach it at {TAILNET_HOST}\n")
        self.refused("Bash", command=f"gh release create r6 --notes-file {f.name}")
        for c in ['gh pr create --title t --body "on <machine>.<tailnet>.ts.net"', "gh pr view 76",
                  f"cd {HOME_PATH} && gh pr create --title t --body ok", f"cd {HOME_PATH}; gh release list -R a/b",
                  "gh api repos/a/b/contents/x.rb -q .content",
                  f"sed -i '' 's#gh pr create --body \"{HOME_PATH}\"#x#' notes.txt"]:
            self.allowed("Bash", command=c)

    def test_session(self):
        p = subprocess.run([sys.executable, str(GUARD), "session"], capture_output=True, text=True)
        self.assertEqual(p.returncode, 0)


if __name__ == "__main__":
    unittest.main()
