"""Dart pulse, settings migration and effect-code previews; no hardware needed."""
import copy
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch
from awled import cli, linux, pulse
from awled.config import ADDED_KEYS, DEFAULT, load, validate, write_raw


class MigrationTests(unittest.TestCase):
    def test_v31_settings_file_gets_new_defaults(self):
        old={k:v for k,v in copy.deepcopy(DEFAULT).items() if k not in ADDED_KEYS}
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'config.json';path.write_text(json.dumps(old))
            c=load(path)
            self.assertFalse(c['dart_pulse']);self.assertEqual(c['dart_pulse_depth'],50)
            self.assertEqual(json.loads(path.read_text()),old)  # loading never rewrites the file

    def test_older_files_keep_boot_color_and_manual_voice_packs(self):
        old={k:v for k,v in copy.deepcopy(DEFAULT).items() if k not in ADDED_KEYS}
        old['colors']['PAARS']=[1,2,3]
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'config.json';path.write_text(json.dumps(old))
            c=load(path)
        self.assertEqual(c['boot_color'],[1,2,3])
        self.assertFalse(c['voice_download'])
        self.assertTrue(DEFAULT['voice_download'])  # new installations download a voice

    def test_caller_voice_download_arguments(self):
        from awled.runtime import arguments
        c=copy.deepcopy(DEFAULT);c['voice_language']=6
        args=arguments('caller',c)
        self.assertEqual(args[args.index('-DL')+1],'1');self.assertEqual(args[args.index('-DLLA')+1],'6')
        c['voice_download']=False
        self.assertEqual(arguments('caller',c)[args.index('-DL')+1],'0')

    def test_boot_preview_uses_boot_color(self):
        c=copy.deepcopy(DEFAULT);c['led_count']=153;c['boot_color']=[9,8,7]
        with patch.object(cli,'wled',return_value=['Solid','Lighthouse']):
            self.assertEqual(cli.effect_payload(c,'boot')['seg'][0]['col'][0],[9,8,7])

    def test_raw_write_keeps_bytes(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'config.json';write_raw(b'{"schema": 1}\n',path)
            self.assertEqual(path.read_bytes(),b'{"schema": 1}\n')

    def test_pulse_settings_validated(self):
        for key,value in [('dart_pulse',1),('dart_pulse_depth',95),('dart_pulse_ms',100)]:
            with self.subTest(key=key):
                c=copy.deepcopy(DEFAULT);c[key]=value
                with self.assertRaises(ValueError):validate(c)


class PulseTests(unittest.TestCase):
    def test_dart_count_sources(self):
        self.assertEqual(pulse.dart_count({'numThrows':2}),2)
        self.assertEqual(pulse.dart_count({'throws':[{},{}]}),2)
        self.assertIsNone(pulse.dart_count({'status':'throw'}))
        self.assertIsNone(pulse.dart_count({'numThrows':'2'}))

    def test_only_new_darts_trigger(self):
        self.assertTrue(pulse.dart_landed(0,1))
        self.assertFalse(pulse.dart_landed(None,1))  # first look at a turn sets the baseline
        self.assertFalse(pulse.dart_landed(2,2))
        self.assertFalse(pulse.dart_landed(3,0))  # takeout resets the count

    def test_pulse_dims_and_restores_brightness(self):
        down,up,wait=pulse.pulse_commands(80,50,600)
        self.assertEqual(down,{'bri':40,'transition':2})
        self.assertEqual(up,{'bri':80,'transition':4})
        self.assertAlmostEqual(wait,0.2)
        self.assertGreaterEqual(pulse.pulse_commands(1,90,300)[0]['bri'],1)


class SwitchedOffMomentTests(unittest.TestCase):
    def test_off_moments_get_no_upstream_flag(self):
        from awled.runtime import arguments
        c=copy.deepcopy(DEFAULT)
        for key in ('score_26','score_100_139','bust'):c['effects'][key]='off'
        c['effects']['score_42']='OFF'
        args=arguments('effects',c)
        for flag in ('-S26','-A1','-B','-S42'):self.assertNotIn(flag,args)
        self.assertIn('-A2',args);self.assertIn('-S180',args)
        self.assertNotIn('off',[a.lower() for a in args])

    def test_off_moment_cannot_be_previewed(self):
        c=copy.deepcopy(DEFAULT);c['effects']['bust']='off'
        with self.assertRaisesRegex(ValueError,'no effect'):cli.effect_payload(c,'bust')


class EffectPreviewTests(unittest.TestCase):
    def setUp(self):
        self.c=copy.deepcopy(DEFAULT);self.c['led_count']=153
        self.names=['Solid','Blink','Breathe','Rainbow','Fire Flicker']

    def payload(self,expression):
        self.c['effects']['bust']=expression
        with patch.object(cli,'wled',return_value=self.names):
            return cli.effect_payload(self.c,'bust')

    def test_speed_intensity_palette_and_colors(self):
        seg=self.payload('blink|red1|white|s200|i30|p5|d4')['seg'][0]
        self.assertEqual((seg['fx'],seg['sx'],seg['ix'],seg['pal']),(1,200,30,5))
        self.assertEqual(seg['col'],[[255,0,0],[255,255,255]])

    def test_names_with_spaces_and_duration_colon(self):
        self.assertEqual(self.payload('Fire Flicker|d:5')['seg'][0]['fx'],4)

    def test_preset(self):
        self.assertEqual(self.payload('ps|7|d3'),{'on':True,'ps':7})

    def test_unknown_parts_explain_limits(self):
        with self.assertRaisesRegex(ValueError,'real game'):self.payload('blink|e:1')
        with self.assertRaisesRegex(ValueError,'not available'):self.payload('nonexistent')

    def test_dart_pulse_preview_restores(self):
        self.c.update(wled_ip='192.0.2.1',board_id='00000000-0000-0000-0000-000000000001')
        calls=[]
        def network(c,endpoint='info',data=None):
            if data is None:return {'on':True,'bri':80,'seg':[]}
            calls.append(data);return {}
        with patch.object(cli,'wled',side_effect=network),patch.object(cli.time,'sleep'),\
             patch.object(linux,'ctl',return_value=subprocess.CompletedProcess([],3)):
            cli.preview('dart_pulse',settings=self.c)
        self.assertEqual(calls[0]['seg'][0]['col'],[DEFAULT['colors']['GROEN']])
        self.assertEqual(sum(1 for d in calls if set(d)=={'bri','transition'}),6)
        self.assertEqual(calls[-1],{'on':True,'bri':80,'seg':[]})


if __name__=='__main__':unittest.main()
