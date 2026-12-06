# Changelog

## Unreleased

- The Python package is now called `dartglow` instead of `awled`, like everything else. Updating
  from 0.9.0 has to be done once in the terminal (the web app's *Install update* of 0.9.0 still
  starts the old package name): `git -C "$HOME/dartglow" pull --ff-only` and then
  `bash "$HOME/dartglow/install.sh" --download-official`. The installer replaces the shutdown unit
  (sudo), which now works with either package name, so going back to 0.9.0 keeps switching the
  lights off. Browsers sign in once again (the session cookie has the new name too).
- Groundwork for Windows ([#1](https://github.com/liambroersma/DartGlow/issues/1)): the web app,
  menu, sign-in check, updates and light service now reach the operating system only through one
  module (`dartglow/system.py`), so a change to DartGlow is made once for every platform. Nothing
  changes on Linux. The tests also run on Windows.
- Windows preview ([docs/WINDOWS.md](docs/WINDOWS.md)): DartGlow starts when you sign in, with a
  tray icon, and runs the web app, lights and Darts-Caller (`darts-caller.exe`, pinned and checked
  like on Linux). *Start and stop with Autodarts* (on by default) runs the lights and the Caller only
  while Autodarts runs on this computer and switches the lights off when you close it; the lights
  also go off when Windows shuts down, signs out or sleeps. Install with
  `DartGlow-Setup-<version>.exe` (attached to the release): a normal per-user setup program with its
  own Python, so no Python, PowerShell or administrator rights are needed. It downloads the pinned
  Darts-Caller at the end, opens DartGlow and appears under *Apps* to uninstall; settings stay.
  Updates from the web app follow.
  The setup program installs the DartGlow program (`DartGlow.exe`): the tray icon, the Start menu and
  the end of the setup open DartGlow in it, signed in, instead of in Edge's app mode, which did not
  open on computers that send Edge to another browser (such as MSEdgeRedirect or EdgeDeflector). It
  shows the same web app with Windows' WebView2, so every setting and the guided first setup are the
  same as on Linux; other sites open in the standard browser.
  The tray ring is green while the lights run and red while they are stopped; clicking it opens
  DartGlow in its own window, signed in on this computer by a one-time link (60 seconds, accepted
  only from this computer itself).
  Forgot the password? Right-click the tray ring and choose *Reset password…*: as
  `reset-password` on Linux, it forgets the password and signs out every browser, and DartGlow
  opens with a new pairing code. The sign-in page says so on Windows.
- The *Caller* tab says what the caller announces, in plain words and groups: each dart (points, field
  or a sound effect) and the turn total, player names, bot opponents, possible checkouts (how often,
  and only for you), crowd sounds, a stage-style announcer and support for blind players, each with a
  short explanation; the volume on the computer's speakers; and for a different voice each game:
  every match or every leg, the language and female or male. They are Darts-Caller's start options
  and take effect after Save & apply. Standard: each dart and player names not called, bot
  opponents called, a possible checkout once per turn for every player, no crowd sounds. Playing on
  the computer's own speakers stays off until you switch it on.
- The *Caller* tab has a *Web caller* card: *Show the web caller* opens Darts-Caller's own page
  inside DartGlow (press *Start* in it), so a tablet or laptop next to the board needs only one
  page. Nothing plays until you open it; *Close the web caller* removes it again. It keeps playing
  while you use the other tabs. The web app's page rules allow only that one page
  (`frame-src https://<same address>:8079`); the Windows window accepts its certificate.
- New logo: the green ring of the Windows tray icon, now everywhere: the web app (also as the browser
  tab's icon), the READMEs, `DartGlow.exe`, the setup program and the Start menu. The icon file has
  sizes from 16 to 256 pixels, so it stays sharp at every display scale.
- The setup's board step has a *Find my board* button and says that Autodarts must be running on this
  computer to find it, so you can start Autodarts and search again without going back a step.
- *Open sign-in page* (and *Choose voice*) wait until the Caller's page answers, showing that it is
  opening, instead of failing while the Caller is still starting. While you sign in, DartGlow watches
  for it and shows *Signed in to Autodarts*. In the DartGlow window on Windows the sign-in page opens
  as a DartGlow window on top of the main one, without a certificate warning, and closes by itself
  once you are signed in.

## 0.9.0 beta — first public release

- DartGlow is open source under the MIT License. Install with a plain `git clone`; no GitHub sign-in
  is needed any more. `SECURITY.md` explains how to report security problems privately, and
  `CONTRIBUTING.md` how to help.
- Removed the one-off helper that retired the owner's original V3.1 integration
  (`scripts/legacy_migration.py`) and the internal test reports; `docs/TESTING.md` keeps the results.
- The web app has a *Caller* tab: the voice, the computer's speakers and their sound output, and the
  installed voices, which were under *Maintenance* before. *Pause lights* and *Start lights* moved
  to the *Overview*, whose status now names the caller voice that plays. On the *Effects* tab a
  moment that plays its own effect on an extra controller is marked. On phones the tabs show in two
  rows.
- Own effects per extra WLED controller (*Settings → More lights*): a controller that plays effects
  follows the main lights, except the moments you give their own effect or *No effect* there. A
  moment that is off on the main lights can still play on an extra controller.
- *Sound output* under *Play on this computer's speakers*: choose the headphone jack, HDMI or a USB
  speaker from the sound cards the computer has. The Caller starts with `ALSA_CARD` set to it; no
  sound settings are changed. A Raspberry Pi without a screen often plays to HDMI by default, which
  needed a hand-written `~/.asoundrc` before. An unplugged choice falls back to the standard output.
- Choose one caller voice for every game under the *Caller* tab (Darts-Caller `-C`,
  random caller off). Before, a new match picked a random voice again, even after you switched it on
  the Caller page. *Choose the voice* is now *Open the Caller page*.
- *Play on this computer's speakers* under the *Caller* tab: the caller also plays
  through the Autodarts computer's own audio output (Darts-Caller `-LPB 1`); off by default
  (liambroersma/DartGlow#9).
- Caller voices in the web app (the *Caller* tab): see and remove installed voices,
  download 1–5 official voices in a chosen language once, upload your own voice pack as a .zip, and
  open the Caller page to choose one. The random voice is now picked from every installed voice, not
  only English ones (liambroersma/DartGlow#10).
- More Linux: besides Debian and Raspberry Pi OS, the installer supports Ubuntu 24.04/26.04,
  Fedora 43–45 and Arch Linux, installing dependencies with apt, dnf or pacman. Other systems are
  refused with a message that says why (liambroersma/DartGlow#2).
- More lights: up to three extra WLED controllers (*Settings → More lights*), for example a second
  ring or a light strip. Each shows the status colors and the start-up animation and, if you choose,
  the effects and dart pulse too; all switch off at shutdown (liambroersma/DartGlow#7). Test buttons
  show on them as well, and a status color is sent to them once instead of several times after a
  restart.
- Updating an installation from before the rename no longer stops with "unit not loaded".
- Everything renamed to DartGlow: command `dartglow`, services `dartglow-*` (caller, lights, signin,
  web, poweroff) and folders `~/.config/dartglow` and `~/.local/share/dartglow`. The first update moves
  existing installations and leaves links at the old folder names; a rollback to an older release gets
  the old names back.
- The Board ID is found automatically from the Autodarts board software on the same computer (setup,
  *Settings → Find my board* and the terminal quick setup); pasting still works
  (liambroersma/DartGlow#11).
- Updates and going back to the previous version from the web app (*Maintenance → Updates*);
  part of liambroersma/DartGlow#10. Existing installations update once in the terminal first.
- Cricket: effects per number of marks in one turn; fields, combinations and wins already play in
  every game mode (liambroersma/DartGlow#5).
- Player colors match names regardless of capitals (Autodarts shows names in capitals). WLED
  presets, own score ranges, a triple 20 effect and a player color were confirmed on the board.
- A "my turn" color per player for several players on one board (liambroersma/DartGlow#8).
- Effects for single darts (triple 20, bullseye, outer bull, miss, any field) and for combinations of
  three darts in one turn (liambroersma/DartGlow#3).
- Own score ranges (for example 60–99) next to the standard ranges; exact scores win, and the
  narrowest overlapping range plays (liambroersma/DartGlow#4).
- WLED presets and playlists can be chosen by name in the effect sheet (liambroersma/DartGlow#6).
- Repository renamed to `liambroersma/DartGlow`; clone commands, links and service descriptions
  updated. Roadmap added (docs/ROADMAP.md) with matching GitHub issues.
- The *Caller voice* setting is removed. Darts-Caller downloads one voice only while none is installed
  (`-DL 1`), and never on later restarts (`-DL 0`), so the media folder no longer grows. The voice
  plays in a browser on `https://<computer>:8079`.
- **Darts-WLED removed.** DartGlow plays all effects itself from the Autodarts match state. The
  installer no longer downloads Darts-WLED; updates remove its old service. The engine switch is gone
  (the old `effects_engine` setting is dropped on load). Credits keep Darts-WLED for the effect-code
  format and the community profiles the standard effects are based on.
- DartGlow's own effects now read the Autodarts match state instead of Darts-Caller's socket, which
  rejects clients without an undocumented auth token. `python3-socketio` is no longer needed.
- Updates reuse the installed Darts-Caller/Darts-WLED files when their SHA256 matches the pinned
  version, so unchanged upstream releases are not downloaded again. Temporary GitHub download
  errors (5xx, 408, 429, 618 "jwt:expired", timeouts) are retried up to three times.
- Optional own effect engine (*Settings → Who plays the effects → DartGlow*): an independent
  implementation that listens to Darts-Caller and plays effects without Darts-WLED, keeping status
  colors, dart pulse and boot animation. Default stays Darts-WLED until confirmed on hardware.
  Needs `python3-socketio` (`install.sh --deps`). The system check lists received Caller events.
- Web server reads small refused requests before answering (fixes intermittent test resets on Windows).
- The start-up animation has its own color (Effects → Start-up animation → Color).
- Darts-Caller downloads a voice by itself on new installations (*Settings → Caller voice*, with
  language); importing your own pack is optional. Existing settings keep manual import.
- Credits corrected: the standard effects are partly based on the Darts-WLED community profiles
  (especially Tullaris), not entirely DartGlow's own choices.
- Web app and installer speak of "your Autodarts computer" instead of the Pi, and show its name.
- Credits for Autodarts, Darts-Caller, Darts-WLED and WLED in the web app (Maintenance → About
  DartGlow) and the READMEs, with a clear statement that DartGlow is independent.
- Standard *My turn* color is now DartGlow green `#2FD36B` for new installations and
  *Use standard colors*; existing settings are not changed.
- New product name **DartGlow** in the web app, installer output, menu and README; technical names
  (command, services, folders) are unchanged.
- New look: neutral dark design with dartboard-green light and a red/green ring logo.
- Animation previews are simulated LED rings that move like the real WLED effect, colors and speed.
- Any moment can be set to *No effect* (`off`); extra scores can still be removed.
- Settings regrouped: standard effect length on the Effects tab, high-finish threshold in the high
  finish sheet, start-up intensity in the start-up sheet; Advanced keeps only connection timing.

## Unreleased — effects in plain language, dart pulse, languages

- Effect sheet: friendly animation names with animated ring previews, color chips, speed and
  duration choices; the Darts-WLED code moves to *Advanced*. Preview supports `s`, `i`, `p`, `d`,
  more colors and presets.
- Optional *Pulse on every dart*: a short brightness dip of the ring when a dart lands during your
  turn, with strength, speed and a test button. Off by default.
- Web app in English (default), Nederlands and Deutsch.
- New settings `dart_pulse`, `dart_pulse_depth`, `dart_pulse_ms`; older settings files are filled in
  on load. Rollback restores the previous release's settings file byte for byte.
- README in English, Dutch and German with new screenshots.

## Unreleased — home-network web app

- The web app is now a permanent `awled-web` service on port 8089, reachable from phones and
  PCs on the home network. No SSH tunnel or session link needed.
- Access: one-time pairing code from the installer, owner password, 90-day remembered browsers,
  throttled guessing, password change/reset (`autodarts-wled reset-password`).
- First-setup wizard: WLED network search, Board ID paste (links accepted), guided light test.
- Dashboard with Overview (status + one next action), Lights, Effects, Settings, Maintenance.
- One Save & apply button; previous/standard settings load into the editor first.
- Friendlier error messages; phone-friendly layout.
- Installer enables the web app, start at boot (linger) and the shutdown service, and ends with
  the address and pairing code.
- Terminal quick setup asks only for WLED (with network search) and Board ID; every setting
  remains available as option 13. Shutdown no longer needs a configured WLED to proceed.
- README rewritten: functional introduction first, technical details later; Dutch README matches.

## Unreleased — local web setup

- Temporary loopback web setup via an SSH tunnel and random session capability.
- Color wheel, accessible sliders, RGB/hex input, draft preview and all configuration fields.
- LED detection, WLED effect suggestions, per-event tests, diagnostics and service controls.
- Previous-settings backup, stale-write rejection and serialized operations.
- HTTP security tests and a simulated-board Chromium smoke test with screenshot artifacts.
- Per-dart pulse remains a planned feature; no placeholder toggle changes runtime behavior.

## Unreleased — English interface and GitHub installation

- English default README, documentation, menu prompts, diagnostics and integration logs.
- Separate Dutch README with links to the English documentation.
- English color labels and preview input, preserving existing schema-1 configuration keys.
- Direct GitHub installation and update instructions, with authenticated private-repository
  access and a separate public route for a future public release.
- Documented successful initial GitHub CI and remaining hardware acceptance gaps.

## 3.1.0 — release candidate

- Imported the actual FINAL V3.1 proxy/auth watchdog and removed personal settings.
- Added validated configuration, setup menu, diagnostics and preview recovery.
- Isolated Linux services, pinned official release downloads, update and rollback.
- Ownership-aware uninstall preserves settings and files when stopping services fails.
- Added regression tests, CI, reversible legacy migration and protected media import.
- Fixed missing official WLED manifest and original executable asset naming after Pi testing.
- Basic Pi board/takeout/boot/shutdown behavior confirmed; see docs/TESTING.md for limits.
- No native Windows support.
