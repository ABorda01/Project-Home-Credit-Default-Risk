-- 4.4 loan_ever30: when, if ever, each Home Credit loan first became 30 days past due.
-- One row per loan: its client, product type, the due date of its first installment
-- (the loan's start), and the first day any installment was 30 or more days overdue
-- (empty if it never happened). Also how many months after the start that was,
-- rounded up, and how many complete years before the application the loan started.
-- The cumulative curves (share of loans that have reached 30 days past due by each
-- month of age) are computed from this table, for a chosen observation window.
CREATE OR REPLACE TABLE loan_ever30 AS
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