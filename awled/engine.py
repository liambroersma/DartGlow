"""DartGlow's own effect engine: Darts-Caller events in, WLED effects out.

An independent implementation (no Darts-WLED code) of what Darts-WLED does for DartGlow:
listen to Darts-Caller's Socket.IO events, decide which moment it is, and build the WLED
state for that moment's effect. The proxy plays it and returns to the status color.
"""
import asyncio
import random
import re
import time
from .config import OFF, ROOT

EVENT_LOG = ROOT / 'caller-events.log'
CALLER_URLS = ('ws://127.0.0.1:8079', 'wss://127.0.0.1:8079')

# Darts-WLED color names offered by the web app, with their X11 RGB values.
COLOR_NAMES = {'red1': [255, 0, 0], 'darkorange1': [255, 127, 0], 'orange': [255, 165, 0], 'gold1': [255, 215, 0],
    'yellow1': [255, 255, 0], 'green1': [0, 255, 0], 'springgreen1': [0, 255, 127], 'dodgerblue1': [30, 144, 255],
    'blue': [0, 0, 255], 'purple1': [155, 48, 255], 'magenta': [255, 0, 255], 'deeppink1': [255, 20, 147],
    'white': [255, 255, 255],
    # A few more names that appear in older settings and community profiles.
    'red': [255, 0, 0], 'green': [0, 255, 0], 'yellow': [255, 255, 0], 'purple': [160, 32, 240],
    'orange1': [255, 165, 0], 'lightgoldenrodyellow': [250, 250, 210], 'deepskyblue1': [0, 191, 255],
    'chartreuse1': [127, 255, 0], 'tomato1': [255, 99, 71], 'cyan': [0, 255, 255], 'pink': [255, 192, 203]}


def number(value):
    """Darts-Caller sends numbers as strings; return an int or None."""
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return None


def effect_on(c, key):
    return key in c['effects'] and c['effects'][key].strip().lower() != OFF


def score_moment(total, c):
    """The moment for a turn total: an exact score first, then the 100–139 / 140–179 ranges."""
    if effect_on(c, f'score_{total}'):
        return f'score_{total}'
    for key, low, high in (('score_100_139', 100, 139), ('score_140_179', 140, 179)):
        if low <= total <= high and effect_on(c, key):
            return key
    return None


class TurnTracker:
    """Turns Darts-Caller events into moments: score_N, bust, high_finish, game_won, match_won."""

    def __init__(self):
        self.darts = {}

    def handle(self, message, c):
        if not isinstance(message, dict):
            return None
        event = str(message.get('event', '')).lower()
        game = message.get('game') if isinstance(message.get('game'), dict) else {}
        single = re.fullmatch(r'dart([123])-thrown', event)
        if event == 'darts-thrown' or single:
            # Per dart; dart1/2/3-thrown and darts-thrown may both arrive, so key by dart number.
            n = number(game.get('dartNumber')) or (int(single.group(1)) if single else None)
            value = number(game.get('dartValue'))
            if n is None or value is None or not 1 <= n <= 3:
                return None
            if n == 1:
                self.darts = {}
            self.darts[n] = value
            if n == 3 and len(self.darts) == 3 and str(game.get('mode', '')).lower() == 'x01':
                return score_moment(sum(self.darts.values()), c)
            return None
        if event in ('darts-pulled', 'game-started', 'match-started'):
            self.darts = {}
            return None
        if event == 'busted':
            self.darts = {}
            return 'bust' if effect_on(c, 'bust') else None
        if event == 'game-won':
            self.darts = {}
            last_turn = number(game.get('dartsThrownValue'))
            if last_turn is not None and last_turn >= c['high_finish_min'] and effect_on(c, 'high_finish'):
                return 'high_finish'
            return 'game_won' if effect_on(c, 'game_won') else None
        if event == 'match-won':
            self.darts = {}
            return 'match_won' if effect_on(c, 'match_won') else None
        return None


