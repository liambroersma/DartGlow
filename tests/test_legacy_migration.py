import contextlib
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch
from scripts import legacy_migration as m

class MigrationTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.home=Path(self.tmp.name);self.user=self.home/'units';self.system=self.home/'system'
        self.user.mkdir();self.system.mkdir();self.backup=self.home/'darts-backups/test';self.backup.mkdir(parents=True)
        self.stack=contextlib.ExitStack();self.addCleanup(self.stack.close)
        for key,value in [('HOME',self.home),('UNITDIR',self.user),('SYSTEMDIR',self.system)]:
            self.stack.enter_context(patch.object(m,key,value))
        self.stack.enter_context(patch.object(m,'verify_backup'))
        self.ctl=self.stack.enter_context(patch.object(m,'ctl',side_effect=self.fake_ctl))
        self.root=self.stack.enter_context(patch.object(m,'rootctl'))
        self.command=self.stack.enter_context(patch.object(m,'command',side_effect=self.fake_command))
        for name in m.NAMES:(self.user/name).write_text('legacy '+name)
        (self.system/m.POWER).write_text('legacy shutdown')
        (self.user/'autodarts.service').write_text('leave unchanged')
        dropin=self.user/'darts-caller.service.d';dropin.mkdir();(dropin/'time-sync.conf').write_text('timesync')
    def fake_ctl(self,system,*args,**kw):
        out=''
        if args[0]=='is-active':out='inactive' if args[1]=='darts-auth-watchdog.service' else 'active'
        if args[0]=='is-enabled':out='static' if args[1]=='darts-auth-watchdog.service' else 'enabled'
        if args[0]=='show':out=str((self.system if system else self.user)/args[1])
        return subprocess.CompletedProcess(args,0,out+'\n','')
    def fake_command(self,*args,**kw):
        if args[:2]==('sudo','mv'):Path(args[-2]).rename(args[-1])
        elif args[:2]==('sudo','cp'):
            src=Path(args[-2]);dest=Path(args[-1])
            if src.is_dir():shutil.copytree(src,dest)
            else:shutil.copy2(src,dest)
        return subprocess.CompletedProcess(args,0,'','')
    def test_retire_and_restore_preserve_autodarts_and_dropins(self):
        m.retire(self.backup)
        self.assertFalse((self.user/'darts-caller.service').exists())
        self.assertFalse((self.system/m.POWER).exists())
        self.assertEqual((self.user/'autodarts.service').read_text(),'leave unchanged')
        import json
        folder=self.backup/'legacy-services';data=json.loads((folder/'state.json').read_text())
        m.restore(folder,data)
        self.assertEqual((self.user/'darts-caller.service.d/time-sync.conf').read_text(),'timesync')
        self.assertEqual((self.system/m.POWER).read_text(),'legacy shutdown')
        self.assertTrue((folder/'retired/user/darts-caller.service').exists())
        for call in self.ctl.call_args_list:
            if call.args[1] in ('stop','start','disable','enable'):
                self.assertNotIn('autodarts.service',call.args)
    def test_existing_new_installation_blocks_retire(self):
        (self.user/'awled-proxy.service').write_text('new')
        with self.assertRaises(RuntimeError):m.retire(self.backup)
        self.root.assert_not_called();self.assertTrue((self.user/'darts-caller.service').exists())
    def test_second_retire_does_not_overwrite_recovery(self):
        m.prepare(self.backup)
        with self.assertRaises(RuntimeError):m.prepare(self.backup)
        self.root.assert_not_called()
    def test_changed_original_blocks_restore(self):
        folder,data=m.prepare(self.backup)
        (self.user/'darts-caller.service').write_text('changed')
        with self.assertRaises(RuntimeError):m.restore(folder,data)
        self.root.assert_not_called()
    def test_stop_failure_restores_without_removing_originals(self):
        original=self.fake_ctl
        def fail(system,*args,**kw):
            if args[0]=='stop':raise subprocess.CalledProcessError(1,args)
            return original(system,*args,**kw)
        self.ctl.side_effect=fail
        with self.assertRaises(subprocess.CalledProcessError):m.retire(self.backup)
        self.assertEqual((self.user/'darts-caller.service').read_text(),'legacy darts-caller.service')
        self.assertTrue((self.system/m.POWER).exists())

if __name__=='__main__':unittest.main()
