"""Updates and rollback from the web app, without a terminal.

The installer records the folder it was run from (the git clone). Checking fetches that clone's
origin; installing fast-forwards it and runs the normal installer. Installer and rollback run in a
separate transient systemd user unit, because they restart the web app itself; their output goes
to a private log file that the web app reads for progress.
"""
import os
from pathlib import Path
import re
import subprocess
from .config import ROOT

SOURCE_FILE = ROOT / 'source-path'
LOG = ROOT / 'update.log'
JOB = 'dartglow-update.service'
GIT_ENV = {**os.environ, 'GIT_TERMINAL_PROMPT': '0', 'LC_ALL': 'C'}


def source_dir():
    """The recorded git clone, or None when DartGlow was not installed from one."""
    try:
        path = Path(SOURCE_FILE.read_text().strip())
    except OSError:
        return None
    return path if path.is_absolute() and (path / '.git').exists() and (path / 'install.sh').is_file() else None


def git(source, *args, timeout=60):
    return subprocess.run(['git', '-C', str(source), *args], capture_output=True, text=True,
                          timeout=timeout, env=GIT_ENV, check=True).stdout.strip()


def check():
    """Fetch and compare with origin/main. Changes are this project's own commit subjects."""
    source = source_dir()
    if source is None:
        raise ValueError('DartGlow was not installed from a git download, so it cannot update itself here.')
    try:
        git(source, 'fetch', '--quiet', 'origin', 'main')
    except subprocess.CalledProcessError:
        raise ValueError('Could not reach GitHub to check for updates. Check the internet connection and try again.')
    except subprocess.TimeoutExpired:
        raise ValueError('Checking for updates took too long. Try again later.')
    count = int(git(source, 'rev-list', '--count', 'HEAD..origin/main') or 0)
    changes = git(source, 'log', '--format=%s', '-n', '20', 'HEAD..origin/main').splitlines() if count else []
    dirty = bool(git(source, 'status', '--porcelain', '--untracked-files=no'))
    return {'available': count, 'changes': [c[:120] for c in changes], 'blocked': dirty,
            'can_roll_back': (ROOT / 'previous').exists(), 'running': running()}


def running():
    return subprocess.run(['systemctl', '--user', 'is-active', '--quiet', JOB], check=False).returncode == 0


def launch(command, workdir):
    """Run an installer command in its own transient unit; output and exit code go to the log."""
    if running():
        raise ValueError('An update is already running.')
    LOG.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    LOG.write_text('')
    LOG.chmod(0o600)
    script = f'{command}; echo "exit=$?"'
    subprocess.run(['systemd-run', '--user', '--quiet', '--collect', f'--unit={JOB}',
                    f'--property=WorkingDirectory={workdir}', '--property=UMask=0077',
                    f'--property=StandardOutput=append:{LOG}', f'--property=StandardError=append:{LOG}',
                    '/bin/sh', '-c', script], check=True, capture_output=True, text=True, timeout=30)


def start_update():
    source = source_dir()
    if source is None:
        raise ValueError('DartGlow was not installed from a git download, so it cannot update itself here.')
    if git(source, 'status', '--porcelain', '--untracked-files=no'):
        raise ValueError('The downloaded DartGlow files were changed by hand, so the update was not started.')
    try:
        git(source, 'merge', '--ff-only', '--quiet', 'origin/main')
    except subprocess.CalledProcessError:
        raise ValueError('The update could not be applied to the downloaded files. Run the update once in the terminal.')
    launch('/usr/bin/python3 -m dartglow.linux install --download-official', source)


def start_rollback():
    if not (ROOT / 'previous').exists():
        raise ValueError('There is no previous version to go back to.')
    launch('/usr/bin/python3 -m dartglow.linux rollback', ROOT / 'current')


def status():
    """{'running', 'done', 'ok', 'last'}: progress for the web app, from the log of the last job."""
    try:
        lines = [l for l in LOG.read_text().splitlines() if l.strip()]
    except OSError:
        lines = []
    exit_line = next((l for l in reversed(lines) if re.fullmatch(r'exit=\d+', l)), None)
    last = next((l for l in reversed(lines) if not re.fullmatch(r'exit=\d+', l)), '')
    return {'running': running(), 'done': exit_line is not None, 'ok': exit_line == 'exit=0', 'last': last[-160:]}
