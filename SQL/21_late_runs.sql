-- 4.2 late_runs: runs of consecutive late installments within each loan.
-- Installments are ordered by due date (the installment number can restart when the
-- payment calendar changes). A run starts at a late installment whose previous
-- installment was not late, or that is the loan's first installment.
-- A running count of run starts labels each late installment with its run;
-- grouping the late installments by loan and label gives one row per run:
-- first and last position in the loan, length, and due date of its last installment.
CREATE OR REPLACE TABLE late_runs AS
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
WHERE r.days_late > 0  -- on-time installments carry the previous run's label: drop them
GROUP BY r.SK_ID_PREV, r.SK_ID_CURR, r.run_id;