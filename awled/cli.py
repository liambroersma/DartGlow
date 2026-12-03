"""Interactive configuration without editing code."""
import copy
import json
from pathlib import Path
import re
import subprocess
import sys
import time
import urllib.request
from .config import CONFIG, OFF, ROOT, DEFAULT, controller, load, save, validate, wled, led_count, color_label, color_key
from . import linux

def diagnostics():
    c=load()
    extras=[(f'Extra WLED {n}',lambda e=e:led_count(controller(c,e))) for n,e in enumerate(c['extra_wled'],1)]
    checks=[('WLED',lambda:wled(c)),('LEDs',lambda:led_count(c)),*extras,
            ('Local Autodarts',lambda:json.load(urllib.request.urlopen('http://127.0.0.1:3180/api/state',timeout=5))),
            ('Token file present',lambda:(Path.home()/'.config/darts-caller/tokens.json').is_file())]
    for label,check in checks:
        try:
            result=check()
            print(label,':',result if type(result) in (bool,int) else 'reachable')
        except Exception as e: print(label,': unreachable / invalid ('+type(e).__name__+')')
    for name in linux.UNITS:
        r=linux.ctl('is-active',name,check=False,capture_output=True,text=True)
        print(name,':',r.stdout.strip())
    from .engine import EVENT_LOG
    if EVENT_LOG.exists():
        print('Recent game updates seen by DartGlow (numbers and field names only, no names):')
        print('\n'.join(EVENT_LOG.read_text().splitlines()[-20:]))
    else:
        print('Game updates: nothing recorded yet. Start a game; the list fills while you play.')
    print('This report contains no tokens, names or personal addresses.')

def effect_payload(c,event):
    event=color_key(event)
    if event in c['colors']:
        return {'on':True,'bri':c['brightness'],'transition':0,'seg':[{'id':0,'start':0,'stop':led_count(c),'fx':0,'col':[c['colors'][event]],'frz':False}]}
    from .engine import build_effect
    expression=(c['effects'][event] if event in c['effects'] else c['boot_effect']).strip()
    if expression.lower()==OFF: raise ValueError('This moment has no effect, so there is nothing to test')
    names=[] if expression.lower().startswith('ps|') else wled(c,'eff')
    return build_effect(expression,names,c,led_count(c),strict=True)[0]

def pulse_preview(c, extras=()):
    from .pulse import pulse_commands
    down,up,wait=pulse_commands(c['brightness'],c['dart_pulse_depth'],c['dart_pulse_ms'])
    time.sleep(0.8)
    for _ in range(3):
        wled(c,'state',down); quietly(extras,down); time.sleep(wait+0.05)
        wled(c,'state',up); quietly(extras,up); time.sleep(0.9)

def quietly(extras, payload):
    """Send to extra controllers; one that does not answer never stops a test."""
    for ec,_,_ in extras:
        try: wled(ec,'state',payload,timeout=2)
        except (OSError,ValueError): pass

def preview_extras(c, event):
    """The extra controllers that show this test: all for colors and the start-up animation, only
    those with effects for effects and the dart pulse. Unreachable ones are left out."""
    from .extras import targets
    effects=event=='dart_pulse' or color_key(event) in c['effects']
    result=[]
    for extra in targets(c['extra_wled'],effects):
        ec=controller(c,extra)
        try:
            original=wled(ec,'state',timeout=2)
            payload=effect_payload(ec,'GROEN' if event=='dart_pulse' else event)
        except (OSError,ValueError,KeyError,TypeError): continue
        result.append((ec,payload,original))
    return result

def restore_state(c, original, **kw):
    # Only writable state fields; no preset saves or firmware configuration.
    wled(c,'state',{k:original[k] for k in ('on','bri','transition','seg','mainseg','nl') if k in original},**kw)

