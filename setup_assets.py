"""Install public model files in the app directory from a pinned manifest."""
import concurrent.futures
import hashlib
import json
import os
from pathlib import Path
import shutil
import tempfile
import time
import urllib.request


def digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()


def download(item):
    name, data = item
    path = Path('voices',name)
    if path.is_symlink():
        raise ValueError('Refusing symbolic link for '+name)
    if path.is_file() and digest(path)==data["sha256"]:
        return
    print('Downloading',name,flush=True)
    for attempt in range(3):
        try:
            with tempfile.NamedTemporaryFile(dir='voices',delete=False) as tmp:
                with urllib.request.urlopen(data['url'],timeout=120) as r:
                    shutil.copyfileobj(r,tmp)
            if digest(Path(tmp.name))!=data['sha256']:
                raise ValueError('Checksum mismatch for '+name)
            os.replace(tmp.name,path)
            return
        except Exception:
            if attempt==2:
                raise
            time.sleep(2**attempt)
        finally:
            Path(tmp.name).unlink(missing_ok=True)


def install(gpu=False):
    Path('voices').mkdir(exist_ok=True)
    items=json.loads(Path('packaging/assets.json').read_text())
    if not gpu:
        items.pop('kokoro-fp32.onnx')
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        list(pool.map(download,items.items()))


if __name__=='__main__':
    import sys
    install('--gpu' in sys.argv)
