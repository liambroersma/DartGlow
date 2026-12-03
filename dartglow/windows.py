"""Windows lifecycle: install, start at sign-in, uninstall. The counterpart of linux.py.

DartGlow keeps the same folders as on Linux (~/.config/dartglow, ~/.local/share/dartglow), like
Darts-Caller keeps ~/.config/darts-caller: Python from the Microsoft Store would write AppData to a
private copy that other programs do not see. Releases are content-addressed like on Linux;
current.txt names the running one (see system.current_release).

Only DartGlow's own files are touched: the launcher carries MARKER and the Run value points to it.
"""
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import time
import uuid
from .config import ROOT, CONFIG, load, save, validate, write_raw
from .linux import MARKER, fetch, record_source, source_files
from .system import locked

LAUNCHER = ROOT / 'DartGlow.pyw'
RUN_KEY = r'Software\Microsoft\Windows\CurrentVersion\Run'
RUN_VALUE = 'DartGlow'
ARCH = 'windows-amd64'
DETACHED = 0x00000008 | 0x00000200  # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP


def supported():
    if sys.platform != 'win32':
        raise RuntimeError('This installer is for Windows')
    if sys.getwindowsversion().major < 10:
        raise RuntimeError('DartGlow needs Windows 10 or 11')
    if platform.machine().upper() not in ('AMD64', 'X86_64') or sys.maxsize < 2**32:
        raise RuntimeError('DartGlow needs 64-bit Windows on an Intel or AMD processor (Darts-Caller has no other Windows build)')
    from . import platforms
    platforms.check_python()
    return ARCH


def pythonw():
    """The windowless Python that runs DartGlow. For Python from the Microsoft Store this is the
    app's own alias, which stays valid when the Store updates Python."""
    path = Path(sys.executable).with_name('pythonw.exe')
    if not path.exists():
        raise RuntimeError('pythonw.exe is missing next to ' + sys.executable)
    return path


def launcher_text():
    return MARKER + LAUNCHER_BODY


LAUNCHER_BODY = r'''"""Starts DartGlow (the supervisor with the tray icon). Double-click to start it again."""
import sys
from pathlib import Path
root = Path.home() / '.local/share/dartglow'
sys.path.insert(0, str(root / 'releases' / (root / 'current.txt').read_text().strip()))
try:
    from dartglow.supervisor import main
    main()
except Exception:  # pythonw shows no errors: keep them in the log
    import time, traceback
    with (Path.home() / '.local/share/dartglow/logs/supervisor.log').open('a', encoding='utf-8') as f:
        f.write(time.strftime('%Y-%m-%d %H:%M:%S ') + 'DartGlow could not start:\n' + traceback.format_exc()
                + f'  search path: {sys.path}\n')
'''


def launcher_owned():
    return LAUNCHER.is_file() and LAUNCHER.read_text(encoding='utf-8', errors='replace').startswith(MARKER)


def run_command():
    return f'"{pythonw()}" "{LAUNCHER}"'


def read_run_value():
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            return winreg.QueryValueEx(key, RUN_VALUE)[0]
    except OSError:
        return None


def set_autostart(on):
    """Start DartGlow when this user signs in to Windows (the Run value), or stop doing so."""
    import winreg
    value = read_run_value()
    if value is not None and str(LAUNCHER) not in value:
        raise RuntimeError('Another program uses the name DartGlow at Windows sign-in; nothing changed')
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
        if on:
            winreg.SetValueEx(key, RUN_VALUE, 0, winreg.REG_SZ, run_command())
        elif value is not None:
            winreg.DeleteValue(key, RUN_VALUE)


def switch(target):
    """Make target the running release: current.txt names it, replaced in one step."""
    if target.parent != ROOT / 'releases':
        raise RuntimeError('Not a DartGlow release: ' + str(target))
    temp = ROOT / 'current.txt.new'
    temp.write_text(target.name)
    os.replace(temp, ROOT / 'current.txt')
    old = ROOT / 'current'
    if old.is_junction():  # the preview's folder link, replaced by current.txt
        os.rmdir(old)  # removes the link only, never the release it points to


