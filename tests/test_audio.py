import copy
import json
from pathlib import Path
import tempfile
import unittest

from dartglow import audio, config
from dartglow.config import DEFAULT

# As a Raspberry Pi 4 with an HDMI cable, a USB camera and a USB speaker reports it.
CARDS = """ 0 [Headphones     ]: bcm2835_headpho - bcm2835 Headphones
                      bcm2835 Headphones
 1 [vc4hdmi0       ]: vc4-hdmi - vc4-hdmi-0
                      vc4-hdmi-0
 2 [Camera         ]: USB-Audio - USB Camera
                      Generic USB Camera at usb-0000:01:00.0-1.1.2, high speed
 3 [Speaker        ]: USB-Audio - USB Speaker
                      Generic USB Speaker at usb-0000:01:00.0-1.2, full speed
"""


class AudioTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.proc = Path(self.tmp.name)
        (self.proc / 'cards').write_text(CARDS)
        for card, pcm in ((0, 'pcm0p'), (1, 'pcm0p'), (2, 'pcm0c'), (3, 'pcm0p')):
            (self.proc / f'card{card}' / pcm).mkdir(parents=True)

    def test_lists_cards_that_can_play(self):
        self.assertEqual(audio.outputs(self.proc), [
            {'id': 'Headphones', 'name': 'bcm2835 Headphones'}, {'id': 'vc4hdmi0', 'name': 'vc4-hdmi-0'},
            {'id': 'Speaker', 'name': 'USB Speaker'}])  # the camera only records

    def test_no_sound_cards(self):
        self.assertEqual(audio.outputs(self.proc / 'missing'), [])
        (self.proc / 'cards').write_text('--- no soundcards ---\n')
        self.assertEqual(audio.outputs(self.proc), [])

    def test_caller_environment(self):
        c = copy.deepcopy(DEFAULT)
        base = {'PATH': '/usr/bin', 'ALSA_CARD': 'old'}
        self.assertEqual(audio.environment(c, base, self.proc), {'PATH': '/usr/bin'})  # standard output
        c['caller_output'] = 'Headphones'
        self.assertEqual(audio.environment(c, base, self.proc), {'PATH': '/usr/bin', 'ALSA_CARD': 'Headphones'})
        self.assertEqual(base['ALSA_CARD'], 'old')  # the service's own environment is left alone
        c['caller_output'] = 'Unplugged'  # a USB speaker that is not connected: standard output
        self.assertNotIn('ALSA_CARD', audio.environment(c, base, self.proc))

    def test_setting_is_validated_and_filled_in(self):
        c = copy.deepcopy(DEFAULT)
        for bad in ('a b', 'hw:0', '../x', 'x' * 33, 5, None):
            c['caller_output'] = bad
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                config.validate(c)
        old = copy.deepcopy(DEFAULT); del old['caller_output']
        path = self.proc / 'config.json'; path.write_text(json.dumps(old))
        self.assertEqual(config.load(path)['caller_output'], '')


if __name__ == '__main__':
    unittest.main()
