"""Freeze the old project's features: the baseline for section 3 and the 'old' set for section 5.

Runs the feature code of main.py (lines 63-149, unchanged apart from the CSV paths and the progress
prints) and saves, for every training client:
  data/old_features.parquet          every column the old models received (after main.py's _clean)
  tests/old_features_sample.parquet  1,000 random clients, only the columns the SQL computes
Run once, from the repository root: python src/export_old_features.py
"""
from pathlib import Path
import numpy as np
import pandas as pd

RAW = Path('data/raw')

#--------------------------------------------------------------------------------------------
# main.py, lines 63-149
#--------------------------------------------------------------------------------------------

X_base = pd.read_csv(RAW / 'application_train.csv')
X_base = X_base.set_index('SK_ID_CURR')
y = X_base['TARGET']
X_base = X_base.drop(columns=['TARGET']) 

#Replace anomalous DAYS_EMPLOYED value
X_base['DAYS_EMPLOYED_ANOM'] = (X_base['DAYS_EMPLOYED'] == 365243)
X_base['DAYS_EMPLOYED'] = X_base['DAYS_EMPLOYED'].replace(365243, np.nan)

print('Base application data loaded and cleaned', flush=True)

""" Auxiliary csv's: 
NOTE: The index 'SK_ID_CURR' is not unique in the suplementary CSV's
so we have to groupby after taking only the relevant indexes from the clients in "X".
"""

bureau = pd.read_csv(RAW / 'bureau.csv')
bureau = bureau[bureau['SK_ID_CURR'].isin(X_base.index)].set_index('SK_ID_CURR')

ccb = pd.read_csv(RAW / 'credit_card_balance.csv')
ccb = ccb[ccb['SK_ID_CURR'].isin(X_base.index)].set_index('SK_ID_CURR')

install_pay = pd.read_csv(RAW / 'installments_payments.csv')
install_pay = install_pay[install_pay['SK_ID_CURR'].isin(X_base.index)].set_index('SK_ID_CURR')

prev_app = pd.read_csv(RAW / 'previous_application.csv')
prev_app = prev_app[prev_app['SK_ID_CURR'].isin(X_base.index)].set_index('SK_ID_CURR')

bureau_bal = pd.read_csv(RAW / 'bureau_balance.csv') # DOES NOT HAVE THE index column from others

id_map = pd.Series(bureau.index, index=bureau.SK_ID_BUREAU)
bureau_bal['SK_ID_CURR'] = bureau_bal['SK_ID_BUREAU'].map(id_map)
bureau_bal = bureau_bal.dropna(subset=['SK_ID_CURR'])
bureau_bal['SK_ID_CURR'] = bureau_bal['SK_ID_CURR'].map(lambda p: int(p))
bureau_bal = bureau_bal.set_index('SK_ID_CURR')

print('Auxiliary CSVs loaded and linked', flush=True)

# Aggregate data of auxiliary CSV's

def primary_mode(x): # Helper function since 'mode' does not work in pandas
    mode_vals = x.mode()
    return mode_vals.iloc[0] if not mode_vals.empty else None


ccb_agg = ccb.groupby('SK_ID_CURR').agg({
    'AMT_BALANCE': ['mean', 'max', 'sum'],
    'AMT_PAYMENT_CURRENT': ['mean'],
    'AMT_TOTAL_RECEIVABLE': ['mean'],
    'CNT_INSTALMENT_MATURE_CUM': ['mean', 'sum'] })

install_agg = install_pay.groupby('SK_ID_CURR').agg({
    'NUM_INSTALMENT_NUMBER': ['mean', 'sum'],
    'DAYS_INSTALMENT' : ['mean', 'max'],
    'AMT_INSTALMENT' : ['mean', 'sum'],
    'AMT_PAYMENT' : ['mean', 'sum'] })

b_balance_agg = bureau_bal.groupby('SK_ID_CURR').agg({
    'STATUS' : [primary_mode],
    'MONTHS_BALANCE': ['min', 'max', 'mean']    })

bureau_agg = bureau.groupby('SK_ID_CURR').agg({
    'CREDIT_ACTIVE' : [primary_mode],
    'DAYS_CREDIT' : ['mean'],
    'CREDIT_DAY_OVERDUE' : ['mean', 'max'],
    'AMT_CREDIT_SUM': ['mean'],
    'AMT_CREDIT_SUM_DEBT': ['mean'],
    'CREDIT_TYPE' : [primary_mode]    })

prev_agg = prev_app.groupby('SK_ID_CURR').agg({
    'NAME_CONTRACT_TYPE' : [primary_mode],
    'RATE_DOWN_PAYMENT' : ['mean'],
    'NAME_CASH_LOAN_PURPOSE': [primary_mode],
    'NAME_CONTRACT_STATUS': [primary_mode],
    'CNT_PAYMENT' : ['mean']
})

data = pd.concat([X_base, ccb_agg, bureau_agg, b_balance_agg, install_agg, prev_agg], axis=1)

# Add domain knowledge features 

data['CREDIT_INCOME_PERCENT'] = data['AMT_CREDIT'] / data['AMT_INCOME_TOTAL']
data['ANNUITY_INCOME_PERCENT'] = data['AMT_ANNUITY'] / data['AMT_INCOME_TOTAL']
data['CREDIT_TERM'] = data['AMT_ANNUITY'] / data['AMT_CREDIT']
data['DAYS_EMPLOYED_PERCENT'] = data['DAYS_EMPLOYED'] / data['DAYS_BIRTH']

print('Aggregated features merged and engineered', flush=True)

#--------------------------------------------------------------------------------------------
# main.py's _clean (flat column names, inf -> NaN), then save
#--------------------------------------------------------------------------------------------

def _clean(df):
    df = df.copy()
    df.columns = ['_'.join(map(str, col)).strip() if isinstance(col, tuple) else str(col) for col in df.columns]
    return df.replace([np.inf, -np.inf], np.nan)


old = _clean(data).rename_axis('SK_ID_CURR').reset_index()
old.to_parquet('data/old_features.parquet', index=False)

# columns the SQL computes: everything not read as is from application_train, plus the key
raw_cols = pd.read_csv(RAW / 'application_train.csv', nrows=0).columns
computed = ['SK_ID_CURR', 'DAYS_EMPLOYED'] + [c for c in old.columns if c not in raw_cols]
old[computed].sample(1000, random_state=0).to_parquet('tests/old_features_sample.parquet', index=False)

print(f'data/old_features.parquet: {old.shape[0]:,} clients x {old.shape[1] - 1} columns', flush=True)
print(f'tests/old_features_sample.parquet: 1,000 clients x {len(computed) - 1} columns', flush=True)
