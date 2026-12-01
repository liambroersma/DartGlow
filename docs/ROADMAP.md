# Roadmap

Planned work for DartGlow. Each item is also a GitHub issue, so progress and discussion live there.
Nothing here is promised for a date; order within a group is a suggestion.

## Platforms

- **Windows release.** ([#1](https://github.com/liambroersma/DartGlow/issues/1)) An installable Windows app: installer, tray icon, start with Windows, and the
  same web app in its own window (WebView2), still reachable from phones on the home network. Needs a
  Windows lifecycle adapter (service management, autostart, shutdown lights-off, paths) next to
  `linux.py`, and the Windows build of Darts-Caller.
- **Linux-wide release.** ([#2](https://github.com/liambroersma/DartGlow/issues/2)) Beyond Debian 12/13 and Raspberry Pi OS: Ubuntu, Fedora, Arch and others,
  with dependency installation that does not assume `apt`, and a clear supported-platforms list.

## Effects

- ~~**Per-dart and per-field effects.**~~ ([#3](https://github.com/liambroersma/DartGlow/issues/3)) Done: effects for a single field and for
  combinations of three fields in one turn.
- ~~**Configurable score ranges.**~~ ([#4](https://github.com/liambroersma/DartGlow/issues/4)) Done: add your own ranges next to 100–139 and 140–179.
- ~~**Other game modes.**~~ ([#5](https://github.com/liambroersma/DartGlow/issues/5)) Done for Cricket: effects per number of marks in a turn;
  fields, combinations and wins play in every mode. Other modes can follow when someone needs them.
- ~~**WLED presets in the picker.**~~ ([#6](https://github.com/liambroersma/DartGlow/issues/6)) Done: presets and playlists are listed by name in the effect sheet.
- ~~**Several WLED controllers.**~~ ([#7](https://github.com/liambroersma/DartGlow/issues/7)) Done: up to three extra controllers, each with status colors only or with effects too. Separate segments of one controller are still open.
- ~~**Per-player turn colors.**~~ ([#8](https://github.com/liambroersma/DartGlow/issues/8)) Done: a "my turn" color per player name.

## Ease of use

- **Caller voice from the web app.** ([#9](https://github.com/liambroersma/DartGlow/issues/9)) A button that opens the caller page (https, port 8079), an
  optional "play on this computer's speakers" switch, and choosing the voice when several exist.
- **No terminal after installation.** ([#10](https://github.com/liambroersma/DartGlow/issues/10)) Updates and going back to the previous version
  are done in the web app. Still open: importing your own voice pack (uninstalling stays in the
  terminal because it needs sudo).
- ~~**Find the Board ID automatically.**~~ ([#11](https://github.com/liambroersma/DartGlow/issues/11)) Done: read from the board software on the same computer.

## Public release

- **Release readiness.** ([#12](https://github.com/liambroersma/DartGlow/issues/12)) Choose a license, confirm with Autodarts that reading the match state is
  within their terms, contact the Darts-Caller publisher about DartGlow downloading its releases,
  make the repository public and publish a first tagged release.
