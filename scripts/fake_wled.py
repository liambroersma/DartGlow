"""A pretend WLED controller for testing DartGlow's "More lights" without a second controller.

Run it on any computer in the same home network as your Autodarts computer (Python 3.11+, no extra
packages), then add that computer's address in DartGlow under Settings -> More lights. Every
command DartGlow sends is printed as one line: the color as a colored block, the effect, the
brightness. Nothing is sent anywhere; stop it with Ctrl+C.

    python scripts/fake_wled.py                 # listens on port 80, like a real WLED
    python scripts/fake_wled.py --leds 60       # pretend to have 60 LEDs (standard: 24)

DartGlow talks to WLED on port 80, so the fake needs that port. On Linux that needs sudo; on
Windows allow Python through the firewall (private networks) when Windows asks.
"""
import argparse
import copy
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import socket
import sys
import threading
import time

# Effect names this fake knows (index = effect id, like WLED's /json/eff). Enough for DartGlow's
# standard effects; an unknown name makes DartGlow skip the effect, just like on a real WLED.
EFFECTS = ['Solid', 'Blink', 'Breathe', 'Wipe', 'Wipe Random', 'Random Colors', 'Sweep', 'Dynamic',
           'Colorloop', 'Rainbow', 'Scan', 'Scan Dual', 'Fade', 'Theater', 'Theater Rainbow', 'Running',
           'Saw', 'Twinkle', 'Dissolve', 'Dissolve Rnd', 'Sparkle', 'Sparkle Dark', 'Sparkle+', 'Strobe',
           'Strobe Rainbow', 'Strobe Mega', 'Blink Rainbow', 'Android', 'Chase', 'Chase Random',
           'Chase Rainbow', 'Chase Flash', 'Chase Flash Rnd', 'Rainbow Runner', 'Colorful', 'Traffic Light',
           'Sweep Random', 'Chase 2', 'Aurora', 'Stream', 'Scanner', 'Lighthouse', 'Fireworks', 'Rain',
           'Tetrix', 'Fire Flicker', 'Gradient', 'Loading', 'Rolling Balls', 'Fairy', 'Two Dots', 'Fairytwinkle',
           'Running Dual', 'Halloween', 'Chase 3', 'Tri Wipe', 'Tri Fade', 'Lightning', 'ICU', 'Multi Comet',
           'Scanner Dual', 'Stream 2', 'Oscillate', 'Pride 2015', 'Juggle', 'Palette', 'Fire 2012', 'Colorwaves',
           'Bpm', 'Fill Noise', 'Noise 1', 'Noise 2', 'Noise 3', 'Noise 4', 'Colortwinkles', 'Lake', 'Meteor',
           'Meteor Smooth', 'Railway', 'Ripple', 'Twinklefox', 'Twinklecat', 'Halloween Eyes', 'Solid Pattern',
           'Solid Pattern Tri', 'Spots', 'Spots Fade', 'Glitter', 'Candle', 'Fireworks Starburst',
           'Fireworks 1D', 'Bouncing Balls', 'Sinelon', 'Sinelon Dual', 'Sinelon Rainbow', 'Popcorn', 'Drip',
           'Plasma', 'Percent', 'Ripple Rainbow', 'Heartbeat', 'Pacifica']


class Fake:
    def __init__(self, leds, name):
        self.leds, self.name = leds, name
        self.lock = threading.Lock()
        self.state = {'on': False, 'bri': 128, 'transition': 7, 'ps': -1,
                      'seg': [{'id': 0, 'start': 0, 'stop': leds, 'on': True, 'frz': False, 'fx': 0,
                               'sx': 128, 'ix': 128, 'pal': 0, 'col': [[255, 160, 0], [0, 0, 0], [0, 0, 0]]}]}

    def info(self):
        return {'ver': '0.15.0-fake', 'brand': 'WLED', 'name': self.name,
                'leds': {'count': self.leds}, 'product': 'DartGlow test controller'}

    def apply(self, command):
        """Merge a /json/state command like WLED does (only the fields DartGlow uses)."""
        with self.lock:
            for key in ('on', 'bri', 'transition'):
                if key in command:
                    self.state[key] = command[key]
            if 'ps' in command:
                self.state['ps'] = command['ps']
                self.state['on'] = command.get('on', True)
            segment = self.state['seg'][0]
            for update in command.get('seg', []):
                if update.get('id', 0) != 0:
                    continue
                for key, value in update.items():
                    if key == 'col':
                        for i, rgb in enumerate(value[:3]):
                            segment['col'][i] = list(rgb)
                    elif key != 'id':
                        segment[key] = value
                self.state['ps'] = -1
            return copy.deepcopy(self.state)


