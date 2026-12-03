"""Extra WLED controllers (issue #7): settings, command sizing, targets, shutdown and status."""
import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import subprocess
from dartglow import cli, linux, runtime, web
from dartglow.config import ADDED_KEYS, DEFAULT, controller, load, validate
from dartglow.engine import effect_on
from dartglow.extras import own_effect, resized, targets


def settings(*extras):
    c = copy.deepcopy(DEFAULT)
    c.update(wled_ip='192.168.1.50', board_id='1a2b3c4d-1a2b-1a2b-1a2b-1a2b3c4d5e6f', extra_wled=list(extras))
    return c


RING = {'ip': '192.168.1.51', 'led_count': 0, 'effects': True, 'own': {}}
STRIP = {'ip': '192.168.1.52', 'led_count': 60, 'effects': False, 'own': {}}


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
            [{k: v for k, v in RING.items() if k != 'own'}],       # own effects missing
            [dict(RING, own=[])],
            [dict(RING, own={'score_99': 'blink'})],               # not in the effect list
            [dict(RING, own={'bust': ''})],                        # not an effect code
            [dict(RING, own={'bust': '-x'})],
            [dict(RING, ip=f'192.168.1.{n}') for n in range(60, 64)],  # more than three
        ]
        for extras in bad:
            with self.subTest(extras=extras), self.assertRaises(ValueError):
                validate(settings(*extras))

    def test_controller_view(self):
        c = controller(settings(STRIP), STRIP)
        self.assertEqual((c['wled_ip'], c['led_count']), ('192.168.1.52', 60))
        validate(c)  # same keys, so wled() and led_count() accept it
        ring = dict(RING, own={'bust': 'off', 'score_180': 'blink|blue'})
        c = controller(settings(ring), ring)
        self.assertEqual((c['effects']['bust'], c['effects']['score_180']), ('off', 'blink|blue'))
        self.assertEqual(c['effects']['match_won'], DEFAULT['effects']['match_won'])  # follows the main one

    def test_controllers_from_before_own_effects_follow_the_main_one(self):
        old = settings({'ip': '192.168.1.51', 'led_count': 0, 'effects': True})
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / 'config.json'; path.write_text(json.dumps(old))
            self.assertEqual(load(path)['extra_wled'][0]['own'], {})


class OwnEffectTests(unittest.TestCase):
    """An extra controller follows the main one, except the moments it has its own effect for."""
    def test_which_effect_plays(self):
        ring = dict(RING, own={'bust': 'off', 'score_180': 'blink|blue'})
        c = settings(ring, STRIP)
        c['effects']['game_won'] = 'off'
        self.assertEqual(own_effect(c, ring, 'match_won'), DEFAULT['effects']['match_won'])
        self.assertEqual(own_effect(c, ring, 'score_180'), 'blink|blue')
        self.assertIsNone(own_effect(c, ring, 'bust'))       # no effect on this controller
        self.assertIsNone(own_effect(c, ring, 'game_won'))   # off on the main one, not its own
        self.assertIsNone(own_effect(c, STRIP, 'score_180'))  # status colors only

    def test_a_moment_plays_when_only_an_extra_controller_has_an_effect(self):
        c = settings(dict(RING, own={'bust': 'blink|red1'}), STRIP)
        c['effects']['bust'] = c['effects']['game_won'] = 'off'
        self.assertTrue(effect_on(c, 'bust'))
        self.assertFalse(effect_on(c, 'game_won'))
        c['extra_wled'][0]['effects'] = False  # its own effects only count while it plays effects
        self.assertFalse(effect_on(c, 'bust'))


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


class PreviewTests(unittest.TestCase):
    """Test buttons show on extra controllers too, and put back what each one showed."""
    def run_preview(self, event, down=(), c=None):
        sent = []

        def wled(c, endpoint='info', data=None, timeout=5):
            ip = c['wled_ip']
            if ip in down:
                raise OSError('unreachable')
            if endpoint == 'eff':
                return ['Solid', 'Blink', 'Rainbow']
            if endpoint == 'info':
                return {'leds': {'count': 24}}
            if data is None:
                return {'on': True, 'bri': 9, 'seg': [{'id': 0}]}
            sent.append((ip, data))
            return {'success': True}

        with patch.object(cli, 'wled', side_effect=wled), patch('dartglow.config.wled', side_effect=wled), \
             patch.object(cli.time, 'sleep'), \
             patch.object(linux, 'ctl', return_value=subprocess.CompletedProcess([], 0)):
            cli.preview(event, settings=c or settings(RING, STRIP))
        return sent

    def test_status_color_shows_everywhere_and_is_put_back(self):
        sent = self.run_preview('GROEN')
        shown = [ip for ip, data in sent if data.get('seg', [{}])[0].get('col')]
        self.assertEqual(shown, ['192.168.1.50', '192.168.1.51', '192.168.1.52'])
        self.assertEqual(sent[1][1]['seg'][0]['stop'], 24)  # the ring's own LED count
        self.assertEqual(sent[2][1]['seg'][0]['stop'], 60)
        restored = [ip for ip, data in sent if data.get('bri') == 9]
        self.assertEqual(sorted(restored), ['192.168.1.50', '192.168.1.51', '192.168.1.52'])

    def test_effect_only_on_controllers_with_effects(self):
        sent = self.run_preview('score_180')
        self.assertNotIn('192.168.1.52', [ip for ip, _ in sent])
        self.assertIn('192.168.1.51', [ip for ip, _ in sent])

    def test_own_effect_and_none(self):
        c = settings(dict(RING, own={'score_180': 'blink|blue'}), STRIP)
        sent = self.run_preview('score_180', c=c)
        fx = {ip: data['seg'][0]['fx'] for ip, data in sent if 'fx' in data.get('seg', [{}])[0]}
        self.assertEqual(fx, {'192.168.1.50': 2, '192.168.1.51': 1})  # Rainbow here, Blink on the ring
        c['extra_wled'][0]['own'] = {'score_180': 'off'}
        self.assertNotIn('192.168.1.51', [ip for ip, _ in self.run_preview('score_180', c=c)])

    def test_effect_only_on_an_extra_controller(self):
        c = settings(dict(RING, own={'bust': 'blink|red1'}), STRIP)
        c['effects']['bust'] = 'off'
        sent = self.run_preview('bust', c=c)
        shown = [ip for ip, data in sent if 'fx' in data.get('seg', [{}])[0]]
        self.assertEqual(shown, ['192.168.1.51'])
        restored = [ip for ip, data in sent if data.get('bri') == 9]
        self.assertEqual(sorted(restored), ['192.168.1.50', '192.168.1.51'])
        with self.assertRaises(ValueError):  # nowhere to show it
            self.run_preview('bust', down=('192.168.1.51',), c=c)

    def test_unreachable_extra_does_not_stop_the_test(self):
        sent = self.run_preview('GROEN', down=('192.168.1.51',))
        self.assertEqual(sorted({ip for ip, _ in sent}), ['192.168.1.50', '192.168.1.52'])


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
