"""Run sql/*.sql in name order, or only the files given. Each file creates one table."""
import sys
import time
from pathlib import Path
import duckdb

DB = "data/homecredit.duckdb"

def run(con, files=None):
    for f in files or sorted(Path("sql").glob("*.sql")):
        start = time.time()
        con.execute(Path(f).read_text(encoding="utf-8"))
        print(f"{Path(f).name:<35} done ({time.time() - start:.0f} s)")

if __name__ == "__main__":
    with duckdb.connect(DB) as con:
        run(con, sys.argv[1:])