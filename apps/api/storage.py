"""Offline restore and online SQLite backup for local workspaces."""

import argparse
import os
import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import NamedTemporaryFile


def copy_database(source: Path, destination: Path):
    if not source.is_file():
        raise FileNotFoundError(source)
    if destination.exists():
        raise FileExistsError(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=destination.parent, delete=False) as f:
        temp = Path(f.name)
    try:
        with closing(sqlite3.connect(source)) as db, closing(sqlite3.connect(temp)) as out:
            db.backup(out)
            if out.execute("PRAGMA integrity_check").fetchone() != ("ok",) or out.execute(
                "PRAGMA user_version"
            ).fetchone() not in ((1,), (2,), (3,), (4,), (5,), (6,)):
                raise ValueError("Invalid database version or integrity")
            out.execute("SELECT id FROM channels LIMIT 1")
        os.link(temp, destination)
    finally:
        temp.unlink(missing_ok=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["backup", "restore"])
    parser.add_argument("file", type=Path)
    args = parser.parse_args()
    db_path = Path(os.getenv("DATA_DIR", "data")) / "opentube.db"
    if args.mode == "backup":
        copy_database(db_path, args.file)
    else:
        copy_database(args.file, db_path)
