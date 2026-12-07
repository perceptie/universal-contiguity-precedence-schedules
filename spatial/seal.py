"""Write (or fully verify) SHA256SUMS for the spatial package, including raw evidence."""
import hashlib
import sys
from pathlib import Path

root=Path(__file__).resolve().parent
manifest=root/'SHA256SUMS'
def digest(p):
    h=hashlib.sha256()
    with p.open('rb') as file:
        for chunk in iter(lambda:file.read(1024*1024),b''):
            h.update(chunk)
    return h.hexdigest()
def inventory():
    return sorted(p for p in root.rglob('*') if p.is_file() and p!=manifest)
files=inventory()
assert all('__pycache__' not in p.parts and p.suffix!='.tmp' for p in files)
lines=[f'{digest(p)}  {p.relative_to(root).as_posix()}' for p in files]
if sys.argv[1:] == ['--verify']:
    if lines!=manifest.read_text().splitlines():
        raise RuntimeError('package file inventory or content differs from SHA256SUMS')
else:
    assert sys.argv[1:]==[]
    manifest.write_text('\n'.join(lines)+'\n')
print(f'{len(files)} files; SHA256SUMS {digest(manifest)}')
