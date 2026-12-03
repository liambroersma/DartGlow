"""Build the Windows installer: DartGlow-Setup-<version>.exe.

  python scripts/build_windows.py            folder build/windows/DartGlow, then the .exe if Inno Setup is found
  python scripts/build_windows.py --no-exe   only the folder (any system with Python and pip)

The folder holds python/ (python.org's embeddable Python, pinned in packaging/windows/python.lock.json),
its packages (packaging/windows/requirements.txt, pinned with hashes) and app/ (DartGlow itself).
Darts-Caller is not included: the installer downloads the pinned official release on the user's
computer, as on Linux (no license allows redistributing it).
"""
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import urllib.request
import zipfile

REPO = Path(__file__).resolve().parents[1]
PACKAGING = REPO / 'packaging' / 'windows'
BUILD = REPO / 'build' / 'windows'
STAGE = BUILD / 'DartGlow'
CACHE = BUILD / 'cache'
APP_FILES = ('dartglow', 'upstream.lock.json', 'LICENSE')


def version():
    return re.search(r'__version__ = "([^"]+)"', (REPO / 'dartglow' / '__init__.py').read_text()).group(1)


def sha256(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        while chunk := f.read(1 << 20):
            h.update(chunk)
    return h.hexdigest()


def python_zip():
    lock = json.loads((PACKAGING / 'python.lock.json').read_text())['python']
    if not lock['url'].startswith('https://www.python.org/ftp/python/'):
        raise SystemExit('python.lock.json must point at python.org')
    CACHE.mkdir(parents=True, exist_ok=True)
    target = CACHE / lock['url'].rsplit('/', 1)[1]
    if not target.exists() or sha256(target) != lock['sha256']:
        print('Downloading', lock['url'], flush=True)
        with urllib.request.urlopen(lock['url'], timeout=120) as r, target.open('wb') as out:
            shutil.copyfileobj(r, out)
    if sha256(target) != lock['sha256']:
        target.unlink()
        raise SystemExit('SHA256 of the embeddable Python does not match python.lock.json')
    return target, lock['version']


def stage():
    if STAGE.exists():
        shutil.rmtree(STAGE)
    zip_path, py_version = python_zip()
    python = STAGE / 'python'
    with zipfile.ZipFile(zip_path) as z:
        z.extractall(python)
    # The embeddable Python reads its search path from pythonXY._pth only: add the packages folder.
    major, minor = py_version.split('.')[:2]
    pth = python / f'python{major}{minor}._pth'
    lines = [l for l in pth.read_text().splitlines() if l.strip() not in ('#import site', 'import site')]
    pth.write_text('\n'.join([*lines, 'Lib\\site-packages', 'import site', '']))
    print('Installing pinned packages', flush=True)
    subprocess.run([sys.executable, '-m', 'pip', 'install', '--quiet', '--disable-pip-version-check',
                    '--only-binary=:all:', '--platform', 'win_amd64', '--python-version', f'{major}.{minor}',
                    '--implementation', 'cp', '--require-hashes', '--no-deps', '--no-compile',
                    '--target', str(python / 'Lib' / 'site-packages'), '-r', str(PACKAGING / 'requirements.txt')],
                   check=True)
    app = STAGE / 'app'
    app.mkdir()
    for name in APP_FILES:
        source = REPO / name
        if source.is_dir():
            shutil.copytree(source, app / name, ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
        else:
            shutil.copyfile(source, app / name)
    shutil.copyfile(PACKAGING / 'launch.py', app / 'launch.py')
    sys.path.insert(0, str(REPO))
    from dartglow.supervisor import icon_file
    icon_file(STAGE / 'dartglow.ico')
    print('Folder ready:', STAGE, flush=True)


def inno():
    found = shutil.which('iscc') or shutil.which('ISCC')
    import os
    user = Path(os.environ.get('LOCALAPPDATA', '.')) / 'Programs' / 'Inno Setup 6'  # winget --scope user
    for folder in ('C:/Program Files (x86)/Inno Setup 6', 'C:/Program Files/Inno Setup 6', user):
        if not found and Path(folder, 'ISCC.exe').exists():
            found = str(Path(folder, 'ISCC.exe'))
    return found


def main():
    stage()
    if '--no-exe' in sys.argv:
        return
    iscc = inno()
    if not iscc:
        raise SystemExit('Inno Setup 6 (ISCC.exe) not found; install it or use --no-exe')
    subprocess.run([iscc, '/Qp', f'/DVersion={version()}', f'/DSource={STAGE}', f'/O{BUILD}',
                    str(PACKAGING / 'dartglow.iss')], check=True)
    exe = BUILD / f'DartGlow-Setup-{version()}.exe'
    print('Installer:', exe, sha256(exe), flush=True)


if __name__ == '__main__':
    main()
