# Web setup

Web setup is a temporary English-language interface for the existing integration settings.
No additional runtime dependencies, cloud hosting or new always-running service are needed.
The interface includes:

- WLED IP, Board ID, automatic LED count or override and brightness.
- A circular hue/saturation picker, value slider, keyboard-accessible sliders, hex and RGB.
- A Test button for every status color and score/event effect, plus boot animation preview.
- All existing timers, boot parameters and authentication recovery settings.
- WLED effect-name suggestions, extra score rules, diagnostics and Start/restart/Stop.

## Open it from your PC

Update the integration using the README, then run on the Pi as the installation user:

```bash
~/.local/bin/autodarts-wled web
```

Alternatively select **12 — Web setup** in the terminal menu. Leave this session running.

In a second terminal **on your PC**, replace the placeholders and run:

```bash
ssh -N -L 8089:127.0.0.1:8089 <user>@<pi-ip>
```

Log in normally. A connected tunnel usually shows no output; leave it open.
Then open the full `http://127.0.0.1:8089/#token=...` session link printed by the Pi
in the browser **on your PC**. The token is generated for this web session; it is not
your GitHub or Autodarts token. Do not share the link. The browser removes the token
from its address bar and keeps it only in memory. After refreshing the page, reopen
the original complete link from the terminal.

This version deliberately binds only to Pi loopback. `http://<pi-ip>:8089` will not work.
The SSH tunnel encrypts the connection. Do not expose it through a public reverse proxy,
router port forwarding or a tunnel bound to all interfaces. If port 8089 is busy, stop
the previous web session/tunnel first; arbitrary alternate browser ports are not supported.

## Editing and testing

Edit a color, animation or setting, then select **Test** to preview the current draft.
Tests do not save changes. Preview checks the effect before stopping integration services,
captures WLED state, displays it for three seconds and attempts restoration in a finally
block, including after failure. Only previously active integration services are restarted.
Allow time for services to settle afterwards. Avoid preview during a live competitive game.
Complex upstream expressions still require testing in a game; this is not a full emulator
of Darts-WLED effect timing, palettes or score-rule priority.

Select **Save settings**, then **Start/restart** to apply permanently. Settings are validated
on the server; the previous configuration is backed up as with the terminal menu. A stale
browser cannot overwrite a configuration changed elsewhere without reloading. Do not use
the terminal editor or another process to edit settings concurrently.

**Detect LED count** reports the physical count without changing the saved override.
Use LED count `0` to keep autodetection enabled. **Load WLED effect names** provides
suggestions; effect expressions still use Darts-WLED syntax such as `rainbow|d6`.
For a fresh setup, enter the WLED IP and Board ID before requesting detection or previews.

Media import, device-login instructions, boot/shutdown setup, rollback and uninstall remain
in the terminal menu. These are lifecycle operations, not configuration fields. No passwords,
Autodarts tokens or GitHub credentials are exposed through this web interface.

## Close it

Close the browser tab and press Ctrl+C in the web-setup terminal. If a preview is running,
let its restoration finish; do not forcibly kill the process. Then close the SSH tunnel
with Ctrl+C. Game services continue running; closing web setup does not uninstall anything.
Stop web setup before updating, rolling back or uninstalling the integration.

## Security and test scope

Every API call requires the random session capability. Host and Origin checks protect
against cross-site requests and DNS rebinding; responses disable caching and framing.
No arbitrary filenames, shell commands or external scripts are served. Operations are
serialized and share the installer's lock. Settings and exception details are not logged.
The server is intended for temporary setup over SSH, not internet-facing hosting.

Automated HTTP tests cover authentication, origin/host checks, body limits, static-file
allowlisting, concurrent operations, stale saves and draft-only preview. Headless Chromium
smoke tests use a simulated board and produce desktop/mobile screenshots in GitHub Actions.
Real Pi/WLED browser preview, recovery and RGB behavior still need owner acceptance.

## Future per-dart pulse

A subtle fade of the normal turn color after each dart is planned, not implemented here.
It needs a verified throw-event source, duplicate-event handling, an on/off switch and
priority rules so it cannot override takeout, opponent colors or scoring animations.
