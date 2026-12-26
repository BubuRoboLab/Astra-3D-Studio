"""Prepare the two official LPIPS evaluation files, on explicit request only."""
import argparse
import hashlib
from pathlib import Path
import shutil
from urllib.request import urlopen
from tempfile import NamedTemporaryFile

CACHE = Path(__file__).resolve().parents[1] / 'work/gs/torch/hub/checkpoints'
FILES = {
    'vgg16-397923af.pth': ('https://download.pytorch.org/models/vgg16-397923af.pth',
        '397923af8e79cdbb6a7127f12361acd7a2f83e06b05044ddf496e83de57a5bf0'),
    'vgg.pth': ('https://raw.githubusercontent.com/richzhang/PerceptualSimilarity/master/lpips/weights/v0.1/vgg.pth',
        'a78928a0af1e5f0fcb1f3b9e8f8c3a2a5a3de244d830ad5c1feddc79b8432868'),
}

def verified(path, expected):
    if not path.is_file():
        return False
    digest = hashlib.sha256()
    with path.open('rb') as data:
        for block in iter(lambda: data.read(1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest() == expected

def prepare(download=False):
    for name, (url, expected) in FILES.items():
        path = CACHE / name
        if verified(path, expected):
            continue
        if path.exists():
            raise ValueError(f'Unexpected digest, file left untouched: {path}')
        if not download:
            raise FileNotFoundError(f'{name} missing. Run scripts/setup.ps1 -Stage Weights')
        CACHE.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(dir=CACHE, delete=False) as stream:
            temp = Path(stream.name)
        try:
            with urlopen(url, timeout=60) as response, temp.open('wb') as stream:
                shutil.copyfileobj(response, stream)
            if not verified(temp, expected):
                raise ValueError(f'Unexpected digest for {name}')
            temp.rename(path)
        finally:
            temp.unlink(missing_ok=True)
    print('Evaluation weights verified')

if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--download', action='store_true')
    prepare(parser.parse_args().download)
