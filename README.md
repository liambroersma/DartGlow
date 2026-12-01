# Autodarts WLED

English | [Nederlands](README.nl.md)

**A light ring that follows your darts game.** Green when it's your turn, yellow while you
pull your darts, blue for your opponent, and an animation for a 180, a bust or a won match.
Install it once on the Raspberry Pi of your Autodarts board; after that you set everything
up from your phone or computer.

![Overview page: "Your board is ready" with a status checklist](docs/images/overview.png)

## What it does

- **Your turn, at a glance.** The ring shows whose turn it is and when to collect your darts.
- **Effects for the big moments.** 180, high finish, bust, game and match won, or any score you choose.
- **A start-up animation** while the board starts, and lights off when the Pi shuts down.
- **Recovers by itself** after Wi-Fi hiccups, Autodarts sign-in problems or a WLED restart.
- **A simple web page** to pick colors with a color wheel, test effects on your board and check status.
- **Leaves Autodarts alone.** Your existing Autodarts installation and settings stay as they are.

## What you need

- A Raspberry Pi (or other computer) running **Autodarts**, with 64-bit Raspberry Pi OS or Debian 12/13.
- A **WLED** light controller (for example an LED ring) on the same network.
- A **Darts-Caller voice pack** (sound files). It is not included; you import your own once.
- A phone or computer on the same Wi-Fi network.

## Install

Open a terminal on the Pi (for example through SSH) as your normal user, not as root.

**1. Download.** While this repository is private you sign in to GitHub once:

```bash
sudo apt-get update && sudo apt-get install -y git gh ca-certificates
gh auth login --hostname github.com --git-protocol https --web
gh repo clone liambroersma/autodarts_wled "$HOME/autodarts-wled-source" -- --branch main --single-branch
```

**2. Install.**

```bash
bash "$HOME/autodarts-wled-source/install.sh" --deps --download-official
```

The installer checks your system, installs what it needs, chooses standard settings and makes
everything start automatically when the Pi starts. It may ask for your password once (sudo).

**3. Open the address it shows**, on your phone or computer:

```text
  On your phone or computer (same Wi-Fi as the Pi), open:
      http://raspberrypi.local:8089
  or  http://192.168.1.20:8089

  Your one-time pairing code:  K7RM-4QXP
```

That's the last terminal step for daily use.

## First setup (about two minutes)

1. **Pair.** Enter the pairing code and choose a password for the page. Your browser remembers you.
2. **Find your lights.** Tap *Search my network* and choose your WLED, or type its address.
3. **Your board.** Paste your Autodarts Board ID (a link that contains it also works).
4. **Light test.** The ring lights up green for three seconds. *Yes, it works* saves and starts everything.

Colors, brightness, effects and timings start with standard values; change them whenever you like.

**Voice pack (once):** if the overview says a voice pack is missing, run
`~/.local/bin/autodarts-wled` on the Pi and choose **11** to import your voice-pack folder.
Then open the overview again and follow the next step it shows (usually *Sign in to Autodarts*).

## Everyday use

| Page | What you do there |
| --- | --- |
| **Overview** | See whether your board is ready. If something needs attention, it shows the one thing to do. |
| **Lights** | Brightness, and the color for *My turn*, *Pick up darts*, *Opponent*, *Offline* and *Calibration*. |
| **Effects** | Animations per score or event, plus the start-up animation. Every item has a *Test* button. |
| **Settings** | WLED address, Board ID and LED count. Timing and recovery are tucked away under *Advanced*. |
| **Maintenance** | Pause or start the lights, run a system check, go back to previous or standard settings, change password. |

*Test* shows a change on your board for three seconds and then restores your lighting, without
saving. When you are happy, one button — **Save & apply** — saves and activates it.

## If something doesn't work

- **The page doesn't open.** Use the address with numbers (the second one the installer showed).
  Make sure your phone is on the same Wi-Fi as the Pi, not on mobile data.
