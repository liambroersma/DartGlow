#!/bin/sh
set -eu
if [ "$(uname -s)" != Linux ]; then echo 'Alleen Linux wordt ondersteund.' >&2; exit 1; fi
if [ "$(id -u)" = 0 ]; then echo 'Start als gewone gebruiker, niet met sudo.' >&2; exit 1; fi
# shellcheck source=/dev/null
. /etc/os-release
# shellcheck disable=SC2154
case "$ID" in debian|raspbian) ;; *) echo "Niet ondersteunde distro: $ID" >&2; exit 1;; esac
case "$VERSION_ID" in 12|13) ;; *) echo "Alleen Debian/Raspberry Pi OS 12 en 13: $VERSION_ID" >&2; exit 1;; esac
case "$(uname -m)" in aarch64|x86_64) ;; *) echo 'Alleen arm64 en amd64.' >&2; exit 1;; esac
if [ "${1:-}" = --deps ]; then
  sudo apt-get update
  alsa=libasound2
  if [ "$VERSION_ID" = 13 ]; then alsa=libasound2t64; fi
  sudo apt-get install -y python3 python3-aiohttp python3-requests ca-certificates curl "$alsa" libportaudio2 libsndfile1
  shift
fi
python3 -c 'import aiohttp, requests' || { echo 'Gebruik bash install.sh --deps om dependencies te installeren.' >&2; exit 1; }
cd -- "$(dirname -- "$0")"
exec python3 -m awled.linux install "$@"
