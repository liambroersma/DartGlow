"""The Windows supervisor: what systemd does for DartGlow on Linux.

One process, started when the user signs in to Windows (see windows.py). It runs the web app, the
lights (dartglow.proxy) and the Caller (dartglow.runtime caller) as child processes and starts them
again when they stop, runs the sign-in check on a timer, follows Autodarts when follow_autodarts is
on, shows the tray icon and switches the lights off when Windows shuts down or sleeps.

Other DartGlow processes (web app, sign-in check, terminal) control it through system.py, over a
connection on 127.0.0.1 that needs the key in STATE (a file only this Windows user can read).
The scheduling logic (Supervisor) has no Windows calls, so its tests run everywhere.
"""
import hmac
import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import threading
import time
import traceback
from .config import ROOT, load, save

STATE = ROOT / 'supervisor.json'
LOGS = ROOT / 'logs'
LIGHT_PARTS = ('caller', 'lights')
MODULES = {'web': ('dartglow.web',), 'lights': ('dartglow.proxy',), 'caller': ('dartglow.runtime', 'caller'),
           'signin': ('dartglow.auth',)}
RESTART_DELAY = {'web': 5, 'lights': 10, 'caller': 10}  # seconds, like the Linux units
SIGNIN_FIRST = 120   # the first sign-in check after the Caller starts (OnBootSec on Linux)
SIGNIN_TIMEOUT = 45  # like the Linux unit's TimeoutSec
AUTODARTS_MISSES = 5  # checks in a row without Autodarts before it counts as closed
HOLD_SECONDS = 60     # an effect preview gets the lights back after this at the latest
TICK = 2
# Starts a part's module from the current release. Python run by the installer (an embedded Python)
# ignores PYTHONPATH, so the release folder is passed as an argument instead.
BOOT = ('import runpy, sys; sys.path.insert(0, sys.argv[1]); module = sys.argv[2]; '
        "sys.argv = [module, *sys.argv[3:]]; runpy.run_module(module, run_name='__main__', alter_sys=True)")


def autodarts_running():
    """Whether Autodarts runs on this computer: its board service answers on port 3180."""
    try:
        with socket.create_connection(('127.0.0.1', 3180), timeout=0.5):
            return True
    except OSError:
        return False


def settings():
    """The saved settings, or None while they are missing or invalid."""
    try:
        return load()
    except (OSError, ValueError):
        return None


def ready(c):
    """Whether the lights can run: WLED and Board ID set and the Caller installed."""
    from . import system
    try:
        release = system.current_release()
    except RuntimeError:
        return False
    return bool(c and c['wled_ip'] and c['board_id']
                and (release / 'bin' / 'darts-caller' / system.executable('darts-caller')).is_file())


def log(text):
    try:
        LOGS.mkdir(parents=True, exist_ok=True)
        with (LOGS / 'supervisor.log').open('a', encoding='utf-8') as f:
            f.write(time.strftime('%Y-%m-%d %H:%M:%S ') + text + '\n')
    except OSError:
        pass


