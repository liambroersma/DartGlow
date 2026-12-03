"""Validated settings, atomic storage, and the WLED HTTP boundary."""
import copy
import ipaddress
import json
import os
import re
from pathlib import Path
import urllib.request
import uuid

DEFAULT = {
    "schema": 1, "wled_ip": "", "board_id": "", "led_count": 0,
    "brightness": 80, "boot_speed": 150, "boot_intensity": 128,
    "boot_effect": "Lighthouse", "boot_ready_seconds": 5,
    "sync_interval": 15, "fallback_interval": 2, "reconnect_interval": 10,
    "watchdog_interval": 10, "auth_confirm_seconds": 15, "auth_cooldown": 600,
    "auth_interval": 120, "effect_duration": 3,
    "colors": {"GROEN": [47,211,107], "GEEL": [252,211,77], "BLAUW": [99,179,237],
               "ORANJE": [237,137,54], "PAARS": [214,188,250]},
    "effects": {"score_0": "breathe|orange|red1", "score_26": "dynamic",
                "score_100_139": "running|blue", "score_140_179": "running|purple1",
                "score_180": "rainbow|d6", "high_finish": "fire flicker|d5",
                "bust": "blink|red1", "game_won": "colorloop|d5", "match_won": "rainbow|d10"},
    "high_finish_min": 100,
    # Added after V3.1; load() fills them in for older configuration files.
    "dart_pulse": False, "dart_pulse_depth": 50, "dart_pulse_ms": 600,
    "boot_color": [214,188,250],
    # "My turn" color per player name, for several players on this board.
    "player_colors": {},
    # More WLED controllers next to the main one: [{"ip", "led_count" (0 = detect), "effects", "own"}].
    # All show the status colors and start-up animation; effects=True also plays the effects there,
    # the main controller's ones except the moments in "own" ({moment: effect code}, "off" = none).
    "extra_wled": [],
    # Also play the caller on this computer's own speakers (Darts-Caller -LPB 1).
    "caller_speakers": False,
    # One voice for every game (a voice folder name), or "" for a different voice each game.
    "caller_voice": "",
    # The sound card for those speakers (an ALSA card id such as "Headphones"), or "" for the standard.
    "caller_output": "",
    # Windows: run the lights and the Caller only while Autodarts runs on this computer.
    "follow_autodarts": True,
    # What the Caller says and how it sounds (Darts-Caller start options, see CALLS and
    # runtime.arguments). Kept apart from the voice so a DartGlow caller can take them over later.
    "caller_calls": {
        "every_dart": "off",        # -E: off, score (points), field ("triple twenty"), effect (sound)
        "turn_total": True,         # -ETS: the turn total after every-dart calls
        "names": "off",             # -CCP: off, events (you require, leg/set start and end), turns
        "checkout": 1,              # -PCC: times a possible checkout is called, 0 = never
        "checkout_me_only": False,  # -PCCYO: only for the player on this board
        "bots": True,               # -CBA: call a bot opponent's throws
        "stage": False,             # -CRL: stage-style announcer (Darts-Caller: experimental)
        "blind": False,             # -CBS: target and position of every dart, instead of normal calls
        "volume": 100,              # -V: on this computer's speakers, percent
        "ambient": 0,               # -A: crowd and ambient sounds, percent, 0 = off
        "ambient_after": False,     # -AAC: ambient sounds wait until the call has finished
        "random_per": "match",      # -R 1 / 2: a different voice every match or every leg
        "random_language": "any",   # -RL: language of the random voices
        "random_gender": "any"      # -RG: gender of the random voices
    }
}
ADDED_KEYS = ("dart_pulse", "dart_pulse_depth", "dart_pulse_ms", "boot_color", "player_colors", "extra_wled",
              "caller_speakers", "caller_voice", "caller_output", "follow_autodarts", "caller_calls")
