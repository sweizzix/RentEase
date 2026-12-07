"""Create and validate consistent RentEase SQLite backups."""
import argparse
import os
import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path


def clone(source, destination, *, replace=False):
    source, destination = Path(source).resolve(), Path(destination).resolve()
    if not source.is_file() or source == destination:
        raise ValueError("Source must be a database file distinct from the destination.")
    if destination.exists() and not replace:
        raise FileExistsError(destination)
    if any(Path(str(destination) + suffix).exists() for suffix in ("-wal", "-shm")):
        raise ValueError("Close the destination database before copying.")
    destination.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(dir=destination.parent, prefix=".copy-")
    os.close(descriptor)
    try:
        with closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)) as original:
            with closing(sqlite3.connect(temporary)) as snapshot:
                original.backup(snapshot)
                if snapshot.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                    raise ValueError("The database copy did not pass integrity_check.")
                if snapshot.execute("PRAGMA foreign_key_check").fetchone():
                    raise ValueError("The database copy has invalid foreign keys.")
        if replace:
            os.replace(temporary, destination)
        else:
            os.link(temporary, destination)
    finally:
        Path(temporary).unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["backup", "restore"])
    parser.add_argument("source")
    parser.add_argument("destination")
    options = parser.parse_args()
    clone(options.source, options.destination, replace=options.action == "backup")
    print(f"Database {options.action} validated at {options.destination}")


if __name__ == "__main__":
    main()
