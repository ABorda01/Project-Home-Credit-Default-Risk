-- SQL component of the Home Credit project. 
-- See: https://github.com/ABorda01/Project-Home-Credit-Default-Risk


-- DELINQUENCY ANALYSIS:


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








