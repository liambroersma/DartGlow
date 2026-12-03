"""Sound outputs for the Caller's own playback (*Play on this computer's speakers*).

Darts-Caller plays through ALSA's default device. On a Raspberry Pi without a screen that is often
HDMI, so nothing is heard on the 3.5 mm jack. DartGlow lists the sound cards the kernel reports in
/proc/asound and starts the Caller with ALSA_CARD set to the chosen one, which ALSA's default device
follows. No sound settings of the computer are changed. On a desktop with a sound server (PipeWire,
PulseAudio) ALSA's default device belongs to that server, which keeps its own choice.
"""
from pathlib import Path
import re
from .config import AUDIO_CARD

PROC = Path('/proc/asound')
LINE = re.compile(r'\s*(\d+)\s+\[(\S+)\s*\]:\s*(.*)')


def outputs(proc=PROC):
    """The sound cards that can play, as [{'id': 'Headphones', 'name': 'bcm2835 Headphones'}]."""
    try:
        text = (proc / 'cards').read_text(encoding='utf-8', errors='replace')
    except OSError:
        return []
    result = []
    for line in text.splitlines():
        match = LINE.fullmatch(line)
        if not match or not AUDIO_CARD.fullmatch(match[2]):
            continue
        number, card, rest = match.groups()
        if not any((proc / f'card{number}').glob('pcm*p')):
            continue  # capture only, such as a camera microphone
        name = rest.split(' - ', 1)[-1].strip() or card
        result.append({'id': card, 'name': name[:80]})
    return result


def environment(c, base, proc=PROC):
    """The Caller's environment: ALSA_CARD for the chosen output, only while that card is present,
    so an unplugged USB speaker falls back to the standard output instead of no sound."""
    env = dict(base)
    card = c['caller_output']
    if card and any(o['id'] == card for o in outputs(proc)):
        env['ALSA_CARD'] = card
    else:
        env.pop('ALSA_CARD', None)
    return env