def prune():
    """Keep the running release and the previous one; older releases (about 27 MB each, mostly
    Darts-Caller) and unfinished ones are removed."""
    from . import system
    keep = {system.current_release().resolve()}
    try:
        keep.add(Path((ROOT / 'previous').read_text().strip()).resolve())
    except OSError:
        pass
    releases = ROOT / 'releases'
    for folder in (releases.iterdir() if releases.is_dir() else ()):
        if folder.is_dir() and not folder.is_symlink() and not folder.is_junction() and folder.resolve() not in keep:
            shutil.rmtree(folder, ignore_errors=True)


def supervisor_running():
    from . import system
    return system.supervisor('status') is not None


def stop_supervisor():
    """Quit a running supervisor (parts stop, lights stay as they are) and wait until it has gone."""
    from . import system
    try:
        pid = int(json.loads(system.SUPERVISOR.read_text())['pid'])
    except (OSError, ValueError, KeyError, TypeError):
        pid = None
    if system.supervisor('quit_quietly') is None:
        return
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline and supervisor_running():
        time.sleep(0.5)
    if pid:  # until the process has really ended: a new one waits for it otherwise
        import ctypes
        k = ctypes.WinDLL('kernel32', use_last_error=True)
        k.OpenProcess.restype = ctypes.c_void_p
        handle = k.OpenProcess(0x00100000, False, pid)  # SYNCHRONIZE
        if handle:
            k.WaitForSingleObject(ctypes.c_void_p(handle), 15000)
            k.CloseHandle(ctypes.c_void_p(handle))


def close_windows():
    """Close open DartGlow windows, so the setup program can replace or remove DartGlow.exe."""
    from .supervisor import app_window, stop_programs
    window = app_window()
    if window:
        stop_programs(window.name, window.parent, 'a DartGlow window')


