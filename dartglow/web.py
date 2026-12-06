"""Home-network web app: setup, lights, effects and maintenance.

Runs as the dartglow-web user service on port 8089. The first visitor pairs with the
one-time code shown by the installer and chooses the owner password; browsers then
stay signed in through an HttpOnly session cookie.
"""
import contextlib
import hashlib
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import ipaddress
import json
from pathlib import Path
import socket
import os
import subprocess
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from . import access, audio, cli, discover, media, pulse, system, updates, voices
from .config import CONFIG, DEFAULT, controller, load, save, validate, led_count, local_board_id, wled, wled_presets

STATIC = Path(__file__).with_name('static')
PORT = 8089
COOKIE = 'dartglow_session'  # releases up to 0.9.0 used awled_session (signs in once again)
TOKENS = Path.home() / '.config/darts-caller/tokens.json'
PUBLIC = ('session', 'pair', 'login', 'local')
LOOPBACK = ('127.0.0.1', '::1')  # requests from this computer itself
PRIVATE = ('logout', 'password', 'status', 'config', 'apply', 'save', 'previous', 'preview',
           'leds', 'effects', 'presets', 'discover', 'diagnostics', 'start', 'stop',
           'updates', 'update', 'rollback', 'update_status', 'board',
           'voices', 'voice_remove', 'voice_download', 'voice_upload', 'caller_page', 'signin_state')
UPLOAD = 'voice_upload'  # a zip as the request body instead of JSON
# The installer takes the lock itself, and status must stay readable while it runs.
NO_LOCK = ('update', 'rollback', 'update_status')
# Only look at this computer, so they run next to other actions: waiting for the Caller's page, and
# whether the Caller has signed in (the web app asks while its sign-in page is open).
UNGATED = ('caller_page', 'signin_state')
CALLER_PORT = 8079  # Darts-Caller's own page: Autodarts sign-in, voices


def revision(settings):
    return hashlib.sha256(json.dumps(settings, sort_keys=True).encode()).hexdigest()


class Conflict(ValueError):
    pass


def active_units():
    return system.parts_running()


def status():
    """Everything the overview needs to say 'ready' or name the one next step."""
    c = load()
    result = {'configured': bool(c['wled_ip'] and c['board_id']), 'wled': None,
              'media': media.has_media(), 'signed_in': TOKENS.is_file(),
              'voice_installed': bool(c['caller_voice']) and (voices.media() / c['caller_voice']).is_dir(),
              'services': active_units(), 'waiting': system.waiting(), 'autodarts': False}
    if c['wled_ip']:
        try:
            info = wled(c, 'info', timeout=3)
            result['wled'] = {'name': str(info.get('name') or 'WLED')[:60],
                              'leds': info.get('leds', {}).get('count')}
        except (OSError, ValueError, AttributeError):
            result['wled'] = False
    result['extras'] = []
    for extra in c['extra_wled']:
        try:
            info = wled(controller(c, extra), 'info', timeout=3)
            result['extras'].append({'name': str(info.get('name') or 'WLED')[:60],
                                     'leds': info.get('leds', {}).get('count')})
        except (OSError, ValueError, AttributeError):
            result['extras'].append(False)
    try:
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open('http://127.0.0.1:3180/api/state', timeout=3) as r:
            result['autodarts'] = True
            state = json.loads(r.read(65536))
            # Whether the board reports single darts, which the dart pulse needs.
            result['darts'] = isinstance(state, dict) and pulse.dart_count(state) is not None
    except (OSError, ValueError):
        pass
    return result


def caller_running():
    return system.caller_running()


def restart_caller():
    # Darts-Caller reads its voices when it starts; only restart it when it is running.
    if not caller_running():
        return False
    system.restart_caller()
    return True


def restart_note(done):
    if restart_caller():
        return done + ' The Caller restarts to load your voices.'
    return done + ' The Caller loads it the next time your lights start.'


