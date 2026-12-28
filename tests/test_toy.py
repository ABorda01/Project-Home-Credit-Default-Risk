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


def test_loan_ever30():
    """Statement's loans A-D plus: 29 vs 30 days late (E), a never-paid installment (F),
    rounding up to the next month (G) and a loan going bad after month 12 (H)."""
    con = duckdb.connect()
    con.execute("CREATE TABLE installment_status (SK_ID_PREV INT, SK_ID_CURR INT, due DOUBLE, days_late DOUBLE)")
    con.executemany("INSERT INTO installment_status VALUES (?,?,?,?)", [
        (1, 10, -400, 0), (1, 10, -370, 12), (1, 10, -340, 45), (1, 10, -310, 0),   # A
        (2, 10, -400, 0), (2, 10, -370, 0),                                          # B
        (3, 20, -390, 31), (3, 20, -360, 0),                                         # C
        (4, 20, -100, 60),                                                           # D
        (5, 30, -800, 0), (5, 30, -770, 29), (5, 30, -740, 0),
        (5, 30, -710, 30), (5, 30, -680, 40),                                        # E
        (6, 30, -500, 0), (6, 30, -470, 470),                                        # F
        (7, 40, -365, 0), (7, 40, -340, 35),                                         # G
        (8, 40, -800, 0), (8, 40, -400, 40)])                                        # H
    con.execute("CREATE TABLE previous_application (SK_ID_PREV INT, NAME_CONTRACT_TYPE VARCHAR)")
    con.executemany("INSERT INTO previous_application VALUES (?,?)",
                    [(k, "Cash loans" if k in (1, 3, 6, 7) else "Consumer loans") for k in range(1, 9)])
    con.execute(Path("sql/23_loan_ever30.sql").read_text(encoding="utf-8"))
    got = con.execute("""SELECT SK_ID_PREV, first_30, months_to_30, yrs_before_app
        FROM loan_ever30 ORDER BY 1""").fetchall()
    assert got == [(1, -310, 3, 1), (2, None, None, 1), (3, -360, 1, 1), (4, -70, 1, 0),
                   (5, -680, 4, 2), (6, -440, 2, 1), (7, -310, 2, 1), (8, -370, 15, 2)]


def test_feat_delinquency():
    """Client 1: sometimes late, on loans before and within the last 360 days.
    2: never late. 3: no installments. 4: bureau months but none numeric in state 0.
    5: no history at all (test client)."""
    con = duckdb.connect()
    con.execute("CREATE TABLE application_train AS SELECT * FROM (VALUES (1), (2), (3), (4)) t(SK_ID_CURR)")
    con.execute("CREATE TABLE application_test AS SELECT * FROM (VALUES (5)) t(SK_ID_CURR)")
    con.execute("""CREATE TABLE installment_status (SK_ID_PREV INT, SK_ID_CURR INT,
        due DOUBLE, days_late DOUBLE, shortfall DOUBLE)""")
    con.executemany("INSERT INTO installment_status VALUES (?,?,?,?,?)", [
        (13, 1, -500, 10, 0), (13, 1, -470, 20, 0),                       # older than 360 days
        (11, 1, -150, 0, 0), (11, 1, -120, 5, 0), (11, 1, -90, 8, 0), (11, 1, -60, 0, 0),
        (11, 1, -30, 30, 50), (12, 1, -10, 0, 0),
        (21, 2, -90, 0, 0), (21, 2, -60, 0, 0), (21, 2, -30, 0, 0),
        (41, 4, -60, 15, 0)])
    con.execute("""CREATE TABLE installments_payments (SK_ID_PREV INT, SK_ID_CURR INT,
        NUM_INSTALMENT_VERSION INT, NUM_INSTALMENT_NUMBER INT, AMT_INSTALMENT DOUBLE)""")
    con.executemany("INSERT INTO installments_payments VALUES (?,?,?,?,?)", [
        (13, 1, 1, 1, 100), (13, 1, 1, 2, 100),
        (11, 1, 1, 1, 100), (11, 1, 1, 2, 100), (11, 1, 1, 2, 100),   # paid in two parts
        (11, 1, 1, 3, 100), (11, 1, 1, 4, 100), (11, 1, 1, 5, 100), (12, 1, 1, 1, 100),
        (21, 2, 1, 1, 100), (21, 2, 1, 2, 100), (21, 2, 1, 3, 100),
        (29, 2, 0, 1, 999),                                            # credit card: excluded
        (41, 4, 1, 1, 200)])
    con.execute("""CREATE TABLE late_runs (SK_ID_PREV INT, SK_ID_CURR INT, run_id INT,
        first_pos INT, last_pos INT, run_length INT, last_due DOUBLE)""")
    con.executemany("INSERT INTO late_runs VALUES (?,?,?,?,?,?,?)", [
        (13, 1, 1, 1, 2, 2, -470), (11, 1, 1, 2, 3, 2, -90), (11, 1, 2, 5, 5, 1, -30),
        (41, 4, 1, 1, 1, 1, -60)])
    con.execute("CREATE TABLE client_transitions (SK_ID_CURR INT, s_from VARCHAR, s_to VARCHAR, n INT)")
    con.executemany("INSERT INTO client_transitions VALUES (?,?,?,?)", [
        (1, "0", "0", 8), (1, "0", "1", 2), (1, "1", "0", 1), (2, "0", "0", 5),
        (3, "0", "0", 3), (3, "0", "1", 1), (4, "X", "X", 4), (4, "C", "C", 2)])
    con.execute("CREATE TABLE bureau (SK_ID_BUREAU INT, SK_ID_CURR INT)")
    con.executemany("INSERT INTO bureau VALUES (?,?)",
                    [(101, 1), (102, 1), (201, 2), (301, 3), (401, 4)])
    con.execute("CREATE TABLE bureau_balance (SK_ID_BUREAU INT, MONTHS_BALANCE INT, STATUS VARCHAR)")
    con.executemany("INSERT INTO bureau_balance VALUES (?,?,?)", [
        (101, -3, "0"), (101, -2, "1"), (101, -1, "2"), (102, -2, "0"), (102, -1, "C"),
        (201, -2, "0"), (201, -1, "0"), (301, -3, "3"), (301, -2, "5"), (301, -1, "X"),
        (401, -2, "C"), (401, -1, "X")])
    con.execute(Path("sql/24_feat_delinquency.sql").read_text(encoding="utf-8"))
    got = con.execute("""SELECT SK_ID_CURR, has_installment_history, ROUND(share_late, 3),
        ROUND(share_late_12m, 3), ROUND(late_trend, 3), ROUND(avg_days_late, 3), max_days_late,
        months_since_late, total_shortfall, ROUND(shortfall_ratio, 4), longest_run, n_runs,
        instal_since_lrun, ROUND(rate_0_to_1, 3), months_in_0,
        bureau_worst_status, bureau_months_30plus
        FROM feat_delinquency ORDER BY 1""").fetchall()
    assert got == [
        (1, 1, 0.625, 0.5, -0.5, 9.125, 30, 1, 50, 0.0625, 2, 3, 1, 0.2, 10, 2, 1),
        (2, 1, 0.0, 0.0, None, 0.0, 0, None, 0, 0.0, 0, 0, None, 0.0, 5, 0, 0),
        (3, 0, None, None, None, None, None, None, None, None, None, None, None, 0.25, 4, 5, 2),
        (4, 1, 1.0, 1.0, None, 15.0, 15, 2, 0, 0.0, 1, 1, 0, None, 0, None, 0),
        (5, 0, None, None, None, None, None, None, None, None, None, None, None, None, None, None, None)]