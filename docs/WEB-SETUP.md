# DartGlow web app

The web app is the main way to set up and manage DartGlow after installation. It runs as
the `dartglow-web` user service on port **8089**, starts at boot together with the Pi, and is
reachable from phones and computers on the same home network. No SSH tunnel or session link
is needed any more.

## Opening it

The installer ends by printing the address and, on a new installation, a one-time pairing code:

```text
  http://<pi-hostname>.local:8089   (name; needs mDNS, standard on Raspberry Pi OS)
  http://<pi-ip>:8089               (numbers; always works on the same network)
```

Show this again on the Pi with `~/.local/bin/dartglow web` (or menu option 12).

## Access

- **Pairing.** The first visitor enters the pairing code and chooses the owner password
  (8+ characters). The code then stops working.
- **Sign-in.** Afterwards the page asks for that password. A successful pairing or sign-in sets
  an `HttpOnly`, `SameSite=Strict` session cookie valid for 90 days.
- **Wrong guesses.** After five failed attempts every further attempt waits 30 seconds, doubling
  up to 15 minutes. The counter resets on success or when the service restarts.
- **Forgot the password.** On the Pi run `~/.local/bin/dartglow reset-password` and type
  `RESET`. This forgets the password, signs out every browser and prints a new pairing code.
- **Change password** under *Maintenance*. This signs out other browsers.

Stored in `~/.config/dartglow/web-access.json` (mode 0600): an scrypt password hash,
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
2. **Your board.** DartGlow fills in the Board ID from the Autodarts board software on the same
   computer (`http://127.0.0.1:3180/api/config`, field `auth.boardId`; nothing else from that answer
   is read or stored, such as `apiKey`). Pasting it, or any text that contains it, still works.
   *Settings → Find my board* does the same later.
3. **Light test.** Shows *My turn* green for three seconds, then restores. *Yes, it works* saves
   and starts the light services in one step. *No, help me* lists what to check.

Every other setting starts at its standard value.

## Pages

- **Overview** checks WLED, Board ID, local Autodarts, voice pack, light services and Caller
  sign-in, and names the single next action (for example *Start lights* or *Open sign-in page*).
- **Lights**: brightness, the five status colors with a color wheel, RGB and hex input, a
  **turn color per player** (for several players on one board; stored by player name in
  `player_colors`, matched to the name in the Autodarts match regardless of capitals, up to 16),
  and the optional
  *Pulse on every dart*.
- **Effects**: each moment (scores, high finish, bust, game/match won, extra scores 0–180) and the
  start-up animation, shown with an animated ring preview. Tapping a moment opens a sheet; see below.
- **Settings**: WLED address with search, Board ID, LED count with detection, and an *Advanced*
  section for timers and recovery.
- **Maintenance**: start/pause lights, system check, load previous or standard settings into the
  editor, change password.

## Language

English is the default. The menu at the top switches to Nederlands or Deutsch; the choice is kept
in the browser (`localStorage`). Translations live in `dartglow/static/i18n.js`, keyed by the English
text. Server messages are translated in the browser by the same table. Terminal output stays English.

## Effects

Under the moments you can add an exact score (0–180) or a **score range** (for example 60–99,
stored as `range_60_99`). An exact score wins over a range; when ranges overlap, the narrowest plays.
The standard ranges 100–139 and 140–179 can be switched off with *No effect*; added scores and
ranges can be removed.

**Darts and fields** gives a single dart its own effect (stored as `field_t20`, `field_d25` for the
bullseye, `field_s25` for the outer bull, `field_miss`), or a combination of three darts in one turn
in any order (`combo_d25_s1_t20`, fields sorted). They play during your own turn when the dart lands.
At the third dart a combination wins over a score, and a score over that dart's field. The board's
cameras also see the ring, so keep these effects short and calm. The field comes from the Autodarts
match state (`segment.number` and `segment.multiplier`); the system check shows it as `field=…`.

