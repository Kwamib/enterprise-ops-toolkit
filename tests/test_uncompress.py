import gzip
import logging

import stack_modules as m

logger = logging.getLogger("test")


def test_gz_is_really_extracted(tmp_path):
    source = tmp_path / "a.txt.gz"
    with gzip.open(source, "wb") as f:
        f.write(b"hello")
    out = tmp_path / "out"
    out.mkdir()

    result = m.G_Unzipp(logger=logger, FILE_PATH=str(source), RUNNER="ME", DESTINATION=str(out))

    assert result == str(out / "a.txt")
    assert (out / "a.txt").read_bytes() == b"hello"


def test_missing_file_fails(tmp_path):
    result = m.G_Unzipp(logger=logger, FILE_PATH=str(tmp_path / "missing.gz"), RUNNER="ME", DESTINATION=str(tmp_path))

    assert not result