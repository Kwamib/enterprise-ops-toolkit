import logging
from types import SimpleNamespace

import pytest

import stack_modules as m

logger = logging.getLogger("test")


@pytest.fixture
def disk(monkeypatch):
    """Fake disk: / is 90% full, and nothing else is mounted. Records statuses and emails."""
    seen = SimpleNamespace(statuses=[], emails=[])

    monkeypatch.setattr(m.os.path, "ismount", lambda path: path == "/")
    monkeypatch.setattr(m.shutil, "disk_usage", lambda path: SimpleNamespace(total=100, used=90, free=10))
    monkeypatch.setattr(m, "log_operation", lambda **kwargs: seen.statuses.append(kwargs["STATUS"]))
    monkeypatch.setattr(m, "stack_emails", lambda **kwargs: seen.emails.append(kwargs["SUBJECT"]))
    return seen


def check(mount, threshold):
    return m.Disk_Maintenance_Check_On_Prem(logger=logger, DISK=mount, THRESHOLD=threshold)


def test_full_disk_sends_an_alert(disk):
    assert check("/", 85) is True
    assert len(disk.emails) == 1
    assert disk.statuses == ["PROCESSING", "COMPLETE"]


def test_disk_under_threshold_sends_nothing(disk):
    assert check("/", 95) is True
    assert disk.emails == []


def test_missing_mount_is_recorded_as_failed(disk):
    assert check("/nope", 85) is False
    assert disk.statuses == ["PROCESSING", "FAILED"]