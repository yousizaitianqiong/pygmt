"""Check the three PyGMT #5014 experiment arms and record their observed outputs."""

import json
from pathlib import Path
import sys

import numpy as np
from PIL import Image

root = Path(sys.argv[1])
arms = ('upstream', 'literal', 'text-only')
cases = ('grid_ascii', 'grid_quote', 'grid_accent', 'plot_ascii', 'plot_accent')
results = {arm: {case: json.loads((root / arm / case / 'case.json').read_bytes()) for case in cases} for arm in arms}
summary = {'versions': {key: results['upstream']['grid_ascii'][key] for key in ('gmt', 'ghostscript', 'libgmt_sha256')}, 'files': {}, 'grids': {}, 'figures': {}}
failures = []


def require(condition, message):
    if not condition:
        failures.append(message)


reference = results['upstream']['grid_ascii']['grid']
require(np.asarray(reference['z']).size == 18, 'expected an 18-point grid')
for arm, observations in results.items():
    for case, row in observations.items():
        context = f'{arm}/{case}'
        require(all(row[k] == v for k, v in summary['versions'].items()), f'{context}: different runtime')
        expected = not (arm == 'upstream' and case in ('grid_quote', 'grid_accent', 'plot_accent'))
        require(row['requested_exists'] == expected, f'{context}: unexpected file status')
        if expected:
            require('exception' not in row, f'{context}: {row.get("exception", "") }')
        summary['files'][context] = row['files']
        if 'grid' in row:
            grid = row['grid']
            same = all(np.array_equal(grid[k], reference[k]) for k in ('lon', 'lat', 'z'))
            require(same, f'{context}: differs from ASCII reference grid')
            summary['grids'][context] = {'values': np.asarray(grid['z']).size, 'equals_reference': same}
        if 'image' in row:
            summary['figures'][context] = row['image']


with Image.open(root / 'upstream/plot_ascii/control.png') as image:
    ref_img = np.asarray(image.convert('RGB'))
for arm in ('literal', 'text-only'):
    for case in ('plot_ascii', 'plot_accent'):
        row = results[arm][case]
        if not row['requested_exists']:
            continue
        with Image.open(root / arm / case / row['requested']) as image:
            rgb = np.asarray(image.convert('RGB'))
        different = int(np.count_nonzero(np.any(rgb != ref_img, axis=2))) if rgb.shape == ref_img.shape else None
        require((different == 0) == (arm == 'text-only'), f'{arm}/{case}: unexpected pixel comparison')
        summary['figures'][f'{arm}/{case}']['different_pixels'] = different

summary['failures'] = failures
(root / 'summary.json').write_text(json.dumps(summary, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
print(json.dumps(summary, indent=2, ensure_ascii=False))
raise SystemExit(bool(failures))
