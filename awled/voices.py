"""Caller voices: list, remove, ask Darts-Caller to download more, and add your own pack from a zip.

A voice pack is one folder in the media folder (`-M`) with sound files named after Darts-Caller's
sound keys (for example gameon.mp3). Darts-Caller reads the list of packs when it starts, so every
change here restarts the Caller when it is running. Choosing between voices is done in the
Darts-Caller web page; DartGlow does not fetch or check where a pack comes from.
"""
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import tempfile
import zipfile
from . import config

SOUND = ('.mp3', '.wav')
NAME = re.compile(r'[A-Za-z0-9][A-Za-z0-9._+-]{0,79}')
MAX_UPLOAD = 300 * 1024 * 1024        # the zip itself
MAX_UNPACKED = 600 * 1024 * 1024      # all sound files together
MAX_ENTRIES = 5000
# Darts-Caller's download language codes (-DLLA), from its README.
LANGUAGES = {0: 'Every language', 1: 'English', 2: 'French', 3: 'Russian', 4: 'German', 5: 'Spanish', 6: 'Dutch'}


def media():
    return config.ROOT / 'media'


def request_file():
    return config.ROOT / 'voice-download.json'


def list_voices():
    folder = media()
    if not folder.is_dir():
        return []
    result = []
    for p in sorted(folder.iterdir(), key=lambda p: p.name.lower()):
        if not p.is_dir() or p.is_symlink() or p.name.startswith('.'):
            continue
        sounds = [f for f in p.rglob('*') if f.is_file() and f.suffix.lower() in SOUND]
        result.append({'name': p.name, 'sounds': len(sounds),
                       'megabytes': round(sum(f.stat().st_size for f in sounds) / 1048576, 1)})
    return result


def remove_voice(name):
    if name not in [v['name'] for v in list_voices()]:
        raise ValueError('This voice is not installed.')
    shutil.rmtree(media() / name)


def request_download(count, language):
    """Ask Darts-Caller to download up to `count` official voices it does not have yet, once,
    at its next start. Afterwards it is back to downloading nothing on a restart."""
    if type(count) is not int or not 1 <= count <= 5:
        raise ValueError('Choose 1 to 5 voices.')
    if type(language) is not int or language not in LANGUAGES:
        raise ValueError('Unknown language')
    config.ROOT.mkdir(parents=True, exist_ok=True, mode=0o700)
    request_file().write_text(json.dumps({'count': count, 'language': language}))


def take_download_request():
    """The pending download request, removed so it is used for one start only; None when none."""
    path = request_file()
    try:
        data = json.loads(path.read_text())
        path.unlink()
    except (OSError, ValueError):
        return None
    if isinstance(data, dict) and type(data.get('count')) is int and 1 <= data['count'] <= 5 \
            and data.get('language') in LANGUAGES:
        return data
    return None


def pack_name(text):
    name = re.sub(r'\s+', '-', text.strip())
    if not NAME.fullmatch(name):
        raise ValueError('Give the voice pack a name of letters, numbers, - or _, for example en-US-Sam-Male.')
    return name


def install_zip(path, filename):
    """Add one voice pack from a zip: either one folder with sound files, or sound files at the top
    (then the zip's own name is the voice's name). Only .mp3 and .wav files are unpacked; other
    files (texts, templates, hidden files) are left out. Nothing that exists is overwritten."""
    try:
        archive = zipfile.ZipFile(path)
    except (zipfile.BadZipFile, OSError):
        raise ValueError('This is not a zip file.') from None
    with archive:
        entries = archive.infolist()
        if len(entries) > MAX_ENTRIES:
            raise ValueError('This zip contains too many files for a voice pack.')
        sounds = []
        for info in entries:
            parts = PurePosixPath(info.filename.replace('\\', '/')).parts
            if not parts or info.filename.startswith('/') or '..' in parts or ':' in parts[0]:
                raise ValueError('This zip contains unsafe file paths.')
            if (info.external_attr >> 16) & 0o170000 == 0o120000:
                raise ValueError('This zip contains links, which a voice pack does not need.')
            if info.is_dir() or parts[0] == '__MACOSX' or any(p.startswith('.') for p in parts):
                continue
            if PurePosixPath(parts[-1]).suffix.lower() in SOUND:
                sounds.append((info, parts))
        if not sounds:
            raise ValueError('This zip has no .mp3 or .wav sound files.')
        if sum(info.file_size for info, _ in sounds) > MAX_UNPACKED:
            raise ValueError('This voice pack is too large (more than 600 MB unpacked).')
        tops = {parts[0] for _, parts in sounds}
        if all(len(parts) > 1 for _, parts in sounds) and len(tops) == 1:
            name, files = pack_name(tops.pop()), [(i, parts[1:]) for i, parts in sounds]
        elif all(len(parts) == 1 for _, parts in sounds):
            name, files = pack_name(PurePosixPath(filename.replace('\\', '/')).stem), sounds
        else:
            raise ValueError('The zip should contain one voice pack: one folder with sound files.')
        destination = media() / name
        if destination.exists() or destination.is_symlink():
            raise ValueError('A voice with this name is already installed. Remove it first, or rename the zip.')
        config.ROOT.mkdir(parents=True, exist_ok=True, mode=0o700)
        stage = Path(tempfile.mkdtemp(prefix='.voice-import-', dir=config.ROOT))
        try:
            written = 0
            for info, parts in files:
                target = stage.joinpath(*parts)
                target.parent.mkdir(parents=True, exist_ok=True)
                with archive.open(info) as src, target.open('wb') as out:
                    while chunk := src.read(1 << 20):
                        written += len(chunk)
                        if written > MAX_UNPACKED:  # the sizes in a zip can lie
                            raise ValueError('This voice pack is too large (more than 600 MB unpacked).')
                        out.write(chunk)
            media().mkdir(parents=True, exist_ok=True)
            os.replace(stage, destination)
        finally:
            shutil.rmtree(stage, ignore_errors=True)
    return {'name': name, 'sounds': len(files)}
