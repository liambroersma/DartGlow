"""The Windows supervisor's scheduling, with fake processes and a fake clock (runs on any system)."""
import copy
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch
from dartglow import linux, supervisor, windows
from dartglow.config import DEFAULT


class FakeChild:
    def __init__(self, name):
        self.name, self.code, self.stopped = name, None, False

    def poll(self):
        return self.code

    def stop(self):
        self.stopped = True
        self.code = 1


class Board:
    """The world around the supervisor: settings, Autodarts, the clock and the started parts."""

    def __init__(self, follow=True, autodarts=False, ready=True):
        self.c = copy.deepcopy(DEFAULT)
        self.c['follow_autodarts'] = follow
        self.autodarts, self.is_ready, self.now = autodarts, ready, 1000.0
        self.started = []
        self.off = Mock()
        self.cleanup = Mock()
        self.s = supervisor.Supervisor(self.spawn, autodarts=lambda: self.autodarts, lights_off=self.off,
                                       settings=lambda: self.c, ready=lambda c: self.is_ready, clock=lambda: self.now,
                                       cleanup=self.cleanup)

    def spawn(self, name):
        child = FakeChild(name)
        self.started.append(child)
        return child

    def names(self):
        return sorted(name for name in supervisor.MODULES if self.s.running(name))

    def ticks(self, count=1, seconds=supervisor.TICK):
        for _ in range(count):
            self.s.tick()
            self.now += seconds


