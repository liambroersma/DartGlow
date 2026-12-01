# Upstream verification — 1 December 2026

The former lbormann repositories report a move. The publisher repositories used here are
[Peschi90/darts-caller](https://github.com/Peschi90/darts-caller) and
[Peschi90/darts-wled](https://github.com/Peschi90/darts-wled).

| Component | Pinned release | Type | Linux assets |
| --- | --- | --- | --- |
| Darts-Caller | [v3.0.1.15](https://github.com/Peschi90/darts-caller/releases/tag/v3.0.1.15) | release | darts-caller-arm64, darts-caller |
| Darts-WLED | [b2.0.1.8](https://github.com/Peschi90/darts-wled/releases/tag/b2.0.1.8) | prerelease | darts-wled-arm64, darts-wled |

During preparation the GitHub API was queried. Darts-WLED's latest endpoint returned 404;
the releases list contained the prerelease above. No invented latest URL is used. The Caller
README named an asset differently; the lock file follows actual release assets.

`upstream.lock.json` contains official release URLs and GitHub-provided SHA256 digests for
both architectures. The downloader checks HTTPS, repo/tag, allowed GitHub redirect hosts,
maximum size, digest and ELF64 little-endian e_machine. No automatic upgrade to future releases
occurs. Replacing an asset at the same URL causes a hash failure. GitHub digests provide
integrity checks, not independent signature verification.

Darts-WLED also requires its official manifest/signature asset beside the executable. The
first installer omitted it and failed at real startup. It now downloads the architecture-specific
asset from the same release, verifies its pinned SHA256 and preserves the bytes as
`manifest.sig.json`. Each component has a separate bin directory and keeps its official
executable asset name. Upstream performs its own authentication checks. No manifest, signature,
license or key is generated and no authentication mechanism is bypassed.

## DartGlow's own effects

DartGlow can play effects without Darts-WLED (*Settings → Who plays the effects*). This is an
independent implementation; no Darts-WLED code is used.

A first version listened to Darts-Caller's Socket.IO broadcasts. Darts-Caller v3.0.1.15 rejects
clients without an auth token (`connection rejected (no auth token)`), and its documentation does
not describe how other programs obtain one. DartGlow does not extract Darts-WLED's token or
otherwise work around that check. Instead it reads the Autodarts match state that the V3.1 proxy
already receives through the Caller sign-in to know whose turn it is. Darts-Caller remains
required for that sign-in. Before a public release, confirm with Autodarts that this use of the
match state is within their terms, and consider asking the Darts-Caller publisher for a documented
client connection. The default stays Darts-WLED until the built-in engine is confirmed on hardware.

## Voice packs and the WLED manifest

- **Voice packs.** Darts-Caller needs voice packs in its media folder (`-M`). It can download them
  itself (`-DL <count>`, language filter `-DLLA`; README of Peschi90/darts-caller). The original V3.1
  setup disabled this (`-DL 0`) and used imported packs. New DartGlow installations let Darts-Caller
  download one pack (`-DL 1`, language from *Settings → Caller voice*); existing settings files keep
  `-DL 0` until the owner turns it on. The download source and the packs' terms are Darts-Caller's;
  DartGlow does not fetch, bundle or check voice packs. Imported packs (menu 11) still work.
- **WLED manifest.** `manifest.sig.json` is the official signature manifest that Darts-WLED needs
  next to its executable. The installer downloads it from the same Darts-WLED release and checks its
  pinned SHA256. It has nothing to do with voice packs.

## Licensing and distribution

Both repository metadata responses reported `license: null`; inspected listings had no LICENSE.
**No explicit general redistribution permission was established.** Public download availability
does not establish an open-source license. The Darts-WLED README also says running directly
from source is no longer supported. Upstream source has not been copied or repackaged.

This project includes no Darts-Caller/WLED binaries, source bundles, media, license keys or
copies of upstream documentation. `--download-official` fetches official executables for the
user's local installation. Runtime terms and paid features remain the publisher's responsibility;
nothing is bypassed or activated. Redistribution requires applicable licensing or separate
permission. The integration's own public license is still undecided; see ../LICENSE.md.

The V3.1 backup did not record upstream binary versions. The pinned releases are therefore
not claimed to be identical to the original installation. Their basic operation was subsequently
confirmed on the owner's Pi after fixing media and manifest setup. The arm64 Caller asset
in v3.0.1.15 reports version 3.0.1.14; its identity is the official URL plus pinned hash.
