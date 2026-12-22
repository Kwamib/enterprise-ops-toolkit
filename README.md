# Enterprise Operations Toolkit

[![Tests](https://github.com/Kwamib/enterprise-ops-toolkit/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/Kwamib/enterprise-ops-toolkit/actions/workflows/tests.yml)

Modular automation toolkit for enterprise system operations built with Bash and Python. Handles backup management, Oracle database administration (Data Pump export/import), disk monitoring with threshold-based alerting, automated patching, secure file transfer, and full database migration pipelines, with operation logging, email notifications, and colored terminal output.

## Features

- **File & Directory Backup**: Timestamped backups with pre/post disk utilization checks
- **Oracle Database Backup**: Automated Data Pump exports with parameter file generation and archive compression
- **Database Import**: Local and remote (cloud) import with schema remapping and validation
- **Database Migration**: End-to-end pipeline: backup → transfer → extract → import across environments
- **Backup Retention**: Optional cleanup of old database backups, with a preview, audit holds and a record of every deletion
- **Restore Test**: Restores the newest backup into a temporary schema and compares row counts
- **Disk Monitoring**: Threshold-based disk utilization checks with email alerting (supports automated continuous monitoring via the Python driver)
- **Automated Patching**: Ansible playbook with day and night patch windows, plus a Python command for servers without Ansible
- **Secure Copy**: SCP-based file transfer to remote servers with connection validation and directory provisioning
- **Operation Logging**: Backups, imports, disk checks and Python patching recorded in an Oracle table with unique IDs, timestamps and status (PROCESSING, then COMPLETE or FAILED)
- **Email Notifications**: Success/failure alerts sent to administrators with log file contents
- **Interactive Help**: Guided prompts when incorrect arguments are provided

## Architecture

```mermaid
flowchart TD
    User([Operator or cron])

    User --> Bash["ops_control.sh<br/>(Bash)"]
    User --> Driver["control_script_driver.py<br/>(Python)"]
    User --> Ansible["ansible/patch.yml<br/>(Ansible)"]
    Driver --> Modules["stack_modules.py"]

    Bash --> B1["Backup<br/>Database backup<br/>Database migration<br/>Restore test<br/>Retention<br/>Secure copy<br/>Disk check"]
    Modules --> P1["Backup<br/>Database backup<br/>Database import<br/>Compress and uncompress<br/>Disk monitoring<br/>Patching"]
    Ansible --> A1["Patching<br/>(recommended)"]

    B1 --> Oracle[("Oracle database<br/>Data Pump and<br/>operations log")]
    P1 --> Oracle
    B1 --> Remote["Remote servers<br/>(SSH and SCP)"]
    P1 --> Remote
    A1 --> Remote
    B1 --> Email["Email alerts<br/>(mailx or SMTP)"]
    P1 --> Email
```

## Project Structure

```
enterprise-ops-toolkit/
├── ops_control.sh                  # Bash control script (main entry point)
├── control_script_driver.py        # Python CLI driver
├── stack_modules.py                # Python module library
├── sql/                            # Creates the operations table
├── ansible/                        # Patching playbook, inventories and settings
├── tests/                          # Automated tests for both scripts
├── requirements.txt                # Python packages the scripts need
├── requirements-dev.txt            # The same, plus pytest
├── .env.example                    # Environment variable template
├── .gitignore                      # Excludes secrets, logs, dumps
└── README.md
```

## Quick Start

### 1. Clone the Repository

```bash
git clone https://github.com/Kwamib/enterprise-ops-toolkit.git
cd enterprise-ops-toolkit
pip install -r requirements.txt
```

### 2. Configure Environment

```bash
cp .env.example .env
# Edit .env with your actual values
```

### 3. Prepare the Oracle Database

The Bash script loads `oracle_env_<DB_NAME>.sh` from `SCRIPTS_DIR`. Create that file, even if it is empty.

If your schemas live in a pluggable database (PDB), name it in that file. Without this, `/ as sysdba` connects to the root and your schemas are not found. This works on Oracle 19c and newer:

```bash
export ORACLE_PDB_SID=YOUR_PDB
```

Then create the `operations` table, once:

```bash
export ORACLE_SID=YOUR_DB
export ORACLE_PDB_SID=YOUR_PDB   # only if you use a PDB
sqlplus / as sysdba @sql/create_operations.sql
```

Set `LOG_DIR` in `.env` to the folder that `DATA_PUMP_DIR` points to. In a PDB, it is different from the root's folder:

```sql
SELECT directory_path FROM dba_directories WHERE directory_name = 'DATA_PUMP_DIR';
```

For cloud imports into a PDB, set `REMOTE_PDB_NAME` in `.env`. `REMOTE_IMPORT_DIR` must be the folder that `DATA_PUMP_DIR` points to in that PDB.

The Python version logs in as `DB_USER`, so that account needs a password and its own `operations` table.

### 4. Run Operations (Bash)

```bash
# File/Directory Backup
./ops_control.sh backup /path/to/source OPERATOR /path/to/destination

# Oracle Database Backup (Data Pump Export)
./ops_control.sh database_backup SCHEMA_NAME OPERATOR /backup/location

# Disk Utilization Check
./ops_control.sh disk_utilization /u01

# Secure Copy to Remote Server
./ops_control.sh secure_copy /path/to/source OPERATOR /remote/destination

# Database Migration (Backup + Transfer + Import)
./ops_control.sh database_migration LOCAL OPERATOR SCHEMA_NAME /backup/location
```

### 5. Run Operations (Python)

```bash
# File Backup
python control_script_driver.py backup /path/to/source /path/to/destination OPERATOR

# Oracle Database Backup
python control_script_driver.py database_backup SCHEMA1,SCHEMA2 OPERATOR DBNAME

# Disk Check (Single)
python control_script_driver.py Disk_Maintenance_Check_On_Prem /u01 85

# Automated Disk Monitoring (Continuous)
python control_script_driver.py Auto_Disk_Monitoring

# Compress Files
python control_script_driver.py compress /path/to/file OPERATOR /destination

# Uncompress Files
python control_script_driver.py uncompress /path/to/archive OPERATOR /destination

# Database Import
python control_script_driver.py database_import /path/to/dumpfile OPERATOR DBNAME DIRECTORY

# Automated Patching
python control_script_driver.py patching "SERVER1,PATCH_A,SERVER2,PATCH_B" OPERATOR
```

## Operation Logging

Operations are recorded in an Oracle database table, from start to finish:

| OP_ID | OP_TYPE | START_TIME | END_TIME | STATUS |
|-------|---------|------------|----------|--------|
| 1797901519355405 | BACKUP | 2025-03-15 09:00:01 | 2025-03-15 09:05:32 | COMPLETE |
| 1797906019201377 | DATABASE_BACKUP | 2025-03-15 10:15:00 | 2025-03-15 10:22:18 | COMPLETE |
| 1797910519447102 | DATABASE_IMPORT | 2025-03-15 11:30:00 | - | PROCESSING |
| 1797919519883450 | PATCHING | 2025-03-15 14:00:00 | 2025-03-15 14:01:45 | FAILED |

## Backup Retention

Database backups are kept forever unless you set `RETENTION_DAYS` in `.env`. How long to keep them is a policy decision, so the script does not choose for you.

```bash
# List the backups that are old enough to delete
./ops_control.sh cleanup_backups /backup/location

# Delete them
./ops_control.sh cleanup_backups /backup/location confirm
```

- **Always kept:** the newest 3 backups for each schema and runner.
- **Audits:** to protect a backup, create a file with the same name plus `.hold` next to it. It is kept until you remove that file.
- **Records:** each cleanup is saved in the `operations` table, and every file name goes in `deletions.log` in `SCRIPT_HOME`. If the cleanup can't be recorded, nothing is deleted.

## Restore Test

A backup is only useful if it can be restored. This restores the newest backup into a temporary schema, compares the row count of every table with the backup log, then deletes the temporary schema:

```bash
./ops_control.sh verify_backup SCHEMA_NAME OPERATOR /backup/location
```

It exits with 1 and sends an alert if the backup is damaged or the counts don't match. The original schema is not touched. The database needs enough free space for a second copy.

## Automated Disk Monitoring

The Python driver supports continuous disk monitoring with configurable thresholds and alert intervals:

```python
# Alert thresholds and intervals
ALERT_THRESHOLDS = {
    "85": 5,   # Alert every 5 minutes when usage > 85%
    "95": 1,   # Alert every 1 minute when usage > 95%
}
```

Run in the background or via cron:

```bash
# Continuous monitoring (foreground)
python control_script_driver.py Auto_Disk_Monitoring

# Via cron (every 5 minutes)
*/5 * * * * cd /opt/scripts && python control_script_driver.py Disk_Maintenance_Check_On_Prem /u01 85
```

## Patching

There are two ways to patch servers. **Ansible is recommended.** The Python command is there for machines where Ansible can't be installed.

### With Ansible

```bash
pip install ansible
cp ansible/inventory.example.ini ansible/inventory.ini
# Edit inventory.ini and list your servers

# See what would change, without changing anything
ansible-playbook -i ansible/inventory.ini ansible/patch.yml --limit day --check

# Patch the daytime servers
ansible-playbook -i ansible/inventory.ini ansible/patch.yml --limit day
```

| Group | Patch window | Settings |
|-------|--------------|----------|
| `day` | 7:00 to 19:00 | `ansible/group_vars/day.yml` |
| `night` | 19:00 to 7:00 | `ansible/group_vars/night.yml` |

- **Choose packages:** list them in the group's settings file, with a version if you need an exact one, such as `nano-5.6.1`.
- **Add a server:** add its name to a group in `inventory.ini`.
- **Safety:** servers are patched one at a time, and the run stops at the first failure. Outside the patch window it refuses to run, unless you add `-e ignore_window=true`.

To run it on a schedule, use cron. This patches the night group every Tuesday at 22:00:

```bash
0 22 * * 2 cd /opt/scripts && ansible-playbook -i ansible/inventory.ini ansible/patch.yml --limit night
```

To try it without real servers, start two containers and use `ansible/practice.ini`:

```bash
docker run -d --name web01 rockylinux/rockylinux:9 sleep infinity
docker run -d --name db02 rockylinux/rockylinux:9 sleep infinity
ansible-playbook -i ansible/practice.ini ansible/patch.yml --limit day --check
```

### With Python

Connects over SSH to each named server. `PATCH_A` runs from 7:00 to 19:00 and `PATCH_B` from 19:00 to 7:00. Servers outside their window are skipped.

```bash
python control_script_driver.py patching "webserver01,PATCH_A,dbserver01,PATCH_B" OPERATOR
```

## Testing

The Python modules are tested with pytest. Oracle, SSH and the clock are faked, so the tests need no database or servers. GitHub Actions runs them on every pull request.

```bash
pip install -r requirements-dev.txt
python -m pytest -v
```

The Bash script is tested the same way. Those tests need Bash 4.4 or newer, so they are skipped on a Mac unless a newer Bash is installed (`brew install bash`).

## Prerequisites

- **OS:** Linux (RHEL/CentOS/Oracle Linux)
- **Database:** Oracle 12c+ with Data Pump utilities (expdp/impdp)
- **Python:** 3.12+ (packages are listed in `requirements.txt`)
- **Ansible:** only for patching with the playbook
- **Tools:** `mailx`, `scp`, `ssh`, `sqlplus`, `tar`, `gzip`, `df`
- **Permissions:** Oracle DBA privileges, SSH key access for remote operations

## Security

- No hardcoded credentials: all secrets loaded via environment variables or external config
- PEM key permissions enforced (`chmod 400`)
- SSH connection validation before file transfers
- The Bash script logs in with operating system authentication (`/ as sysdba`), so it stores no database password. For production, use an Oracle wallet with a limited backup account
- `.env` and credential files excluded via `.gitignore`

## Tech Stack

| Category | Tools |
|----------|-------|
| Languages | Bash, Python, YAML |
| Database | Oracle (Data Pump, SQL*Plus) |
| Monitoring | Disk utilization (df), threshold-based alerting |
| Automation | Ansible, cron, continuous monitoring loops |
| File Transfer | SCP, SSH |
| Notifications | mailx (Bash), smtplib (Python) |
| Logging | Oracle DB operation tracking, file-based logging |