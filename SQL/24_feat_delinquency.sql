-- 4.5 feat_delinquency: one row per client (current application) with features built
-- from the delinquency analysis, for model set 3 in section 5.
-- From installment_status: share of installments paid late (overall, last 360 days,
-- and the change between the two periods), average and worst days late, months since
-- the last late installment, total shortfall and shortfall over total prescribed.
-- From late_runs: longest run of consecutive late installments, number of runs, and
-- installments due since the last run ended.
-- From client_transitions: the client's own rate of moving from current (0) to 1-30
-- days past due on credits at other lenders, and how many months that rate rests on.
-- From bureau_balance: worst numeric status and months 31+ days past due.
-- Each source is summarised per client first, then joined to the list of all clients.
-- A client with no history in a source keeps empty values there; a client with
-- installments but never late gets zeros, except months_since_late, which stays empty.
CREATE OR REPLACE TABLE feat_delinquency AS
WITH clients AS (
    SELECT SK_ID_CURR FROM application_train
    UNION
    SELECT SK_ID_CURR FROM application_test),

-- share late (all, last 360 days, before), avg and worst days late, months since late
t1 AS (
    SELECT SK_ID_CURR,
    SUM(CASE WHEN days_late > 0 THEN 1 ELSE 0 END) / COUNT(*) AS share_late,
    SUM(CASE WHEN due >= -360 AND days_late > 0 THEN 1 ELSE 0 END)
        / NULLIF(SUM(CASE WHEN due >= -360 THEN 1 ELSE 0 END), 0) AS share_late_12m,
    SUM(CASE WHEN due < -360 AND days_late > 0 THEN 1 ELSE 0 END)
        / NULLIF(SUM(CASE WHEN due < -360 THEN 1 ELSE 0 END), 0) AS share_late_before,
    AVG(days_late) AS avg_days_late, MAX(days_late) AS max_days_late,
    FLOOR(-MAX(CASE WHEN days_late > 0 THEN due END) / 30)::INT AS months_since_late,
    SUM(shortfall) AS total_shortfall
    FROM installment_status
    GROUP BY 1),

-- total prescribed per client: each installment's amount counted once (it repeats on
-- every partial payment), non-card loans only, as in installment_status
t1b AS (
    SELECT SK_ID_CURR, SUM(amount) AS total_prescribed
    FROM (
        SELECT SK_ID_CURR, SK_ID_PREV, NUM_INSTALMENT_VERSION, NUM_INSTALMENT_NUMBER,
        MAX(AMT_INSTALMENT) AS amount
        FROM installments_payments
        WHERE NUM_INSTALMENT_VERSION != 0
        GROUP BY 1, 2, 3, 4) AS a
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
    GROUP BY 1),

-- worst numeric status (C and X ignored) and months with status 2 or worse
t5 AS (
    SELECT b.SK_ID_CURR,
    MAX(CASE WHEN bb.STATUS IN ('0', '1', '2', '3', '4', '5')
        THEN CAST(bb.STATUS AS INT) END) AS bureau_worst_status,
    SUM(CASE WHEN bb.STATUS IN ('2', '3', '4', '5') THEN 1 ELSE 0 END) AS bureau_months_30plus
    FROM bureau AS b
    INNER JOIN bureau_balance AS bb ON bb.SK_ID_BUREAU = b.SK_ID_BUREAU
    GROUP BY 1)

SELECT c.SK_ID_CURR,
CASE WHEN t1.SK_ID_CURR IS NOT NULL THEN 1 ELSE 0 END AS has_installment_history,
t1.share_late, t1.share_late_12m,
t1.share_late_12m - t1.share_late_before AS late_trend,
t1.avg_days_late, t1.max_days_late, t1.months_since_late, t1.total_shortfall,
t1.total_shortfall / NULLIF(t1b.total_prescribed, 0) AS shortfall_ratio,
CASE WHEN t1.SK_ID_CURR IS NOT NULL THEN COALESCE(t2.longest_run, 0) END AS longest_run,
CASE WHEN t1.SK_ID_CURR IS NOT NULL THEN COALESCE(t2.n_runs, 0) END AS n_runs,
t3.instal_since_lrun, t4.rate_0_to_1, t4.months_in_0,
t5.bureau_worst_status, t5.bureau_months_30plus
FROM clients AS c
LEFT JOIN t1 ON t1.SK_ID_CURR = c.SK_ID_CURR
LEFT JOIN t1b ON t1b.SK_ID_CURR = c.SK_ID_CURR
LEFT JOIN t2 ON t2.SK_ID_CURR = c.SK_ID_CURR
LEFT JOIN t3 ON t3.SK_ID_CURR = c.SK_ID_CURR
LEFT JOIN t4 ON t4.SK_ID_CURR = c.SK_ID_CURR
LEFT JOIN t5 ON t5.SK_ID_CURR = c.SK_ID_CURR;