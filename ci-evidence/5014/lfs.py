"""Verify each tracked baseline against its Git LFS pointer and restore missing data."""

import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import urllib.parse
import urllib.request


out = Path(os.environ['EVIDENCE'])
main = Path(os.environ['MAIN'])
base = os.environ['BASE']
paths = subprocess.check_output(['git', 'lfs', 'ls-files', '--name-only', 'HEAD'], text=True).splitlines()
tracked = subprocess.check_output(['git', 'ls-files', '-z', 'pygmt/tests/baseline/test_*.png']).decode().split('\0')[:-1]
assert len(paths) == 245 and set(paths) == set(tracked) and len(paths) == len(set(paths))
rows = []


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None


for name in sorted(paths):
    pointer = subprocess.check_output(['git', 'show', f'HEAD:{name}'])
    assert pointer == subprocess.check_output(['git', 'show', f'{base}:{name}'])
    match = re.fullmatch(rb'version https://git-lfs.github.com/spec/v1\noid sha256:([0-9a-f]{64})\nsize (\d+)\n', pointer)
    assert match, name
    expected, size = match.group(1).decode(), int(match.group(2))
    rows.append(dict(path=name, oid=expected, size=size, after_project_action=digest(Path(name))))

missing = [r for r in rows if r['after_project_action'] != r['oid']]
if missing:
    print(f'Restoring {len(missing)} missing LFS baselines from upstream', flush=True)
    command = ['git', '-c', 'lfs.url=https://github.com/GenericMappingTools/pygmt.git/info/lfs', 'lfs', 'pull']
    with (out / 'lfs-upstream-pull.log').open('wb') as log:
        code = subprocess.run(command, stdout=log, stderr=subprocess.STDOUT).returncode
    (out / 'lfs-upstream-pull.exit').write_text(str(code) + '\n')

for row in rows:
    path = Path(row['path'])
    if digest(path) != row['oid']:
        url = f'https://media.githubusercontent.com/media/GenericMappingTools/pygmt/{base}/' + urllib.parse.quote(path.as_posix())
        with urllib.request.urlopen(url, timeout=60) as response:
            data = response.read()
        assert len(data) == row['size'] and hashlib.sha256(data).hexdigest() == row['oid'], path
        path.write_bytes(data)
        row['source'] = 'upstream fixed media object'
    else:
        row['source'] = 'project Action' if row['after_project_action'] == row['oid'] else 'upstream LFS pull'
    row['product_sha256'] = digest(path)
    assert path.stat().st_size == row['size'] and row['product_sha256'] == row['oid'], path
    other = main / path
    if digest(other) != row['oid']:
        shutil.copyfile(path, other)
    row['main_sha256'] = digest(other)
    assert row['main_sha256'] == row['oid'], other
(out / 'lfs-baselines.json').write_text(json.dumps(rows, indent=2) + '\n')
print(f'{len(rows)} baselines verified in both checkouts; {len(missing)} needed upstream restoration.')
