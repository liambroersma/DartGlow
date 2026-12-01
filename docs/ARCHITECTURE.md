# Architecture and boundaries

```text
Local Autodarts :3180 ----------------------------+
Autodarts cloud (match state) <-- Caller sign-in  |
                |                                 |
        DartGlow light service (dartglow-lights): status colors, effects,
        dart pulse, start-up animation, heartbeat, recovery --> WLED

Darts-Caller (dartglow-caller): Autodarts sign-in (tokens) and the caller voice
Phone / PC on home network --> web app :8089 (dartglow-web) --> settings, preview, systemctl --user
```

DartGlow decides the status color from the local board state and the Autodarts match state, and
plays each moment's effect itself (`engine.py`). Darts-WLED, which V3.1 used for effects, is no
longer installed; updates remove its old service. The proxy still listens on loopback :8088 but no
other program connects to it any more.

- `config.py`: validation, atomic settings storage, WLED HTTP and LED detection.
- `proxy.py`: original asynchronous V3.1 status logic and effect filtering.
- `auth.py`: original authentication recovery procedure.
- `runtime.py`: upstream argument arrays and process launch without a shell; shutdown.
- `linux.py` and `install.sh`: Linux dependencies, systemd, releases and rollback.
- `cli.py`: setup, settings, diagnostics and preview with finally-based recovery.
- `media.py`: protected import of user-provided voice packs.
- `web.py` + `static/`: home-network web app (first setup, dashboard, Save & apply). Separate
  `dartglow-web` service that keeps running while the light services are stopped.
- `access.py`: pairing code, scrypt owner password and hashed session tokens for the web app.
- `discover.py`: WLED search on the Pi's own private /24 network and the Pi's own addresses.
- `engine.py`: DartGlow's effect engine, an independent implementation (no Darts-WLED code):
  match states to moments (`MatchTracker`), effect codes to WLED state (`build_effect`, also used
  by previews) and a name-free log of game updates for the system check.
- `pulse.py`: dart counting and the brightness-dip commands for the optional dart pulse
  (used by the proxy and by the web preview).

A future Windows version needs its own lifecycle adapter for service management, boot
identity, runtime/cooldown paths, authentication storage, shutdown ordering and upstream
arguments. The proxy currently uses Linux boot ID and systemd recovery. A Windows port is
not just a different installer; passing unit tests on Windows does not imply runtime support.

## Safety decisions

Integration services run as the installation user with NoNewPrivileges and umask 0077.
The web app listens on the home network (port 8089) behind a pairing code and owner password,
with a Host allowlist against DNS rebinding and same-origin JSON requests; see
[web app access](WEB-SETUP.md#access). It is plain HTTP and must not be exposed to the internet.
The system shutdown unit also runs its stop action as that user. Only system packages,
linger and the owned shutdown unit require sudo; the installer enables the latter two. No firewall, DNS, network, Autodarts or
WLED firmware configuration is changed. WLED lighting state and nightlight heartbeat are written.

Settings and command arguments are never evaluated as shell code. WLED uses validated IPv4,
Board ID uses UUID, and numeric/RGB values are bounded. Configuration has a strict schema.
Tokens are not copied into project files or diagnostics. WLED HTTP/WebSocket remains
unencrypted on the LAN, as in the original; Caller TLS/authentication belongs to upstream.

Releases are content-addressed. Downloads are verified before switching. Installer operations
are locked; do not edit settings while an update runs. Distribution package changes are not
rolled back by this project. A user can edit their own installation; release files are not a
security boundary against that same user.

English is the display language. Schema-1 color keys retain their original Dutch identifiers
for compatibility with installed configurations and rollback. Display labels and preview
inputs use English names; existing saved values do not need migration.
