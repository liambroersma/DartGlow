"""Caller voices (issue #10): list, remove, one-time downloads and safe zip uploads."""
import contextlib
import copy
import io
import json
from pathlib import Path
import stat
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import zipfile
from dartglow import config, runtime, voices, web
from dartglow.config import DEFAULT
import http.client
import threading
from dartglow import access


def make_zip(path, files, links=()):
    with zipfile.ZipFile(path, 'w') as z:
        for name, data in files.items():
            z.writestr(name, data)
        for name in links:
            info = zipfile.ZipInfo(name)
            info.external_attr = (stat.S_IFLNK | 0o777) << 16
            z.writestr(info, 'gameon.mp3')
    return path


class VoiceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name) / 'data'
        patcher = patch.object(config, 'ROOT', self.root); patcher.start(); self.addCleanup(patcher.stop)
        self.zip = Path(self.tmp.name) / 'upload.zip'

    def voice(self, name, files=('gameon.mp3', '180.mp3')):
        folder = self.root / 'media' / name
        folder.mkdir(parents=True)
        for f in files:
            (folder / f).write_bytes(b'x' * 1000)

    def test_list_and_remove(self):
        self.voice('en-US-Joey-Male-v3'); self.voice('nl-NL-Sam-Male')
        (self.root / 'media' / 'banned.txt').write_text('')  # Darts-Caller's own lists are not voices
        names = [v['name'] for v in voices.list_voices()]
        self.assertEqual(names, ['en-US-Joey-Male-v3', 'nl-NL-Sam-Male'])
        self.assertEqual(voices.list_voices()[0]['sounds'], 2)
        voices.remove_voice('nl-NL-Sam-Male')
        self.assertEqual([v['name'] for v in voices.list_voices()], ['en-US-Joey-Male-v3'])
        for bad in ('nl-NL-Sam-Male', '..', '../data', 'banned.txt', None):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                voices.remove_voice(bad)
        self.assertTrue((self.root / 'media' / 'banned.txt').exists())

    def test_download_request_is_used_once(self):
        voices.request_download(3, 6)
        self.assertEqual(voices.take_download_request(), {'count': 3, 'language': 6})
        self.assertIsNone(voices.take_download_request())
        for count, language in ((0, 1), (6, 1), (2, 7), ('3', 1)):
            with self.subTest(count=count, language=language), self.assertRaises(ValueError):
                voices.request_download(count, language)

    def test_caller_arguments(self):
        c = copy.deepcopy(DEFAULT)
        with patch.object(runtime, 'has_media', return_value=True):
            args = runtime.arguments('caller', c)
            self.assertEqual((args[args.index('-DL') + 1], args[args.index('-RL') + 1]), ('0', '0'))
            args = runtime.arguments('caller', c, {'count': 3, 'language': 6})
            self.assertEqual((args[args.index('-DL') + 1], args[args.index('-DLLA') + 1]), ('3', '6'))
            self.assertEqual(args[args.index('-LPB') + 1], '0')  # speakers off unless chosen
            c['caller_speakers'] = True
            args = runtime.arguments('caller', c)
            self.assertEqual(args[args.index('-LPB') + 1], '1')

    def test_fixed_voice_or_a_different_one_each_game(self):
        c = copy.deepcopy(DEFAULT)
        self.voice('en-GB-Own-Male')
        with patch.object(runtime, 'ROOT', self.root), patch.object(runtime, 'has_media', return_value=True):
            args = runtime.arguments('caller', c)
            self.assertNotIn('-C', args); self.assertEqual(args[args.index('-R') + 1], '1')
            c['caller_voice'] = 'en-GB-Own-Male'
            args = runtime.arguments('caller', c)
            self.assertEqual(args[args.index('-C') + 1], 'en-GB-Own-Male')
            self.assertEqual(args[args.index('-R') + 1], '0')  # the chosen voice stays for every game
            c['caller_voice'] = 'removed-voice'  # removed after it was chosen: back to random
            args = runtime.arguments('caller', c)
            self.assertNotIn('-C', args); self.assertEqual(args[args.index('-R') + 1], '1')
        for bad in ('../x', '-C', 'a b', 5, None):
            c['caller_voice'] = bad
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                config.validate(c)

    def test_what_the_caller_says_becomes_its_start_options(self):
        c = copy.deepcopy(DEFAULT)
        value = lambda args, flag: args[args.index(flag) + 1]
        with patch.object(runtime, 'has_media', return_value=True):
            args = runtime.arguments('caller', c)
            # The standard: no names, bots called, a checkout once, every player, no extras.
            self.assertEqual({f: value(args, f) for f in ('-E', '-ETS', '-CCP', '-PCC', '-PCCYO', '-CBA', '-CRL',
                                                         '-CBS', '-V', '-AAC', '-R', '-RL', '-RG')},
                             {'-E': '0', '-ETS': '1', '-CCP': '0', '-PCC': '1', '-PCCYO': '0', '-CBA': '1',
                              '-CRL': '0', '-CBS': '0', '-V': '1.00', '-AAC': '0', '-R': '1', '-RL': '0', '-RG': '0'})
            self.assertNotIn('-A', args)  # no crowd sounds
            c['caller_calls'].update(every_dart='field', turn_total=False, names='turns', checkout=3,
                                     checkout_me_only=True, bots=False, stage=True, blind=True, volume=45,
                                     ambient=30, ambient_after=True, random_per='leg', random_language='nl',
                                     random_gender='female')
            config.validate(c)
            args = runtime.arguments('caller', c)
            self.assertEqual({f: value(args, f) for f in ('-E', '-ETS', '-CCP', '-PCC', '-PCCYO', '-CBA', '-CRL',
                                                         '-CBS', '-V', '-A', '-AAC', '-R', '-RL', '-RG')},
                             {'-E': '2', '-ETS': '0', '-CCP': '2', '-PCC': '3', '-PCCYO': '1', '-CBA': '0',
                              '-CRL': '1', '-CBS': '1', '-V': '0.45', '-A': '0.30', '-AAC': '1', '-R': '2',
                              '-RL': '6', '-RG': '1'})

    def test_caller_settings_are_validated_and_filled_in(self):
        c = copy.deepcopy(DEFAULT)
        for key, bad in (('every_dart', 'loud'), ('checkout', 4), ('checkout', True), ('volume', 101),
                         ('bots', 1), ('random_language', 'it'), ('names', None)):
            broken = copy.deepcopy(c)
            broken['caller_calls'][key] = bad
            with self.subTest(key=key, bad=bad), self.assertRaises(ValueError):
                config.validate(broken)
        broken = copy.deepcopy(c)
        broken['caller_calls']['shout'] = True
        with self.assertRaises(ValueError):
            config.validate(broken)
        older = copy.deepcopy(c)
        del older['caller_calls']
        self.assertEqual(config.migrate(older)['caller_calls'], DEFAULT['caller_calls'])

    def test_speakers_setting_is_validated_and_filled_in(self):
        c = copy.deepcopy(DEFAULT)
        c['caller_speakers'] = 'yes'
        with self.assertRaises(ValueError):
            config.validate(c)
        old = copy.deepcopy(DEFAULT); del old['caller_speakers']
        path = Path(self.tmp.name) / 'config.json'; path.write_text(json.dumps(old))
        self.assertIs(config.load(path)['caller_speakers'], False)

    def test_zip_with_one_folder(self):
        make_zip(self.zip, {'nl-NL-Sam-Male/gameon.mp3': b'1', 'nl-NL-Sam-Male/180.wav': b'2',
                            'nl-NL-Sam-Male/readme.txt': b'x', 'nl-NL-Sam-Male/.DS_Store': b'x',
                            '__MACOSX/nl-NL-Sam-Male/._gameon.mp3': b'x', 'nl-NL-Sam-Male/sub/': b''})
        self.assertEqual(voices.install_zip(self.zip, 'whatever.zip'), {'name': 'nl-NL-Sam-Male', 'sounds': 2})
        folder = self.root / 'media' / 'nl-NL-Sam-Male'
        self.assertEqual(sorted(p.name for p in folder.iterdir()), ['180.wav', 'gameon.mp3'])
        self.assertEqual([p.name for p in self.root.iterdir() if p.name.startswith('.')], [])  # no leftovers

    def test_zip_with_sounds_at_the_top_takes_the_file_name(self):
        make_zip(self.zip, {'gameon.mp3': b'1'})
        self.assertEqual(voices.install_zip(self.zip, 'My Voice.zip')['name'], 'My-Voice')

    def test_existing_voice_is_never_overwritten(self):
        self.voice('nl-NL-Sam-Male')
        make_zip(self.zip, {'nl-NL-Sam-Male/gameon.mp3': b'new'})
        with self.assertRaises(ValueError):
            voices.install_zip(self.zip, 'x.zip')
        self.assertEqual((self.root / 'media/nl-NL-Sam-Male/gameon.mp3').read_bytes(), b'x' * 1000)

    def test_refused_zips(self):
        cases = {
            'traversal': {'../evil.mp3': b'1'},
            'absolute': {'/etc/evil.mp3': b'1'},
            'deep traversal': {'pack/../../evil.mp3': b'1'},
            'no sounds': {'pack/readme.txt': b'1'},
            'two packs': {'a/gameon.mp3': b'1', 'b/gameon.mp3': b'1'},
            'mixed': {'gameon.mp3': b'1', 'a/180.mp3': b'1'},
            'bad name': {'pack;rm -rf/gameon.mp3': b'1'},
        }
        for label, files in cases.items():
            with self.subTest(label), self.assertRaises(ValueError):
                voices.install_zip(make_zip(self.zip, files), 'x.zip')
        with self.assertRaises(ValueError):
            voices.install_zip(make_zip(self.zip, {'pack/gameon.mp3': b'1'}, links=['pack/link.mp3']), 'x.zip')
        self.zip.write_bytes(b'not a zip')
        with self.assertRaises(ValueError):
            voices.install_zip(self.zip, 'x.zip')
        self.assertFalse((self.root / 'media').exists() and any((self.root / 'media').iterdir()))

    def test_size_limit_while_unpacking(self):
        make_zip(self.zip, {'pack/gameon.mp3': b'0' * 5000})
        with patch.object(voices, 'MAX_UNPACKED', 1000), self.assertRaises(ValueError):
            voices.install_zip(self.zip, 'x.zip')
        self.assertFalse((self.root / 'media' / 'pack').exists())


