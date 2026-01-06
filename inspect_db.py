from __future__ import annotations

import sqlite3
from pathlib import Path


def main() -> None:
    db_path = Path(__file__).resolve().parent / "db.sqlite3"
    print("db exists", db_path.exists())
    if db_path.exists():
        print("size", db_path.stat().st_size)

    con = sqlite3.connect(str(db_path))
    cur = con.cursor()
    cur.execute("select name from sqlite_master where type='table' order by name")
    print("tables:", [r[0] for r in cur.fetchall()])
    con.close()


if __name__ == "__main__":
    main()
