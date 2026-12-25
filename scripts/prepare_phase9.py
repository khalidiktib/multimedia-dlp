"""Derive direct dependency pins from the working lab environment."""
from importlib.metadata import version, PackageNotFoundError
from pathlib import Path


def main():
    packages = ['setuptools','fastapi','uvicorn','python-multipart','PyJWT','psycopg2-binary',
                'minio','cryptography','pypdfium2','numpy','Pillow','pytesseract',
                'PyYAML','scikit-image','scikit-learn','pandas','matplotlib',
                'Faker','pytest','httpx']
    rows = [f'{name}=={version(name)}' for name in packages]
    for name in ('opencv-python-headless','opencv-python','opencv-contrib-python-headless','opencv-contrib-python'):
        try:
            rows.append(f'opencv-python-headless=={version(name)}')
            break
        except PackageNotFoundError:
            continue
    else:
        raise RuntimeError('OpenCV distribution not found')
    torch = [f'{name}=={version(name).split("+")[0]}' for name in ('torch','torchvision')]
    Path('requirements.phase9.txt').write_text('\n'.join(rows)+'\n')
    Path('requirements.torch.txt').write_text('\n'.join(torch)+'\n')
    print('Pinned direct dependencies: requirements.phase9.txt and requirements.torch.txt')
    print('CPU PyTorch: '+', '.join(torch))
    # Do not track local databases, artifacts or the separate security tools environment.
    ignore = Path('.gitignore')
    contents = ignore.read_text() if ignore.exists() else ''
    entries = ['/.mlflow/','/.venv-audit/','/results/security/','/.env.phase7','/.env.phase8']
    missing = [entry for entry in entries if entry not in contents.splitlines()]
    if missing:
        with ignore.open('a') as f:
            f.write('\n# Phase 9 local state\n'+'\n'.join(missing)+'\n')

if __name__ == '__main__':
    main()
