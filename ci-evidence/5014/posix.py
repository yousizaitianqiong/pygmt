"""Run the frozen public probe, then re-open every POSIX output for comparison."""

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

import numpy as np
from netCDF4 import Dataset
from PIL import Image


raw = Path(os.environ['RAW'])
out = Path(os.environ['EVIDENCE'])
probe = Path(__file__).with_name('probe.py')
arms = ('main', 'candidate')
names = {'grid_ascii': 'cells.nc', 'grid_quote': "cell's.nc", 'grid_accent': 'café.nc',
         'plot_ascii': 'control.png', 'plot_accent': 'café.png'}
main_spellings = {'grid_quote': r'cell\234s.nc', 'grid_accent': r'caf\351.nc', 'plot_accent': r'caf\351.png'}


def digest(data):
    return hashlib.sha256(data).hexdigest()


def run_arm(arm, source):
    folder = raw / arm
    folder.mkdir(parents=True)
    for case in names:
        command = [sys.executable, '-B', str(probe), str(source), str(folder / case), case]
        with (folder / f'{case}.stdout').open('wb') as stdout, (folder / f'{case}.stderr').open('wb') as stderr:
            result = subprocess.run(command, stdout=stdout, stderr=stderr)
        (folder / f'{case}.exit').write_text(f'{result.returncode}\n')
        print(arm, case, result.returncode, flush=True)


def grid(path):
    with Dataset(path) as nc:
        return {key: np.asarray(nc.variables[key][:]).tolist() for key in ('lon', 'lat', 'z')}


def pixels(path):
    with Image.open(path) as im:
        return np.asarray(im.convert('RGB'))


def compare():
    grid_ref = grid(raw / 'main/grid_ascii/cells.nc')
    image_ref = pixels(raw / 'main/plot_ascii/control.png')
    ref_z = np.asarray(grid_ref['z'])
    assert grid_ref['lon'] == list(range(82, 88)) and grid_ref['lat'] == list(range(22, 25))
    assert ref_z.shape == (3, 6) and np.isfinite(ref_z).all()
    assert image_ref.ndim == 3 and image_ref.shape[2] == 3 and np.unique(image_ref).size > 2
    rows, errors, libraries = [], [], set()
    for arm in arms:
        for case, requested in names.items():
            folder = raw / arm / case
            code = int((folder.parent / f'{case}.exit').read_text())
            row: dict[str, object] = dict(arm=arm, case=case, requested=requested, probe_exit=code)
            rows.append(row)
            try:
                observation = json.loads((folder / 'case.json').read_bytes())
                entries = sorted(os.listdir(folder))
                actual = [name for name in entries if name.endswith(Path(requested).suffix)]
                row.update(entries=entries, entries_bytes_hex=[os.fsencode(n).hex() for n in entries],
                           actual=actual, requested_exists=(folder / requested).is_file(),
                           case_json_sha256=digest((folder / 'case.json').read_bytes()))
                libraries.add(observation['libgmt_sha256'])
                assert code == 0 and 'exception' not in observation, observation.get('exception', code)
                assert (observation['gmt'], observation['ghostscript']) == ('6.7.0', '10.08.0')
                assert (observation['case'], observation['requested']) == (case, requested)
                assert observation['files'] == actual and observation['requested_exists'] == row['requested_exists']
                spelling = main_spellings.get(case, requested) if arm == 'main' else requested
                assert actual == [spelling] and row['requested_exists'] == (spelling == requested), actual
                file = folder / actual[0]
                row.update(output_sha256=digest(file.read_bytes()), size=file.stat().st_size)
                if case.startswith('grid_'):
                    data = grid(file)
                    values = np.asarray(data['z'])
                    row.update(grid=data, longitude_equal=data['lon'] == grid_ref['lon'], latitude_equal=data['lat'] == grid_ref['lat'],
                               values_equal=int(np.count_nonzero(values == ref_z)) if values.shape == ref_z.shape else None)
                    assert row['longitude_equal'] and row['latitude_equal'] and row['values_equal'] == 18
                    if row['requested_exists']:
                        assert observation['grid'] == data
                else:
                    image = pixels(file)
                    size = [image.shape[1], image.shape[0]]
                    different = int(np.count_nonzero(np.any(image != image_ref, axis=2))) if image.shape == image_ref.shape else None
                    row.update(dimensions=size, total_pixels=size[0] * size[1], different_pixels=different, rgb_sha256=digest(image.tobytes()))
                    assert different == 0, different
                    if row['requested_exists']:
                        assert observation['image'] == {'size': size, 'rgb_sha256': row['rgb_sha256']}
            except Exception as exc:
                errors.append(f'{arm}/{case}: {type(exc).__name__} {exc}')
    if len(libraries) != 1:
        errors.append('native GMT library digests differ')
    result = dict(main=os.environ['BASE'], candidate=os.environ['PRODUCT'], probe_sha256=digest(probe.read_bytes()),
                  libraries=sorted(libraries), grid_reference='main/grid_ascii/cells.nc', image_reference='main/plot_ascii/control.png',
                  observations=rows, errors=errors)
    (out / 'posix.json').write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print(json.dumps({'cases': len(rows), 'errors': errors}, ensure_ascii=False))
    return bool(errors)


if sys.argv[1] == 'compare':
    sys.exit(compare())
run_arm(sys.argv[1], Path(sys.argv[2]).resolve())
