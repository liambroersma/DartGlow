# Upstream verification — 1 December 2026

The former lbormann repository reports a move. The publisher repository used here is
[Peschi90/darts-caller](https://github.com/Peschi90/darts-caller).

| Component | Pinned release | Type | Linux assets |
| --- | --- | --- | --- |
| Darts-Caller | [v3.0.1.15](https://github.com/Peschi90/darts-caller/releases/tag/v3.0.1.15) | release | darts-caller-arm64, darts-caller |

The Caller README named an asset differently; the lock file follows actual release assets.

`upstream.lock.json` contains official release URLs and GitHub-provided SHA256 digests for
both architectures. The downloader checks HTTPS, repo/tag, allowed GitHub redirect hosts,
maximum size, digest and ELF64 little-endian e_machine, and retries temporary GitHub errors. An
update reuses the installed file when its SHA256 matches the pin. No automatic upgrade to future
releases occurs. Replacing an asset at the same URL causes a hash failure. GitHub digests provide
integrity checks, not independent signature verification. Upstream performs its own
authentication checks; no key is generated and no authentication mechanism is bypassed.

## Darts-WLED is no longer used

Earlier versions also downloaded [Peschi90/darts-wled](https://github.com/Peschi90/darts-wled)
(b2.0.1.8, with its `manifest.sig.json`) to play the effects. DartGlow now plays them itself with
an independent implementation; no Darts-WLED code is used. Updates stop, disable and remove the
old `awled-effects.service` (only when it carries DartGlow's marker); a rollback to a release that
still used Darts-WLED restores that service from the release's own files.

A first own version listened to Darts-Caller's Socket.IO broadcasts. Darts-Caller v3.0.1.15
rejects clients without an auth token (`connection rejected (no auth token)`), and its
documentation does not describe how other programs obtain one. DartGlow does not extract
Darts-WLED's token or otherwise work around that check. Instead it reads the Autodarts match state
that the V3.1 proxy already receives through the Caller sign-in to know whose turn it is.
Darts-Caller remains required for that sign-in. Before a public release, confirm with Autodarts that
this use of the match state is within their terms.

The effect-code format (`name|colors|s|i|p|d`, `ps|ID`) and the standard effects come from
Darts-WLED and its community profiles (especially Tullaris's); they are kept so existing settings
keep working.

## Voice packs

- **Voice packs.** Darts-Caller needs voice packs in its media folder (`-M`). It can download them
  itself (`-DL <count>`, language filter `-DLLA`; README of Peschi90/darts-caller). The original V3.1
  setup disabled this (`-DL 0`) and used imported packs. DartGlow lets Darts-Caller download one
  (English) pack only while none is installed (`-DL 1 -DLLA 1`), and `-DL 0` afterwards, because the
  README describes downloading packs "that are not already installed" on each start. The download
  source and the packs' terms are Darts-Caller's;
  DartGlow does not fetch, bundle or check voice packs. In the web app, *Download official voices*
  passes `-DL <1-5> -DLLA <language>` for one start only, and the random voice is chosen from every
  installed voice (`-RL 0`; the README's default is English only). A voice chosen in DartGlow is
  passed as `-C <voice folder>` with `-R 0` (random caller off); otherwise `-R 1` (the README's
  default: random per match). Switching for the moment stays on Darts-Caller's own web page. Uploaded packs (a .zip) and menu 11 add folders the user supplies;
  the user is responsible for being allowed to use them.

## Licensing and distribution

The Darts-Caller repository metadata reported `license: null`; inspected listings had no LICENSE.
**No explicit general redistribution permission was established.** Public download availability
does not establish an open-source license. Its README also says running directly from source is no
longer supported. Upstream source has not been copied or repackaged.

This project includes no Darts-Caller or Darts-WLED binaries, source bundles, media, license keys
or copies of upstream documentation. `--download-official` fetches the official Darts-Caller
executable for the user's local installation. Runtime terms and paid features remain the publisher's responsibility;
nothing is bypassed or activated. Redistribution requires applicable licensing or separate
permission. DartGlow's own code is under the MIT License ([LICENSE](../LICENSE)); that license
covers DartGlow only, not Darts-Caller, Autodarts, WLED or voice packs.

The V3.1 backup did not record upstream binary versions. The pinned releases are therefore
not claimed to be identical to the original installation. Their basic operation was subsequently
confirmed on the owner's Pi after fixing media and manifest setup (the manifest belonged to the
since removed Darts-WLED). The arm64 Caller asset
in v3.0.1.15 reports version 3.0.1.14; its identity is the official URL plus pinned hash.
