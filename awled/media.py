"""Import user-provided caller media without changing its original files."""
from pathlib import Path
import os
import shutil
import tempfile
from .config import ROOT

def has_media():
    folder=ROOT/'media'
    return folder.is_dir() and any(p.is_file() for p in folder.rglob('*'))

def require_media():
    if not has_media():
        raise RuntimeError('No caller voice pack yet. In the terminal menu, choose 11 to import your voice pack folder.')

def import_media(source,shared=False):
    source=Path(source).expanduser().resolve()
    destination=ROOT/('media-shared' if shared else 'media')
    if not source.is_dir():raise ValueError('Source directory does not exist')
    if source==destination.resolve() or source.is_relative_to(destination.resolve()) or destination.resolve().is_relative_to(source):
        raise ValueError('Source and destination must not overlap')
    if destination.is_symlink():raise ValueError('Destination must not be a symlink')
    if destination.exists() and any(destination.iterdir()):raise ValueError('Destination already contains media; existing files are preserved')
    files=list(source.rglob('*'))
    if any(p.is_symlink() for p in files):raise ValueError('Media containing symlinks requires manual review')
    if not shared and not any(p.is_file() for p in files):raise ValueError('Source directory contains no media')
    ROOT.mkdir(parents=True,exist_ok=True,mode=0o700)
    stage=Path(tempfile.mkdtemp(prefix='.media-import-',dir=ROOT))
    try:
        for item in source.iterdir():
            target=stage/item.name
            if item.is_dir():shutil.copytree(item,target)
            else:shutil.copy2(item,target)
        if destination.exists():destination.rmdir()
        os.replace(stage,destination)
    finally:
        if stage.exists():shutil.rmtree(stage)
    print('Media imported; source files preserved.')
