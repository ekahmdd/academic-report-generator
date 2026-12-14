"""Prefetch apt's resolved packages concurrently; apt still verifies before install."""
import concurrent.futures
import hashlib
from pathlib import Path
import shlex
import subprocess
import sys
import urllib.request

packages = sys.argv[1:]
plan = subprocess.check_output(['apt-get', '--print-uris', '--yes', '--no-install-recommends', 'install', *packages], text=True)
entries = [shlex.split(line) for line in plan.splitlines() if line.startswith("'")]
# Read SHA256 values from apt's authenticated package index, not from the download server.
names = sorted({entry[1].split('_')[0] for entry in entries})
metadata = subprocess.check_output(['apt-cache', 'show', *names], text=True) if names else ''
hashes = {}
for record in metadata.split('\n\n'):
    fields = dict(line.split(': ', 1) for line in record.splitlines() if ': ' in line and not line.startswith(' '))
    if 'Filename' in fields and 'SHA256' in fields:
        hashes[Path(fields['Filename']).name] = fields['SHA256']
cache = Path('/var/cache/apt/archives')
cache.mkdir(parents=True, exist_ok=True)

def fetch(entry):
    url, filename, size = entry[:3]
    if Path(filename).name != filename or not url.startswith(('http://deb.debian.org/', 'https://deb.debian.org/')):
        raise RuntimeError('Unexpected package URL/path')
    expected = hashes.get(filename) or hashes.get(urllib.parse.unquote(filename))
    if not expected:
        # Apt may encode a version epoch in the output filename, but indexes omit it.
        without_epoch = filename.split('_')[0] + '_' + filename.split('_', 1)[1].split('%3a')[-1]
        expected = hashes.get(without_epoch)
    if not expected:
        raise RuntimeError('SHA256 unavailable for ' + filename)
    target = cache / filename
    for attempt in range(3):
        try:
            digest = hashlib.sha256()
            count = 0
            with urllib.request.urlopen(url.replace('http://', 'https://', 1), timeout=60) as response, target.open('wb') as out:
                while block := response.read(131072):
                    out.write(block)
                    digest.update(block)
                    count += len(block)
            if count != int(size) or digest.hexdigest() != expected:
                raise RuntimeError('Package verification failed: ' + filename)
            return
        except Exception:
            target.unlink(missing_ok=True)
            if attempt == 2:
                raise

with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
    for count, _ in enumerate(pool.map(fetch, entries), 1):
        if count % 20 == 0 or count == len(entries):
            print(f'Verified packages: {count}/{len(entries)}', flush=True)
