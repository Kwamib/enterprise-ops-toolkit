import runpy
import sys
import tarfile
from pathlib import Path

import pytest

import stack_modules as m

DRIVER = Path(__file__).resolve().parents[1] / "control_script_driver.py"


@pytest.fixture(autouse=True)
def logs_in_temp_folder(monkeypatch, tmp_path):
    monkeypatch.setattr(m, "LOG_DIR", str(tmp_path))


def run_driver(monkeypatch, *args):
    """Run the driver like the command line does, and return its exit code."""
    monkeypatch.setattr(sys, "argv", ["control_script_driver.py", *args])
    try:
        runpy.run_path(str(DRIVER), run_name="__main__")
    except SystemExit as e:
        return e.code
    return 0


def test_compress_several_files(monkeypatch, tmp_path):
    for name in ("a.txt", "b.txt"):
        (tmp_path / name).write_text(name)
    out = tmp_path / "out"
    out.mkdir()

    files = "{0}/a.txt,{0}/b.txt".format(tmp_path)
    assert run_driver(monkeypatch, "compress", files, "ME", str(out)) == 0

    with tarfile.open(next(out.glob("*.tar.gz"))) as tar:
        assert sorted(tar.getnames()) == ["a.txt", "b.txt"]


def test_failed_compress_returns_1(monkeypatch, tmp_path):
    assert run_driver(monkeypatch, "compress", str(tmp_path / "nope"), "ME", str(tmp_path)) == 1


@pytest.mark.parametrize("action", [
    "backup", "database_backup", "Disk_Maintenance_Check_On_Prem", "compress",
    "uncompress", "database_import", "patching", "not_an_action",
])
def test_wrong_arguments_return_1(monkeypatch, action):
    assert run_driver(monkeypatch, action) == 1