**Cricket** (and Tactics) count marks, not points: an effect can be set per number of marks in one turn
(`marks_1` to `marks_9`, read from the turn's `marks` in the Autodarts match state). Score and range
effects are for X01 only; field, combination, leg and match effects play in every game mode.

At the top of the Effects tab, **Standard length** (2/3/5/8 s) sets how long a moment plays when
it has no length of its own (`effect_duration`). The sheet for a moment offers:

- **Animation**: *No effect* (stored as `off`; DartGlow then passes no flag for that moment to
  nothing plays), and friendly names (Steady, Breathe, Blink, Strobe, Heartbeat, Rainbow, Color cycle,
  Random colors, Running light, Chase, Scanner, Meteor, Fire, Fireworks, Twinkle, Sparkle,
  Lightning, Fade) mapped to WLED effect names. Animations your WLED lacks are hidden once its effect
  list has loaded; every other WLED effect is under *Other WLED animation*.
- **Your WLED presets**: presets and playlists saved in the WLED app, listed by name (read from
  the controller's `/presets.json`). A preset plays as saved (stored as `ps|ID`, with an optional
  length such as `ps|2|d5`); colors and speed then come from the preset itself.
- **Colors**: main and optional second color, stored by their X11 names (`red1`, `darkorange1`,
  `orange`, `gold1`, `yellow1`, `green1`, `springgreen1`, `dodgerblue1`, `blue`, `purple1`,
  `magenta`, `deeppink1`, `white`), or *Automatic* for the animation's own colors.
- **Speed**: Slow (`s60`), Normal (no option) or Fast (`s200`).
- **How long**: Standard (the *Effect duration* setting) or 2/3/5/8 seconds (`d…`).
- **Advanced: effect code**: the generated effect code (Darts-WLED's format), editable. Codes the sheet cannot
  represent (presets `ps|3`, random `x`, endpoints `e:…`, unknown colors) are kept as-is.

For **High finish** the sheet also sets from which checkout it counts (`high_finish_min`).
For the start-up animation it sets the WLED effect name, color (`boot_color`, its own RGB color;
older settings start with the calibration color they used before), speed and intensity; *No effect* is not
offered there. Extra scores can be removed with *Remove this score*.

Previews are simulated 24-LED rings (`static/ring.js`) that animate each effect the way WLED does,
with the chosen colors and speed; WLED's default orange is used when the colors are automatic.

## Pulse on every dart

When enabled, the status proxy compares the local board's dart count (`numThrows`, or the length of
`throws`, from `http://127.0.0.1:3180/api/state`) between polls during your own turn (green). Each
increase sends WLED a brightness dip with a transition and then restores the brightness; the color
and any running effect stay. *Strength* is how much dimmer (10–90 %), *Speed* the total time
(0.3–2 s). The proxy logs once whether the board reports darts, and the overview shows it.
The board's cameras also see the ring, so keep the pulse subtle if darts are missed.

## Editing, testing and saving

Edits stay in a draft until you choose **Save & apply** in the bar at the bottom. That saves
(keeping the previous settings as `config.previous.json`) and restarts the light services. If no
voice pack is installed and automatic download is off, settings are saved and the services start later. A browser with an
outdated copy cannot overwrite settings that were changed elsewhere; reload first.

**Test** previews the current draft without saving. It checks the effect first, stops the active
light services, captures the WLED state, shows the effect for three seconds and restores the state
and services in a `finally` block, also after failure. Avoid previews during a competitive game.
Random choices between several codes only show in a real game.

## Updates and going back

*Maintenance → Updates* checks the git download DartGlow was installed from (the installer records
its folder in `~/.local/share/dartglow/source-path`): it fetches `origin main` and lists the
new commit subjects. *Install update* fast-forwards that download and runs the normal installer
(`--download-official`); *Go back to the previous version* runs the rollback. Both run in a
separate transient user unit (`dartglow-update.service`), because they restart the web app; the page
polls the progress from a private log (`update.log`, mode 0600) and reloads when done. Updating
is refused when the download was changed by hand. A sudo step (start at boot) cannot run from the
web app; it is only needed on a first installation.

Installations from before this feature record the folder at their next terminal update, so update
once in the terminal first.

## What still needs the terminal

Only uninstalling (menu 10), because it needs sudo. Voice packs are handled in the web app
(the *Caller* tab); menu 11 still imports a folder into an empty voice folder.

## How effects are played

DartGlow plays the effects itself. The light service reads the Autodarts match state it already
receives and plays each moment's effect during your own turn, for the moment's length (or
*Standard length*), then returns to the status color. A new status (for example takeout) ends a
running effect. Score effects are chosen when the turn has three darts (X01 only); bust, leg won
(high finish when the last turn reaches the threshold) and match won follow the match state.
*Maintenance → Run system check* shows the last game updates (field names and numbers only, no
names).

## Caller voice

There is no setting. When no voice pack is installed yet, DartGlow starts Darts-Caller with
`-DL 1 -DLLA 1`, so it downloads one (English) voice by itself; as soon as a voice exists it uses
`-DL 0`, so restarts never add more. The *Caller* tab shows the installed voices and can:

- **remove** one (its folder is deleted);
- **download official voices** once: it asks Darts-Caller for 1, 3 or 5 voices it does not have yet in
  the chosen language (`-DL`/`-DLLA` for that one start only; a `voice-download.json` request file
  is used and deleted by the next Caller start);
- **upload your own pack** as a .zip: one folder with .mp3/.wav sound files (or sound files at the top,
  then the zip's name is the voice's name). Only sound files are unpacked; links, paths outside the
  folder, more than 5000 entries, more than 300 MB uploaded or 600 MB unpacked are refused, and an
  existing voice is never overwritten;
- **Voice**: one voice for every game, or *A different voice each game* (the standard). A chosen voice
  starts the Caller with `-C <voice> -R 0`, so a new match keeps it; after Save & apply. If that voice
  is removed later, the Caller is back to a different voice each game;
- open the Caller page (`https://<computer>:8079`) to switch voices for the current game, or ban or
  favour one.

Darts-Caller reads its voices when it starts, so each change restarts the Caller when it is running.
Without a chosen voice it picks a random one every match or every leg (`-R 1` / `-R 2`) from the
installed voices in the chosen language and gender (`-RL`, `-RG`; standard: every match, any
language, both); a switch on the Caller page then lasts until the next game. DartGlow shows
the voice you chose, not the one the Caller page switched to for the moment, because that would
need Darts-Caller's protected socket.
The voice plays in a browser on `https://<computer>:8079` (press *Start*); local playback on the
computer's own speakers is off (`-LPB 0`, as in V3.1) unless *Play on this computer's speakers* is
switched on under the *Caller* tab (`-LPB 1`, after Save & apply). That needs speakers
or a headphone/HDMI output on the Autodarts computer that the user's services may use.
*Volume on this computer* (shown while that switch is on) sets `-V`.

### Web caller

*Show the web caller* (in the *Caller* tab) shows Darts-Caller's page (`https://<computer>:8079`)
in a frame inside the web app, only after that button: opening DartGlow never starts sound by
itself. Press *Start* in it, as on the Caller page. The frame stays while you switch tabs, so the
caller keeps playing; *Close the web caller* removes it, which stops it. The page's
Content-Security-Policy allows framing only `https://<the address you used>:8079`. A browser that
has not accepted the Caller's self-signed certificate yet shows an empty frame: *Open it on its
own* opens the page in a new tab to accept it once. The Windows window accepts that certificate
only for the Caller's port on this computer.

### What the caller says

The *Caller* tab sets Darts-Caller's documented start options with names that say what they do, in
groups. They are stored together as `caller_calls` and take effect after Save & apply (the Caller
restarts). Standard: each dart and player names not called, bot opponents called, a possible
checkout once per turn for every player, no crowd sounds, no stage announcer or blind support.

| Setting | Values | Darts-Caller |
|---|---|---|
| Call each dart | off, its points, its field, a sound effect | `-E 0..3` |
| Also call the turn total (shown when each dart is called) | on, off | `-ETS` |
| Say player names | never, at key moments, also at every change of player | `-CCP 0..2` |
| Call a bot opponent | on, off | `-CBA` |
| Announce a possible checkout | off, once, twice, three times per turn | `-PCC 0..3` |
| Only for me (shown when checkouts are announced) | on, off | `-PCCYO` |
| Crowd and ambient sounds | 0–100 %, 0 = off | `-A` (left out at 0) |
| Wait until the call has finished (shown when crowd sounds are on) | on, off | `-AAC` |
| Stage announcer (experimental) | on, off | `-CRL` |
| Support for blind players | on, off | `-CBS` |

Darts-Caller does not tell local from online opponents, so these settings apply to every player
except where they say otherwise (*Only for me*, *Call a bot opponent*). The sliders on the Caller
page itself (volume, playback rate, detune) belong to that page and change the running Caller over
its protected socket; DartGlow leaves them there.

*Sound output* (shown while that switch is on) lists the sound cards in `/proc/asound` that can play,
such as `Headphones` (the 3.5 mm jack of a Raspberry Pi), `vc4hdmi0` or a USB speaker. DartGlow starts
the Caller with `ALSA_CARD=<card>`, which ALSA's default device follows; *Standard output* leaves it
to the system. Nothing in the computer's sound settings changes. A chosen card that is not connected
when the Caller starts (an unplugged USB speaker) falls back to the standard output. On a desktop
with PipeWire or PulseAudio, ALSA's default device belongs to that sound server, so choose the output
there instead. A `~/.asoundrc` written by hand earlier is no longer needed and can be removed.