- **Lost the pairing code or the address.** On the Pi: `~/.local/bin/autodarts-wled web`
- **Forgot your password.** On the Pi: `~/.local/bin/autodarts-wled reset-password`, then pair again.
- **Lights not responding.** Check the ring has power and Wi-Fi, then *Settings → Search for WLED*.
- **Still stuck?** *Maintenance → Run system check* explains what is not working.

## Update

On the Pi, look at what changed first, then apply it:

```bash
git -C "$HOME/autodarts-wled-source" fetch origin main &&
git -C "$HOME/autodarts-wled-source" diff HEAD..origin/main
```

```bash
git -C "$HOME/autodarts-wled-source" merge --ff-only origin/main &&
bash "$HOME/autodarts-wled-source/install.sh" --download-official
```

Your settings, password and voice pack are kept. Add `--deps` if dependencies changed.

---

## Technical details

### Security

- The web page is for your **home network only**. It is protected by your password; the pairing
  code works once. Wrong guesses are slowed down. Browsers stay signed in for 90 days.
- It uses plain HTTP inside your network, like most home devices. Do not forward port 8089 on your
  router or expose it to the internet; use a VPN to your home network if you need remote access.
- Only password and session hashes are stored, in `~/.config/autodarts-wled/web-access.json`.
- The Autodarts device sign-in page (port 8079) belongs to Darts-Caller and is separate.

### Terminal menu

`~/.local/bin/autodarts-wled` opens a menu for headless or advanced use: quick setup (1),
diagnostics (2), preview (3), start/stop (4/5), start at boot + shutdown (6), Autodarts sign-in
help (7), restore previous settings (8), roll back the software (9), uninstall (10), import
voice pack (11), web address and pairing code (12) and every setting (13).
Shortcuts: `autodarts-wled setup`, `autodarts-wled web`, `autodarts-wled reset-password`.

### Requirements in detail

Debian 12/13 or 64-bit Raspberry Pi OS, systemd and Python 3.11+, on arm64 or amd64. Other
distributions and armv7 are rejected. There is no Windows version yet; WSL is a test environment only.
`--deps` installs Python, aiohttp, requests, certificates, curl and audio libraries through apt.
`--download-official` downloads the pinned official Darts-Caller and Darts-WLED releases and checks
their SHA256 and architecture. Read [upstream versions and usage rights](docs/UPSTREAM.md).
If you still run the original V3.1 services, follow the [migration](docs/OPERATIONS.md) first.

The installer enables *linger* for your user (services start at boot without a login) and installs
`awled-poweroff.service`, which switches WLED off at shutdown. Uninstall (menu 10, type **REMOVE**)
removes the services and menu and keeps settings, releases, media and tokens.

### Status colors and behavior

Priority: offline/stopped → orange; calibration → purple; opponent during takeout → blue;
own takeout → yellow; own normal turn → green. The start-up animation blocks score effects;
score effects play only during your own turn, as in the original V3.1. Effects use Darts-WLED
syntax such as `rainbow|d6` and `blink|red1`; complex expressions can only be fully tested in a game.

### Documentation

- [Web app and access](docs/WEB-SETUP.md)
- [Operations, migration and recovery](docs/OPERATIONS.md)
- [Architecture](docs/ARCHITECTURE.md) and [source provenance](docs/PROVENANCE.md)
- [Upstream versions and distribution rights](docs/UPSTREAM.md)
- [Tests and unverified hardware scenarios](docs/TESTING.md),
  [local test report](docs/LOCAL-TEST-REPORT.md) and [WSL testing](docs/WSL-TESTING.md)
- [Example settings](examples/config.example.json)

Run the tests with `python3 -m unittest discover -s tests -v`. GitHub Actions also runs a browser
test of the web app against a simulated board. Neither replaces testing on real Pi/WLED hardware.

### Publication and licensing

The repository is private. Making it public requires separate owner approval and a license
choice for the integration code. No upstream redistribution rights are granted. Personal
Board IDs, addresses, tokens, private backups, upstream binaries and media are not included.
