"""Create local demo secrets once; never display them."""
import os
import secrets
from pathlib import Path


def main():
    path = Path('.env.phase7')
    values = {'DLP_DB_PASSWORD': secrets.token_hex(24),
              'DLP_MINIO_USER': 'dlp-local', 'DLP_MINIO_PASSWORD': secrets.token_hex(24),
              'DLP_JWT_KEY': secrets.token_hex(32), 'DLP_STORAGE_KEY': secrets.token_hex(32),
              'DLP_EMPLOYEE_PASSWORD': secrets.token_hex(16),
              'DLP_CONTRACTOR_PASSWORD': secrets.token_hex(16),
              'DLP_ANALYST_PASSWORD': secrets.token_hex(16)}
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        print('Existing .env.phase7 retained'); return
    with os.fdopen(fd, 'w') as f:
        for k, v in values.items(): f.write(f'{k}={v}\n')
    print('Local secrets created (not printed).')


if __name__ == '__main__': main()
