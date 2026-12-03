"""Linux lifecycle adapter. Only DartGlow's own units, launcher and folders are managed."""
import hashlib
import json
import os
from pathlib import Path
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
from .config import ROOT, CONFIG, LEGACY_ROOT, LEGACY_CONFIG_DIR, load, save, validate, write_raw
from .system import locked  # one change at a time, shared with the web app

CALLER_UNIT='dartglow-caller.service'
LIGHTS_UNIT='dartglow-lights.service'   # status colors, effects and boot animation (dartglow.proxy)
SIGNIN_UNIT='dartglow-signin.service'   # Autodarts sign-in recovery (dartglow.auth)
SIGNIN_TIMER='dartglow-signin.timer'
UNITS=[CALLER_UNIT,LIGHTS_UNIT,SIGNIN_TIMER]
# The web app is not part of the light services: it keeps running while lights are stopped.
WEB_UNIT='dartglow-web.service'
UNITDIR=Path.home()/'.config/systemd/user'
POWEROFF_PATH=Path('/etc/systemd/system/dartglow-poweroff.service')
MARKER='# Managed by DartGlow\n'

# Names before the rename to DartGlow. Kept to move existing installations, to uninstall them and
# to roll back to a release that still uses them.
LEGACY_NAMES={'awled-caller.service':CALLER_UNIT,'awled-proxy.service':LIGHTS_UNIT,
              'awled-auth.timer':SIGNIN_TIMER,'awled-auth.service':SIGNIN_UNIT,'awled-web.service':WEB_UNIT}
# Darts-WLED ran as this service until DartGlow played the effects itself.
LEGACY_EFFECTS_UNIT='awled-effects.service'
LEGACY_POWEROFF_PATH=Path('/etc/systemd/system/awled-poweroff.service')
LEGACY_MARKER='# Managed by autodarts-wled integration manager\n'

def owned(text):
    return text.startswith(MARKER) or text.startswith(LEGACY_MARKER)

def launcher_path(legacy=False):
    return Path.home()/'.local/bin'/('autodarts-wled' if legacy else 'dartglow')

def legacy_unit(name):
    """The pre-rename name of a unit (for rollback to an older release)."""
    return next((old for old,new in LEGACY_NAMES.items() if new==name),name)

def run(*args,check=True,**kw): return subprocess.run(list(args),check=check,**kw)
def ctl(*args,**kw): return run('systemctl','--user',*args,**kw)

def supported():
    if sys.platform!='linux': raise RuntimeError('Linux only; Windows is not supported yet')
    if os.geteuid()==0: raise RuntimeError('Run as a regular user, not as root')
    from . import platforms
    arch=platforms.detect()['arch']  # the supported distributions are listed in platforms.py
    platforms.check_python()
    if not Path('/run/systemd/system').exists(): raise RuntimeError('DartGlow needs systemd, which this system does not run')
    if not shutil.which('loginctl'): raise RuntimeError('loginctl (systemd-logind) is missing')
    if not re.fullmatch(r'/[A-Za-z0-9_./-]+',str(Path.home())):
        raise RuntimeError('Home path contains characters unsupported by this service generator')
    ctl('show-environment',stdout=subprocess.DEVNULL)
    return arch

def migrate_home():
    """Move the pre-rename folders to their DartGlow names, leaving a link at each old name so
    older releases (rollback) and an older shutdown unit keep finding everything."""
    moved=False
    for old,new in ((LEGACY_ROOT,ROOT),(LEGACY_CONFIG_DIR,CONFIG.parent)):
        if old.is_symlink() or not old.is_dir(): continue
        if new.exists():
            if new.is_dir() and not any(new.iterdir()): new.rmdir()
            else: raise RuntimeError(f'Both {old} and {new} exist; nothing moved. See docs/OPERATIONS.md.')
        new.parent.mkdir(parents=True,exist_ok=True)
        os.rename(old,new)
        old.symlink_to(new,target_is_directory=True)
        moved=True
    # Absolute paths written before the move point into the old folder.
    prefix=str(LEGACY_ROOT)+'/'
    current=ROOT/'current'
    if current.is_symlink() and os.readlink(current).startswith(prefix):
        switch(ROOT/os.readlink(current)[len(prefix):])
    previous=ROOT/'previous'
    if previous.is_file() and previous.read_text().strip().startswith(prefix):
        previous.write_text(str(ROOT/previous.read_text().strip()[len(prefix):]))
    if moved: print('Folders renamed to DartGlow; the old names now link to them.',flush=True)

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

