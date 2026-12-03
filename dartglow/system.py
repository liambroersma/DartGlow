"""The platform layer: everything the shared code needs from the operating system.

The web app, menu, sign-in check, runtime, updates and light service call these functions, never
systemd, /proc or Windows APIs themselves, so a change to DartGlow is made once for every platform.
On Linux (and every other system that is not Windows) the parts run as systemd user units
(linux.py); on Windows they run under the supervisor (supervisor.py), which these functions ask
over its local control connection. Tests switch platforms by patching WINDOWS.
"""
import contextlib
import json
import os
from pathlib import Path
import platform
import shlex
import subprocess
import sys
import time
import urllib.error
import urllib.request
from .config import ROOT

WINDOWS = sys.platform == 'win32'
JOB = 'dartglow-update.service'  # the update or rollback that runs apart from the web app
SUPERVISOR = ROOT / 'supervisor.json'


def _linux():
    from . import linux
    return linux


def installer():
    """The module that installs, updates, rolls back and uninstalls DartGlow on this platform."""
    if WINDOWS:
        from . import windows
        return windows
    return _linux()


def supported():
    """Raise RuntimeError when DartGlow cannot run here; returns the processor architecture."""
    return installer().supported()


def supervisor(action, timeout=10, **body):
    """Ask the Windows supervisor; None when it does not run."""
    try:
        state = json.loads(SUPERVISOR.read_text())
        request = urllib.request.Request(f'http://127.0.0.1:{int(state["port"])}/control',
                                         data=json.dumps({'action': action, **body}).encode(),
                                         headers={'X-DartGlow-Key': state['key'], 'Content-Type': 'application/json'})
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(request, timeout=timeout) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f'DartGlow refused the request ({exc.code})')
    except (OSError, ValueError, KeyError, TypeError):
        return None


def _ask(action, **body):
    """Ask the supervisor, starting DartGlow first when it does not run."""
    answer = supervisor(action, **body)
    if answer is None:
        installer().start_supervisor()
        answer = supervisor(action, **body)
        if answer is None:
            raise RuntimeError('DartGlow does not respond. Start it again by signing in to Windows again.')
    return answer


def _status():
    return supervisor('status') or {'parts': {}, 'paused': False, 'waiting': False, 'ready': False}


def parts_running():
    """{part: running?} for the parts that make up the lights (Caller, lights, sign-in check)."""
    if WINDOWS:
        return _status()['parts']
    linux = _linux()
    return {u: linux.ctl('is-active', '--quiet', u, check=False).returncode == 0 for u in linux.UNITS}


def waiting():
    """Whether the lights wait for Autodarts to start (Windows, follow_autodarts)."""
    return bool(WINDOWS and _status()['waiting'])


def part_states():
    """{part: state in words} for diagnostics."""
    if WINDOWS:
        s = supervisor('status')
        if s is None:
            return {'DartGlow': 'not running'}
        state = ('not set up' if not s['ready'] else 'paused' if s['paused'] else
                 'waiting for Autodarts' if s['waiting'] else None)
        return {name: state or ('active' if on else 'starting') for name, on in s['parts'].items()}
    linux = _linux()
    return {u: linux.ctl('is-active', u, check=False, capture_output=True, text=True).stdout.strip()
            for u in linux.UNITS}


def caller_running():
    if WINDOWS:
        return bool(_status()['parts'].get('caller'))
    linux = _linux()
    return linux.ctl('is-active', '--quiet', linux.CALLER_UNIT, check=False).returncode == 0


def restart_caller(wait=True):
    """Restart a running Caller. wait=False only asks for it (used by the sign-in check, which
    itself runs as a part and must not wait for another one)."""
    if WINDOWS:
        _ask('restart', part='caller')
        return
    linux = _linux()
    if wait:
        linux.ctl('restart', linux.CALLER_UNIT)
    else:
        linux.ctl('--no-block', 'try-restart', linux.CALLER_UNIT)


def start_lights():
    """Start (or restart) every part with the saved settings."""
    if WINDOWS:
        from .config import load
        load(ready=True)  # the same check as on Linux, before anything changes
        _ask('start')
        return
    _linux().start()


def stop_lights():
    if WINDOWS:
        _ask('stop')
        return
    linux = _linux()
    linux.ctl('stop', *linux.UNITS, linux.SIGNIN_UNIT, check=False)


@contextlib.contextmanager
def lights_paused():
    """Stop the running parts for a moment (an effect preview) and start them again afterwards."""
    if WINDOWS:
        held = supervisor('hold') is not None
        try:
            yield
        finally:
            if held:
                supervisor('release')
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
    if WINDOWS:
        installer().start_supervisor()
        return
    linux = _linux()
    linux.ctl('enable', '--now', linux.WEB_UNIT, check=False)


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
    if WINDOWS:  # emptied when DartGlow starts, like XDG_RUNTIME_DIR at sign-in
        path = ROOT / 'run'
        path.mkdir(parents=True, exist_ok=True)
        return path
    return Path(os.environ['XDG_RUNTIME_DIR'])


def current_release():
    """The folder of the running DartGlow release. Linux: the 'current' symlink. Windows: the
    release named in current.txt, because installers may run with a protection that does not
    follow folder links made by a normal user."""
    if not WINDOWS:
        return ROOT / 'current'
    try:
        name = (ROOT / 'current.txt').read_text().strip()
    except OSError:
        return ROOT / 'current'  # a preview install from before current.txt (a junction)
    if not name or not all(ch.isalnum() or ch == '-' for ch in name):
        raise RuntimeError('Invalid current.txt')
    return ROOT / 'releases' / name


def tls_context():
    """TLS settings for the light service's connections to the Autodarts cloud. Linux: the system's
    certificates (aiohttp's default). Windows: certifi's list (installed with requests), because
    Python's OpenSSL can pick an expired certificate from the Windows store and then refuses
    api.autodarts.io."""
    if not WINDOWS:
        return True
    import ssl
    try:
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except ImportError:
        return ssl.create_default_context()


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


def jobs_available():
    """Whether the web app can install updates and go back here (not yet on Windows)."""
    return not WINDOWS


def job_running():
    if not WINDOWS:
        return subprocess.run(['systemctl', '--user', 'is-active', '--quiet', JOB], check=False).returncode == 0
    return False


def start_job(command, workdir, log):
    """Run an installer command apart from the web app (it restarts the web app itself); its
    output and finally 'exit=<code>' go to log."""
    if not jobs_available():
        raise RuntimeError('Not available on Windows yet')
    script = f'{command}; echo "exit=$?"'
    subprocess.run(['systemd-run', '--user', '--quiet', '--collect', f'--unit={JOB}',
                    f'--property=WorkingDirectory={workdir}', '--property=UMask=0077',
                    f'--property=StandardOutput=append:{log}', f'--property=StandardError=append:{log}',
                    '/bin/sh', '-c', script], check=True, capture_output=True, text=True, timeout=30)
