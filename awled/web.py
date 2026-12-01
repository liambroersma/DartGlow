"""Temporary loopback-only setup UI. Reach remotely through an SSH tunnel."""
import contextlib
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
from pathlib import Path
import secrets
import threading
from . import cli, linux
from .config import CONFIG, load, save, validate, led_count, wled

STATIC = Path(__file__).with_name('static')
PORT = 8089


def revision(settings):
    return hashlib.sha256(json.dumps(settings, sort_keys=True).encode()).hexdigest()


class Conflict(ValueError):
    pass


def perform(action, body):
    if action == 'config':
        c = load()
        return {'config': c, 'revision': revision(c)}
    if action == 'diagnostics':
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            cli.diagnostics()
        return {'message': out.getvalue()}
    if action == 'start':
        linux.start()
        return {'message': 'Services started/restarted using saved settings.'}
    if action == 'stop':
        linux.ctl('stop', *linux.UNITS, 'awled-auth.service')
        return {'message': 'Integration services stopped.'}
    c = validate(body['config'], ready=True)
    if action == 'save':
        old = load()
        if body.get('revision') != revision(old):
            raise Conflict('Settings changed elsewhere. Reload before saving.')
        save(old, CONFIG.with_name('config.previous.json'))
        save(c, CONFIG)
        return {'revision': revision(c), 'message': 'Saved. Select Start/restart to apply.'}
    if action == 'preview':
        # Preview drafts without persisting them. Always restores light state/services.
        cli.preview(body['event'], settings=c)
        return {'message': 'Preview complete. Previous WLED state and active services restored.'}
    if action == 'leds':
        c = dict(c, led_count=0)
        return {'count': led_count(c)}
    if action == 'effects':
        names = wled(c, 'eff')
        if not isinstance(names, list) or not all(isinstance(n, str) for n in names):
            raise ValueError('Invalid WLED effect list')
        return {'effects': names}
    raise ValueError('Unknown action')


def make_server(port=PORT, token=None):
    token = token or secrets.token_urlsafe(32)
    gate = threading.Lock()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass  # Never log bearer credentials, settings or request paths.

        def setup(self):
            super().setup()
            self.connection.settimeout(10)

        def respond(self, status, data, mime='application/json'):
            raw = json.dumps(data).encode() if mime == 'application/json' else data
            self.send_response(status)
            self.send_header('Content-Type', mime)
            self.send_header('Content-Length', str(len(raw)))
            self.send_header('Cache-Control', 'no-store')
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.send_header('Referrer-Policy', 'no-referrer')
            self.send_header('Content-Security-Policy', "default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
            self.end_headers()
            self.wfile.write(raw)

        def host_allowed(self):
            # Exact hosts also prevent DNS rebinding. Tunnel uses the same local port.
            return self.headers.get('Host') in (f'127.0.0.1:{self.server.server_port}', f'localhost:{self.server.server_port}')

        def do_GET(self):
            if not self.host_allowed():
                return self.respond(403, {'error': 'Invalid host'})
            files = {'/': ('index.html', 'text/html; charset=utf-8'),
                     '/app.js': ('app.js', 'text/javascript; charset=utf-8'),
                     '/style.css': ('style.css', 'text/css; charset=utf-8')}
            if self.path not in files:
                return self.respond(404, {'error': 'Not found'})
            name, mime = files[self.path]
            self.respond(200, (STATIC / name).read_bytes(), mime)

        def do_POST(self):
            expected_origin = 'http://' + (self.headers.get('Host') or '')
            if not self.host_allowed() or self.headers.get('Origin') not in (None, expected_origin):
                return self.respond(403, {'error': 'Invalid origin'})
            if not secrets.compare_digest(self.headers.get('Authorization', ''), 'Bearer ' + token):
                return self.respond(401, {'error': 'Open the session link shown in the Pi terminal.'})
            if self.headers.get('Content-Type') != 'application/json' or self.headers.get('Transfer-Encoding'):
                return self.respond(415, {'error': 'JSON required'})
            try:
                size = int(self.headers.get('Content-Length', '0'))
                if not 0 < size <= 32768:
                    return self.respond(413, {'error': 'Invalid request size'})
                body = json.loads(self.rfile.read(size))
                if not isinstance(body, dict):
                    raise ValueError('Expected an object')
            except (ValueError, UnicodeError, TimeoutError):
                return self.respond(400, {'error': 'Invalid JSON request'})
            action = self.path.removeprefix('/api/')
            if self.path != '/api/' + action or action not in ('config','save','preview','leds','effects','diagnostics','start','stop'):
                return self.respond(404, {'error': 'Unknown action'})
            if not gate.acquire(blocking=False):
                return self.respond(409, {'error': 'An operation is running. Please wait.'})
            try:
                with linux.locked():
                    result = perform(action, body)
                self.respond(200, result)
            except Conflict as exc:
                self.respond(409, {'error': str(exc)})
            except (ValueError, KeyError, TypeError, AttributeError):
                self.respond(400, {'error': 'Invalid settings or unsupported preview. Check IP, Board ID, ranges and effect syntax.'})
            except Exception:
                self.respond(503, {'error': 'Operation failed. Check WLED, services and the local diagnostics. A preview attempts to restore state and services even on failure.'})
            finally:
                gate.release()

    server = ThreadingHTTPServer(('127.0.0.1', port), Handler)
    server.daemon_threads = False  # Let preview restoration finish when closing the UI.
    return server, token


def main():
    linux.supported()
    server, token = make_server()
    print('Web setup is running until you press Ctrl+C. Integration services continue normally.')
    print('From your PC, open an SSH tunnel: ssh -N -L 8089:127.0.0.1:8089 <user>@<pi-ip>')
    print('Then open this private session link in your PC browser (do not share it):')
    print(f'http://127.0.0.1:{PORT}/#token={token}', flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print('\nClosing web setup; waiting for any preview recovery to finish.')
    finally:
        server.server_close()


if __name__ == '__main__':
    main()
