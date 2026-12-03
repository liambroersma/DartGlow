# Source provenance and preservation

Source: `autodarts-wled-FINAL-V3.1.tar.gz`, 7300 bytes, read directly from the local Downloads
file specified by the owner; a chat upload was not needed.

SHA256: `9aa9c887690f1d90ad553f2e296a8abeb27433a6bc1e77ec54c9bf3a00a04b45`

This matches the digest verified in the referenced conversation. The archive contained two
Python scripts, user units/drop-in and a shutdown unit. It did not include upstream binaries,
tokens, a full disk backup or upstream version numbers. The raw archive is excluded because
it contains personal settings.

`dartglow/proxy.py` is the actual V3.1 proxy with targeted changes: personal Board ID and WLED IP
replaced by validated settings; configurable colors, brightness, LEDs and boot/cloud/watchdog
timers; marker moved into integration data; restart target changed to the owned effects service.
ThreadedResolver with DNS caching disabled, cloud/WebSocket fallback, status priority,
V3.1 takeout fix and effect filtering are preserved. The original conversion of upstream
segment length 90 to configured LED count remains; other explicit segment lengths are preserved.

`dartglow/auth.py` retains two 401 checks, token equality and monotonic cooldown. Board ID,
timers and service name are configurable/isolated. Its service timeout remains 45 seconds;
the configurable confirmation delay is therefore limited to 20 seconds.

Caller and effects arguments follow the V3.1 unit files. Media now lives in integration data.
`-BSS 0` and `-BSW 0` are preserved so score effects do not stop Autodarts. Time synchronization
is checked through timedatectl rather than depending exclusively on timesyncd. The shutdown
unit uses the real UID and reads WLED IP from the same settings.

Later change (start-up color): the boot animation used the calibration color (`PAARS`); it now
uses its own `boot_color`, which older settings files fill from their calibration color.

Later change (own effects, Darts-WLED removed): an `engine_context` task connects to WLED, keeps the
status colors and dart pulse like the former Darts-WLED connection handler did, and plays effects
for your own turn. `publish_match` passes each match state it already receives to that task
(`match_hooks`). The Darts-WLED WebSocket/HTTP bridge, its status-command filter (including the
90-LED segment conversion) and the recovery restart of Darts-WLED were removed. Takeout fix, status
priority, boot animation and standalone status recovery are unchanged.

Later addition (dart pulse): the proxy records the local board's dart count in `get_mode` and,
only when `dart_pulse` is enabled and the mode is green, sends a brightness dip and restore through
the same WLED WebSocket. Status logic, takeout fix and effect filtering are unchanged; with the
setting off (the default) the proxy behaves as before.

Later addition (extra WLED controllers): every status color, start-up animation state and effect
the proxy sends to the main controller is also sent over HTTP to the controllers in `extra_wled`
(effects and dart pulse only to those with `effects` on), resized to their LED count. A separate
watchdog gives a controller that comes back the current status color again; a status color an
extra controller already shows is not sent to it again. These sends run as
separate tasks with a 2-second timeout, so the main controller's timing and the status logic are
unchanged; with no extra controllers (the default) the proxy behaves as before.
Each extra controller can give a moment its own effect (`own`, where `off` means none there); a
moment that is `off` on the main controller but has an own effect on an extra one now plays only on
that extra controller, without changing the main controller's state or effect timing.

Later change (platform layer, for Windows): `auth.py` asks `dartglow.system` whether the Caller
runs and to restart it (`restart_caller(wait=False)`, the former `systemctl --user --no-block
try-restart`) and keeps its cooldown file in `system.runtime_dir()` (`XDG_RUNTIME_DIR` on Linux).
The proxy reads its boot id from `system.boot_id()` (`/proc/sys/kernel/random/boot_id` on Linux).
The checks, cooldown and boot animation logic are unchanged; on Linux the same commands run.
The proxy's HTTP session takes its TLS settings from `system.tls_context()`: on Linux aiohttp's
default as before, on Windows certifi's certificate list (the Windows store made Python refuse
the valid certificate of the Autodarts API).

The original conversation reported working automatic takeout and manual turn switching.
The packaged version was subsequently tested on the owner's Pi; see TESTING.md for evidence
and unverified scenarios. English interface translations preserve stored schema keys and
status decisions; upstream-generated output remains controlled by upstream.
