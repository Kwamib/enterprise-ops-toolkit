import os
import shutil
import subprocess
import sys
from pathlib import Path

MODULE = Path(__file__).resolve().parents[1] / "stack_modules.py"


def ssh_username(folder, **environment):
    """Load a copy of stack_modules from folder, and return the SSH_USERNAME it sees."""
    shutil.copy(MODULE, folder)
    (folder / "cx_Oracle.py").write_text("")
    env = {key: value for key, value in os.environ.items() if key != "SSH_USERNAME"}
    result = subprocess.run(
        [sys.executable, "-c", "import stack_modules; print(stack_modules.SSH_USERNAME)"],
        cwd=folder, env={**env, **environment}, capture_output=True, text=True, check=True,
    )
    return result.stdout.strip()


def test_settings_are_read_from_env_file(tmp_path):
    (tmp_path / ".env").write_text("SSH_USERNAME=from_file\n")
    assert ssh_username(tmp_path) == "from_file"


def test_command_line_wins_over_env_file(tmp_path):
    (tmp_path / ".env").write_text("SSH_USERNAME=from_file\n")
    assert ssh_username(tmp_path, SSH_USERNAME="from_command") == "from_command"


def test_missing_env_file_is_fine(tmp_path):
    assert ssh_username(tmp_path) == ""