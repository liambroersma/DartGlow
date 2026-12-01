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
import time
import urllib.error
import urllib.request
import uuid
from .config import ROOT, CONFIG, load, save, validate, write_raw

UNITS=['awled-caller.service','awled-proxy.service','awled-auth.timer']
# Darts-WLED ran here until DartGlow played the effects itself. Kept only to retire it on update,
# to remove it on uninstall, and to restore it when rolling back to a release that still needs it.
LEGACY_EFFECTS_UNIT='awled-effects.service'

# The web app is not part of the light services: it keeps running while lights are stopped.
WEB_UNIT='awled-web.service'
UNITDIR=Path.home()/'.config/systemd/user'
POWEROFF_PATH=Path('/etc/systemd/system/awled-poweroff.service')
MARKER='# Managed by autodarts-wled integration manager\n'

def run(*args,check=True,**kw): return subprocess.run(list(args),check=check,**kw)
def ctl(*args,**kw): return run('systemctl','--user',*args,**kw)

def supported():
    if sys.platform!='linux': raise RuntimeError('Linux only; Windows is not supported yet')
    if os.geteuid()==0: raise RuntimeError('Run as a regular user, not as root')
    values=dict(line.split('=',1) for line in Path('/etc/os-release').read_text().splitlines() if '=' in line)
    if values.get('ID','').strip('"') not in ('debian','raspbian'):
        raise RuntimeError('Only Debian/Raspberry Pi OS is supported')
    if values.get('VERSION_ID','').strip('"') not in ('12','13'):
        raise RuntimeError('Only Debian/Raspberry Pi OS 12 and 13 are supported')
    arch={'aarch64':'arm64','x86_64':'amd64'}.get(platform.machine())
    if not arch: raise RuntimeError('Only arm64 and amd64 are supported')
    if not Path('/run/systemd/system').exists(): raise RuntimeError('Systemd is missing')
    if not re.fullmatch(r'/[A-Za-z0-9_./-]+',str(Path.home())):
        raise RuntimeError('Home path contains characters unsupported by this service generator')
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
            raise RuntimeError(f'Existing {name}.service detected; nothing overwritten. See the migration guide.')
    for name in ('darts-caller.service','darts-wled.service','wled-proxy.service','autodarts-wled-poweroff.service'):
        p=run('systemctl','show',name,'-p','LoadState','--value',capture_output=True,text=True,check=False)
        if p.stdout.strip()=='loaded': raise RuntimeError(f'Existing system service {name}; see the migration guide')
    for port in (8079,8088,8089):
        with socket.socket() as s:
            try: s.bind(('127.0.0.1',port))
            except OSError: raise RuntimeError(f'Port {port} is in use; nothing changed')

def units(c,legacy_effects=False):
    current=ROOT/'current'
    common=f'WorkingDirectory={current}\nEnvironment=PYTHONUNBUFFERED=1\nUMask=0077\nNoNewPrivileges=yes\nTimeoutStopSec=10\n'
    result={}
    services=[('caller','runtime caller'),('proxy','proxy')]
    if legacy_effects: services.append(('effects','runtime effects'))
    for name,module in services:
        after=''
        if name=='effects': after='Wants=awled-caller.service awled-proxy.service\nAfter=awled-caller.service awled-proxy.service\n'
        result[f'awled-{name}.service']=MARKER+f'[Unit]\nDescription=DartGlow {name}\n{after}StartLimitIntervalSec=0\n\n[Service]\n{common}ExecStart=/usr/bin/python3 -m awled.{module}\nRestart=always\nRestartSec=10\n\n[Install]\nWantedBy=default.target\n'
    result['awled-auth.service']=MARKER+f'[Unit]\nDescription=DartGlow sign-in recovery\n[Service]\nType=oneshot\n{common}ExecStart=/usr/bin/python3 -m awled.auth\nTimeoutStartSec=45\n'
    result[WEB_UNIT]=MARKER+f'[Unit]\nDescription=DartGlow web app\nStartLimitIntervalSec=0\n\n[Service]\n{common}ExecStart=/usr/bin/python3 -m awled.web\nRestart=always\nRestartSec=5\n\n[Install]\nWantedBy=default.target\n'
    result['awled-auth.timer']=MARKER+f'[Unit]\nDescription=DartGlow sign-in check timer\n[Timer]\nOnBootSec=120\nOnUnitInactiveSec={c["auth_interval"]}\nAccuracySec=5\n[Install]\nWantedBy=timers.target\n'
    return result

