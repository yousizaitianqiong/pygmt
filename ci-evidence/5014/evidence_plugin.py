"""Record real collection, outcomes and exit status without altering pytest selection."""

import json
import os
from pathlib import Path


root = Path(os.environ['MEASURED_SOURCE']).resolve()
output = Path(os.environ['PYTEST_RECEIPT'])


def record(**values):
    with output.open('a', encoding='utf-8') as stream:
        stream.write(json.dumps(values, ensure_ascii=False) + '\n')


def pytest_collection_finish(session):
    items = {}
    for item in session.items:
        path = Path(item.path).resolve()
        items[item.nodeid] = path.relative_to(root).as_posix() if path.is_relative_to(root) else str(path)
    record(kind='collection', cwd=str(session.config.invocation_params.dir), rootdir=str(session.config.rootpath), items=items)


def pytest_runtest_logreport(report):
    record(kind='report', nodeid=report.nodeid, when=report.when, outcome=report.outcome,
           wasxfail=str(report.wasxfail) if hasattr(report, 'wasxfail') else None)


def pytest_collectreport(report):
    if report.failed:
        record(kind='collection-error', nodeid=report.nodeid, error=str(report.longrepr))


def pytest_sessionfinish(session, exitstatus):
    record(kind='exit', exit=int(exitstatus), collected=session.testscollected, failed=session.testsfailed)
