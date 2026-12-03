"""Supported Linux distributions, their packages and clear refusals (issue #2)."""
from pathlib import Path
import tempfile
import unittest
from dartglow import platforms


def release(ident, version=None, pretty=None):
    values = {'ID': ident}
    if version is not None:
        values['VERSION_ID'] = version
    if pretty:
        values['PRETTY_NAME'] = pretty
    return values


class DetectTests(unittest.TestCase):
    def test_supported_systems(self):
        cases = [
            (release('raspbian', '12'), 'aarch64', 'apt', 'libasound2'),
            (release('debian', '13'), 'x86_64', 'apt', 'libasound2t64'),
            (release('ubuntu', '24.04'), 'x86_64', 'apt', 'libasound2t64'),
            (release('fedora', '44'), 'aarch64', 'dnf', 'alsa-lib'),
            (release('arch'), 'x86_64', 'pacman', 'alsa-lib'),
        ]
        for values, machine, tool, alsa in cases:
            with self.subTest(values=values):
                system = platforms.detect(values, machine)
                self.assertEqual(system['tool'], tool)
                self.assertIn(alsa, system['packages'])

    def test_refusals_name_the_problem(self):
        cases = [
            (release('ubuntu', '22.04'), 'x86_64', 'Ubuntu 22.04 is not supported'),
            (release('alpine', '3.20', 'Alpine Linux v3.20'), 'x86_64', 'Alpine Linux v3.20 is not supported yet'),
            (release('debian', '11'), 'x86_64', 'Debian 11 is not supported'),
            (release('raspbian', '12'), 'armv7l', '64-bit Raspberry Pi OS'),
        ]
        for values, machine, text in cases:
            with self.subTest(values=values), self.assertRaises(RuntimeError) as caught:
                platforms.detect(values, machine)
            self.assertIn(text, str(caught.exception))
            if 'not supported' in text:
                self.assertIn('Raspberry Pi OS 12 and 13', str(caught.exception))

    def test_reads_quoted_os_release(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / 'os-release'
            path.write_text('# comment\nNAME="Ubuntu"\nID=ubuntu\nVERSION_ID="24.04"\n')
            self.assertEqual(platforms.os_release(path)['VERSION_ID'], '24.04')

    def test_install_commands(self):
        apt = platforms.detect(release('debian', '12'), 'aarch64')
        self.assertEqual(platforms.install_commands(apt)[0], ['sudo', 'apt-get', 'update'])
        self.assertEqual(platforms.install_commands(apt)[1][:4], ['sudo', 'apt-get', 'install', '-y'])
        arch = platforms.detect(release('arch'), 'x86_64')
        self.assertEqual(platforms.install_commands(arch, as_root=True),
                         [['pacman', '-Sy', '--needed', '--noconfirm', *arch['packages']]])

    def test_python_version(self):
        platforms.check_python((3, 11, 0))
        with self.assertRaises(RuntimeError):
            platforms.check_python((3, 10, 12))


if __name__ == '__main__':
    unittest.main()