class Supervisor:
    """Which parts run, decided once per tick. spawn(name) starts a part and returns an object
    with poll() and stop(); the other functions are passed in so tests can replace them."""

    def __init__(self, spawn, autodarts=autodarts_running, lights_off=None, settings=settings, ready=ready,
                 clock=time.monotonic, cleanup=None):
        self.spawn, self.autodarts, self.settings, self.ready, self.clock = spawn, autodarts, settings, ready, clock
        self.lights_off = lights_off or (lambda: None)
        self.cleanup = cleanup or (lambda name: None)  # stops a part's programs that outlived it
        self.lock = threading.RLock()
        self.children = {}
        self.next_try = {}
        self.paused = False
        self.held = set()
        self.held_until = 0
        self.misses = AUTODARTS_MISSES  # Autodarts counts as closed until it is seen
        self.signin = None
        self.signin_started = 0
        self.next_signin = None
        self.state = {'ready': False, 'follow': True, 'autodarts': False}
        self.stopped = False
        self.on_quit = lambda: None  # the tray ends its message loop

    # -- what runs --------------------------------------------------------------------------
    def running(self, name):
        child = self.children.get(name)
        return child is not None and child.poll() is None

    def wanted(self):
        """Whether the light parts should run now."""
        s = self.state
        return s['ready'] and not self.paused and (not s['follow'] or s['autodarts'])

    def tick(self):
        off = False
        with self.lock:
            if self.stopped:
                return
            now = self.clock()
            c = self.settings()
            seen = self.autodarts()
            self.misses = 0 if seen else self.misses + 1
            was = self.wanted()
            self.state = {'ready': self.ready(c), 'follow': c['follow_autodarts'] if c else True,
                          'autodarts': self.misses < AUTODARTS_MISSES}
            want = self.wanted()
            # Autodarts was closed while the lights ran: they go off with it.
            off = was and not want and self.state['ready'] and not self.paused
            if self.held and now >= self.held_until:
                self.held.clear()
            self.keep('web', True, now)
            for name in LIGHT_PARTS:
                self.keep(name, want and name not in self.held, now)
            self.check_signin(c, now)
        if off:
            log('Autodarts closed: lights off')
            self.lights_off()

    def keep(self, name, on, now):
        child = self.children.get(name)
        if child is not None and child.poll() is not None:
            del self.children[name]
            child = None
            if on:
                log(f'{name} stopped; starting it again in {RESTART_DELAY[name]} s')
                self.next_try[name] = now + RESTART_DELAY[name]
        if on and child is None and now >= self.next_try.get(name, 0):
            try:
                self.cleanup(name)
                self.children[name] = self.spawn(name)
                if name == 'caller':
                    self.next_signin = now + SIGNIN_FIRST
            except OSError as exc:
                log(f'{name} could not start: {exc}')
                self.next_try[name] = now + RESTART_DELAY[name]
        elif not on and child is not None:
            self.stop_part(name)

    def stop_part(self, name):
        child = self.children.pop(name, None)
        if child is not None:
            child.stop()
            self.cleanup(name)
        self.next_try.pop(name, None)

    def check_signin(self, c, now):
        if self.signin is not None:
            if self.signin.poll() is None and now - self.signin_started < SIGNIN_TIMEOUT:
                return
            if self.signin.poll() is None:
                log('sign-in check took too long; stopped')
            self.signin.stop()
            self.signin = None
        if c and self.running('caller') and self.next_signin is not None and now >= self.next_signin:
            self.next_signin = now + c['auth_interval']
            try:
                self.signin, self.signin_started = self.spawn('signin'), now
            except OSError as exc:
                log(f'sign-in check could not start: {exc}')

    # -- what other DartGlow processes ask for ------------------------------------------------
    def control(self, action, body):
        with self.lock:
            if action == 'status':
                return {'parts': {name: self.running(name) for name in LIGHT_PARTS}, 'paused': self.paused,
                        'waiting': self.state['ready'] and not self.paused and not self.wanted(),
                        'ready': self.state['ready']}
            if action == 'start':  # with the saved settings: running parts start again
                self.paused = False
                self.held.clear()
                for name in LIGHT_PARTS:
                    self.stop_part(name)
            elif action == 'stop':
                self.paused = True
                for name in LIGHT_PARTS:
                    self.stop_part(name)
            elif action == 'restart':
                name = body.get('part')
                if name not in LIGHT_PARTS:
                    raise ValueError('Unknown part')
                if self.running(name):
                    self.stop_part(name)
            elif action == 'hold':  # an effect preview: the lights stop for a moment
                parts = [name for name in LIGHT_PARTS if self.running(name)]
                for name in parts:
                    self.stop_part(name)
                self.held.update(LIGHT_PARTS)
                self.held_until = self.clock() + HOLD_SECONDS
                return {'parts': parts}
            elif action == 'release':
                self.held.clear()
            elif action == 'quit_quietly':  # the installer replaces DartGlow; lights stay as they are
                self.shutdown(lights_off=False)
                self.on_quit()
                return {'ok': True}
            else:
                raise ValueError('Unknown action')
        self.tick()  # act now rather than at the next tick
        return {'ok': True}

    def shutdown(self, lights_off=True):
        """Stop every part (DartGlow quits, or Windows signs out or shuts down)."""
        with self.lock:
            self.stopped = True
            for name in list(self.children):
                self.stop_part(name)
            if self.signin is not None:
                self.signin.stop()
                self.signin = None
        if lights_off:
            self.lights_off()


# -- Windows: child processes in job objects ----------------------------------------------------

CREATE_NO_WINDOW = 0x08000000


def _kernel32():
    import ctypes
    from ctypes import wintypes
    k = ctypes.WinDLL('kernel32', use_last_error=True)
    k.CreateJobObjectW.restype = wintypes.HANDLE
    k.CreateJobObjectW.argtypes = (ctypes.c_void_p, wintypes.LPCWSTR)
    k.SetInformationJobObject.argtypes = (wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD)
    k.AssignProcessToJobObject.argtypes = (wintypes.HANDLE, wintypes.HANDLE)
    k.TerminateJobObject.argtypes = (wintypes.HANDLE, wintypes.UINT)
    k.CloseHandle.argtypes = (wintypes.HANDLE,)
    return k


