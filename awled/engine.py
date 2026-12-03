"""DartGlow's own effect engine: Autodarts match state in, WLED effects out.

An independent implementation (no Darts-WLED code) of what Darts-WLED does for DartGlow. The
proxy already follows your match through Autodarts (to know whose turn it is); this module reads
the same match state to decide which moment happened (turn score, bust, leg or match won) and
builds the WLED state for that moment's effect. The proxy plays it and returns to the status color.
"""
import random
import re
import time
from .config import OFF, ROOT
from .extras import own_effect

EVENT_LOG = ROOT / 'game-updates.log'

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
    """Numbers may arrive as strings; return an int or None."""
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return None


def effect_on(c, key):
    """Whether a moment plays anywhere: on the main controller, or as an extra controller's own effect."""
    if key in c['effects'] and c['effects'][key].strip().lower() != OFF:
        return True
    return any(own_effect(c, extra, key) for extra in c.get('extra_wled', ()))


RANGE = re.compile(r'(?:score|range)_(\d{1,3})_(\d{1,3})')


def score_moment(total, c):
    """The moment for a turn total: an exact score first, then the narrowest matching range
    (the standard 100–139 / 140–179 and any range_LOW_HIGH the user added)."""
    if effect_on(c, f'score_{total}'):
        return f'score_{total}'
    matches = []
    for key in c['effects']:
        span = RANGE.fullmatch(key)
        if span and int(span[1]) <= total <= int(span[2]) and effect_on(c, key):
            matches.append((int(span[2]) - int(span[1]), int(span[1]), key))
    return min(matches)[2] if matches else None


def player_rgb(mode, name, c):
    """The player's own "my turn" color when one is set, otherwise None (use the status color).

    Names match regardless of capitals and spaces around them: Autodarts shows names in capitals."""
    if mode != 'GROEN' or not isinstance(name, str):
        return None
    wanted = name.strip().casefold()
    return next((rgb for player, rgb in c['player_colors'].items() if player.strip().casefold() == wanted), None)


def throw_points(throw):
    """Points of one dart in an Autodarts throw: its own points, or segment number x multiplier."""
    if not isinstance(throw, dict):
        return None
    for key in ('points', 'value', 'score'):
        if number(throw.get(key)) is not None:
            return number(throw.get(key))
    segment = throw.get('segment')
    if isinstance(segment, dict):
        n, m = number(segment.get('number')), number(segment.get('multiplier'))
        if n is not None and m is not None:
            return n * m
    return None


# A dartboard field: s1-s20, d1-d20, t1-t20, s25 (outer bull), d25 (bullseye) or miss.
FIELD_PATTERN = r'(?:miss|[sdt](?:[1-9]|1[0-9]|20)|[sd]25)'


def field_key(throw):
    """The field one dart hit, from its Autodarts segment, or None when it is not reported."""
    segment = throw.get('segment') if isinstance(throw, dict) else None
    if not isinstance(segment, dict):
        return None
    n, m = number(segment.get('number')), number(segment.get('multiplier'))
    if n is None or m is None:
        return None
    if n == 0 or m == 0:
        return 'miss'
    if n == 25 and m in (1, 2):
        return 's25' if m == 1 else 'd25'
    if 1 <= n <= 20 and m in (1, 2, 3):
        return 'sdt'[m - 1] + str(n)
    return None


def combo_key(fields):
    """Moment key for three fields in any order (sorted, as the web app stores it)."""
    return 'combo_' + '_'.join(sorted(fields))


def turn_points(turn):
    points = number(turn.get('points'))
    if points is not None:
        return points
    values = [throw_points(t) for t in turn.get('throws') or []]
    return sum(values) if values and None not in values else None


