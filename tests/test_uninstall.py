import contextlib
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch
from dartglow import linux

class UninstallTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.home=Path(self.tmp.name)
        self.units=self.home/'units';self.units.mkdir()
        self.root=self.home/'data';self.root.mkdir()
        self.launcher=self.home/'.local/bin/dartglow'
        self.launcher.parent.mkdir(parents=True)
        self.launcher.write_text('#!/bin/sh\n'+linux.MARKER)
        self.poweroff=self.home/'dartglow-poweroff.service'
        self.stack=contextlib.ExitStack();self.addCleanup(self.stack.close)
        for key,value in [('ROOT',self.root),('UNITDIR',self.units),('POWEROFF_PATH',self.poweroff),
                          ('LEGACY_POWEROFF_PATH',self.home/'awled-poweroff.service')]:
            self.stack.enter_context(patch.object(linux,key,value))
        self.stack.enter_context(patch.object(Path,'home',return_value=self.home))
        self.stack.enter_context(patch.object(linux,'locked',return_value=contextlib.nullcontext()))
        self.stack.enter_context(patch.object(linux,'migrate_home'))
        self.stack.enter_context(patch.object(linux,'load',side_effect=ValueError('broken settings')))
        self.ctl=self.stack.enter_context(patch.object(linux,'ctl'))
        self.run=self.stack.enter_context(patch.object(linux,'run'))
        for name in [*linux.UNITS,linux.SIGNIN_UNIT,linux.WEB_UNIT,linux.LEGACY_EFFECTS_UNIT]:
            (self.units/name).write_text(linux.MARKER+'[Service]\n')
        # A unit and the menu command left under their pre-rename names.
        (self.units/'awled-web.service').write_text(linux.LEGACY_MARKER+'[Service]\n')
        legacy=self.home/'.local/bin/autodarts-wled'; legacy.write_text('#!/bin/sh\n'+linux.LEGACY_MARKER)
    def test_removes_own_units_preserves_user_data_and_autodarts(self):
        sentinels=[self.root/'backup',self.home/'tokens.json',self.units/'autodarts.service']
        for p in sentinels:p.write_text('keep')
        linux.uninstall()
        for p in sentinels:self.assertEqual(p.read_text(),'keep')
        self.assertFalse(self.launcher.exists())
        self.assertEqual(list(self.units.iterdir()),[self.units/'autodarts.service'])
        self.run.assert_not_called()
    def test_repeated_uninstall(self):
        linux.uninstall();self.ctl.reset_mock();linux.uninstall()
        self.ctl.assert_called_once_with('daemon-reload')
    def test_foreign_unit_rejected_before_stopping(self):
        (self.units/'awled-proxy.service').write_text('# Someone else owns this\n')
        with self.assertRaises(RuntimeError):linux.uninstall()
        self.ctl.assert_not_called();self.run.assert_not_called()
        self.assertTrue(self.launcher.exists())
    def test_foreign_shutdown_rejected_before_stopping(self):
        self.poweroff.write_text('foreign service')
        with patch.object(linux,'poweroff_unit',return_value=linux.MARKER):
            with self.assertRaises(RuntimeError):linux.uninstall()
        self.ctl.assert_not_called();self.run.assert_not_called()
    def test_stop_failure_keeps_files(self):
        self.ctl.side_effect=subprocess.CalledProcessError(1,['systemctl','stop'])
        with self.assertRaises(subprocess.CalledProcessError):linux.uninstall()
        self.assertTrue((self.units/linux.LIGHTS_UNIT).exists())
        self.assertTrue(self.launcher.exists())
    def test_foreign_launcher_rejected(self):
        self.launcher.write_text('other application')
        with self.assertRaises(RuntimeError):linux.uninstall()
        self.ctl.assert_not_called();self.run.assert_not_called()

if __name__=='__main__':unittest.main()