def package_of(release):
    """The Python package a release runs: dartglow, or awled for releases up to 0.9.0."""
    return 'dartglow' if (release/'dartglow'/'linux.py').exists() else 'awled'

def units(c,legacy_effects=False,legacy_names=False,package='dartglow'):
    """Unit files by name. legacy_names writes the pre-rename names (and marker) for rolling back
    to an older release; legacy_effects adds that release's Darts-WLED service; package is the
    Python package that release runs (see package_of)."""
    name=legacy_unit if legacy_names else (lambda n:n)
    marker=LEGACY_MARKER if legacy_names else MARKER
    current=ROOT/'current'
    common=f'WorkingDirectory={current}\nEnvironment=PYTHONUNBUFFERED=1\nUMask=0077\nNoNewPrivileges=yes\nTimeoutStopSec=10\n'
    result={}
    services=[(CALLER_UNIT,'caller','runtime caller'),(LIGHTS_UNIT,'lights','proxy')]
    for unit,label,module in services:
        result[name(unit)]=marker+f'[Unit]\nDescription=DartGlow {label}\nStartLimitIntervalSec=0\n\n[Service]\n{common}ExecStart=/usr/bin/python3 -m {package}.{module}\nRestart=always\nRestartSec=10\n\n[Install]\nWantedBy=default.target\n'
    if legacy_effects:
        deps=f'{name(CALLER_UNIT)} {name(LIGHTS_UNIT)}'
        result[LEGACY_EFFECTS_UNIT]=marker+f'[Unit]\nDescription=DartGlow effects (Darts-WLED)\nWants={deps}\nAfter={deps}\nStartLimitIntervalSec=0\n\n[Service]\n{common}ExecStart=/usr/bin/python3 -m {package}.runtime effects\nRestart=always\nRestartSec=10\n\n[Install]\nWantedBy=default.target\n'
    result[name(SIGNIN_UNIT)]=marker+f'[Unit]\nDescription=DartGlow sign-in recovery\n[Service]\nType=oneshot\n{common}ExecStart=/usr/bin/python3 -m {package}.auth\nTimeoutStartSec=45\n'
    result[name(WEB_UNIT)]=marker+f'[Unit]\nDescription=DartGlow web app\nStartLimitIntervalSec=0\n\n[Service]\n{common}ExecStart=/usr/bin/python3 -m {package}.web\nRestart=always\nRestartSec=5\n\n[Install]\nWantedBy=default.target\n'
    result[name(SIGNIN_TIMER)]=marker+f'[Unit]\nDescription=DartGlow sign-in check timer\n[Timer]\nOnBootSec=120\nOnUnitInactiveSec={c["auth_interval"]}\nAccuracySec=5\n[Install]\nWantedBy=timers.target\n'
    return result

def all_unit_names():
    return [*UNITS,SIGNIN_UNIT,WEB_UNIT,*LEGACY_NAMES,LEGACY_EFFECTS_UNIT]

def write_units(c,legacy_effects=False,legacy_names=False,package='dartglow'):
    UNITDIR.mkdir(parents=True,exist_ok=True)
    wanted=units(c,legacy_effects,legacy_names,package)
    for name,content in wanted.items():
        p=UNITDIR/name
        if p.exists() and not owned(p.read_text()): raise RuntimeError(f'Unknown unit: {name}')
    for name,content in wanted.items():
        p=UNITDIR/name; tmp=p.with_suffix('.tmp'); tmp.write_text(content); os.replace(tmp,p)
    retire([n for n in all_unit_names() if n not in wanted])
    ctl('daemon-reload')