def start_supervisor():
    """Start DartGlow now, without waiting for the next sign-in, and wait until it answers."""
    if supervisor_running():
        return
    subprocess.Popen([str(pythonw()), str(LAUNCHER)], creationflags=DETACHED, close_fds=True,
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline:
        if supervisor_running():
            return
        time.sleep(0.5)
    raise RuntimeError('DartGlow did not start; see ' + str(ROOT / 'logs' / 'supervisor.log'))


def install(source, download_ok=False):
    supported()
    try:
        import aiohttp, requests  # noqa: F401  dependency preflight before modifications
    except ImportError:
        raise RuntimeError('DartGlow needs two Python packages. Install them with:\n'
                           f'  "{sys.executable}" -m pip install aiohttp requests')
    source = source.resolve()
    if LAUNCHER.exists() and not launcher_owned():
        raise RuntimeError('Existing file will not be overwritten: ' + str(LAUNCHER))
    with locked():
        from . import system
        old = system.current_release()
        old = old.resolve() if old.exists() else None
        c = load()
        validate(c)
        manifest = json.loads((source / 'upstream.lock.json').read_text(encoding='utf-8'))
        files, fingerprint = source_files(source)
        same = old and (old / 'source.digest').exists() and (old / 'source.digest').read_text() == fingerprint \
            and (old / 'complete').exists()
        if not same:
            if not download_ok:
                raise RuntimeError('Read docs/UPSTREAM.md; retry with --download-official to fetch the pinned '
                                   'Darts-Caller directly from its GitHub release')
            release = ROOT / 'releases' / fingerprint[:20]
            if release.exists():
                release = release.with_name(release.name + '-' + uuid.uuid4().hex[:8])
            stage = ROOT / 'releases' / ('stage-' + uuid.uuid4().hex)
            stage.mkdir(parents=True)
            try:
                for p in files:
                    dest = stage / p.relative_to(source)
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(p, dest)
                for name, item in manifest['components'].items():
                    component = stage / 'bin' / name
                    component.mkdir(parents=True)
                    executable = component / (name + '.exe')
                    before = old / 'bin' / name / executable.name if old else None
                    how = fetch(item['assets'][ARCH], executable, ARCH, item['repo'], item['tag'], before)
                    print(f'{name}: {"verified copy of the installed version" if how == "reused" else "downloaded and verified"}',
                          flush=True)
                if CONFIG.exists():
                    write_raw(CONFIG.read_bytes(), stage / 'previous-config.json')
                else:
                    save(c, stage / 'previous-config.json')
                (stage / 'source.digest').write_text(fingerprint)
                (stage / 'complete').write_text('verified\n')
                stage.rename(release)
            except BaseException:
                shutil.rmtree(stage, ignore_errors=True)
                raise
        was_running = supervisor_running()
        stop_supervisor()
        try:
            if not same:
                switch(release)
            save(c)
            for folder in ('media', 'media-shared'):
                (ROOT / folder).mkdir(exist_ok=True)
            LAUNCHER.write_text(launcher_text(), encoding='utf-8')
            set_autostart(True)
            if not same and old:
                (ROOT / 'previous').write_text(str(old))
        except BaseException:
            if not same:
                if old:
                    switch(old)
                shutil.rmtree(release, ignore_errors=True)
            if was_running or old:
                start_supervisor()
            raise
    record_source(source)
    prune()
    start_supervisor()
    if same:
        print('This version was already installed; settings preserved.')
    welcome()


def uninstall():
    """Stop DartGlow and no longer start it at sign-in. Settings, releases, voices and the
    Caller's sign-in are kept."""
    supported()
    value = read_run_value()
    if value is not None and str(LAUNCHER) not in value:
        raise RuntimeError('The DartGlow start entry was not made by DartGlow; nothing changed')
    if LAUNCHER.exists() and not launcher_owned():
        raise RuntimeError('Unknown file at ' + str(LAUNCHER) + '; nothing changed')
    with locked():
        stop_supervisor()
        close_windows()
        set_autostart(False)
        LAUNCHER.unlink(missing_ok=True)
    print('DartGlow removed. Settings, releases and sign-in preserved for recovery.')


def rollback():
    raise RuntimeError('Going back to the previous version is not available on Windows yet')


def enable_boot():
    print('Windows starts DartGlow when you sign in; there is nothing more to switch on.')


def welcome():
    from .access import pairing_code
    from .discover import web_addresses
    addresses = web_addresses(8089)
    code = pairing_code()
    print('\n  DartGlow is running: look for the green ring next to the clock.\n')
    print('  On this computer open:  http://localhost:8089')
    print('  On your phone (same network):  ' + addresses[0])
    if code:
        print('\n  Your one-time pairing code:  ' + code)
        print('  Enter it on that page and choose your own password. Do not share it.')
    else:
        print('\n  Sign in with the password you chose.')
    print('\n  Windows asks once whether Python may use the network: allow it for private networks,\n'
          '  so your phone can reach DartGlow and Darts-Caller can sign in.\n')


def main():
    """install --download-official | open | start | stop | uninstall. With --log, output goes to
    logs/install.log and the last line says what went wrong (the setup wizard shows it)."""
    action = sys.argv[1] if len(sys.argv) > 1 else ''
    if '--log' in sys.argv:
        (ROOT / 'logs').mkdir(parents=True, exist_ok=True)
        sys.stdout = sys.stderr = (ROOT / 'logs' / 'install.log').open('a', encoding='utf-8', buffering=1)
        print('\n' + time.strftime('%Y-%m-%d %H:%M:%S'), action)
    try:
        supported()
        if action == 'install':
            install(Path(__file__).resolve().parents[1], '--download-official' in sys.argv)
        elif action == 'uninstall':
            uninstall()
        elif action == 'open':  # the Start menu shortcut
            start_supervisor()
            from .supervisor import open_app
            open_app()
        elif action == 'start':
            start_supervisor()
            welcome()
        elif action == 'stop':  # before the setup program replaces DartGlow
            stop_supervisor()
            close_windows()
        else:
            sys.exit('Use: python -m dartglow.windows install --download-official | open | start | stop | uninstall')
    except (RuntimeError, ValueError, OSError) as exc:
        import traceback
        traceback.print_exc()
        message = str(exc) or type(exc).__name__
        if isinstance(exc, OSError) and not isinstance(exc, (FileNotFoundError, PermissionError)):
            message = 'No connection to the internet or GitHub. Check the connection and try again. (' + message + ')'
        print('ERROR: ' + message)
        sys.exit(1)


if __name__ == '__main__':
    main()
