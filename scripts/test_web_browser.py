"""Headless Chromium smoke tests with a simulated board; no live services touched."""
import contextlib
import copy
from pathlib import Path
import sys
import tempfile
import threading
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from dartglow import access, web
from dartglow.config import DEFAULT
from playwright.sync_api import sync_playwright, expect

BOARD='00000000-0000-0000-0000-000000000001'
settings=copy.deepcopy(DEFAULT)  # fresh install: no WLED or board yet
previews=[];applied=[]
state={'media':True,'running':False}

def simulated(action,body):
    global settings
    if action=='config':return {'config':settings,'revision':web.revision(settings),'defaults':DEFAULT}
    if action=='status':
        return {'configured':bool(settings['wled_ip'] and settings['board_id']),'wled':{'name':'Dart ring','leds':153},
                'media':state['media'],'signed_in':True,'autodarts':True,'darts':True,
                'voice_installed':settings['caller_voice'] in state.get('voices',['en-US-Joey-Male-v3']),
                'services':{u:state['running'] for u in ('dartglow-caller.service','dartglow-lights.service','dartglow-signin.timer')},
                'extras':[{'name':'Light strip','leds':60} for _ in settings['extra_wled']]}
    if action in ('save','apply'):
        if body['revision']!=web.revision(settings):raise web.Conflict('Reload required')
        settings=copy.deepcopy(body['config']);applied.append(copy.deepcopy(settings));state['running']=True
        return {'revision':web.revision(settings),'applied':True,'message':'Saved and applied. Your board is using the new settings.'}
    if action=='preview':
        previews.append(copy.deepcopy(body))
        return {'message':'Test finished. Your previous lighting is back.'}
    if action=='board':return {'board_id':BOARD}
    if action=='discover':return {'devices':[{'ip':'192.168.1.77','name':'Dart ring','leds':153,'version':'0.15.0'}]}
    if action=='leds':return {'count':153}
    if action=='effects':return {'effects':['Solid','Blink','Breathe','Rainbow','Lighthouse','Fire Flicker','Pacifica']}
    if action=='presets':return {'presets':[{'id':1,'name':'Party','playlist':False},{'id':2,'name':'Evening glow','playlist':True}]}
    if action=='caller_page':return {}
    if action=='diagnostics':return {'message':'WLED : reachable\nLEDs : 153'}
    if action=='previous':return {'config':DEFAULT}
    if action=='start':state['running']=True;return {'message':'Your lights are running with the saved settings.'}
    if action=='updates':return {'available':2,'changes':['Add presets','Fix ranges'],'blocked':False,'can_roll_back':True,'running':False}
    if action=='update':state['job']=0;return {'message':'Updating… This takes a minute or two. The page reconnects by itself.'}
    if action=='update_status':
        state['job']=state.get('job',0)+1
        return {'running':state['job']<2,'done':state['job']>=2,'ok':True,'last':'DartGlow is ready.'}
    if action=='stop':state['running']=False;return {'message':'Paused.'}
    if action=='voices':
        return {'voices':[{'name':n,'sounds':120,'megabytes':4.2} for n in state.setdefault('voices',['en-US-Joey-Male-v3','nl-NL-Sam-Male'])],
                'languages':{'0':'Every language','1':'English','6':'Dutch'},'caller':True,
                'outputs':[{'id':'Headphones','name':'bcm2835 Headphones'},{'id':'vc4hdmi0','name':'vc4-hdmi-0'}]}
    if action=='voice_remove':state['voices'].remove(body['name']);return {'message':'Voice removed. The Caller restarts to load your voices.'}
    if action=='voice_download':
        state['download']=(body['count'],body['language'])
        return {'message':'The Caller is downloading the voices now. They appear in the list in a few minutes.'}
    if action=='voice_upload':
        state['uploaded']=Path(body['path']).read_bytes();state['voices'].append('My-Voice')
        return {'message':'Voice pack added. The Caller restarts to load your voices.','name':'My-Voice'}
    raise ValueError(action)

