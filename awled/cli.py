"""Interactive configuration without editing code."""
import copy
import json
from pathlib import Path
import subprocess
import sys
import time
import urllib.request
from .config import CONFIG, ROOT, DEFAULT, load, save, validate, wled, led_count
from . import linux

def diagnostics():
    c=load()
    checks=[('WLED',lambda:wled(c)),('Leds',lambda:led_count(c)),
            ('Autodarts lokaal',lambda:json.load(urllib.request.urlopen('http://127.0.0.1:3180/api/state',timeout=5))),
            ('Tokenbestand aanwezig',lambda:(Path.home()/'.config/darts-caller/tokens.json').is_file())]
    for label,check in checks:
        try:
            result=check()
            print(label,':',result if type(result) in (bool,int) else 'bereikbaar')
        except Exception as e: print(label,': niet bereikbaar / ongeldig ('+type(e).__name__+')')
    for name in linux.UNITS:
        r=linux.ctl('is-active',name,check=False,capture_output=True,text=True)
        print(name,':',r.stdout.strip())
    print('Geen tokens, namen of persoonlijke adressen in dit rapport.')

def effect_payload(c,event):
    if event in c['colors']:
        return {'on':True,'bri':c['brightness'],'transition':0,'seg':[{'id':0,'start':0,'stop':led_count(c),'fx':0,'col':[c['colors'][event]],'frz':False}]}
    expression=c['effects'][event] if event in c['effects'] else c['boot_effect']
    parts=expression.split('|'); names=wled(c,'eff')
    name=parts.pop(0).strip().lower()
    fx=int(name) if name.isdigit() else next((i for i,n in enumerate(names) if n.strip().lower()==name),None)
    if fx is None or not 0<=fx<len(names): raise ValueError('Effect bestaat niet op deze WLED-firmware')
    palette={'orange':[255,165,0],'red1':[255,0,0],'blue':[0,0,255],'purple1':[128,0,128],
             'green1':[0,255,0],'yellow1':[255,255,0]}
    colors=[]
    for part in parts:
        if part in palette: colors.append(palette[part])
        elif part.startswith('d') and part[1:].isdigit(): continue
        else: raise ValueError('Deze upstream-effectnotatie kan alleen tijdens een echte game getest worden')
    return {'on':True,'bri':c['brightness'],'transition':0,'seg':[{'id':0,'start':0,'stop':led_count(c),
            'fx':fx,'sx':c['boot_speed'],'ix':c['boot_intensity'],'frz':False,
            'col':colors or [c['colors']['PAARS'],[0,0,0],[0,0,0]]}]}

def preview(event):
    c=load(ready=True)
    payload=effect_payload(c,event)  # preflight before stopping anything
    original=wled(c,'state')
    active=[u for u in linux.UNITS if linux.ctl('is-active','--quiet',u,check=False).returncode==0]
    try:
        linux.ctl('stop',*active,'awled-auth.service')
        wled(c,'state',payload); time.sleep(3)
    finally:
        try:
            # Only writable state fields; no preset saves or firmware configuration.
            restore={k:original[k] for k in ('on','bri','transition','seg','mainseg','nl') if k in original}
            wled(c,'state',restore)
        finally:
            if active: linux.ctl('start',*active)

def edit():
    c=load(); old=copy.deepcopy(c)
    print('Enter behoudt huidige waarde. Led count 0 = autodetect. RGB: 32,220,0.')
    for key in ('wled_ip','board_id','led_count','brightness','boot_effect','boot_speed','boot_intensity',
                'boot_ready_seconds','effect_duration','high_finish_min','sync_interval','fallback_interval',
                'reconnect_interval','watchdog_interval','auth_confirm_seconds','auth_cooldown','auth_interval'):
        value=input(f'{key} [{c[key]}]: ').strip()
        if value: c[key]=int(value) if type(DEFAULT[key]) is int else value
    for key in c['colors']:
        value=input(f'RGB {key} {c["colors"][key]}: ').strip()
        if value:c['colors'][key]=[int(x.strip()) for x in value.split(',')]
    print('Effectnotatie van Darts-WLED, bijvoorbeeld rainbow|d6 of blink|red1.')
    for key in c['effects']:
        value=input(f'{key} [{c["effects"][key]}]: ').strip()
        if value:c['effects'][key]=value
    while True:
        score=input('Extra score-effect 0..180 (Enter = klaar): ').strip()
        if not score:break
        number=int(score)
        if not 0<=number<=180:raise ValueError('Score moet 0..180 zijn')
        c['effects']['score_'+str(number)]=input('Effect, bijvoorbeeld rainbow|d6: ').strip()
    validate(c,ready=True)
    print('Aantal leds:',led_count(c))
    save(old,CONFIG.with_name('config.previous.json')); save(c)
    print('Opgeslagen. Kies Start/herstart om toe te passen.')

def menu():
    linux.supported()
    while True:
        print('\nAutodarts WLED FINAL V3.1\n1 Setup / alle instellingen\n2 Diagnostiek\n3 Preview/test (3 seconden)\n4 Start/herstart\n5 Stop\n6 Opstart zonder login + shutdown installeren\n7 Authenticatie-instructies\n8 Instellingen herstellen\n9 Rollback vorige softwareversie\n10 Uninstall\n11 Caller-media importeren\n0 Afsluiten')
        try:
            choice=input('Keuze: ').strip()
            if choice=='0':return
            if choice=='1':edit()
            elif choice=='2':diagnostics()
            elif choice=='3':
                c=load(); print('Keuzes:',', '.join([*c['colors'],*c['effects'],'boot']))
                event=input('Event: ').strip()
                if event not in [*c['colors'],*c['effects'],'boot']:raise ValueError('Onbekend event')
                preview(event)
            elif choice=='4':linux.start()
            elif choice=='5':linux.ctl('stop',*linux.UNITS,'awled-auth.service')
            elif choice=='6':linux.enable_boot()
            elif choice=='7':
                print('Start de services na setup. Open https://<IP-van-de-Pi>:8079 op je eigen netwerk.\nVolg de Autodarts device-loginbanner. De caller beheert tokens zelf.\nBij een lokaal zelfondertekend certificaat: verifieer dat je jouw Pi bezoekt.\nDeel tokens en de tijdelijke aanmeldcode niet. Bestaande tokens worden niet verwijderd.')
            elif choice=='8':save(load(CONFIG.with_name('config.previous.json'))); print('Hersteld; kies Start/herstart.')
            elif choice=='9':linux.rollback()
            elif choice=='11':
                from .media import import_media
                if linux.ctl('is-active','--quiet','awled-caller.service',check=False).returncode==0:
                    raise ValueError('Stop eerst de services via optie 5')
                source=input('Bestaande media-map (voice-packs): ').strip()
                import_media(source)
                shared=input('Bestaande media-shared-map (Enter = overslaan): ').strip()
                if shared: import_media(shared,shared=True)
            elif choice=='10':
                print('Verwijdert eigen services en menu. Instellingen, releases en tokens blijven behouden.\nAutodarts zelf blijft intact. Een actieve shutdown-service probeert WLED uit te schakelen.')
                if input('Eigen services verwijderen? Typ VERWIJDER: ')=='VERWIJDER':linux.uninstall();return
        except (ValueError,RuntimeError,OSError,subprocess.CalledProcessError) as e:
            print('Actie afgebroken:',str(e))

if __name__=='__main__':
    if len(sys.argv)>1 and sys.argv[1]=='diagnostics':diagnostics()
    else:menu()
