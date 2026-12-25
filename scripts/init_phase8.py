"""Generate local lab secrets once, without printing them."""
from pathlib import Path
import os
import secrets

NAMES = ('ELASTIC_PASSWORD', 'KIBANA_PASSWORD', 'KIBANA_SECURITY_KEY',
         'KIBANA_SAVED_KEY', 'KIBANA_REPORT_KEY', 'SIEM_PG_PASSWORD', 'SIEM_WRITER_PASSWORD')

if __name__ == '__main__':
    path = Path('.env.phase8')
    try:
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError:
        print('Existing .env.phase8 preserved')
    else:
        with os.fdopen(fd, 'w') as f:
            for name in NAMES:
                f.write(f'DLP_{name}={secrets.token_hex(32)}\n')
        print('Phase 8 secrets created (not printed)')
