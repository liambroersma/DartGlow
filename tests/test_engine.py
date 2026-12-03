"""DartGlow's own effect engine: Autodarts match states to moments, effect codes to WLED state."""
import copy
from pathlib import Path
import random
import subprocess
import tempfile
import unittest
from unittest.mock import patch
from dartglow import engine, linux
from dartglow.config import DEFAULT, validate

NAMES = ['Solid', 'Blink', 'Breathe', 'Rainbow', 'Fire Flicker', 'Colorloop']
BOARD = 'board-uuid'


def match(turns=(), player=0, game_winner=-1, winner=-1, variant='X01', mid='m1'):
    """A match state shaped like Autodarts': this board plays as player 0."""
    return {'id': mid, 'variant': variant, 'player': player, 'gameWinner': game_winner, 'winner': winner,
            'players': [{'id': 'p-me', 'name': 'Secret Name', 'boardId': BOARD},
                        {'id': 'p-other', 'name': 'Other Name', 'boardId': 'other-board'}],
            'turns': list(turns)}


def turn(tid, darts, owner='p-me', busted=False, points=None):
    t = {'id': tid, 'playerId': owner, 'busted': busted,
         'throws': [{'segment': {'number': n, 'multiplier': m, 'name': 'x'}} for n, m in darts]}
    if points is not None:
        t['points'] = points
    return t


class MatchTrackerTests(unittest.TestCase):
    def setUp(self):
        self.c = copy.deepcopy(DEFAULT)
        self.t = engine.MatchTracker()
        self.t.handle(match(), BOARD, self.c)  # first state = baseline

    def feed(self, state):
        return self.t.handle(state, BOARD, self.c)

    def test_score_after_third_dart_once(self):
        self.assertIsNone(self.feed(match([turn('t1', [(20, 3)])])))
        self.assertIsNone(self.feed(match([turn('t1', [(20, 3), (20, 3)])])))
        self.assertEqual(self.feed(match([turn('t1', [(20, 3)] * 3)])), 'score_180')
        self.assertIsNone(self.feed(match([turn('t1', [(20, 3)] * 3)])))  # repeated state

    def test_points_field_and_ranges(self):
        self.assertEqual(self.feed(match([turn('t2', [(1, 1)] * 3, points=26)])), 'score_26')
        self.assertEqual(self.feed(match([turn('t3', [(20, 3), (20, 2), (5, 1)])])), 'score_100_139')
        self.assertEqual(self.feed(match([turn('t4', [(20, 3), (20, 3), (20, 1)])])), 'score_140_179')
        self.assertIsNone(self.feed(match([turn('t5', [(20, 1), (5, 1), (2, 1)])])))  # 27 has no effect
        self.assertEqual(self.feed(match([turn('t6', [(0, 0)] * 3)])), 'score_0')

    def test_opponent_turns_and_other_games_are_ignored(self):
        self.assertIsNone(self.feed(match([turn('o1', [(20, 3)] * 3, owner='p-other')], player=1)))
        self.assertIsNone(self.feed(match([turn('c1', [(20, 3)] * 3)], variant='Cricket')))

    def test_bust(self):
        self.assertEqual(self.feed(match([turn('t7', [(20, 3)], busted=True)])), 'bust')
        self.assertIsNone(self.feed(match([turn('t7', [(20, 3)], busted=True)])))
        self.c['effects']['bust'] = 'off'
        self.assertIsNone(self.feed(match([turn('t8', [(20, 3)], busted=True)])))

    def test_leg_and_match_won(self):
        self.assertEqual(self.feed(match([turn('t9', [(20, 3), (20, 3), (20, 2)])], game_winner=0)), 'high_finish')
        self.assertIsNone(self.feed(match([turn('t9', [(20, 3), (20, 3), (20, 2)])], game_winner=0)))
        self.assertEqual(self.feed(match([turn('t10', [(20, 2)])], game_winner=-1)), None)
        self.assertEqual(self.feed(match([turn('t10', [(20, 2)])], game_winner=0)), 'game_won')
        self.assertEqual(self.feed(match([turn('t11', [(25, 2)])], winner=0, game_winner=0)), 'match_won')

    def test_opponent_win_is_ignored(self):
        self.assertIsNone(self.feed(match([turn('o2', [(20, 2)], owner='p-other')], game_winner=1, player=1)))

    def test_baseline_does_not_replay_and_new_match_resets(self):
        t = engine.MatchTracker()
        done = match([turn('t1', [(20, 3)] * 3)], game_winner=0, mid='m9')
        self.assertIsNone(t.handle(done, BOARD, self.c))
        self.assertIsNone(t.handle(done, BOARD, self.c))
        self.assertIsNone(t.handle(match([turn('n1', [(20, 3)] * 3)], mid='m10'), BOARD, self.c))  # new match: baseline
        self.assertEqual(t.handle(match([turn('n2', [(20, 3)] * 3)], mid='m10'), BOARD, self.c), 'score_180')

    def test_bad_input_is_ignored(self):
        for junk in (None, [], 'text', {'turns': 'x'}, {'turns': [None]}, match([{'throws': 'x'}])):
            self.assertIsNone(self.feed(junk))


