import ast
import asyncio
import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from awled.config import DEFAULT,validate,save,load,led_count
from awled.runtime import arguments
from awled.linux import units,MARKER

class ConfigTests(unittest.TestCase):
    def setUp(self):self.c=copy.deepcopy(DEFAULT)
    def test_roundtrip(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'settings.json';save(self.c,p);self.assertEqual(load(p),self.c)
    def test_bad_values(self):
        for key,value in [('wled_ip','127.0.0.1/evil'),('board_id','bad'),('brightness',256),
                          ('led_count',-1),('auth_interval',0),('boot_speed',True),('watchdog_interval',60)]:
            with self.subTest(key=key):
                c=copy.deepcopy(self.c);c[key]=value
                with self.assertRaises(ValueError):validate(c)
    def test_rgb(self):
        self.c['colors']['GROEN']=[255,0,300]
        with self.assertRaises(ValueError):validate(self.c)
    def test_required(self):
        with self.assertRaises(ValueError):validate(self.c,ready=True)
    def test_high_finish_matches_upstream_limit(self):
        self.c['high_finish_min']=170
        validate(self.c)
        for value in (171,180):
            self.c['high_finish_min']=value
            with self.assertRaises(ValueError):validate(self.c)
    def test_led_override_avoids_network(self):
        self.c['led_count']=153
        with patch('awled.config.wled',side_effect=AssertionError):self.assertEqual(led_count(self.c),153)
    def test_led_autodetect(self):
        with patch('awled.config.wled',return_value={'leds':{'count':240}}):self.assertEqual(led_count(self.c),240)
    def test_led_invalid(self):
        with patch('awled.config.wled',return_value={'leds':{'count':0}}):
            with self.assertRaises(ValueError):led_count(self.c)
    def test_arguments_keep_no_board_stop(self):
        args=arguments('effects',self.c)
        self.assertEqual(args[args.index('-BSS')+1],'0');self.assertEqual(args[args.index('-BSW')+1],'0')
        self.assertIn('rainbow|d6',args)
    def test_effects_not_shell(self):
        self.c['effects']['bust']='blink|red1; echo example'
        self.assertIn('blink|red1; echo example',arguments('effects',self.c))
    def test_web_unit_is_separate_from_light_services(self):
        from awled.linux import WEB_UNIT,UNITS
        self.assertIn(WEB_UNIT,units(self.c));self.assertNotIn(WEB_UNIT,UNITS)
        self.assertIn('-m awled.web',units(self.c)[WEB_UNIT])
    def test_units_namespace(self):
        for name,value in units(self.c).items():
            self.assertTrue(name.startswith('awled-'));self.assertTrue(value.startswith(MARKER))
            self.assertNotIn('autodarts.service',value)

def functions_from_proxy():
    # Execute exact production functions without starting hardware or reading /proc.
    tree=ast.parse((Path(__file__).parents[1]/'awled/proxy.py').read_text(encoding='utf-8'))
    subset=ast.Module(body=[n for n in tree.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef)) and n.name in ('get_mode','color_command','is_status_command')],type_ignores=[])
    from awled import pulse
    ns={'dart_count':pulse.dart_count};exec(compile(subset,'proxy.py','exec'),ns);return ns

class TakeoutTests(unittest.IsolatedAsyncioTestCase):
    async def mode(self,status,own,connected=True,running=True):
        ns=functions_from_proxy()
        async def local(*args):return dict(status=status,connected=connected,running=running)
        async def player(*args):return own,'test'
        ns.update(get_json=local,get_player=player)
        return (await ns['get_mode'](None))[0]
    async def test_manual_takeout_switch(self):self.assertEqual(await self.mode('takeoutInProgress',False),'BLAUW')
    async def test_automatic_takeout(self):self.assertEqual(await self.mode('takeoutInProgress',True),'GEEL')
    async def test_unknown_takeout(self):self.assertEqual(await self.mode('takeoutInProgress',None),'GEEL')
    async def test_return_to_self(self):self.assertEqual(await self.mode('throw',True),'GROEN')
    async def test_calibration_priority(self):self.assertEqual(await self.mode('calibrating',False),'PAARS')
    async def test_stopped_priority(self):self.assertEqual(await self.mode('takeoutInProgress',False,running=False),'ORANJE')
    async def test_disconnected(self):self.assertEqual(await self.mode('throw',True,connected=False),'ORANJE')
    async def test_no_match_takeout(self):self.assertEqual(await self.mode('takeout',True),'GROEN')

class ProvenanceTests(unittest.TestCase):
    def test_manifest(self):
        data=json.loads((Path(__file__).parents[1]/'upstream.lock.json').read_text())
        for name,item in data['components'].items():
            for arch,a in item['assets'].items():
                self.assertIn(arch,('arm64','amd64'));self.assertRegex(a['sha256'],r'^[a-f0-9]{64}$')
                self.assertTrue(a['url'].startswith('https://github.com/Peschi90/'+name+'/releases/download/'))

if __name__=='__main__':unittest.main()