def retire(names):
    """Stop, disable and remove our own unit files with these names (other names, renamed units or
    the Darts-WLED service of older releases). Files that are not ours are left alone."""
    for name in names:
        p=UNITDIR/name
        if p.is_symlink() or not p.exists() or not owned(p.read_text()): continue
        ctl('disable','--now',name,check=False)
        p.unlink()
        if name==LEGACY_EFFECTS_UNIT: print('Darts-WLED service removed; DartGlow plays the effects itself.',flush=True)

def light_state():
    """(active, enabled) light units as DartGlow names, also when they still run under old names."""
    active,enabled=set(),set()
    for unit in UNITS:
        for name in (unit,legacy_unit(unit)):
            if ctl('is-active','--quiet',name,check=False).returncode==0: active.add(unit)
            if ctl('is-enabled','--quiet',name,check=False).returncode==0: enabled.add(unit)
    return [u for u in UNITS if u in active],[u for u in UNITS if u in enabled]

def switch(target):
    temp=ROOT/'current.new'
    temp.unlink(missing_ok=True); temp.symlink_to(target,target_is_directory=True)
    os.replace(temp,ROOT/'current')

def launcher_owned(path):
    return not path.is_symlink() and path.exists() and (MARKER in path.read_text() or LEGACY_MARKER in path.read_text())

def create_launcher(legacy=False,package='dartglow'):
    """The menu command: dartglow (or autodarts-wled for an older release); the other one is removed."""
    launcher,other=launcher_path(legacy),launcher_path(not legacy)
    launcher.parent.mkdir(parents=True,exist_ok=True)
    if launcher.exists() and not launcher_owned(launcher): raise RuntimeError('Existing command will not be overwritten')
    marker=LEGACY_MARKER if legacy else MARKER
    launcher.write_text(f'#!/bin/sh\n{marker}cd "{ROOT}/current"\nexec /usr/bin/python3 -m {package}.cli "$@"\n')
    launcher.chmod(0o700)
    if launcher_owned(other): other.unlink()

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
    with destination.open('rb') as f: header=f.read(4096)
    if arch=='windows-amd64':
        pe=int.from_bytes(header[60:64],'little')
        if header[:2]!=b'MZ' or header[pe:pe+4]!=b'PE\0\0' or int.from_bytes(header[pe+4:pe+6],'little')!=0x8664:
            raise ValueError('Program does not match the expected Windows architecture')
        return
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

def source_files(source):
    """The files a release consists of, and their content fingerprint (an identical reinstall is
    then a no-op)."""
    h=hashlib.sha256()
    files=sorted(p for p in source.rglob('*') if p.is_file() and '.git' not in p.parts and '__pycache__' not in p.parts and p.suffix!='.pyc')
    for p in files: h.update(p.relative_to(source).as_posix().encode()); h.update(p.read_bytes())
    return files,h.hexdigest()

def install(source,download_ok=False):
    arch=supported()
    import aiohttp, requests  # dependency preflight before modifications
    source=source.resolve()
    migrate_home()
    with locked():
        current=ROOT/'current'; old=current.resolve() if current.exists() else None
        if old is None: conflict_check()
        c=load(); validate(c)
        for launcher in (launcher_path(),launcher_path(True)):
            if launcher.exists() and not launcher_owned(launcher): raise RuntimeError('Existing command will not be overwritten')
        for name in units(c):
            p=UNITDIR/name
            if p.exists() and not owned(p.read_text()): raise RuntimeError(f'Unknown unit: {name}')
        manifest=json.loads((source/'upstream.lock.json').read_text())
        files,fingerprint=source_files(source)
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
        before={p.name:p.read_bytes() for p in UNITDIR.iterdir() if p.name in all_unit_names() and p.is_file()} if UNITDIR.exists() else {}
        previous=(ROOT/'previous').read_bytes() if (ROOT/'previous').exists() else None
        running=[n for n in all_unit_names() if ctl('is-active','--quiet',n,check=False).returncode==0] if old else []
        active,enabled=light_state() if old else ([],[])
        try:
            if old: ctl('stop',*UNITS,SIGNIN_UNIT,check=False)  # new names may not exist yet
            switch(release); save(c); write_units(c)  # also retires units under their old names
            create_launcher()
            for folder in ('media','media-shared'): (ROOT/folder).mkdir(exist_ok=True)
            if old:
                (ROOT/'previous').write_text(str(old))
                if enabled: ctl('enable',*enabled)
                if active: ctl('start',*active)
        except BaseException:
            ctl('stop',*UNITS,SIGNIN_UNIT,check=False)
            if old: switch(old)
            else: current.unlink(missing_ok=True)
            for name in all_unit_names():
                p=UNITDIR/name
                if name in before: p.write_bytes(before[name])
                elif p.exists() and owned(p.read_text()): p.unlink()
            ctl('daemon-reload')
            if previous is None: (ROOT/'previous').unlink(missing_ok=True)
            else: (ROOT/'previous').write_bytes(previous)
            shutil.rmtree(release)
            if old and running: ctl('start',*running,check=False)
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
        print('\n  Sign in with the password you chose. Forgot it? Run: ~/.local/bin/dartglow reset-password')
    print('\n  Show this again any time with: ~/.local/bin/dartglow web\n')

