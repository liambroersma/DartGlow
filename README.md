# Autodarts WLED — FINAL V3.1 integration manager

English | [Nederlands](README.nl.md)

**Release candidate tested on a Raspberry Pi running Debian 13 arm64 with WLED.**
Preserves the original FINAL V3.1 takeout fix, boot animation, DNS/auth recovery,
watchdog and shutdown behavior. Existing Autodarts programs, settings and services
are left intact. Menus, diagnostics and integration script messages use English.

## Features

- Automatic takeout and the manual opponent-switch fix; local status colors.
- Cloud WebSocket with HTTP fallback, DNS recovery without DNS caching, reconnect.
- Lighthouse boot animation (Meteor fallback), heartbeat and separate shutdown service.
- Auth watchdog: two HTTP 401 responses with the same token before restarting Caller,
  with a cooldown; network failures do not trigger authentication restarts.
- Setup menu: WLED IPv4 address, Board UUID, LED autodetection or override, RGB colors,
  brightness, boot and score/event animations, timers, diagnostics and temporary preview.
- Pinned official downloads with SHA256 and ELF architecture checks; isolated services,
  versioned releases, updates, rollback and uninstall that preserves user data.

## Requirements

Debian 12/13 or 64-bit Raspberry Pi OS, systemd and Python 3.11+.
Supported architectures: arm64 and amd64. Other distributions and armv7 are rejected.
There is no Windows runtime or installer. WSL is a Linux test environment only.

You need a working Autodarts installation and a WLED controller. The installer installs
integration dependencies, not Autodarts itself. A valid user-provided Caller voice pack
is required even without local audio. Media is not bundled or downloaded automatically.
Read [upstream versions and usage rights](docs/UPSTREAM.md) before installation.

## Install directly from GitHub

