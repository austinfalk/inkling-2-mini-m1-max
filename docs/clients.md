# Connecting a client

How to use the server from an agent client, OpenCode or pi. Another Linux or
macOS machine reaches the server over Tailscale; the server itself uses the
local address ([on the server](#on-the-server-itself)). Do the steps in
order, step 3 for OpenCode and step 4 for pi, and run each check before the
next. Written for OpenCode 2.3.2 and pi 1.7.0. pi's server setup was
followed against mlx-serve on 2026-12-02.

**If you are an agent:** do one step at a time and run its check. If a check
fails, or a command, flag or config key is missing from the installed
version's docs or `--help`, stop and tell the user. Never print the key, put
it on a command line, or write it anywhere but the file in step 2. Give
anything that needs `sudo` or a GUI to the user.
When a client misbehaves with the server, check the client's and
mlx-serve's docs and issues. Never rewrite requests or put a proxy in
between: wait for a release, or carry the fix in this repo's mlx-serve patch.

## What you need

- The server set up and verified ([README](../README.md), steps 1-7).
- A Tailscale login that the tailnet policy grants, by default the server's.
- A way to read the key on the server, `~/.config/llm-server/api-key`: a
  password manager's CLI, or SSH over the tailnet.

Below, `ENDPOINT` is the `Endpoint` line that `3-services.sh` printed,
without the trailing `/v1`: `https://<machine>.<tailnet>.ts.net`, with
`:PORT` if the server sets `LLM_HTTPS_PORT`. Use the full name, not the short
one `tailscale status` shows, or TLS fails. Replace `ENDPOINT` in the config
in steps 3 and 4, and in a shell run `export ENDPOINT=https://...` once.

## 1. Tailscale

Install [Tailscale](https://tailscale.com/download), log in with the account
the policy grants, and approve the device in the admin console.

**Check:**

```sh
tailscale status            # lists the server
tailscale ping <machine>    # "via <address>" is direct, "via DERP" relayed
```

## 2. The key

Every client reads the key from `~/.config/llm-server/api-key`. The file
holds the key alone with **no trailing newline**, which OpenCode would send.
Write it from a command, so the key never reaches a command line or history:

```sh
mkdir -p ~/.config/llm-server && chmod 700 ~/.config/llm-server
```

From 1Password, if you saved the key there (README, step 5), with your own
vault, item and field names:

```sh
( umask 077; op read --no-newline "op://<vault>/<item>/<field>" > ~/.config/llm-server/api-key.new ) \
  && mv ~/.config/llm-server/api-key.new ~/.config/llm-server/api-key
```

Or over SSH from the server, which needs Remote Login and your key on the
server (README, step 5):

```sh
( umask 077; ssh <machine> 'tr -d "\n" < ~/.config/llm-server/api-key' > ~/.config/llm-server/api-key.new ) \
  && mv ~/.config/llm-server/api-key.new ~/.config/llm-server/api-key
```

The `.new` file keeps the old key if the command fails. When the server's
key changes, run the command again, then `opencode service restart`, because
OpenCode's background server keeps the key it read.

**Check:**

```sh
printf 'header = "Authorization: Bearer %s"\n' "$(cat ~/.config/llm-server/api-key)" \
  | curl -sf -K - "$ENDPOINT/v1/models" | grep -o -E '"(id|context_length)": *("[^"]*"|[0-9]+)' | head -2
curl -s -o /dev/null -w '%{http_code}\n' "$ENDPOINT/v1/models"
```

The first command prints `"id":"Inkling-2-Mini-Uncensored-8bit"` and
`"context_length":262144`. The second prints `401`.

## 3. OpenCode

Install OpenCode 2 from [its docs](https://opencode.ai/docs). Put this in
`~/.config/opencode/opencode.json`, and keep any other keys already in the
file. OpenCode reads the key file itself.

```json
{
  "$schema": "https://opencode.ai/config.json",
  "model": "tailnet/Inkling-2-Mini-Uncensored-8bit",
  "providers": {
    "tailnet": {
      "name": "LLM server",
      "package": "@opencode/ai/providers/openai-compatible",
      "settings": {
        "baseURL": "ENDPOINT/v1",
        "apiKey": "{file:~/.config/llm-server/api-key}",
        "chunkTimeout": 3600000
      },
      "models": {
        "Inkling-2-Mini-Uncensored-8bit": {
          "name": "Inkling 2 Mini Uncensored",
          "capabilities": {
            "reasoning": {"supported": true, "effort": ["none", "minimal", "low", "medium", "high", "xhigh", "max"]}
          },
          "limit": {"context": 262144, "input": 229376, "output": 32768}
        }
      }
    }
  },
  "agents": {
    "title": {"model": "tailnet/Inkling-2-Mini-Uncensored-8bit"},
    "summary": {"model": "tailnet/Inkling-2-Mini-Uncensored-8bit"},
    "compaction": {"model": "tailnet/Inkling-2-Mini-Uncensored-8bit"}
  },
  "permissions": [
    {"action": "edit", "resource": "*", "effect": "ask"},
    {"action": "webfetch", "resource": "*", "effect": "ask"},
    {"action": "websearch", "resource": "*", "effect": "ask"},
    {"action": "external_directory", "resource": "*", "effect": "ask"},
    {"action": "shell", "resource": "*", "effect": "ask"},
    {"action": "shell", "resource": "git status", "effect": "allow"},
    {"action": "shell", "resource": "git status *", "effect": "allow"},
    {"action": "shell", "resource": "git diff", "effect": "allow"},
    {"action": "shell", "resource": "git diff *", "effect": "allow"},
    {"action": "shell", "resource": "ls", "effect": "allow"},
    {"action": "shell", "resource": "ls *", "effect": "allow"}
  ]
}
```

If a package manager installed OpenCode (Homebrew, mise), add
`"update": "disable"`, so OpenCode leaves updates to the package manager.

Why each setting is there:

- **One model ID everywhere**, helpers included: the `Model` line that
  `3-services.sh` printed. mlx-serve answers an unknown name with its one
  model instead of an error, so a wrong ID goes unnoticed.
- **No sampling settings.** mlx-serve applies the model's own defaults.
- `limit`: `context` is the server's window, which `/v1/models` reports as
  `context_length`, and `input` is that window less the output limit. The
  output limit counts thinking, so a reply cut off while thinking comes back
  empty (mlx-serve's
  [reasoning notes](https://github.com/ddalcu/mlx-serve/blob/v26.11.4/docs/reasoning-protocols.md)).
- `agents`: OpenCode's docs do not say which model the hidden `title`,
  `summary` and `compaction` agents use, so the config pins each one.
- `capabilities.reasoning` gives a variant for each effort word in Inkling's
  template, sent as `reasoning_effort`. With no variant chosen, OpenCode
  sends none, and the server thinks at the template's default, `high`. r4
  and earlier thought at the level of `none`
  ([reasoning effort](findings.md#reasoning-effort)). For a quicker answer,
  press **Ctrl+T** in the TUI, or run
  `opencode run --model tailnet/Inkling-2-Mini-Uncensored-8bit#medium`.
- `chunkTimeout`: OpenCode gives up on a stream after 15 minutes without a
  chunk, and a cold prompt near the limit takes about 20 minutes to read.
  Whether OpenCode counts mlx-serve's 5 s keepalive as a chunk is not
  checked, so the timeout is 60 minutes.
- `permissions`: by default OpenCode edits, runs commands, fetches, searches
  and reads outside the project without asking. These rules ask, except for
  a few read-only commands. The last matching rule wins, so `*` comes first.

**Check:**

```sh
opencode models --standalone | grep '^tailnet/'    # tailnet/Inkling-2-Mini-Uncensored-8bit
```

`opencode debug config --standalone` shows how OpenCode read the file.
Without `--standalone`, a background `opencode serve` keeps its old config.

## 4. pi

Install pi with Homebrew (`brew install pi-coding-agent`). Put this in
`~/.pi/agent/models.json`. pi runs the `apiKey` command at each request, so
the key stays in its file.

```json
{
  "$schema": "https://pi.dev/schemas/models.schema.json",
  "providers": {
    "tailnet": {
      "name": "LLM server",
      "baseUrl": "ENDPOINT/v1",
      "api": "openai-completions",
      "apiKey": "!cat ~/.config/llm-server/api-key",
      "compat": {
        "thinkingFormat": "openai",
        "supportsReasoningEffort": true,
        "maxTokensField": "max_tokens"
      },
      "models": [
        {
          "id": "Inkling-2-Mini-Uncensored-8bit",
          "name": "Inkling 2 Mini Uncensored",
          "reasoning": true,
          "input": ["text", "image"],
          "contextWindow": 262144,
          "maxTokens": 32768,
          "thinkingLevelMap": {
            "off": "none", "minimal": "minimal", "low": "low", "medium": "medium",
            "high": "high", "xhigh": "xhigh", "max": "max"
          }
        }
      ]
    }
  }
}
```

And this in `~/.pi/agent/settings.json`:

```json
{
  "defaultProvider": "tailnet",
  "defaultModel": "Inkling-2-Mini-Uncensored-8bit",
  "defaultThinkingLevel": "high",
  "enabledModels": ["tailnet/*"],
  "selfUpdateCommand": ["brew", "upgrade", "pi-coding-agent"]
}
```

Why each setting is there:

- `compat`: pi guesses these from the URL and knows only hosted services.
  With them, pi sends `reasoning_effort`, and `--thinking off` reaches the
  server as `thinking=false`.
- `thinkingLevelMap` maps each of pi's levels to the effort word of the same
  name, and `off` to `none`. pi offers `xhigh` and `max` only when the map
  names them.
- `defaultThinkingLevel` `high`: pi's own default is `medium`. `high` is the
  template's default, the effort OpenCode gets when it sends none.
- `enabledModels`: pi starts with and cycles through only this server's
  model. pi lists a hosted provider only once it has that provider's
  credentials, so it offers no hosted models by default.
- `selfUpdateCommand`: `pi update` upgrades through Homebrew.
- Homebrew's `pi-coding-agent` depends on `node` and links it over a linked
  `node@N`. pi runs on its own `node` either way, so relink yours after the
  install if you need it.

**Check:**

```sh
pi --list-models    # tailnet  Inkling-2-Mini-Uncensored-8bit  262.1K  32.8K  yes  yes
```

Several pi workers can share the server. In one informal trial on
2026-12-02, outside a bench window, two workers each decoded at 35 to
40 tok/s while both ran, against 50 to 75 alone. The drafter stayed on,
and each worker's prompt stayed cached.

## 5. Check a session

Run a first turn, a follow-up and a tool call in a scratch folder. For
OpenCode:

```sh
cd "$(mktemp -d)" && printf 'blue heron\n' > note.txt
opencode run --standalone "Reply with the single word OK."
opencode run --standalone -c "Now reply with the single word YES."
opencode run --standalone "Read note.txt with your tool and reply with its contents only."
```

For pi:

```sh
cd "$(mktemp -d)" && printf 'blue heron\n' > note.txt
pi -p "Reply with the single word OK." </dev/null
pi -c -p "Now reply with the single word YES." </dev/null
pi -p "Read note.txt with your tool and reply with its contents only." </dev/null
```

The replies are `OK`, `YES` and `blue heron`. `opencode run` exits 0 even
after an error, so read each reply. In print mode pi reads piped standard
input to its end, so without `</dev/null` it waits forever under a script or
an agent's shell. The follow-up starts sooner than the first turn, because
the server caches the conversation.
`scripts/check-client.sh`, one command for these checks, is *(not yet)*.

## Keep sessions fast

- A new session, a changed system prompt or tool set, or an edit more than
  about 2,000 tokens back makes the server read the prompt again
  ([known issues](production.md#known-issues)). Keep sessions going, and turn
  off MCP servers that a session does not need.
- Requests share the GPU, so each agent slows while another runs.

## Other clients

Any OpenAI client (chat completions or Responses) works with the key, the
model ID and the base URL `ENDPOINT/v1`. A Messages client or an Ollama
client takes `ENDPOINT`. Set an output limit of about 32,768 tokens and long
timeouts. The model takes text and images, and returns text, tool calls and
JSON to a schema (`response_format`); `/v1/models` lists these as
`capabilities` and `input_modalities`.

## On the server itself

A client on the server uses `http://127.0.0.1:8000/v1` and the same key
file, because the server asks for the key from the Mac too. Skip steps 1 and
2. For OpenCode, use the provider ID `local` instead of `tailnet` everywhere,
and set `baseURL` to that address. Add these `policies`, so OpenCode offers
only this model and never its hosted free models:

```json
"policies": [
  {"action": "provider.use", "resource": "*", "effect": "deny"},
  {"action": "provider.use", "resource": "local", "effect": "allow"}
]
```

For pi, use the provider ID `local` instead of `tailnet` in both files, and
set `baseUrl` to that address. `defaultProvider` is `local`, and
`enabledModels` is `["local/*"]`. pi needs no rule like OpenCode's
`policies`. With no other credentials, `pi --list-models` lists only
`local`.