def write_units(c,legacy_effects=False):
    UNITDIR.mkdir(parents=True,exist_ok=True)
    wanted=units(c,legacy_effects)
    for name,content in wanted.items():
        p=UNITDIR/name
        if p.exists() and not p.read_text().startswith(MARKER): raise RuntimeError(f'Unknown unit: {name}')
    for name,content in wanted.items():
        p=UNITDIR/name; tmp=p.with_suffix('.tmp'); tmp.write_text(content); os.replace(tmp,p)
    if not legacy_effects: retire_legacy_effects()
    ctl('daemon-reload')

def retire_legacy_effects():
    """Stop and remove the Darts-WLED service of older releases (only our own unit file)."""
    p=UNITDIR/LEGACY_EFFECTS_UNIT
    if p.is_symlink() or not p.exists() or not p.read_text().startswith(MARKER): return
    ctl('disable','--now',LEGACY_EFFECTS_UNIT,check=False)
    p.unlink()
    print('Darts-WLED service removed; DartGlow plays the effects itself.',flush=True)

def switch(target):
    temp=ROOT/'current.new'
    temp.unlink(missing_ok=True); temp.symlink_to(target,target_is_directory=True)
    os.replace(temp,ROOT/'current')

def create_launcher():
    bindir=Path.home()/'.local/bin'; bindir.mkdir(parents=True,exist_ok=True)
    launcher=bindir/'autodarts-wled'
    if launcher.exists() and MARKER not in launcher.read_text(): raise RuntimeError('Existing command will not be overwritten')
    launcher.write_text(f'#!/bin/sh\n{MARKER}cd "{ROOT}/current"\nexec /usr/bin/python3 -m awled.cli "$@"\n')
    launcher.chmod(0o700)

def download(asset,destination,arch,repo,tag):
    url=asset['url']; digest=asset['sha256']
    prefix=f'https://github.com/{repo}/releases/download/{tag}/'
    if not url.startswith(prefix) or not re.fullmatch('[a-f0-9]{64}',digest): raise ValueError('Invalid release manifest')
    class Redirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self,req,fp,code,msg,headers,newurl):
            from urllib.parse import urlparse
            u=urlparse(newurl)
            if u.scheme!='https' or u.hostname not in ('github.com','release-assets.githubusercontent.com','objects.githubusercontent.com'):
                raise ValueError('Unofficial download redirect')
            return super().redirect_request(req,fp,code,msg,headers,newurl)
    opener=urllib.request.build_opener(Redirect())
    def attempt():
        h=hashlib.sha256(); size=0
        with opener.open(url,timeout=60) as response, destination.open('wb') as out:
            while chunk:=response.read(1024*1024):
                size+=len(chunk)
                if size>250*1024*1024: raise ValueError('Binary is too large')
                h.update(chunk); out.write(chunk)
        return h.hexdigest()
    # GitHub's temporary download links sometimes fail (for example HTTP 618 "jwt:expired");
    # a new request gets a new link. Hash and redirect checks are never retried.
    for tries in range(1,4):
        try:
            received=attempt(); break
        except urllib.error.HTTPError as e:
            if tries==3 or not (e.code>=500 or e.code in (408,429)): raise
            print(f'Download interrupted (HTTP {e.code}); retrying...',flush=True)
        except (urllib.error.URLError,TimeoutError,ConnectionError) as e:
            if tries==3: raise
            print(f'Download interrupted ({type(e).__name__}); retrying...',flush=True)
        time.sleep(3*tries)
    if received!=digest: raise ValueError('SHA256 mismatch; installation aborted')
    if arch is None:
        value=json.loads(destination.read_text(encoding='utf-8-sig'))
        if not isinstance(value,dict) or not value: raise ValueError('Invalid upstream manifest')
        destination.chmod(0o600)
        return
    with destination.open('rb') as f: header=f.read(20)
    machine={'arm64':183,'amd64':62}[arch]
    if header[:6]!=b'\x7fELF\x02\x01' or int.from_bytes(header[18:20],'little')!=machine:
        raise ValueError('Binary does not match the expected Linux architecture')
    destination.chmod(0o700)

