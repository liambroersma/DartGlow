# Security

DartGlow runs on your Autodarts computer and serves a web app to your home network. If you find a
way to get past its password or pairing code, to run commands through it, or to read tokens or
settings without signing in, please report it privately:

**[Report a vulnerability](https://github.com/liambroersma/DartGlow/security/advisories/new)**
(GitHub's private reporting; only the maintainer sees it).

Please do not open a public issue for these. Describe what you did, what happened and which version
you used (see the *Maintenance* tab). Leave out your tokens, Board ID and addresses. You will get an
answer as soon as possible; this is a spare-time project, so there is no fixed time.

Problems in Autodarts, Darts-Caller or WLED belong to those projects.

## Supported versions

Only the newest release gets fixes. Update from *Maintenance → Check for updates*.

## How DartGlow is meant to be used

- The web app is for your home network only. Do not forward port 8089 on your router; use a VPN to
  your home network for access from outside.
- It uses plain HTTP inside your network, like most home devices.
- Settings and the web password live in `~/.config/dartglow` with permissions only for your user.
