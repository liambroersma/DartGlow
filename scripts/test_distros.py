"""Check the supported Linux distributions in Docker containers (needs Docker; downloads base images).

For each distribution: install the dependencies the way `install.sh --deps` does, check the libraries
Darts-Caller needs, and run the unit tests. Unsupported systems must be refused with a clear message.
Containers have no systemd user session, so starting the services is not covered here.

    python scripts/test_distros.py                 # all
    python scripts/test_distros.py fedora:44       # one image
"""
from pathlib import Path
import subprocess
import sys

SUPPORTED = ['debian:12', 'debian:13', 'ubuntu:24.04', 'ubuntu:26.04', 'fedora:43', 'fedora:44', 'fedora:45',
             'archlinux:latest']
REFUSED = {'ubuntu:22.04': 'Ubuntu 22.04 is not supported'}

BOOTSTRAP = '''
if command -v apt-get >/dev/null; then apt-get update -qq && apt-get install -y -qq python3 >/dev/null
elif command -v dnf >/dev/null; then dnf install -y -q python3 >/dev/null
elif command -v pacman >/dev/null; then pacman -Sy --needed --noconfirm python >/dev/null
fi
'''
CHECK = BOOTSTRAP + '''
set -e
cp -r /src /work && cd /work
export PYTHONDONTWRITEBYTECODE=1 DEBIAN_FRONTEND=noninteractive
python3 -m dartglow.platforms deps > /tmp/deps.log 2>&1 || { tail -20 /tmp/deps.log; exit 1; }
python3 -m dartglow.platforms check
python3 -c 'import aiohttp, requests; print("aiohttp", aiohttp.__version__)'
for lib in libportaudio libsndfile libasound; do
  found=$(find /usr/lib /usr/lib64 -name "$lib.so*" 2>/dev/null | head -1)
  [ -n "$found" ] || { echo "missing $lib"; exit 1; }
done
echo "libraries present"
python3 -m unittest discover -s tests 2>&1 >/dev/null | tail -3
'''
REFUSE = BOOTSTRAP + '''
cd /src && PYTHONDONTWRITEBYTECODE=1 python3 -m dartglow.platforms check; echo "exit=$?"
'''


def run(image, script):
    src = str(Path(__file__).resolve().parent.parent)
    return subprocess.run(['docker', 'run', '--rm', '--quiet', '-v', f'{src}:/src:ro', image, 'sh', '-c', script],
                          capture_output=True, text=True, encoding='utf-8', errors='replace')


def main(images):
    failed = []
    for image in images or [*SUPPORTED, *REFUSED]:
        if image in REFUSED:
            r = run(image, REFUSE)
            ok = REFUSED[image] in r.stdout + r.stderr and 'exit=1' in r.stdout
        else:
            r = run(image, CHECK)
            ok = r.returncode == 0 and 'OK' in r.stdout
        print(('PASS ' if ok else 'FAIL ') + image)
        print('    ' + (r.stdout + r.stderr).strip().replace('\n', '\n    '))
        if not ok:
            failed.append(image)
    print('\nAll distributions passed.' if not failed else '\nFailed: ' + ', '.join(failed))
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