VOICE_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._+-]{0,79}")  # also the rule for uploaded packs
AUDIO_CARD = re.compile(r"[A-Za-z0-9_-]{1,32}")  # ALSA card ids, as /proc/asound/cards shows them
MAX_EXTRA_WLED = 3
# Allowed values of caller_calls; numbers are (lowest, highest).
CALLS = {"every_dart": ("off", "score", "field", "effect"), "turn_total": bool,
         "names": ("off", "events", "turns"), "checkout": (0, 3), "checkout_me_only": bool,
         "bots": bool, "stage": bool, "blind": bool, "volume": (0, 100), "ambient": (0, 100),
         "ambient_after": bool, "random_per": ("match", "leg"),
         "random_language": ("any", "en", "fr", "ru", "de", "es", "nl"),
         "random_gender": ("any", "female", "male")}
# effects_engine: DartGlow plays the effects itself since Darts-WLED was removed.
# voice_download/voice_language: a voice is now downloaded automatically only when none exists.
REMOVED_KEYS = ("effects_engine", "voice_download", "voice_language")
OFF = "off"  # effect value for a moment without an effect
ROOT = Path.home() / ".local/share/dartglow"
CONFIG = Path.home() / ".config/dartglow/config.json"
# Folder names before the rename to DartGlow; the installer moves them and leaves links there.
LEGACY_ROOT = Path.home() / ".local/share/autodarts-wled"
LEGACY_CONFIG_DIR = Path.home() / ".config/autodarts-wled"

# Keep schema-1 storage keys compatible with existing V3.1 installations.
COLOR_LABELS = {"GROEN": "GREEN", "GEEL": "YELLOW", "BLAUW": "BLUE",
                "ORANJE": "ORANGE", "PAARS": "PURPLE"}

def color_label(key):
    return COLOR_LABELS.get(key, key)

def color_key(label):
    return next((key for key, value in COLOR_LABELS.items() if value == label.upper()), label)

