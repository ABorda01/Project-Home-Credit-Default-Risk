-- Section 3. feat_previous: one row per client with past Home Credit applications. The old
-- project's previous_application features (main.py), under its column names.
-- Mode = most frequent non-missing value; ties go to the smallest value (alphabetical), as
-- pandas' mode().iloc[0]. A client whose values are all missing gets an empty mode.
CREATE OR REPLACE TABLE feat_previous AS
WITH apps AS (
    SELECT SK_ID_CURR,
    AVG(RATE_DOWN_PAYMENT) AS RATE_DOWN_PAYMENT_mean,
    AVG(CNT_PAYMENT) AS CNT_PAYMENT_mean
    FROM previous_application
    GROUP BY SK_ID_CURR),
type_mode AS (
    SELECT SK_ID_CURR, NAME_CONTRACT_TYPE AS NAME_CONTRACT_TYPE_primary_mode
    FROM (
        SELECT SK_ID_CURR, NAME_CONTRACT_TYPE, COUNT(*) AS n
        FROM previous_application
        WHERE NAME_CONTRACT_TYPE IS NOT NULL
        GROUP BY SK_ID_CURR, NAME_CONTRACT_TYPE) AS c
    QUALIFY ROW_NUMBER() OVER (PARTITION BY SK_ID_CURR ORDER BY n DESC, NAME_CONTRACT_TYPE) = 1),
purpose_mode AS (
    SELECT SK_ID_CURR, NAME_CASH_LOAN_PURPOSE AS NAME_CASH_LOAN_PURPOSE_primary_mode
    FROM (
        SELECT SK_ID_CURR, NAME_CASH_LOAN_PURPOSE, COUNT(*) AS n
        FROM previous_application
        WHERE NAME_CASH_LOAN_PURPOSE IS NOT NULL
        GROUP BY SK_ID_CURR, NAME_CASH_LOAN_PURPOSE) AS c
    QUALIFY ROW_NUMBER() OVER (PARTITION BY SK_ID_CURR ORDER BY n DESC, NAME_CASH_LOAN_PURPOSE) = 1),
status_mode AS (
    SELECT SK_ID_CURR, NAME_CONTRACT_STATUS AS NAME_CONTRACT_STATUS_primary_mode
    FROM (
        SELECT SK_ID_CURR, NAME_CONTRACT_STATUS, COUNT(*) AS n
        FROM previous_application
        WHERE NAME_CONTRACT_STATUS IS NOT NULL
        GROUP BY SK_ID_CURR, NAME_CONTRACT_STATUS) AS c
    QUALIFY ROW_NUMBER() OVER (PARTITION BY SK_ID_CURR ORDER BY n DESC, NAME_CONTRACT_STATUS) = 1)
SELECT a.SK_ID_CURR,
t.NAME_CONTRACT_TYPE_primary_mode, a.RATE_DOWN_PAYMENT_mean, p.NAME_CASH_LOAN_PURPOSE_primary_mode,
s.NAME_CONTRACT_STATUS_primary_mode, a.CNT_PAYMENT_mean
FROM apps AS a
LEFT JOIN type_mode AS t ON t.SK_ID_CURR = a.SK_ID_CURR
LEFT JOIN purpose_mode AS p ON p.SK_ID_CURR = a.SK_ID_CURR
LEFT JOIN status_mode AS s ON s.SK_ID_CURR = a.SK_ID_CURR;
