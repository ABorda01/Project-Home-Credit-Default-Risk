"""Build data/homecredit.duckdb from the Kaggle CSVs in data/raw and check the row counts."""
from pathlib import Path
import time
import duckdb

EXPECTED = {
    "application_train": 307_511, "application_test": 48_744,
    "bureau": 1_716_428, "bureau_balance": 27_299_925,
    "previous_application": 1_670_214, "POS_CASH_balance": 10_001_358,
    "installments_payments": 13_605_401, "credit_card_balance": 3_840_312,
}

def load(raw=Path("data/raw"), db=Path("data/homecredit.duckdb"), expected=EXPECTED):
    con = duckdb.connect(str(db))
    for table, n in expected.items():
        start = time.time()
        csv = (raw / f"{table}.csv").as_posix()
        con.execute(f"CREATE OR REPLACE TABLE {table.lower()} AS "
                    f"SELECT * FROM read_csv('{csv}', sample_size=-1, "
                    f"auto_type_candidates=['BIGINT', 'DOUBLE', 'VARCHAR'])")   # Yes/No stays text, as in pandas
        got = con.execute(f"SELECT count(*) FROM {table.lower()}").fetchone()[0]
        assert got == n, f"{table}: {got:,} rows, expected {n:,}"
        print(f"{table.lower():<25} {got:>12,} rows  ({time.time() - start:.0f} s)")
    con.close()

if __name__ == "__main__":
    load()