class SupervisorTests(unittest.TestCase):
    def setUp(self):
        patcher = patch.object(supervisor, 'log'); patcher.start(); self.addCleanup(patcher.stop)  # no real log file

    def test_web_always_runs_and_lights_wait_for_autodarts(self):
        b = Board(follow=True, autodarts=False)
        b.ticks()
        self.assertEqual(b.names(), ['web'])
        self.assertTrue(b.s.control('status', {})['waiting'])
        b.autodarts = True
        b.ticks()
        self.assertEqual(b.names(), ['caller', 'lights', 'web'])
        self.assertFalse(b.s.control('status', {})['waiting'])

    def test_closing_autodarts_stops_the_lights_and_switches_them_off_once(self):
        b = Board(follow=True, autodarts=True)
        b.ticks()
        b.autodarts = False
        b.ticks(supervisor.AUTODARTS_MISSES - 1)
        self.assertIn('lights', b.names())  # a short gap (Autodarts restarting) changes nothing
        b.ticks(3)
        self.assertEqual(b.names(), ['web'])
        b.off.assert_called_once()

    def test_without_following_autodarts_the_lights_always_run(self):
        b = Board(follow=False, autodarts=False)
        b.ticks()
        self.assertEqual(b.names(), ['caller', 'lights', 'web'])

    def test_not_set_up_yet_only_the_web_app_runs(self):
        b = Board(follow=False, ready=False)
        b.ticks()
        self.assertEqual(b.names(), ['web'])
        self.assertFalse(b.s.control('status', {})['waiting'])

    def test_a_stopped_part_starts_again_after_its_delay(self):
        b = Board(follow=False)
        b.ticks()
        lights = next(c for c in b.started if c.name == 'lights')
        lights.code = 1  # it crashed
        b.ticks()
        self.assertNotIn('lights', b.names())
        b.ticks(int(supervisor.RESTART_DELAY['lights'] / supervisor.TICK) + 1)
        self.assertIn('lights', b.names())

    def test_pause_and_start(self):
        b = Board(follow=False)
        b.ticks()
        b.s.control('stop', {})
        self.assertEqual(b.names(), ['web'])
        b.ticks(5)
        self.assertEqual(b.names(), ['web'])  # paused stays paused
        b.off.assert_not_called()  # like Linux: pausing does not switch the lights off
        b.s.control('start', {})
        self.assertEqual(b.names(), ['caller', 'lights', 'web'])

    def test_start_restarts_running_parts_with_new_settings(self):
        b = Board(follow=False)
        b.ticks()
        first = [c for c in b.started if c.name in ('caller', 'lights')]
        b.s.control('start', {})
        self.assertTrue(all(c.stopped for c in first))
        self.assertEqual(b.names(), ['caller', 'lights', 'web'])

    def test_preview_holds_the_lights_and_gives_them_back(self):
        b = Board(follow=False)
        b.ticks()
        self.assertEqual(b.s.control('hold', {})['parts'], ['caller', 'lights'])
        b.ticks(3)
        self.assertEqual(b.names(), ['web'])
        b.s.control('release', {})
        self.assertEqual(b.names(), ['caller', 'lights', 'web'])

    def test_a_forgotten_hold_ends_by_itself(self):
        b = Board(follow=False)
        b.ticks()
        b.s.control('hold', {})
        b.ticks(int(supervisor.HOLD_SECONDS / supervisor.TICK) + 2)
        self.assertEqual(b.names(), ['caller', 'lights', 'web'])

    def test_restart_caller_only_when_it_runs(self):
        b = Board(follow=True, autodarts=False)
        b.ticks()
        b.s.control('restart', {'part': 'caller'})
        self.assertNotIn('caller', b.names())  # try-restart: a waiting Caller stays off
        b.autodarts = True
        b.ticks()
        old = next(c for c in b.started if c.name == 'caller')
        b.s.control('restart', {'part': 'caller'})
        self.assertTrue(old.stopped)
        self.assertIn('caller', b.names())
        with self.assertRaises(ValueError):
            b.s.control('restart', {'part': 'web'})

    def test_sign_in_check_runs_on_its_timer_while_the_caller_runs(self):
        b = Board(follow=False)
        b.c['auth_interval'] = 300
        b.ticks()
        b.ticks(int(supervisor.SIGNIN_FIRST / supervisor.TICK) + 1)
        checks = [c for c in b.started if c.name == 'signin']
        self.assertEqual(len(checks), 1)
        checks[0].code = 0
        b.ticks(int(300 / supervisor.TICK) + 1)
        self.assertEqual(len([c for c in b.started if c.name == 'signin']), 2)

    def test_a_hanging_sign_in_check_is_stopped(self):
        b = Board(follow=False)
        b.ticks()
        b.ticks(int(supervisor.SIGNIN_FIRST / supervisor.TICK) + 1)
        check = next(c for c in b.started if c.name == 'signin')
        b.ticks(int(supervisor.SIGNIN_TIMEOUT / supervisor.TICK) + 1)
        self.assertTrue(check.stopped)

    def test_shutdown_stops_everything_and_switches_the_lights_off(self):
        b = Board(follow=False)
        b.ticks()
        b.s.shutdown()
        self.assertEqual(b.names(), [])
        b.off.assert_called_once()
        b.ticks()
        self.assertEqual(b.names(), [])  # nothing starts again while shutting down

    def test_installer_quit_leaves_the_lights_as_they_are(self):
        b = Board(follow=False)
        b.s.on_quit = Mock()
        b.ticks()
        b.s.control('quit_quietly', {})
        self.assertEqual(b.names(), [])
        b.off.assert_not_called()
        b.s.on_quit.assert_called_once()

    def test_left_over_caller_programs_are_stopped_before_a_new_start_and_after_a_stop(self):
        b = Board(follow=False)
        b.ticks()
        self.assertIn(('caller',), [c.args for c in b.cleanup.call_args_list])
        b.cleanup.reset_mock()
        b.s.control('stop', {})
        self.assertIn(('caller',), [c.args for c in b.cleanup.call_args_list])

    def test_unknown_action(self):
        with self.assertRaises(ValueError):
            Board().s.control('format_disk', {})