def build_effect(expression, names, c, led_count, strict=False, rng=random):
    """WLED state and seconds for a Darts-WLED style effect code.

    names: WLED effect names (index = effect id). strict=True raises on parts that cannot be
    shown exactly (used by the preview); otherwise unknown parts are skipped."""
    expression = expression.strip()
    if expression.lower() == OFF:
        raise ValueError('This moment has no effect, so there is nothing to test')
    parts = [p.strip() for p in expression.split('|')]
    name = parts.pop(0).lower()
    lookup = {n.strip().lower(): i for i, n in enumerate(names)}
    if ' ' in expression and name not in lookup:
        # A space-separated list is a random choice between several codes.
        choices = [part for part in expression.split() if part.split('|')[0].lower() in lookup or part.split('|')[0].isdigit() or part.startswith('ps|')]
        if choices:
            return build_effect(rng.choice(choices), names, c, led_count, strict, rng)
    seconds = c['effect_duration']
    if name == 'ps':  # WLED preset or playlist: ps|ID|seconds
        if not parts or not parts[0].isdigit():
            raise ValueError('A preset needs its number, for example ps|3')
        for part in parts[1:]:
            match = re.fullmatch(r'd?:?(\d{1,3})', part)
            if match:
                seconds = int(match.group(1))
        return {'on': True, 'ps': int(parts[0])}, seconds
    if name == 'x':
        fx = rng.randrange(1, max(2, len(names)))
    else:
        fx = int(name) if name.isdigit() else lookup.get(name)
    if fx is None or not 0 <= fx < len(names):
        raise ValueError('This animation is not available on your WLED; it cannot be tested here')
    segment = {'id': 0, 'start': 0, 'stop': led_count, 'fx': fx, 'sx': c['boot_speed'], 'ix': c['boot_intensity'], 'frz': False}
    colors = []
    for part in parts:
        option = re.fullmatch(r'([sipd]):?(\d{1,3})', part.lower())
        if part.lower() in COLOR_NAMES:
            colors.append(COLOR_NAMES[part.lower()])
        elif option and option.group(1) == 's':
            segment['sx'] = min(255, int(option.group(2)))
        elif option and option.group(1) == 'i':
            segment['ix'] = min(255, int(option.group(2)))
        elif option and option.group(1) == 'p':
            segment['pal'] = int(option.group(2))
        elif option:
            seconds = max(1, int(option.group(2)))
        elif strict:
            raise ValueError('This effect code can only be tested during a real game')
    segment['col'] = colors or [c['boot_color'], [0, 0, 0], [0, 0, 0]]
    return {'on': True, 'bri': c['brightness'], 'transition': 0, 'seg': [segment]}, seconds


def log_event(message, path=None):
    """Keep the last 40 Caller events for the system check, without player names or tokens."""
    path = path or EVENT_LOG
    if not isinstance(message, dict):
        line = 'non-object message: ' + type(message).__name__
    else:
        game = message.get('game') if isinstance(message.get('game'), dict) else {}
        keys = ('mode', 'dartNumber', 'dartValue', 'dartsThrown', 'dartsThrownValue', 'pointsLeft')
        details = ' '.join(f'{k}={str(game[k])[:12]}' for k in keys if k in game)
        status = message.get('data', {}).get('status') if isinstance(message.get('data'), dict) else None
        line = ' '.join(x for x in (str(message.get('event', message.get('action', '?')))[:40], details,
                                    f'status={str(status)[:30]}' if status else '') if x)
    try:
        old = path.read_text().splitlines()[-39:] if path.exists() else []
        path.write_text('\n'.join(old + [time.strftime('%H:%M:%S ') + line]) + '\n')
    except OSError:
        pass


def note(text, path=None):
    """A connection line in the event log, so the system check shows why events are missing."""
    path = path or EVENT_LOG
    try:
        old = path.read_text().splitlines()[-39:] if path.exists() else []
        path.write_text('\n'.join(old + [time.strftime('%H:%M:%S ') + '[connection] ' + text[:200]]) + '\n')
    except OSError:
        pass


async def caller_events(handle, report=print):
    """Stay connected to Darts-Caller and pass every message to handle(message). Reconnects.

    Messages arrive on the Socket.IO event 'message'; any other event name is also passed on
    (with its name as 'event') so a different naming in a newer Darts-Caller still shows up."""
    last = None

    def status(text):
        nonlocal last
        if text != last:  # retries do not flood the log
            report('DartGlow effects:', text, flush=True)
            note(text)
            last = text

    try:
        import socketio
    except ImportError:
        status('python3-socketio is missing; run install.sh --deps')
        while True:
            await asyncio.sleep(3600)
    import json
    delay = 2
    while True:
        failures = []
        for url in CALLER_URLS:
            client = socketio.AsyncClient(reconnection=False, ssl_verify=False)

            async def on_message(data, *rest):
                if isinstance(data, str):
                    try:
                        data = json.loads(data)
                    except ValueError:
                        pass
                await handle(data)

            async def on_any(event, data=None, *rest):
                if event == 'message':
                    return
                if isinstance(data, str):
                    try:
                        data = json.loads(data)
                    except ValueError:
                        pass
                if isinstance(data, dict):
                    data = dict(data)
                    data.setdefault('event', event)
                else:
                    data = {'event': event}
                await handle(data)

            client.on('message', on_message)
            try:
                client.on('*', on_any)  # catch-all handlers need python-socketio 5.4 or newer
            except Exception:
                pass
            try:
                await client.connect(url, transports=['websocket'], wait_timeout=5)
            except Exception as exc:
                failures.append(f"{url.split(':')[0]}: {type(exc).__name__} {str(exc)[:80]}".strip())
                continue
            status(f"connected to Darts-Caller ({url.split(':')[0]})")
            delay = 2
            await client.wait()
            status('Darts-Caller connection closed; reconnecting')
            break
        else:
            status('cannot connect to Darts-Caller: ' + '; '.join(failures))
        await asyncio.sleep(delay)
        delay = min(30, delay * 2)
