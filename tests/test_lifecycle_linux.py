"""Filesystem transaction tests for Linux CI; no system services or downloads used."""
import contextlib
import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import types
import unittest
from unittest.mock import patch
from awled import linux
from awled.config import DEFAULT

@unittest.skipUnless(sys.platform=='linux','Linux symlink/lifecycle test; run in CI')
class LifecycleTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.base=Path(self.tmp.name);self.root=self.base/'data';self.root.mkdir()
        self.src=self.base/'source';self.src.mkdir();self.unitdir=self.base/'units';self.unitdir.mkdir()
        self.config=self.base/'config.json'
        manifest={'components':{'darts-wled':{'repo':'Peschi90/darts-wled','tag':'test','assets':{'arm64':{}}}}}
        (self.src/'upstream.lock.json').write_text(json.dumps(manifest))
        self.stack=contextlib.ExitStack();self.addCleanup(self.stack.close)
        for key,value in [('ROOT',self.root),('UNITDIR',self.unitdir),('CONFIG',self.config)]:self.stack.enter_context(patch.object(linux,key,value))
        self.stack.enter_context(patch.object(linux,'supported',return_value='arm64'))
        self.stack.enter_context(patch.object(linux,'conflict_check'))
        self.stack.enter_context(patch.object(linux,'create_launcher'))
        self.stack.enter_context(patch.object(linux,'welcome'))
        self.stack.enter_context(patch.object(linux,'migrate_home'))
        self.stack.enter_context(patch.object(linux,'ensure_boot'))
        self.stack.enter_context(patch.object(linux,'load',return_value=copy.deepcopy(DEFAULT)))
        self.stack.enter_context(patch.object(linux,'save',side_effect=lambda c,p=None:(p or self.config).write_text(json.dumps(c))))
        self.stack.enter_context(patch.object(linux,'ctl',return_value=subprocess.CompletedProcess([],3)))
        self.stack.enter_context(patch.object(linux,'run',return_value=subprocess.CompletedProcess([],0,'','')))
        self.stack.enter_context(patch.object(linux,'download',side_effect=lambda a,p,*args:p.write_bytes(b'fake checked binary')))
        self.stack.enter_context(patch.dict(sys.modules,{'aiohttp':types.ModuleType('aiohttp'),'requests':types.ModuleType('requests')}))
    def test_reinstall_no_duplicate_release_or_config_reset(self):
        linux.install(self.src,True);original=(self.root/'current').resolve()
        self.config.write_text('private settings marker')
        linux.install(self.src,True)
        self.assertEqual((self.root/'current').resolve(),original)
        self.assertEqual(self.config.read_text(),'private settings marker')
        self.assertEqual(len(list((self.root/'releases').iterdir())),1)
    def test_failed_upgrade_restores_previous_release(self):
        linux.install(self.src,True);original=(self.root/'current').resolve()
        old_units={p.name:p.read_bytes() for p in self.unitdir.iterdir()}
        (self.src/'changed.txt').write_text('new version')
        with patch.object(linux,'write_units',side_effect=RuntimeError('simulated activation error')):
            with self.assertRaises(RuntimeError):linux.install(self.src,True)
        self.assertEqual((self.root/'current').resolve(),original)
        self.assertEqual({p.name:p.read_bytes() for p in self.unitdir.iterdir()},old_units)
        self.assertEqual(len(list((self.root/'releases').iterdir())),1)
