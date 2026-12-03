"""The platform layer: everything the shared code needs from the operating system.

The web app, menu, sign-in check, runtime, updates and light service call these functions, never
systemd, /proc or Windows APIs themselves, so a change to DartGlow is made once for every platform.
On Linux (and every other system that is not Windows) the parts run as systemd user units
(linux.py). On Windows they will run under one supervisor process; until that exists, the
functions that need it raise RuntimeError there. Tests switch platforms by patching WINDOWS.
"""
import contextlib
import os
from pathlib import Path
import platform
import shlex
import subprocess
import sys
import tempfile
import time
from .config import ROOT

WINDOWS = sys.platform == 'win32'
JOB = 'dartglow-update.service'  # the update or rollback that runs apart from the web app


def _linux():
    from . import linux
    return linux


def installer():
    """The module that installs, updates, rolls back and uninstalls DartGlow on this platform."""
    if not WINDOWS:
        return _linux()
    raise RuntimeError('DartGlow cannot be installed on this system yet')


def supported():
    """Raise RuntimeError when DartGlow cannot run here; returns the processor architecture."""
    return installer().supported()


def parts_running():
    """{part: running?} for the parts that make up the lights (Caller, lights, sign-in check)."""
    if not WINDOWS:
        linux = _linux()
        return {u: linux.ctl('is-active', '--quiet', u, check=False).returncode == 0 for u in linux.UNITS}
    return {}


def part_states():
    """{part: state in words} for diagnostics."""
    if not WINDOWS:
        linux = _linux()
        return {u: linux.ctl('is-active', u, check=False, capture_output=True, text=True).stdout.strip()
                for u in linux.UNITS}
    return {}


def caller_running():
    if not WINDOWS:
        linux = _linux()
        return linux.ctl('is-active', '--quiet', linux.CALLER_UNIT, check=False).returncode == 0
    return False


def restart_caller(wait=True):
    """Restart a running Caller. wait=False only asks for it (used by the sign-in check, which
    itself runs as a part and must not wait for another one)."""
    linux = _need_linux()
    if wait:
        linux.ctl('restart', linux.CALLER_UNIT)
    else:
        linux.ctl('--no-block', 'try-restart', linux.CALLER_UNIT)


def start_lights():
    """Start (or restart) every part with the saved settings."""
    _need_linux().start()


def stop_lights():
    linux = _need_linux()
    linux.ctl('stop', *linux.UNITS, linux.SIGNIN_UNIT, check=False)


@contextlib.contextmanager
def lights_paused():
    """Stop the running parts for a moment (an effect preview) and start them again afterwards."""
    if WINDOWS:  # nothing runs there yet
        yield
        return
    linux = _linux()
    active = [u for u, on in parts_running().items() if on]
    try:
        linux.ctl('stop', *active, linux.SIGNIN_UNIT)
        yield
    finally:
        if active:
            linux.ctl('start', *active)


def start_web():
    """Make sure the web app runs (and starts with the computer)."""
    linux = _need_linux()
    linux.ctl('enable', '--now', linux.WEB_UNIT, check=False)


def _need_linux():
    if WINDOWS:
        raise RuntimeError('Not available on Windows yet')
    return _linux()


@contextlib.contextmanager
def locked():
    """One DartGlow change at a time (web app, menu, installer). Raises BlockingIOError when
    another one holds the lock."""
    ROOT.mkdir(parents=True, exist_ok=True, mode=0o700)
    with (ROOT / 'manager.lock').open('a+') as f:
        if WINDOWS:
            import msvcrt
            try:
                f.seek(0)
                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
            except OSError:
                raise BlockingIOError('DartGlow is busy with another change')
            try:
                yield
            finally:
                f.seek(0)
                msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
            yield


def boot_id():
    """Text that stays the same until the computer starts again (the boot animation plays once
    per start)."""
    if WINDOWS:
        import ctypes
        uptime = ctypes.windll.kernel32.GetTickCount64() / 1000
        return str(int((time.time() - uptime) // 60))  # the minute Windows started
    return Path('/proc/sys/kernel/random/boot_id').read_text().strip()


def clock_synced():
    """Whether the clock is set from the internet; Autodarts' sign-in needs the right time."""
    if not WINDOWS:
        result = subprocess.run(['timedatectl', 'show', '-p', 'NTPSynchronized', '--value'],
                                capture_output=True, text=True)
        return result.returncode == 0 and result.stdout.strip() == 'yes'
    return True  # Windows keeps its own time; there is no reliable check without admin rights


def runtime_dir():
    """A private folder for short-lived state that may go away when the user signs out."""
    if WINDOWS:
        path = Path(tempfile.gettempdir()) / 'DartGlow'
        path.mkdir(exist_ok=True)
        return path
    return Path(os.environ['XDG_RUNTIME_DIR'])


def executable(name):
    """The file name of an upstream program for this computer."""
    if WINDOWS:
        return name + '.exe'
    return name + ('-arm64' if platform.machine() == 'aarch64' else '')


def run_program(binary, args, env):
    """Run an upstream program in place of this process (Linux), or as a child whose exit code
    becomes this process's (Windows, which cannot replace a running process)."""
    if WINDOWS:
        sys.exit(subprocess.run([str(binary), *args], env=env).returncode)
    os.execve(str(binary), [str(binary), *args], env)


def installer_command(*args):
    """The command line that runs the installer module with args (for updates and rollback)."""
    return shlex.join(['/usr/bin/python3', '-m', 'dartglow.linux', *args])


def job_running():
    if not WINDOWS:
        return subprocess.run(['systemctl', '--user', 'is-active', '--quiet', JOB], check=False).returncode == 0
    return False


def start_job(command, workdir, log):
    """Run an installer command apart from the web app (it restarts the web app itself); its
    output and finally 'exit=<code>' go to log."""
    script = f'{command}; echo "exit=$?"'
    subprocess.run(['systemd-run', '--user', '--quiet', '--collect', f'--unit={JOB}',
                    f'--property=WorkingDirectory={workdir}', '--property=UMask=0077',
                    f'--property=StandardOutput=append:{log}', f'--property=StandardError=append:{log}',
                    '/bin/sh', '-c', script], check=True, capture_output=True, text=True, timeout=30)
