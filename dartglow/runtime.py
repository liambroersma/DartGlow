"""Upstream process adapter. Arguments are arrays, never shell commands."""
import os
import sys
import time
from .config import ROOT, controller, load, wled
from .media import has_media
from . import system

def arguments(kind,c,request=None):
    if kind=='caller':
        # Darts-Caller cannot start without a voice. Only when none is installed yet does it download
        # one itself (-DL 1, English: -DLLA 1); otherwise nothing is downloaded on a restart, unless
        # "Download more voices" in the web app asked for it once (request: count and language).
        if request: download,language=str(request['count']),str(request['language'])
        else: download,language=('0' if has_media() else '1'),'1'
        # A chosen voice stays for every game (-C, random off: -R 0). Without one, or when that
        # voice was removed, a different voice every match or leg (-R 1/2) from the installed voices
        # in the chosen language and gender (-RL, -RG).
        voice=c['caller_voice']
        calls=c['caller_calls']
        chosen=(['-C',voice,'-R','0'] if voice and (ROOT/'media'/voice).is_dir() else
                ['-R','2' if calls['random_per']=='leg' else '1',
                 '-RL',str(LANGUAGES.index(calls['random_language'])),
                 '-RG',str(('any','female','male').index(calls['random_gender']))])
        return ['-B',c['board_id'],'-M',str(ROOT/'media'),'-MS',str(ROOT/'media-shared'),
                '-LPB','1' if c['caller_speakers'] else '0','-DL',download,'-DLLA',language,*chosen,
                *calls_arguments(calls),'-DEB','0','-MLA','0']
    raise ValueError('Unknown upstream component')

LANGUAGES=('any','en','fr','ru','de','es','nl')  # Darts-Caller's -RL/-DLLA numbers 0..6

def calls_arguments(calls):
    """What the Caller says and how loud (caller_calls in the settings), as Darts-Caller options."""
    out=['-E',str(('off','score','field','effect').index(calls['every_dart'])),
         '-ETS','1' if calls['turn_total'] else '0',
         '-CCP',str(('off','events','turns').index(calls['names'])),
         '-PCC',str(calls['checkout']),'-PCCYO','1' if calls['checkout_me_only'] else '0',
         '-CBA','1' if calls['bots'] else '0','-CRL','1' if calls['stage'] else '0',
         '-CBS','1' if calls['blind'] else '0','-V',f"{calls['volume']/100:.2f}",
         '-AAC','1' if calls['ambient_after'] else '0']
    if calls['ambient']:
        out+=['-A',f"{calls['ambient']/100:.2f}"]
    return out

def lights_off():
    """Switch every controller off (shutdown, or Autodarts closed on Windows)."""
    c=load()
    if not c['wled_ip']: return  # nothing configured yet; shutdown continues normally
    off={'on':False,'transition':0,'nl':{'on':False}}
    for extra in c['extra_wled']:
        try: wled(controller(c,extra),'state',off,timeout=3)
        except (OSError,ValueError): pass  # an extra controller that is off already
    wled(c,'state',off)

def main():
    kind=sys.argv[1]
    if kind=='off': return lights_off()
    c=load(ready=True)
    if kind=='caller':
        deadline=time.monotonic()+60
        while time.monotonic()<deadline:
            if system.clock_synced(): break
            time.sleep(2)
        else: raise RuntimeError('Time is not synchronized; retry after NTP recovery')
    from .voices import take_download_request
    request=take_download_request() if kind=='caller' else None
    name={'caller':'darts-caller'}[kind]
    binary=system.current_release()/'bin'/name/system.executable(name)
    os.chdir(binary.parent)
    from .audio import environment
    system.run_program(binary,arguments(kind,c,request),environment(c,os.environ))

if __name__=='__main__': main()
