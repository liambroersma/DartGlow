# Test status

## Raspberry Pi: confirmed by the owner

Platform: Debian 13, aarch64. The owner supplied terminal output and physical observations;
this is not a guarantee for every Pi/WLED combination.

- 56 regression tests passed without skips (0.416s).
- Private recovery backup created; SHA256 checked on Windows.
- Legacy integration retired while the existing Autodarts user service remained running.
- Dependency installation and official arm64 downloads completed.
- WLED reachable; LED override 153; local Autodarts reachable; token file present.
- After media/manifest fixes: Caller, proxy, effects and auth timer active.
- Media and media-shared imported while preserving their original files.
- Purple boot animation transitioned to green; board operation confirmed.
- Startup without login and shutdown enabled with menu option 6.
- Normal reboot: lights off, boot animation, green, working board.
- Manual switch to opponent during takeout and back to own turn: V3.1 fix confirmed.

The reboot was requested without an intervening SSH login. The visible sequence was
confirmed; absence of an SSH login was not separately recorded.

## Debian amd64 in WSL

- Earlier suites of 42 and 43 tests passed; the later 56-test suite was tested on the Pi.
- Dependency installation and official binary downloads succeeded.
- Reinstall preserved release and configuration hash.
- Uninstall, repeated uninstall and reinstall preserved data and restored owned units/menu.
- Update to a source copy containing a test file changed the release; rollback restored it.
  Configuration hash stayed unchanged and services remained loaded/inactive.
- Both binaries started with --help; the menu opened.

These lifecycle checks used inactive services. They do not prove operation under load or
with an installed shutdown unit. WSL is not native Windows support.

## Other Linux distributions in containers

`python scripts/test_distros.py` (Docker, amd64) installed the dependencies with the system's own
package manager, found the audio libraries Darts-Caller needs and ran the full unit test suite
(168 tests, including the Linux-only ones) on Debian 12 and 13, Ubuntu 24.04 and 26.04, Fedora 43,
44 and 45 and Arch Linux. Ubuntu 22.04 was refused with its reason. On Arch and Ubuntu,
`install.sh --deps` as a regular user with sudo installed Python and everything else on a bare
image, then stopped with a clear message because containers do not run systemd. Not covered: the
services, the Darts-Caller download and boot/shutdown on those systems, and arm64 outside
Raspberry Pi OS.

## Automated tests and GitHub Actions

Tests cover settings migration, dart-pulse logic, effect-code previews, web access (pairing, password, sessions, throttling, host/origin checks),
Save & apply, WLED search filtering, status priority/takeout, repeated 401/token comparison/cooldown, settings,
mocked LED autodetection and overrides, upstream arguments, manifests/hashes/architecture,
failures before activation, Linux release switching, mocked preview recovery, uninstall
ownership/stop failures, legacy migration and protected media import.