def save_checked(c, body):
    old = load()
    if body.get('revision') != revision(old):
        raise Conflict('Settings were changed somewhere else. Reload the page before saving.')
    save(old, CONFIG.with_name('config.previous.json'))
    save(c, CONFIG)
    return revision(c)


def caller_page_ready(timeout=20.0, port=CALLER_PORT):
    """Wait until Darts-Caller's page on this computer accepts connections (it starts a few seconds
    after the Caller, and Windows may first ask about network access)."""
    deadline = time.monotonic() + timeout
    while True:
        try:
            with socket.create_connection(('127.0.0.1', port), timeout=1):
                return True
        except OSError:
            if time.monotonic() >= deadline:
                return False
            time.sleep(0.5)


def perform(action, body):
    if action == 'status':
        return status()
    if action == 'config':
        c = load()
        return {'config': c, 'revision': revision(c), 'defaults': DEFAULT,
                'platform': 'windows' if system.WINDOWS else 'linux'}
    if action == 'previous':
        previous = CONFIG.with_name('config.previous.json')
        if not previous.exists():
            raise ValueError('There are no earlier settings to go back to yet.')
        return {'config': load(previous)}
    if action == 'diagnostics':
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            cli.diagnostics()
        return {'message': out.getvalue()}
    if action == 'discover':
        return {'devices': discover.scan()}
    if action == 'board':
        return {'board_id': local_board_id()}
    if action == 'caller_page':
        if not caller_page_ready():
            raise ValueError("The Caller's sign-in page is not answering yet. "
                             'The Caller may still be starting; try again in a moment.')
        return {'ready': True}
    if action == 'signin_state':
        return {'signed_in': TOKENS.is_file()}
    if action == 'updates':
        return updates.check()
    if action == 'update':
        updates.start_update()
        return {'message': 'Updating… This takes a minute or two. The page reconnects by itself.'}
    if action == 'rollback':
        updates.start_rollback()
        return {'message': 'Going back to the previous version… The page reconnects by itself.'}
    if action == 'update_status':
        return updates.status()
    if action == 'voices':
        return {'voices': voices.list_voices(), 'languages': voices.LANGUAGES, 'caller': caller_running(),
                'outputs': audio.outputs()}
    if action == 'voice_remove':
        voices.remove_voice(body.get('name'))
        return {'message': restart_note('Voice removed.')}
    if action == 'voice_download':
        voices.request_download(body.get('count'), body.get('language'))
        if restart_caller():
            return {'message': 'The Caller is downloading the voices now. They appear in the list in a few minutes.'}
        return {'message': 'The voices download the next time your lights start.'}
    if action == UPLOAD:
        added = voices.install_zip(body['path'], body['filename'])
        return {'message': restart_note('Voice pack added.'), 'name': added['name']}
    if action == 'start':
        system.start_lights()
        return {'message': 'Your lights are running with the saved settings.'}
    if action == 'stop':
        system.stop_lights()
        return {'message': 'Paused. Your lights stay off until you start them again.'}
    c = validate(body['config'], ready=action != 'save')
    if action == 'save':
        return {'revision': save_checked(c, body), 'message': 'Saved.'}
    if action == 'apply':
        new = save_checked(c, body)
        system.start_lights()
        return {'revision': new, 'applied': True, 'message': 'Saved and applied. Your board is using the new settings.'}
    if action == 'preview':
        # Preview drafts without persisting them. Always restores light state/services.
        cli.preview(body['event'], settings=c)
        return {'message': 'Test finished. Your previous lighting is back.'}
    if action == 'leds':
        c = dict(c, led_count=0)
        return {'count': led_count(c)}
    if action == 'effects':
        names = wled(c, 'eff')
        if not isinstance(names, list) or not all(isinstance(n, str) for n in names):
            raise ValueError('Your WLED returned an unexpected effect list.')
        return {'effects': names}
    if action == 'presets':
        return {'presets': wled_presets(c)}
    raise ValueError('Unknown action')