class UploadTests(unittest.TestCase):
    """The zip upload goes through sign-in, origin checks and size limits like every action."""
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        base = Path(self.tmp.name)
        self.store = base / 'web-access.json'
        self.root = base / 'root'; self.root.mkdir()
        self.stack = contextlib.ExitStack(); self.addCleanup(self.stack.close)
        self.stack.enter_context(patch.object(web, 'perform', side_effect=self.perform))
        self.stack.enter_context(patch.object(web.system, 'locked', side_effect=contextlib.nullcontext))
        self.stack.enter_context(patch.object(web.system, 'ROOT', self.root))
        self.server = web.make_server(0, '127.0.0.1', self.store)
        thread = threading.Thread(target=self.server.serve_forever, daemon=True); thread.start()
        self.addCleanup(lambda: (self.server.shutdown(), self.server.server_close(), thread.join()))
        self.cookie = ''
        self.seen = []

    def perform(self, action, body):
        self.seen.append((action, Path(body['path']).read_bytes()))
        return {'message': 'Voice pack added.'}

    def request(self, path, headers, body):
        h = dict(headers)
        if self.cookie:
            h['Cookie'] = self.cookie
        conn = http.client.HTTPConnection('127.0.0.1', self.server.server_port, timeout=5)
        try:
            conn.request('POST', path, body=body, headers=h)
            response = conn.getresponse()
            return response.status, response.read()
        finally:
            conn.close()

    def pair(self):
        code = access.pairing_code(self.store)
        conn = http.client.HTTPConnection('127.0.0.1', self.server.server_port, timeout=5)
        conn.request('POST', '/api/pair', body=json.dumps({'code': code, 'password': 'password1'}),
                     headers={'Content-Type': 'application/json'})
        response = conn.getresponse(); response.read()
        self.cookie = response.getheader('Set-Cookie').split(';')[0]
        conn.close()

    def upload(self, data=b'PK zip', **headers):
        h = {'Content-Type': 'application/zip', 'X-Filename': 'My%20Voice.zip'}
        h.update(headers)
        return self.request('/api/voice_upload', h, data)

    def test_upload_needs_sign_in_and_cleans_up(self):
        self.assertEqual(self.upload()[0], 401)
        self.assertEqual(self.seen, [])
        self.pair()
        status, body = self.upload()
        self.assertEqual(status, 200, body)
        self.assertEqual(self.seen, [('voice_upload', b'PK zip')])
        self.assertEqual(list(self.root.iterdir()), [])  # the temporary zip is gone

    def test_upload_refusals(self):
        self.pair()
        self.assertEqual(self.upload(**{'Content-Type': 'application/json'})[0], 415)
        self.assertEqual(self.upload(Origin='http://evil.example')[0], 403)
        with patch.object(web.voices, 'MAX_UPLOAD', 3):
            self.assertEqual(self.upload()[0], 413)
        self.assertEqual(self.seen, [])


if __name__ == '__main__':
    unittest.main()