def _job_limits():
    import ctypes
    from ctypes import wintypes

    class Basic(ctypes.Structure):
        _fields_ = [('PerProcessUserTimeLimit', ctypes.c_int64), ('PerJobUserTimeLimit', ctypes.c_int64),
                    ('LimitFlags', wintypes.DWORD), ('MinimumWorkingSetSize', ctypes.c_size_t),
                    ('MaximumWorkingSetSize', ctypes.c_size_t), ('ActiveProcessLimit', wintypes.DWORD),
                    ('Affinity', ctypes.c_size_t), ('PriorityClass', wintypes.DWORD),
                    ('SchedulingClass', wintypes.DWORD)]

    class Io(ctypes.Structure):
        _fields_ = [(n, ctypes.c_uint64) for n in ('Read', 'Write', 'Other', 'ReadBytes', 'WriteBytes', 'OtherBytes')]

    class Extended(ctypes.Structure):
        _fields_ = [('Basic', Basic), ('Io', Io), ('ProcessMemoryLimit', ctypes.c_size_t),
                    ('JobMemoryLimit', ctypes.c_size_t), ('PeakProcessMemoryUsed', ctypes.c_size_t),
                    ('PeakJobMemoryUsed', ctypes.c_size_t)]

    info = Extended()
    info.Basic.LimitFlags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    return info


class Child:
    """A part's process and everything it starts (the Caller program), stopped together."""

    def __init__(self, name):
        import ctypes
        python = Path(sys.executable).with_name('python.exe')
        python = python if python.exists() else Path(sys.executable)
        LOGS.mkdir(parents=True, exist_ok=True)
        path = LOGS / f'{name}.log'
        if path.exists() and path.stat().st_size > 2 * 1024 * 1024:
            path.replace(path.with_suffix('.old.log'))
        env = {**os.environ, 'PYTHONUNBUFFERED': '1', 'PYTHONIOENCODING': 'utf-8'}
        with path.open('ab') as out:
            from . import system
            release = str(system.current_release())
            self.process = subprocess.Popen([str(python), '-c', BOOT, release, *MODULES[name]], cwd=release, env=env,
                                            stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT,
                                            creationflags=CREATE_NO_WINDOW)
        k = _kernel32()
        self.job = k.CreateJobObjectW(None, None)
        info = _job_limits()
        if not (self.job and k.SetInformationJobObject(self.job, 9, ctypes.byref(info), ctypes.sizeof(info))
                and k.AssignProcessToJobObject(self.job, int(self.process._handle))):
            log(f'{name}: no job object (error {ctypes.get_last_error()}); stopping only the process itself')

    def poll(self):
        return self.process.poll()

    def stop(self):
        k = _kernel32()
        if self.job:
            k.TerminateJobObject(self.job, 1)
            k.CloseHandle(self.job)
            self.job = None
        if self.process.poll() is None:
            self.process.kill()
        try:
            self.process.wait(5)
        except subprocess.TimeoutExpired:
            pass


def stop_strays(name):
    """Stop programs that run from DartGlow's own folder but are no longer part of a running part.
    Windows may start the Caller program outside the part's job object (Python from the Microsoft
    Store is a packaged app), so stopping the part can leave it running; the next Caller then
    refuses to start because "darts-caller is already running". Only programs under ROOT."""
    if name == 'caller':
        stop_programs('darts-caller.exe', ROOT, 'a Caller program left running')


