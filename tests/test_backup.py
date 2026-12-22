import logging

import stack_modules as m

logger = logging.getLogger("test")


def test_file_is_copied(tmp_path):
    source = tmp_path / "a.txt"
    source.write_text("hello")
    copy = tmp_path / "copy.txt"

    result = m.backup(logger=logger, SOURCE=str(source), DESTINATION=str(copy))

    assert result is True
    assert copy.read_text() == "hello"


def test_folder_is_copied(tmp_path):
    source = tmp_path / "data"
    source.mkdir()
    (source / "a.txt").write_text("hello")
    copy = tmp_path / "copy"

    result = m.backup(logger=logger, SOURCE=str(source), DESTINATION=str(copy))

    assert result is True
    assert (copy / "a.txt").read_text() == "hello"


def test_missing_source_fails(tmp_path):
    result = m.backup(logger=logger, SOURCE=str(tmp_path / "nope"), DESTINATION=str(tmp_path / "copy"))

    assert result is False