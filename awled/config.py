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
    "colors": {"GROEN": [32,220,0], "GEEL": [252,211,77], "BLAUW": [99,179,237],
               "ORANJE": [237,137,54], "PAARS": [214,188,250]},
    "effects": {"score_0": "breathe|orange|red1", "score_26": "dynamic",
                "score_100_139": "running|blue", "score_140_179": "running|purple1",
                "score_180": "rainbow|d6", "high_finish": "fire flicker|d5",
                "bust": "blink|red1", "game_won": "colorloop|d5", "match_won": "rainbow|d10"},
    "high_finish_min": 100
}
ROOT = Path.home() / ".local/share/autodarts-wled"
CONFIG = Path.home() / ".config/autodarts-wled/config.json"

def validate(c, ready=False):
    if set(c) != set(DEFAULT) or c["schema"] != 1:
        raise ValueError("Onbekend configuratieschema")
    if c["wled_ip"]:
        if ipaddress.ip_address(c["wled_ip"]).version != 4:
            raise ValueError("Gebruik een IPv4-adres")
    if c["board_id"]:
        uuid.UUID(c["board_id"])
    if ready and (not c["wled_ip"] or not c["board_id"]):
        raise ValueError("Stel WLED IP en Board ID in")
    limits = {"led_count": (0,8192), "brightness": (1,255), "boot_speed": (0,255),
              "boot_intensity": (0,255), "boot_ready_seconds": (1,120),
              "sync_interval": (1,300), "fallback_interval": (1,60),
              "reconnect_interval": (1,120), "watchdog_interval": (1,20),
              "auth_confirm_seconds": (1,20), "auth_cooldown": (60,3600),
              "auth_interval": (60,3600), "effect_duration": (1,60), "high_finish_min": (1,170)}
    for k,(lo,hi) in limits.items():
        if type(c[k]) is not int or not lo <= c[k] <= hi:
            raise ValueError(f"{k}: verwacht geheel getal {lo}..{hi}")
    if set(c["colors"]) != set(DEFAULT["colors"]):
        raise ValueError("Onbekende statuskleur")
    for rgb in c["colors"].values():
        if not isinstance(rgb,list) or len(rgb)!=3 or any(type(v) is not int or not 0<=v<=255 for v in rgb):
            raise ValueError("RGB moet uit drie getallen 0..255 bestaan")
    if not set(DEFAULT["effects"]).issubset(c["effects"]):
        raise ValueError("Onbekend effectevent")
    for event in set(c['effects'])-set(DEFAULT['effects']):
        if not re.fullmatch(r'score_\d{1,3}',event) or not 0<=int(event[6:])<=180:
            raise ValueError('Gebruik score_0 tot score_180 voor extra score-effecten')
    for s in [c["boot_effect"], *c["effects"].values()]:
        if not isinstance(s,str) or not 1<=len(s)<=200 or any(ord(x)<32 for x in s) or s.startswith('-'):
            raise ValueError("Ongeldige effecttekst")
    return c

def load(path=CONFIG, ready=False):
    c=json.loads(path.read_text()) if path.exists() else copy.deepcopy(DEFAULT)
    return validate(c, ready)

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
        raise ValueError("Redirect geweigerd")

def wled(c, endpoint="info", data=None):
    validate(c)
    if not c['wled_ip']: raise ValueError('WLED IP ontbreekt')
    req=urllib.request.Request(f"http://{c['wled_ip']}/json/{endpoint}",
        data=json.dumps(data).encode() if data is not None else None,
        headers={"Content-Type":"application/json"})
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
    with opener.open(req,timeout=5) as r:
        return json.load(r)

def led_count(c):
    count=c['led_count'] or wled(c)['leds']['count']
    if type(count) is not int or not 1<=count<=8192: raise ValueError('Ongeldig aantal leds')
    return count
