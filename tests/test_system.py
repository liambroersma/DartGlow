"""The platform layer, and that the shared code goes through it."""
from pathlib import Path
import re
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch
from dartglow import linux, system

SHARED = ('web.py', 'cli.py', 'auth.py', 'runtime.py', 'updates.py', 'proxy.py', 'engine.py', 'voices.py',
          'media.py', 'audio.py', 'extras.py', 'discover.py', 'access.py', 'config.py', 'pulse.py')


class SharedCodeTests(unittest.TestCase):
    def test_shared_code_does_not_call_the_platform_itself(self):
        # A change to DartGlow is made once for every platform: only system.py (and the installers
        # it picks) may know about systemd, /proc or the Linux installer.
        package = Path(__file__).parents[1] / 'dartglow'
        for name in SHARED:
            text = (package / name).read_text(encoding='utf-8')
            for pattern in (r'systemctl', r'systemd-run', r'timedatectl', r'/proc/sys', r'XDG_RUNTIME_DIR',
                            r'\bfrom \. import linux\b', r'\bimport linux\b', r'\blinux\.', r'os\.execve'):
                self.assertIsNone(re.search(pattern, text), f'{name} uses {pattern}')


class LockTests(unittest.TestCase):
    def test_second_change_is_refused_while_the_first_runs(self):
        with tempfile.TemporaryDirectory() as d, patch.object(system, 'ROOT', Path(d)):
            with system.locked():
                with self.assertRaises(BlockingIOError):
                    with system.locked():
                        pass
            with system.locked():  # free again afterwards
                pass


class LinuxPartsTests(unittest.TestCase):
    def setUp(self):
        patcher = patch.object(system, 'WINDOWS', False); patcher.start(); self.addCleanup(patcher.stop)

    def test_parts_are_the_light_units(self):
        with patch.object(linux, 'ctl', return_value=subprocess.CompletedProcess([], 0)):
            self.assertEqual(system.parts_running(), {u: True for u in linux.UNITS})
            self.assertTrue(system.caller_running())

    def test_restart_caller_without_waiting_only_asks(self):
        with patch.object(linux, 'ctl') as ctl:
            system.restart_caller(wait=False)
            ctl.assert_called_once_with('--no-block', 'try-restart', linux.CALLER_UNIT)
            system.restart_caller()
            ctl.assert_called_with('restart', linux.CALLER_UNIT)

    def test_stop_includes_the_sign_in_check(self):
        with patch.object(linux, 'ctl') as ctl:
            system.stop_lights()
        ctl.assert_called_once_with('stop', *linux.UNITS, linux.SIGNIN_UNIT, check=False)

    def test_installer_command(self):
        self.assertEqual(system.installer_command('install', '--download-official'),
                         '/usr/bin/python3 -m dartglow.linux install --download-official')


class WindowsTests(unittest.TestCase):
    def setUp(self):
        patcher = patch.object(system, 'WINDOWS', True); patcher.start(); self.addCleanup(patcher.stop)

    def test_without_the_supervisor_nothing_runs(self):
        with patch.object(system, 'supervisor', return_value=None), patch.object(linux, 'ctl') as ctl:
            self.assertEqual(system.parts_running(), {})
            self.assertFalse(system.caller_running())
            self.assertFalse(system.waiting())
            self.assertEqual(system.part_states(), {'DartGlow': 'not running'})
            with system.lights_paused():
                pass
        ctl.assert_not_called()

    def test_actions_go_to_the_supervisor(self):
        asked = []
        def answer(action, **body):
            asked.append((action, body))
            return {'parts': {'caller': True, 'lights': False}, 'paused': False, 'waiting': True, 'ready': True}                 if action == 'status' else {'ok': True}
        with patch.object(system, 'supervisor', side_effect=answer), patch('dartglow.config.load'):
            self.assertTrue(system.caller_running()); self.assertTrue(system.waiting())
            system.restart_caller(wait=False); system.start_lights(); system.stop_lights()
            with system.lights_paused():
                pass
        self.assertEqual([a for a, _ in asked if a != 'status'], ['restart', 'start', 'stop', 'hold', 'release'])
        self.assertIn(('restart', {'part': 'caller'}), asked)

    def test_supervisor_is_started_when_it_does_not_answer(self):
        replies = iter([None, {'ok': True}])
        installer = Mock()
        with patch.object(system, 'supervisor', side_effect=lambda *a, **k: next(replies)),              patch.object(system, 'installer', return_value=installer):
            system.stop_lights()
        installer.start_supervisor.assert_called_once()

    def test_updates_from_the_web_app_wait_for_a_later_version(self):
        self.assertFalse(system.jobs_available())
        with self.assertRaises(RuntimeError):
            system.start_job('x', '.', Path('log'))

    def test_program_names(self):
        self.assertEqual(system.executable('darts-caller'), 'darts-caller.exe')


@unittest.skipUnless(system.WINDOWS or Path('/proc/sys/kernel/random/boot_id').exists(), 'No boot id here')
class BootIdTests(unittest.TestCase):
    def test_stays_the_same_while_running(self):
        self.assertEqual(system.boot_id(), system.boot_id())
        self.assertTrue(system.boot_id())


if __name__ == '__main__':
    unittest.main()
