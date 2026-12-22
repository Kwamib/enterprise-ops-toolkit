import logging
import tarfile
from pathlib import Path
from types import SimpleNamespace

import pytest

import stack_modules as m

logger = logging.getLogger("test")


@pytest.fixture
def oracle(monkeypatch, tmp_path):
    """Fake expdp and impdp. BAD always fails, and SALES exports no dump file."""
    calls = SimpleNamespace(imported=[], emails=[])

    def fake_run(command, **kwargs):
        parfile = Path(command.split("parfile=")[1])
        settings = dict(line.split("=", 1) for line in parfile.read_text().splitlines())
        schema = settings["SCHEMAS"]

        if schema == "BAD":
            return SimpleNamespace(returncode=1)

        (tmp_path / settings["LOGFILE"]).write_text("fake log")
        if command.startswith("impdp"):
            calls.imported.append((schema, settings["DIRECTORY"]))
        elif schema != "SALES":
            (tmp_path / settings["DUMPFILE"]).write_text("fake dump")
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(m.subprocess, "run", fake_run)
    monkeypatch.setattr(m.time, "sleep", lambda seconds: None)
    monkeypatch.setattr(m, "BASE_DIR", str(tmp_path))
    monkeypatch.setattr(m, "PAR_FILE_PATH", str(tmp_path))
    monkeypatch.setattr(m, "stack_emails", lambda **kwargs: calls.emails.append(kwargs["SUBJECT"]))
    return calls


def backup(*schemas):
    return m.database_backup(logger=logger, RUNNER="ME", SCHEMAS=list(schemas), DB_NAME="MYDB")


def restore(archive, runner="ME"):
    return m.database_import(logger=logger, DUMPFILE=str(archive), RUNNER=runner, DB_NAME="MYDB", DIRECTORY="MY_DIR")


def make_archive(folder, *names):
    archive = folder / "archive.tar.gz"
    with tarfile.open(archive, "w:gz") as tar:
        for name in names:
            dump = folder / name
            dump.write_text("fake dump")
            tar.add(dump, arcname=name)
    return archive


def test_backup_makes_an_archive(oracle, tmp_path):
    assert backup("HR") is True
    assert len(list(tmp_path.glob("archive_ME_*.tar.gz"))) == 1


def test_failed_compression_is_not_a_success(oracle):
    assert backup("SALES") is False
    assert oracle.emails == []


def test_failed_export_does_not_stop_other_backups(oracle, tmp_path):
    assert backup("BAD", "HR") is False
    assert len(list(tmp_path.glob("archive_ME_*.tar.gz"))) == 1


def test_import_ignores_old_dumps_in_the_folder(oracle, tmp_path):
    (tmp_path / "expdp_OLD_dump_ME_1.dmp").write_text("old")
    archive = make_archive(tmp_path, "expdp_HR_dump_ME_2.dmp")

    assert restore(archive) is True
    assert oracle.imported == [("HR", "MY_DIR")]


def test_import_ignores_other_runners(oracle, tmp_path):
    archive = make_archive(tmp_path, "expdp_HR_dump_ME_2.dmp", "expdp_PAYMENTS_dump_BOB_2.dmp")

    assert restore(archive) is True
    assert oracle.imported == [("HR", "MY_DIR")]


def test_import_with_no_matching_dumps_fails(oracle, tmp_path):
    archive = make_archive(tmp_path, "expdp_HR_dump_ME_2.dmp")

    assert restore(archive, runner="SARAH") is False
    assert oracle.imported == []


def test_failed_import_does_not_stop_the_others(oracle, tmp_path):
    archive = make_archive(tmp_path, "expdp_BAD_dump_ME_2.dmp", "expdp_HR_dump_ME_2.dmp")

    assert restore(archive) is False
    assert oracle.imported == [("HR", "MY_DIR")]
    