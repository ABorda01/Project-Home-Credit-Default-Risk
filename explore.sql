-- SQL component of the Home Credit project. 
-- See: https://github.com/ABorda01/Project-Home-Credit-Default-Risk



-- ###################################
-- ###################################
-- DELINQUENCY ANALYSIS:
-- ###################################
-- ###################################

-- 4.1 installment_status: one row per installment of non-card loans.
-- First, a running total of what was paid on each installment, day by day
-- (payments on the same day count together).
-- Completion day: the first day the running total covers the amount owed
-- (within 0.01); empty if the installment was never fully paid.
-- Shortfall: amount owed minus total paid, never below zero.
-- Days late: days from the due date to the completion day (zero if paid early);
-- if never completed, days from the due date to the application date.

WITH payments AS (
    SELECT SK_ID_PREV, SK_ID_CURR, NUM_INSTALMENT_VERSION, NUM_INSTALMENT_NUMBER,
    DAYS_INSTALMENT, DAYS_ENTRY_PAYMENT, AMT_INSTALMENT, AMT_PAYMENT,
    SUM(AMT_PAYMENT) OVER (
        PARTITION BY SK_ID_PREV, NUM_INSTALMENT_VERSION, NUM_INSTALMENT_NUMBER
        ORDER BY DAYS_ENTRY_PAYMENT
        RANGE BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW) AS paid_so_far
    FROM installments_payments
    WHERE NUM_INSTALMENT_VERSION != 0
    )
SELECT SK_ID_PREV, NUM_INSTALMENT_VERSION, NUM_INSTALMENT_NUMBER, SK_ID_CURR,
COUNT(AMT_PAYMENT) AS n_payments,
MAX(DAYS_INSTALMENT) AS due,
MIN(CASE WHEN paid_so_far >= AMT_INSTALMENT - 0.01
    THEN DAYS_ENTRY_PAYMENT END) AS completion_day,
CASE WHEN MAX(AMT_INSTALMENT) - COALESCE(SUM(AMT_PAYMENT), 0) >= 0
    THEN MAX(AMT_INSTALMENT) - COALESCE(SUM(AMT_PAYMENT), 0)
    ELSE 0 END AS shortfall,
CASE WHEN MAX(AMT_INSTALMENT) - COALESCE(SUM(AMT_PAYMENT), 0) <= 0.01
    THEN GREATEST(MIN(CASE WHEN paid_so_far >= AMT_INSTALMENT - 0.01
                      THEN DAYS_ENTRY_PAYMENT END) - MAX(DAYS_INSTALMENT), 0)
    ELSE -MAX(DAYS_INSTALMENT) END AS days_late
FROM payments
GROUP BY SK_ID_PREV, NUM_INSTALMENT_VERSION, NUM_INSTALMENT_NUMBER, SK_ID_CURR
ORDER BY 1, 2, 3
LIMIT 20;


-- Share of late installments: 10.3 %

SELECT SUM(CASE WHEN days_late > 0 THEN 1 ELSE 0 END) / COUNT(*) AS late_proportion
FROM installment_status;

-- Count completed in more than one payment:  577571 
SELECT COUNT(*)
FROM installment_status
WHERE n_payments > 1 AND completion_day IS NOT NULL;

-- How does lateness change with the installment number?

SELECT NUM_INSTALMENT_NUMBER, 
ROUND(100 * SUM(CASE WHEN days_late > 0 THEN 1 ELSE 0 END) / COUNT(*), 2) AS percetange_late_n,
ROUND(AVG(days_late), 2) AS avg_lateness,
COUNT(*) AS sample_size
FROM installment_status
GROUP BY 1;




-- 4.2 late_runs: streaks of consecutive late installments within each loan.
-- Installments are put in time order by due date (not by installment number,
-- which can restart when the payment calendar changes).
-- Each unbroken streak of late installments becomes one row: the loan, the client,
-- where the streak starts and ends, and how many installments it lasts.