def validate(c, ready=False):
    if set(c) != set(DEFAULT) or c["schema"] != 1:
        raise ValueError("Unknown configuration schema")
    if c["wled_ip"]:
        try:
            ip = ipaddress.ip_address(c["wled_ip"])
        except ValueError:
            raise ValueError("The WLED address should look like 192.168.1.50") from None
        if ip.version != 4:
            raise ValueError("Use an IPv4 address")
    if c["board_id"]:
        try:
            uuid.UUID(c["board_id"])
        except (ValueError, AttributeError, TypeError):
            raise ValueError("The Board ID should look like 1a2b3c4d-1a2b-1a2b-1a2b-1a2b3c4d5e6f") from None
    extras = c["extra_wled"]
    if not isinstance(extras, list) or len(extras) > MAX_EXTRA_WLED:
        raise ValueError("Up to 3 extra WLED controllers")
    seen = {c["wled_ip"]}
    for extra in extras:
        if not isinstance(extra, dict) or set(extra) != {"ip", "led_count", "effects", "own"}:
            raise ValueError("Unknown WLED controller setting")
        try:
            ip = ipaddress.ip_address(extra["ip"])
        except (ValueError, TypeError):
            raise ValueError("The WLED address should look like 192.168.1.50") from None
        if ip.version != 4:
            raise ValueError("Use an IPv4 address")
        if extra["ip"] in seen:
            raise ValueError("This WLED controller is already in the list")
        seen.add(extra["ip"])
        if type(extra["led_count"]) is not int or not 0 <= extra["led_count"] <= 8192:
            raise ValueError("led_count: expected integer 0..8192")
        if type(extra["effects"]) is not bool:
            raise ValueError("effects: expected true or false")
    if ready and (not c["wled_ip"] or not c["board_id"]):
        raise ValueError("Set the WLED IP and Board ID")
    limits = {"led_count": (0,8192), "brightness": (1,255), "boot_speed": (0,255),
              "boot_intensity": (0,255), "boot_ready_seconds": (1,120),
              "sync_interval": (1,300), "fallback_interval": (1,60),
              "reconnect_interval": (1,120), "watchdog_interval": (1,20),
              "auth_confirm_seconds": (1,20), "auth_cooldown": (60,3600),
              "auth_interval": (60,3600), "effect_duration": (1,60), "high_finish_min": (1,170),
              "dart_pulse_depth": (10,90), "dart_pulse_ms": (300,2000)}
    for k,(lo,hi) in limits.items():
        if type(c[k]) is not int or not lo <= c[k] <= hi:
            raise ValueError(f"{k}: expected integer {lo}..{hi}")
    if not isinstance(c["caller_voice"], str) or (c["caller_voice"] and not VOICE_NAME.fullmatch(c["caller_voice"])):
        raise ValueError("Unknown voice")
    if not isinstance(c["caller_output"], str) or (c["caller_output"] and not AUDIO_CARD.fullmatch(c["caller_output"])):
        raise ValueError("Unknown sound output")
    for key in ("dart_pulse", "caller_speakers", "follow_autodarts"):
        if type(c[key]) is not bool:
            raise ValueError(f"{key}: expected true or false")
    calls = c["caller_calls"]
    if not isinstance(calls, dict) or set(calls) != set(CALLS):
        raise ValueError("Unknown caller setting")
    for key, allowed in CALLS.items():
        value = calls[key]
        if allowed is bool:
            ok = type(value) is bool
        elif isinstance(allowed[0], int):
            ok = type(value) is int and allowed[0] <= value <= allowed[1]
        else:
            ok = isinstance(value, str) and value in allowed
        if not ok:
            raise ValueError(f"caller_calls.{key}: not an allowed value")
    if set(c["colors"]) != set(DEFAULT["colors"]):
        raise ValueError("Unknown status color")
    players=c["player_colors"]
    if not isinstance(players,dict) or len(players)>16:
        raise ValueError("Up to 16 player colors")
    for name in players:
        if not isinstance(name,str) or not 1<=len(name.strip())<=40 or any(ord(x)<32 for x in name):
            raise ValueError("A player name needs 1 to 40 characters")
    for rgb in [*c["colors"].values(), c["boot_color"], *players.values()]:
        if not isinstance(rgb,list) or len(rgb)!=3 or any(type(v) is not int or not 0<=v<=255 for v in rgb):
            raise ValueError("RGB must contain three integers between 0 and 255")
    if not set(DEFAULT["effects"]).issubset(c["effects"]):
        raise ValueError("Unknown effect event")
    for event in set(c['effects'])-set(DEFAULT['effects']):
        # Extra moments: an exact score (score_N) or a score range (range_LOW_HIGH), 0-180.
        exact=re.fullmatch(r'score_(\d{1,3})',event)
        span=re.fullmatch(r'range_(\d{1,3})_(\d{1,3})',event)
        if exact and int(exact[1])<=180: continue
        if span and int(span[1])<=int(span[2])<=180: continue
        # A field (field_t20, field_d25, field_miss) or three fields in sorted order (combo_...).
        field=r'(?:miss|[sdt](?:[1-9]|1[0-9]|20)|[sd]25)'
        if re.fullmatch(rf'field_{field}',event): continue
        combo=re.fullmatch(rf'combo_({field})_({field})_({field})',event)
        if combo and list(combo.groups())==sorted(combo.groups()): continue
        if re.fullmatch(r'marks_[1-9]',event): continue  # Cricket: marks in one turn
        raise ValueError('Use a score from 0 to 180, or a range whose first score is not higher than the second')
    own = [extra["own"] for extra in extras]
    for effects in own:
        if not isinstance(effects, dict):
            raise ValueError("Unknown WLED controller setting")
        if not set(effects) <= set(c["effects"]):
            raise ValueError("An own effect needs the same moment in the effect list")
    for s in [c["boot_effect"], *c["effects"].values(), *(v for effects in own for v in effects.values())]:
        if not isinstance(s,str) or not 1<=len(s)<=200 or any(ord(x)<32 for x in s) or s.startswith('-'):
            raise ValueError("Invalid effect expression")
    return c

