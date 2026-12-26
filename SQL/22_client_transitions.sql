CREATE OR REPLACE TABLE client_transitions AS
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