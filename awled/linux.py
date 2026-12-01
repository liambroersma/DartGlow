"""Linux lifecycle adapter. Only awled-* units and our own directories are managed."""
import contextlib
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import urllib.request
import uuid
from .config import ROOT, CONFIG, load, save, validate

UNITS=['awled-caller.service','awled-proxy.service','awled-effects.service','awled-auth.timer']
UNITDIR=Path.home()/'.config/systemd/user'
POWEROFF_PATH=Path('/etc/systemd/system/awled-poweroff.service')
MARKER='# Managed by autodarts-wled integration manager\n'

def run(*args,check=True,**kw): return subprocess.run(list(args),check=check,**kw)
def ctl(*args,**kw): return run('systemctl','--user',*args,**kw)

def supported():
    if sys.platform!='linux': raise RuntimeError('Alleen Linux; Windows is nog niet ondersteund')
    if os.geteuid()==0: raise RuntimeError('Start als gewone gebruiker, niet als root')
    values=dict(line.split('=',1) for line in Path('/etc/os-release').read_text().splitlines() if '=' in line)
    if values.get('ID','').strip('"') not in ('debian','raspbian'):
        raise RuntimeError('Alleen Debian/Raspberry Pi OS ondersteund')
    if values.get('VERSION_ID','').strip('"') not in ('12','13'):
        raise RuntimeError('Alleen Debian/Raspberry Pi OS 12 en 13 ondersteund')
    arch={'aarch64':'arm64','x86_64':'amd64'}.get(platform.machine())
    if not arch: raise RuntimeError('Alleen arm64 en amd64 ondersteund')
    if not Path('/run/systemd/system').exists(): raise RuntimeError('Systemd ontbreekt')
    if not re.fullmatch(r'/[A-Za-z0-9_./-]+',str(Path.home())):
        raise RuntimeError('Home-pad bevat tekens die deze servicegenerator niet ondersteunt')
    ctl('show-environment',stdout=subprocess.DEVNULL)
    return arch

@contextlib.contextmanager
def locked():
    import fcntl
    ROOT.mkdir(parents=True,exist_ok=True,mode=0o700)
    with (ROOT/'manager.lock').open('w') as f:
        fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
        yield

def conflict_check():
    for name in ['darts-caller','darts-wled','wled-proxy','darts-auth-watchdog']:
        p=ctl('show',name+'.service','-p','LoadState','--value',capture_output=True,text=True,check=False)
        if p.stdout.strip()=='loaded':
            raise RuntimeError(f'Bestaande {name}.service aangetroffen; niets overschreven. Zie migratiehandleiding.')
    for name in ('darts-caller.service','darts-wled.service','wled-proxy.service','autodarts-wled-poweroff.service'):
        p=run('systemctl','show',name,'-p','LoadState','--value',capture_output=True,text=True,check=False)
        if p.stdout.strip()=='loaded': raise RuntimeError(f'Bestaande systeemservice {name}; zie migratiehandleiding')
    for port in (8079,8088):
        with socket.socket() as s:
            try: s.bind(('127.0.0.1',port))
            except OSError: raise RuntimeError(f'Poort {port} is bezet; niets gewijzigd')

def units(c):
    current=ROOT/'current'
    common=f'WorkingDirectory={current}\nEnvironment=PYTHONUNBUFFERED=1\nUMask=0077\nNoNewPrivileges=yes\nTimeoutStopSec=10\n'
    result={}
    for name,module in [('caller','runtime caller'),('proxy','proxy'),('effects','runtime effects')]:
        after=''
        if name=='effects': after='Wants=awled-caller.service awled-proxy.service\nAfter=awled-caller.service awled-proxy.service\n'
        result[f'awled-{name}.service']=MARKER+f'[Unit]\nDescription=Autodarts WLED {name}\n{after}StartLimitIntervalSec=0\n\n[Service]\n{common}ExecStart=/usr/bin/python3 -m awled.{module}\nRestart=always\nRestartSec=10\n\n[Install]\nWantedBy=default.target\n'
    result['awled-auth.service']=MARKER+f'[Unit]\nDescription=Autodarts WLED auth recovery\n[Service]\nType=oneshot\n{common}ExecStart=/usr/bin/python3 -m awled.auth\nTimeoutStartSec=45\n'
    result['awled-auth.timer']=MARKER+f'[Unit]\nDescription=Autodarts WLED auth timer\n[Timer]\nOnBootSec=120\nOnUnitInactiveSec={c["auth_interval"]}\nAccuracySec=5\n[Install]\nWantedBy=timers.target\n'
    return result

