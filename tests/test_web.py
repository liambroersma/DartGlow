"""Exercise the web HTTP boundary and access control without real WLED or systemd."""
import contextlib
import copy
import http.client
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch
from dartglow import access, web
from dartglow.config import DEFAULT


class AccessStoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.store=Path(self.tmp.name)/'web-access.json'

    def test_pairing_then_login_and_logout(self):
        code=access.pairing_code(self.store)
        self.assertRegex(code,r'^[A-Z2-9]{4}-[A-Z2-9]{4}$')
        self.assertEqual(access.pairing_code(self.store),code)  # stable until used
        with self.assertRaises(PermissionError):access.pair('WRONG-CODE','password1',self.store)
        with self.assertRaises(ValueError):access.pair(code,'short',self.store)
        token=access.pair(code.lower().replace('-',' '),'password1',self.store)
        self.assertTrue(access.valid(token,self.store))
        self.assertIsNone(access.pairing_code(self.store))
        with self.assertRaises(PermissionError):access.pair(code,'password2',self.store)
        with self.assertRaises(PermissionError):access.login('password2',self.store)
        second=access.login('password1',self.store)
        access.logout(token,self.store)
        self.assertFalse(access.valid(token,self.store))
        self.assertTrue(access.valid(second,self.store))

    def test_only_hashes_are_stored(self):
        token=access.pair(access.pairing_code(self.store),'correct horse',self.store)
        raw=self.store.read_text()
        self.assertNotIn('correct horse',raw);self.assertNotIn(token,raw)

    def test_password_change_signs_out_other_browsers(self):
        first=access.pair(access.pairing_code(self.store),'password1',self.store)
        with self.assertRaises(PermissionError):access.change_password('nope','password2',self.store)
        fresh=access.change_password('password1','password2',self.store)
        self.assertFalse(access.valid(first,self.store));self.assertTrue(access.valid(fresh,self.store))
        access.login('password2',self.store)

    def test_reset_requires_new_pairing(self):
        token=access.pair(access.pairing_code(self.store),'password1',self.store)
        code=access.pairing_code(self.store,reset=True)
        self.assertTrue(code);self.assertFalse(access.claimed(self.store))
        self.assertFalse(access.valid(token,self.store))


class LocalSignInTests(unittest.TestCase):
    """The Windows tray icon opens DartGlow signed in with a one-time link."""
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.store=Path(self.tmp.name)/'web-access.json';self.local=Path(self.tmp.name)/'local.json'

    def test_link_works_once_and_needs_a_password_first(self):
        token=access.local_link(self.local)
        with self.assertRaisesRegex(PermissionError,'password first'):access.local_login(token,self.store,self.local)
        access.pair(access.pairing_code(self.store),'password1',self.store)
        with self.assertRaises(PermissionError):access.local_login(token,self.store,self.local)  # used up
        token=access.local_link(self.local)
        self.assertTrue(access.valid(access.local_login(token,self.store,self.local),self.store))
        with self.assertRaises(PermissionError):access.local_login(token,self.store,self.local)
        for bad in (None,'',123,'x'*300,'forged'):
            with self.assertRaises(PermissionError):access.local_login(bad,self.store,self.local)
        self.assertNotIn(token,self.local.read_text())  # only its hash is stored

    def test_link_expires(self):
        access.pair(access.pairing_code(self.store),'password1',self.store)
        token=access.local_link(self.local)
        with patch.object(access.time,'time',return_value=access.time.time()+access.LOCAL_SECONDS+1):
            with self.assertRaisesRegex(PermissionError,'expired'):access.local_login(token,self.store,self.local)

    def serve(self):
        server=web.make_server(0,'127.0.0.1',self.store,self.local)
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        self.addCleanup(lambda:(server.shutdown(),server.server_close(),thread.join()))
        return server

    def post(self,server,token):
        conn=http.client.HTTPConnection('127.0.0.1',server.server_port,timeout=5)
        try:
            conn.request('POST','/api/local',body=json.dumps({'token':token}),headers={'Content-Type':'application/json'})
            r=conn.getresponse();r.read();return r.status,r.getheader('Set-Cookie') or ''
        finally:conn.close()

    def test_web_app_signs_in_from_this_computer_only(self):
        access.pair(access.pairing_code(self.store),'password1',self.store)
        server=self.serve()
        with patch.object(web,'LOOPBACK',()):  # as if the request came from a phone
            self.assertEqual(self.post(server,access.local_link(self.local))[0],401)
        status,cookie=self.post(server,access.local_link(self.local))
        self.assertEqual(status,200);self.assertIn('dartglow_session=',cookie)
        self.assertEqual(self.post(server,'forged')[0],401)


class WebSecurityTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.store=Path(self.tmp.name)/'web-access.json'
        self.code=access.pairing_code(self.store)
        self.stack=contextlib.ExitStack()
        self.addCleanup(self.stack.close)
        self.call=self.stack.enter_context(patch.object(web,'perform',return_value={'ok':True}))
        self.stack.enter_context(patch.object(web.system,'locked',side_effect=contextlib.nullcontext))
        self.server=web.make_server(0,'127.0.0.1',self.store)
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True)
        self.thread.start()
        self.addCleanup(self.close)
        self.cookie=''

    def close(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()

    def request(self,path='/api/config',headers=None,method='POST',body='{}'):
        h={'Content-Type':'application/json'}
        if self.cookie:h['Cookie']=self.cookie
        h.update(headers or {})
        conn=http.client.HTTPConnection('127.0.0.1',self.server.server_port,timeout=5)
        try:
            conn.request(method,path,body=body if method=='POST' else None,headers=h)
            response=conn.getresponse()
            return response.status,response.read(),dict(response.getheaders())
        finally:
            conn.close()

    def pair(self):
        status,_,headers=self.request('/api/pair',body=json.dumps({'code':self.code,'password':'password1'}))
        self.assertEqual(status,200)
        cookie=headers['Set-Cookie']
        for flag in ('HttpOnly','SameSite=Strict','Path=/'):self.assertIn(flag,cookie)
        self.cookie=cookie.split(';')[0]

    def test_requires_sign_in(self):
        self.assertEqual(self.request()[0],401)
        self.cookie='dartglow_session=forged'
        self.assertEqual(self.request()[0],401)
        self.call.assert_not_called()

    def test_session_reports_pairing_state(self):
        status,body,_=self.request('/api/session')
        data=json.loads(body)
        self.assertEqual((status,data['claimed'],data['authenticated']),(200,False,False))
        self.assertTrue(data['device'])  # shown as "Your Autodarts computer: <name>"
        self.pair()
        data=json.loads(self.request('/api/session')[1])
        self.assertEqual((data['claimed'],data['authenticated']),(True,True))

    def test_pair_then_use_and_logout(self):
        self.pair()
        status,_,headers=self.request(headers={'Origin':f'http://127.0.0.1:{self.server.server_port}'})
        self.assertEqual(status,200)
        self.call.assert_called_once_with('config',{})
        self.assertEqual(headers['Cache-Control'],'no-store')
        status,_,headers=self.request('/api/logout')
        self.assertIn('Max-Age=0',headers['Set-Cookie'])
        self.assertEqual(self.request()[0],401)

    def test_wrong_guesses_are_throttled(self):
        for _ in range(5):
            self.assertEqual(self.request('/api/pair',body=json.dumps({'code':'AAAA-AAAA','password':'password1'}))[0],401)
        # Even the right code waits now: guessing is slowed down.
        self.assertEqual(self.request('/api/pair',body=json.dumps({'code':self.code,'password':'password1'}))[0],429)
        self.assertFalse(access.claimed(self.store))

    def test_rejects_foreign_origin_and_host(self):
        self.pair()
        for headers in ({'Origin':'https://example.com'},{'Host':'attacker.example'},
                        {'Host':f'attacker.example:{self.server.server_port}'},{'Host':'127.0.0.1:1'}):
            with self.subTest(headers=headers):
                self.assertEqual(self.request(headers=headers)[0],403)
        self.call.assert_not_called()

    def test_lan_ip_and_local_name_hosts_allowed(self):
        port=self.server.server_port
        for host in (f'192.168.1.20:{port}',f'localhost:{port}'):
            with self.subTest(host=host):
                self.assertEqual(self.request('/',method='GET',headers={'Host':host})[0],200)

    def test_static_page_and_framing(self):
        status,_,headers=self.request('/',method='GET')
        self.assertEqual(status,200)
        self.assertIn("frame-ancestors 'none'",headers['Content-Security-Policy'])
        self.assertEqual(self.request('/../config.json',method='GET')[0],404)

    def test_web_caller_frame_only_from_the_callers_page_on_the_same_address(self):
        port=self.server.server_port
        for host,frame in ((f'192.168.1.20:{port}','https://192.168.1.20:8079'),
                           (f'localhost:{port}','https://localhost:8079')):
            with self.subTest(host=host):
                policy=self.request('/',method='GET',headers={'Host':host})[2]['Content-Security-Policy']
                self.assertIn(f'; frame-src {frame}',policy)
                self.assertEqual(policy.count('frame-src'),1)

    def test_rejects_invalid_or_large_body(self):
        self.pair()
        self.assertEqual(self.request(body='not json')[0],400)
        self.assertEqual(self.request(body='x'*32769)[0],413)
        self.assertEqual(self.request(body='[]')[0],400)
        self.assertEqual(self.request(headers={'Content-Type':'text/plain'})[0],415)
        self.call.assert_not_called()

    def test_errors_do_not_expose_exception_details(self):
        self.pair()
        self.call.side_effect=RuntimeError('secret token in exception')
        status,body,_=self.request()
        self.assertEqual(status,503)
        self.assertNotIn(b'secret token',body)

    def test_update_status_readable_while_installer_holds_the_lock(self):
        self.pair()
        self.stack.enter_context(patch.object(web.system,'locked',side_effect=BlockingIOError))
        self.assertEqual(self.request('/api/update_status')[0],200)
        self.assertEqual(self.request('/api/config')[0],409)

    def test_overlapping_operations_rejected(self):
        self.pair()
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

    def test_apply_saves_and_starts(self):
        with tempfile.TemporaryDirectory() as d:
            target=Path(d)/'config.json'
            with patch.object(web,'CONFIG',target),patch.object(web,'load',return_value=self.c),\
                 patch.object(web.media,'has_media',return_value=True),patch.object(web.system,'start_lights') as start:
                result=web.perform('apply',{'config':self.c,'revision':web.revision(self.c)})
                self.assertTrue(result['applied']);start.assert_called_once()

    def test_apply_starts_without_media_when_caller_downloads_voice(self):
        with tempfile.TemporaryDirectory() as d:
            target=Path(d)/'config.json'
            with patch.object(web,'CONFIG',target),patch.object(web,'load',return_value=self.c),                 patch.object(web.media,'has_media',return_value=False),patch.object(web.system,'start_lights') as start:
                self.assertTrue(web.perform('apply',{'config':self.c,'revision':web.revision(self.c)})['applied'])
                start.assert_called_once()

    def test_apply_requires_connection_settings(self):
        draft=copy.deepcopy(self.c);draft['board_id']=''
        with patch.object(web,'save') as save:
            with self.assertRaises(ValueError):web.perform('apply',{'config':draft,'revision':''})
            save.assert_not_called()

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

    def test_friendly_errors(self):
        import urllib.error
        code,message=web.friendly(urllib.error.URLError('timed out'))
        self.assertEqual(code,503);self.assertIn('WLED',message)
        self.assertEqual(web.friendly(ValueError('Use an IPv4 address')),(400,'Use an IPv4 address'))
        self.assertNotIn('secret',web.friendly(RuntimeError('secret'))[1])


class PresetTests(unittest.TestCase):
    def test_presets_by_name_skipping_placeholder_and_junk(self):
        import io
        from dartglow import config
        c=copy.deepcopy(DEFAULT);c['wled_ip']='192.0.2.1'
        raw=json.dumps({'0':{},'2':{'n':'Evening','playlist':{'ps':[1]}},'1':{'n':'Party'},'3':{'on':True},
                        'x':{'n':'bad'},'300':{'n':'too high'}}).encode()
        with patch('urllib.request.build_opener') as opener:
            opener.return_value.open.return_value=io.BytesIO(raw)
            self.assertEqual(config.wled_presets(c),[{'id':1,'name':'Party','playlist':False},
                                                     {'id':2,'name':'Evening','playlist':True},
                                                     {'id':3,'name':'Preset 3','playlist':False}])
            self.assertTrue(opener.return_value.open.call_args.args[0].endswith('/presets.json'))

    def test_presets_action(self):
        c=copy.deepcopy(DEFAULT);c.update(wled_ip='192.0.2.1',board_id='00000000-0000-0000-0000-000000000001')
        with patch.object(web,'wled_presets',return_value=[{'id':1,'name':'Party','playlist':False}]):
            self.assertEqual(web.perform('presets',{'config':c})['presets'][0]['name'],'Party')


class LocalBoardIdTests(unittest.TestCase):
    def found(self, payload):
        import io
        from dartglow import config
        with patch('urllib.request.build_opener') as opener:
            opener.return_value.open.return_value=io.BytesIO(payload if isinstance(payload,bytes) else json.dumps(payload).encode())
            result=config.local_board_id()
            self.assertEqual(opener.return_value.open.call_args.args[0],'http://127.0.0.1:3180/api/config')
            return result

    def test_reads_only_the_board_id(self):
        board='D4F36E3E-0000-4073-97A2-23511406DF03'
        self.assertEqual(self.found({'auth':{'apiKey':'secret','boardId':board},'cam':{}}),board.lower())
        for junk in ({'auth':{'boardId':'not-a-uuid'}},{'auth':'x'},[],{'auth':{}},b'not json'):
            with self.subTest(junk=junk):
                self.assertIsNone(self.found(junk))

    def test_board_action_returns_nothing_else(self):
        with patch.object(web,'local_board_id',return_value='00000000-0000-0000-0000-000000000001'):
            self.assertEqual(web.perform('board',{}),{'board_id':'00000000-0000-0000-0000-000000000001'})


class DiscoveryTests(unittest.TestCase):
    def test_scan_only_reports_wled(self):
        from dartglow import discover
        answers={'192.168.1.7':{'ip':'192.168.1.7','name':'Ring','leds':153,'version':'0.15'}}
        with patch.object(discover,'probe',side_effect=lambda ip:answers.get(ip)) as probe:
            self.assertEqual(discover.scan('192.168.1.20'),[answers['192.168.1.7']])
            self.assertEqual(probe.call_count,254)

    def test_scan_refuses_public_networks(self):
        from dartglow import discover
        with self.assertRaises(ValueError):discover.scan('8.8.8.8')


class BoardIdTests(unittest.TestCase):
    def test_board_id_from_pasted_link(self):
        from dartglow import cli
        self.assertEqual(cli.board_id('https://play.autodarts.io/boards/1A2B3C4D-1a2b-1a2b-1a2b-1a2b3c4d5e6f'),
                         '1a2b3c4d-1a2b-1a2b-1a2b-1a2b3c4d5e6f')
        with self.assertRaises(ValueError):cli.board_id('not an id')


if __name__=='__main__':unittest.main()


class CallerPageTests(unittest.TestCase):
    def test_waits_until_the_callers_page_answers(self):
        import socket
        listener = socket.socket()
        listener.bind(('127.0.0.1', 0))
        listener.listen()
        port = listener.getsockname()[1]
        try:
            self.assertTrue(web.caller_page_ready(timeout=2, port=port))
        finally:
            listener.close()
        self.assertFalse(web.caller_page_ready(timeout=0.2, port=port))

    def test_a_closed_page_gives_a_message_to_try_again(self):
        with patch.object(web, 'caller_page_ready', return_value=False):
            with self.assertRaisesRegex(ValueError, 'try again in a moment'):
                web.perform('caller_page', {})

    def test_sign_in_state_only_says_whether_the_caller_signed_in(self):
        with tempfile.TemporaryDirectory() as d, patch.object(web, 'TOKENS', Path(d) / 'tokens.json'):
            self.assertEqual(web.perform('signin_state', {}), {'signed_in': False})
            (Path(d) / 'tokens.json').write_text('{}')
            self.assertEqual(web.perform('signin_state', {}), {'signed_in': True})

    def test_both_need_a_session_and_skip_the_action_gate(self):
        self.assertTrue(set(web.UNGATED) <= set(web.PRIVATE))