WITH subt AS (
    SELECT r.SK_ID_PREV, r.SK_ID_CURR, r.run_id,
    MIN(r.pos) AS first_pos, MAX(r.pos) AS last_pos,
    COUNT(*) AS run_length, MAX(r.due) AS last_due
    FROM (
        SELECT s.SK_ID_PREV, s.SK_ID_CURR, s.pos, s.due, s.days_late,
        SUM(s.start_streak) OVER (PARTITION BY s.SK_ID_PREV ORDER BY s.pos) AS run_id
        FROM (
            SELECT SK_ID_PREV, SK_ID_CURR, due, days_late,
            ROW_NUMBER() OVER w AS pos,
            CASE WHEN days_late > 0 AND COALESCE(LAG(days_late, 1) OVER w, 0) = 0
                THEN 1 ELSE 0 END AS start_streak
            FROM installment_status
            WINDOW w AS (PARTITION BY SK_ID_PREV
                ORDER BY due, NUM_INSTALMENT_VERSION, NUM_INSTALMENT_NUMBER)
            ) AS s
        ) AS r
    WHERE r.days_late > 0 -- guarantees that groupping by run_id keeps only streak length
    GROUP BY r.SK_ID_PREV, r.SK_ID_CURR, r.run_id),

clients AS (                          -- one row per client
    SELECT SK_ID_CURR, MAX(run_length) AS max_length,
    COUNT(*) AS num_runs, MAX(last_due) AS last_run_end
    FROM subt
    GROUP BY SK_ID_CURR)

SELECT c.SK_ID_CURR, c.max_length, c.num_runs,
COUNT(i.SK_ID_PREV) AS n_aft_lastRun
FROM clients AS c
LEFT JOIN installment_status AS i ON i.SK_ID_CURR = c.SK_ID_CURR
    AND i.due > c.last_run_end
GROUP BY c.SK_ID_CURR, c.max_length, c.num_runs;




-- 4.3 client_transitions: month-to-month moves between delinquency states of
-- credits at other lenders (bureau_balance).
-- Each month's status of a credit is paired with its status in the following month,
-- only when that next month is actually recorded (exactly one month later).
-- Moves are counted per client and per (from-state, to-state) pair, over the states
-- 0-5, C (closed) and X (unknown).
-- Adding these counts over all clients and dividing each row by its total gives the
-- monthly transition matrix.



SELECT t.SK_ID_CURR, t.s_from, t.s_to, COUNT(*) AS n
FROM (
    SELECT b.SK_ID_CURR, b.SK_ID_BUREAU, ba.MONTHS_BALANCE,
    ba.STATUS AS s_from,
    LEAD(ba.STATUS, 1) OVER w AS s_to,
    LEAD(ba.MONTHS_BALANCE, 1) OVER w AS next_month
    FROM bureau AS b INNER JOIN bureau_balance AS ba ON ba.SK_ID_BUREAU = b.SK_ID_BUREAU
    WINDOW w AS (PARTITION BY b.SK_ID_BUREAU ORDER BY ba.MONTHS_BALANCE ASC)) AS t
WHERE t.next_month = t.MONTHS_BALANCE + 1
GROUP BY t.SK_ID_CURR, t.s_from, t.s_to;