def write_units(c):
    UNITDIR.mkdir(parents=True,exist_ok=True)
    for name,content in units(c).items():
        p=UNITDIR/name
        if p.exists() and not p.read_text().startswith(MARKER): raise RuntimeError(f'Onbekende unit: {name}')
    for name,content in units(c).items():
        p=UNITDIR/name; tmp=p.with_suffix('.tmp'); tmp.write_text(content); os.replace(tmp,p)
    ctl('daemon-reload')

def switch(target):
    temp=ROOT/'current.new'
    temp.unlink(missing_ok=True); temp.symlink_to(target,target_is_directory=True)
    os.replace(temp,ROOT/'current')

def create_launcher():
    bindir=Path.home()/'.local/bin'; bindir.mkdir(parents=True,exist_ok=True)
    launcher=bindir/'autodarts-wled'
    if launcher.exists() and MARKER not in launcher.read_text(): raise RuntimeError('Bestaand commando wordt niet overschreven')
    launcher.write_text(f'#!/bin/sh\n{MARKER}cd "{ROOT}/current"\nexec /usr/bin/python3 -m awled.cli "$@"\n')
    launcher.chmod(0o700)

def download(asset,destination,arch,repo,tag):
    url=asset['url']; digest=asset['sha256']
    prefix=f'https://github.com/{repo}/releases/download/{tag}/'
    if not url.startswith(prefix) or not re.fullmatch('[a-f0-9]{64}',digest): raise ValueError('Ongeldig releasemanifest')
    class Redirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self,req,fp,code,msg,headers,newurl):
            from urllib.parse import urlparse
            u=urlparse(newurl)
            if u.scheme!='https' or u.hostname not in ('github.com','release-assets.githubusercontent.com','objects.githubusercontent.com'):
                raise ValueError('Niet-officiele downloadredirect')
            return super().redirect_request(req,fp,code,msg,headers,newurl)
    h=hashlib.sha256(); size=0
    opener=urllib.request.build_opener(Redirect())
    with opener.open(url,timeout=60) as response, destination.open('wb') as out:
        while chunk:=response.read(1024*1024):
            size+=len(chunk)
            if size>250*1024*1024: raise ValueError('Binary te groot')
            h.update(chunk); out.write(chunk)
    if h.hexdigest()!=digest: raise ValueError('SHA256 wijkt af; installatie afgebroken')
    if arch is None:
        value=json.loads(destination.read_text(encoding='utf-8-sig'))
        if not isinstance(value,dict) or not value: raise ValueError('Ongeldig upstreammanifest')
        destination.chmod(0o600)
        return
    with destination.open('rb') as f: header=f.read(20)
    machine={'arm64':183,'amd64':62}[arch]
    if header[:6]!=b'\x7fELF\x02\x01' or int.from_bytes(header[18:20],'little')!=machine:
        raise ValueError('Binary heeft niet de verwachte Linux-architectuur')
    destination.chmod(0o700)

