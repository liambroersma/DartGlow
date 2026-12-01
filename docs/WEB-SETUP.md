# Web app

The web app is the main way to set up and manage Autodarts WLED after installation. It runs as
the `awled-web` user service on port **8089**, starts at boot together with the Pi, and is
reachable from phones and computers on the same home network. No SSH tunnel or session link
is needed any more.

## Opening it

The installer ends by printing the address and, on a new installation, a one-time pairing code:

```text
  http://<pi-hostname>.local:8089   (name; needs mDNS, standard on Raspberry Pi OS)
  http://<pi-ip>:8089               (numbers; always works on the same network)
```

Show this again on the Pi with `~/.local/bin/autodarts-wled web` (or menu option 12).

## Access

- **Pairing.** The first visitor enters the pairing code and chooses the owner password
  (8+ characters). The code then stops working.
- **Sign-in.** Afterwards the page asks for that password. A successful pairing or sign-in sets
  an `HttpOnly`, `SameSite=Strict` session cookie valid for 90 days.
- **Wrong guesses.** After five failed attempts every further attempt waits 30 seconds, doubling
  up to 15 minutes. The counter resets on success or when the service restarts.
- **Forgot the password.** On the Pi run `~/.local/bin/autodarts-wled reset-password` and type
  `RESET`. This forgets the password, signs out every browser and prints a new pairing code.
- **Change password** under *Maintenance*. This signs out other browsers.

Stored in `~/.config/autodarts-wled/web-access.json` (mode 0600): an scrypt password hash,
SHA-256 hashes of session tokens with their expiry, and the pending pairing code. The pairing
code is shown only by the terminal command, never in the service log.

### Network exposure

The service listens on all interfaces of the Pi. Requests are accepted only when the `Host`
header is an IP address, `localhost`, the Pi's hostname or `<hostname>.local`; this blocks
DNS-rebinding pages. POST requests must be same-origin JSON. Traffic is plain HTTP, so someone
who can watch your home network could read the password; this is the usual trade-off for home
devices. **Do not forward port 8089 to the internet.** For remote management use a VPN to your
home network. An SSH tunnel (`ssh -N -L 8089:127.0.0.1:8089 <user>@<pi-ip>`, then
`http://127.0.0.1:8089`) still works.

## First setup

When the WLED address or Board ID is missing, the app shows a three-step setup:

1. **Find your lights.** *Search my network* probes the Pi's own private /24 network for
   `http://<ip>/json/info` and lists devices that answer as WLED. Nothing is changed on any device.
   Typing an address works too.
2. **Your board.** Paste the Board ID; any text that contains it (for example a link) is accepted.
3. **Light test.** Shows *My turn* green for three seconds, then restores. *Yes, it works* saves
   and starts the light services in one step. *No, help me* lists what to check.

Every other setting starts at its standard value.

## Pages

- **Overview** checks WLED, Board ID, local Autodarts, voice pack, light services and Caller
  sign-in, and names the single next action (for example *Start lights* or *Open sign-in page*).
- **Lights**: brightness and the five status colors with a color wheel, RGB and hex input.
- **Effects**: per-event and per-score effects in Darts-WLED syntax, WLED effect-name suggestions,
  additional scores 0–180 and the start-up animation.
- **Settings**: WLED address with search, Board ID, LED count with detection, and an *Advanced*
  section for timers and recovery.
- **Maintenance**: start/pause lights, system check, load previous or standard settings into the
  editor, change password.

## Editing, testing and saving

Edits stay in a draft until you choose **Save & apply** in the bar at the bottom. That saves
(keeping the previous settings as `config.previous.json`) and restarts the light services. If no
voice pack is installed yet, settings are saved and the services start later. A browser with an
outdated copy cannot overwrite settings that were changed elsewhere; reload first.

**Test** previews the current draft without saving. It checks the effect first, stops the active
light services, captures the WLED state, shows the effect for three seconds and restores the state
and services in a `finally` block, also after failure. Avoid previews during a competitive game.
Complex upstream effect expressions still need a real game; this is not a full emulator of
Darts-WLED timing, palettes or score-rule priority.

## What still needs the terminal

Importing the voice pack (menu 11), updates, software rollback (9) and uninstall (10).
