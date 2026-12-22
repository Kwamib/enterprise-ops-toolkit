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
    # Says the database is open (unless the test makes a db_closed file), and
    # records each status for the operations table
    "sqlplus": """sql=$(cat)
case "$sql" in
    *'v$instance'*) [[ -f "$T/db_closed" ]] && echo MOUNTED || echo OPEN ;;
    *COUNT*) echo 1 ;;
    *DROP*) grep -oE "DROP USER [A-Z_]+" <<< "$sql" >> "$T/dropped" ;;
    *) grep -oE "PROCESSING|COMPLETE|FAILED" <<< "$sql" >> "$T/statuses" ;;
esac""",
    # Records the subject of the email, and sends nothing
    "mailx": 'cat > /dev/null; echo "$2" >> "$T/emails"',
    # Says the database is running, unless the test makes a db_down file
    "ps": '[[ -f "$T/db_down" ]] || echo "oracle 1 1 0 0 ? 0 ora_pmon_MYDB"',
    # Writes a fake dump file, but fails for a schema called BAD
    "expdp": """par=${1#parfile=}
schema=$(grep ^schemas= "$par" | cut -d= -f2)
echo "$schema" >> "$T/exported"
[[ $schema == BAD ]] && exit 1
echo dump > "$T/logs/$(grep ^dumpfile= "$par" | cut -d= -f2)"
echo '. . exported "HR"."EMPLOYEES"  5.5 KB  2 rows'
echo "successfully completed" """,
    # Records what was imported, but fails for a schema called NOIMPORT
    "impdp": """par=${1#parfile=}
schema=$(grep ^SCHEMAS= "$par" | cut -d= -f2)
echo "$schema" >> "$T/imported"
echo "$ORACLE_PDB_SID" >> "$T/pdb"
rows=2
[[ -f "$T/lost_row" ]] && rows=1
echo ". . imported \\"COPY\\".\\"EMPLOYEES\\"  5.5 KB  $rows rows"
result="successfully completed"
[[ $schema == NOIMPORT ]] && result="ORA-31626: job does not exist"
echo "$result" | tee "$T/remote/$(grep ^LOGFILE= "$par" | cut -d= -f2)" """,
    # Runs the "remote" command on this machine
    "ssh": """while [[ $1 != *@* ]]; do shift; done
shift
bash -c "$*" """,
    # Copies the file into the "cloud server" folder
    "scp": 'cp "${@: -2:1}" "$T/remote/"',
    # Sets up Oracle on the cloud server. Nothing to do here
    "oraenv": ":",
}


@pytest.fixture
def ops(tmp_path):
    for folder in ("bin", "logs", "remote", "work", "scripts"):
        (tmp_path / folder).mkdir()
    for name, body in FAKES.items():
        fake = tmp_path / "bin" / name
        fake.write_text("#!/usr/bin/env bash\n" + body + "\n")
        fake.chmod(0o755)
    (tmp_path / "scripts" / "oracle_env_MYDB.sh").write_text("")
    (tmp_path / "key.pem").write_text("")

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
        "REMOTE_HOST": "cloud",
        "REMOTE_IMPORT_DIR": str(tmp_path / "remote"),
        "PEM_FILE_PATH": str(tmp_path / "key.pem"),
        "REMOTE_PDB_NAME": "CLOUDPDB",
    }

    def run(*args):
        """Run the script and return its exit code."""
        result = subprocess.run(
            ["bash", str(SCRIPT), *map(str, args)],
            cwd=tmp_path / "work", env=env, stdin=subprocess.DEVNULL, capture_output=True,
        )
        (tmp_path / "output").write_bytes(result.stdout)
        return result.returncode

    def recorded(name):
        """The lines the fake commands wrote to a file."""
        path = tmp_path / name
        return path.read_text().split() if path.exists() else []

    return SimpleNamespace(run=run, recorded=recorded, folder=tmp_path, env=env)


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


def test_backup_name_includes_the_schema(ops):
    out = ops.folder / "out"

    assert ops.run("database_backup", "HR SALES", "ME", out) == 0
    assert len(list(out.glob("expdp_backup_HR_ME_*.tar.gz"))) == 1
    assert len(list(out.glob("expdp_backup_SALES_ME_*.tar.gz"))) == 1


def test_local_migration(ops):
    assert ops.run("database_migration", "LOCAL", "ME", "HR", ops.folder / "out") == 0
    assert ops.recorded("imported") == ["HR"]

    assert list((ops.folder / "logs").glob("expdp_*")) == []
    assert len(list((ops.folder / "out").glob("*.tar.gz"))) == 1