def migrate(c):
    """Fill settings added after V3.1 so older files keep working (schema stays 1)."""
    if isinstance(c, dict) and c.get("schema") == 1:
        # Older files keep their behavior: the start-up animation used the calibration color.
        colors = c.get("colors")
        if "boot_color" not in c and isinstance(colors, dict) and "PAARS" in colors:
            c["boot_color"] = copy.deepcopy(colors["PAARS"])
        for key in REMOVED_KEYS:
            c.pop(key, None)
        for key in ADDED_KEYS:
            c.setdefault(key, copy.deepcopy(DEFAULT[key]))
        # Caller settings added later get their standard value.
        if isinstance(c["caller_calls"], dict):
            for key, value in DEFAULT["caller_calls"].items():
                c["caller_calls"].setdefault(key, value)
        # Extra controllers from before own effects follow the main controller.
        if isinstance(c["extra_wled"], list):
            for extra in c["extra_wled"]:
                if isinstance(extra, dict):
                    extra.setdefault("own", {})
    return c

def load(path=CONFIG, ready=False):
    c=json.loads(path.read_text()) if path.exists() else copy.deepcopy(DEFAULT)
    return validate(migrate(c), ready)

def write_raw(data, path=CONFIG):
    """Atomically write settings bytes unchanged (rollback keeps the old release's format)."""
    path.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
    tmp=path.with_suffix('.tmp')
    fd=os.open(tmp,os.O_WRONLY|os.O_CREAT|os.O_TRUNC,0o600)
    with os.fdopen(fd,'wb') as f:
        f.write(data); f.flush(); os.fsync(f.fileno())
    os.replace(tmp,path)
    path.chmod(0o600)

def save(c, path=CONFIG):
    validate(c)
    path.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
    tmp=path.with_suffix('.tmp')
    fd=os.open(tmp,os.O_WRONLY|os.O_CREAT|os.O_TRUNC,0o600)
    with os.fdopen(fd,'w') as f:
        json.dump(c,f,indent=2); f.write('\n'); f.flush(); os.fsync(f.fileno())
    os.replace(tmp,path)
    path.chmod(0o600)

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        raise ValueError("Redirect refused")

def wled(c, endpoint="info", data=None, timeout=5):
    validate(c)
    if not c['wled_ip']: raise ValueError('WLED IP is missing')
    req=urllib.request.Request(f"http://{c['wled_ip']}/json/{endpoint}",
        data=json.dumps(data).encode() if data is not None else None,
        headers={"Content-Type":"application/json"})
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
    with opener.open(req,timeout=timeout) as r:
        return json.load(r)

def local_board_id(timeout=3):
    """The Board ID from the Autodarts board software on this computer, or None.

    Only auth.boardId is read from its /api/config; every other field (such as apiKey) is ignored."""
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
    try:
        with opener.open('http://127.0.0.1:3180/api/config',timeout=timeout) as r:
            data=json.loads(r.read(256*1024))
        value=data.get('auth',{}).get('boardId') if isinstance(data,dict) and isinstance(data.get('auth'),dict) else None
        return str(uuid.UUID(value)) if isinstance(value,str) else None
    except (OSError,ValueError,AttributeError):
        return None

def wled_presets(c, timeout=5):
    """Presets and playlists saved on the WLED controller: [{'id', 'name', 'playlist'}], by id."""
    validate(c)
    if not c['wled_ip']: raise ValueError('WLED IP is missing')
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
    with opener.open(f"http://{c['wled_ip']}/presets.json",timeout=timeout) as r:
        data=json.loads(r.read(1024*1024))
    if not isinstance(data,dict): raise ValueError('Your WLED returned an unexpected preset list.')
    presets=[]
    for key,value in data.items():
        if not str(key).isdigit() or not 1<=int(key)<=250 or not isinstance(value,dict) or not value:
            continue  # id 0 is WLED's empty placeholder
        name=value.get('n') if isinstance(value.get('n'),str) and value.get('n').strip() else f'Preset {key}'
        presets.append({'id':int(key),'name':name.strip()[:60],'playlist':isinstance(value.get('playlist'),dict)})
    return sorted(presets,key=lambda p:p['id'])

def controller(c, extra):
    """Settings as seen by one extra WLED controller, for wled() and led_count()."""
    return {**c, "wled_ip": extra["ip"], "led_count": extra["led_count"], "extra_wled": [],
            "effects": {**c["effects"], **extra.get("own", {})}}

def led_count(c):
    count=c['led_count'] or wled(c)['leds']['count']
    if type(count) is not int or not 1<=count<=8192: raise ValueError('Invalid LED count')
    return count