def install(source,download_ok=False):
    arch=supported()
    import aiohttp, requests  # dependency preflight before modifications
    source=source.resolve()
    with locked():
        current=ROOT/'current'; old=current.resolve() if current.exists() else None
        if old is None: conflict_check()
        c=load(); validate(c)
        launcher=Path.home()/'.local/bin/autodarts-wled'
        if launcher.exists() and MARKER not in launcher.read_text(): raise RuntimeError('Bestaand commando wordt niet overschreven')
        for name in units(c):
            p=UNITDIR/name
            if p.exists() and not p.read_text().startswith(MARKER): raise RuntimeError(f'Onbekende unit: {name}')
        manifest=json.loads((source/'upstream.lock.json').read_text())
        # A content fingerprint makes an identical reinstall a no-op.
        h=hashlib.sha256()
        files=sorted(p for p in source.rglob('*') if p.is_file() and '.git' not in p.parts and '__pycache__' not in p.parts and p.suffix!='.pyc')
        for p in files: h.update(str(p.relative_to(source)).encode()); h.update(p.read_bytes())
        fingerprint=h.hexdigest()
        release=ROOT/'releases'/fingerprint[:20]
        if old and (old/'source.digest').exists() and (old/'source.digest').read_text()==fingerprint and (old/'complete').exists():
            write_units(c); create_launcher()
            print('Deze versie is al geinstalleerd; instellingen behouden.'); return
        if release.exists():
            # Keep earlier rollback targets; a reapplied release gets a new attempt directory.
            release=release.with_name(release.name+'-'+uuid.uuid4().hex[:8])
        if not download_ok: raise RuntimeError('Lees docs/UPSTREAM.md; herhaal met --download-official om de vastgezette binaries rechtstreeks op te halen')
        stage=ROOT/'releases'/('stage-'+uuid.uuid4().hex); stage.mkdir(parents=True)
        try:
            for p in files:
                dest=stage/p.relative_to(source); dest.parent.mkdir(parents=True,exist_ok=True); shutil.copyfile(p,dest)
            (stage/'bin').mkdir()
            for name,item in manifest['components'].items():
                component=stage/'bin'/name; component.mkdir()
                executable=component/(name+('-arm64' if arch=='arm64' else ''))
                download(item['assets'][arch],executable,arch,item['repo'],item['tag'])
                if 'manifests' in item:
                    download(item['manifests'][arch],component/'manifest.sig.json',None,item['repo'],item['tag'])
                result=run('ldd',str(executable),capture_output=True,text=True,check=False)
                if 'not found' in result.stdout+result.stderr:
                    raise RuntimeError(f'{name}: ontbrekende systeembibliotheken; voer install.sh --deps uit')
            # Backup belongs to this release: rollback returns the prior settings.
            save(c,stage/'previous-config.json')
            (stage/'source.digest').write_text(fingerprint)
            (stage/'complete').write_text('verified\n')
            if release.exists(): raise RuntimeError('Releasepad bestaat onverwacht; behoud bestaande bestanden')
            stage.rename(release)
        except BaseException:
            shutil.rmtree(stage,ignore_errors=True); raise
        before={p.name:p.read_bytes() for p in UNITDIR.glob('awled-*') if p.is_file()}
        previous=(ROOT/'previous').read_bytes() if (ROOT/'previous').exists() else None
        active=[u for u in UNITS if ctl('is-active','--quiet',u,check=False).returncode==0] if old else []
        try:
            if old: ctl('stop',*UNITS,'awled-auth.service')
            switch(release); save(c); write_units(c)
            create_launcher()
            for folder in ('media','media-shared'): (ROOT/folder).mkdir(exist_ok=True)
            if old:
                (ROOT/'previous').write_text(str(old))
                if active: ctl('start',*active)
        except BaseException:
            ctl('stop',*UNITS,'awled-auth.service',check=False)
            if old: switch(old)
            else: current.unlink(missing_ok=True)
            for name in units(c):
                p=UNITDIR/name
                if name in before: p.write_bytes(before[name])
                elif p.exists() and p.read_text().startswith(MARKER): p.unlink()
            ctl('daemon-reload')
            if previous is None: (ROOT/'previous').unlink(missing_ok=True)
            else: (ROOT/'previous').write_bytes(previous)
            shutil.rmtree(release)
            if old and active: ctl('start',*active)
            raise
        print('Geinstalleerd. Start ~/.local/bin/autodarts-wled voor setup en activatie.')

def start():
    from .media import require_media
    c=load(ready=True); require_media(); write_units(c)
    ctl('enable',*UNITS); ctl('restart',*UNITS)

