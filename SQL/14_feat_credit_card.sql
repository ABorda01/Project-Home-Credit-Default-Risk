-- Section 3. feat_credit_card: one row per client with credit card months. The old project's
-- credit_card_balance features (main.py), under its column names.
-- Sums: pandas gives 0, not empty, when all of a client's values are missing; COALESCE keeps that.
-- (13 would be POS_CASH_balance: the old project had no features from it, so there is no file.)
CREATE OR REPLACE TABLE feat_credit_card AS
SELECT SK_ID_CURR,
AVG(AMT_BALANCE) AS AMT_BALANCE_mean,
MAX(AMT_BALANCE) AS AMT_BALANCE_max,
COALESCE(SUM(AMT_BALANCE), 0) AS AMT_BALANCE_sum,
AVG(AMT_PAYMENT_CURRENT) AS AMT_PAYMENT_CURRENT_mean,
AVG(AMT_TOTAL_RECEIVABLE) AS AMT_TOTAL_RECEIVABLE_mean,
AVG(CNT_INSTALMENT_MATURE_CUM) AS CNT_INSTALMENT_MATURE_CUM_mean,
COALESCE(SUM(CNT_INSTALMENT_MATURE_CUM), 0) AS CNT_INSTALMENT_MATURE_CUM_sum
FROM credit_card_balance
GROUP BY SK_ID_CURR;
