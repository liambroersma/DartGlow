# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

Product name: **DartGlow**, also for the command (`dartglow`), services (`dartglow-caller`,
`dartglow-lights`, `dartglow-signin`, `dartglow-web`, `dartglow-poweroff`) and folders
(`~/.config/dartglow`, `~/.local/share/dartglow`) and the Python package (`dartglow`; releases up to
0.9.0 called it `awled`, so `linux.package_of()` picks the package a rollback target runs, and the
shutdown unit falls back to `awled.runtime`).
`linux.migrate_home()` moves pre-rename installs (`autodarts-wled`, `awled-*`) and leaves links at the
old folder names; `LEGACY_NAMES`/`LEGACY_MARKER` keep old units recognisable, and a rollback to a
pre-rename release writes the old names back (`units(..., legacy_names=True)`).

A Linux-only (Debian/Raspberry Pi OS 12-13, Ubuntu 24.04/26.04, Fedora, Arch — list in
`dartglow/platforms.py`; arm64/amd64, systemd, Python 3.11+) integration
manager that runs the upstream Darts-Caller binary (Autodarts sign-in and voice) next to the owner's "FINAL V3.1"
status proxy, auth watchdog, boot animation and shutdown behavior. A Windows preview runs from
source (issue #1, `docs/WINDOWS.md`; installer and web updates still to come); CI runs the unit tests
on windows-latest too. Pure stdlib plus
`aiohttp`/`requests` (installed via apt on the Pi) — no pip packaging, no build step.

## Commands

```bash
python -m unittest discover -s tests -v                 # full suite (CI: Python 3.11 and 3.13)
python -m unittest tests.test_core -v                   # one module
python -m unittest tests.test_core.ConfigTests.test_rgb # one test
python -m compileall -q dartglow                          # CI compile check
bash -n install.sh && shellcheck install.sh             # CI shell checks
python scripts/test_web_browser.py                      # Playwright smoke test of web UI (needs playwright==1.56.0 + chromium); screenshots go to test-artifacts/
python scripts/fake_wled.py                             # pretend WLED (port 80) for testing More lights
python scripts/test_distros.py                          # Docker: deps + tests per supported distribution
```

`tests/test_lifecycle_linux.py` is skipped off Linux. On the Pi, the user-facing entry point is
`~/.local/bin/dartglow` (runs `dartglow.cli`; subcommands `setup`, `web`, `reset-password`,
`diagnostics`). Write files with LF endings (`.gitattributes` enforces `eol=lf`); on Windows,
Python's `write_text` produces CRLF.

## Architecture

Runtime flow: Darts-Caller only signs in to Autodarts (`~/.config/darts-caller/tokens.json`)
and provides the voice. The light service (`proxy.py`, unit `dartglow-lights`) reads the local board
state (:3180) and the Autodarts cloud match state (WebSocket, HTTP fallback) with that sign-in,
decides status colors, plays effects itself (`engine.py`) over WLED's WebSocket, and drives boot
animation, heartbeat and recovery. Darts-WLED is no longer used (see `docs/UPSTREAM.md`).

- `config.py` — single source of truth: `DEFAULT` schema, strict `validate()`, atomic `save()`,
  `load(ready=True)` (requires WLED IP + Board UUID), the WLED HTTP helper `wled()`, and LED
  autodetection. Settings live at `~/.config/dartglow/config.json`; data/releases under
  `~/.local/share/dartglow` (`ROOT`).
- `proxy.py` — the original V3.1 proxy with targeted changes (see `docs/PROVENANCE.md`). It loads
  config and reads `/proc/.../boot_id` **at import time**, so it cannot be imported in tests;
  `tests/test_core.py` extracts selected functions via `ast` instead. Keep testable logic in
  top-level pure functions.
- `auth.py` — 401 watchdog (two 401s with the same token, monotonic cooldown) restarting Caller.
- `runtime.py` — builds upstream argument arrays (`arguments(kind, c)`) and `execv`s pinned
  binaries from `ROOT/current/bin/<name>/`; never via a shell.
- `system.py` — the platform layer. Shared code (web, cli, auth, runtime, updates, proxy…) reaches
  the OS only through it: parts running/start/stop/preview pause, Caller restart, change lock,
  boot id, clock check, runtime dir, upstream program name/exec, update jobs, `installer()`.
  Everything not Windows uses `linux.py`; on Windows these ask the supervisor. `tests/test_system.py` fails if shared code calls systemctl, /proc
  or `linux.` directly; tests switch platforms by patching `system.WINDOWS`.
- `supervisor.py` (Windows) — one process started at sign-in (Run key): runs web/lights/caller as
  children in job objects, restarts them, sign-in timer, follows Autodarts (`follow_autodarts`,
  port 3180), tray icon (ctypes, no extra packages), lights off at shutdown/sleep. Its `Supervisor`
  class has no Windows calls and is tested with fake children. Control over 127.0.0.1 + key in
  `supervisor.json`. `windows.py` installs (same folders as Linux because Store Python virtualizes
  AppData; the current release is named in `current.txt`, read via `system.current_release()`, because
  processes started by the setup program don't follow junctions; Darts-Caller pinned as
  `windows-amd64` in `upstream.lock.json`). `scripts/build_windows.py` builds the Inno Setup installer
  from `packaging/windows/` (embeddable Python + hash-pinned wheels; parts start via a `-c` bootstrap
  because its `._pth` ignores PYTHONPATH). `packaging/windows/shell/DartGlow.cs` is the Windows
  window (C# 5, WebView2, built with .NET Framework's csc): it only shows the web app, so features
  belong in the shared code, never in the shell.
- `linux.py` — systemd user units (`UNITS`), content-addressed releases with `current` symlink
  switching, rollback, uninstall, poweroff system unit, and pinned downloads verified against
  `upstream.lock.json` (SHA256 + ELF arch). `install.sh` only does distro/arch checks and apt deps,
  then `exec python3 -m dartglow.linux install`.
- `cli.py` — numbered terminal menu, diagnostics, and `preview()` (validates payload first, stops
  active services, shows effect 3s, restores WLED state and services in `finally`).
- `web.py` + `static/` — home-network web app (`dartglow-web` user service, `0.0.0.0:8089`, kept
  out of `UNITS` so it runs while lights are stopped). Public actions `session/pair/login`;
  everything else needs the session cookie and goes through `perform()` under one gate +
  `linux.locked()`. Saves use a config-hash `revision` to reject stale writes (`Conflict`);
  `apply` = save + `linux.start()`. `friendly()` maps exceptions to user-facing text (only
  `ValueError` messages are shown verbatim). Host allowlist (IPs, hostname, `.local`) blocks
  DNS rebinding. The UI is plain JS with no build step; the CSP forbids inline scripts/styles.
- `access.py` — pairing code, scrypt password, hashed session tokens in `web-access.json`.
- `extras.py` — pure helpers for extra WLED controllers (`extra_wled`); the proxy mirrors status
  colors, boot states and effects to them over HTTP, never delaying the main one. `own_effect()`
  gives a controller's effect for a moment: the main one unless `own` overrides it (`off` = none).
- `discover.py` — WLED search over the Pi's private /24 and the Pi's own web addresses.
- `media.py` — terminal import of user-supplied Caller voice packs; refuses occupied destinations.
- `audio.py` — sound outputs from `/proc/asound`; the Caller is started with `ALSA_CARD` for the
  chosen one (`caller_output`), only while that card is present.
- `voices.py` — web app caller voices: list/remove, one-time download request (`voice-download.json`,
  consumed by `runtime`), and zip upload (`/api/voice_upload`, streamed raw body, strict unpacking).

The config schema is strict (`set(c) == set(DEFAULT)`). A new setting must also be listed in
`config.ADDED_KEYS` so `load()` fills it in for older files. What the Caller says lives in
`caller_calls` (allowed values in `config.CALLS`, arguments in `runtime.calls_arguments`, UI from
`CALLS` in `app.js`); `migrate()` fills in its subkeys, so a new one only needs a default. Rollback writes the previous release's
settings file back byte for byte (`write_raw`), because older code rejects unknown keys. Store
unrelated state (like web access) in separate files.

Web UI text: English strings are the translation keys. Static text uses `data-t` in
`index.html`; dynamic text goes through `t()` in `app.js`; NL/DE live in `static/i18n.js`.
Server messages are translated client-side by exact English text, so changing a message in
Python means updating its key in `i18n.js` too. `pulse.py` holds the dart-pulse logic shared by
the proxy and the preview. `static/ring.js` simulates a 24-LED ring per WLED effect for previews;
add an entry there when adding an animation to `ANIMS` in `app.js`. `engine.py` is DartGlow's
effect engine (Autodarts match state → moments → WLED state; the proxy feeds it from
`publish_match` via `match_hooks`). Darts-Caller's socket needs an undocumented auth token, so
don't connect to it or extract Darts-WLED's token. Never copy Darts-Caller/Darts-WLED code (no
license); implement from documented behavior. Effect codes keep Darts-WLED's format; `off` means
"no effect". `linux.LEGACY_EFFECTS_UNIT` exists only to retire, uninstall or (on rollback)
restore the old Darts-WLED service; `config.REMOVED_KEYS` drops obsolete settings on load.

## Invariants to preserve

- Behavior of the V3.1 proxy (takeout fix, status priority, DNS without caching, effect filtering
  during own turn only) is intentional; changes must be targeted and documented in `docs/PROVENANCE.md`.
- Schema-1 color keys stay Dutch (`GROEN`, `GEEL`, `BLAUW`, `ORANJE`, `PAARS`) for compatibility
  with installed configs/rollback; English appears only via display labels (`color_label`/`color_key`).
  UI text and messages are English.
- Settings and arguments are never evaluated as shell; all subprocess calls use argument lists.
  Validation is strict (IPv4, UUID, bounded ints/RGB, known color/effect keys only).
- Never bundle or commit upstream binaries, media, tokens, real Board IDs/IPs or config files.
  Upstream versions are pinned in `upstream.lock.json` (see `docs/UPSTREAM.md`); no license grants
  redistribution.
- Uninstall/update must only touch files carrying the `MARKER` header and keep settings, releases,
  media and tokens.
- `README.md` and `README.nl.md` are kept in sync; hardware-verified vs. unverified status is
  tracked in `docs/TESTING.md` — don't claim hardware verification that CI (mocked) can't provide.
