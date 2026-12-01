"""Explicit, reversible retirement of the original user integration; not Autodarts.

Run as the original Linux user. No credentials or application data are moved.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import time

HOME=Path.home()
UNITDIR=HOME/'.config/systemd/user'
SYSTEMDIR=Path('/etc/systemd/system')
NAMES=['darts-caller.service','wled-proxy.service','darts-wled.service',
       'darts-auth-watchdog.service','darts-auth-watchdog.timer']
POWER='autodarts-wled-poweroff.service'
STOP=['darts-auth-watchdog.timer','darts-auth-watchdog.service',
      'darts-wled.service','wled-proxy.service','darts-caller.service']

def command(*args,check=True):
    return subprocess.run(list(args),check=check,capture_output=True,text=True)

def ctl(system,*args,check=True):
    return command('systemctl',*(() if system else ('--user',)),*args,check=check)

def rootctl(*args):return command('sudo','systemctl',*args)

def state(system,name):
    active=ctl(system,'is-active',name,check=False).stdout.strip()
    enabled=ctl(system,'is-enabled',name,check=False).stdout.strip()
    if active not in ('active','inactive') or enabled not in ('enabled','disabled','static'):
        raise RuntimeError(f'{name}: onverwachte status {active}/{enabled}; niets wijzigen')
    return {'active':active=='active','enabled':enabled=='enabled'}

def paths():
    result=[]
    for name in NAMES:
        result.extend([(False,UNITDIR/name),(False,UNITDIR/(name+'.d'))])
    result.extend([(True,SYSTEMDIR/POWER),(True,SYSTEMDIR/(POWER+'.d'))])
    return result

def no_new_units():
    for name in ('awled-caller.service','awled-proxy.service','awled-effects.service',
                 'awled-auth.service','awled-auth.timer'):
        if (UNITDIR/name).exists() or (UNITDIR/name).is_symlink():
            raise RuntimeError('Nieuwe integratie is aanwezig. Voer eerst de nieuwe uninstall uit, daarna restore.')
    if (SYSTEMDIR/'awled-poweroff.service').exists():
        raise RuntimeError('Nieuwe shutdown-service aanwezig; voer eerst de nieuwe uninstall uit.')

def verify_backup(backup):
    archive=backup/'integratie.tar.gz'
    expected=(backup/'integratie.tar.gz.sha256').read_text().split()[0].lower()
    with archive.open('rb') as f:actual=hashlib.file_digest(f,'sha256').hexdigest()
    if actual!=expected:raise RuntimeError('Herstelarchief: SHA256 wijkt af')
    # Inspect member names without extracting credentials or filesystem paths.
    with tarfile.open(archive,'r:gz') as tar:
        names=set(tar.getnames())
        for path in [HOME/'darts-tools',HOME/'.config/darts-caller',UNITDIR,SYSTEMDIR/POWER]:
            if str(path).lstrip('/') not in names:
                raise RuntimeError('Herstelarchief mist een vereist onderdeel')

def save_state(folder,data):
    p=folder/'state.json';tmp=folder/'state.tmp'
    tmp.write_text(json.dumps(data,indent=2));tmp.chmod(0o600);os.replace(tmp,p)

def check_no_symlinks(path):
    if path.is_symlink() or (path.is_dir() and any(p.is_symlink() for p in path.rglob('*'))):
        raise RuntimeError('Symlink in legacy-unit/drop-in; eerst handmatig beoordelen: '+path.name)

def prepare(backup):
    verify_backup(backup);no_new_units()
    if ctl(False,'is-active','autodarts.service',check=False).stdout.strip()!='active':
        raise RuntimeError('Autodarts user-service is niet actief; eerst controleren')
    folder=backup/'legacy-services'
    if folder.exists():raise RuntimeError('Migratiemap bestaat al; gebruik status of restore, overschrijf niets')
    states={name:state(False,name) for name in NAMES}
    states[POWER]=state(True,POWER)
    for name in NAMES:
        actual=ctl(False,'show',name,'-p','FragmentPath','--value').stdout.strip()
        if actual!=str(UNITDIR/name):raise RuntimeError('Afwijkende unitlocatie: '+name)
    if ctl(True,'show',POWER,'-p','FragmentPath','--value').stdout.strip()!=str(SYSTEMDIR/POWER):
        raise RuntimeError('Afwijkende shutdown-unitlocatie')
    selected=[(system,p) for system,p in paths() if p.exists() or p.is_symlink()]
    for _,p in selected:check_no_symlinks(p)
    folder.mkdir(mode=0o700)
    for system,p in selected:
        dest=folder/('system' if system else 'user')/p.name
        dest.parent.mkdir(exist_ok=True,mode=0o700)
        if p.is_dir():shutil.copytree(p,dest)
        else:shutil.copy2(p,dest)
    data={'home':str(HOME),'phase':'prepared','states':states,
          'paths':[('system' if system else 'user',p.name) for system,p in selected]}
    save_state(folder,data)
    return folder,data

def restore(folder,data):
    no_new_units()
    if data['home']!=str(HOME):raise RuntimeError('Gebruik de oorspronkelijke installatiegebruiker')
    if set(data['states'])!=set([*NAMES,POWER]):raise RuntimeError('Ongeldig herstelmanifest')
    allowed={(('system' if s else 'user'),p.name):p for s,p in paths()}
    selected=[]
    for scope,name in data['paths']:
        dest=allowed[(scope,name)];src=folder/scope/name
        if not src.exists():raise RuntimeError('Herstelkopie ontbreekt: '+name)
        check_no_symlinks(src);check_no_symlinks(dest)
        # A partial retire can leave originals. Never replace changed files.
        if dest.exists():
            srcfiles=sorted(p.relative_to(src) for p in src.rglob('*') if p.is_file()) if src.is_dir() else [Path('.')]
            destfiles=sorted(p.relative_to(dest) for p in dest.rglob('*') if p.is_file()) if dest.is_dir() else [Path('.')]
            if src.is_dir()!=dest.is_dir() or srcfiles!=destfiles:raise RuntimeError('Bestaand bestand wijkt af: '+name)
            for rel in srcfiles:
                a=src/rel if src.is_dir() else src;b=dest/rel if dest.is_dir() else dest
                if a.read_bytes()!=b.read_bytes():raise RuntimeError('Bestaand bestand wijkt af: '+name)
        else:selected.append((scope,src,dest))
    command('sudo','-v')
    for scope,src,dest in selected:
        if scope=='system':
            command('sudo','cp','-a','--',str(src),str(dest))
            command('sudo','chown','-R','root:root','--',str(dest))
        elif src.is_dir():shutil.copytree(src,dest)
        else:shutil.copy2(src,dest)
    ctl(False,'daemon-reload');rootctl('daemon-reload')
    for name,s in data['states'].items():
        if s['enabled']:
            if name==POWER:rootctl('enable',name)
            else:ctl(False,'enable',name)
    if data['states'][POWER]['active']:rootctl('start',POWER)
    for name in ('darts-caller.service','wled-proxy.service'):
        if data['states'][name]['active']:ctl(False,'start',name)
    if data['states']['darts-wled.service']['active']:
        # Original effects ExecStartPre can fail until caller/proxy have finished starting.
        deadline=time.monotonic()+90
        while True:
            result=ctl(False,'start','darts-wled.service',check=False)
            if result.returncode==0:break
            if time.monotonic()>=deadline:raise RuntimeError('Oude WLED-service start niet; bestanden zijn hersteld, controleer servicestatus')
            time.sleep(3)
    if data['states']['darts-auth-watchdog.timer']['active']:ctl(False,'start','darts-auth-watchdog.timer')
    data['phase']='restored';save_state(folder,data)
    print('HERSTELD: oorspronkelijke integratieservices teruggezet. Controleer verlichting en status.')

def retire(backup):
    command('sudo','-v')
    folder,data=prepare(backup)
    try:
        data['phase']='retiring';save_state(folder,data)
        ctl(False,'stop',*STOP)
        rootctl('stop',POWER)
        for name,s in data['states'].items():
            if s['enabled']:
                if name==POWER:rootctl('disable',name)
                else:ctl(False,'disable',name)
        for system,p in paths():
            if not p.exists():continue
            # Saved copy was made and checked before any service was stopped.
            dest=folder/'retired'/('system' if system else 'user')/p.name
            dest.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
            if system:command('sudo','mv','--',str(p),str(dest))
            else:p.rename(dest)
        ctl(False,'daemon-reload');rootctl('daemon-reload')
        ctl(False,'reset-failed',*NAMES,check=False)
        if ctl(False,'is-active','autodarts.service',check=False).stdout.strip()!='active':
            raise RuntimeError('Autodarts is niet meer actief; migratie afgebroken')
        data['phase']='retired';save_state(folder,data)
    except BaseException:
        print('Migratie afgebroken; oorspronkelijke services worden hersteld.',file=sys.stderr)
        restore(folder,data)
        raise
    print('GEREED: oude integratieservices apart gezet; Autodarts blijft actief.')
    print('Programmas, tokens en configuratie zijn niet verwijderd.')
    print('Herstelopdracht: python3 '+str(Path(__file__).resolve())+' restore --backup '+str(backup))

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action',choices=['retire','restore'])
    parser.add_argument('--backup',required=True,type=Path)
    args=parser.parse_args()
    if sys.platform!='linux' or os.geteuid()==0:raise RuntimeError('Start als gewone Pi-gebruiker, zonder sudo voor python')
    os.umask(0o077)
    backup=args.backup.resolve()
    if not backup.is_relative_to(HOME/'darts-backups'):raise RuntimeError('Gebruik de gecontroleerde map onder ~/darts-backups')
    import fcntl
    with (backup/'migration.lock').open('w') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        if args.action=='retire':retire(backup)
        else:
            folder=backup/'legacy-services';restore(folder,json.loads((folder/'state.json').read_text()))

if __name__=='__main__':
    try:main()
    except Exception as e:
        print('STOP: '+str(e),file=sys.stderr)
        if isinstance(e,subprocess.CalledProcessError) and e.stderr:print(e.stderr,file=sys.stderr)
        sys.exit(1)
