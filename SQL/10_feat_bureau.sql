-- Section 3. feat_bureau: one row per client with credits at other lenders. The old project's
-- bureau and bureau_balance features (main.py), under its column names.
-- bureau_balance reaches the client through bureau, so months of credits missing from bureau
-- are dropped, as in the old code. A client whose credits have no monthly records gets empty
-- bureau_balance columns.
-- Mode = most frequent non-missing value; ties go to the smallest value (alphabetical), as
-- pandas' mode().iloc[0]. A client whose values are all missing gets an empty mode.
CREATE OR REPLACE TABLE feat_bureau AS
WITH credits AS (
    SELECT SK_ID_CURR,
    AVG(DAYS_CREDIT) AS DAYS_CREDIT_mean,
    AVG(CREDIT_DAY_OVERDUE) AS CREDIT_DAY_OVERDUE_mean,
    MAX(CREDIT_DAY_OVERDUE) AS CREDIT_DAY_OVERDUE_max,
    AVG(AMT_CREDIT_SUM) AS AMT_CREDIT_SUM_mean,
    AVG(AMT_CREDIT_SUM_DEBT) AS AMT_CREDIT_SUM_DEBT_mean
    FROM bureau
    GROUP BY SK_ID_CURR),
active_mode AS (
    SELECT SK_ID_CURR, CREDIT_ACTIVE AS CREDIT_ACTIVE_primary_mode
    FROM (
        SELECT SK_ID_CURR, CREDIT_ACTIVE, COUNT(*) AS n
        FROM bureau
        WHERE CREDIT_ACTIVE IS NOT NULL
        GROUP BY SK_ID_CURR, CREDIT_ACTIVE) AS c
    QUALIFY ROW_NUMBER() OVER (PARTITION BY SK_ID_CURR ORDER BY n DESC, CREDIT_ACTIVE) = 1),
type_mode AS (
    SELECT SK_ID_CURR, CREDIT_TYPE AS CREDIT_TYPE_primary_mode
    FROM (
        SELECT SK_ID_CURR, CREDIT_TYPE, COUNT(*) AS n
        FROM bureau
        WHERE CREDIT_TYPE IS NOT NULL
        GROUP BY SK_ID_CURR, CREDIT_TYPE) AS c
    QUALIFY ROW_NUMBER() OVER (PARTITION BY SK_ID_CURR ORDER BY n DESC, CREDIT_TYPE) = 1),
months AS (
    SELECT b.SK_ID_CURR, bb.MONTHS_BALANCE, bb.STATUS
    FROM bureau_balance AS bb
    INNER JOIN bureau AS b ON b.SK_ID_BUREAU = bb.SK_ID_BUREAU),
month_stats AS (
    SELECT SK_ID_CURR,
    MIN(MONTHS_BALANCE) AS MONTHS_BALANCE_min,
    MAX(MONTHS_BALANCE) AS MONTHS_BALANCE_max,
    AVG(MONTHS_BALANCE) AS MONTHS_BALANCE_mean
    FROM months
    GROUP BY SK_ID_CURR),
status_mode AS (
    SELECT SK_ID_CURR, STATUS AS STATUS_primary_mode
    FROM (
        SELECT SK_ID_CURR, STATUS, COUNT(*) AS n
        FROM months
        WHERE STATUS IS NOT NULL
        GROUP BY SK_ID_CURR, STATUS) AS c
    QUALIFY ROW_NUMBER() OVER (PARTITION BY SK_ID_CURR ORDER BY n DESC, STATUS) = 1)
SELECT c.SK_ID_CURR,
a.CREDIT_ACTIVE_primary_mode, c.DAYS_CREDIT_mean, c.CREDIT_DAY_OVERDUE_mean, c.CREDIT_DAY_OVERDUE_max,
c.AMT_CREDIT_SUM_mean, c.AMT_CREDIT_SUM_DEBT_mean, t.CREDIT_TYPE_primary_mode,
s.STATUS_primary_mode, m.MONTHS_BALANCE_min, m.MONTHS_BALANCE_max, m.MONTHS_BALANCE_mean
FROM credits AS c
LEFT JOIN active_mode AS a ON a.SK_ID_CURR = c.SK_ID_CURR
LEFT JOIN type_mode AS t ON t.SK_ID_CURR = c.SK_ID_CURR
LEFT JOIN status_mode AS s ON s.SK_ID_CURR = c.SK_ID_CURR
LEFT JOIN month_stats AS m ON m.SK_ID_CURR = c.SK_ID_CURR;
