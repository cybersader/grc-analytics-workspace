# /// script
# requires-python = ">=3.11,<3.14"
# dependencies = ["bcrypt==5.0.0"]
# ///
"""Create local demo credentials once. Existing credentials are never replaced."""
import base64
import os
from pathlib import Path
import secrets
import stat
import bcrypt

ROOT = Path(__file__).resolve().parents[1]
ENV = ROOT / 'stack/.env'


def main():
    if ENV.is_symlink():
        raise SystemExit('Refusing a symlink at stack/.env.')
    if ENV.exists():
        text = ENV.read_text()
        has_blank = any(
            line.strip() and not line.lstrip().startswith('#') and line.rstrip().endswith('=')
            for line in text.splitlines()
        )
        if 'REPLACE' in text or has_blank:
            raise SystemExit('stack/.env contains blank or placeholder values. Configure it or remove the unused template before first start.')
        if stat.S_IMODE(ENV.stat().st_mode) & 0o077:
            raise SystemExit('Restrict stack/.env permissions with chmod 600 stack/.env.')
        print('Using existing credentials; no changes made.')
        return
    password = secrets.token_urlsafe(24)
    values = {name: secrets.token_hex(24) for name in (
        'POSTGRES_PASSWORD', 'MB_DB_PASSWORD', 'READER_PASSWORD', 'SANDBOX_PASSWORD',
        'PUBLISHER_PASSWORD', 'WINDMILL_PASSWORD', 'LAKE_PASSWORD',
        'S3_ACCESS_KEY', 'S3_SECRET_KEY', 'MARIMOHUB_AUTH_SESSION_SECRET')}
    values.update(
        MB_ENCRYPTION_SECRET_KEY=secrets.token_hex(32),
        MARIMOHUB_SECRETS_KEK=base64.b64encode(secrets.token_bytes(32)).decode(),
        HUB_ADMIN_USER='operator', HUB_EMAIL_DOMAIN='example.test',
        HUB_ADMIN_HASH="'" + bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode() + "'",
        DEMO_ADMIN_EMAIL='operator@example.test',
        DEMO_ADMIN_PASSWORD=password)
    # O_EXCL prevents races with another initializer; explicit permissions protect secrets.
    fd = os.open(ENV, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, 'w') as out:
        out.write('# Local credentials. Never commit or share this file.\n')
        out.write(''.join(f'{key}={value}\n' for key, value in values.items()))
    print('Created private stack/.env; no credentials printed.')


if __name__ == '__main__':
    main()
