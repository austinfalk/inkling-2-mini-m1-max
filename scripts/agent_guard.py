"""Claude Code hooks for this repo, wired in .claude/settings.json.

    python3 scripts/agent_guard.py pre       # PreToolUse: reads the call as JSON on stdin
    python3 scripts/agent_guard.py session   # SessionStart

pre refuses (exit 2, reason on stderr) only a call that would:
  - put the API key or the Hugging Face token in output: printing, copying or
    reading the file with the Read tool (a printed key once had to be replaced).
    Passing it to `curl -K -`, as lib.sh's curl_hdr does, is allowed.
  - serve with an mlx-serve binary started by hand (--model or --port), outside
    bench.py and window.sh, which take the GPU lock (unlocked test servers once
    spoiled 322 rounds of another run)
  - publish a PR, issue, comment or release whose title, body or notes
    check-public.sh rejects: the repository is public
Anything else passes: mentioning the key file, checking its permissions,
`mlx-serve --help`, gh reads. scripts/test_agent_guard.py holds the cases.
session prints NEXT.md's pointer when this machine has one.
"""
import json, os, re, shlex, subprocess, sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SECRET_PATH = r"(\.config/llm-server/api-key|\.cache/huggingface/token)"
KEY_PATH = r"(" + SECRET_PATH + r"|\$\{?KEY_FILE\}?)"
# A raw read of the key file, as a whole command or inside $( ).
RAW_READ = re.compile(r"^\s*((cat|head|tail)(\s+-\S+)*\s+[\"']?\S*" + KEY_PATH + r"[\"']?|key)\s*$")
# Commands that put a file's contents in output, and commands that print their arguments.
DUMPS = re.compile(r"\b(cat|head|tail|less|more|bat|pbcopy|tee|xxd|od|strings|base64)\b[^;&|\n]*" + KEY_PATH)
PRINTS = re.compile(r"\b(echo|printf)\b[^;&|\n]*")
TO_CURL_CONFIG = re.compile(r"\|\s*curl\b[^;&|\n]*\s(-K|--config)\s+-")


def key_shapes(cmd):
    """The command with each $( ) that reads the key turned into __KEY__ (others into __X__), redirect targets and
    single-quoted literals dropped, and the names of variables assigned the key."""
    cmd = re.sub(r"`\s*key\s*`", "__KEY__", cmd)
    # A curl config header line, as curl_hdr writes it, is only read by `curl -K -`.
    cmd = re.sub(r"printf\s+['\"]header = [^;&|\n]*", "__CURLCFG__", cmd)
    while True:
        m = re.search(r"\$\(([^()]*)\)", cmd)
        if not m:
            break
        cmd = cmd[:m.start()] + ("__KEY__" if RAW_READ.match(m.group(1)) else "__X__") + cmd[m.end():]
    cmd = re.sub(r"(?<!-c )'[^']*'", "''", cmd)
    cmd = re.sub(r"\d?>>?\s*\"?[^\s\";&|]+\"?", "", cmd)
    names = {"KEY"} | set(re.findall(r"\b([A-Za-z_]\w*)=\"?__KEY__", cmd))
    return cmd, names


def emits_key(cmd):
    cmd, names = key_shapes(cmd)
    value = re.compile(r"__KEY__|\$\{?(" + "|".join(sorted(names)) + r")\}?(?![A-Za-z0-9_])")
    for seg in re.split(r"[;&\n]+|\|\|", cmd):
        if TO_CURL_CONFIG.search(seg) or "__CURLCFG__" in seg:
            continue
        p = PRINTS.search(seg)
        if DUMPS.search(seg) or (p and value.search(p.group(0))):
            return True
    return False
SERVES = re.compile(r"(^|[;&|(\n]|\b(nohup|exec|env|time)\s)\s*([A-Za-z_][A-Za-z0-9_]*=\S*\s+)*"
                    r"(\"?\$\{?MLX_SERVE_BIN\}?\"?|\"?[^\s;&|\"']*/mlx-serve\"?)\s[^;&|\n]*--(model|port)\b")
PUBLISH = re.compile(r"(^|[;&|(\n])\s*gh\s+((pr|issue)\s+(create|edit|comment|review)|release\s+(create|edit))\b[^;&|\n]*")
TEXT_FLAGS = {"-t", "--title", "-b", "--body", "-n", "--notes", "-m", "--message"}
FILE_FLAGS = {"-F", "--body-file", "--notes-file"}
QUOTED_HEREDOC = re.compile(r"<<-?\s*(['\"])(\w+)\1[^\n]*\n(.*?)^\s*\2\s*$", re.S | re.M)
SHELL_RUN = re.compile(r"(^|[\s;&|(])(sh|bash|zsh|dash)(\s+-\w+)*\s*$")  # the text before << on its line


def refuse(why):
    print(why, file=sys.stderr)
    sys.exit(2)


def public_problems(text):
    p = subprocess.run(["sh", str(REPO / "scripts/check-public.sh"), "--stdin"], input=text,
                       capture_output=True, text=True, cwd=REPO)
    return "" if p.returncode == 0 else p.stdout.strip()


def heredocs(cmd):
    """(line that opens it, body) for each quoted heredoc: its body is data unless that line runs an interpreter."""
    return [(cmd[cmd.rfind("\n", 0, m.start()) + 1:m.start()], m.group(3), m) for m in QUOTED_HEREDOC.finditer(cmd)]


def code_part(cmd):
    """The command with each quoted heredoc body dropped unless a shell runs it: to cat, git or python it is data
    or another language, not shell commands."""
    out, last = [], 0
    for line, body, m in heredocs(cmd):
        if not SHELL_RUN.search(line):
            out.append(cmd[last:m.start(3)])
            last = m.end(3)
    return "".join(out) + cmd[last:]


def published_text(cmd):
    """The title, body and notes a gh write would publish: flag values, body files and heredocs fed to it."""
    parts = []
    for m in PUBLISH.finditer(cmd):
        try:
            words = shlex.split(m.group(0), posix=True)
        except ValueError:
            words = m.group(0).split()
        for flag, val in zip(words, words[1:]):
            if flag in TEXT_FLAGS:
                parts.append(val)
            elif flag in FILE_FLAGS and val != "-":
                f = Path(os.path.expanduser(val))
                if f.is_file():
                    parts.append(f.read_text(errors="replace"))
    parts += [body for line, body, _ in heredocs(cmd) if PUBLISH.search(line)]
    return "\n".join(parts)


def check_bash(full):
    cmd = code_part(full)
    if emits_key(cmd):
        refuse("Blocked: this would put the API key or the Hugging Face token in output. Pass the key to curl "
               "with curl_hdr from scripts/lib.sh, and never print either.")
    if SERVES.search(cmd):
        refuse("Blocked: this serves with mlx-serve started by hand, without the GPU lock. Use "
               "`python3 bench/bench.py serve CONFIG` or bench/window.sh, which take ~/.mlx-serve/window.lock.")
    text = published_text(full)
    if text:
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
    elif tool == "Read" and re.search(SECRET_PATH, args.get("file_path", "")):
        refuse("Blocked: that file holds the API key or the Hugging Face token. Never read or print it.")


if __name__ == "__main__":
    main()
