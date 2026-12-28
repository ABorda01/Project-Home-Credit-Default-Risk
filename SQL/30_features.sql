-- Section 3. features: one row per application, train and test, with what main.py fed to the
-- models: the application columns (TARGET excluded), the DAYS_EMPLOYED fix (365243 -> missing,
-- plus the DAYS_EMPLOYED_ANOM flag), the supplementary features of 10-14 and the four ratio
-- features, computed once for all applications. Columns follow main.py's order.
-- A client with no rows in a source table gets empty values for that table's features.
-- A ratio with a zero denominator is empty (pandas gave inf, which main.py turned into NaN).
CREATE OR REPLACE TABLE features AS
WITH applications AS (
    SELECT * EXCLUDE (TARGET) FROM application_train
    UNION ALL BY NAME
    SELECT * FROM application_test),
cleaned AS (
    SELECT * REPLACE (CASE WHEN DAYS_EMPLOYED = 365243 THEN NULL ELSE DAYS_EMPLOYED END AS DAYS_EMPLOYED),
    COALESCE(DAYS_EMPLOYED = 365243, FALSE) AS DAYS_EMPLOYED_ANOM
    FROM applications)
SELECT a.*,
c.* EXCLUDE (SK_ID_CURR),
b.* EXCLUDE (SK_ID_CURR),
i.* EXCLUDE (SK_ID_CURR),
p.* EXCLUDE (SK_ID_CURR),
a.AMT_CREDIT / NULLIF(a.AMT_INCOME_TOTAL, 0) AS CREDIT_INCOME_PERCENT,
a.AMT_ANNUITY / NULLIF(a.AMT_INCOME_TOTAL, 0) AS ANNUITY_INCOME_PERCENT,
a.AMT_ANNUITY / NULLIF(a.AMT_CREDIT, 0) AS CREDIT_TERM,
a.DAYS_EMPLOYED / NULLIF(a.DAYS_BIRTH, 0) AS DAYS_EMPLOYED_PERCENT
FROM cleaned AS a
LEFT JOIN feat_credit_card AS c ON c.SK_ID_CURR = a.SK_ID_CURR
LEFT JOIN feat_bureau AS b ON b.SK_ID_CURR = a.SK_ID_CURR
LEFT JOIN feat_installments AS i ON i.SK_ID_CURR = a.SK_ID_CURR
LEFT JOIN feat_previous AS p ON p.SK_ID_CURR = a.SK_ID_CURR
ORDER BY a.SK_ID_CURR;
