"""Run ops_control.sh with fake Oracle, SSH and system commands."""
import os
import subprocess
import tarfile
from pathlib import Path
from types import SimpleNamespace

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "ops_control.sh"

new_enough = subprocess.run(["bash", "-c", "(( BASH_VERSINFO[0] * 100 + BASH_VERSINFO[1] >= 404 ))"]).returncode == 0
pytestmark = pytest.mark.skipif(not new_enough, reason="ops_control.sh needs Bash 4.4 or newer")

# Each fake command is a small Bash script. $T is the test's own folder.
FAKES = {
    # One disk, mounted at /data and 10% full
    "df": 'echo "Filesystem Size Used Avail Use% Mounted"; echo "disk 100 10 90 10% /data"',
    # Says the database is open, and records each status for the operations table
    "sqlplus": """sql=$(cat)
case "$sql" in
    *'v$instance'*) echo OPEN ;;
    *) grep -oE "PROCESSING|COMPLETE|FAILED" <<< "$sql" >> "$T/statuses" ;;
esac""",
    # Reads the email and throws it away
    "mailx": "cat > /dev/null",
    # Says the database is running
    "ps": 'echo "oracle 1 1 0 0 ? 0 ora_pmon_MYDB"',
    # Writes a fake dump file, but fails for a schema called BAD
    "expdp": """par=${1#parfile=}
schema=$(grep ^schemas= "$par" | cut -d= -f2)
echo "$schema" >> "$T/exported"
[[ $schema == BAD ]] && exit 1
echo dump > "$T/logs/$(grep ^dumpfile= "$par" | cut -d= -f2)"
echo "successfully completed" """,
}


@pytest.fixture
def ops(tmp_path):
    for folder in ("bin", "logs", "work", "scripts"):
        (tmp_path / folder).mkdir()
    for name, body in FAKES.items():
        fake = tmp_path / "bin" / name
        fake.write_text("#!/usr/bin/env bash\n" + body + "\n")
        fake.chmod(0o755)
    (tmp_path / "scripts" / "oracle_env_MYDB.sh").write_text("")

    env = {
        **os.environ,
        "T": str(tmp_path),
        "PATH": "{}:{}".format(tmp_path / "bin", os.environ["PATH"]),
        "DB_NAME": "MYDB",
        "SCRIPTS_DIR": str(tmp_path / "scripts"),
        "SCRIPT_HOME": str(tmp_path / "scripts"),
        "LOG_DIR": str(tmp_path / "logs"),
        "DISK_THRESHOLD": "80",
        "ALERT_EMAIL": "a@b.c",
    }

    def run(*args):
        """Run the script and return its exit code."""
        return subprocess.run(
            ["bash", str(SCRIPT), *map(str, args)],
            cwd=tmp_path / "work", env=env, stdin=subprocess.DEVNULL, capture_output=True,
        ).returncode

    def recorded(name):
        """The lines the fake commands wrote to a file."""
        path = tmp_path / name
        return path.read_text().split() if path.exists() else []

    return SimpleNamespace(run=run, recorded=recorded, folder=tmp_path)


def test_file_backup_goes_to_the_destination(ops):
    source = ops.folder / "a.txt"
    source.write_text("hello")
    out = ops.folder / "My Backups"

    assert ops.run("backup", source, "ME", out) == 0
    assert [f.read_text() for f in out.rglob("a.txt_*")] == ["hello"]
    assert ops.recorded("statuses") == ["PROCESSING", "COMPLETE"]


def test_backup_rejects_an_unsafe_runner(ops):
    source = ops.folder / "a.txt"
    source.write_text("hello")
    out = ops.folder / "out"

    assert ops.run("backup", source, "MARY ANN", out) == 1
    assert not out.exists()


def test_database_backup_goes_to_the_destination(ops):
    out = ops.folder / "My Backups"

    assert ops.run("database_backup", "HR", "ME", out) == 0
    with tarfile.open(next(out.glob("*.tar.gz"))) as tar:
        assert any(name.endswith(".dmp") for name in tar.getnames())
    assert ops.recorded("statuses") == ["PROCESSING", "COMPLETE"]


def test_database_backup_leaves_no_parameter_file(ops):
    assert ops.run("database_backup", "HR", "ME", ops.folder / "out") == 0
    assert list((ops.folder / "work").iterdir()) == []


def test_failed_export_is_recorded(ops):
    assert ops.run("database_backup", "BAD", "ME", ops.folder / "out") == 1
    assert ops.recorded("statuses") == ["PROCESSING", "FAILED"]


@pytest.mark.parametrize("schema, runner", [("HR", "MARY ANN"), ("HR;DROP", "ME")])
def test_database_backup_rejects_unsafe_names(ops, schema, runner):
    assert ops.run("database_backup", schema, runner, ops.folder / "out") == 1
    assert ops.recorded("exported") == []