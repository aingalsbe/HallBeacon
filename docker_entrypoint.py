"""Ensure /app/data is writable by appuser, then drop privileges and exec CMD."""

import os
from pathlib import Path
import pwd
import sys


DATA_DIR_MODE = 0o750
DATA_FILE_MODE = 0o640


def apply_data_permissions(data_dir: Path, uid: int, gid: int) -> None:
    """Own data files as appuser with least-privilege modes.

    Directories are 0750 and files 0640 so Gunicorn workers running as
    appuser can read and write SQLite/WAL files. Host-side root backups
    can still read the same files.
    """
    data_dir.mkdir(parents=True, exist_ok=True)
    targets = [data_dir, *data_dir.rglob("*")]
    for path in targets:
        try:
            os.chown(path, uid, gid)
        except OSError:
            pass
        try:
            if path.is_dir():
                os.chmod(path, DATA_DIR_MODE)
            else:
                os.chmod(path, DATA_FILE_MODE)
        except OSError:
            pass


def main():
    pw = pwd.getpwnam("appuser")
    data_dir = Path(os.environ.get("DATA_DIR", "/app/data"))

    if os.geteuid() == 0:
        apply_data_permissions(data_dir, pw.pw_uid, pw.pw_gid)

        os.setgroups([])
        os.setgid(pw.pw_gid)
        os.setuid(pw.pw_uid)
        os.environ["HOME"] = pw.pw_dir
        os.environ["USER"] = pw.pw_name

    if len(sys.argv) < 2:
        raise SystemExit("No command provided to docker_entrypoint.py")

    os.execvp(sys.argv[1], sys.argv[1:])


if __name__ == "__main__":
    main()
