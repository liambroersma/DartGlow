# Local test report — 1 December 2026

## Observed outcome

Basic migration worked on the owner's Raspberry Pi: Debian 13 arm64, existing Autodarts,
and WLED with 153 LEDs. The owner supplied terminal output and confirmed physical behavior.

| Check | Evidence / result |
| --- | --- |
| Pi suite | 56 tests in 0.416s; OK, no skips |
| Recovery backup | Pi archive validation and matching SHA256 on Windows |
| Legacy retirement | Helper completed; Autodarts remained active |
| Installation | Dependencies and official arm64 assets installed |
| Corrected manifest | Installer completed hash checks; effects subsequently started |
| Media import | Media/media-shared copied; originals and previous destinations preserved |
| Services | Caller, proxy, effects and auth timer active |
| Diagnostics | WLED/local Autodarts reachable; 153 LEDs; token file present |
| Gameplay | Green light and working board confirmed |
| Boot/shutdown | Lights off, boot animation, green and working board after reboot |
| Manual takeout fix | Owner confirmed the requested opponent/own-turn switch check |

Startup without login and shutdown were enabled. The reboot instructions requested no SSH
login; the owner confirmed behavior but did not separately confirm absence of an SSH login.

## Earlier lifecycle tests

Debian 13 amd64 in WSL: 42, then 43 regression tests passed. Install, reinstall, uninstall,
repeated uninstall, reinstall again, update and rollback used real units and official downloads.
A source copy with an extra test file served as the update. Configuration hashes and release
paths were checked before/after; units remained loaded/inactive. No active service load was tested.

Earlier Docker Debian Bookworm/Python 3.11 run: 36 tests in 0.135s, OK without skips.
Image digest: `sha256:ef56ae98435cc40d8a27020b0b32a9941515acd5840f0fba34858bb34dd362d1`.
Targeted tests and compileall ran on Windows; bash syntax passed through Git Bash. Restricted
Windows asyncio initially had execution problems; the original tests passed when rerun outside
that restriction. Later complete suites ran on Linux, not as evidence of Windows runtime support.

## Faults corrected during hardware testing

- High-finish maximum corrected from 180 to upstream's 170.
- Caller restart loop caused by empty media despite a passing --help check.
- Effects restart loop caused by missing manifest.sig.json despite a passing --help check.
- Media import correctly rejected existing favoured.txt/banned.txt; destination directories
  were privately preserved before importing the original pack.

After fixes, 56 Pi tests passed and the services started. Boot, shutdown, green status and
manual takeout were confirmed. The arm64 Caller from release v3.0.1.15 reports 3.0.1.14;
the official asset URL and pinned SHA256 define its identity.

## Limits

No fully clean installation or new OAuth login was performed. Not all animations, network
failures or lifecycle actions with active services were tested on hardware. See TESTING.md.
This historical local report does not verify subsequent English-interface changes or the
new direct GitHub installation instructions on a real Pi. GitHub CI evidence is listed separately
in TESTING.md. There is no native Windows product support.

Private backups, tokens, personal Board ID, addresses and upstream binaries are excluded from
the project ZIP. Packaging includes integrity and personal-setting checks.