@pytest.mark.parametrize("schema", ["HR", "APP_DATA", "OPS_APP_DATA"])
def test_cloud_migration_imports_only_the_new_dump(ops, schema):
    (ops.folder / "remote" / "expdp_OLD_ME_20200101000000.dmp").write_text("old")

    assert ops.run("database_migration", "CLOUD", "ME", schema, ops.folder / "out") == 0
    assert ops.recorded("imported") == [schema]
    assert ops.recorded("pdb") == ["CLOUDPDB"]


def test_failed_cloud_import_is_recorded(ops):
    assert ops.run("database_migration", "CLOUD", "ME", "NOIMPORT", ops.folder / "out") == 1
    assert ops.recorded("statuses")[-1] == "FAILED"


@pytest.mark.parametrize("problem, message", [("db_down", "not running"), ("db_closed", "not open")])
def test_unavailable_database_is_reported(ops, problem, message):
    (ops.folder / problem).touch()

    assert ops.run("database_backup", "HR", "ME", ops.folder / "out") == 1
    assert message in (ops.folder / "scripts" / "failures.log").read_text()
    assert message in (ops.folder / "emails").read_text()


@pytest.mark.parametrize("running, code", [(["MYDB", "MYDB2"], 0), (["MYDB2"], 1)])
def test_similar_database_names_are_not_confused(ops, running, code):
    lines = ["echo oracle 1 1 0 0 x 0 ora_pmon_" + name for name in running]
    (ops.folder / "bin" / "ps").write_text("\n".join(["#!/usr/bin/env bash"] + lines) + "\n")

    assert ops.run("database_backup", "HR", "ME", ops.folder / "out") == code


@pytest.mark.parametrize("days, code, expected", [
    ("14", 0, ["expdp_backup_HR_ME_20200101000000.tar.gz"]),
    ("", 0, []),
    ("abc", 1, []),
])
def test_cleanup_preview(ops, days, code, expected):
    out = ops.folder / "out"
    out.mkdir()
    # Five old backups: the newest 3 are kept, and one of the others is on hold
    names = ["expdp_backup_HR_ME_2020010{}000000.tar.gz".format(day) for day in range(1, 6)]
    # Four recent backups, and one with the old style of name
    names += ["expdp_backup_SALES_ME_2099010{}000000.tar.gz".format(day) for day in range(1, 5)]
    names += ["expdp_backup_ME_20200101000000.tar.gz"]
    for name in names:
        (out / name).touch()
    (out / (names[1] + ".hold")).touch()
    ops.env["RETENTION_DAYS"] = days

    assert ops.run("cleanup_backups", out) == code
    lines = (ops.folder / "output").read_text().splitlines()
    assert [Path(line).name for line in lines if line.startswith("WOULD DELETE")] == expected
    assert all((out / name).exists() for name in names)


@pytest.mark.parametrize("word, database_up, code, files_left", [
    ("confirm", True, 0, 4),
    ("confirm", False, 1, 5),
    ("yes", True, 1, 5),
])
def test_cleanup_deletes_only_with_confirm_and_a_record(ops, word, database_up, code, files_left):
    out = ops.folder / "out"
    out.mkdir()
    names = ["expdp_backup_HR_ME_2020010{}000000.tar.gz".format(day) for day in range(1, 6)]
    for name in names:
        (out / name).touch()
    (out / (names[1] + ".hold")).touch()
    if not database_up:
        (ops.folder / "bin" / "sqlplus").write_text("#!/usr/bin/env bash\nexit 1\n")
    ops.env["RETENTION_DAYS"] = "14"

    assert ops.run("cleanup_backups", out, word) == code
    assert len(list(out.glob("*.tar.gz"))) == files_left
    if code == 0:
        assert not (out / names[0]).exists()
        assert names[0] in (ops.folder / "scripts" / "deletions.log").read_text()
        assert ops.recorded("statuses") == ["PROCESSING", "COMPLETE"]


@pytest.mark.parametrize("lost_row, code, status", [(False, 0, "COMPLETE"), (True, 1, "FAILED")])
def test_verify_backup_compares_row_counts(ops, lost_row, code, status):
    out = ops.folder / "out"
    assert ops.run("database_backup", "HR", "ME", out) == 0
    if lost_row:
        (ops.folder / "lost_row").touch()

    assert ops.run("verify_backup", "HR", "ME", out) == code
    assert ops.recorded("statuses")[-1] == status
    assert set(ops.recorded("dropped")) == {"DROP", "USER", "HR_ME_VERIFY"}


def test_verify_backup_needs_a_backup(ops):
    assert ops.run("verify_backup", "HR", "ME", ops.folder / "out") == 1