def block(rgb):
    r, g, b = (list(rgb) + [0, 0, 0])[:3]
    return f'\x1b[48;2;{r};{g};{b}m      \x1b[0m #{r:02x}{g:02x}{b:02x}'


def describe(command, state):
    """One readable line for a command DartGlow sent."""
    if command.get('on') is False and 'seg' not in command:
        return 'OFF'
    if 'ps' in command:
        return f'preset {command["ps"]}'
    if 'seg' not in command:  # the dart pulse changes only the brightness
        return f'brightness {command.get("bri")} (transition {command.get("transition", 0) * 100} ms)'
    segment = state['seg'][0]
    fx = segment['fx']
    effect = EFFECTS[fx] if isinstance(fx, int) and 0 <= fx < len(EFFECTS) else f'effect {fx}'
    colors = ' '.join(block(c) for c in segment['col'][:2] if any(c)) or block([0, 0, 0])
    kind = 'color' if fx == 0 else effect
    return f'{kind:<14} {colors}  brightness {state["bri"]}  LEDs 0-{segment.get("stop")}'


def handler(fake):
    class Handler(BaseHTTPRequestHandler):
        def send(self, data):
            body = json.dumps(data).encode()
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            path = self.path.split('?')[0]
            if path == '/json/info':
                return self.send(fake.info())
            if path == '/json/state':
                with fake.lock:
                    return self.send(fake.state)
            if path == '/json/eff':
                return self.send(EFFECTS)
            if path.startswith('/win'):  # older heartbeat call; nothing to show
                return self.send({})
            self.send_error(404)

        def do_POST(self):
            if self.path.split('?')[0] != '/json/state':
                return self.send_error(404)
            try:
                command = json.loads(self.rfile.read(min(int(self.headers.get('Content-Length', 0)), 65536)))
                if not isinstance(command, dict):
                    raise ValueError
            except ValueError:
                return self.send_error(400)
            state = fake.apply(command)
            print(time.strftime('%H:%M:%S'), describe(command, state), flush=True)
            self.send({'success': True})

        def log_message(self, *args):
            pass  # only the readable lines above

    return Handler


def own_address():
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(('192.0.2.1', 9))  # sends nothing; finds the home-network address
            return s.getsockname()[0]
    except OSError:
        return 'this computer'


def main(argv=None):
    parser = argparse.ArgumentParser(description='Pretend WLED controller for testing DartGlow.')
    parser.add_argument('--leds', type=int, default=24, help='number of LEDs to pretend (standard: 24)')
    parser.add_argument('--port', type=int, default=80, help='port (DartGlow needs 80; others only for tests)')
    parser.add_argument('--name', default='DartGlow test controller')
    args = parser.parse_args(argv)
    if not 1 <= args.leds <= 8192:
        parser.error('--leds must be 1 to 8192')
    if sys.platform == 'win32':
        import os
        os.system('')  # switches on colored output in the Windows console
    try:
        server = ThreadingHTTPServer(('0.0.0.0', args.port), handler(Fake(args.leds, args.name)))
    except PermissionError:
        sys.exit(f'Port {args.port} needs more rights here. On Linux, run it with sudo.')
    except OSError as e:
        sys.exit(f'Port {args.port} is in use or blocked ({e.strerror}). Stop the other program first.')
    print(f'Pretend WLED with {args.leds} LEDs is running.')
    print(f'In DartGlow: Settings -> More lights -> add {own_address()}, then Save & apply.')
    print('Waiting for DartGlow... (Ctrl+C stops)\n', flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print('\nStopped.')


if __name__ == '__main__':
    main()
