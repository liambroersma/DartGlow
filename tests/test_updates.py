"""Updates and rollback from the web app: git checks, the transient installer job and its status."""
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch
from dartglow import linux, system, updates


class UpdateTests(unittest.TestCase):
    def setUp(self):
        patcher = patch.object(system, 'WINDOWS', False); patcher.start(); self.addCleanup(patcher.stop)
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        base = Path(self.tmp.name)
        self.root = base / 'data'; self.root.mkdir()
        self.source = base / 'dartglow'; (self.source / '.git').mkdir(parents=True)
        (self.source / 'install.sh').write_text('#!/bin/sh\n')
        for name, value in (('ROOT', self.root), ('SOURCE_FILE', self.root / 'source-path'), ('LOG', self.root / 'update.log')):
            patcher = patch.object(updates, name, value); patcher.start(); self.addCleanup(patcher.stop)
        (self.root / 'source-path').write_text(str(self.source) + '\n')

    def fake_git(self, replies):
        def git(source, *args, timeout=60):
            key = args[0]
            if isinstance(replies.get(key), Exception):
                raise replies[key]
            return replies.get(key, '')
        return patch.object(updates, 'git', side_effect=git)

    def test_source_is_recorded_by_the_installer(self):
        with patch.object(linux, 'ROOT', self.root):
            linux.record_source(self.source)
        self.assertEqual(updates.source_dir(), self.source)
        (self.root / 'source-path').write_text('relative/path\n')
        self.assertIsNone(updates.source_dir())

    def test_check_reports_changes_and_rollback(self):
        (self.root / 'previous').write_text('x')
        with self.fake_git({'rev-list': '2', 'log': 'Add presets\nFix ranges', 'status': ''}), \
             patch.object(updates, 'running', return_value=False):
            result = updates.check()
        self.assertEqual(result, {'available': 2, 'changes': ['Add presets', 'Fix ranges'], 'blocked': False,
                                  'can_roll_back': True, 'running': False})

    def test_check_explains_offline_and_missing_clone(self):
        with self.fake_git({'fetch': subprocess.CalledProcessError(1, 'git')}):
            with self.assertRaisesRegex(ValueError, 'Could not reach GitHub'):
                updates.check()
        (self.root / 'source-path').unlink()
        with self.assertRaisesRegex(ValueError, 'not installed from a git download'):
            updates.check()

    def test_update_refuses_hand_changes_and_runs_installer_in_own_unit(self):
        with self.fake_git({'status': ' M dartglow/web.py'}), patch.object(updates, 'launch') as launch:
            with self.assertRaisesRegex(ValueError, 'changed by hand'):
                updates.start_update()
            launch.assert_not_called()
        with self.fake_git({'status': ''}), patch.object(updates, 'launch') as launch:
            updates.start_update()
        launch.assert_called_once_with('/usr/bin/python3 -m dartglow.linux install --download-official', self.source)

    def test_launch_uses_transient_unit_with_private_log(self):
        with patch.object(updates, 'running', return_value=False), patch.object(updates.subprocess, 'run') as run:
            updates.launch('/usr/bin/python3 -m dartglow.linux rollback', self.root)
        args = run.call_args.args[0]
        self.assertEqual(args[:4], ['systemd-run', '--user', '--quiet', '--collect'])
        self.assertIn('--unit=dartglow-update.service', args)
        self.assertIn('--property=UMask=0077', args)
        self.assertEqual(args[-1], '/usr/bin/python3 -m dartglow.linux rollback; echo "exit=$?"')
        with patch.object(updates, 'running', return_value=True):
            with self.assertRaisesRegex(ValueError, 'already running'):
                updates.launch('x', self.root)

    def test_windows_says_updates_come_later(self):
        with patch.object(system, 'WINDOWS', True), patch.object(updates, 'git') as git:
            for start in (updates.start_update, updates.start_rollback):
                with self.assertRaisesRegex(ValueError, 'DartGlow-Setup.exe'):
                    start()
            with self.assertRaisesRegex(ValueError, 'DartGlow-Setup.exe'):
                updates.check()
        git.assert_not_called()  # nothing changed in the downloaded files

    def test_status_from_log(self):
        updates.LOG.write_text('darts-caller: verified copy of the installed version\n\nDartGlow is ready.\nexit=0\n')
        with patch.object(updates, 'running', return_value=False):
            self.assertEqual(updates.status(), {'running': False, 'done': True, 'ok': True, 'last': 'DartGlow is ready.'})
        updates.LOG.write_text('RuntimeError: something\nexit=1\n')
        with patch.object(updates, 'running', return_value=False):
            self.assertFalse(updates.status()['ok'])

    def test_rollback_needs_a_previous_version(self):
        with self.assertRaisesRegex(ValueError, 'no previous version'):
            updates.start_rollback()


if __name__ == '__main__':
    unittest.main()
