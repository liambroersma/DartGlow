"""Web access: one-time pairing code, owner password and remembered browser sessions.

Only hashes of the password and of session tokens are stored. The pairing code is
kept in the owner's private settings directory so the terminal can show it again.
"""
import hashlib
import json
import os
import re
import secrets
import threading
import time
from .config import CONFIG

STORE = CONFIG.with_name('web-access.json')
# One-time sign-in links for the owner's own computer (the Windows tray icon opens DartGlow signed in).
LOCAL = CONFIG.with_name('web-local-sign-in.json')
LOCAL_SECONDS = 60
SESSION_DAYS = 90
MAX_SESSIONS = 20
ALPHABET = 'ABCDEFGHJKMNPQRSTUVWXYZ23456789'  # no 0/O, 1/I/L
_lock = threading.Lock()


def _read(path=None):
    path = path or STORE
    try:
        data = json.loads(path.read_text())
    except FileNotFoundError:
        return {}
    if not isinstance(data, dict):
        raise ValueError('Invalid web access file')
    return data


def _write(data, path=None):
    path = path or STORE
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    tmp = path.with_suffix('.tmp')
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, 'w') as f:
        json.dump(data, f)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def _hash_password(password, salt=None):
    salt = salt or secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1, dklen=32)
    return {'salt': salt.hex(), 'hash': digest.hex()}


def _digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def normalize_code(code):
    return re.sub(r'[^A-Z0-9]', '', str(code).upper())


def check_password_rules(password):
    if not isinstance(password, str) or not 8 <= len(password) <= 128:
        raise ValueError('Choose a password of at least 8 characters.')


def claimed(path=None):
    return 'password' in _read(path)


def pairing_code(path=None, reset=False):
    """Return the current pairing code, creating one when the owner has no password yet.

    reset=True forgets the password and every remembered browser (terminal only)."""
    with _lock:
        data = _read(path)
        if reset:
            data = {}
        elif 'password' in data:
            return None
        if 'pairing' not in data:
            raw = ''.join(secrets.choice(ALPHABET) for _ in range(8))
            data['pairing'] = raw[:4] + '-' + raw[4:]
            _write(data, path)
        return data['pairing']


def _new_session(data):
    token = secrets.token_urlsafe(32)
    now = time.time()
    sessions = {k: v for k, v in data.get('sessions', {}).items() if v > now}
    sessions[_digest(token)] = now + SESSION_DAYS * 86400
    data['sessions'] = dict(sorted(sessions.items(), key=lambda item: item[1])[-MAX_SESSIONS:])
    return token


def pair(code, password, path=None):
    check_password_rules(password)
    with _lock:
        data = _read(path)
        expected = data.get('pairing')
        if 'password' in data or not expected:
            raise PermissionError('This device already has an owner. Sign in instead.')
        if not secrets.compare_digest(normalize_code(code), normalize_code(expected)):
            raise PermissionError('That pairing code is not correct.')
        data = {'password': _hash_password(password)}
        token = _new_session(data)
        _write(data, path)
        return token


def login(password, path=None):
    with _lock:
        data = _read(path)
        stored = data.get('password')
        if not stored or not isinstance(password, str) or len(password) > 128:
            raise PermissionError('Incorrect password.')
        attempt = _hash_password(password, bytes.fromhex(stored['salt']))['hash']
        if not secrets.compare_digest(attempt, stored['hash']):
            raise PermissionError('Incorrect password.')
        token = _new_session(data)
        _write(data, path)
        return token


def valid(token, path=None):
    if not token or len(token) > 200:
        return False
    expiry = _read(path).get('sessions', {}).get(_digest(token))
    return isinstance(expiry, (int, float)) and expiry > time.time()


def local_link(local=None):
    """A one-time sign-in for this computer's own user (the tray icon). Only its hash is stored;
    it works once, within LOCAL_SECONDS, and the web app accepts it only from this computer."""
    local = local or LOCAL
    token = secrets.token_urlsafe(32)
    with _lock:
        now = time.time()
        data = {k: v for k, v in _read(local).items() if isinstance(v, (int, float)) and v > now}
        data[_digest(token)] = now + LOCAL_SECONDS
        _write(data, local)
    return token


def local_login(token, path=None, local=None):
    """Exchange a one-time link from local_link() for a session."""
    local = local or LOCAL
    with _lock:
        links = _read(local)
        expiry = links.pop(_digest(token), None) if isinstance(token, str) and len(token) <= 200 else None
        if expiry is not None:
            _write(links, local)
        if not isinstance(expiry, (int, float)) or expiry < time.time():
            raise PermissionError('This link has expired. Click the DartGlow icon again.')
        data = _read(path)
        if 'password' not in data:
            raise PermissionError('Choose your password first.')
        fresh = _new_session(data)
        _write(data, path)
        return fresh


def logout(token, path=None):
    with _lock:
        data = _read(path)
        if data.get('sessions', {}).pop(_digest(token or ''), None) is not None:
            _write(data, path)


def change_password(old, new, path=None):
    """Change the password and sign out every other browser."""
    check_password_rules(new)
    login(old, path)  # verifies the old password
    with _lock:
        data = _read(path)
        data['password'] = _hash_password(new)
        data['sessions'] = {}
        fresh = _new_session(data)
        _write(data, path)
        return fresh
