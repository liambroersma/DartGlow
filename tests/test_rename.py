"""Moving an installation to the DartGlow names: folders, units, menu command, rollback names."""
import contextlib
import copy
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from dartglow import linux
from dartglow.config import DEFAULT


class RenameTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.home = Path(self.tmp.name)
        self.units = self.home / 'units'; self.units.mkdir()
        self.stack = contextlib.ExitStack(); self.addCleanup(self.stack.close)
        self.stack.enter_context(patch.object(Path, 'home', return_value=self.home))
        self.stack.enter_context(patch.object(linux, 'UNITDIR', self.units))
        self.ctl = self.stack.enter_context(patch.object(linux, 'ctl', return_value=subprocess.CompletedProcess([], 3)))
        self.c = copy.deepcopy(DEFAULT)

    def test_update_writes_new_units_and_retires_old_ones(self):
        (self.units / 'awled-proxy.service').write_text(linux.LEGACY_MARKER + '[Service]\n')
        (self.units / 'awled-auth.timer').write_text(linux.LEGACY_MARKER + '[Timer]\n')
        (self.units / 'awled-caller.service').write_text('# someone else\n')  # not ours: left alone
        linux.write_units(self.c)
        names = sorted(p.name for p in self.units.iterdir())
        self.assertEqual(names, sorted([*linux.UNITS, linux.SIGNIN_UNIT, linux.WEB_UNIT, 'awled-caller.service']))
        self.assertEqual((self.units / 'awled-caller.service').read_text(), '# someone else\n')
        self.assertTrue((self.units / linux.LIGHTS_UNIT).read_text().startswith(linux.MARKER))
        calls = [c.args for c in self.ctl.call_args_list]
        self.assertIn(('disable', '--now', 'awled-proxy.service'), calls)

    def test_old_units_keep_running_as_new_names(self):
        def ctl(*args, **kw):
            on = args[-1] in ('awled-proxy.service', 'awled-caller.service')
            return subprocess.CompletedProcess([], 0 if on else 3)
        with patch.object(linux, 'ctl', side_effect=ctl):
            active, enabled = linux.light_state()
        self.assertEqual(active, [linux.CALLER_UNIT, linux.LIGHTS_UNIT])
        self.assertEqual(enabled, [linux.CALLER_UNIT, linux.LIGHTS_UNIT])

    def test_rollback_target_gets_old_names_and_marker(self):
        legacy = linux.units(self.c, legacy_names=True)
        self.assertEqual(sorted(legacy), sorted(['awled-caller.service', 'awled-proxy.service', 'awled-auth.service',
                                                 'awled-auth.timer', 'awled-web.service']))
        self.assertTrue(all(v.startswith(linux.LEGACY_MARKER) for v in legacy.values()))
        with_effects = linux.units(self.c, legacy_effects=True, legacy_names=True)
        self.assertIn('Wants=awled-caller.service awled-proxy.service', with_effects[linux.LEGACY_EFFECTS_UNIT])

    def test_menu_command_is_renamed(self):
        old = self.home / '.local/bin/autodarts-wled'; old.parent.mkdir(parents=True)
        old.write_text('#!/bin/sh\n' + linux.LEGACY_MARKER)
        linux.create_launcher()
        self.assertFalse(old.exists())
        self.assertIn(linux.MARKER, (self.home / '.local/bin/dartglow').read_text())
        linux.create_launcher(legacy=True)  # rollback to an older release
        self.assertTrue(old.exists()); self.assertFalse((self.home / '.local/bin/dartglow').exists())