def preview(event, settings=None):
    c=load(ready=True) if settings is None else validate(copy.deepcopy(settings), ready=True)
    if color_key(event) not in [*c['colors'], *c['effects'], 'boot', 'dart_pulse']:
        raise ValueError('Unknown event')
    # Preflight before stopping anything. The dart pulse is shown on your turn color.
    extras=preview_extras(c,event)
    try: payload=effect_payload(c,'GROEN' if event=='dart_pulse' else event)
    except ValueError:
        if not extras: raise
        payload=None  # no effect here, only an extra controller's own one
    original=wled(c,'state')
    active=[u for u in linux.UNITS if linux.ctl('is-active','--quiet',u,check=False).returncode==0]
    try:
        linux.ctl('stop',*active,linux.SIGNIN_UNIT)
        if payload: wled(c,'state',payload)
        for ec,extra_payload,_ in extras:
            try: wled(ec,'state',extra_payload,timeout=2)
            except (OSError,ValueError): pass
        if event=='dart_pulse': pulse_preview(c,extras)
        else: time.sleep(3)
    finally:
        try:
            for ec,_,extra_original in extras:
                try: restore_state(ec,extra_original,timeout=2)
                except (OSError,ValueError): pass
            restore_state(c,original)
        finally:
            if active: linux.ctl('start',*active)

UUID=re.compile(r'[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}')

def board_id(text):
    """Accept a pasted Board ID, or any text/link that contains one."""
    match=UUID.search(text)
    if not match: raise ValueError('No Board ID found; it looks like 1a2b3c4d-1a2b-1a2b-1a2b-1a2b3c4d5e6f')
    return match.group(0).lower()

def quick_setup():
    """Ask only what cannot be guessed; everything else keeps its (default) value."""
    from .discover import scan
    c=load(); old=copy.deepcopy(c)
    print('Searching your network for WLED lights (a few seconds)...')
    try: found=scan()
    except (ValueError,OSError): found=[]
    for i,d in enumerate(found,1): print(f'  {i}  {d["name"]}  ({d["ip"]}, {d["leds"]} LEDs)')
    hint='a number from the list, or its ' if found else 'its '
    keep=f' [Enter = {c["wled_ip"]}]' if c['wled_ip'] else ''
    answer=input(f'Your WLED: {hint}IP address{keep}: ').strip()
    if answer.isdigit() and 1<=int(answer)<=len(found): c['wled_ip']=found[int(answer)-1]['ip']
    elif answer: c['wled_ip']=answer
    from .config import local_board_id
    found=None if c['board_id'] else local_board_id()
    if found: print('Board ID found on this computer.')
    keep=' [Enter = keep current]' if c['board_id'] else ' [Enter = use the one found]' if found else ''
    answer=input(f'Your Autodarts Board ID (paste it, or a link containing it){keep}: ').strip() or found or ''
    if answer: c['board_id']=board_id(answer)
    validate(c,ready=True)
    save(old,CONFIG.with_name('config.previous.json')); save(c)
    print('Saved. Colors, effects and timers use the standard settings; change them in the web app.')
    if input('Start the lights now? [Y/n]: ').strip().lower() in ('','y','yes'):
        linux.start(); print('Started.')

def edit():
    c=load(); old=copy.deepcopy(c)
    print('Advanced: every setting. Press Enter to keep the current value. LED count 0 = autodetect. RGB: 32,220,0.')
    for key in ('wled_ip','board_id','led_count','brightness','boot_effect','boot_speed','boot_intensity',
                'boot_ready_seconds','effect_duration','high_finish_min','sync_interval','fallback_interval',
                'reconnect_interval','watchdog_interval','auth_confirm_seconds','auth_cooldown','auth_interval'):
        value=input(f'{key} [{c[key]}]: ').strip()
        if value: c[key]=int(value) if type(DEFAULT[key]) is int else value
    for key in c['colors']:
        value=input(f'RGB {color_label(key)} {c["colors"][key]}: ').strip()
        if value:c['colors'][key]=[int(x.strip()) for x in value.split(',')]
    print('Effect codes, for example rainbow|d6 or blink|red1 (or off for no effect).')
    for key in c['effects']:
        value=input(f'{key} [{c["effects"][key]}]: ').strip()
        if value:c['effects'][key]=value
    while True:
        score=input('Additional score effect 0..180 (Enter = done): ').strip()
        if not score:break
        number=int(score)
        if not 0<=number<=180:raise ValueError('Score must be between 0 and 180')
        c['effects']['score_'+str(number)]=input('Effect, for example rainbow|d6: ').strip()
    validate(c,ready=True)
    print('LED count:',led_count(c))
    save(old,CONFIG.with_name('config.previous.json')); save(c)
    print('Saved. Select Start/restart to apply changes.')

