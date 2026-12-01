"""Headless Chromium smoke tests with a simulated board; no live services touched."""
import contextlib
import copy
from pathlib import Path
import sys
import threading
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from awled import web
from awled.config import DEFAULT
from playwright.sync_api import sync_playwright, expect

settings=copy.deepcopy(DEFAULT)
settings.update(wled_ip='192.0.2.1',board_id='00000000-0000-0000-0000-000000000001',led_count=153)
previews=[]

def simulated(action,body):
    global settings
    if action=='config':return {'config':settings,'revision':web.revision(settings)}
    if action=='save':
        if body['revision']!=web.revision(settings):raise web.Conflict('Reload required')
        settings=copy.deepcopy(body['config'])
        return {'revision':web.revision(settings),'message':'Saved. Select Start/restart to apply.'}
    if action=='preview':
        previews.append(copy.deepcopy(body))
        return {'message':'Preview complete. Previous WLED state and active services restored.'}
    if action=='leds':return {'count':153}
    if action=='effects':return {'effects':['Solid','Rainbow','Lighthouse']}
    if action=='diagnostics':return {'message':'WLED : reachable\nLEDs : 153'}
    if action in ('start','stop'):return {'message':'Services updated.'}
    raise ValueError(action)

with patch.object(web,'perform',side_effect=simulated),patch.object(web.linux,'locked',side_effect=contextlib.nullcontext):
    server,token=web.make_server(0)
    thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    try:
        with sync_playwright() as p:
            browser=p.chromium.launch()
            page=browser.new_page(viewport={'width':1280,'height':900})
            errors=[]
            page.on('pageerror',lambda e:errors.append(str(e)))
            url=f'http://127.0.0.1:{server.server_port}/'
            page.goto(url)
            expect(page.locator('#save')).to_be_disabled()
            page.goto(url+'#token='+token)
            page.reload()  # A fragment-only navigation does not reload the app.
            expect(page.locator('#notice')).to_have_text('Settings loaded. Ready to edit.')
            assert page.evaluate('location.hash')==''
            expect(page.locator('#field-led_count')).to_have_value('153')
            assert page.locator('#editor input').count()==len(DEFAULT)-3+len(DEFAULT['effects'])+1
            page.get_by_role('button',name='Choose Your turn color',exact=True).click()
            page.locator('#hex').fill('#123456');page.locator('#hex').press('Tab')
            expect(page.locator('#red')).to_have_value('18')
            page.get_by_role('button',name='Test this color',exact=True).click()
            expect(page.locator('#notice')).to_contain_text('Preview complete')
            assert previews[-1]['config']['colors']['GROEN']==[18,52,86]
            assert settings['colors']['GROEN']==DEFAULT['colors']['GROEN']
            # The wheel updates the same draft and is usable with pointer input.
            page.locator('#wheel').click(position={'x':200,'y':120})
            assert page.locator('#hex').input_value()!='#123456'
            Path('test-artifacts').mkdir(exist_ok=True)
            page.screenshot(path='test-artifacts/color-picker.png')
            page.get_by_role('button',name='Close color picker').click()
            page.locator('#score').fill('42');page.locator('#addScore').click()
            expect(page.get_by_label('score 42',exact=True)).to_have_value('rainbow|d6')
            page.get_by_label('score 42',exact=True).fill('blink|red1')
            page.locator('#save').click()
            expect(page.locator('#notice')).to_contain_text('Saved.')
            assert settings['effects']['score_42']=='blink|red1'
            page.locator('#start').click();expect(page.locator('#notice')).to_have_text('Services updated.')
            page.locator('#detect').click();expect(page.locator('#ledResult')).to_have_text('153 LEDs detected')
            page.locator('#fetchEffects').click();expect(page.locator('#effectNames option')).to_have_count(3)
            page.locator('#diagnostics').click();expect(page.locator('#report')).to_contain_text('LEDs : 153')
            page.screenshot(path='test-artifacts/web-desktop.png',full_page=True)
            page.set_viewport_size({'width':390,'height':844})
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
            page.screenshot(path='test-artifacts/web-mobile.png',full_page=True)
            assert not errors,errors
            browser.close()
            print('Browser smoke tests passed: authentication, settings, color wheel, draft preview, save, effects, diagnostics and mobile layout.')
    finally:
        server.shutdown();server.server_close();thread.join()