def sha256_file(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        while chunk:=f.read(1024*1024): h.update(chunk)
    return h.hexdigest()

def fetch(asset,destination,arch,repo,tag,previous=None):
    """Reuse the running release's copy when it matches the pinned SHA256, otherwise download."""
    digest=asset.get('sha256','')
    if (previous is not None and re.fullmatch('[a-f0-9]{64}',digest) and previous.is_file()
            and not previous.is_symlink() and sha256_file(previous)==digest):
        shutil.copyfile(previous,destination)
        destination.chmod(0o700 if arch else 0o600)
        return 'reused'
    download(asset,destination,arch,repo,tag)
    return 'downloaded'

def install(source,download_ok=False):
    arch=supported()
    import aiohttp, requests  # dependency preflight before modifications
    source=source.resolve()
    with locked():
        current=ROOT/'current'; old=current.resolve() if current.exists() else None
        if old is None: conflict_check()
        c=load(); validate(c)
        launcher=Path.home()/'.local/bin/autodarts-wled'
        if launcher.exists() and MARKER not in launcher.read_text(): raise RuntimeError('Existing command will not be overwritten')
        for name in units(c):
            p=UNITDIR/name
            if p.exists() and not p.read_text().startswith(MARKER): raise RuntimeError(f'Unknown unit: {name}')
        manifest=json.loads((source/'upstream.lock.json').read_text())
        # A content fingerprint makes an identical reinstall a no-op.
        h=hashlib.sha256()
        files=sorted(p for p in source.rglob('*') if p.is_file() and '.git' not in p.parts and '__pycache__' not in p.parts and p.suffix!='.pyc')
        for p in files: h.update(str(p.relative_to(source)).encode()); h.update(p.read_bytes())
        fingerprint=h.hexdigest()
        release=ROOT/'releases'/fingerprint[:20]
        if old and (old/'source.digest').exists() and (old/'source.digest').read_text()==fingerprint and (old/'complete').exists():
            write_units(c); create_launcher(); start_web(); ensure_boot()
            record_source(source)
            print('This version is already installed; settings preserved.'); welcome(); return
        if release.exists():
            # Keep earlier rollback targets; a reapplied release gets a new attempt directory.
            release=release.with_name(release.name+'-'+uuid.uuid4().hex[:8])
        if not download_ok: raise RuntimeError('Read docs/UPSTREAM.md; retry with --download-official to fetch pinned binaries directly from upstream')
        stage=ROOT/'releases'/('stage-'+uuid.uuid4().hex); stage.mkdir(parents=True)
        try:
            for p in files:
                dest=stage/p.relative_to(source); dest.parent.mkdir(parents=True,exist_ok=True); shutil.copyfile(p,dest)
            (stage/'bin').mkdir()
            for name,item in manifest['components'].items():
                component=stage/'bin'/name; component.mkdir()
                executable=component/(name+('-arm64' if arch=='arm64' else ''))
                before=old/'bin'/name if old else None
                how=fetch(item['assets'][arch],executable,arch,item['repo'],item['tag'],before/executable.name if before else None)
                if 'manifests' in item:
                    fetch(item['manifests'][arch],component/'manifest.sig.json',None,item['repo'],item['tag'],before/'manifest.sig.json' if before else None)
                print(f'{name}: {"verified copy of the installed version" if how=="reused" else "downloaded and verified"}',flush=True)
                result=run('ldd',str(executable),capture_output=True,text=True,check=False)
                if 'not found' in result.stdout+result.stderr:
                    raise RuntimeError(f'{name}: missing system libraries; run install.sh --deps')
            # Backup belongs to this release: rollback returns the prior settings byte for byte,
            # so an older release never sees settings keys it does not know.
            if CONFIG.exists(): write_raw(CONFIG.read_bytes(),stage/'previous-config.json')
            else: save(c,stage/'previous-config.json')
            (stage/'source.digest').write_text(fingerprint)
            (stage/'complete').write_text('verified\n')
            if release.exists(): raise RuntimeError('Release path unexpectedly exists; preserving existing files')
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
        record_source(source); start_web(); ensure_boot(); welcome()

def record_source(source):
    """Remember the folder the installer ran from, so the web app can update from it later."""
    (ROOT/'source-path').write_text(str(source)+'\n')

def start_web():
    ctl('enable',WEB_UNIT,check=False)
    ctl('restart',WEB_UNIT,check=False)

def welcome():
    from .access import pairing_code
    from .discover import web_addresses
    addresses=web_addresses(8089)
    code=pairing_code()
    print('\n  DartGlow is ready.\n')
    print('  On your phone or computer (same network as this computer), open:')
    print('      '+addresses[0])
    if len(addresses)>1: print('  or  '+addresses[1])
    if code:
        print('\n  Your one-time pairing code:  '+code)
        print('  Enter it on that page and choose your own password. Do not share it.')
    else:
        print('\n  Sign in with the password you chose. Forgot it? Run: ~/.local/bin/autodarts-wled reset-password')
    print('\n  Show this again any time with: ~/.local/bin/autodarts-wled web\n')

def linger_enabled():
    r=run('loginctl','show-user',str(os.getuid()),'-p','Linger','--value',capture_output=True,text=True,check=False)
    return r.stdout.strip()=='yes'

def ensure_boot():
    """Start at boot without login, and switch WLED off on shutdown. Asks sudo only when needed."""
    try:
        current=POWEROFF_PATH.exists() and POWEROFF_PATH.read_text()==poweroff_unit()
        if linger_enabled() and current: return
        print('Enabling start at boot (no login needed) and lights-off at shutdown; sudo may ask your password.')
        enable_boot()
    except (OSError,RuntimeError,ValueError,subprocess.CalledProcessError) as e:
        print('Note: automatic start at boot is not enabled yet ('+str(e)+'). Choose 6 in ~/.local/bin/autodarts-wled to retry.')

def start():
    c=load(ready=True)
    write_units(c)
    ctl('enable',*UNITS); ctl('restart',*UNITS)

def rollback():
    with locked():
        old=Path((ROOT/'previous').read_text()).resolve()
        if old.parent!=ROOT/'releases' or not (old/'complete').exists(): raise RuntimeError('No valid previous release')
        current=(ROOT/'current').resolve(); backup=current/'previous-config.json'
        c=load(backup); raw=backup.read_bytes(); present=load()  # load() only validates
        # Releases from before DartGlow's own effects still need their Darts-WLED service.
        try: old_engine=json.loads(raw).get('effects_engine','darts-wled')
        except ValueError: old_engine='darts-wled'
        legacy=(old/'bin'/'darts-wled').is_dir() and old_engine!='dartglow'
        active=[u for u in UNITS if ctl('is-active','--quiet',u,check=False).returncode==0]
        ctl('stop',*UNITS,'awled-auth.service')
        try:
            switch(old); write_raw(raw); write_units(c,legacy)
            if active: ctl('start',*active,*([LEGACY_EFFECTS_UNIT] if legacy else []))
            ctl('restart',WEB_UNIT,check=False)
        except BaseException:
            ctl('stop',*UNITS,'awled-auth.service',check=False)
            switch(current); save(present); write_units(present)
            if active: ctl('start',*active)
            raise
        (ROOT/'previous').unlink()

def poweroff_unit():
    # Keep this text unchanged: install and uninstall compare it byte for byte with the installed
    # system unit, so a change would need sudo on update and block uninstall on older installations.
    import pwd
    user=pwd.getpwuid(os.getuid()).pw_name
    if not re.fullmatch('[a-zA-Z0-9_-]+',user): raise ValueError('Invalid username')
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
    target=POWEROFF_PATH
    if target.exists() and target.read_text()!=poweroff_unit(): raise RuntimeError('Existing poweroff unit differs')
    with tempfile.NamedTemporaryFile(mode='w') as f:
        f.write(poweroff_unit()); f.flush()
        run('sudo','install','-m','644',f.name,str(target))
    run('sudo','systemctl','daemon-reload'); run('sudo','systemctl','enable','--now',target.name)
    run('sudo','loginctl','enable-linger',str(os.getuid()))
    print('Startup without login and shutdown enabled. Uninstall preserves linger because other services may use it.')

def uninstall():
    with locked():
        # Inspect ownership before stopping anything. No valid config is required.
        owned=[]
        for name in [*UNITS,'awled-auth.service',WEB_UNIT,LEGACY_EFFECTS_UNIT]:
            p=UNITDIR/name
            if p.is_symlink(): raise RuntimeError(f'Unknown unit symlink: {name}; nothing changed')
            if p.exists():
                if not p.read_text().startswith(MARKER): raise RuntimeError(f'Unknown unit: {name}; nothing changed')
                owned.append(name)
        p=Path.home()/'.local/bin/autodarts-wled'
        if p.is_symlink() or (p.exists() and MARKER not in p.read_text()):
            raise RuntimeError('Unknown menu command; nothing changed')
        target=POWEROFF_PATH
        if target.is_symlink(): raise RuntimeError('Unknown poweroff symlink; nothing changed')
        if target.exists():
            if target.read_text()!=poweroff_unit(): raise RuntimeError('Unknown poweroff unit; nothing removed')
        if owned:
            ctl('stop',*owned)
            enabled=[name for name in [*UNITS,WEB_UNIT,LEGACY_EFFECTS_UNIT] if name in owned]
            if enabled: ctl('disable',*enabled)
        if target.exists():
            run('sudo','systemctl','disable','--now',target.name)
            run('sudo','rm','--',str(target)); run('sudo','systemctl','daemon-reload')
        for name in owned: (UNITDIR/name).unlink()
        ctl('daemon-reload')
        p=Path.home()/'.local/bin/autodarts-wled'
        if p.exists(): p.unlink()
        print('Services removed. Configuration, releases and tokens preserved for recovery.')

def main():
    supported(); action=sys.argv[1]
    if action=='install': install(Path(__file__).resolve().parents[1], '--download-official' in sys.argv)
    elif action=='rollback': rollback()
    elif action=='uninstall': uninstall()
    else: raise ValueError('Unknown action')

if __name__=='__main__': main()