The first GitHub upload passed Python 3.11 and 3.13 jobs, compilation, shell syntax
and ShellCheck: [run 46547668641](https://github.com/liambroersma/DartGlow/actions/runs/46547668641).
Systemd/network are mostly mocked. Later changes require their own CI results; a prior
passing run is not proof of a later revision.

## Startup faults found and fixed

The first real startup failed because Caller media and the official WLED manifest were
missing. Fixes: protected media import, separate component directories, original executable
asset names and architecture-specific manifest downloads with pinned SHA256. Caller had
created favoured.txt and banned.txt in the otherwise empty destination; those directories
were privately preserved before importing media. The import function rejects occupied
destinations and does not automatically move/replace them. A --help smoke test was not
sufficient to prove runtime operation; the corrected build worked on the tested Pi.

## Clean installation: confirmed by the owner

On the Pi, after uninstalling and moving settings, data, voice packs and the Autodarts sign-in
aside, a fresh clone of `liambroersma/DartGlow` was installed with `install.sh --deps
--download-official`. The owner reported that it works: installer, pairing code, first setup in
the browser, a fresh Autodarts device login, Darts-Caller downloading a voice by itself (no
imported media) and normal play.

## Rename to DartGlow: confirmed by the owner

On the Pi, updating an installation from before the rename moved `~/.config/autodarts-wled` and
`~/.local/share/autodarts-wled` to their `dartglow` names and left links at the old names. The first
attempt stopped with "unit not loaded" (stopping `dartglow-*` units that did not exist yet); after
that fix, installing again with sudo for `dartglow-poweroff` and starting the lights from the web app
worked, with settings, password, voice and Autodarts sign-in kept.

## Windows preview

On the owner's Windows 11 PC (Python 3.12 from the Microsoft Store): Autodarts Desktop runs as
`autodarts-desktop.exe`, listens on port 3180 and answers `/api/state` like the Pi's board service.
`python -m dartglow.windows install --download-official` downloaded and verified `darts-caller.exe`,
added the start entry and started the supervisor; the web app answered on port 8089 and a second
install replaced the running supervisor. With a real board and WLED, the light service connected
to the Autodarts cloud, followed a live match (takeout yellow, own turn green) and the Caller ran;
diagnostics showed WLED, Autodarts, the sign-in and both parts working. Two faults found there and
fixed: Python's OpenSSL refused the Autodarts API's valid certificate because of an expired one in
the Windows store (the proxy now uses certifi's list on Windows), and a Caller program left running
outside its job object made every new Caller stop at once (the supervisor now stops such programs
from DartGlow's own folder). The supervisor's scheduling (Autodarts following,
restarts, preview hold, sign-in timer, shutdown) is covered by unit tests with simulated processes,
which also run on Linux. The owner then confirmed that closing and opening Autodarts
stops and starts the lights and the Caller, and that the tray menu works. Not yet confirmed: lights
off at shutdown, sign-out and sleep, the firewall prompt, and a
python.org Python.

The setup program (`DartGlow-Setup-0.9.0.exe`, built locally with Inno Setup 6.7.3) installed over
the earlier source install on the same PC, silently: it verified the installed `darts-caller.exe`,
started the supervisor with its own embeddable Python, the web app answered and the lights went
green with no match; old releases were pruned to two. Found and fixed there: the first build's
supervisor could not import DartGlow, because programs started by the setup program do not follow
the `current` directory junction (now `current.txt`). The owner then installed it through the wizard and
confirmed the tray ring following Autodarts, play, the web app and the Caller's sound. Clicking the
ring opened nothing on that PC: MSEdgeRedirect sends every start of `msedge.exe` to the standard
browser, dropping app mode. The window is now `DartGlow.exe` with WebView2; installed silently over
the previous version, the Start-menu entry opened it signed in (checked through WebView2's debugging
port), and opening it again brought the same window forward instead of a second one. The owner confirmed the
window works. Darts-Caller's sign-in page then opened in a separate window and failed once while
the Caller was starting (Windows asked about its network access); the button now waits for the
page, which opened as a DartGlow window without a certificate warning and closed once the sign-in
was seen (checked through WebView2's debugging port). The owner signed in to Autodarts through it at the
same time and confirmed it works. The *Web caller* in the *Caller* tab (Darts-Caller's page in a frame
inside the DartGlow window) was confirmed by the owner too. Not yet confirmed: uninstalling from *Apps*, and *Reset password…* in the tray menu (covered by a
unit test of the menu choice).

## Not separately confirmed on hardware

- **Caller voices in the web app.** Listing, removing, the one-time download request, the zip checks
  (unsafe paths, links, size limits, no overwrite) and the upload over HTTP are covered by unit and
  browser tests. On the Pi the owner reported that requesting a download from the web app worked
  and that the voice could then be chosen on the Caller page, and later that an uploaded voice pack of
  their own works. Not yet separately confirmed: `-RL 0` picking from all voices, and
  sound from the computer's own speakers with *Play on this computer's speakers* on (the owner later
  reported that the switch works on a Pi 4B with its 3.5 mm output),
  and a voice chosen for every game staying through a new match (the owner later confirmed this on
  the Pi, also when a second player joined). *Sound output* (`ALSA_CARD` for the Caller) is covered
  by unit and browser tests with a simulated `/proc/asound`. On the Pi the owner heard the caller on
  the headphone jack with *Headphones* chosen, but also with HDMI chosen, while a hand-written
  `~/.asoundrc` for the headphone jack was still in place; so the choice itself is not yet confirmed.
  Not tested on a desktop with PipeWire.

- **More lights (extra WLED controllers).** Settings, status overview, shutdown, test buttons and
  the web editor are covered by unit and browser tests. With `scripts/fake_wled.py` on a PC in the
  same network, the owner saw the Pi send the status colors to the extra controller and change
  them during a game; after an update, a test button showed on it and its earlier color came back.
  Later the owner saw the effects arrive there during a game too. The dart pulse, restoring after a
  controller comes back, own effects per controller (unit and browser tests only) and a real second
  WLED with LEDs are not yet confirmed.
  Without a second controller, `scripts/fake_wled.py` pretends to be one: run
  `python scripts/fake_wled.py` on a computer in the same network (port 80; sudo on Linux, allow
  the firewall on Windows), add that computer's address under *Settings -> More lights* and play.
  It prints every color, effect, pulse and switch-off DartGlow sends. That checks the whole path
  from DartGlow to a controller, but not real LEDs.

- **Rename to DartGlow names, partly.** Moving running or enabled services from their `awled-*`
  names to `dartglow-*` (the owner had uninstalled the services before the successful run) and
  rolling back to a pre-rename release are covered by mocked tests only.

- The home-network web app (awled-web service, pairing, sign-in, first-setup wizard, WLED
  network search, Save & apply, overview status) on a physical Pi. Browser CI uses a simulated
  board and cannot prove hardware behavior. The earlier SSH-tunnel web setup with color wheel
  and draft previews was used successfully by the owner.
- Installer enabling linger and the shutdown unit automatically on an update of an existing Pi.
- `<hostname>.local` resolution from phones/PCs (depends on mDNS on the Pi and the client).
- **Updates from the web app.** Confirmed on the Pi: *Check for updates* reached the
  repository (then private, with the owner's GitHub sign-in), and *Install update* installed a new version through
  the transient `awled-update.service`, with the web app restarting and reloading. Not yet run:
  rollback from the web app.
- **Cricket.** Confirmed by the owner on the board: fields (`field=…`), the match win and effects
  per number of marks in a turn. Tactics uses the same marks logic but was not tested separately.
- **Turn color per player.** Confirmed by the owner on the board. Autodarts shows player names in
  capitals, so names now match regardless of capitals. Not yet confirmed with several players
  taking turns on one board.
- **Field and combination effects.** The owner confirmed a triple 20 effect on the board, so
  `segment.number` and `segment.multiplier` are read correctly. Not yet confirmed: combinations,
  and whether short effects during a turn disturb dart detection.
- **WLED presets and own score ranges** were confirmed by the owner on the board.
- **Effects without Darts-WLED.** The owner confirmed on the Pi that score, bust and win
  animations play in X01 with DartGlow's own engine (match-state route). Not yet confirmed: other
  game modes, the update that removes the old Darts-WLED service, and rollback to a release that
  still used it.
- **Dart pulse dart detection.** Whether the local board API reports a per-turn dart count
  (`numThrows` or `throws`) is not yet confirmed; the proxy logs it once and the overview shows it.
  Also unconfirmed: whether the dip disturbs camera detection at the default strength.
- Effect sheet codes on real WLED firmware, including colors from the offered list and `s`/`d` options.

- Forced token renewal (a fresh device login was confirmed, see below).
- Every normal takeout, status, score, bust, win and high-finish animation.
- Real LED autodetection (the Pi used override 153), RGB edits and preview restoration.
- DNS/network outage, forced 401, reconnect and watchdog timeout.
- Sudden power loss; the reboot test used normal shutdown.
- Boot animation remaining once-per-boot after only a proxy restart.
- Update/rollback/uninstall with active services and a real shutdown unit; restoring the
  original Pi integration after the completed migration (recovery code has mocked tests).
- Debian 12, other WLED firmware/hardware and full amd64 gameplay.
- Independent upstream manifest signature verification by this project.
- The new English menu and direct GitHub installation instructions on a physical Pi.

Upstream performs its own manifest/authentication checks. Windows runtime is unsupported.
DartGlow is published under the MIT License; upstream components keep their own terms.
