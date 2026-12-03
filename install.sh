#!/bin/sh
set -eu
if [ "$(uname -s)" != Linux ]; then echo 'Only Linux is supported.' >&2; exit 1; fi
if [ "$(id -u)" = 0 ]; then echo 'Run as a regular user, without sudo.' >&2; exit 1; fi
cd -- "$(dirname -- "$0")"
if [ "${1:-}" = --deps ]; then
  # Python is needed to read the list of supported systems; minimal installs may lack it.
  if ! command -v python3 >/dev/null 2>&1; then
    if command -v apt-get >/dev/null 2>&1; then sudo apt-get update && sudo apt-get install -y python3
    elif command -v dnf >/dev/null 2>&1; then sudo dnf install -y python3
    elif command -v pacman >/dev/null 2>&1; then sudo pacman -Sy --needed --noconfirm python
    else echo 'Install python3 first.' >&2; exit 1
    fi
  fi
  python3 -m dartglow.platforms deps
  shift
fi
if ! command -v python3 >/dev/null 2>&1; then echo 'Run bash install.sh --deps to install dependencies.' >&2; exit 1; fi
python3 -m dartglow.platforms check
python3 -c 'import aiohttp, requests' || { echo 'Run bash install.sh --deps to install dependencies.' >&2; exit 1; }
exec python3 -m dartglow.linux install "$@"