def rollback():
    with locked():
        old=Path((ROOT/'previous').read_text()).resolve()
        if old.parent!=ROOT/'releases' or not (old/'complete').exists(): raise RuntimeError('Geen geldige vorige release')
        current=(ROOT/'current').resolve(); c=load(current/'previous-config.json'); present=load()
        active=[u for u in UNITS if ctl('is-active','--quiet',u,check=False).returncode==0]
        ctl('stop',*UNITS,'awled-auth.service')
        try:
            switch(old); save(c); write_units(c)
            if active: ctl('start',*active)
        except BaseException:
            ctl('stop',*UNITS,'awled-auth.service',check=False)
            switch(current); save(present); write_units(present)
            if active: ctl('start',*active)
            raise
        (ROOT/'previous').unlink()

def poweroff_unit():
    import pwd
    user=pwd.getpwuid(os.getuid()).pw_name
    if not re.fullmatch('[a-zA-Z0-9_-]+',user): raise ValueError('Ongeldige gebruikersnaam')
    return MARKER+f'''[Unit]
Description=Autodarts WLED shutdown
After=network.target NetworkManager.service
Before=user@{os.getuid()}.service
[Service]
Type=oneshot
RemainAfterExit=yes
User={user}
WorkingDirectory={ROOT}/current
ExecStart=/bin/true
ExecStop=/usr/bin/python3 -m awled.runtime off
TimeoutStopSec=10
[Install]
WantedBy=multi-user.target
'''

def enable_boot():
    load(ready=True)
    target=POWEROFF_PATH
    if target.exists() and target.read_text()!=poweroff_unit(): raise RuntimeError('Bestaande poweroff-unit wijkt af')
    with tempfile.NamedTemporaryFile(mode='w') as f:
        f.write(poweroff_unit()); f.flush()
        run('sudo','install','-m','644',f.name,str(target))
    run('sudo','systemctl','daemon-reload'); run('sudo','systemctl','enable','--now',target.name)
    run('sudo','loginctl','enable-linger',str(os.getuid()))
    print('Opstart zonder login en shutdown ingeschakeld. Linger wordt bij uninstall behouden (mogelijk gedeeld).')

def uninstall():
    with locked():
        # Inspect ownership before stopping anything. No valid config is required.
        owned=[]
        for name in [*UNITS,'awled-auth.service']:
            p=UNITDIR/name
            if p.is_symlink(): raise RuntimeError(f'Onbekende unit-symlink: {name}; niets gewijzigd')
            if p.exists():
                if not p.read_text().startswith(MARKER): raise RuntimeError(f'Onbekende unit: {name}; niets gewijzigd')
                owned.append(name)
        p=Path.home()/'.local/bin/autodarts-wled'
        if p.is_symlink() or (p.exists() and MARKER not in p.read_text()):
            raise RuntimeError('Onbekend menucommando; niets gewijzigd')
        target=POWEROFF_PATH
        if target.is_symlink(): raise RuntimeError('Onbekende poweroff-symlink; niets gewijzigd')
        if target.exists():
            if target.read_text()!=poweroff_unit(): raise RuntimeError('Onbekende poweroff-unit; niets verwijderd')
        if owned:
            ctl('stop',*owned)
            enabled=[name for name in UNITS if name in owned]
            if enabled: ctl('disable',*enabled)
        if target.exists():
            run('sudo','systemctl','disable','--now',target.name)
            run('sudo','rm','--',str(target)); run('sudo','systemctl','daemon-reload')
        for name in owned: (UNITDIR/name).unlink()
        ctl('daemon-reload')
        p=Path.home()/'.local/bin/autodarts-wled'
        if p.exists(): p.unlink()
        print('Services verwijderd. Configuratie, releases en tokens behouden voor herstel.')

def main():
    supported(); action=sys.argv[1]
    if action=='install': install(Path(__file__).resolve().parents[1], '--download-official' in sys.argv)
    elif action=='rollback': rollback()
    elif action=='uninstall': uninstall()
    else: raise ValueError('Onbekende actie')

if __name__=='__main__': main()
