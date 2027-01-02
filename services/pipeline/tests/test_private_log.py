"""The tests on the real districts print no private value when they fail (conftest.py)."""

import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).parent
SECRET = "Rue du Secret 41B"
FAILING = f'''
import logging, pytest
def deep(address): raise KeyError(address)
def export(address):
    try: deep(address)
    except KeyError as error: raise RuntimeError("no road for " + address) from error
@pytest.fixture
def broken(): deep("{SECRET}")
def test_crash(): print("{SECRET}"); logging.warning("{SECRET}"); export("{SECRET}")
def test_compare(): assert ["{SECRET}"] == [], "{SECRET}"
def test_fixture(broken): pass
'''


def run(folder: Path, name: str, **environment: str) -> str:
    (folder / "conftest.py").write_text((HERE / "conftest.py").read_text(encoding="utf-8"), encoding="utf-8")
    (folder / name).write_text(FAILING, encoding="utf-8")
    environment = {k: v for k, v in os.environ.items() if k != "NAVMAP_SHOW_PRIVATE"} | environment
    done = subprocess.run([sys.executable, "-m", "pytest", "-q", "-rA", "--showlocals", "-p", "no:cacheprovider",
                           str(folder / name)], capture_output=True, text=True, cwd=folder, env=environment)
    assert done.returncode == 1 and "2 failed, 1 error" in done.stdout, done.stdout
    return done.stdout + done.stderr


def test_a_failure_shows_the_places_and_no_value(tmp_path):
    shown = run(tmp_path, "test_m04_acceptance.py")
    assert SECRET not in shown and "Secret" not in shown
    assert "RuntimeError" in shown and "KeyError" in shown and "test_m04_acceptance.py:3 in deep" in shown


def test_other_tests_and_work_on_ones_own_machine_show_everything(tmp_path):
    assert SECRET in run(tmp_path, "test_m04_acceptance.py", NAVMAP_SHOW_PRIVATE="1")
    (tmp_path / "other").mkdir()
    assert SECRET in run(tmp_path / "other", "test_other.py")
