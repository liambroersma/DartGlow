"""The pretend WLED (scripts/fake_wled.py) understands what DartGlow sends to an extra controller."""
import copy
from http.server import ThreadingHTTPServer
import importlib.util
import io
import json
from pathlib import Path
import threading
import unittest
from unittest.mock import patch
import urllib.request
from dartglow.config import DEFAULT
from dartglow.engine import build_effect
from dartglow.extras import resized
from dartglow.pulse import pulse_commands

spec = importlib.util.spec_from_file_location('fake_wled', Path(__file__).parent.parent / 'scripts/fake_wled.py')
fake_wled = importlib.util.module_from_spec(spec); spec.loader.exec_module(fake_wled)


class FakeWledTests(unittest.TestCase):
    def setUp(self):
        self.fake = fake_wled.Fake(60, 'Test')
        self.server = ThreadingHTTPServer(('127.0.0.1', 0), fake_wled.handler(self.fake))
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close); self.addCleanup(self.server.shutdown)
        self.base = f'http://127.0.0.1:{self.server.server_address[1]}'

    def get(self, path):
        with urllib.request.urlopen(self.base + path, timeout=3) as r:
            return json.load(r)

    def post(self, command):
        req = urllib.request.Request(self.base + '/json/state', data=json.dumps(command).encode(),
                                     headers={'Content-Type': 'application/json'})
        with patch('sys.stdout', new=io.StringIO()) as out, urllib.request.urlopen(req, timeout=3) as r:
            self.assertEqual(json.load(r), {'success': True})
        return out.getvalue()

    def test_looks_like_wled_to_the_search(self):
        info = self.get('/json/info')
        self.assertEqual((info['brand'], info['leds']['count']), ('WLED', 60))
        self.assertIn('ver', info)

    def test_status_color_effect_and_pulse(self):
        c = copy.deepcopy(DEFAULT)
        color = {'on': True, 'bri': 80, 'transition': 0,
                 'seg': [{'id': 0, 'start': 0, 'stop': 24, 'fx': 0, 'frz': False, 'col': [[47, 211, 107]]}]}
        line = self.post(resized(color, 60))
        self.assertIn('#2fd36b', line); self.assertIn('LEDs 0-60', line)
        self.assertEqual(self.get('/json/state')['seg'][0]['col'][0], [47, 211, 107])

        command, _ = build_effect(c['effects']['score_180'], self.get('/json/eff'), c, 60)
        self.assertIn('Rainbow', self.post(command))

        down, up, _ = pulse_commands(80, 50, 600)
        self.assertIn('brightness 40', self.post(down))
        self.assertEqual(self.get('/json/state')['bri'], 40)

        self.assertIn('preset 3', self.post({'on': True, 'ps': 3}))
        self.assertIn('OFF', self.post({'on': False, 'transition': 0, 'nl': {'on': False}}))
        self.assertFalse(self.get('/json/state')['on'])


if __name__ == '__main__':
    unittest.main()
