"""Upstream process adapter. Arguments are arrays, never shell commands."""
import os
import platform
import subprocess
import sys
import time
from .config import OFF, ROOT, load, wled
from .media import require_media

def arguments(kind,c):
    if kind=='caller':
        # -DL: Darts-Caller downloads one voice pack itself into the media folder when enabled.
        return ['-B',c['board_id'],'-M',str(ROOT/'media'),'-MS',str(ROOT/'media-shared'),
                '-LPB','0','-DL','1' if c['voice_download'] else '0','-DLLA',str(c['voice_language']),
                '-DEB','0','-MLA','0','-CBA','0']
    args=['-CON','127.0.0.1:8079','-WEPS','127.0.0.1:8088','-DU',str(c['effect_duration']),
          '-BRI',str(c['brightness']),'-BSS','0','-BSW','0','-IDE','solid|green1',
          '--takeout_effect','solid|yellow1','-BSE','solid|red1','-CE','solid|blue']
    flags={'score_0':'-S0','score_26':'-S26','score_180':'-S180','high_finish':'-HF',
           'bust':'-B','game_won':'-G','match_won':'-M'}
    on=lambda event: c['effects'][event].strip().lower()!=OFF  # switched-off moments get no flag
    for event,flag in flags.items():
        if on(event): args.extend([flag,c['effects'][event]])
    for event,effect in c['effects'].items():
        if event.startswith('score_') and event[6:].isdigit() and event not in flags and on(event):
            args.extend(['-S'+event[6:],effect])
    for flag,event,scores in (('-A1','score_100_139','100-139'),('-A2','score_140_179','140-179')):
        if on(event): args.extend([flag,scores,c['effects'][event]])
    args += ['-HFO',str(c['high_finish_min']),'-OFF','0','-SOFF','0','-DEB','0','-WSD','0']
    return args

def main():
    kind=sys.argv[1]
    if kind=='off':
        c=load()
        if not c['wled_ip']: return  # nothing configured yet; shutdown continues normally
        wled(c,'state',{'on':False,'transition':0,'nl':{'on':False}}); return
    c=load(ready=True)
    if kind=='caller':
        if not c['voice_download']: require_media()
        deadline=time.monotonic()+60
        while time.monotonic()<deadline:
            result=subprocess.run(['timedatectl','show','-p','NTPSynchronized','--value'],capture_output=True,text=True)
            if result.returncode==0 and result.stdout.strip()=='yes': break
            time.sleep(2)
        else: raise RuntimeError('Time is not synchronized; retry after NTP recovery')
    name={'caller':'darts-caller','effects':'darts-wled'}[kind]
    executable=name+('-arm64' if platform.machine()=='aarch64' else '')
    binary=ROOT/'current/bin'/name/executable
    os.chdir(binary.parent)
    os.execv(str(binary),[str(binary),*arguments(kind,c)])

if __name__=='__main__': main()