def friendly(exc):
    """Explain what to do, without exposing internals."""
    if isinstance(exc, Conflict):
        return 409, str(exc)
    if isinstance(exc, PermissionError):
        return 401, str(exc)
    if isinstance(exc, (urllib.error.URLError, TimeoutError, ConnectionError, socket.timeout)):
        return 503, ('Your WLED lights did not answer. Check that they are switched on and connected '
                     'to the same network, and that the WLED address is correct.')
    if isinstance(exc, subprocess.CalledProcessError):
        return 503, 'The light services could not be started. Open Maintenance and run the system check.'
    if isinstance(exc, ValueError) and not isinstance(exc, UnicodeError):
        message = str(exc)
        if 0 < len(message) <= 200 and '\n' not in message:
            return 400, message
    if isinstance(exc, (KeyError, TypeError, AttributeError, ValueError)):
        return 400, 'Some settings are not valid. Check the highlighted values and try again.'
    return 503, 'Something went wrong. Your settings were not lost. Open Maintenance and run the system check.'


class Throttle:
    """Slows down password and pairing guesses: 5 free tries, then growing pauses."""
    def __init__(self):
        self.failures = 0
        self.until = 0.0
        self.lock = threading.Lock()

    def remaining(self):
        return max(0, int(self.until - time.monotonic()) + 1) if time.monotonic() < self.until else 0

    def failed(self):
        with self.lock:
            self.failures += 1
            if self.failures >= 5:
                self.until = time.monotonic() + min(900, 30 * 2 ** (self.failures - 5))

    def succeeded(self):
        with self.lock:
            self.failures = 0
            self.until = 0.0


def allowed_names():
    name = socket.gethostname().split('.')[0].lower()
    return {'localhost', name, name + '.local'}