def menu():
    linux.supported()
    while True:
        print('\nDartGlow  (easiest: use the web app, see option 12)\n1 Quick setup (WLED + board)\n2 Diagnostics\n3 Preview/test (3 seconds)\n4 Start/restart\n5 Stop\n6 Enable startup without login + shutdown\n7 Authentication instructions\n8 Restore settings\n9 Roll back to previous software version\n10 Uninstall\n11 Import caller media\n12 Web app address and pairing code\n13 Advanced: edit every setting\n0 Exit')
        try:
            choice=input('Choice: ').strip()
            if choice=='0':return
            if choice=='1':quick_setup()
            elif choice=='13':edit()
            elif choice=='2':diagnostics()
            elif choice=='3':
                c=load(); print('Choices:',', '.join([*(color_label(k) for k in c['colors']),*c['effects'],'boot']))
                event=color_key(input('Event: ').strip())
                if event not in [*c['colors'],*c['effects'],'boot']:raise ValueError('Unknown event')
                preview(event)
            elif choice=='4':linux.start()
            elif choice=='5':linux.ctl('stop',*linux.UNITS,linux.SIGNIN_UNIT,check=False)
            elif choice=='6':linux.enable_boot()
            elif choice=='7':
                print('Start the services after setup. Open https://<PI-IP>:8079 on your local network.\nFollow the Autodarts device login banner. Caller manages its own tokens.\nFor a local self-signed certificate, verify that you are visiting your own Pi.\nDo not share tokens or the temporary login code. Existing tokens are preserved.')
            elif choice=='8':save(load(CONFIG.with_name('config.previous.json'))); print('Restored; select Start/restart.')
            elif choice=='9':linux.rollback()
            elif choice=='12':web_info()
            elif choice=='11':
                from .media import import_media
                if linux.ctl('is-active','--quiet',linux.CALLER_UNIT,check=False).returncode==0:
                    raise ValueError('Stop the services using option 5 first')
                source=input('Existing media directory (voice packs): ').strip()
                import_media(source)
                shared=input('Existing media-shared directory (Enter = skip): ').strip()
                if shared: import_media(shared,shared=True)
            elif choice=='10':
                print('Removes integration services and menu. Settings, releases and tokens are preserved.\nAutodarts itself is preserved. An active shutdown service will try to turn off WLED.')
                if input('Remove integration services? Type REMOVE: ')=='REMOVE':linux.uninstall();return
        except (ValueError,RuntimeError,OSError,subprocess.CalledProcessError) as e:
            print('Action aborted:',str(e))

def web_info():
    linux.ctl('enable','--now',linux.WEB_UNIT,check=False)
    linux.welcome()

def reset_password():
    from .access import pairing_code
    if input('Forget the web password and sign out every browser? Type RESET: ').strip()!='RESET': return
    pairing_code(reset=True); linux.welcome()

if __name__=='__main__':
    command=sys.argv[1] if len(sys.argv)>1 else ''
    if command=='diagnostics':diagnostics()
    elif command=='web':web_info()
    elif command=='reset-password':reset_password()
    elif command=='setup':quick_setup()
    else:menu()
