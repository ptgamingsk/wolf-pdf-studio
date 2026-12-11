"""A signed release manifest rooted in the publisher's pinned Ed25519 key."""
import hashlib
import json
import re
from pathlib import Path
from urllib.parse import urlparse
from urllib.request import Request, urlopen


ASSETS = Path(__file__).parent / 'assets'
VERSION = '1.1.5'
SETUP = 'WOLF-PDF-Studio-Setup-x64.exe'


def version(value):
    if not re.fullmatch(r'\d+\.\d+\.\d+', value):
        raise ValueError('Invalid release version.')
    return tuple(map(int, value.split('.')))


def get(url):
    return urlopen(Request(url, headers={'User-Agent': 'WOLF-PDF-Studio'}), timeout=12)


def verify_manifest(payload, signature, key):
    from cryptography.hazmat.primitives.serialization import load_pem_public_key
    load_pem_public_key(key).verify(signature, payload)
    manifest = json.loads(payload)
    version(manifest['version'])
    if not re.fullmatch(r'[a-f0-9]{64}', manifest['sha256']):
        raise ValueError('Invalid release digest.')
    return manifest


def releases():
    settings_path = ASSETS / 'update-source.txt'
    key_path = ASSETS / 'update-public.pem'
    if not settings_path.is_file() or not key_path.is_file():
        return None
    repository = settings_path.read_text(encoding='utf-8').strip()
    if not re.fullmatch(r'[A-Za-z0-9_-]+/[A-Za-z0-9_.-]+', repository):
        raise ValueError('Invalid GitHub repository.')
    base = f'https://github.com/{repository}/releases/latest/download'
    with get(f'{base}/wolf-update.json') as response:
        payload = response.read(262145)
    with get(f'{base}/wolf-update.sig') as response:
        signature = response.read(65)
    if len(signature) != 64 or len(payload) > 262144:
        raise ValueError('Invalid release manifest size.')
    manifest = verify_manifest(payload, signature, key_path.read_bytes())
    return manifest, (f'https://github.com/{repository}/releases/download/'
                      f'v{manifest["version"]}/{SETUP}')


def download(manifest, url, destination):
    if version(manifest['version']) <= version(VERSION):
        raise ValueError('Only newer releases can be downloaded.')
    if urlparse(url).hostname != 'github.com':
        raise ValueError('Invalid release URL.')
    import os
    import tempfile
    destination = Path(destination)
    with tempfile.NamedTemporaryFile(dir=destination.parent, delete=False) as output:
        temporary = Path(output.name)
    try:
        digest = hashlib.sha256()
        with get(url) as response, temporary.open('wb') as output:
            size = 0
            while chunk := response.read(1024 * 1024):
                size += len(chunk)
                if size > 512 * 1024 * 1024:
                    raise ValueError('Release exceeds the size limit.')
                digest.update(chunk)
                output.write(chunk)
        if digest.hexdigest() != manifest['sha256']:
            raise ValueError('The downloaded installer failed SHA-256 verification.')
        os.replace(temporary, destination)
    finally:
        temporary.unlink(missing_ok=True)
