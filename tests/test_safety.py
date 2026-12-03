import contextlib
import copy
import hashlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import types
import unittest
from unittest.mock import patch,Mock
from dartglow import linux,cli,system
from dartglow.config import DEFAULT

class DownloadTests(unittest.TestCase):
    def attempt(self,data,digest=None,arch='arm64'):
        asset={'url':'https://github.com/Peschi90/darts-wled/releases/download/test/darts-wled-arm64',
               'sha256':digest or hashlib.sha256(data).hexdigest()}
        with tempfile.TemporaryDirectory() as d,patch('urllib.request.build_opener') as builder:
            builder.return_value.open.return_value=io.BytesIO(data)
            linux.download(asset,Path(d)/'binary',arch,'Peschi90/darts-wled','test')
    def test_hash_mismatch(self):
        with self.assertRaisesRegex(ValueError,'SHA256'):self.attempt(b'broken','0'*64)
    def test_wrong_elf(self):
        with self.assertRaisesRegex(ValueError,'architecture'):self.attempt(b'not executable')
    def test_correct_arm64(self):
        self.attempt(b'\x7fELF\x02\x01'+b'\0'*12+(183).to_bytes(2,'little'))
    def test_wrong_architecture(self):
        with self.assertRaisesRegex(ValueError,'architecture'):
            self.attempt(b'\x7fELF\x02\x01'+b'\0'*12+(62).to_bytes(2,'little'))
    def test_foreign_source(self):
        with self.assertRaises(ValueError):
            linux.download({'url':'https://example.com/file','sha256':'0'*64},Path('unused'),'arm64','Peschi90/darts-wled','test')

class DownloadRecoveryTests(unittest.TestCase):
    ELF=b'\x7fELF\x02\x01'+b'\x00'*12+(183).to_bytes(2,'little')
    def asset(self,data):
        return {'url':'https://github.com/Peschi90/darts-wled/releases/download/test/darts-wled-arm64',
                'sha256':hashlib.sha256(data).hexdigest()}
    def run_download(self,responses):
        import urllib.error
        with tempfile.TemporaryDirectory() as d,patch('urllib.request.build_opener') as builder,patch.object(linux.time,'sleep'):
            builder.return_value.open.side_effect=responses
            linux.download(self.asset(self.ELF),Path(d)/'binary','arm64','Peschi90/darts-wled','test')
            return builder.return_value.open.call_count
    def test_expired_github_link_is_retried(self):
        import urllib.error
        expired=urllib.error.HTTPError('https://release-assets.githubusercontent.com/x',618,'jwt:expired',{},None)
        self.assertEqual(self.run_download([expired,io.BytesIO(self.ELF)]),2)
    def test_missing_file_is_not_retried(self):
        import urllib.error
        missing=urllib.error.HTTPError('https://github.com/x',404,'Not Found',{},None)
        with self.assertRaises(urllib.error.HTTPError):self.run_download([missing,io.BytesIO(self.ELF)])
    def test_installed_copy_is_reused_only_when_hash_matches(self):
        with tempfile.TemporaryDirectory() as d:
            old=Path(d)/'old';old.write_bytes(self.ELF);new=Path(d)/'new'
            with patch.object(linux,'download') as download:
                self.assertEqual(linux.fetch(self.asset(self.ELF),new,'arm64','r','t',old),'reused')
                download.assert_not_called();self.assertEqual(new.read_bytes(),self.ELF)
                old.write_bytes(b'changed')
                self.assertEqual(linux.fetch(self.asset(self.ELF),new,'arm64','r','t',old),'downloaded')
                download.assert_called_once()

class InstallerFailureTests(unittest.TestCase):
    def scenario(self,allow,download):
        with tempfile.TemporaryDirectory() as d,contextlib.ExitStack() as stack:
            root=Path(d)/'data';root.mkdir(); source=Path(d)/'source';source.mkdir()
            manifest={'components':{'darts-wled':{'repo':'Peschi90/darts-wled','tag':'test','assets':{'arm64':{}}}}}
            (source/'upstream.lock.json').write_text(json.dumps(manifest))
            stack.enter_context(patch.object(linux,'ROOT',root))
            stack.enter_context(patch.object(linux,'UNITDIR',Path(d)/'units'))
            stack.enter_context(patch.object(linux,'CONFIG',Path(d)/'config.json'))
            # Never touch the real pre-rename folders of whoever runs the tests.
            stack.enter_context(patch.object(linux,'LEGACY_ROOT',Path(d)/'legacy-data'))
            stack.enter_context(patch.object(linux,'LEGACY_CONFIG_DIR',Path(d)/'legacy-config'))
            stack.enter_context(patch.object(linux,'supported',return_value='arm64'))
            stack.enter_context(patch.object(linux,'locked',return_value=contextlib.nullcontext()))
            stack.enter_context(patch.object(linux,'load',return_value=copy.deepcopy(DEFAULT)))
            stack.enter_context(patch.object(linux,'conflict_check'))
            stack.enter_context(patch.object(linux,'download',side_effect=download))
            stack.enter_context(patch.dict(sys.modules,{'aiohttp':types.ModuleType('aiohttp'),'requests':types.ModuleType('requests')}))
            switch=stack.enter_context(patch.object(linux,'switch'))
            services=stack.enter_context(patch.object(linux,'ctl'))
            with self.assertRaises((RuntimeError,ValueError)):linux.install(source,allow)
            switch.assert_not_called();services.assert_not_called()
            self.assertFalse((Path(d)/'config.json').exists())
            self.assertEqual(list((root/'releases').glob('stage-*')),[])
    def test_download_opt_in_required(self):self.scenario(False,AssertionError('network must not run'))
    def test_failed_download_does_not_activate(self):self.scenario(True,ValueError('bad checksum'))

class PreviewTests(unittest.TestCase):
    def test_english_preview_uses_existing_color_settings(self):
        c=copy.deepcopy(DEFAULT)
        c['led_count']=153
        c['colors']['GROEN']=[12,34,56]
        before=copy.deepcopy(c)
        with patch.object(cli,'wled',side_effect=AssertionError('no network needed')):
            payload=cli.effect_payload(c,'green')
            self.assertEqual(payload,cli.effect_payload(c,'GROEN'))
        self.assertEqual(payload['seg'][0]['col'],[[12,34,56]])
        self.assertEqual(payload['seg'][0]['stop'],153)
        self.assertEqual(c,before)

    def test_failed_preview_restores_state_and_services(self):
        old={'on':False,'bri':22,'seg':[{'id':0,'fx':0}]}
        calls=[]
        def network(c,endpoint,data=None):
            if data is None:return old
            calls.append(data)
            if len(calls)==1:raise OSError('network failed')
            return {'success':True}
        with patch.object(cli,'load',return_value=copy.deepcopy(DEFAULT)),patch.object(cli,'effect_payload',return_value={'on':True}),patch.object(cli,'wled',side_effect=network),patch.object(linux,'ctl',return_value=subprocess.CompletedProcess([],0)) as ctl,patch.object(system,'WINDOWS',False):
            with self.assertRaises(OSError):cli.preview('GROEN')
            self.assertEqual(calls[-1],old)
            self.assertEqual(ctl.call_args.args,('start',*linux.UNITS))
    def test_unsupported_effect_does_not_stop_services(self):
        with patch.object(cli,'load'),patch.object(cli,'effect_payload',side_effect=ValueError('unknown')),patch.object(linux,'ctl') as ctl,patch.object(system,'WINDOWS',False):
            with self.assertRaises(ValueError):cli.preview('custom')
            ctl.assert_not_called()

if __name__=='__main__':unittest.main()
