"""Compare the same independent PyGMT figure tests in two isolated processes."""

import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import xml.etree.ElementTree as ET


out = Path(os.environ['EVIDENCE']) / 'review'
out.mkdir()
tmp = Path(os.environ['RUNNER_TEMP'])
harness = Path(__file__).resolve().parent
product = Path(os.environ['GITHUB_WORKSPACE'])
parent = tmp / 'fixed-parent'
subprocess.run(['git', '-C', str(product), 'worktree', 'add', '--detach', str(parent), os.environ['PRODUCT_PARENT']],
               env={**os.environ, 'GIT_LFS_SKIP_SMUDGE': '1'}, check=True)
names = {'test_escaped_positive_format[png]', 'test_literal_legend_plus[png]', 'test_raw_secondary_curve_label[png]'}
results = {}
for arm, source, sha in [('parent', parent, os.environ['PRODUCT_PARENT']), ('candidate', product, os.environ['PRODUCT'])]:
    head = subprocess.check_output(['git', '-C', str(source), 'rev-parse', 'HEAD'], text=True).strip()
    assert head == sha
    work = tmp / ('independent-' + arm)
    work.mkdir()
    site = work / 'packages'
    evidence = out / arm
    evidence.mkdir()
    env = {**os.environ, 'PYTHONNOUSERSITE': '1', 'PYTHONDONTWRITEBYTECODE': '1', 'PYGMT_USE_EXTERNAL_DISPLAY': 'false'}
    for key in ('GMT_USERDIR', 'GMT_CACHEDIR', 'MPLCONFIGDIR', 'XDG_CACHE_HOME', 'TMPDIR'):
        directory = work / key
        directory.mkdir()
        env[key] = str(directory)
    with (evidence / 'install.log').open('wb') as stream:
        subprocess.run([sys.executable, '-m', 'pip', 'install', '--no-deps', '--target', str(site), str(source)],
                       cwd=work, env=env, stdout=stream, stderr=subprocess.STDOUT, check=True)
    env.update(PYTHONPATH=os.pathsep.join([str(source), str(site), str(harness)]), MEASURED_SOURCE=str(work),
               PYTEST_RECEIPT=str(evidence / 'reports.jsonl'), PYTEST_ADDOPTS='-p evidence_plugin')
    test_path = work / 'test_review_cases.py'
    shutil.copyfile(harness / test_path.name, test_path)
    assertion = ('import json, pathlib, pygmt, sys; from pygmt.clib import Session; '
                 'p=pathlib.Path(pygmt.__file__).resolve(); assert p == pathlib.Path(sys.argv[1],"pygmt/__init__.py").resolve(); '
                 'print(json.dumps(dict(pygmt=str(p), version=pygmt.__version__, python=sys.version))); pygmt.show_versions()')
    with (evidence / 'runtime.txt').open('wb') as stream:
        subprocess.run([sys.executable, '-c', assertion, str(source)], cwd=work, env=env, stdout=stream, stderr=subprocess.STDOUT, check=True)
    cmd = [sys.executable, '-m', 'pytest', '-c', str(source / 'pyproject.toml'), '--rootdir', str(work), '--reruns', '0',
           '-ra', f'--junitxml={evidence}/junit.xml', str(test_path)]
    with (evidence / 'pytest.log').open('wb') as stream:
        rc = subprocess.run(cmd, cwd=work, env=env, stdout=stream, stderr=subprocess.STDOUT).returncode
    observed = {}
    for item in ET.parse(evidence / 'junit.xml').iter('testcase'):
        name = item.get('name')
        assert name not in observed
        outcome = item.find('failure')
        observed[name] = dict(status='passed' if len(item) == 0 else item[0].tag,
                              message=outcome.get('message') if outcome is not None else None)
    figures = work / 'result_images'
    if figures.is_dir() and any(figures.iterdir()):
        with tarfile.open(evidence / 'images.tar.gz', 'w:gz') as t:
            t.add(figures, arcname='result_images')
    results[arm] = dict(commit=head, tree=subprocess.check_output(['git', '-C', str(source), 'rev-parse', 'HEAD^{tree}'], text=True).strip(),
                        test_sha256=hashlib.sha256(test_path.read_bytes()).hexdigest(), cmd=cmd, cwd=str(work), exit=rc, tests=observed)
    print(arm, head, rc, observed, flush=True)
(out / 'summary.json').write_text(json.dumps(results, indent=2) + '\n')
assert all(set(row['tests']) == names for row in results.values())
assert results['parent']['exit'] == 1 and all(t['status'] == 'failure' and 'GMTImageComparisonFailure: images not close' in t['message'] for t in results['parent']['tests'].values())
assert results['candidate']['exit'] == 0 and all(t['status'] == 'passed' for t in results['candidate']['tests'].values())