def stop_programs(image_name, folder, what):
    """Stop the running programs called image_name inside folder (Windows)."""
    import ctypes
    from ctypes import wintypes
    k = ctypes.WinDLL('kernel32', use_last_error=True)
    psapi = ctypes.WinDLL('psapi', use_last_error=True)
    k.OpenProcess.restype = wintypes.HANDLE
    k.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
    k.QueryFullProcessImageNameW.argtypes = (wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR,
                                             ctypes.POINTER(wintypes.DWORD))
    k.TerminateProcess.argtypes = (wintypes.HANDLE, wintypes.UINT)
    k.CloseHandle.argtypes = (wintypes.HANDLE,)
    pids = (wintypes.DWORD * 8192)()
    size = wintypes.DWORD()
    if not psapi.EnumProcesses(pids, ctypes.sizeof(pids), ctypes.byref(size)):
        return
    roots = {str(folder).lower() + os.sep, str(Path(folder).resolve()).lower() + os.sep}
    suffix = os.sep + image_name.lower()
    for pid in pids[:size.value // ctypes.sizeof(wintypes.DWORD)]:
        handle = k.OpenProcess(0x1000 | 0x0001, False, pid)  # QUERY_LIMITED_INFORMATION | TERMINATE
        if not handle:
            continue
        try:
            path = ctypes.create_unicode_buffer(1024)
            length = wintypes.DWORD(1024)
            if k.QueryFullProcessImageNameW(handle, 0, path, ctypes.byref(length)):
                image = path.value.lower()
                if image.endswith(suffix) and any(image.startswith(r) for r in roots):
                    log(f'stopping {what} (pid {pid})')
                    k.TerminateProcess(handle, 1)
        finally:
            k.CloseHandle(handle)


def lights_off():
    try:
        from .runtime import lights_off as off
        off()
    except Exception as exc:  # unreachable controllers must not stop a shutdown
        log(f'lights off failed: {type(exc).__name__}')


# -- the control connection ---------------------------------------------------------------------

def serve(supervisor):
    key = secrets.token_urlsafe(32)

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            if not hmac.compare_digest(self.headers.get('X-DartGlow-Key', ''), key) or self.path != '/control':
                return self.answer(403, {'error': 'forbidden'})
            try:
                body = json.loads(self.rfile.read(min(int(self.headers.get('Content-Length', 0)), 65536)) or b'{}')
                self.answer(200, supervisor.control(body.get('action'), body))
            except (ValueError, TypeError, AttributeError) as exc:
                self.answer(400, {'error': str(exc)})

        def answer(self, code, data):
            raw = json.dumps(data).encode()
            self.send_response(code)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    temp = STATE.with_suffix('.tmp')
    temp.write_text(json.dumps({'port': server.server_address[1], 'key': key, 'pid': os.getpid()}))
    os.replace(temp, STATE)
    return server


# -- the tray icon ------------------------------------------------------------------------------

TEXT = {
    'en': {'open': 'Open DartGlow', 'pause': 'Pause lights', 'start': 'Start lights',
           'follow': 'Start and stop with Autodarts', 'code': 'Show pairing code', 'quit': 'Quit DartGlow',
           'running': 'Lights on', 'waiting': 'Waiting for Autodarts', 'paused': 'Paused',
           'setup': 'Set up DartGlow in the web app', 'starting': 'Starting',
           'pairing': 'Your one-time pairing code: {code}\n\nOpen DartGlow, enter it and choose your own password. Do not share it.',
           'reset': 'Reset password…',
           'reset_ask': 'Forget the DartGlow password and sign out every phone and browser?\n\nDartGlow then opens with a new pairing code, and you choose a new password.',
           'busy': 'DartGlow is busy with another change. Try again in a moment.'},
    'nl': {'open': 'DartGlow openen', 'pause': 'Lichten pauzeren', 'start': 'Lichten starten',
           'follow': 'Starten en stoppen met Autodarts', 'code': 'Koppelcode tonen', 'quit': 'DartGlow afsluiten',
           'running': 'Lichten aan', 'waiting': 'Wacht op Autodarts', 'paused': 'Gepauzeerd',
           'setup': 'Stel DartGlow in via de web-app', 'starting': 'Bezig met starten',
           'pairing': 'Je eenmalige koppelcode: {code}\n\nOpen DartGlow, vul hem in en kies je eigen wachtwoord. Deel hem met niemand.',
           'reset': 'Wachtwoord opnieuw instellen…',
           'reset_ask': 'Het DartGlow-wachtwoord vergeten en elke telefoon en browser afmelden?\n\nDartGlow opent dan met een nieuwe koppelcode en je kiest een nieuw wachtwoord.',
           'busy': 'DartGlow is bezig met een andere wijziging. Probeer het zo nog eens.'},
    'de': {'open': 'DartGlow öffnen', 'pause': 'Lichter pausieren', 'start': 'Lichter starten',
           'follow': 'Mit Autodarts starten und beenden', 'code': 'Kopplungscode zeigen', 'quit': 'DartGlow beenden',
           'running': 'Lichter an', 'waiting': 'Wartet auf Autodarts', 'paused': 'Pausiert',
           'setup': 'DartGlow in der Web-App einrichten', 'starting': 'Wird gestartet',
           'pairing': 'Dein einmaliger Kopplungscode: {code}\n\nÖffne DartGlow, gib ihn ein und wähle dein eigenes Passwort. Teile ihn mit niemandem.',
           'reset': 'Passwort zurücksetzen…',
           'reset_ask': 'Das DartGlow-Passwort vergessen und alle Handys und Browser abmelden?\n\nDartGlow öffnet sich dann mit einem neuen Kopplungscode, und du wählst ein neues Passwort.',
           'busy': 'DartGlow ist mit einer anderen Änderung beschäftigt. Versuche es gleich noch einmal.'},
}


def app_url():
    """The web app on this computer, signed in by a one-time link (or with the pairing code filled
    in while no password has been chosen)."""
    from . import access
    if access.claimed():
        return 'http://localhost:8089/#signin=' + access.local_link()
    code = access.pairing_code()
    return 'http://localhost:8089/' + ('#pair=' + code if code else '')


def app_window():
    """DartGlow.exe, the DartGlow window the setup program installs next to its Python
    (packaging/windows/shell); None when DartGlow runs from source."""
    window = Path(sys.executable).resolve().parent.parent / 'DartGlow.exe'
    return window if window.is_file() else None


def open_app():
    """DartGlow in a window of its own: DartGlow.exe, which shows the web app with Windows' WebView2
    (it does not start Edge, so tools that send Edge to another browser don't interfere). From
    source: Edge or Chrome in app mode, otherwise the standard browser."""
    url = app_url()
    window = app_window()
    if window:
        subprocess.Popen([str(window), url], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL)
        return
    folders = [os.environ.get(v) for v in ('ProgramFiles(x86)', 'ProgramFiles', 'LOCALAPPDATA')]
    for folder in filter(None, folders):
        for browser in (Path(folder) / 'Microsoft/Edge/Application/msedge.exe',
                        Path(folder) / 'Google/Chrome/Application/chrome.exe'):
            if browser.is_file():
                subprocess.Popen([str(browser), '--app=' + url, '--window-size=1100,820'],
                                 stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                return
    os.startfile(url)


def language():
    try:
        import ctypes
        primary = ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3ff
        return {0x13: 'nl', 0x07: 'de'}.get(primary, 'en')
    except (AttributeError, OSError):
        return 'en'


GREEN, RED = (47, 211, 107), (229, 62, 62)  # lights on; stopped (paused, Autodarts closed, not set up)


ICON_SIZES = (16, 24, 32, 48, 64, 256)


def ring_rows(size, rgb):
    """The DartGlow logo, a ring (as dartglow/static/logo.svg): rows of RGBA pixels, top first."""
    middle, radius, half = (size - 1) / 2, size * 0.36, size * 0.0625
    rows = []
    for y in range(size):
        row = bytearray()
        for x in range(size):
            d = ((x - middle) ** 2 + (y - middle) ** 2) ** 0.5
            alpha = max(0.0, min(1.0, half + 0.5 - abs(d - radius)))  # smooth at the edges
            row += bytes((*rgb, int(alpha * 255)))
        rows.append(bytes(row))
    return rows


def ring_image(size, rgb):
    """The ring as an .ico image: a 32-bit bitmap, or PNG from 256 pixels (as Windows expects)."""
    rows = ring_rows(size, rgb)
    if size >= 256:
        import struct
        import zlib

        def chunk(kind, data):
            return struct.pack('>I', len(data)) + kind + data + struct.pack('>I', zlib.crc32(kind + data))
        raw = b''.join(b'\0' + row for row in rows)
        return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', size, size, 8, 6, 0, 0, 0))
                + chunk(b'IDAT', zlib.compress(raw, 9)) + chunk(b'IEND', b''))
    pixels = b''.join(bytes(b for i in range(0, len(row), 4) for b in (row[i + 2], row[i + 1], row[i], row[i + 3]))
                      for row in reversed(rows))  # BGRA, stored bottom-up
    mask = bytes((size + 31) // 32 * 4 * size)  # 1 bit per pixel, rows padded to 4 bytes; alpha decides
    header = (40).to_bytes(4, 'little') + size.to_bytes(4, 'little') + (2 * size).to_bytes(4, 'little') \
        + (1).to_bytes(2, 'little') + (32).to_bytes(2, 'little') + bytes(24)
    return header + pixels + mask


def icon_file(path, rgb=GREEN, sizes=ICON_SIZES):
    """The ring logo in one color as an .ico file with several sizes (no image files in the
    repository): the tray (green or red), DartGlow.exe, the setup program and the Start menu."""
    images = [ring_image(size, rgb) for size in sizes]
    offset = 6 + 16 * len(images)
    entries = b''
    for size, image in zip(sizes, images):
        entries += bytes((size % 256, size % 256, 0, 0)) + (1).to_bytes(2, 'little') \
            + (32).to_bytes(2, 'little') + len(image).to_bytes(4, 'little') + offset.to_bytes(4, 'little')
        offset += len(image)
    path.write_bytes(b'\0\0\1\0' + len(images).to_bytes(2, 'little') + entries + b''.join(images))
    return path


class Tray:
    """The notification-area icon and the hidden window that hears Windows shut down."""

    WM_APP_TRAY = 0x8001
    WM_APP_QUIT = 0x8002

    def __init__(self, supervisor):
        import ctypes
        from ctypes import wintypes
        self.ctypes, self.w = ctypes, wintypes
        self.supervisor = supervisor
        self.text = TEXT[language()]
        self.taskbar_created = self.hwnd = self.icon = None  # Windows sends messages while the window is made
        self.tip = ''
        u = self.user32 = ctypes.WinDLL('user32', use_last_error=True)
        self.shell32 = ctypes.WinDLL('shell32', use_last_error=True)
        LRESULT = ctypes.c_ssize_t
        self.WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
        u.DefWindowProcW.restype = LRESULT
        u.DefWindowProcW.argtypes = (wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
        u.CreateWindowExW.restype = wintypes.HWND
        u.CreateWindowExW.argtypes = (wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
                                      ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                      wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID)
        u.LoadImageW.restype = wintypes.HANDLE
        u.LoadImageW.argtypes = (wintypes.HINSTANCE, wintypes.LPCWSTR, wintypes.UINT, ctypes.c_int, ctypes.c_int, wintypes.UINT)
        u.CreatePopupMenu.restype = wintypes.HMENU
        u.AppendMenuW.argtypes = (wintypes.HMENU, wintypes.UINT, ctypes.c_size_t, wintypes.LPCWSTR)
        u.TrackPopupMenu.argtypes = (wintypes.HMENU, wintypes.UINT, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                     wintypes.HWND, ctypes.c_void_p)
        u.DestroyMenu.argtypes = (wintypes.HMENU,)
        u.SetMenuDefaultItem.argtypes = (wintypes.HMENU, wintypes.UINT, wintypes.UINT)
        u.SetForegroundWindow.argtypes = (wintypes.HWND,)
        u.PostMessageW.argtypes = (wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
        u.MessageBoxW.argtypes = (wintypes.HWND, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.UINT)
        u.GetMessageW.argtypes = (ctypes.c_void_p, wintypes.HWND, wintypes.UINT, wintypes.UINT)
        u.TranslateMessage.argtypes = (ctypes.c_void_p,)
        u.DispatchMessageW.argtypes = (ctypes.c_void_p,)
        u.RegisterWindowMessageW.argtypes = (wintypes.LPCWSTR,)
        u.RegisterWindowMessageW.restype = wintypes.UINT

        class WNDCLASS(ctypes.Structure):
            _fields_ = [('style', wintypes.UINT), ('lpfnWndProc', self.WNDPROC), ('cbClsExtra', ctypes.c_int),
                        ('cbWndExtra', ctypes.c_int), ('hInstance', wintypes.HINSTANCE), ('hIcon', wintypes.HICON),
                        ('hCursor', wintypes.HANDLE), ('hbrBackground', wintypes.HBRUSH),
                        ('lpszMenuName', wintypes.LPCWSTR), ('lpszClassName', wintypes.LPCWSTR)]

        class NOTIFYICONDATA(ctypes.Structure):
            _fields_ = [('cbSize', wintypes.DWORD), ('hWnd', wintypes.HWND), ('uID', wintypes.UINT),
                        ('uFlags', wintypes.UINT), ('uCallbackMessage', wintypes.UINT), ('hIcon', wintypes.HICON),
                        ('szTip', wintypes.WCHAR * 128), ('dwState', wintypes.DWORD), ('dwStateMask', wintypes.DWORD),
                        ('szInfo', wintypes.WCHAR * 256), ('uVersion', wintypes.UINT),
                        ('szInfoTitle', wintypes.WCHAR * 64), ('dwInfoFlags', wintypes.DWORD),
                        ('guidItem', ctypes.c_byte * 16), ('hBalloonIcon', wintypes.HICON)]
        self.NOTIFYICONDATA = NOTIFYICONDATA
        self.shell32.Shell_NotifyIconW.argtypes = (wintypes.DWORD, ctypes.POINTER(NOTIFYICONDATA))

        self.proc = self.WNDPROC(self.window_proc)  # kept: Windows calls it for the window's life
        cls = WNDCLASS(lpfnWndProc=self.proc, lpszClassName='DartGlowTray')
        u.RegisterClassW(ctypes.byref(cls))
        self.hwnd = u.CreateWindowExW(0, 'DartGlowTray', 'DartGlow', 0, 0, 0, 0, 0, None, None, None, None)
        self.taskbar_created = u.RegisterWindowMessageW('TaskbarCreated')
        small = u.GetSystemMetrics(49) or 16  # SM_CXSMICON: the tray's size at this display scale
        self.icons = {color: u.LoadImageW(None, str(icon_file(ROOT / f'dartglow-{color}.ico', rgb)), 1, small, small, 0x10)
                      for color, rgb in (('green', GREEN), ('red', RED))}
        self.color = 'red'
        self.icon = self.icons[self.color]
        self.add()

    def data(self, flags):
        nid = self.NOTIFYICONDATA()
        nid.cbSize = self.ctypes.sizeof(nid)
        nid.hWnd, nid.uID, nid.uFlags = self.hwnd, 1, flags
        nid.uCallbackMessage, nid.hIcon = self.WM_APP_TRAY, self.icon
        nid.szTip = ('DartGlow – ' + self.status())[:127]
        return nid

    def add(self):
        self.shell32.Shell_NotifyIconW(0, self.ctypes.byref(self.data(0x1 | 0x2 | 0x4)))  # NIM_ADD

    def refresh(self):
        tip = self.status()
        color = 'green' if tip == self.text['running'] else 'red'
        if (tip, color) != (self.tip, self.color):
            self.tip, self.color, self.icon = tip, color, self.icons[color]
            self.shell32.Shell_NotifyIconW(1, self.ctypes.byref(self.data(0x2 | 0x4)))  # NIM_MODIFY: icon, tip

    def remove(self):
        self.shell32.Shell_NotifyIconW(2, self.ctypes.byref(self.data(0)))  # NIM_DELETE

    def status(self):
        s = self.supervisor.control('status', {})
        if not s['ready']:
            return self.text['setup']
        if s['paused']:
            return self.text['paused']
        if s['waiting']:
            return self.text['waiting']
        return self.text['running'] if all(s['parts'].values()) else self.text['starting']

    def menu(self):
        u, s = self.user32, self.supervisor.control('status', {})
        c = settings()
        follow = c['follow_autodarts'] if c else True
        menu = u.CreatePopupMenu()
        u.AppendMenuW(menu, 0, 1, self.text['open'])
        u.AppendMenuW(menu, 0x800, 0, None)  # separator
        u.AppendMenuW(menu, 0 if s['ready'] else 0x1, 2, self.text['start' if s['paused'] else 'pause'])
        u.AppendMenuW(menu, 0x8 if follow else 0, 3, self.text['follow'])  # MF_CHECKED
        from .access import claimed
        # Before a password exists: the pairing code; after: reset it (as reset-password on Linux).
        u.AppendMenuW(menu, 0, 4, self.text['reset' if claimed() else 'code'])
        u.AppendMenuW(menu, 0x800, 0, None)
        u.AppendMenuW(menu, 0, 5, self.text['quit'])
        u.SetMenuDefaultItem(menu, 1, False)  # bold: what a left click does
        point = self.w.POINT()
        u.GetCursorPos(self.ctypes.byref(point))
        u.SetForegroundWindow(self.hwnd)
        choice = u.TrackPopupMenu(menu, 0x100 | 0x80 | 0x2, point.x, point.y, 0, self.hwnd, None)
        u.PostMessageW(self.hwnd, 0, 0, 0)
        u.DestroyMenu(menu)
        try:
            self.choose(choice, s, follow)
        except Exception:
            log('tray: ' + traceback.format_exc().strip().splitlines()[-1])

    def choose(self, choice, s, follow):
        from . import system
        if choice == 1:
            open_app()
        elif choice == 2:
            self.supervisor.control('start' if s['paused'] else 'stop', {})
        elif choice == 3:
            try:
                with system.locked():
                    c = load()
                    c['follow_autodarts'] = not follow
                    save(c)
            except BlockingIOError:
                self.message(self.text['busy'])
        elif choice == 4:
            from .access import claimed, pairing_code
            if not claimed():
                self.message(self.text['pairing'].format(code=pairing_code()))
            elif self.ask(self.text['reset_ask']):
                pairing_code(reset=True)
                open_app()  # opens with the new pairing code filled in
        elif choice == 5:
            self.quit()
        self.refresh()

    def message(self, text):
        self.user32.MessageBoxW(self.hwnd, text, 'DartGlow', 0x40)

    def ask(self, text):
        # MB_YESNO | MB_ICONWARNING | MB_DEFBUTTON2 (No is the default); IDYES is 6
        return self.user32.MessageBoxW(self.hwnd, text, 'DartGlow', 0x4 | 0x30 | 0x100) == 6

    def quit(self):
        self.remove()
        self.supervisor.shutdown()
        self.user32.PostQuitMessage(0)

    def window_proc(self, hwnd, msg, wparam, lparam):
        try:
            if msg == self.WM_APP_TRAY and lparam == 0x202:  # left click: open DartGlow
                open_app()
                return 0
            if msg == self.WM_APP_TRAY and lparam == 0x205:  # right click: the menu
                self.menu()
                return 0
            if msg == self.WM_APP_QUIT:  # asked from another thread (the installer)
                self.remove()
                self.user32.PostQuitMessage(0)
                return 0
            if msg == self.taskbar_created:  # Explorer restarted: the icon is gone
                self.add()
                return 0
            if msg == 0x11:  # WM_QUERYENDSESSION: Windows may shut down or sign out
                return 1
            if msg == 0x16 and wparam:  # WM_ENDSESSION: it does
                log('Windows signs out or shuts down: lights off')
                self.remove()
                self.supervisor.shutdown()
                return 0
            if msg == 0x218 and wparam == 4:  # WM_POWERBROADCAST, PBT_APMSUSPEND: going to sleep
                log('Windows goes to sleep: lights off')
                lights_off()
                return 1
        except Exception:
            log('window: ' + traceback.format_exc().strip().splitlines()[-1])
        return self.user32.DefWindowProcW(hwnd, msg, wparam, lparam)

    def run(self):
        msg = self.w.MSG()
        while self.user32.GetMessageW(self.ctypes.byref(msg), None, 0, 0) > 0:
            self.user32.TranslateMessage(self.ctypes.byref(msg))
            self.user32.DispatchMessageW(self.ctypes.byref(msg))


def single_instance(wait=10):
    """True for the only supervisor of this Windows user. A second one waits a moment (the previous
    one may still be ending, for example during an update) and then stops."""
    import ctypes
    k = ctypes.WinDLL('kernel32', use_last_error=True)
    k.CreateMutexW.restype = ctypes.c_void_p
    k.CreateMutexW.argtypes = (ctypes.c_void_p, ctypes.c_bool, ctypes.c_wchar_p)
    k.CloseHandle.argtypes = (ctypes.c_void_p,)
    deadline = time.monotonic() + wait
    while True:
        handle = k.CreateMutexW(None, False, 'Local\\DartGlowSupervisor')
        if ctypes.get_last_error() != 183:  # ERROR_ALREADY_EXISTS
            single_instance.handle = handle
            return True
        k.CloseHandle(handle)
        if time.monotonic() >= deadline:
            return False
        time.sleep(0.5)


def main():
    if sys.platform != 'win32':
        sys.exit('The supervisor is for Windows; Linux uses systemd (see linux.py).')
    if not single_instance():
        log(f'DartGlow is already running; this copy stops (pid {os.getpid()})')
        return
    ROOT.mkdir(parents=True, exist_ok=True)
    import shutil
    shutil.rmtree(ROOT / 'run', ignore_errors=True)  # system.runtime_dir(): short-lived state
    log(f'DartGlow starts (pid {os.getpid()})')
    supervisor = Supervisor(Child, lights_off=lights_off, cleanup=stop_strays)
    tray = Tray(supervisor)
    supervisor.on_quit = lambda: tray.user32.PostMessageW(tray.hwnd, Tray.WM_APP_QUIT, 0, 0)
    serve(supervisor)

    def loop():
        while not supervisor.stopped:
            try:
                supervisor.tick()
                tray.refresh()
            except Exception:
                log('tick: ' + traceback.format_exc().strip().splitlines()[-1])
            time.sleep(TICK)

    threading.Thread(target=loop, daemon=True).start()
    try:
        tray.run()
    finally:
        STATE.unlink(missing_ok=True)
        log('DartGlow stopped')


if __name__ == '__main__':
    main()
