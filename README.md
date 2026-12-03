<p align="center"><img src="dartglow/static/logo.svg" width="96" alt=""></p>

<h1 align="center">DartGlow</h1>

<p align="center">English | <a href="README.nl.md">Nederlands</a> | <a href="README.de.md">Deutsch</a></p>

**A light ring that follows your Autodarts game.** Green when it's your turn, yellow while you
pull your darts, blue for your opponent, and an animation for a 180, a bust or a won match.
Install it once on the computer that runs your Autodarts board (usually a Raspberry Pi); after that you set everything
up from your phone or computer.

<p align="center">
  <img src="docs/images/overview.png" width="49%" alt="Overview: “Your board is ready” with a status checklist">
  <img src="docs/images/effect-sheet.png" width="49%" alt="Choosing an animation, colors, speed and duration for a moment">
</p>

## What it does

- **Your turn, at a glance.** The ring shows whose turn it is and when to collect your darts.
- **Effects for the big moments.** 180, high finish, bust, game and match won, or any score you choose.
  DartGlow plays them itself, straight from your Autodarts game.
  Pick an animation, colors, speed and duration by tapping; no codes needed.
- **See every dart land.** Optional: your ring briefly dims and comes back on each dart.
- **A start-up animation** while the board starts, and lights off when that computer shuts down.
- **Recovers by itself** after Wi-Fi hiccups, Autodarts sign-in problems or a WLED restart.
- **A simple web page** on your phone or computer, in English, Nederlands or Deutsch.
- **Leaves Autodarts alone.** Your existing Autodarts installation and settings stay as they are.

## What you need

