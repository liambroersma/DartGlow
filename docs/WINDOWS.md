# DartGlow on Windows (preview)

DartGlow runs on Windows 10 and 11 (64-bit, Intel or AMD) next to Autodarts Desktop. You install it
with a normal setup program; no Python, PowerShell or administrator rights are needed
([#1](https://github.com/liambroersma/DartGlow/issues/1)).

## Install

1. Download `DartGlow-Setup-<version>.exe` from
   [Releases](https://github.com/liambroersma/DartGlow/releases) and open it.
2. Windows may say *Windows protected your PC*, because the setup program is not signed yet. Click
   **More info** and then **Run anyway**.
3. Click through the setup. At the end it downloads the official Darts-Caller (`darts-caller.exe`)
   from its own GitHub release and checks it (SHA256, and that it is a 64-bit Windows program); read
   [upstream versions and usage rights](UPSTREAM.md) first. This takes a minute.
4. The DartGlow program opens with the pairing code filled in: choose a password and the setup
   guides you through finding your lights, your board, a light test and the Autodarts sign-in, the
   same steps as on the Pi and on a phone.
5. Windows asks whether DartGlow's Python, and later Darts-Caller, may use the network. Allow both
   for **private networks**, so your phone can reach the web app and the Caller's page. *Open
   sign-in page* waits until the Caller's page answers, opens it in a DartGlow window and closes it
   once you are signed in to Autodarts.

## How it runs

- DartGlow starts when you sign in to Windows and shows a ring next to the clock: **green** while
  your lights run, **red** while they are stopped (Autodarts closed, paused, or not set up yet).
  **Click it** to open the DartGlow program, already signed in on this computer (before you have a
  password, the pairing code is filled in for you). **Right-click** for the menu: pause or
  start the lights, *Start and stop with Autodarts*, the pairing code (once you have a password:
  *Reset password…*, for when you forgot it) and quit. *DartGlow* in the
  Start menu opens the same program, and starts DartGlow again after you quit it. Your phone or
  another computer can still open the same pages at the address the program shows.
- **Start and stop with Autodarts** (on by default; also under *Settings* in the web app): the
  lights and the Caller run only while Autodarts runs on this computer (it answers on port 3180),
  and the lights go off about ten seconds after you close it. The web app is always reachable.
  Switched off, the lights and the Caller run from sign-in.
- The lights go off when Windows shuts down, signs out or goes to sleep, and when you quit DartGlow.
- Darts-Caller plays through Windows' standard sound output; there is no output choice as on Linux.

Settings, voices and the Caller's sign-in are kept in the same folders as on Linux:
`%USERPROFILE%\.config\dartglow`, `%USERPROFILE%\.local\share\dartglow` (releases, voices, logs in
`logs\`) and `%USERPROFILE%\.config\darts-caller`. The program itself, with its own Python, is in
`%LOCALAPPDATA%\Programs\DartGlow`.

## Update and remove

- **Update:** download the newest setup program and open it; your settings, password and sign-in
  stay. Updating and going back from the web app are not available on Windows yet.
- **Remove:** *Settings → Apps → Installed apps → DartGlow → Uninstall*. This stops DartGlow and
  removes it from sign-in. Settings, voices and the sign-in stay in the folders above, so installing
  again picks them up; delete those folders yourself to remove everything.

## If something doesn't work

- Logs are in `%USERPROFILE%\.local\share\dartglow\logs`: `install.log` (setup), `supervisor.log`,
  `web.log`, `lights.log` and `caller.log`.
- *Run system check* on the *Maintenance* tab in the web app checks WLED, Autodarts and the light
  services.

## For developers

Run from a clone with Python 3.11 or newer and `python -m pip install aiohttp requests certifi`:
`python -m dartglow.windows install --download-official` installs the clone as a release (`stop`,
`start`, `open` and `uninstall` too), and `python -m dartglow.cli diagnostics` checks WLED,
Autodarts, the sign-in and the parts. `python scripts/build_windows.py` builds the setup program:
it stages python.org's embeddable Python (pinned in `packaging/windows/python.lock.json`), the
packages from `packaging/windows/requirements.txt` (pinned with hashes) and DartGlow, then compiles
`packaging/windows/dartglow.iss` with [Inno Setup 6](https://jrsoftware.org/isinfo.php)
(`--no-exe` stops after the folder). The *Windows installer* workflow builds it on every release tag
and attaches it to the release.

`dartglow/supervisor.py` does what systemd does on Linux: it runs the web app, lights and Caller as
child processes (each in a Windows job object, so the Caller program stops with them), starts them
again when they stop, runs the sign-in check on its timer and follows Autodarts. Other processes
reach it through `dartglow/system.py` over 127.0.0.1 with a key in `supervisor.json`.
`DartGlow.exe` (`packaging/windows/shell/DartGlow.cs`) is only a window: it shows the shared web
app with Windows' WebView2 (so it does not start Edge, and tools that send Edge to another browser
don't interfere), opens other sites in the standard browser and accepts Darts-Caller's own
certificate only on this computer. Settings, setup and every other feature stay in the shared code,
so they work the same on every platform. It is compiled by the build script with the C# compiler of
.NET Framework 4.8 (part of Windows) against Microsoft's WebView2 SDK, pinned in
`packaging/windows/python.lock.json`; its BSD license is installed as `WebView2-LICENSE.txt`.
`dartglow/windows.py` installs: content-addressed releases as on Linux (the running one and the one
before it are kept), the current one named in `current.txt` (programs started by the setup program
do not follow directory junctions), and a `DartGlow` value under
`HKCU\Software\Microsoft\Windows\CurrentVersion\Run` that starts `DartGlow.pyw`.
