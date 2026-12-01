#!/bin/sh
set -eu
if [ "$(uname -s)" != Linux ]; then echo 'Only Linux is supported.' >&2; exit 1; fi
if [ "$(id -u)" = 0 ]; then echo 'Run as a regular user, without sudo.' >&2; exit 1; fi
# shellcheck source=/dev/null
. /etc/os-release
# shellcheck disable=SC2154
case "$ID" in debian|raspbian) ;; *) echo "Unsupported distribution: $ID" >&2; exit 1;; esac
case "$VERSION_ID" in 12|13) ;; *) echo "Only Debian/Raspberry Pi OS 12 and 13 are supported: $VERSION_ID" >&2; exit 1;; esac
case "$(uname -m)" in aarch64|x86_64) ;; *) echo 'Only arm64 and amd64 are supported.' >&2; exit 1;; esac
if [ "${1:-}" = --deps ]; then
  sudo apt-get update
  alsa=libasound2
  if [ "$VERSION_ID" = 13 ]; then alsa=libasound2t64; fi
  sudo apt-get install -y python3 python3-aiohttp python3-requests python3-socketio ca-certificates curl "$alsa" libportaudio2 libsndfile1
  shift
fi
python3 -c 'import aiohttp, requests' || { echo 'Run bash install.sh --deps to install dependencies.' >&2; exit 1; }
cd -- "$(dirname -- "$0")"
exec python3 -m awled.linux install "$@"
