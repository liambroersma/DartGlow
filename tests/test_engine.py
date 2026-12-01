"""DartGlow's own effect engine: Caller events to moments, effect codes to WLED state."""
import copy
from pathlib import Path
import random
import subprocess
import tempfile
import unittest
from unittest.mock import patch
from awled import engine, linux
from awled.config import DEFAULT, validate

NAMES = ['Solid', 'Blink', 'Breathe', 'Rainbow', 'Fire Flicker', 'Colorloop']


def thrown(n, value, mode='X01'):
    return {'event': 'darts-thrown', 'player': 'someone',
            'game': {'mode': mode, 'dartNumber': str(n), 'dartValue': str(value), 'pointsLeft': '300'}}


class TurnTrackerTests(unittest.TestCase):
    def setUp(self):
        self.c = copy.deepcopy(DEFAULT)
        self.t = engine.TurnTracker()

    def turn(self, *values, mode='X01'):
        return [self.t.handle(thrown(i + 1, v, mode), self.c) for i, v in enumerate(values)]

    def test_score_after_third_dart(self):
        self.assertEqual(self.turn(60, 60, 60), [None, None, 'score_180'])
        self.assertEqual(self.turn(20, 5, 1), [None, None, 'score_26'])
        self.assertEqual(self.turn(60, 60, 0), [None, None, 'score_100_139'])
        self.assertEqual(self.turn(60, 60, 20), [None, None, 'score_140_179'])
        self.assertEqual(self.turn(0, 0, 0), [None, None, 'score_0'])
        self.assertEqual(self.turn(20, 20, 5), [None, None, None])  # 45 has no effect

    def test_exact_score_beats_range_and_off_is_skipped(self):
        self.c['effects']['score_120'] = 'blink|red1'
        self.assertEqual(self.turn(60, 40, 20)[-1], 'score_120')
        self.c['effects']['score_120'] = 'off'
        self.assertEqual(self.turn(60, 40, 20)[-1], 'score_100_139')
        self.c['effects']['score_100_139'] = 'off'
        self.assertIsNone(self.turn(60, 40, 20)[-1])

    def test_duplicate_single_dart_events_count_once(self):
        c, t = self.c, self.t
        t.handle(thrown(1, 60), c); t.handle({'event': 'dart1-thrown', 'game': {'dartValue': '60', 'mode': 'X01'}}, c)
        t.handle(thrown(2, 60), c)
        self.assertEqual(t.handle(thrown(3, 60), c), 'score_180')

    def test_score_effects_only_in_x01(self):
        self.assertEqual(self.turn(60, 60, 60, mode='Cricket'), [None, None, None])
        self.assertEqual(self.turn(60, 60, 60, mode='x01')[-1], 'score_180')

    def test_bust_and_wins(self):
        c, t = self.c, self.t
        self.assertEqual(t.handle({'event': 'busted', 'game': {'mode': 'x01'}}, c), 'bust')
        won = {'event': 'game-won', 'game': {'mode': 'X01', 'dartsThrownValue': '100'}}
        self.assertEqual(t.handle(won, c), 'high_finish')  # high_finish_min is 100
        won['game']['dartsThrownValue'] = '40'
        self.assertEqual(t.handle(won, c), 'game_won')
        self.assertEqual(t.handle({'event': 'match-won', 'game': {'dartsThrownValue': '170'}}, c), 'match_won')
        c['effects']['bust'] = 'off'
        self.assertIsNone(t.handle({'event': 'busted'}, c))

    def test_takeout_resets_turn_and_bad_input_is_ignored(self):
        c, t = self.c, self.t
        t.handle(thrown(1, 60), c); t.handle(thrown(2, 60), c)
        t.handle({'event': 'darts-pulled', 'game': {}}, c)
        self.assertIsNone(t.handle(thrown(3, 60), c))
        for junk in (None, [], 'text', {'event': 'darts-thrown', 'game': 'x'}, thrown('a', 'b')):
            self.assertIsNone(t.handle(junk, c))


