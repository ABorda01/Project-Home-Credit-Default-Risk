-- Section 3. feat_installments: one row per client with installment records. The old project's
-- installments_payments features (main.py), under its column names. All rows count, card
-- installments (version 0) included, as in the old code.
-- Sums: pandas gives 0, not empty, when all of a client's values are missing; COALESCE keeps that.
CREATE OR REPLACE TABLE feat_installments AS
SELECT SK_ID_CURR,
AVG(NUM_INSTALMENT_NUMBER) AS NUM_INSTALMENT_NUMBER_mean,
COALESCE(SUM(NUM_INSTALMENT_NUMBER), 0) AS NUM_INSTALMENT_NUMBER_sum,
AVG(DAYS_INSTALMENT) AS DAYS_INSTALMENT_mean,
MAX(DAYS_INSTALMENT) AS DAYS_INSTALMENT_max,
AVG(AMT_INSTALMENT) AS AMT_INSTALMENT_mean,
COALESCE(SUM(AMT_INSTALMENT), 0) AS AMT_INSTALMENT_sum,
AVG(AMT_PAYMENT) AS AMT_PAYMENT_mean,
COALESCE(SUM(AMT_PAYMENT), 0) AS AMT_PAYMENT_sum
FROM installments_payments
GROUP BY SK_ID_CURR;
