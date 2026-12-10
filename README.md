# inkling-2-mini-m1-max

**The goal:** Inkling 2 Mini decoding on an M1 Max with 64 GB as fast as its
memory bandwidth and KV cache allow, with speculative decoding on, for agent
clients such as OpenCode and pi. [Production](docs/production.md#distance-to-the-goal)
states it in full and says how close the setup is.

These scripts turn the Mac into a model server that your other devices reach
over [Tailscale](https://tailscale.com) with an API key. It serves Inkling 2
Mini Uncensored on the Mac's GPU with
[mlx-serve](https://github.com/ddalcu/mlx-serve), which speaks the OpenAI,
Anthropic and Ollama APIs.

```
  laptop, phone, CI ──Tailscale──▶ tailscale serve :443 ──▶ mlx-serve 127.0.0.1:8000
                                   TLS, tailnet only        API key, model on the GPU
```

Against stock mlx-serve 26.11.4 serving the release on the same Mac
(medians, window stock1, 2026-12-01; [details](docs/production.md#speed)):

| | Stock | This repo, r5 |
|---|---|---|
| Decode | 38.2 tok/s | 54.7 (+43%) |
| Whole-file edits | 83 chars/s | 361 (4.4 times) |
| Reasoning, each at its default effort | 34.1 tok/s | 56.0 (+64%) |
| Four requests at once | 43.0 tok/s | 80.7 (1.9 times) |
| Switching between two long conversations | 338-412 s | 0.9-1.0 s |

Stock runs this model without speculative decoding; namp's patch turns it
on, and this repo's patch and flags add the rest. r6, on mlx-serve 26.12.2,
showed no speed change against r5 at a matched effort, three runs a
side, scored with pre-fix tools ([CHANGELOG.md](CHANGELOG.md)).

When you finish:

- mlx-serve runs in your login session as a LaunchAgent, restarted if it fails.
- The endpoint is reachable only from your tailnet, and only with the key.
  Screen Sharing and SSH refuse the local network.
- FileVault encrypts the disk, and `sudo sh scripts/verify.sh` checks all of
  it.

## What runs

Three pinned parts, each chosen by measurement on an M1 Max.
[Production](docs/production.md) lists each pin, flag and number.

- **mlx-serve** 26.12.2, built from source as upstream builds its releases,
  with namp's M1/M2 patch and this repo's on top ([`patches/`](patches)).
- **The model**, Thinking Machines'
  [Inkling 2 Mini](https://huggingface.co/thinkingmachines/Inkling-2-Mini)
  (*the release* below): 26.4B parameters, 3.4B active per token, text and
  images in. AtomicChat's
  [uncensoring](https://huggingface.co/AtomicChat/Inkling-2-Mini-Uncensored-GGUF)
  is merged in, at 8 bits around the release's own experts.
- **The draft model**, Inco's
  [DFlash 2](https://huggingface.co/incoai/Inkling-2-Mini-DFlash2). The model
  checks its proposed tokens several at a time, so the output stays exact.

A first turn reads its prompt at about 500 tokens a second, and follow-ups
start in under a second from the cache ([Speed](docs/production.md#speed)).
Other Macs are not measured.

## Requirements

| | |
|---|---|
| Mac | Apple Silicon with 64 GB, macOS 26.2 or later, an administrator account |
| Software | [Homebrew](https://brew.sh) in `/opt/homebrew`, Xcode 26.2 or later with its Metal toolchain, a [Tailscale](https://tailscale.com) account |
| Disk | About 43 GB: 20 GB for the release, 17 GB for the converted pack, 1 GB for the draft model, 5 GB for the build. You can delete the release after the conversion. A later mlx-serve update then downloads it again to reconvert |
| Time | About 10 minutes to build, plus the 20 GB download |

## Setup

Run every command from the repository's folder on the Mac. Each script
checks its own result, stops with the fix if something is wrong, and is safe
to run again. Steps 2, 4 and 6 set up the machine with deep-mountain's
`serve/`, which any model repo shares (`deep-mountain/serve/README.md`).

**If you are an agent:** run steps 1, 3 and 5 yourself. Give steps 2, 4, 6
and 7 to the user, with each command and what it should print, because they
need the admin console, a browser, System Settings or sudo. Run step 3 in the
background. If it stops, run it again, and it continues where it stopped.

### 1. Get the repository

```sh
git clone --recurse-submodules URL inkling-2-mini-m1-max
cd inkling-2-mini-m1-max
```

Use the URL from this repository's **Code** button for `URL`. To change a
setting, copy `config.env.example` to `config.env` and edit it. Each setting
there has a working default.

The machine's setup, the bench harness and the repository's checks live in
deep-mountain, a git submodule at `deep-mountain/` that
`--recurse-submodules` fetches. In a clone made without it, run
`git submodule update --init`.

### 2. Prepare the tailnet

In the [Tailscale admin console](https://login.tailscale.com/admin):

1. In **DNS**, turn on **MagicDNS** and **HTTPS Certificates**. Certificates
   are public, so the machine's tailnet name appears in Certificate
   Transparency logs.
2. In **Access controls**, paste
   `deep-mountain/serve/config/tailscale-policy.hujson` if the
   tailnet has no policy of its own. The file **replaces** the whole policy,
   so to keep rules you need, add only its grant. The grant lets each
   member's devices reach that member's other devices and nothing else. For
   a tagged server, follow the comment at the end of the file and set
   `LLM_TAG`.
3. In **Settings > Device management**, turn on **Device approval**.

### 3. Install

Install Xcode from the App Store if it is missing, and open it once. Then
fetch its Metal toolchain, which the MLX build needs:

```sh
xcodebuild -downloadComponent MetalToolchain
```

Optional: a Hugging Face **read** token lifts the rate limit on downloads.
Run this command, paste the token, then press Ctrl-D:

```sh
( umask 077; mkdir -p ~/.cache/huggingface && cat > ~/.cache/huggingface/token )
```

Then, as your normal user and not with sudo:

```sh
sh scripts/1-install.sh
```

The script installs `tailscale`, `cmake`, `webp` and `python@3.12` from
Homebrew, builds mlx-serve with both patches, downloads the release, the
adapter and the draft model, checks each against its pin, and converts the
pack. If the Tailscale app is installed, quit and remove it, because this
setup runs Homebrew's `tailscaled`.

### 4. Join the tailnet

```sh
sudo sh deep-mountain/serve/tailscale.sh
```

The script runs a root-owned `tailscaled` as a system daemon, so the tailnet
is up at boot, and makes your account Tailscale's operator, so step 5 needs
no sudo. The first time, it prints a login URL. Open it, log in, and approve
the machine on the admin console's **Machines** page. On the same page,
**disable key expiry** for the machine, or the endpoint drops off the
tailnet when the key expires. A `sudo brew services` tailscaled is replaced,
and the tailnet drops while it restarts.

### 5. Start the server

As yourself, not with sudo:

```sh
sh scripts/3-services.sh
```

The script generates the API key in `~/.config/llm-server/api-key`, installs
the LaunchAgent, waits about 14 s for the model to load, and publishes the
server with `tailscale serve`. Then it checks that a request with the key
gets 200 and one without it gets 401.

It prints what clients need:

- Endpoint: `https://<machine>.<tailnet>.ts.net/v1`, with `:PORT` after the
  name if you set `LLM_HTTPS_PORT`
- Model: `Inkling-2-Mini-Uncensored-8bit`
- Key: the file `~/.config/llm-server/api-key`

Save the key in your password manager now, so clients can copy it without
showing it ([client guide](docs/clients.md), step 2). To copy it over SSH
instead, turn on Remote Login (System Settings > General > Sharing) and add
your client's public key to `~/.ssh/authorized_keys`. Step 6 needs that key.

### 6. Harden

Turn on FileVault if it is off:

```sh
sudo fdesetup enable
```

Keep the recovery key it prints in your password manager. If it prints no
key, make a new one and check your copy:

```sh
sudo fdesetup changerecovery -personal
sudo fdesetup validaterecovery     # asks for the key, prints true
```

Turn on Screen Sharing, which is how you log in after a restart: System
Settings > General > Sharing > **Screen Sharing**. Allow only your account,
and turn off **VNC viewers may control screen with password**. Turn off each
sharing service you do not use, and AirPlay Receiver (General > AirDrop &
Handoff). If you use Screen Sharing over the local network, reconnect over
`<machine>.<tailnet>.ts.net` first, because the pf rules drop it. Then:

```sh
sudo sh deep-mountain/serve/harden.sh
```

The script limits Screen Sharing (port 5900) and Kerberos (port 88) to the
tailnet with pf rules that load at boot. If Remote Login is on, SSH accepts
keys only, from the tailnet only, and the script stops first if
`~/.ssh/authorized_keys` holds no key. It keeps the Mac awake on mains power.

**Laptops.** A closed lid sleeps the Mac, which stops serving. To serve with
the lid shut, set `LLM_DISABLE_SLEEP=yes` in `config.env` and run
`harden.sh` again. A watchdog then shuts the Mac down at 15% battery
(`LLM_BATTERY_SHUTDOWN_PCT`). This mode was tested on mains power only.

### 7. Verify

Log in on the Mac, because the server runs in your login session. Then:

```sh
sudo sh scripts/verify.sh
```

It checks the tailnet, the service, the key in both headers and a two-turn
answer, then runs `deep-mountain/serve/verify.sh` for `tailscaled`,
FileVault, SSH and pf, and exits non-zero on any failure.

### 8. Connect clients

Follow the [client guide](docs/clients.md) on each client device.

## Running it

| | |
|---|---|
| Status | `curl -s -o /dev/null -w '%{http_code}\n' 127.0.0.1:8000/health` prints 200 when the model is ready, 503 while it loads |
| Restart | `launchctl kickstart -k gui/$(id -u)/com.llmserver.mlx-serve` |
| Stop | `launchctl bootout gui/$(id -u)/com.llmserver.mlx-serve`. It starts again at your next login or `3-services.sh` |
| Log | `~/Library/Logs/llm-server/mlx-serve.log`. Nothing rotates it |
| LaunchAgent | `~/Library/LaunchAgents/com.llmserver.mlx-serve.plist`, rendered from `config/com.llmserver.mlx-serve.plist`. Change the template, then run `3-services.sh` |
| API key | `~/.config/llm-server/api-key` |
| Builds | `~/.mlx-serve/builds/<build>`, one for each tag and patch checksum, beside `src`, the converter's `venv`, `build.log` and `convert.log` |
| Model | `~/.mlx-serve/models/local/Inkling-2-Mini-Uncensored-8bit`, converted from `~/.mlx-serve/models/thinkingmachines/Inkling-2-Mini` |
| Console | The endpoint without `/v1`, such as `https://<machine>.<tailnet>.ts.net/`. It asks for the key |

**After a restart**, log in over Screen Sharing. The server answers about
14 s later. For a planned restart, use `sudo fdesetup authrestart`, which
unlocks FileVault once. After a crash or a power cut, FileVault waits for the
password at the Mac itself.

### Maintain the server

- **Tailscale:** run `brew upgrade tailscale`, then
  `sudo sh deep-mountain/serve/tailscale.sh`. The tailnet drops while it
  restarts.
- **HTTPS port:** set `LLM_HTTPS_PORT` (such as `8443`) and run
  `3-services.sh` again. Client URLs then carry the port.
- **Rotate the key:** delete `~/.config/llm-server/api-key`, run
  `3-services.sh` again, then update each client.
- **A new mlx-serve, model or patch:** follow
  [improving the setup](docs/improving.md).
- **Remove it:** `sudo sh scripts/uninstall.sh` removes the LaunchAgent and
  `tailscale serve`, then runs `deep-mountain/serve/uninstall.sh` for the
  hardening jobs, the pf rules and the SSH settings.
  It lists what it leaves on purpose: models, builds, the key, logs, Homebrew
  packages, Tailscale, power settings and FileVault.

### Go back to a release

Each release is a git tag listed in [CHANGELOG.md](CHANGELOG.md). To run an
earlier one:

```sh
git fetch --tags
git switch --detach r0
sh scripts/1-install.sh
sh scripts/3-services.sh
sudo sh scripts/verify.sh
```

A build still in `~/.mlx-serve/builds` is not built again. A pack whose pins
differ is converted again, from the release on disk or a 20 GB download. To
return, run `git switch main` and the same three commands.

## How it works

launchd runs mlx-serve from
[`config/com.llmserver.mlx-serve.plist`](config/com.llmserver.mlx-serve.plist)
in your login session, where macOS gives it the GPU
([Flags](docs/production.md#flags)). The LaunchAgent reads the key file into
`MLX_SERVE_API_KEY`, and refuses an empty key. mlx-serve listens on 127.0.0.1
only, so `tailscale serve` is the only way in, and asks loopback for the key
on every route except `/health` and CORS preflight. It does not check the
Host header, so a web page on this Mac can reach it with the key. Anything
that runs on the Mac as you can read the key.

## Troubleshooting

[Known issues](docs/production.md#known-issues) are in production.

| Symptom | Cause | Fix |
|---|---|---|
| `401` | The key is missing or wrong | Use the line in `~/.config/llm-server/api-key`. After you change the file, restart the server |
| `502` | mlx-serve is not running, usually because nobody logged in since a restart | Log in over Screen Sharing, then check the status |
| `503` `loading` | The model is still loading | Wait, then retry |
| `/health` answers `503` `gpu context lost` | The GPU failed under mlx-serve | Restart the server and read the log |
| Empty answers | The model used the client's whole output limit to think | Raise the client's output limit to 32,768 |
| `1-install.sh` stops at "no Metal compiler" | Xcode or its Metal toolchain is missing | Install Xcode, open it once, run `xcodebuild -downloadComponent MetalToolchain` |
| `1-install.sh` stops at a checksum | A download differs from its pin | Run it again. If it stops again, upstream changed the file. Find out why before you change the pin |
| "something else listens on port 8000" | Another server has the port | Stop the process the message names, then run `3-services.sh` again |
| `Bootstrap failed: 5: Input/output error` | A launchd job restarted too quickly | Run the script again. It waits and retries |
