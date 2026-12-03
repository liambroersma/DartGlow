"""Supported Linux distributions and their packages: the one list the installer and checks use.

Runs with the standard library only, so `install.sh --deps` can use it before aiohttp exists:
    python3 -m dartglow.platforms check   # explain whether this system is supported
    python3 -m dartglow.platforms deps    # install the packages DartGlow needs (asks sudo)
"""
from pathlib import Path
import os
import platform
import shutil
import subprocess
import sys

MIN_PYTHON = (3, 11)
ARCHES = {'aarch64': 'arm64', 'x86_64': 'amd64'}

APT_BASE = ['python3', 'python3-aiohttp', 'python3-requests', 'ca-certificates', 'curl',
            'libportaudio2', 'libsndfile1']
# Darts-Caller needs ALSA, PortAudio and libsndfile for its voice.
SYSTEMS = {
    'debian': {'name': 'Debian', 'versions': {'12': ['libasound2'], '13': ['libasound2t64']},
               'tool': 'apt', 'packages': APT_BASE},
    'raspbian': {'name': 'Raspberry Pi OS', 'versions': {'12': ['libasound2'], '13': ['libasound2t64']},
                 'tool': 'apt', 'packages': APT_BASE},
    # Ubuntu 22.04 has Python 3.10, which is too old.
    'ubuntu': {'name': 'Ubuntu', 'versions': {'24.04': ['libasound2t64'], '26.04': ['libasound2t64']},
               'tool': 'apt', 'packages': APT_BASE},
    'fedora': {'name': 'Fedora', 'versions': {'43': [], '44': [], '45': []}, 'tool': 'dnf',
               'packages': ['python3', 'python3-aiohttp', 'python3-requests', 'ca-certificates', 'curl',
                            'alsa-lib', 'portaudio', 'libsndfile']},
    # Arch is rolling: there is no version to check.
    'arch': {'name': 'Arch Linux', 'versions': None, 'tool': 'pacman',
             'packages': ['python', 'python-aiohttp', 'python-requests', 'ca-certificates', 'curl',
                          'alsa-lib', 'portaudio', 'libsndfile']},
}

COMMANDS = {
    'apt': [['apt-get', 'update'], ['apt-get', 'install', '-y']],
    'dnf': [['dnf', 'install', '-y']],
    'pacman': [['pacman', '-Sy', '--needed', '--noconfirm']],
}


def os_release(path=Path('/etc/os-release')):
    values = {}
    for line in path.read_text().splitlines():
        if '=' in line and not line.startswith('#'):
            key, value = line.split('=', 1)
            values[key.strip()] = value.strip().strip('"\'')
    return values


def supported_list():
    """One line per supported system, for messages and the README."""
    lines = []
    for system in SYSTEMS.values():
        versions = system['versions']
        names = list(versions or [])
        joined = ', '.join(names[:-1]) + ' and ' + names[-1] if len(names) > 1 else ''.join(names)
        lines.append(system['name'] + (' ' + joined if versions else ' (current)'))
    return ', '.join(lines)


def detect(release=None, machine=None):
    """The supported system this is: {'id', 'name', 'version', 'arch', 'tool', 'packages'}.

    Raises RuntimeError with a message a person can act on when it is not supported."""
    release = os_release() if release is None else release
    machine = platform.machine() if machine is None else machine
    ident, version = release.get('ID', ''), release.get('VERSION_ID', '')
    system = SYSTEMS.get(ident)
    if system is None:
        name = release.get('PRETTY_NAME') or ident or 'This Linux distribution'
        raise RuntimeError(f'{name} is not supported yet. DartGlow runs on: {supported_list()}.')
    extra = []
    if system['versions'] is not None:
        if version not in system['versions']:
            raise RuntimeError(f'{system["name"]} {version or "(unknown version)"} is not supported. '
                               f'DartGlow runs on: {supported_list()}.')
        extra = system['versions'][version]
    arch = ARCHES.get(machine)
    if not arch:
        raise RuntimeError(f'Only 64-bit computers are supported (arm64 or amd64), not {machine}. '
                           'On a Raspberry Pi, install the 64-bit Raspberry Pi OS.')
    return {'id': ident, 'name': system['name'], 'version': version, 'arch': arch,
            'tool': system['tool'], 'packages': system['packages'] + extra}


def install_commands(system, as_root=False):
    """The package-manager commands for this system, with sudo unless already root."""
    *setup, install = COMMANDS[system['tool']]
    prefix = [] if as_root else ['sudo']
    return [prefix + c for c in setup] + [prefix + install + system['packages']]


def check_python(version=None):
    version = sys.version_info if version is None else version
    if tuple(version[:2]) < MIN_PYTHON:
        raise RuntimeError('DartGlow needs Python 3.11 or newer; this system has '
                           f'{version[0]}.{version[1]}.')


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    try:
        system = detect()
        if argv[:1] == ['deps']:
            for command in install_commands(system, as_root=os.geteuid() == 0):
                if not shutil.which(command[0]):
                    raise RuntimeError(f'{command[0]} is missing; install it first.')
                print('+', ' '.join(command), flush=True)
                subprocess.run(command, check=True)
        elif argv[:1] != ['check']:
            raise RuntimeError('Use: python3 -m dartglow.platforms check|deps')
        check_python()
    except (RuntimeError, OSError, subprocess.CalledProcessError) as e:
        print(e, file=sys.stderr)
        return 1
    print(f'{system["name"]} {system["version"]} ({system["arch"]}) is supported.'.replace('  ', ' '))
    return 0


if __name__ == '__main__':
    sys.exit(main())