with tempfile.TemporaryDirectory() as tmp, patch.object(web,'perform',side_effect=simulated),\
        patch.object(web.system,'locked',side_effect=contextlib.nullcontext):
    store=Path(tmp)/'web-access.json'
    code=access.pairing_code(store)
    server=web.make_server(0,'127.0.0.1',store)
    thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    shots=Path('test-artifacts');shots.mkdir(exist_ok=True)
    try:
        with sync_playwright() as p:
            browser=p.chromium.launch()
            context=browser.new_context(viewport={'width':1280,'height':900})
            page=context.new_page()
            errors=[]
            page.on('pageerror',lambda e:errors.append(str(e)))
            url=f'http://127.0.0.1:{server.server_port}/'
            page.goto(url)
            # Pairing: wrong code first, then the real one.
            expect(page.locator('#pairView')).to_be_visible()
            expect(page.locator('#pairView .devicename')).to_contain_text('Your Autodarts computer: ')
            page.screenshot(path=str(shots/'pairing.png'))
            page.locator('#pairCode').fill('AAAA-AAAA')
            page.locator('#pairPassword').fill('password1');page.locator('#pairPassword2').fill('password1')
            page.get_by_role('button',name='Continue').click()
            expect(page.locator('#notice')).to_contain_text('pairing code is not correct')
            page.locator('#pairCode').fill(code.lower())
            page.get_by_role('button',name='Continue').click()
            # First setup wizard.
            expect(page.locator('#wizard')).to_be_visible()
            page.get_by_role('button',name='Search my network').click()
            expect(page.locator('#wizIp')).to_have_value('192.168.1.77')
            page.screenshot(path=str(shots/'wizard-search.png'))
            page.get_by_role('button',name='Next').first.click()
            expect(page.locator('#wizBoardFound')).to_be_visible()
            expect(page.locator('#wizBoard')).to_have_value(BOARD)  # found on this computer
            page.locator('#wizBoard').fill('')
            page.get_by_role('button',name='Find my board').click()  # searching again (Autodarts started later)
            expect(page.locator('#wizBoard')).to_have_value(BOARD)
            page.screenshot(path=str(shots/'wizard-board.png'))
            page.locator('#wizBoard').fill('https://play.autodarts.io/boards/'+BOARD.upper())
            page.locator('[data-page="2"]').get_by_role('button',name='Next').click()
            page.get_by_role('button',name='Run light test').click()
            expect(page.locator('#wizAsk')).to_be_visible()
            assert previews[-1]['event']=='GROEN' and previews[-1]['config']['board_id']==BOARD
            page.get_by_role('button',name='No, help me').click()
            expect(page.locator('#wizHelp')).to_be_visible()
            page.get_by_role('button',name='Test again').click()
            page.get_by_role('button',name='Yes, it works').click()
            expect(page.locator('#app')).to_be_visible()
            assert settings['wled_ip']=='192.168.1.77' and settings['board_id']==BOARD
            expect(page.locator('#headTitle')).to_have_text('Your board is ready')
            page.screenshot(path=str(shots/'overview.png'),full_page=True)
            # Color change, test without saving, then Save & apply.
            page.get_by_role('tab',name='Lights').click()
            expect(page.locator('#savebar')).to_be_hidden()
            page.get_by_role('button',name='Choose My turn color',exact=True).click()
            page.locator('#hex').fill('#123456');page.locator('#hex').press('Tab')
            expect(page.locator('#red')).to_have_value('18')
            page.get_by_role('button',name='Test this color',exact=True).click()
            expect(page.locator('#notice')).to_contain_text('Test finished')
            assert previews[-1]['config']['colors']['GROEN']==[18,52,86]
            assert settings['colors']['GROEN']==DEFAULT['colors']['GROEN']
            page.locator('#wheel').click(position={'x':200,'y':120})
            assert page.locator('#hex').input_value()!='#123456'
            page.screenshot(path=str(shots/'color-picker.png'))
            page.get_by_role('button',name='Close color picker').click()
            expect(page.locator('#savebar')).to_be_visible()
            # A turn color for one player.
            page.locator('#playerName').fill('Anna');page.locator('#addPlayer').click()
            expect(page.locator('#pickerTitle')).to_have_text('My turn: Anna')
            page.locator('#hex').fill('#0000ff');page.locator('#hex').press('Tab')
            page.get_by_role('button',name='Test this color',exact=True).click()
            expect(page.locator('#notice')).to_contain_text('Test finished')
            assert previews[-1]['event']=='GROEN' and previews[-1]['config']['colors']['GROEN']==[0,0,255]
            page.get_by_role('button',name='Close color picker').click()
            expect(page.locator('#playerColors')).to_contain_text('Anna')
            # Dart pulse: switch on, adjust and test without saving.
            page.locator('.switch').filter(has=page.locator('#pulseOn')).click()
            expect(page.locator('#pulseOptions')).to_be_visible()
            page.locator('#pulseDepth').fill('70')
            page.get_by_role('button',name='Test pulse').click()
            expect(page.locator('#notice')).to_contain_text('Test finished')
            assert previews[-1]['event']=='dart_pulse' and previews[-1]['config']['dart_pulse_depth']==70
            expect(page.locator('#pulseSupport')).to_contain_text('reports each dart')
            # Effects: add a score and build its effect without typing codes.
            page.get_by_role('tab',name='Effects').click()
            expect(page.get_by_role('button',name='180!: Rainbow · 6 s')).to_be_visible()
            page.locator('#score').fill('42');page.locator('#addScore').click()
            expect(page.locator('#sheetTitle')).to_have_text('Score 42')
            page.locator('#animGrid').get_by_role('button',name='Blink').click()
            page.locator('#color1').get_by_role('radio',name='Red').click()
            page.locator('#durationSeg').get_by_role('radio',name='5 s').click()
            expect(page.locator('#codeInput')).to_have_value('blink|red1|d5')
            expect(page.locator('#otherAnim option')).to_have_count(2)  # Choose… + Pacifica
            page.screenshot(path=str(shots/'effect-sheet.png'))
            page.get_by_role('button',name='Test on my board').click()
            expect(page.locator('#notice')).to_contain_text('Test finished')
            assert previews[-1]['event']=='score_42'
            page.get_by_role('button',name='Done').click()
            expect(page.get_by_role('button',name='Score 42: Blink · Red · 5 s')).to_be_visible()
            # Previews are LED rings that animate like the effect.
            ring=page.get_by_role('button',name='180!: Rainbow · 6 s').locator('.ring i')
            expect(ring).to_have_count(24)
            first=ring.first.evaluate('e=>e.style.backgroundColor');page.wait_for_timeout(400)
            assert ring.first.evaluate('e=>e.style.backgroundColor')!=first,'rainbow preview should move'
            # A built-in moment can be switched off.
            page.get_by_role('button',name='Score 26: Random colors').click()
            page.locator('#animGrid').get_by_role('button',name='No effect').click()
            expect(page.locator('#sheetTest')).to_be_hidden()
            expect(page.locator('#colorWrap')).to_be_hidden()
            page.get_by_role('button',name='Done').click()
            expect(page.get_by_role('button',name='Score 26: No effect')).to_be_visible()
            # High finish threshold lives with the high finish effect.
            page.get_by_role('button',name='High finish: Fire · 5 s').click()
            expect(page.locator('#finishWrap')).to_be_visible()
            page.locator('#finishMin').fill('120')
            expect(page.locator('#finishValue')).to_have_text('120')
            page.get_by_role('button',name='Done').click()
            # Standard length is on the Effects tab.
            page.locator('#defaultDuration').get_by_role('radio',name='5 s').click()
            # Start-up animation: speed and intensity, no "No effect".
            page.get_by_role('button',name='Start-up animation: Lighthouse').click()
            expect(page.locator('#animGrid').get_by_role('button',name='No effect')).to_have_count(0)
            page.locator('#intensitySeg').get_by_role('radio',name='High').click()
            page.locator('#swatch-boot').click()
            expect(page.locator('#pickerTitle')).to_have_text('Start-up animation')
            page.locator('#hex').fill('#ff0000');page.locator('#hex').press('Tab')
            page.get_by_role('button',name='Close color picker').click()
            page.get_by_role('button',name='Done').click()
            page.screenshot(path=str(shots/'effects.png'),full_page=True)
            # Darts and fields: a field and a combination of three darts.
            page.locator('#addField').click()
            expect(page.locator('#sheetTitle')).to_have_text('Triple 20')
            page.get_by_role('button',name='Done').click()
            expect(page.get_by_role('button',name='Triple 20: Steady · Gold · 1 s')).to_be_visible()
            page.locator('#comboA').select_option('d25');page.locator('#comboB').select_option('t20');page.locator('#comboC').select_option('s1')
            page.locator('#addCombo').click()
            expect(page.locator('#sheetTitle')).to_have_text('Combination: Bullseye · Single 1 · Triple 20')
            page.get_by_role('button',name='Done').click()
            # Cricket: an effect for 9 marks in one turn.
            page.locator('#addMarks').click()
            expect(page.locator('#sheetTitle')).to_have_text('Cricket: 9 marks')
            page.get_by_role('button',name='Done').click()
            expect(page.get_by_role('button',name='Cricket: 9 marks: Rainbow · 3 s')).to_be_visible()
            # A score range of your own.
            page.locator('#rangeLow').fill('60');page.locator('#rangeHigh').fill('99');page.locator('#addRange').click()
            expect(page.locator('#sheetTitle')).to_have_text('Score 60–99')
            page.get_by_role('button',name='Done').click()
            expect(page.get_by_role('button',name='Score 60–99: Running light · Blue')).to_be_visible()
            page.locator('#rangeLow').fill('90');page.locator('#rangeHigh').fill('80');page.locator('#addRange').click()
            expect(page.locator('#notice')).to_contain_text('first not higher')
            # A WLED preset, chosen by name.
            page.get_by_role('button',name='Match won: Rainbow · 10 s').click()
            page.locator('#presetList').get_by_role('button',name='Evening glow').click()
            expect(page.locator('#codeInput')).to_have_value('ps|2|d10')
            expect(page.locator('#colorWrap')).to_be_hidden()
            page.locator('#durationSeg').get_by_role('radio',name='5 s').click()
            expect(page.locator('#codeInput')).to_have_value('ps|2|d5')
            page.get_by_role('button',name='Done').click()
            expect(page.get_by_role('button',name='Match won: WLED preset: Evening glow · 5 s')).to_be_visible()
            # Advanced codes stay editable.
            page.get_by_role('button',name='Bust: Blink · Red').click()
            page.locator('#codeBox summary').click()
            page.locator('#codeInput').fill('ps|1 ps|2');page.locator('#codeInput').press('Tab')
            expect(page.locator('#sheetAdvancedNote')).to_be_visible()
            page.get_by_role('button',name='Done').click()
            # A second WLED controller: its own effect for one moment, then status colors only.
            page.get_by_role('tab',name='Settings').click()
            page.locator('#extraIp').fill('192.168.1.77');page.locator('#addExtra').click()
            expect(page.locator('#notice')).to_contain_text('already in the list')
            page.locator('#extraIp').fill('192.168.1.88');page.locator('#addExtra').click()
            expect(page.locator('#extras')).to_contain_text('192.168.1.88')
            page.locator('.extraown select').select_option('score_180')
            page.locator('.extraown').get_by_role('button',name='Add').click()
            expect(page.locator('#sheetTitle')).to_contain_text('192.168.1.88')
            expect(page.locator('#sheetRemove')).to_be_hidden();expect(page.locator('#presetWrap')).to_be_hidden()
            page.locator('#animGrid').get_by_role('button',name='Blink').click()
            page.get_by_role('button',name='Done').click()
            expect(page.locator('.extraown .moment')).to_contain_text('Blink')
            page.locator('.extraown select').select_option('bust')
            page.locator('.extraown').get_by_role('button',name='Add').click()
            page.get_by_role('button',name='Follow the main lights').click()  # changed my mind
            expect(page.locator('.extraown .moment')).to_have_count(1)
            page.get_by_role('tab',name='Effects').click()
            expect(page.locator('#effects .moment').filter(has_text='180')).to_contain_text('Own effect on other lights')
            page.locator('#effects .moment').filter(has_text='180').click()
            expect(page.locator('#sheetOwnNote')).to_contain_text('192.168.1.88 plays its own effect')
            page.get_by_role('button',name='Done').click()
            page.get_by_role('tab',name='Settings').click()
            page.screenshot(path=str(shots/'own-effects.png'),full_page=True)
            page.locator('#extras .player select').select_option('status')
            expect(page.locator('.extraown')).to_have_count(0)
            page.locator('#extras input').fill('60')
            page.screenshot(path=str(shots/'more-lights.png'),full_page=True)
            page.get_by_role('button',name='Save & apply').click()
            expect(page.locator('#notice')).to_contain_text('Saved and applied')
            expect(page.locator('#savebar')).to_be_hidden()
            assert settings['extra_wled']==[{'ip':'192.168.1.88','led_count':60,'effects':False,'own':{'score_180':'blink|d6'}}]
            page.get_by_role('tab',name='Overview').click()
            expect(page.locator('#checks')).to_contain_text('Extra lights 1')
            page.get_by_role('tab',name='Effects').click()
            assert settings['effects']['score_42']=='blink|red1|d5' and settings['effects']['bust']=='ps|1 ps|2'
            assert settings['effects']['match_won']=='ps|2|d5' and settings['effects']['range_60_99']=='running|blue'
            assert settings['effects']['field_t20']=='solid|gold1|d1' and settings['effects']['combo_d25_s1_t20']=='rainbow|d3'
            assert settings['player_colors']=={'Anna':[0,0,255]} and settings['colors']['GROEN']!=[0,0,255]
            assert settings['effects']['marks_9']=='rainbow|d3'
            assert settings['effects']['score_26']=='off' and settings['high_finish_min']==120
            assert settings['effect_duration']==5 and settings['boot_intensity']==220 and settings['boot_color']==[255,0,0]
            assert settings['dart_pulse'] is True and settings['colors']['GROEN']!=DEFAULT['colors']['GROEN']
            # Language: Dutch and German, remembered after reload.
            page.locator('#lang').select_option('nl')
            expect(page.get_by_role('tab',name='Overzicht')).to_be_visible()
            expect(page.get_by_role('button',name='180!: Regenboog · 6 s')).to_be_visible()
            page.reload();expect(page.get_by_role('tab',name='Effecten')).to_be_visible()
            page.screenshot(path=str(shots/'dutch.png'),full_page=True)
            page.locator('#lang').select_option('de')
            expect(page.get_by_role('tab',name='Übersicht')).to_be_visible()
            page.locator('#lang').select_option('en')
            # Settings and maintenance.
            page.get_by_role('tab',name='Settings').click()
            page.locator('#detect').click();expect(page.locator('#ledResult')).to_contain_text('153 LEDs')
            expect(page.locator('#voiceDownload')).to_have_count(0)  # no voice setting: automatic
            page.get_by_role('tab',name='Overview').click()
            page.locator('#stop').click();expect(page.locator('#notice')).to_contain_text('Paused')
            expect(page.locator('#stop')).to_be_hidden();expect(page.locator('#start')).to_be_hidden()  # the headline offers it
            expect(page.locator('#checks')).to_contain_text('A different voice each game')
            page.get_by_role('tab',name='Caller').click()
            # Caller voices: list, remove (after confirming), download more, upload a zip.
            expect(page.locator('#voices')).to_contain_text('nl-NL-Sam-Male')
            page.once('dialog',lambda d:d.accept())
            page.locator('#voices .player').filter(has_text='nl-NL-Sam-Male').get_by_role('button',name='Remove').click()
            expect(page.locator('#notice')).to_contain_text('Voice removed')
            expect(page.locator('#voices')).not_to_contain_text('nl-NL-Sam-Male')
            page.locator('#voiceCount').select_option('3');page.locator('#voiceLanguage').select_option('6')
            page.locator('#downloadVoices').click();expect(page.locator('#notice')).to_contain_text('downloading')
            assert state['download']==(3,6)
            page.locator('#uploadVoice').click();expect(page.locator('#notice')).to_contain_text('Choose a .zip file first')
            page.locator('#voiceFile').set_input_files({'name':'My Voice.zip','mimeType':'application/zip','buffer':b'PK test zip'})
            page.locator('#uploadVoice').click();expect(page.locator('#notice')).to_contain_text('Voice pack added')
            expect(page.locator('#voices')).to_contain_text('My-Voice')
            assert state['uploaded']==b'PK test zip'
            page.screenshot(path=str(shots/'voices.png'),full_page=True)
            # What the caller says: choices appear only when they matter.
            calls=page.locator('#callerCalls')
            expect(calls).not_to_contain_text('Also call the turn total')
            calls.get_by_label('Call each dart').select_option('field')
            expect(calls).to_contain_text('Also call the turn total')
            calls.get_by_label('Announce a possible checkout').select_option('2')
            calls.locator('.switchrow').filter(has_text='Only for me').locator('.switch').click()
            calls.locator('.switchrow').filter(has_text='Call a bot opponent').locator('.switch').click()
            expect(page.locator('#randomVoice')).to_contain_text('Language of the voices')
            page.locator('#randomVoice').get_by_label('Language of the voices').select_option('nl')
            page.screenshot(path=str(shots/'caller-calls.png'),full_page=True)
            # The web caller appears only after the button and goes away again on close.
            page.route('https://127.0.0.1:8079/**',lambda r:r.fulfill(content_type='text/html',body='<p id=caller>Pretend caller</p>'))
            expect(page.locator('#webCallerFrame iframe')).to_have_count(0)
            page.get_by_role('button',name='Show the web caller').click()
            expect(page.frame_locator('#webCallerFrame iframe').locator('#caller')).to_have_text('Pretend caller')
            page.screenshot(path=str(shots/'web-caller.png'),full_page=True)
            page.get_by_role('button',name='Close the web caller').click()
            expect(page.locator('#webCallerFrame iframe')).to_have_count(0)
            expect(page.get_by_role('button',name='Show the web caller')).to_be_visible()
            page.locator('#callerVoice').select_option('en-US-Joey-Male-v3')
            expect(page.locator('#randomVoice')).not_to_contain_text('Language of the voices')  # one voice chosen
            expect(page.locator('#callerOutput')).to_be_hidden()  # only for the computer's own speakers
            page.locator('.switch').filter(has=page.locator('#callerSpeakers')).click()
            expect(page.locator('#callerOutput')).to_be_visible()
            page.locator('#callerOutput').select_option('Headphones')
            page.get_by_role('button',name='Save & apply').click()
            expect(page.locator('#notice')).to_contain_text('Saved and applied')
            assert settings['caller_speakers'] is True and settings['caller_voice']=='en-US-Joey-Male-v3'
            assert settings['caller_output']=='Headphones'
            calls_saved=settings['caller_calls']
            assert (calls_saved['every_dart'],calls_saved['checkout'],calls_saved['checkout_me_only'],
                    calls_saved['bots'],calls_saved['random_language'])==('field',2,True,False,'nl'),calls_saved
            page.get_by_role('tab',name='Overview').click()
            expect(page.locator('#checks')).to_contain_text("en-US-Joey-Male-v3 every game · on this computer's speakers")
            page.locator('#stop').click();expect(page.locator('#notice')).to_contain_text('Paused')  # applying started them
            page.get_by_role('tab',name='Caller').click()
            expect(page.locator('#voices .player').filter(has_text='en-US-Joey-Male-v3')).to_contain_text('Every game')
            expect(page.locator('#callerVoice')).to_have_value('en-US-Joey-Male-v3')
            expect(page.locator('#callerOutput')).to_have_value('Headphones')
            page.get_by_role('tab',name='Maintenance').click()
            expect(page.get_by_role('link',name='Darts-Caller')).to_have_attribute('href','https://github.com/Peschi90/darts-caller')
            expect(page.locator('.credits')).to_contain_text('Peschi90')
            page.locator('#diagnostics').click();expect(page.locator('#report')).to_contain_text('LEDs : 153')
            page.locator('#defaults').click()
            expect(page.locator('#savebar')).to_be_visible()
            page.get_by_role('button',name='Discard').click()
            expect(page.locator('#savebar')).to_be_hidden()
            page.get_by_role('tab',name='Overview').click()
            expect(page.locator('#headTitle')).to_have_text('Your lights are paused')
            expect(page.locator('#checks')).to_contain_text('Board reports darts')
            page.get_by_role('button',name='Start lights').click()
            expect(page.locator('#headTitle')).to_have_text('Your board is ready')
            page.screenshot(path=str(shots/'web-desktop.png'),full_page=True)
            # Updates from the web app.
            page.get_by_role('tab',name='Maintenance').click()
            page.get_by_role('button',name='Check for updates').click()
            expect(page.locator('#updateStatus')).to_have_text('2 update(s) available:')
            expect(page.locator('#updateChanges li')).to_have_count(2)
            expect(page.locator('#rollbackWrap')).to_be_visible()
            page.get_by_role('button',name='Install update').click()
            expect(page.locator('#notice')).to_contain_text('Done. The page reloads now.',timeout=15000)
            page.wait_for_load_state()
            # The browser stays signed in after a reload.
            page.reload();expect(page.locator('#app')).to_be_visible()
            page.set_viewport_size({'width':390,'height':844})
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
            page.screenshot(path=str(shots/'web-mobile.png'),full_page=True)
            # Sign out, then sign back in with the password.
            page.get_by_role('button',name='Sign out').click()
            expect(page.locator('#loginView')).to_be_visible()
            page.locator('#loginPassword').fill('password1');page.get_by_role('button',name='Sign in').click()
            expect(page.locator('#app')).to_be_visible()
            # A different browser without the cookie must sign in.
            other=browser.new_context().new_page();other.goto(url)
            expect(other.locator('#loginView')).to_be_visible()
            assert not errors,errors
            browser.close()
            print('Browser smoke tests passed: pairing, first setup, light test, colors, dart pulse, effect picker, languages, save & apply, maintenance, sign-in and mobile layout.')
    finally:
        server.shutdown();server.server_close();thread.join()