-- 4.4 loan_ever30: when, if ever, each Home Credit loan first became 30 days past due.
-- One row per loan: its client, product type, the due date of its first installment
-- (the loan's start), and the first day any installment was 30 or more days overdue
-- (empty if it never happened). Also how many months after the start that was, and
-- how long before the application the loan started.
-- The cumulative curves (share of loans that have reached 30 days past due by each
-- month of age) are computed from this table, for a chosen observation window.

WITH flag30 AS (
    SELECT i.SK_ID_PREV, ap.NAME_CONTRACT_TYPE, i.SK_ID_CURR, i.days_late, i.due,
    CASE WHEN i.days_late >= 30 THEN 1 ELSE 0 END AS flag
    FROM installment_status AS i INNER JOIN previous_application AS ap ON i.SK_ID_PREV = ap.SK_ID_PREV)

SELECT SK_ID_PREV, NAME_CONTRACT_TYPE, SK_ID_CURR, fstart, first_30,
CEIL((first_30 - fstart) / 30)::INT AS months_to_30,
FLOOR(-fstart / 365)::INT AS yrs_before_app
FROM (
    SELECT SK_ID_PREV, NAME_CONTRACT_TYPE, SK_ID_CURR,
    MIN(due) AS fstart,
    MIN(CASE WHEN flag = 1 THEN due + 30 END) AS first_30 -- +30 is the date when
    FROM flag30                                           -- the 30 day late cond is satisfied
    GROUP BY 1, 2, 3) AS t;



-- 4.5 feat_delinquency: one row per client (current application) with features built
-- from the delinquency analysis, for model set 3 in section 5.
-- From installment_status: share of installments paid late, average and maximum days
-- late, total amount never paid.
-- From late_runs: longest run of consecutive late installments, number of runs, and
-- installments due since the last run ended.
-- From client_transitions: the client's own rate of moving from current (0) to 1-30
-- days past due on credits at other lenders.
-- Each source is summarised per client first, then joined to the list of all clients.
-- A client with no history in a source keeps empty values there; a client with history
-- but never late gets zeros. "Never late" and "no history" stay different.




WITH clients AS (
    SELECT SK_ID_CURR FROM application_train
    UNION
    SELECT SK_ID_CURR FROM application_test),

-- share of late installments, avg and max days late, total shortfall
t1 AS (
    SELECT SK_ID_CURR,
    SUM(CASE WHEN days_late > 0 THEN 1 ELSE 0 END) / COUNT(*) AS share_late,
    AVG(days_late) AS avg_days_late, MAX(days_late) AS max_days_late,
    SUM(shortfall) AS total_shortfall
    FROM installment_status
    GROUP BY 1),

-- longest late run, number of runs, end of the last run
t2 AS (
    SELECT SK_ID_CURR,
    MAX(run_length) AS longest_run,
    COUNT(*) AS n_runs,
    MAX(last_due) AS last_run_end
    FROM late_runs
    GROUP BY SK_ID_CURR),

-- installments due after the last run ended (0 if the last run is the latest installment)
t3 AS (
    SELECT t2.SK_ID_CURR, COUNT(i.due) AS instal_since_lrun
    FROM t2
    LEFT JOIN installment_status AS i ON i.SK_ID_CURR = t2.SK_ID_CURR
        AND i.due > t2.last_run_end
    GROUP BY t2.SK_ID_CURR),

-- own 0 -> 1 rate on bureau credits: moves from 0 to 1 over all moves from 0
t4 AS (
    SELECT SK_ID_CURR,
    SUM(CASE WHEN s_from = '0' THEN n ELSE 0 END) AS months_in_0,
    SUM(CASE WHEN s_from = '0' AND s_to = '1' THEN n ELSE 0 END)
        / NULLIF(SUM(CASE WHEN s_from = '0' THEN n ELSE 0 END), 0) AS rate_0_to_1
    FROM client_transitions
    GROUP BY 1)

SELECT c.SK_ID_CURR, t1.share_late, t1.avg_days_late, t1.max_days_late, t1.total_shortfall,
CASE WHEN t1.SK_ID_CURR IS NOT NULL THEN COALESCE(t2.longest_run, 0) END AS longest_run,
CASE WHEN t1.SK_ID_CURR IS NOT NULL THEN COALESCE(t2.n_runs, 0) END AS n_runs,
t3.instal_since_lrun, t4.rate_0_to_1, t4.months_in_0
FROM clients AS c
LEFT JOIN t1 ON t1.SK_ID_CURR = c.SK_ID_CURR
LEFT JOIN t2 ON t2.SK_ID_CURR = c.SK_ID_CURR
LEFT JOIN t3 ON t3.SK_ID_CURR = c.SK_ID_CURR
LEFT JOIN t4 ON t4.SK_ID_CURR = c.SK_ID_CURR;