def make_server(port=PORT, host='0.0.0.0', store=None, local=None):
    store = store or access.STORE
    local = local or access.LOCAL
    gate = threading.Lock()
    throttle = Throttle()
    names = allowed_names()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass  # Never log credentials, settings or request paths.

        def setup(self):
            super().setup()
            self.connection.settimeout(10)

        def respond(self, status, data, mime='application/json', cookie=None):
            raw = json.dumps(data).encode() if mime == 'application/json' else data
            self.send_response(status)
            self.send_header('Content-Type', mime)
            self.send_header('Content-Length', str(len(raw)))
            self.send_header('Cache-Control', 'no-store')
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.send_header('Referrer-Policy', 'no-referrer')
            self.send_header('Content-Security-Policy', "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'" + self.frame_src())
            if cookie is not None:
                age = access.SESSION_DAYS * 86400 if cookie else 0
                self.send_header('Set-Cookie', f'{COOKIE}={cookie}; Max-Age={age}; Path=/; HttpOnly; SameSite=Strict')
            self.end_headers()
            self.wfile.write(raw)

        def frame_src(self):
            """The web caller tab may show Darts-Caller's page on this same computer, and nothing else."""
            if not self.host_allowed():
                return ''
            host = urllib.parse.urlsplit('//' + self.headers.get('Host')).hostname
            if not host or not set(host) <= set('abcdefghijklmnopqrstuvwxyz0123456789.-:'):
                return ''
            return f"; frame-src https://{'[' + host + ']' if ':' in host else host}:{CALLER_PORT}"

        def host_allowed(self):
            # Known names and IP literals only: blocks DNS-rebinding pages on other domains.
            try:
                parts = urllib.parse.urlsplit('//' + (self.headers.get('Host') or ''))
                if parts.port != self.server.server_port or not parts.hostname:
                    return False
            except ValueError:
                return False
            if parts.hostname in names:
                return True
            try:
                ipaddress.ip_address(parts.hostname)
                return True
            except ValueError:
                return False

        def session(self):
            try:
                morsel = SimpleCookie(self.headers.get('Cookie') or '').get(COOKIE)
            except CookieError:
                return None
            token = morsel.value if morsel else None
            return token if token and access.valid(token, store) else None

        def do_GET(self):
            if not self.host_allowed():
                return self.respond(403, {'error': 'Invalid host'})
            files = {'/': ('index.html', 'text/html; charset=utf-8'),
                     '/app.js': ('app.js', 'text/javascript; charset=utf-8'),
                     '/i18n.js': ('i18n.js', 'text/javascript; charset=utf-8'),
                     '/ring.js': ('ring.js', 'text/javascript; charset=utf-8'),
                     '/style.css': ('style.css', 'text/css; charset=utf-8'),
                     '/logo.svg': ('logo.svg', 'image/svg+xml')}
            if self.path not in files:
                return self.respond(404, {'error': 'Not found'})
            name, mime = files[self.path]
            self.respond(200, (STATIC / name).read_bytes(), mime)

        def read_upload(self):
            # Streams the zip to a private temporary file; only after sign-in (checked first).
            if self.headers.get('Content-Type') != 'application/zip' or self.headers.get('Transfer-Encoding'):
                raise LookupError(415, 'Choose a .zip file.')
            try:
                size = int(self.headers.get('Content-Length', '0'))
            except ValueError:
                raise LookupError(400, 'Invalid request size')
            if not 0 < size <= voices.MAX_UPLOAD:
                raise LookupError(413, 'This file is too large for a voice pack (more than 300 MB).')
            filename = urllib.parse.unquote(self.headers.get('X-Filename') or 'voice.zip')[:200]
            system.ROOT.mkdir(parents=True, exist_ok=True, mode=0o700)
            handle, path = tempfile.mkstemp(prefix='.voice-upload-', suffix='.zip', dir=system.ROOT)
            try:
                with os.fdopen(handle, 'wb') as out:
                    while size > 0:
                        chunk = self.rfile.read(min(size, 1 << 20))
                        if not chunk:
                            raise LookupError(400, 'The upload stopped. Try again.')
                        out.write(chunk); size -= len(chunk)
            except (LookupError, OSError, TimeoutError):
                Path(path).unlink(missing_ok=True)
                self.close_connection = True
                raise LookupError(400, 'The upload stopped. Try again.')
            return {'path': path, 'filename': filename}

        def read_body(self):
            if self.headers.get('Content-Type') != 'application/json' or self.headers.get('Transfer-Encoding'):
                self.close_connection = True
                raise LookupError(415, 'JSON required')
            try:
                size = int(self.headers.get('Content-Length', '0'))
            except ValueError:
                raise LookupError(400, 'Invalid request size')
            if not 0 < size <= 32768:
                self.close_connection = True
                if 32768 < size <= 1048576:  # read it away so the client gets the answer cleanly
                    try:
                        while size > 0:
                            size -= len(self.rfile.read(min(size, 65536)) or b'x' * size)
                    except (OSError, ValueError):
                        pass
                raise LookupError(413, 'Invalid request size')
            try:
                body = json.loads(self.rfile.read(size))
            except (ValueError, UnicodeError, TimeoutError):
                raise LookupError(400, 'Invalid JSON request')
            if not isinstance(body, dict):
                raise LookupError(400, 'Invalid JSON request')
            return body

        def account(self, action, body, token):
            if action == 'session':
                return self.respond(200, {'claimed': access.claimed(store), 'authenticated': bool(token),
                                          'device': socket.gethostname().split('.')[0][:63],
                                          'platform': 'windows' if system.WINDOWS else 'linux'})
            if action == 'logout':
                access.logout(token, store)
                return self.respond(200, {'message': 'Signed out.'}, cookie='')
            wait = throttle.remaining()
            if wait:
                return self.respond(429, {'error': f'Too many attempts. Try again in {wait} seconds.'})
            try:
                if action == 'pair':
                    fresh = access.pair(body.get('code', ''), body.get('password'), store)
                elif action == 'login':
                    fresh = access.login(body.get('password'), store)
                elif action == 'local':  # the tray icon's one-time link, only from this computer itself
                    if self.client_address[0] not in LOOPBACK:
                        raise PermissionError('This link only works on the computer DartGlow runs on.')
                    fresh = access.local_login(body.get('token'), store, local)
                else:
                    fresh = access.change_password(body.get('old'), body.get('new'), store)
            except PermissionError as exc:
                throttle.failed()
                return self.respond(401, {'error': str(exc)})
            throttle.succeeded()
            self.respond(200, {'message': 'Welcome.'}, cookie=fresh)

        def refuse(self, status, data):
            # Read a small unread body first, so the client is not cut off mid-request.
            try:
                size = int(self.headers.get('Content-Length', '0'))
                if 0 < size <= 32768:
                    self.rfile.read(size)
                else:
                    self.close_connection = True
            except (ValueError, OSError):
                self.close_connection = True
            self.respond(status, data)

        def do_POST(self):
            expected_origin = 'http://' + (self.headers.get('Host') or '')
            if not self.host_allowed() or self.headers.get('Origin') not in (None, expected_origin):
                return self.refuse(403, {'error': 'Invalid origin'})
            action = self.path.removeprefix('/api/')
            if self.path != '/api/' + action or action not in PUBLIC + PRIVATE:
                return self.refuse(404, {'error': 'Unknown action'})
            if action == UPLOAD:
                return self.upload()
            try:
                body = self.read_body()
            except LookupError as exc:
                return self.respond(exc.args[0], {'error': exc.args[1]})
            token = self.session()
            if action not in PUBLIC and not token:
                return self.respond(401, {'error': 'Please sign in again.', 'signin': True})
            try:
                if action in PUBLIC or action in ('logout', 'password'):
                    return self.account(action, body, token)
            except (ValueError, OSError) as exc:
                code, message = friendly(exc)
                return self.respond(code, {'error': message})
            if action in UNGATED:
                try:
                    return self.respond(200, perform(action, body))
                except Exception as exc:
                    code, message = friendly(exc)
                    return self.respond(code, {'error': message})
            if not gate.acquire(blocking=False):
                return self.respond(409, {'error': 'Another action is still running. Please wait a moment.'})
            try:
                if action in NO_LOCK:
                    result = perform(action, body)
                else:
                    with system.locked():
                        result = perform(action, body)
                self.respond(200, result)
            except BlockingIOError:
                self.respond(409, {'error': 'An update is running on your Autodarts computer. Try again when it has finished.'})
            except Exception as exc:
                code, message = friendly(exc)
                self.respond(code, {'error': message})
            finally:
                gate.release()

        def upload(self):
            if not self.session():
                return self.refuse(401, {'error': 'Please sign in again.', 'signin': True})
            if not gate.acquire(blocking=False):
                return self.refuse(409, {'error': 'Another action is still running. Please wait a moment.'})
            body = None
            try:
                self.connection.settimeout(60)  # a phone on Wi-Fi can pause between parts
                body = self.read_upload()
                with system.locked():
                    answer = 200, perform(UPLOAD, body)
            except LookupError as exc:
                self.close_connection = True
                answer = exc.args[0], {'error': exc.args[1]}
            except BlockingIOError:
                answer = 409, {'error': 'An update is running on your Autodarts computer. Try again when it has finished.'}
            except Exception as exc:
                code, message = friendly(exc)
                answer = code, {'error': message}
            finally:
                # The uploaded zip is removed before answering.
                if body:
                    Path(body['path']).unlink(missing_ok=True)
                gate.release()
            self.respond(*answer)

    server = ThreadingHTTPServer((host, port), Handler)
    server.daemon_threads = False  # Let preview restoration finish when stopping.
    return server


def main():
    system.supported()
    access.pairing_code()  # make sure a fresh install can be paired
    server = make_server()
    print('DartGlow web app is running:', ' or '.join(discover.web_addresses(PORT)), flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == '__main__':
    main()
