"""Keeps private data out of the log of the tests on the real districts.

Generated names and reserved numbers are private, and the log of a CI run of this repository is
public. A failing test prints the values that it compared, the arguments of every function on
the way, and what had been captured. So for these tests only the places in the code and the kind
of error are printed. NAVMAP_SHOW_PRIVATE=1 shows everything, for work on one's own machine.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

PRIVATE = {"test_m04_acceptance.py"}


def places(error: pytest.ExceptionInfo) -> str:
    """Files, lines and kinds of error, without any value and without the message."""
    lines, problem = [], error.value
    while problem is not None:
        lines.append(f"{type(problem).__name__} (its message and values are private, see conftest.py)")
        step = problem.__traceback__
        while step is not None:
            code = step.tb_frame.f_code
            lines.append(f"  {Path(code.co_filename).name}:{step.tb_lineno} in {code.co_name}")
            step = step.tb_next
        problem = problem.__cause__ or problem.__context__
    return "\n".join(lines)


@pytest.hookimpl(wrapper=True)
def pytest_runtest_makereport(item, call):
    report = yield
    if report.failed and item.path.name in PRIVATE and os.environ.get("NAVMAP_SHOW_PRIVATE") != "1":
        report.longrepr = places(call.excinfo)
        report.sections = []
    return report
