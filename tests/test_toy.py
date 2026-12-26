from pathlib import Path
import duckdb

SQL = Path("sql/20_installment_status.sql")

def build(rows):
    """Load toy payments into an empty in-memory database and run the SQL file."""
    con = duckdb.connect()
    con.execute("""CREATE TABLE installments_payments (SK_ID_PREV INT, SK_ID_CURR INT,
        NUM_INSTALMENT_VERSION INT, NUM_INSTALMENT_NUMBER INT, DAYS_INSTALMENT INT,
        DAYS_ENTRY_PAYMENT INT, AMT_INSTALMENT DOUBLE, AMT_PAYMENT DOUBLE)""")
    con.executemany("INSERT INTO installments_payments VALUES (?,?,?,?,?,?,?,?)", rows)
    con.execute(SQL.read_text(encoding="utf-8"))
    return con.execute("""SELECT SK_ID_PREV, NUM_INSTALMENT_NUMBER, days_late, shortfall
        FROM installment_status ORDER BY 1, 2""").fetchall()

def test_installment_status_statement_example():
    rows = [  # prev, curr, version, number, due, paid on, prescribed, paid
        (1, 10, 1, 1,  -90,  -92, 100.0, 100.0),
        (1, 10, 1, 2,  -60,  -62, 100.0,  60.0),   # paid in two parts...
        (1, 10, 1, 2,  -60,  -50, 100.0,  40.0),   # ...completed 10 days late
        (1, 10, 1, 3,  -30,  -20, 100.0,  50.0),   # never completed
        (2, 10, 1, 1, -200, None,  50.0,  None),   # never paid
        (2, 10, 1, 2, -170, -170,  50.0,  50.0)]
    assert build(rows) == [(1, 1, 0, 0.0), (1, 2, 10, 0.0), (1, 3, 30, 50.0),
                           (2, 1, 200, 50.0), (2, 2, 0, 0.0)]

def test_installment_status_edge_cases():
    rows = [
        (7, 20, 1, 1, -120, -125, 200.0, 200.0),   # paid early
        (7, 20, 1, 2,  -90,  -80, 200.0,  50.0),   # three parts, rows out of order
        (7, 20, 1, 2,  -90,  -95, 200.0, 100.0),
        (7, 20, 1, 2,  -90,  -70, 200.0,  50.0),
        (7, 20, 1, 3,  -60,  -60, 200.0, 120.0),   # two payments on the same day
        (7, 20, 1, 3,  -60,  -60, 200.0,  80.0),
        (7, 20, 1, 4,  -30,  -10, 200.0, 250.0),   # overpaid, late
        (8, 20, 2, 1,  -45, None, 300.0,  None),   # never paid
        (8, 20, 2, 2,  -15,   -5, 300.0, 100.0),   # partly paid
        (9, 20, 0, 1,  -20,  -20, 500.0, 500.0),   # credit card: excluded
        (5, 30, 1, 1, -100, -100, 200.0, 200.0),   # complete on the due day...
        (5, 30, 1, 1, -100,  -40, 200.0,  10.0)]   # ...extra payment later must not count
    assert build(rows) == [(5, 1, 0, 0.0), (7, 1, 0, 0.0), (7, 2, 20, 0.0), (7, 3, 0, 0.0),
                           (7, 4, 20, 0.0), (8, 1, 45, 300.0), (8, 2, 15, 200.0)]


def test_late_runs():
    """Statement's example (loan 1) plus a loan whose first installment is late (loan 2)."""
    con = duckdb.connect()
    con.execute("""CREATE TABLE installment_status (SK_ID_PREV INT, SK_ID_CURR INT,
        NUM_INSTALMENT_VERSION INT, NUM_INSTALMENT_NUMBER INT, due INT, days_late INT)""")
    late = [0, 1, 1, 0, 1, 1, 1, 0]   # late flags by position, from the statement
    rows = [(1, 10, 1, k + 1, -30 * (len(late) - k), 5 * f) for k, f in enumerate(late)]
    rows += [(2, 10, 1, 1, -100, 4), (2, 10, 1, 2, -70, 0)]
    con.executemany("INSERT INTO installment_status VALUES (?,?,?,?,?,?)", rows)
    con.execute(Path("sql/21_late_runs.sql").read_text(encoding="utf-8"))
    got = con.execute("""SELECT SK_ID_PREV, first_pos, last_pos, run_length
        FROM late_runs ORDER BY 1, 2""").fetchall()
    assert got == [(1, 2, 3, 2), (1, 5, 7, 3), (2, 1, 1, 1)]


def test_client_transitions():
    """Statement's two credits, a client with two credits, a credit with no months,
    and an orphan credit (in bureau_balance but not in bureau)."""
    con = duckdb.connect()
    con.execute("CREATE TABLE bureau (SK_ID_CURR INT, SK_ID_BUREAU INT)")
    con.executemany("INSERT INTO bureau VALUES (?,?)",
                    [(100, 1), (100, 2), (200, 3), (200, 4)])
    con.execute("CREATE TABLE bureau_balance (SK_ID_BUREAU INT, MONTHS_BALANCE INT, STATUS VARCHAR)")
    con.executemany("INSERT INTO bureau_balance VALUES (?,?,?)", [
        (1, -1, "C"), (1, -6, "0"), (1, -4, "2"), (1, -5, "1"), (1, -2, "0"),  # month -3 missing
        (2, -3, "0"), (2, -1, "1"), (2, -4, "0"), (2, -2, "0"),
        (3, -2, "X"), (3, -3, "0"), (3, -1, "0"),
        (9, -2, "0"), (9, -1, "1")])                                           # orphan credit
    con.execute(Path("sql/22_client_transitions.sql").read_text(encoding="utf-8"))
    got = con.execute("SELECT * FROM client_transitions ORDER BY 1, 2, 3").fetchall()
    assert got == [(100, "0", "0", 2), (100, "0", "1", 2), (100, "0", "C", 1),
                   (100, "1", "2", 1), (200, "0", "X", 1), (200, "X", "0", 1)]