Run these commands **on the Pi**, as the regular user who will run the integration.
No Windows-to-Pi file copy is needed. Do not run the installer as root.
If you already have the original V3.1 services, follow [migration](docs/OPERATIONS.md)
first. If this integration is already installed, follow [update](#update) instead.

### Private repository (current)

Only accounts granted access can download this repository. Install GitHub CLI and sign
in using its browser/device flow; do not put a token in a URL or paste it into a script.

```bash
sudo apt-get update && sudo apt-get install -y git gh ca-certificates
gh auth login --hostname github.com --git-protocol https --web
```

Then download and install:

```bash
gh repo clone liambroersma/autodarts_wled "$HOME/autodarts-wled-source" -- --branch main --single-branch &&
bash "$HOME/autodarts-wled-source/install.sh" --deps --download-official
```

The clone refuses to overwrite an existing nonempty directory. GitHub CLI stores its
login using the available credential store; on a headless Pi it may fall back to a file.
See the official [login](https://cli.github.com/manual/gh_auth_login) and
[clone](https://cli.github.com/manual/gh_repo_clone) documentation.

### Public repository (only after it is made public)

No GitHub account or login will be needed:

```bash
sudo apt-get update && sudo apt-get install -y git ca-certificates &&
git clone --branch main --single-branch https://github.com/liambroersma/autodarts_wled.git "$HOME/autodarts-wled-source" &&
bash "$HOME/autodarts-wled-source/install.sh" --deps --download-official
```

These commands download the project first and then execute its installer. They do not
pipe an incomplete network response into a shell. `main` selects the current project
revision; the upstream binaries remain pinned in `upstream.lock.json`. For reproducible
installation, review and check out a specific full commit SHA before running `install.sh`.
No automatic updates are enabled.

### Existing local project / ZIP

From the extracted project directory:

```bash
bash install.sh --deps --download-official
```

`--deps` installs Python, aiohttp, requests, certificates, curl and required audio libraries
through apt. Without it, missing dependencies cause a clear failure. Sudo is used for
system packages and the optional boot/shutdown setup, not to run the integration.

## Set up and test

Prefer a browser? **[Open Web setup](docs/WEB-SETUP.md)** for a color wheel, RGB/hex
controls, per-event test buttons, all configuration fields, LED detection and diagnostics.
It shares settings with the terminal menu and runs temporarily through an SSH tunnel.

```bash
~/.local/bin/autodarts-wled
```

1. Select **1 — Setup / all settings**. Enter WLED IP and Board UUID. Set `led_count` to
   `0` for autodetection, or a positive value to override it.
2. Select **11 — Import caller media** for your existing voice-pack directory and optional
   media-shared directory. Source files are preserved; an occupied destination is rejected.
3. Select **4 — Start/restart**. For a new login, open `https://<PI-IP>:8079` on your own
   network and follow the official Autodarts device login. Verify that a local self-signed
   certificate belongs to your Pi. Do not share tokens or temporary login codes.
4. Select **2 — Diagnostics**, then **3 — Preview/test**. Preview temporarily stops active
   integration services, shows the effect for three seconds, and restores WLED and services.
5. Select **6 — Enable startup without login + shutdown** to enable user linger and the
   separate poweroff service. This step requires sudo.
6. Complete the [hardware acceptance checks](docs/TESTING.md).

After editing settings, select Start/restart. The proxy listens only on `127.0.0.1:8088`.
Caller uses port 8079; keep it on your local network. Tokens remain under
`~/.config/darts-caller/tokens.json` and are managed by Caller.

## Colors and animations

Status priority: offline/stopped → orange; calibration → purple; opponent during takeout
→ blue; own takeout → yellow; own normal turn → green. Boot mode blocks score effects;
normal score effects are forwarded only during your own turn, as in V3.1.

The menu includes scores 0, 26, 100–139, 140–179 and 180, high finish, bust, game won and
match won. You can add effects for individual scores 0–180. Darts-WLED effect examples:
`rainbow|d6` and `blink|red1`. Complex upstream effect expressions require an actual game;
the preview reports this limitation. Upstream determines effect availability and priority
between overlapping score rules. Existing configuration keys remain compatible; the UI
shows English color names.

## Update

For the GitHub clone above, first review the new changes:

```bash
git -C "$HOME/autodarts-wled-source" fetch origin main &&
git -C "$HOME/autodarts-wled-source" diff HEAD..origin/main
```

Then apply the reviewed version:

```bash
git -C "$HOME/autodarts-wled-source" merge --ff-only origin/main &&
bash "$HOME/autodarts-wled-source/install.sh" --download-official
```

Use a clean checkout. Git refuses conflicting local edits or divergent history; do not
force-reset local work. Updates preserve settings and restart only previously active
integration services. Add `--deps` before `--download-official` if dependencies changed.

## Rollback and uninstall

Select **9** to roll back software and settings to the previous update checkpoint.
Select **10 — Uninstall**, then type **REMOVE** to remove integration services and menu.
Settings, releases, media and tokens are retained; Autodarts and shared apt packages stay
installed. An active shutdown service turns WLED off when stopped. Linger is preserved
because other services may use it. See [operations](docs/OPERATIONS.md) for recovery commands.

## Documentation and validation

- [Operations, migration and recovery](docs/OPERATIONS.md)
- [Web setup and color/effect testing](docs/WEB-SETUP.md)
- [Architecture](docs/ARCHITECTURE.md) and [source provenance](docs/PROVENANCE.md)
- [Upstream versions and distribution rights](docs/UPSTREAM.md)
- [Tests and unverified hardware scenarios](docs/TESTING.md)
- [Local test report](docs/LOCAL-TEST-REPORT.md) and [WSL testing](docs/WSL-TESTING.md)
- [Example settings](examples/config.example.json)

Run `python3 -m unittest discover -s tests -v`. GitHub Actions checks Python 3.11 and 3.13,
compilation, shell syntax and ShellCheck. The initial private upload passed both CI jobs.
CI uses mocked services/network and does not replace Pi/WLED hardware acceptance.

## Publication and licensing

The repository is private. Making it public requires separate owner approval and a license
choice for the integration code. No upstream redistribution rights are granted. Personal
Board IDs, addresses, tokens, private backups, upstream binaries and media are not included.
