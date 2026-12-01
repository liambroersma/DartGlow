import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from awled import media,linux

class MediaTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.base=Path(self.tmp.name);self.root=self.base/'data';self.root.mkdir()
        self.source=self.base/'original';self.source.mkdir()
        self.patch=patch.object(media,'ROOT',self.root);self.patch.start();self.addCleanup(self.patch.stop)
    def test_empty_media_blocked(self):
        with self.assertRaises(RuntimeError):media.require_media()
    def test_import_preserves_original(self):
        (self.source/'voice').mkdir();(self.source/'voice/gameon.mp3').write_bytes(b'test fixture')
        (self.root/'media').mkdir()
        media.import_media(self.source);media.require_media()
        self.assertEqual((self.root/'media/voice/gameon.mp3').read_bytes(),b'test fixture')
        self.assertEqual((self.source/'voice/gameon.mp3').read_bytes(),b'test fixture')
    def test_existing_media_not_overwritten(self):
        (self.source/'sample').write_text('new')
        (self.root/'media').mkdir();(self.root/'media/sample').write_text('old')
        with self.assertRaises(ValueError):media.import_media(self.source)
        self.assertEqual((self.root/'media/sample').read_text(),'old')
    def test_empty_source_rejected(self):
        with self.assertRaises(ValueError):media.import_media(self.source)
    def test_overlap_rejected(self):
        with self.assertRaises(ValueError):media.import_media(self.root)

class ManifestTests(unittest.TestCase):
    def download_json(self,data):
        asset={'url':'https://github.com/Peschi90/darts-wled/releases/download/test/manifest.sig.json-darts-wled-arm64',
               'sha256':hashlib.sha256(data).hexdigest()}
        with tempfile.TemporaryDirectory() as d,patch('urllib.request.build_opener') as opener:
            opener.return_value.open.return_value=io.BytesIO(data)
            p=Path(d)/'manifest.sig.json'
            linux.download(asset,p,None,'Peschi90/darts-wled','test')
            self.assertEqual(p.read_bytes(),data)
    def test_signed_json_preserved_exactly(self):
        self.download_json(b'{"payload": "fixture", "signature": "test-only"}\n')
    def test_invalid_json_rejected(self):
        with self.assertRaises(ValueError):self.download_json(b'[]')
    def test_each_arch_has_own_pinned_manifest(self):
        lock=json.loads((Path(__file__).parents[1]/'upstream.lock.json').read_text())
        manifests=lock['components']['darts-wled']['manifests']
        self.assertEqual(set(manifests),{'arm64','amd64'})
        self.assertTrue(manifests['arm64']['url'].endswith('-arm64'))
        self.assertNotEqual(manifests['arm64']['sha256'],manifests['amd64']['sha256'])
        for item in manifests.values():self.assertRegex(item['sha256'],r'^[a-f0-9]{64}$')

if __name__=='__main__':unittest.main()
