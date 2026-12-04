"""Claude Code hooks for this repo, wired in .claude/settings.json.

    python3 scripts/agent_guard.py pre       # PreToolUse: reads the call as JSON on stdin
    python3 scripts/agent_guard.py session   # SessionStart

pre refuses (exit 2, reason on stderr) a tool call that would:
  - read or print the API key or the Hugging Face token, rather than pass the
    key to curl through lib.sh's curl_hdr (a printed key once had to be replaced)
  - start an mlx-serve binary by hand, outside bench.py and window.sh, which
    take the GPU lock (unlocked test servers once spoiled 322 rounds of a run)
  - publish text with gh (a PR, issue, comment or release) that check-public.sh
    rejects: the repository is public
session prints NEXT.md's pointer when this machine has one.
"""
import json, os, re, subprocess, sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SECRET_PATH = re.compile(r"\.config/llm-server/api-key|\.cache/huggingface/token|huggingface/token\b")
KEY_USE = re.compile(r"\$\{?KEY_FILE\}?|\$\(\s*key\s*\)|`key`|\$\{?KEY\}?(?![A-Za-z0-9_])")
VIA_HELPER = re.compile(r"\b(curl_hdr|http_code)\b")
PRINTS_KEY = re.compile(r"\b(echo|printf|cat|pbcopy|tee)\b[^;&|]*(\$\{?KEY_FILE\}?|\$\(\s*key\s*\)|`key`|\$\{?KEY\}?(?![A-Za-z0-9_]))")
SERVER = re.compile(r"(^|[;&|(]|\b(nohup|exec|env|time)\s)\s*([A-Za-z_][A-Za-z0-9_]*=\S*\s+)*"
                    r"(\"?\$\{?MLX_SERVE_BIN\}?\"?|\"?[^\s;&|\"']*/mlx-serve\"?)(\s|$)")
PUBLISH = re.compile(r"(^|[;&|(]|\n)\s*gh\s+((pr|issue)\s+(create|edit|comment|review)|release\s+(create|edit)|api\b)")
BODY_FILE = re.compile(r"--(body-file|notes-file)[= ]\s*(\S+)|\s-F\s+(\S+)")


def refuse(why):
    print(why, file=sys.stderr)
    sys.exit(2)


def public_problems(text):
    p = subprocess.run(["sh", str(REPO / "scripts/check-public.sh"), "--stdin"], input=text,
                       capture_output=True, text=True, cwd=REPO)
    return "" if p.returncode == 0 else p.stdout.strip()


QUOTED_HEREDOC = re.compile(r"<<-?\s*(['\"])(\w+)\1[^\n]*\n(.*?)^\s*\2\s*$", re.S | re.M)


def code_part(cmd):
    """The command without the bodies of quoted heredocs fed to git commit or gh: that text is never run."""
    def strip(m):
        line = cmd[cmd.rfind("\n", 0, m.start()) + 1:m.start()]
        fed = re.search(r"\b(git\s+commit|gh\s+\w+\s+\w+)\b[^;&|]*$", line)
        return m.group(0)[:m.start(3) - m.start(0)] if fed else m.group(0)
    return QUOTED_HEREDOC.sub(strip, cmd)


def check_bash(full):
    cmd = code_part(full)
    if SECRET_PATH.search(cmd):
        refuse("Blocked: this command reads the API key or the Hugging Face token. Pass the key to curl with "
               "curl_hdr from scripts/lib.sh, and never print either.")
    if PRINTS_KEY.search(cmd) or (KEY_USE.search(cmd) and not VIA_HELPER.search(cmd)):
        refuse("Blocked: this command uses the API key outside curl_hdr or http_code from scripts/lib.sh, "
               "which keep it off command lines and out of output.")
    if SERVER.search(cmd):
        refuse("Blocked: this starts mlx-serve by hand, without the GPU lock. Use "
               "`python3 bench/bench.py serve CONFIG` or bench/window.sh, which take ~/.mlx-serve/window.lock.")
    if PUBLISH.search(cmd):
        text = full
        for m in BODY_FILE.finditer(full):
            f = Path(os.path.expanduser((m.group(2) or m.group(3)).strip("'\"")))
            if f.is_file():
                text += "\n" + f.read_text(errors="replace")
        bad = public_problems(text)
        if bad:
            refuse("Blocked: this publishes identifying details to a public repository.\n" + bad)


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    if mode == "session":
        if (REPO / "NEXT.md").is_file():
            print("NEXT.md holds this machine's state, baseline and queue: read it before you start.")
        return
    call = json.load(sys.stdin)
    tool, args = call.get("tool_name", ""), call.get("tool_input") or {}
    if tool == "Bash":
        check_bash(args.get("command", ""))
    elif tool in ("Read", "Edit", "Write") and SECRET_PATH.search(args.get("file_path", "")):
        refuse("Blocked: that file holds the API key or the Hugging Face token. Never read or print it.")


if __name__ == "__main__":
    main()