def linger_enabled():
    r=run('loginctl','show-user',str(os.getuid()),'-p','Linger','--value',capture_output=True,text=True,check=False)
    return r.stdout.strip()=='yes'

def ensure_boot():
    """Start at boot without login, and switch WLED off on shutdown. Asks sudo only when needed."""
    try:
        current=POWEROFF_PATH.exists() and POWEROFF_PATH.read_text()==poweroff_unit()
        if linger_enabled() and current and not LEGACY_POWEROFF_PATH.exists(): return
        print('Enabling start at boot (no login needed) and lights-off at shutdown; sudo may ask your password.')
        enable_boot()
    except (OSError,RuntimeError,ValueError,subprocess.CalledProcessError) as e:
        print('Note: automatic start at boot is not enabled yet ('+str(e)+'). Choose 6 in ~/.local/bin/dartglow to retry.')

def start():
    c=load(ready=True)
    write_units(c)
    ctl('enable',*UNITS); ctl('restart',*UNITS)

def rollback():
    migrate_home()
    with locked():
        old=Path((ROOT/'previous').read_text()).resolve()
        if old.parent!=ROOT/'releases' or not (old/'complete').exists(): raise RuntimeError('No valid previous release')
        current=(ROOT/'current').resolve(); backup=current/'previous-config.json'
        c=load(backup); raw=backup.read_bytes(); present=load()  # load() only validates
        # Releases from before DartGlow's own effects still need their Darts-WLED service.
        try: old_engine=json.loads(raw).get('effects_engine','darts-wled')
        except ValueError: old_engine='darts-wled'
        legacy=(old/'bin'/'darts-wled').is_dir() and old_engine!='dartglow'
        # Releases up to 0.9.0 run the package awled; releases from before the rename to DartGlow
        # also use the old unit and command names.
        package=package_of(old)
        code=old/package/'linux.py'
        old_names=not code.exists() or 'dartglow-caller' not in code.read_text()
        named=legacy_unit if old_names else (lambda n:n)
        active,enabled=light_state()
        ctl('stop',*UNITS,SIGNIN_UNIT,check=False)
        try:
            switch(old); write_raw(raw); write_units(c,legacy,old_names,package); create_launcher(old_names,package)
            extra=[LEGACY_EFFECTS_UNIT] if legacy else []
            if enabled: ctl('enable',*map(named,enabled),*extra)
            if active: ctl('start',*map(named,active),*extra)
            ctl('restart',named(WEB_UNIT),check=False)
        except BaseException:
            ctl('stop',*map(named,UNITS),named(SIGNIN_UNIT),check=False)
            switch(current); save(present); write_units(present); create_launcher()
            if active: ctl('start',*active)
            ctl('restart',WEB_UNIT,check=False)
            raise
        (ROOT/'previous').unlink()