class PackageRenameTests(unittest.TestCase):
    """Releases up to 0.9.0 run the Python package awled; later ones run dartglow."""
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.home = Path(self.tmp.name)
        self.c = copy.deepcopy(DEFAULT)

    def test_package_of_a_release(self):
        old, new = self.home / 'old', self.home / 'new'
        (old / 'awled').mkdir(parents=True); (old / 'awled' / 'linux.py').write_text('')
        (new / 'dartglow').mkdir(parents=True); (new / 'dartglow' / 'linux.py').write_text('')
        self.assertEqual((linux.package_of(old), linux.package_of(new)), ('awled', 'dartglow'))

    def test_units_and_menu_command_name_the_package(self):
        new = '\n'.join(linux.units(self.c, legacy_effects=True).values())
        self.assertNotIn('awled.', new)
        for module in ('runtime caller', 'proxy', 'auth', 'web', 'runtime effects'):
            self.assertIn('-m dartglow.' + module, new)
        old = '\n'.join(linux.units(self.c, package='awled').values())
        self.assertIn('-m awled.proxy', old); self.assertNotIn('dartglow.proxy', old)
        with patch.object(Path, 'home', return_value=self.home):
            linux.create_launcher(package='awled')
            self.assertIn('-m awled.cli', (self.home / '.local/bin/dartglow').read_text())
            linux.create_launcher()
            self.assertIn('-m dartglow.cli', (self.home / '.local/bin/dartglow').read_text())

    @unittest.skipUnless(sys.platform == 'linux', 'Reads the user database; run in CI')
    def test_shutdown_unit_works_with_both_packages_and_replaces_the_old_text(self):
        new, old = linux.poweroff_unit(), linux.poweroff_unit(old=True)
        self.assertIn("python3 -m dartglow.runtime off || /usr/bin/python3 -m awled.runtime off'", new)
        self.assertIn('ExecStop=/usr/bin/python3 -m awled.runtime off\n', old)
        self.assertEqual(new.replace(new.split('ExecStop=')[1].split('\n')[0], ''),
                         old.replace(old.split('ExecStop=')[1].split('\n')[0], ''))  # only ExecStop differs
        target = self.home / 'dartglow-poweroff.service'
        with patch.object(linux, 'POWEROFF_PATH', target), patch.object(linux, 'LEGACY_POWEROFF_PATH', self.home / 'none'), \
             patch.object(linux, 'run') as run:
            target.write_text(old)
            linux.enable_boot()  # the 0.9.0 text is ours: replaced
            self.assertIn(('sudo', 'systemctl', 'enable', '--now', target.name), [c.args for c in run.call_args_list])
            target.write_text(old + '# changed by someone\n')
            with self.assertRaises(RuntimeError):
                linux.enable_boot()


@unittest.skipUnless(sys.platform == 'linux', 'Uses symlinks; run in CI')
class FolderMoveTests(unittest.TestCase):
    def test_folders_move_and_old_names_link_to_them(self):
        with tempfile.TemporaryDirectory() as d:
            home = Path(d)
            old_root, old_cfg = home / 'share/autodarts-wled', home / 'config/autodarts-wled'
            new_root, new_cfg = home / 'share/dartglow', home / 'config/dartglow'
            (old_root / 'releases/abc').mkdir(parents=True); old_cfg.mkdir(parents=True)
            (old_cfg / 'config.json').write_text('{}')
            (old_root / 'current').symlink_to(old_root / 'releases/abc', target_is_directory=True)
            (old_root / 'previous').write_text(str(old_root / 'releases/abc'))
            with patch.object(linux, 'LEGACY_ROOT', old_root), patch.object(linux, 'LEGACY_CONFIG_DIR', old_cfg), \
                 patch.object(linux, 'ROOT', new_root), patch.object(linux, 'CONFIG', new_cfg / 'config.json'):
                linux.migrate_home()
                linux.migrate_home()  # a second run changes nothing
            self.assertTrue(old_root.is_symlink() and old_cfg.is_symlink())
            self.assertEqual((new_cfg / 'config.json').read_text(), '{}')
            self.assertEqual(os.readlink(new_root / 'current'), str(new_root / 'releases/abc'))
            self.assertEqual((new_root / 'previous').read_text(), str(new_root / 'releases/abc'))


if __name__ == '__main__':
    unittest.main()