class IconTests(unittest.TestCase):
    def test_icon_is_a_valid_ico(self):
        with tempfile.TemporaryDirectory() as d:
            data = supervisor.icon_file(Path(d) / 'i.ico').read_bytes()
        count = int.from_bytes(data[4:6], 'little')
        self.assertEqual((data[:4], count), (b'\0\0\1\0', len(supervisor.ICON_SIZES)))
        end = 0
        for i, size in enumerate(supervisor.ICON_SIZES):
            entry = data[6 + 16 * i:6 + 16 * (i + 1)]
            length, offset = int.from_bytes(entry[8:12], 'little'), int.from_bytes(entry[12:16], 'little')
            self.assertEqual(entry[0], size % 256)
            if size >= 256:  # PNG, as Windows expects for the largest size
                self.assertEqual(data[offset:offset + 8], b'\x89PNG\r\n\x1a\n')
                self.assertEqual(int.from_bytes(data[offset + 16:offset + 20], 'big'), size)
            else:
                self.assertEqual(int.from_bytes(data[offset + 4:offset + 8], 'little'), size)  # bitmap width
            end = max(end, offset + length)
        self.assertEqual(end, len(data))

    def test_icon_colors(self):
        with tempfile.TemporaryDirectory() as d:
            red = supervisor.icon_file(Path(d) / 'r.ico', supervisor.RED, sizes=(32,)).read_bytes()
        pixels = red[22 + 40:]
        ring = next(pixels[i:i + 4] for i in range(0, 32 * 32 * 4, 4) if pixels[i + 3] == 255)
        self.assertEqual(tuple(ring[:3]), supervisor.RED[::-1])  # stored as blue, green, red

    def test_tray_link_signs_in_or_fills_in_the_pairing_code(self):
        with tempfile.TemporaryDirectory() as d, patch.object(supervisor, 'ROOT', Path(d)):
            from dartglow import access
            with patch.object(access, 'STORE', Path(d) / 'a.json'), patch.object(access, 'LOCAL', Path(d) / 'l.json'):
                self.assertRegex(supervisor.app_url(), r'^http://localhost:8089/#pair=[A-Z0-9]{4}-[A-Z0-9]{4}$')
                access.pair(access.pairing_code(), 'password1')
                self.assertRegex(supervisor.app_url(), r'^http://localhost:8089/#signin=[\w-]{40,}$')

    def test_tray_resets_a_forgotten_password_only_after_asking(self):
        # As reset-password on Linux: the password and every session go, a new pairing code opens.
        tray = supervisor.Tray.__new__(supervisor.Tray)
        tray.text = supervisor.TEXT['en']
        tray.refresh = lambda: None
        with tempfile.TemporaryDirectory() as d, patch.object(supervisor, 'ROOT', Path(d)):
            from dartglow import access
            with patch.object(access, 'STORE', Path(d) / 'a.json'), patch.object(access, 'LOCAL', Path(d) / 'l.json'), \
                    patch.object(supervisor, 'open_app') as open_app:
                access.pair(access.pairing_code(), 'password1')
                tray.ask = lambda text: False
                tray.choose(4, {}, True)
                self.assertTrue(access.claimed())
                tray.ask = lambda text: True
                tray.choose(4, {}, True)
                self.assertFalse(access.claimed())
                self.assertRegex(access.pairing_code(), r'^[A-Z0-9]{4}-[A-Z0-9]{4}$')
                open_app.assert_called_once()
                self.assertRegex(supervisor.app_url(), r'#pair=')


