import datetime
import logging
from types import SimpleNamespace

import pytest

import stack_modules as m

logger = logging.getLogger("test")


@pytest.fixture
def ssh(monkeypatch):
    """Fake ssh: records which server was contacted, and fails for web02."""
    contacted = []

    def fake_run(command, **kwargs):
        login = next(part for part in command if "@" in part)
        server = login.split("@")[1]
        contacted.append(server)
        return SimpleNamespace(returncode=255 if server == "web02" else 0, stdout="")

    monkeypatch.setattr(m.subprocess, "run", fake_run)
    monkeypatch.setattr(m, "SSH_USERNAME", "me")
    monkeypatch.setattr(m, "SSH_KEY_PATH", "/tmp/key")
    monkeypatch.setattr(m, "stack_emails", lambda **kwargs: None)
    return contacted


def set_hour(monkeypatch, hour):
    """Fake the clock, so tests don't depend on the time of day."""

    class FakeDatetime(datetime.datetime):
        @classmethod
        def now(cls, tz=None):
            return cls(2026, 1, 1, hour)

    monkeypatch.setattr(m.datetime, "datetime", FakeDatetime)


def patch(*servers):
    return m.patch_server(server_list=list(servers), RUNNER="ME", logger=logger)


def test_each_named_server_is_contacted(ssh, monkeypatch):
    set_hour(monkeypatch, 10)
    assert patch("web01", "PATCH_A", "web03", "PATCH_A") is True
    assert ssh == ["web01", "web03"]


def test_one_failure_does_not_stop_the_rest(ssh, monkeypatch):
    set_hour(monkeypatch, 10)
    assert patch("web01", "PATCH_A", "web02", "PATCH_A", "web03", "PATCH_A") is False
    assert ssh == ["web01", "web02", "web03"]


def test_only_patch_a_runs_in_the_day(ssh, monkeypatch):
    set_hour(monkeypatch, 10)
    assert patch("web01", "PATCH_A", "db01", "PATCH_B") is True
    assert ssh == ["web01"]


def test_only_patch_b_runs_at_night(ssh, monkeypatch):
    set_hour(monkeypatch, 22)
    assert patch("web01", "PATCH_A", "db01", "PATCH_B") is True
    assert ssh == ["db01"]


def test_unknown_patch_type_fails(ssh, monkeypatch):
    set_hour(monkeypatch, 10)
    assert patch("web01", "PATCH_C") is False
    assert ssh == []
    