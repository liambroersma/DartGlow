"""Extra WLED controllers (issue #7): settings, command sizing, targets, shutdown and status."""
import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from awled import runtime, web
from awled.config import ADDED_KEYS, DEFAULT, controller, load, validate
from awled.extras import resized, targets


def settings(*extras):
    c = copy.deepcopy(DEFAULT)
    c.update(wled_ip='192.168.1.50', board_id='1a2b3c4d-1a2b-1a2b-1a2b-1a2b3c4d5e6f', extra_wled=list(extras))
    return c


RING = {'ip': '192.168.1.51', 'led_count': 0, 'effects': True}
STRIP = {'ip': '192.168.1.52', 'led_count': 60, 'effects': False}


class SettingTests(unittest.TestCase):
    def test_valid_list(self):
        validate(settings(RING, STRIP))

    def test_older_file_gets_an_empty_list(self):
        old = {k: v for k, v in copy.deepcopy(DEFAULT).items() if k not in ADDED_KEYS}
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / 'config.json'; path.write_text(json.dumps(old))
            self.assertEqual(load(path)['extra_wled'], [])

    def test_rejected(self):
        bad = [
            [RING, RING],                                         # twice
            [dict(RING, ip='192.168.1.50')],                      # the main controller
            [dict(RING, ip='wled.local')],                        # not an IPv4 address
            [dict(RING, ip='::1')],
            [dict(RING, led_count=9000)],
            [dict(RING, effects='yes')],
            [dict(RING, extra=1)],                                 # unknown key
            [dict(RING, ip=f'192.168.1.{n}') for n in range(60, 64)],  # more than three
        ]
        for extras in bad:
            with self.subTest(extras=extras), self.assertRaises(ValueError):
                validate(settings(*extras))

    def test_controller_view(self):
        c = controller(settings(STRIP), STRIP)
        self.assertEqual((c['wled_ip'], c['led_count']), ('192.168.1.52', 60))
        validate(c)  # same keys, so wled() and led_count() accept it


class CommandTests(unittest.TestCase):
    def test_full_strip_segments_get_the_other_length(self):
        command = {'on': True, 'seg': [{'id': 0, 'start': 0, 'stop': 24, 'col': [[1, 2, 3]]}]}
        out = resized(command, 60)
        self.assertEqual(out['seg'][0]['stop'], 60)
        self.assertEqual(command['seg'][0]['stop'], 24)  # the main command is unchanged

    def test_commands_without_segments_stay_the_same(self):
        for command in ({'on': True, 'ps': 3}, {'bri': 40, 'transition': 2}):
            self.assertEqual(resized(command, 60), command)

    def test_effects_go_only_to_controllers_that_play_them(self):
        self.assertEqual(targets([RING, STRIP]), [RING, STRIP])
        self.assertEqual(targets([RING, STRIP], effects=True), [RING])


class ShutdownTests(unittest.TestCase):
    def test_every_controller_goes_off_even_when_an_extra_does_not_answer(self):
        calls = []

        def wled(c, endpoint, data=None, timeout=5):
            calls.append(c['wled_ip'])
            if c['wled_ip'] == RING['ip']:
                raise OSError('unreachable')

        with patch.object(runtime, 'load', return_value=settings(RING, STRIP)), \
             patch.object(runtime, 'wled', side_effect=wled), patch('sys.argv', ['runtime', 'off']):
            runtime.main()
        self.assertEqual(calls, ['192.168.1.51', '192.168.1.52', '192.168.1.50'])


class StatusTests(unittest.TestCase):
    def test_overview_lists_each_extra_controller(self):
        def wled(c, endpoint, data=None, timeout=5):
            if c['wled_ip'] == STRIP['ip']:
                raise OSError('unreachable')
            return {'name': 'Ring', 'leds': {'count': 24}}

        with patch.object(web, 'load', return_value=settings(RING, STRIP)), \
             patch.object(web, 'wled', side_effect=wled), patch.object(web, 'active_units', return_value={}), \
             patch('urllib.request.OpenerDirector.open', side_effect=OSError):
            s = web.status()
        self.assertEqual(s['extras'], [{'name': 'Ring', 'leds': 24}, False])


if __name__ == '__main__':
    unittest.main()