- The computer that runs **Autodarts**, for now with Linux: 64-bit Raspberry Pi OS, Debian 12/13,
  Ubuntu 24.04/26.04, Fedora 43–45 or Arch Linux ([details](#supported-systems)).
- A **WLED** light controller (for example an LED ring) on the same network.
- A phone or computer on the same Wi-Fi network.

## Install

Open a terminal on your Autodarts computer (for a Raspberry Pi usually through SSH) as your normal user, not as root.

**1. Download.**

```bash
sudo apt-get update && sudo apt-get install -y git ca-certificates
git clone --branch main --single-branch https://github.com/liambroersma/DartGlow.git "$HOME/dartglow"
```

On Fedora the first line is `sudo dnf install -y git`, on Arch `sudo pacman -S --needed git`.

**2. Install.**

```bash
bash "$HOME/dartglow/install.sh" --deps --download-official
```

The installer checks your system, installs what it needs, chooses standard settings and makes
everything start automatically when the computer starts. It may ask for your password once (sudo).

**3. Open the address it shows**, on your phone or computer:

```text
  DartGlow is ready.

  On your phone or computer (same network as this computer), open:
      http://raspberrypi.local:8089
  or  http://192.168.1.20:8089

  Your one-time pairing code:  K7RM-4QXP
```

That's the last terminal step for daily use.

## First setup (about two minutes)

1. **Pair.** Enter the pairing code and choose a password for the page. Your browser remembers you.
2. **Find your lights.** Tap *Search my network* and choose your WLED, or type its address.
3. **Your board.** DartGlow finds your Autodarts Board ID on the computer by itself; check it and continue.
   (Pasting it, or a link that contains it, also works.)
4. **Light test.** The ring lights up green for three seconds. *Yes, it works* saves and starts everything.

Colors, brightness, effects and timings start with standard values; change them whenever you like.

**Caller voice:** nothing to do. If no voice is installed yet, Darts-Caller downloads one by itself the
first time it starts. To hear the caller, open `https://<your-autodarts-computer>:8079` in a browser
(note the **https**) and press *Start*. Then follow the next step the overview shows (usually
*Sign in to Autodarts*).

## Everyday use

| Page | What you do there |
| --- | --- |
| **Overview** | See whether your board is ready and which caller voice plays. If something needs attention, it shows the one thing to do. Pause or start the lights. |
| **Lights** | Brightness, the color for *My turn*, *Pick up darts*, *Opponent*, *Offline* and *Calibration*, a turn color per player, and *Pulse on every dart*. |
| **Effects** | Tap a moment (180, bust, game won…) and choose an animation, colors, speed and length, or *No effect*. Add or remove your own scores and score ranges, effects for single darts (triple 20, bullseye) or three-dart combinations, and Cricket marks per turn. |
| **Settings** | WLED address, Board ID and LED count, and *More lights*: up to three extra WLED controllers (a second ring or a strip) with status colors only or with effects too, each moment optionally with its own effect there. Connection timing is tucked away under *Advanced*. |
| **Caller** | Choose one voice for every game or a different one each game, open the Caller page, play on this computer's speakers and choose their sound output, and manage the voices: see, remove, download official ones, upload your own pack as a .zip. |
| **Maintenance** | Updates, run a system check, go back to previous or standard settings, change password. |

*Test* shows a change on your board for three seconds and then restores your lighting, without
saving. When you are happy, one button — **Save & apply** — saves and activates it.

The language menu at the top switches between English, Nederlands and Deutsch.

<p align="center"><img src="docs/images/effects.png" width="70%" alt="Effects page: each moment with a live preview of its animation"></p>

### Pulse on every dart

Switch it on under *Lights*. When a dart lands during your turn, the ring briefly dims and comes
back, so you see the hit. *Strength* and *Speed* set how it feels; *Test pulse* shows it three times.
Your board's cameras also see the ring: if darts are missed while the pulse is on, make it more
subtle. The overview tells you whether your board reports single darts.

## If something doesn't work

- **The page doesn't open.** Use the address with numbers (the second one the installer showed).
  Make sure your phone is on the same network as your Autodarts computer, not on mobile data.
- **Lost the pairing code or the address.** On your Autodarts computer: `~/.local/bin/dartglow web`
- **Forgot your password.** On your Autodarts computer: `~/.local/bin/dartglow reset-password`, then pair again.
- **Lights not responding.** Check the ring has power and Wi-Fi, then *Settings → Search for WLED*.
- **Still stuck?** *Maintenance → Run system check* explains what is not working.

## Update

**Easiest:** in the web app, *Maintenance → Check for updates → Install update*. It shows what changes
first, and *Go back to the previous version* is there if an update causes problems.

In the terminal instead:

On your Autodarts computer, look at what changed first, then apply it:

```bash
git -C "$HOME/dartglow" fetch origin main &&
git -C "$HOME/dartglow" diff HEAD..origin/main
```

```bash
git -C "$HOME/dartglow" merge --ff-only origin/main &&
bash "$HOME/dartglow/install.sh" --download-official
```

Your settings, password and voice pack are kept. Add `--deps` if dependencies changed.

## Credits

DartGlow is an independent project. It is not made or endorsed by Autodarts, WLED or the maker of
Darts-Caller. It works together with:

- [Autodarts](https://autodarts.io), which recognizes your darts.
- [Darts-Caller](https://github.com/Peschi90/darts-caller) by Peschi90 (originally lbormann), which
  signs your board in to Autodarts and announces your game.
- [WLED](https://kno.wled.ge), which runs on your light controller.

DartGlow downloads the official Darts-Caller release during installation and does not include or
change it. It has not published a license, so its own terms apply; see
[upstream versions and usage rights](docs/UPSTREAM.md). Voice packs are downloaded by Darts-Caller
itself.

Earlier versions used [Darts-WLED](https://github.com/Peschi90/darts-wled) by Peschi90 (originally
lbormann) for the effects. DartGlow now plays them itself, with its own code; the effect-code format
and the standard effects come from Darts-WLED and its community profiles, especially the one by
Tullaris.

---

## Technical details

### Name

Everything is called DartGlow: the `dartglow` command, the `dartglow-*` services and the folders
`~/.config/dartglow` and `~/.local/share/dartglow`. Installations from before the rename (named
`autodarts-wled` / `awled-*`) are moved automatically at their next update; the old folder names then
link to the new ones, so a rollback to an older version keeps working. The Python package is called
`dartglow` too (`awled` up to version 0.9.0). DartGlow is an independent project, not made by or affiliated with Autodarts.

### Security

- The web page is for your **home network only**. It is protected by your password; the pairing
  code works once. Wrong guesses are slowed down. Browsers stay signed in for 90 days.
- It uses plain HTTP inside your network, like most home devices. Do not forward port 8089 on your
  router or expose it to the internet; use a VPN to your home network if you need remote access.
- Only password and session hashes are stored, in `~/.config/dartglow/web-access.json`.
- The Autodarts device sign-in page (port 8079) belongs to Darts-Caller and is separate.

### Terminal menu

`~/.local/bin/dartglow` opens a menu for headless or advanced use: quick setup (1),
diagnostics (2), preview (3), start/stop (4/5), start at boot + shutdown (6), Autodarts sign-in
help (7), restore previous settings (8), roll back the software (9), uninstall (10), import
voice pack (11), web address and pairing code (12) and every setting (13).
Shortcuts: `dartglow setup`, `dartglow web`, `dartglow reset-password`.

### Supported systems

| System | Versions | Packages through | Tested |
|---|---|---|---|
| Raspberry Pi OS (64-bit) | 12, 13 | apt | On the owner's Raspberry Pi (13) |
| Debian | 12, 13 | apt | Installer and tests in a container; full install in WSL |
| Ubuntu | 24.04, 26.04 | apt | Installer and tests in a container |
| Fedora | 43, 44, 45 | dnf | Installer and tests in a container |
| Arch Linux | current | pacman | Installer and tests in a container |
| Windows (preview) | 10, 11 | setup program | Installed and started on the owner's PC; see [Windows](docs/WINDOWS.md) |

All need systemd, Python 3.11+ and a 64-bit processor (arm64 or amd64). Other systems, Ubuntu 22.04
(Python 3.10) and 32-bit Raspberry Pi OS are refused with a message that says why. "In a container"
means dependency installation and the automated tests; the services themselves have only run on
Debian and Raspberry Pi OS so far. Windows runs as a preview next to Autodarts Desktop, installed
with a setup program, with a tray icon and *Start and stop with Autodarts*: see
[DartGlow on Windows](docs/WINDOWS.md). WSL is a test environment only.
`--deps` installs Python, aiohttp, requests, certificates, curl and audio libraries with your
system's package manager; the list lives in `dartglow/platforms.py`.
`--download-official` downloads the pinned official Darts-Caller release and checks its SHA256 and
architecture. Read [upstream versions and usage rights](docs/UPSTREAM.md).

The installer enables *linger* for your user (services start at boot without a login) and installs
`dartglow-poweroff.service`, which switches WLED off at shutdown. Uninstall (menu 10, type **REMOVE**)
removes the services and menu and keeps settings, releases, media and tokens.

### Effects under the hood

DartGlow follows your match through Autodarts (with the sign-in Darts-Caller manages) and plays each
moment's effect on WLED itself; no other effects program runs. Effects are stored as short codes in
the format Darts-WLED introduced, so existing settings keep working: a WLED animation name, colors,
and options `s` (speed), `i` (intensity), `p` (palette) and `d` (seconds), separated by `|`, for
example `blink|red1|d5`, or `off` for no effect. Presets you saved in the WLED app can be picked by
name (stored as `ps|3`); random choices between several codes still work through *Advanced: effect code*.

The dart pulse is done by the status proxy: it watches the local board's dart count during your own
turn and briefly lowers WLED brightness with a transition; color and running effect stay unchanged.

### Status colors and behavior

Priority: offline/stopped → orange; calibration → purple; opponent during takeout → blue;
own takeout → yellow; own normal turn → green. The start-up animation blocks score effects;
score effects play only during your own turn, as in the original V3.1. Score effects are for X01;
bust, leg won and match won follow the match.

### Documentation

- [Roadmap: planned features, Windows and more Linux systems](docs/ROADMAP.md) and
  [issues](https://github.com/liambroersma/DartGlow/issues)
- [DartGlow on Windows (preview)](docs/WINDOWS.md)
- [Web app, effects, dart pulse and access](docs/WEB-SETUP.md)
- [Operations, migration and recovery](docs/OPERATIONS.md)
- [Architecture](docs/ARCHITECTURE.md) and [source provenance](docs/PROVENANCE.md)
- [Upstream versions and distribution rights](docs/UPSTREAM.md)
- [Tests and unverified hardware scenarios](docs/TESTING.md)
- [Example settings](examples/config.example.json)

Run the tests with `python3 -m unittest discover -s tests -v`. GitHub Actions also runs a browser
test of the web app against a simulated board. Neither replaces testing on real Pi/WLED hardware.

### License and contributing

DartGlow's own code is open source under the [MIT License](LICENSE), © 2026 Liam Broersma. This
covers DartGlow only: Autodarts, Darts-Caller, WLED and voice packs have their own terms, and
DartGlow does not include any of them (see [upstream versions and usage rights](docs/UPSTREAM.md)).
Ideas and fixes are welcome; see [CONTRIBUTING](CONTRIBUTING.md), and report security problems
privately as described in [SECURITY](SECURITY.md).
