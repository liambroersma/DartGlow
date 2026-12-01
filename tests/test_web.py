"""Exercise the local HTTP boundary without real WLED, tokens or systemd."""
import contextlib
import copy
import http.client
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch
from awled import web
from awled.config import DEFAULT


class WebSecurityTests(unittest.TestCase):
    def setUp(self):
        self.stack=contextlib.ExitStack()
        self.addCleanup(self.stack.close)
        self.call=self.stack.enter_context(patch.object(web,'perform',return_value={'ok':True}))
        self.stack.enter_context(patch.object(web.linux,'locked',side_effect=contextlib.nullcontext))
        self.server,self.token=web.make_server(0,'test-capability')
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True)
        self.thread.start()
        self.addCleanup(self.close)

    def close(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()

    def request(self,path='/api/config',headers=None,method='POST',body='{}'):
        h={'Authorization':'Bearer '+self.token,'Content-Type':'application/json'}
        h.update(headers or {})
        conn=http.client.HTTPConnection('127.0.0.1',self.server.server_port,timeout=5)
        try:
            conn.request(method,path,body=body if method=='POST' else None,headers=h)
            response=conn.getresponse()
            return response.status,response.read(),dict(response.getheaders())
        finally:
            conn.close()

    def test_requires_session_token(self):
        self.assertEqual(self.request(headers={'Authorization':'Bearer wrong'})[0],401)
        self.call.assert_not_called()

    def test_rejects_foreign_origin_and_host(self):
        for headers in ({'Origin':'https://example.com'},{'Host':'attacker.example'}):
            with self.subTest(headers=headers):
                self.assertEqual(self.request(headers=headers)[0],403)
        self.call.assert_not_called()

    def test_authenticated_request(self):
        port=self.server.server_port
        status,_,headers=self.request(headers={'Origin':f'http://127.0.0.1:{port}'})
        self.assertEqual(status,200)
        self.call.assert_called_once_with('config',{})
        self.assertEqual(headers['Cache-Control'],'no-store')

    def test_static_page_has_no_credentials_and_blocks_framing(self):
        status,body,headers=self.request('/',method='GET')
        self.assertEqual(status,200)
        self.assertNotIn(self.token.encode(),body)
        self.assertIn("frame-ancestors 'none'",headers['Content-Security-Policy'])
        self.assertEqual(self.request('/../config.json',method='GET')[0],404)

    def test_rejects_invalid_or_large_body(self):
        self.assertEqual(self.request(body='not json')[0],400)
        self.assertEqual(self.request(body='x'*32769)[0],413)
        self.assertEqual(self.request(body='[]')[0],400)
        self.call.assert_not_called()

    def test_errors_do_not_expose_exception_details(self):
        self.call.side_effect=RuntimeError('secret token in exception')
        status,body,_=self.request()
        self.assertEqual(status,503)
        self.assertNotIn(b'secret token',body)

    def test_overlapping_operations_rejected(self):
        entered=threading.Event();release=threading.Event()
        def block(*args):
            entered.set();release.wait(5);return {}
        self.call.side_effect=block
        first=threading.Thread(target=self.request)
        first.start()
        try:
            self.assertTrue(entered.wait(2))
            self.assertEqual(self.request()[0],409)
        finally:
            release.set();first.join()


class WebSettingsTests(unittest.TestCase):
    def setUp(self):
        self.c=copy.deepcopy(DEFAULT)
        self.c.update(wled_ip='192.0.2.1',board_id='00000000-0000-0000-0000-000000000001',led_count=153)

    def test_save_preserves_previous_and_rejects_stale_revision(self):
        draft=copy.deepcopy(self.c);draft['brightness']=42
        with tempfile.TemporaryDirectory() as d:
            target=Path(d)/'config.json'
            with patch.object(web,'CONFIG',target),patch.object(web,'load',return_value=self.c):
                result=web.perform('save',{'config':draft,'revision':web.revision(self.c)})
                self.assertEqual(json.loads(target.read_text()),draft)
                self.assertEqual(json.loads(target.with_name('config.previous.json').read_text()),self.c)
                self.assertEqual(result['revision'],web.revision(draft))
                with self.assertRaises(web.Conflict):
                    web.perform('save',{'config':self.c,'revision':'stale'})
                self.assertEqual(json.loads(target.read_text()),draft)

    def test_preview_uses_draft_without_saving(self):
        with patch.object(web.cli,'preview') as preview,patch.object(web,'save') as save:
            web.perform('preview',{'config':self.c,'event':'GREEN'})
            preview.assert_called_once_with('GREEN',settings=self.c)
            save.assert_not_called()

    def test_led_detection_does_not_change_override(self):
        with patch.object(web,'led_count',return_value=200) as detect:
            self.assertEqual(web.perform('leds',{'config':self.c})['count'],200)
            self.assertEqual(detect.call_args.args[0]['led_count'],0)
            self.assertEqual(self.c['led_count'],153)

    def test_invalid_settings_never_save(self):
        self.c['brightness']=999
        with patch.object(web,'save') as save:
            with self.assertRaises(ValueError):
                web.perform('save',{'config':self.c})
            save.assert_not_called()


if __name__=='__main__':unittest.main()