class LogTests(unittest.TestCase):
    def test_describe_and_structure_have_no_names_or_ids(self):
        state = match([turn('t1', [(20, 3), (19, 1)])], game_winner=-1)
        text = engine.describe(state, BOARD) + ' ' + engine.structure(state)
        for secret in ('Secret Name', 'Other Name', BOARD, 'p-me', 't1'):
            self.assertNotIn(secret, text)
        self.assertIn('throws=2', text); self.assertIn('points=79', text); self.assertIn('own=[0]', text)
        self.assertIn('turn=busted,id,playerId,throws', text)

    def test_log_keeps_last_40_lines(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / 'log'
            for i in range(45):
                engine.log_line(f'line {i}', path)
            lines = path.read_text().splitlines()
            self.assertEqual(len(lines), 40)
            self.assertTrue(lines[-1].endswith('line 44'))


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


class DartsWledRemovalTests(unittest.TestCase):
    def test_old_engine_setting_is_dropped_on_load(self):
        old = copy.deepcopy(DEFAULT); old['effects_engine'] = 'darts-wled'
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / 'config.json'; path.write_text(__import__('json').dumps(old))
            from dartglow.config import load
            self.assertNotIn('effects_engine', load(path))
        with self.assertRaises(ValueError):
            validate(old)

    def test_update_retires_only_our_darts_wled_service(self):
        c = copy.deepcopy(DEFAULT)
        with tempfile.TemporaryDirectory() as d, patch.object(linux, 'UNITDIR', Path(d)), \
             patch.object(linux, 'ctl', return_value=subprocess.CompletedProcess([], 0)) as ctl:
            legacy = Path(d) / linux.LEGACY_EFFECTS_UNIT
            legacy.write_text(linux.MARKER + '[Service]\n')
            linux.write_units(c)
            self.assertFalse(legacy.exists())
            self.assertIn(('disable', '--now', linux.LEGACY_EFFECTS_UNIT), [call.args for call in ctl.call_args_list])
            self.assertNotIn(linux.LEGACY_EFFECTS_UNIT, linux.units(c))
            legacy.write_text('# someone else\n')
            linux.write_units(c)
            self.assertTrue(legacy.exists())  # not ours: left alone

    def test_rollback_target_can_get_its_darts_wled_service_back(self):
        self.assertIn(linux.LEGACY_EFFECTS_UNIT, linux.units(copy.deepcopy(DEFAULT), legacy_effects=True))
        self.assertNotIn(linux.LEGACY_EFFECTS_UNIT, linux.UNITS)


if __name__ == '__main__':
    unittest.main()


class FirstTurnTests(unittest.TestCase):
    def test_first_state_with_a_turn_in_progress_still_plays_its_score(self):
        c = copy.deepcopy(DEFAULT); t = engine.MatchTracker()
        self.assertIsNone(t.handle(match([turn('a', [(20, 3)])], mid='new'), BOARD, c))
        self.assertEqual(t.handle(match([turn('a', [(20, 3)] * 3)], mid='new'), BOARD, c), 'score_180')


class ScoreRangeTests(unittest.TestCase):
    def setUp(self):
        self.c = copy.deepcopy(DEFAULT)

    def test_custom_ranges_and_priority(self):
        c = self.c
        c['effects']['range_60_99'] = 'running|green1'
        c['effects']['range_120_130'] = 'blink|red1'
        self.assertEqual(engine.score_moment(60, c), 'range_60_99')
        self.assertEqual(engine.score_moment(99, c), 'range_60_99')
        self.assertIsNone(engine.score_moment(59, c))
        self.assertEqual(engine.score_moment(125, c), 'range_120_130')  # narrowest wins
        self.assertEqual(engine.score_moment(110, c), 'score_100_139')
        c['effects']['score_125'] = 'rainbow'
        self.assertEqual(engine.score_moment(125, c), 'score_125')  # exact score first
        c['effects']['range_120_130'] = 'off'
        self.assertEqual(engine.score_moment(121, c), 'score_100_139')

    def test_range_keys_are_validated(self):
        for key, ok in (('range_60_99', True), ('range_0_180', True), ('range_99_60', False),
                        ('range_100_181', False), ('range_a_b', False), ('score_181', False)):
            with self.subTest(key=key):
                c = copy.deepcopy(DEFAULT); c['effects'][key] = 'solid'
                if ok:
                    validate(c)
                else:
                    with self.assertRaises(ValueError):
                        validate(c)


class FieldMomentTests(unittest.TestCase):
    def setUp(self):
        self.c = copy.deepcopy(DEFAULT)
        self.t = engine.MatchTracker()
        self.t.handle(match(), BOARD, self.c)

    def feed(self, darts, tid='f1', **kw):
        return self.t.handle(match([turn(tid, darts, **kw)]), BOARD, self.c)

    def test_field_keys(self):
        seg = lambda n, m: {'segment': {'number': n, 'multiplier': m}}
        self.assertEqual([engine.field_key(seg(*x)) for x in ((20, 3), (25, 2), (25, 1), (0, 0), (7, 1), (19, 2))],
                         ['t20', 'd25', 's25', 'miss', 's7', 'd19'])
        self.assertIsNone(engine.field_key(seg(25, 3)))
        self.assertIsNone(engine.field_key({'points': 60}))

    def test_field_effect_per_dart(self):
        self.c['effects']['field_t20'] = 'solid|gold1|d1'
        self.assertEqual(self.feed([(20, 3)]), 'field_t20')
        self.assertIsNone(self.feed([(20, 3)]))  # same dart again
        self.assertIsNone(self.feed([(20, 3), (19, 3)]))  # t19 has no effect
        self.assertEqual(self.feed([(20, 3), (19, 3), (20, 3)]), 'score_140_179')  # 60 + 57 + 60 = 177

    def test_combo_beats_score_and_score_beats_field(self):
        self.c['effects']['field_t20'] = 'solid|gold1|d1'
        self.c['effects']['combo_t20_t20_t20'] = 'rainbow|d3'
        self.feed([(20, 3)], tid='c1'); self.feed([(20, 3)] * 2, tid='c1')
        self.assertEqual(self.feed([(20, 3)] * 3, tid='c1'), 'combo_t20_t20_t20')
        del self.c['effects']['combo_t20_t20_t20']
        self.feed([(20, 3)], tid='c2'); self.feed([(20, 3)] * 2, tid='c2')
        self.assertEqual(self.feed([(20, 3)] * 3, tid='c2'), 'score_180')

    def test_combo_in_any_order_and_field_on_third_dart_without_score(self):
        self.c['effects']['combo_d25_s20_t1'] = 'blink|red1'
        self.feed([(1, 3)], tid='c3'); self.feed([(1, 3), (25, 2)], tid='c3')
        self.assertEqual(self.feed([(1, 3), (25, 2), (20, 1)], tid='c3'), 'combo_d25_s20_t1')
        self.c['effects']['field_s1'] = 'solid'
        self.feed([(1, 1)], tid='c4'); self.feed([(1, 1), (1, 1)], tid='c4')
        self.assertEqual(self.feed([(1, 1)] * 3, tid='c4'), 'field_s1')  # 3 has no score effect

    def test_field_and_combo_keys_validated(self):
        for key, ok in (('field_t20', True), ('field_d25', True), ('field_s25', True), ('field_miss', True),
                        ('field_t25', False), ('field_t21', False), ('combo_d25_s20_t1', True),
                        ('combo_t1_s20_d25', False), ('combo_t20_t20', False)):
            with self.subTest(key=key):
                c = copy.deepcopy(DEFAULT); c['effects'][key] = 'solid'
                if ok:
                    validate(c)
                else:
                    with self.assertRaises(ValueError):
                        validate(c)


class PlayerColorTests(unittest.TestCase):
    def test_player_color_only_for_own_turn(self):
        c = copy.deepcopy(DEFAULT); c['player_colors'] = {'Anna': [1, 2, 3]}
        self.assertEqual(engine.player_rgb('GROEN', 'Anna', c), [1, 2, 3])
        self.assertIsNone(engine.player_rgb('GROEN', 'Ben', c))
        self.assertIsNone(engine.player_rgb('BLAUW', 'Anna', c))
        self.assertIsNone(engine.player_rgb('GROEN', None, c))
        self.assertEqual(engine.player_rgb('GROEN', ' ANNA ', c), [1, 2, 3])  # Autodarts uses capitals

    def test_player_colors_validated(self):
        for value, ok in (({'Anna': [1, 2, 3]}, True), ({}, True), ({'': [1, 2, 3]}, False),
                          ({'Anna': [1, 2, 300]}, False), ({'x' * 41: [0, 0, 0]}, False),
                          ({f'p{i}': [0, 0, 0] for i in range(17)}, False), ([], False)):
            with self.subTest(value=value if len(str(value)) < 60 else 'long'):
                c = copy.deepcopy(DEFAULT); c['player_colors'] = value
                if ok:
                    validate(c)
                else:
                    with self.assertRaises(ValueError):
                        validate(c)


class CricketTests(unittest.TestCase):
    def setUp(self):
        self.c = copy.deepcopy(DEFAULT)
        self.t = engine.MatchTracker()
        self.t.handle(match(variant='Cricket'), BOARD, self.c)

    def cricket_turn(self, tid, darts, marks):
        t = turn(tid, darts, points=0); t['marks'] = marks
        return self.t.handle(match([t], variant='Cricket'), BOARD, self.c)

    def test_marks_moment_after_third_dart(self):
        self.c['effects']['marks_9'] = 'rainbow|d3'
        self.assertIsNone(self.cricket_turn('k1', [(20, 3)], 3))
        self.assertIsNone(self.cricket_turn('k1', [(20, 3), (19, 3)], 6))
        self.assertEqual(self.cricket_turn('k1', [(20, 3), (19, 3), (18, 3)], 9), 'marks_9')
        self.assertIsNone(self.cricket_turn('k2', [(20, 1), (19, 1), (5, 1)], 2))  # no effect for 2

    def test_x01_scores_do_not_play_in_cricket(self):
        self.assertIsNone(self.cricket_turn('k3', [(20, 3)] * 3, 9))  # 180 points are not a Cricket moment

    def test_fields_and_wins_still_play_in_cricket(self):
        self.c['effects']['field_d25'] = 'solid'
        self.assertEqual(self.cricket_turn('k4', [(25, 2)], 2), 'field_d25')
        won = turn('k5', [(25, 2)]); won['marks'] = 2
        self.assertEqual(self.t.handle(match([won], variant='Cricket', game_winner=0, winner=0), BOARD, self.c), 'match_won')

    def test_marks_keys_validated(self):
        for key, ok in (('marks_9', True), ('marks_1', True), ('marks_0', False), ('marks_10', False)):
            with self.subTest(key=key):
                c = copy.deepcopy(DEFAULT); c['effects'][key] = 'solid'
                if ok:
                    validate(c)
                else:
                    with self.assertRaises(ValueError):
                        validate(c)


class TacticsTests(unittest.TestCase):
    def test_marks_also_in_tactics(self):
        c = copy.deepcopy(DEFAULT); c['effects']['marks_6'] = 'solid'
        t = engine.MatchTracker(); t.handle(match(variant='Tactics'), BOARD, c)
        done = turn('x1', [(10, 3), (11, 3), (12, 1)], points=0); done['marks'] = 6
        self.assertEqual(t.handle(match([done], variant='Tactics'), BOARD, c), 'marks_6')
