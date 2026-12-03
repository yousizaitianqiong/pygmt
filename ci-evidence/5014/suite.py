"""Run the project entry point and repeat exact failure IDs against the fixed main."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tarfile
import xml.etree.ElementTree as ET


out = Path(os.environ['EVIDENCE'])
product = Path(os.environ['GITHUB_WORKSPACE']).resolve()
main = Path(os.environ['MAIN']).resolve()
harness = Path(__file__).resolve().parent
focus = 'pygmt/tests/test_plot.py::test_quoted_line_filename_and_label[png]'
additions = (
    'pygmt/tests/test_alias_system.py::test_legend_label_with_literal_plus',
    'pygmt/tests/test_colorbar.py::test_colorbar_category_labels[png-makecpt-Low,{},High]',
    'pygmt/tests/test_colorbar.py::test_colorbar_category_labels[png-grd2cpt-Low,{}]',
    'pygmt/tests/test_makecpt.py::test_makecpt_categorical_keys_from_file',
    'pygmt/tests/test_plot.py::test_plot_secondary_curve_label[png]',
    'pygmt/tests/test_text.py::test_text_escaped_printf_sign[png]',
)


def save(name, value):
    (out / name).write_text(json.dumps(value, indent=2) + '\n')


def git(source, *args):
    return subprocess.check_output(['git', '-C', str(source), *args], text=True).strip()


def execute(label, source, command, cwd):
    print(f'{label}: {command}', flush=True)
    env = dict(os.environ, PYTHONPATH=str(harness), MEASURED_SOURCE=str(source),
               PYTEST_RECEIPT=str(out / f'{label}.jsonl'), PYTEST_ADDOPTS='-p evidence_plugin',
               PYGMT_USE_EXTERNAL_DISPLAY='false')
    with (out / f'{label}.log').open('wb') as log, subprocess.Popen(command, cwd=cwd, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT) as process:
        assert process.stdout is not None
        for line in process.stdout:
            log.write(line)
            if label != 'main-collection':
                sys.stdout.buffer.write(line)
        status = process.wait()
    save(f'{label}-command.json', dict(command=command, cwd=str(cwd), source=str(source), exit=status))
    return status


def receipts(label):
    return [json.loads(line) for line in (out / f'{label}.jsonl').read_bytes().splitlines()]


def canonical(rows):
    items, = [row['items'] for row in rows if row['kind'] == 'collection']
    return {node: path + ('::' + node.split('::', 1)[1] if '::' in node else '') for node, path in items.items()}


def selections(label):
    rows = receipts(label)
    mapping = canonical(rows)
    failed = sorted({mapping[row['nodeid']] for row in rows if row['kind'] == 'report' and row['outcome'] == 'failed'})
    focus_calls = [row for row in rows if row['kind'] == 'report' and mapping[row['nodeid']] == focus and row['when'] == 'call']
    return rows, mapping, failed, focus_calls


def targeted(label, source, targets, collect=False):
    wd = source / ('ci-' + label)
    wd.mkdir()
    args = [sys.executable, '-m', 'pytest', '-c', str(source / 'pyproject.toml'), '--doctest-plus', '--reruns', '0', '-ra', f'--junitxml={out}/{label}.xml']
    if collect:
        args.extend(['--collect-only', '--pyargs', 'pygmt'])
    else:
        args.extend([str(source / node.split('::', 1)[0]) + ('::' + node.split('::', 1)[1] if '::' in node else '') for node in targets])
    status = execute(label, source, args, wd)
    image_dirs = [wd / name for name in ('results', 'result_images') if (wd / name).is_dir() and any((wd / name).iterdir())]
    if not collect and image_dirs:
        with tarfile.open(out / f'{label}-images.tar.gz', 'w:gz') as archive:
            for directory in image_dirs:
                archive.add(directory, arcname=directory.name)
    return status


def full():
    command = ['make', 'test', f'PYTEST_EXTRA=-r P --reruns 2 --junitxml={out}/candidate-suite.xml']
    code = execute('candidate-suite', product, command, product)
    images = product / 'tmp-test-dir-with-unique-name/results'
    if images.is_dir():
        with tarfile.open(out / 'candidate-suite-images.tar.gz', 'w:gz') as archive:
            archive.add(images, arcname='results')
    rows, ids, failures, calls = selections('candidate-suite')
    junit = ET.parse(out / 'candidate-suite.xml')
    tests = [x for x in junit.iter('testcase') if x.get('classname', '').endswith('test_plot') and x.get('name') == focus.split('::')[1]]
    exits = [r for r in rows if r['kind'] == 'exit']
    summary: dict[str, object] = dict(make_exit=code, pytest=exits, collection_count=len(ids), failed_ids=failures, focus=focus,
                   focus_calls=calls, focus_junit=[ET.tostring(x, encoding='unicode') for x in tests],
                   rerun_reports=sum(r.get('outcome') == 'rerun' for r in rows))
    added = {}
    for target in additions:
        path, name = target.split('::', 1)
        classname = path.removesuffix('.py').replace('/', '.')
        nodeids = [node for node, canonical_id in ids.items() if canonical_id == target]
        reports = [r for r in rows if r['kind'] == 'report' and r['nodeid'] in nodeids and r['when'] == 'call']
        cases = [case for case in junit.iter('testcase') if (case.get('classname'), case.get('name')) == (classname, name)]
        added[target] = dict(collected=nodeids, calls=reports, junit=[ET.tostring(case, encoding='unicode') for case in cases],
                             passed=len(nodeids) == len(reports) == len(cases) == 1 and reports[0]['outcome'] == 'passed'
                             and reports[0]['wasxfail'] is None and len(cases[0]) == 0)
    summary['added_cases'] = added
    save('suite-summary.json', summary)
    valid_focus = len(tests) == 1 and len(tests[0]) == 0 and any(r['outcome'] == 'passed' for r in calls)
    return code or int(not all(case['passed'] for case in added.values()) or not valid_focus or len(exits) != 1 or exits[0]['exit'] != 0)


def replay():
    _, _, failures, _ = selections('candidate-suite')
    targets = sorted(set([focus, *failures]))
    candidate_code = targeted('candidate-paired', product, targets)
    candidate_rows = receipts('candidate-paired')
    assert set(canonical(candidate_rows).values()) == set(targets)
    assert git(main, 'rev-parse', 'HEAD') == os.environ['BASE']
    if execute('main-reinstall', main, ['make', 'install'], main):
        sys.exit('main installation failed')
    assert targeted('main-collection', main, [], collect=True) == 0
    original_ids = set(canonical(receipts('main-collection')).values())
    native = [node for node in targets if node in original_ids]
    new = [node for node in targets if node not in original_ids]
    result = dict(candidate=targets, candidate_exit=candidate_code, full_suite_failed=failures,
                  fixed_main=os.environ['BASE'], main_native=native, main_with_candidate_tests=new)
    if native:
        result['main_native_exit'] = targeted('main-native', main, native)
        assert set(canonical(receipts('main-native')).values()) == set(native)
    if new:
        assert all(node.startswith('pygmt/tests/') for node in new), new
        changed = subprocess.check_output(['git', '-C', str(main), 'diff', '--no-renames', '--name-only', '-z',
                                           'HEAD', os.environ['PRODUCT'], '--', 'pygmt/tests']).decode().split('\0')[:-1]
        assert changed and all(not path.startswith('pygmt/tests/baseline/') for path in changed)
        git(main, 'restore', '--source=' + os.environ['PRODUCT'], '--staged', '--worktree', '--', *changed)
        assert not git(main, 'diff', '--cached', '--name-only', 'HEAD', '--', '.', ':(exclude)pygmt/tests')
        assert not git(main, 'diff', '--name-only', os.environ['PRODUCT'], '--', 'pygmt/tests')
        assert not git(main, 'diff', '--name-only', 'HEAD', '--', '.', ':(exclude)pygmt/tests')
        result['combined_tree'] = git(main, 'write-tree')
        result['candidate_tests_tree'] = git(product, 'rev-parse', 'HEAD:pygmt/tests')
        result['main_with_candidate_tests_exit'] = targeted('main-new-tests', main, new)
        assert set(canonical(receipts('main-new-tests')).values()) == set(new)
    save('paired-selection.json', result)
    print(json.dumps(result), flush=True)
    if focus not in new or result.get('main_with_candidate_tests_exit') != 1:
        return 1
    cases = ET.parse(out / 'main-new-tests.xml').findall('.//testcase')
    failures = [case.find('failure') for case in cases if case.get('classname') == 'pygmt.tests.test_plot' and case.get('name') == focus.split('::')[1]]
    assert len(failures) == 1 and failures[0] is not None
    diagnostic = failures[0].get('message', '')
    assert 'status code 72' in diagnostic and r'Cannot find/read fixed point file mark\234s.txt' in diagnostic, diagnostic
    return candidate_code


sys.exit(full() if sys.argv[1] == 'full' else replay())