class WindowsInstallerTests(unittest.TestCase):
    def test_launcher_is_marked_and_runs_the_current_release(self):
        text = windows.launcher_text()
        self.assertTrue(text.startswith(linux.MARKER))
        self.assertIn("'.local/share/dartglow'", text)
        self.assertIn("'current.txt'", text)
        self.assertIn('from dartglow.supervisor import main', text)
        compile(text, 'DartGlow.pyw', 'exec')

    def test_windows_program_check(self):
        pe = bytearray(512)
        pe[:2] = b'MZ'; pe[60:64] = (128).to_bytes(4, 'little'); pe[128:132] = b'PE\0\0'
        pe[132:134] = (0x8664).to_bytes(2, 'little')
        with tempfile.TemporaryDirectory() as d:
            target = Path(d) / 'darts-caller.exe'

            class Response:
                def __init__(self, data): self.data = [bytes(data), b'']
                def read(self, n): return self.data.pop(0)
                def __enter__(self): return self
                def __exit__(self, *a): pass

            import hashlib
            for data, ok in ((pe, True), (b'\x7fELF\x02\x01' + bytes(506), False)):
                asset = {'url': 'https://github.com/r/x/releases/download/t/darts-caller.exe',
                         'sha256': hashlib.sha256(bytes(data)).hexdigest()}
                with patch('urllib.request.OpenerDirector.open', return_value=Response(data)):
                    if ok:
                        linux.download(asset, target, 'windows-amd64', 'r/x', 't')
                    else:
                        with self.assertRaises(ValueError):
                            linux.download(asset, target, 'windows-amd64', 'r/x', 't')

    def test_current_release_is_named_in_a_file_on_windows(self):
        from dartglow import system
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            release = root / 'releases' / 'abc123'
            release.mkdir(parents=True)
            with patch.object(windows, 'ROOT', root), patch.object(system, 'ROOT', root), \
                    patch.object(system, 'WINDOWS', True):
                windows.switch(release)
                self.assertEqual(system.current_release(), release)
                with self.assertRaises(RuntimeError):
                    windows.switch(root / 'elsewhere')
                (root / 'current.txt').write_text('../../x')
                with self.assertRaises(RuntimeError):
                    system.current_release()
            with patch.object(system, 'ROOT', root), patch.object(system, 'WINDOWS', False):
                self.assertEqual(system.current_release(), root / 'current')  # Linux keeps its symlink

    def test_only_the_running_and_previous_release_are_kept(self):
        from dartglow import system
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            for name in ('old1', 'old2', 'prev', 'now', 'stage-x'):
                (root / 'releases' / name).mkdir(parents=True)
            (root / 'previous').write_text(str(root / 'releases' / 'prev'))
            with patch.object(windows, 'ROOT', root), patch.object(system, 'ROOT', root), \
                    patch.object(system, 'WINDOWS', True):
                windows.switch(root / 'releases' / 'now')
                windows.prune()
            self.assertEqual(sorted(p.name for p in (root / 'releases').iterdir()), ['now', 'prev'])

    def test_installer_build_is_pinned(self):
        import json, re
        packaging = Path(__file__).parents[1] / 'packaging' / 'windows'
        python = json.loads((packaging / 'python.lock.json').read_text())['python']
        self.assertTrue(python['url'].startswith('https://www.python.org/ftp/python/' + python['version'] + '/'))
        self.assertRegex(python['sha256'], '^[0-9a-f]{64}$')
        lines = [l for l in (packaging / 'requirements.txt').read_text().splitlines() if l and not l.startswith('#')]
        self.assertTrue({'aiohttp', 'requests', 'certifi'} <= {l.split('==')[0] for l in lines})
        for line in lines:
            self.assertRegex(line, r'^[a-z0-9-]+==[\w.]+ --hash=sha256:[0-9a-f]{64}$')
        webview2 = json.loads((packaging / 'python.lock.json').read_text())['webview2']
        self.assertEqual(webview2['url'], 'https://api.nuget.org/v3-flatcontainer/microsoft.web.webview2/'
                         f"{webview2['version']}/microsoft.web.webview2.{webview2['version']}.nupkg")
        self.assertRegex(webview2['sha256'], '^[0-9a-f]{64}$')

    def test_the_window_opens_only_this_computers_pages(self):
        # DartGlow.exe shows DartGlow's own pages; everything else goes to the standard browser.
        shell = (Path(__file__).parents[1] / 'packaging' / 'windows' / 'shell' / 'DartGlow.cs').read_text()
        self.assertIn('public const string AppStart = "http://localhost:8089/";', shell)
        self.assertIn('uri.IsLoopback', shell)
        self.assertNotIn('AreDevToolsEnabled = true', shell)

    def test_tray_opens_the_installed_window(self):
        with tempfile.TemporaryDirectory() as d:
            app = Path(d)
            (app / 'python').mkdir()
            python = app / 'python' / 'pythonw.exe'
            python.write_text('')
            with patch.object(supervisor.sys, 'executable', str(python)):
                self.assertIsNone(supervisor.app_window())  # from source: no DartGlow.exe
                (app / 'DartGlow.exe').write_text('')
                self.assertEqual(supervisor.app_window(), (app / 'DartGlow.exe').resolve())
                with patch.object(supervisor, 'app_url', return_value='http://localhost:8089/#signin=x'), \
                        patch.object(supervisor.subprocess, 'Popen') as popen:
                    supervisor.open_app()
            self.assertEqual(popen.call_args[0][0], [str((app / 'DartGlow.exe').resolve()),
                                                     'http://localhost:8089/#signin=x'])

    def test_parts_start_from_the_release_folder_without_pythonpath(self):
        # An embedded Python ignores PYTHONPATH; BOOT puts the release folder first itself.
        import subprocess, sys
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / 'probe').mkdir()
            (Path(d) / 'probe' / '__main__.py').write_text('import sys; print(sys.argv)')
            out = subprocess.run([sys.executable, '-c', supervisor.BOOT, d, 'probe', 'caller'],
                                 capture_output=True, text=True, check=True).stdout
        self.assertIn("'caller'", out)

    def test_lock_file_pins_the_windows_caller(self):
        import json
        lock = json.loads((Path(__file__).parents[1] / 'upstream.lock.json').read_text())
        asset = lock['components']['darts-caller']['assets']['windows-amd64']
        self.assertTrue(asset['url'].endswith('/darts-caller.exe'))
        self.assertRegex(asset['sha256'], '^[0-9a-f]{64}$')


if __name__ == '__main__':
    unittest.main()
