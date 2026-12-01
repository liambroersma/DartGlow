"""Upstream process adapter. Arguments are arrays, never shell commands."""
import os
import platform
import subprocess
import sys
import time
from .config import ROOT, controller, load, wled
from .media import has_media

def arguments(kind,c):
    if kind=='caller':
        # Darts-Caller cannot start without a voice. Only when none is installed yet does it download
        # one itself (-DL 1, English: -DLLA 1); otherwise nothing is downloaded on a restart.
        download='0' if has_media() else '1'
        return ['-B',c['board_id'],'-M',str(ROOT/'media'),'-MS',str(ROOT/'media-shared'),
                '-LPB','0','-DL',download,'-DLLA','1','-DEB','0','-MLA','0','-CBA','0']
    raise ValueError('Unknown upstream component')

def main():
    kind=sys.argv[1]
    if kind=='off':
        c=load()
        if not c['wled_ip']: return  # nothing configured yet; shutdown continues normally
        off={'on':False,'transition':0,'nl':{'on':False}}
        for extra in c['extra_wled']:
            try: wled(controller(c,extra),'state',off,timeout=3)
            except (OSError,ValueError): pass  # an extra controller that is off already
        wled(c,'state',off); return
    c=load(ready=True)
    if kind=='caller':
        deadline=time.monotonic()+60
        while time.monotonic()<deadline:
            result=subprocess.run(['timedatectl','show','-p','NTPSynchronized','--value'],capture_output=True,text=True)
            if result.returncode==0 and result.stdout.strip()=='yes': break
            time.sleep(2)
        else: raise RuntimeError('Time is not synchronized; retry after NTP recovery')
    name={'caller':'darts-caller'}[kind]
    executable=name+('-arm64' if platform.machine()=='aarch64' else '')
    binary=ROOT/'current/bin'/name/executable
    os.chdir(binary.parent)
    os.execv(str(binary),[str(binary),*arguments(kind,c)])

if __name__=='__main__': main()