class MatchTracker:
    """Turns Autodarts match states into moments for this board's players.

    Each moment fires once: a field effect when a dart lands (field_t20, field_d25, ...), a
    combination of three fields, a turn score after the third dart (X01), the marks of a turn
    (Cricket, marks_N), a bust, a won leg
    (high finish when its last turn reaches the threshold) or a won match. At the third dart a
    combination wins over a score, and a score over that dart's field. The first state of a
    match only sets the baseline, so reconnecting never replays an old moment."""

    def __init__(self):
        self.match = None
        self.done = set()
        self.winners = {}

    def handle(self, state, board_id, c):
        if not isinstance(state, dict):
            return None
        players = state.get('players') if isinstance(state.get('players'), list) else []
        own = {i for i, p in enumerate(players) if isinstance(p, dict) and p.get('boardId') == board_id}
        ids = {p.get('id'): i for i, p in enumerate(players) if isinstance(p, dict) and p.get('id')}
        turns = state.get('turns') if isinstance(state.get('turns'), list) else []
        turn = turns[-1] if turns and isinstance(turns[-1], dict) else None
        first = state.get('id') != self.match
        if first:
            self.match, self.done, self.winners = state.get('id'), set(), {}

        winners = {k: number(state.get(k)) for k in ('gameWinner', 'winner')}
        won = None
        if not first:
            if winners['winner'] is not None and winners['winner'] >= 0 and winners['winner'] != self.winners.get('winner') and winners['winner'] in own:
                won = 'match_won'
            elif winners['gameWinner'] is not None and winners['gameWinner'] >= 0 and winners['gameWinner'] != self.winners.get('gameWinner') and winners['gameWinner'] in own:
                won = 'game_won'
        self.winners = winners

        moment = None
        if turn is not None:
            key = turn.get('id') or (state.get('leg'), state.get('set'), turn.get('round'), turn.get('turn'), state.get('player'))
            owner = ids.get(turn.get('playerId'), number(state.get('player')))
            throws = turn.get('throws') if isinstance(turn.get('throws'), list) else []
            points = turn_points(turn)
            x01 = 'x01' in str(state.get('variant', 'x01')).lower()
            # Cricket (15-20 and bull) and Tactics (10-20 and bull) both count marks.
            cricket = any(v in str(state.get('variant', '')).lower() for v in ('cricket', 'tactics'))
            busted = bool(turn.get('busted'))
            complete = len(throws) >= 3 and points is not None
            fields = [field_key(t) for t in throws]
            new_darts = [i for i in range(len(throws)) if (key, 'dart', i) not in self.done]
            self.done.update((key, 'dart', i) for i in new_darts)
            if won:
                # A winning turn plays its win, not also a score effect later.
                self.done.update({(key, 'bust'), (key, 'score')})
            if first:
                # Baseline: what already happened when DartGlow starts is not replayed.
                if busted: self.done.add((key, 'bust'))
                if complete: self.done.add((key, 'score'))
            elif won == 'game_won':
                if points is not None and points >= c['high_finish_min'] and effect_on(c, 'high_finish'):
                    moment = 'high_finish'
            elif won is None and owner in own:
                if busted and (key, 'bust') not in self.done:
                    self.done.add((key, 'bust'))
                    moment = 'bust' if effect_on(c, 'bust') else None
                elif not busted and complete and (key, 'score') not in self.done:
                    self.done.add((key, 'score'))
                    combo = combo_key(fields[:3]) if None not in fields[:3] else None
                    marks = number(turn.get('marks'))
                    if combo and effect_on(c, combo):
                        moment = combo
                    elif x01:
                        moment = score_moment(points, c)
                    elif cricket and marks is not None and effect_on(c, f'marks_{marks}'):
                        moment = f'marks_{marks}'  # Cricket: marks in one turn (up to 9)
                if moment is None and not busted and new_darts:
                    field = fields[new_darts[-1]]
                    if field and effect_on(c, 'field_' + field):
                        moment = 'field_' + field
        if won and moment is None:
            moment = won if effect_on(c, won) else None
        return moment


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


def log_line(text, path=None):
    """Keep the last 40 lines for the system check. Callers never pass names or tokens."""
    path = path or EVENT_LOG
    try:
        old = path.read_text().splitlines()[-39:] if path.exists() else []
        path.write_text('\n'.join(old + [time.strftime('%H:%M:%S ') + text[:300]]) + '\n')
    except OSError:
        pass


def describe(state, board_id):
    """A name-free summary of a match state: structure, numbers and flags only."""
    if not isinstance(state, dict):
        return 'state: ' + type(state).__name__
    players = state.get('players') if isinstance(state.get('players'), list) else []
    own = [i for i, p in enumerate(players) if isinstance(p, dict) and p.get('boardId') == board_id]
    turns = state.get('turns') if isinstance(state.get('turns'), list) else []
    turn = turns[-1] if turns and isinstance(turns[-1], dict) else {}
    throws = turn.get('throws') if isinstance(turn.get('throws'), list) else []
    parts = [f"variant={str(state.get('variant'))[:12]}", f"player={state.get('player')}", f"own={own}",
             f"turns={len(turns)}", f"throws={len(throws)}", f"points={turn_points(turn) if turn else None}",
             f"busted={turn.get('busted')}", f"dart={throw_points(throws[-1]) if throws else None}",
             f"field={field_key(throws[-1]) if throws else None}", f"marks={turn.get('marks') if number(turn.get('marks')) is not None else None}"]
    for key in ('gameWinner', 'winner', 'leg', 'set', 'round'):
        if key in state and isinstance(state.get(key), (int, float, str)) and number(state.get(key)) is not None:
            parts.append(f'{key}={state.get(key)}')
    return ' '.join(parts)


def structure(state):
    """Field names only (never values) of a match state, its last turn and last throw."""
    if not isinstance(state, dict):
        return 'state is not an object'
    turns = state.get('turns') if isinstance(state.get('turns'), list) else []
    turn = turns[-1] if turns and isinstance(turns[-1], dict) else {}
    throws = turn.get('throws') if isinstance(turn.get('throws'), list) else []
    throw = throws[-1] if throws and isinstance(throws[-1], dict) else {}
    segment = throw.get('segment') if isinstance(throw.get('segment'), dict) else {}
    return ('fields: state=' + ','.join(sorted(state)) + ' turn=' + ','.join(sorted(turn)) +
            ' throw=' + ','.join(sorted(throw)) + ' segment=' + ','.join(sorted(segment)))