class BuildEffectTests(unittest.TestCase):
    def setUp(self):
        self.c = copy.deepcopy(DEFAULT)

    def test_effect_with_options_and_duration(self):
        state, seconds = engine.build_effect('blink|red1|white|s200|i30|p5|d4', NAMES, self.c, 153)
        seg = state['seg'][0]
        self.assertEqual((seg['fx'], seg['sx'], seg['ix'], seg['pal'], seg['stop']), (1, 200, 30, 5, 153))
        self.assertEqual(seg['col'], [[255, 0, 0], [255, 255, 255]])
        self.assertEqual(seconds, 4)
        self.assertEqual(engine.build_effect('rainbow', NAMES, self.c, 153)[1], self.c['effect_duration'])

    def test_presets_random_lists_and_lenient_colors(self):
        self.assertEqual(engine.build_effect('ps|7|10', NAMES, self.c, 153), ({'on': True, 'ps': 7}, 10))
        picks = {engine.build_effect('ps|1 ps|2', NAMES, self.c, 153, rng=random.Random(s))[0]['ps'] for s in range(20)}
        self.assertEqual(picks, {1, 2})
        self.assertEqual(engine.build_effect('Fire Flicker|d:5', NAMES, self.c, 153)[0]['seg'][0]['fx'], 4)
        state, _ = engine.build_effect('blink|brick|e:1', NAMES, self.c, 153)  # unknown parts skipped in a game
        self.assertEqual(state['seg'][0]['col'][0], self.c['boot_color'])
        with self.assertRaises(ValueError):
            engine.build_effect('blink|brick', NAMES, self.c, 153, strict=True)

    def test_off_and_missing_effects(self):
        with self.assertRaisesRegex(ValueError, 'no effect'):
            engine.build_effect('off', NAMES, self.c, 153)
        with self.assertRaisesRegex(ValueError, 'not available'):
            engine.build_effect('nonexistent', NAMES, self.c, 153)


class EventLogTests(unittest.TestCase):
    def test_log_keeps_game_facts_without_names(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / 'events.log'
            for i in range(45):
                engine.log_event(thrown(1, i), path)
            engine.log_event({'event': 'board', 'data': {'status': 'Takeout Started'}, 'player': 'Secret Name'}, path)
            lines = path.read_text().splitlines()
            self.assertEqual(len(lines), 40)
            self.assertIn('dartValue=44', lines[-2])
            self.assertIn('status=Takeout Started', lines[-1])
            self.assertNotIn('someone', path.read_text()); self.assertNotIn('Secret', path.read_text())


class CallerConnectionTests(unittest.IsolatedAsyncioTestCase):
    """Fake socketio module: connection problems and events end up in the system check log."""
    async def run_client(self, connect_ok, emit=None):
        import sys, types, asyncio
        handlers = {}
        class Client:
            def __init__(self, **kw): pass
            def on(self, name, fn): handlers[name] = fn
            async def connect(self, url, **kw):
                if not connect_ok: raise ConnectionError('refused')
            async def wait(self):
                for name, data in emit or []:
                    await (handlers['message'](data) if name == 'message' else handlers['*'](name, data))
                await asyncio.sleep(3600)
        received = []
        async def handle(m): received.append(m)
        with tempfile.TemporaryDirectory() as d,              patch.dict(sys.modules, {'socketio': types.SimpleNamespace(AsyncClient=Client)}),              patch.object(engine, 'EVENT_LOG', Path(d) / 'events.log'):
            task = asyncio.create_task(engine.caller_events(handle, report=lambda *a, **k: None))
            await asyncio.sleep(0.2)
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
            return received, engine.EVENT_LOG.read_text()

    async def test_failure_is_logged_once(self):
        _, log = await self.run_client(False)
        self.assertIn('cannot connect to Darts-Caller', log)
        self.assertIn('refused', log)
        self.assertEqual(log.count('cannot connect'), 1)

    async def test_events_under_other_names_are_passed_on(self):
        received, log = await self.run_client(True, [('message', '{"event": "busted"}'),
                                                     ('darts-thrown', {'game': {'dartNumber': '1'}})])
        self.assertIn('connected to Darts-Caller', log)
        self.assertEqual([m['event'] for m in received], ['busted', 'darts-thrown'])


class EngineSettingTests(unittest.TestCase):
    def test_setting_is_validated(self):
        c = copy.deepcopy(DEFAULT); c['effects_engine'] = 'other'
        with self.assertRaises(ValueError):
            validate(c)

    def test_darts_wled_service_only_with_its_engine(self):
        c = copy.deepcopy(DEFAULT)
        self.assertIn(linux.EFFECTS_UNIT, linux.light_units(c))
        c['effects_engine'] = 'dartglow'
        self.assertNotIn(linux.EFFECTS_UNIT, linux.light_units(c))
        c.update(wled_ip='192.0.2.1', board_id='00000000-0000-0000-0000-000000000001')
        with patch.object(linux, 'load', return_value=c), patch.object(linux, 'write_units'), \
             patch.object(linux, 'ctl', return_value=subprocess.CompletedProcess([], 0)) as ctl:
            linux.start()
        calls = [call.args for call in ctl.call_args_list]
        self.assertIn(('disable', '--now', linux.EFFECTS_UNIT), calls)
        self.assertIn(('restart', *linux.light_units(c)), calls)


if __name__ == '__main__':
    unittest.main()
