"""Create signed update metadata after signing the installer with Authenticode."""
import argparse
import getpass
import hashlib
import json
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import load_pem_private_key


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('release_dir', type=Path)
    parser.add_argument('version')
    parser.add_argument('history', type=Path)
    parser.add_argument('key', type=Path)
    args = parser.parse_args()
    import re
    if not re.fullmatch(r'\d+\.\d+\.\d+', args.version):
        parser.error('Use a numeric version such as 1.0.1.')
    password = getpass.getpass('Ed25519 key password: ').encode()
    key = load_pem_private_key(args.key.read_bytes(), password=password or None)
    if not isinstance(key, Ed25519PrivateKey):
        parser.error('An Ed25519 key is required.')
    with (args.release_dir / 'WOLF-PDF-Studio-Setup-x64.exe').open('rb') as file:
        digest = hashlib.file_digest(file, 'sha256').hexdigest()
    payload = json.dumps({'version': args.version, 'sha256': digest,
                          'history': args.history.read_text(encoding='utf-8')},
                         ensure_ascii=False).encode('utf-8')
    (args.release_dir / 'wolf-update.json').write_bytes(payload)
    (args.release_dir / 'wolf-update.sig').write_bytes(key.sign(payload))


if __name__ == '__main__':
    main()