def poweroff_unit(old=False):
    """The system unit that switches the lights off at shutdown. Install and uninstall compare its
    text with the installed one; old=True is the text releases up to 0.9.0 installed. The pre-rename
    awled-poweroff.service is replaced by enable_boot() (needs sudo, so only from a terminal).

    ExecStop tries both package names, so the lights also go off while the active release is an
    older one (after a rollback) or the unit is still the old text (after an update from the web
    app, which cannot use sudo)."""
    import pwd
    user=pwd.getpwuid(os.getuid()).pw_name
    if not re.fullmatch('[a-zA-Z0-9_-]+',user): raise ValueError('Invalid username')
    stop=('ExecStop=/usr/bin/python3 -m awled.runtime off' if old else
          "ExecStop=/bin/sh -c '/usr/bin/python3 -m dartglow.runtime off || /usr/bin/python3 -m awled.runtime off'")
    return MARKER+f'''[Unit]
Description=DartGlow lights off at shutdown
After=network.target NetworkManager.service
Before=user@{os.getuid()}.service
[Service]
Type=oneshot
RemainAfterExit=yes
User={user}
WorkingDirectory={ROOT}/current
ExecStart=/bin/true
{stop}
TimeoutStopSec=10
[Install]
WantedBy=multi-user.target
'''

def enable_boot():
    target=POWEROFF_PATH
    if target.exists() and target.read_text() not in (poweroff_unit(),poweroff_unit(old=True)):
        raise RuntimeError('Existing poweroff unit differs')
    with tempfile.NamedTemporaryFile(mode='w') as f:
        f.write(poweroff_unit()); f.flush()
        run('sudo','install','-m','644',f.name,str(target))
    run('sudo','systemctl','daemon-reload'); run('sudo','systemctl','enable','--now',target.name)
    legacy=LEGACY_POWEROFF_PATH
    if legacy.exists() and not legacy.is_symlink() and owned(legacy.read_text()):
        # Disable without stopping: stopping would switch the lights off now.
        run('sudo','systemctl','disable',legacy.name); run('sudo','rm','--',str(legacy))
        run('sudo','systemctl','daemon-reload')
    run('sudo','loginctl','enable-linger',str(os.getuid()))
    print('Startup without login and shutdown enabled. Uninstall preserves linger because other services may use it.')

def uninstall():
    migrate_home()
    with locked():
        # Inspect ownership before stopping anything. No valid config is required.
        mine=[]
        for name in all_unit_names():
            p=UNITDIR/name
            if p.is_symlink(): raise RuntimeError(f'Unknown unit symlink: {name}; nothing changed')
            if p.exists():
                if not owned(p.read_text()): raise RuntimeError(f'Unknown unit: {name}; nothing changed')
                mine.append(name)
        for p in (launcher_path(),launcher_path(True)):
            if p.is_symlink() or (p.exists() and not launcher_owned(p)):
                raise RuntimeError('Unknown menu command; nothing changed')
        targets=[]
        for target in (POWEROFF_PATH,LEGACY_POWEROFF_PATH):
            if target.is_symlink(): raise RuntimeError('Unknown poweroff symlink; nothing changed')
            if target.exists():
                if target==POWEROFF_PATH and target.read_text() not in (poweroff_unit(),poweroff_unit(old=True)):
                    raise RuntimeError('Unknown poweroff unit; nothing removed')
                if target==LEGACY_POWEROFF_PATH and not owned(target.read_text()): raise RuntimeError('Unknown poweroff unit; nothing removed')
                targets.append(target)
        if mine:
            ctl('stop',*mine)
            enabled=[name for name in mine if not name.endswith('signin.service') and name!='awled-auth.service']
            if enabled: ctl('disable',*enabled)
        for target in targets:
            run('sudo','systemctl','disable','--now',target.name)
            run('sudo','rm','--',str(target)); run('sudo','systemctl','daemon-reload')
        for name in mine: (UNITDIR/name).unlink()
        ctl('daemon-reload')
        for p in (launcher_path(),launcher_path(True)):
            if p.exists(): p.unlink()
        print('Services removed. Configuration, releases and tokens preserved for recovery.')

def main():
    try: supported()
    except RuntimeError as e: sys.exit('DartGlow cannot be installed here: '+str(e))
    action=sys.argv[1]
    if action=='install': install(Path(__file__).resolve().parents[1], '--download-official' in sys.argv)
    elif action=='rollback': rollback()
    elif action=='uninstall': uninstall()
    else: raise ValueError('Unknown action')

if __name__=='__main__': main()
