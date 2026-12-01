"""Upstream process adapter. Arguments are arrays, never shell commands."""
import os
import platform
import subprocess
import sys
import time
from .config import ROOT, load, wled
from .media import require_media

def arguments(kind,c):
    if kind=='caller':
        # -DL: Darts-Caller downloads one voice pack itself into the media folder when enabled.
        return ['-B',c['board_id'],'-M',str(ROOT/'media'),'-MS',str(ROOT/'media-shared'),
                '-LPB','0','-DL','1' if c['voice_download'] else '0','-DLLA',str(c['voice_language']),
                '-DEB','0','-MLA','0','-CBA','0']
    raise ValueError('Unknown upstream component')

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
    name={'caller':'darts-caller'}[kind]
    executable=name+('-arm64' if platform.machine()=='aarch64' else '')
    binary=ROOT/'current/bin'/name/executable
    os.chdir(binary.parent)
    os.execv(str(binary),[str(binary),*arguments(kind,c)])

if __name__=='__main__': main()
