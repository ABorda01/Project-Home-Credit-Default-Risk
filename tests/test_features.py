from pathlib import Path
import numpy as np
import pandas as pd
import pytest


TABLES = ["feat_bureau", "feat_installments", "feat_previous",
          "feat_credit_card", "features"]            # no feat_pos: the old project had no POS features
FULL = Path("data/old_features.parquet")             # every training client, every column (not in git)


def normalise(df):
    """Make DuckDB output look like pandas.read_csv output: NaN for missing values, and float
    (not pandas' nullable Int64) for integer columns with missing values."""
    for c in df.columns:
        if isinstance(df[c].dtype, pd.api.extensions.ExtensionDtype) and pd.api.types.is_integer_dtype(df[c].dtype):
            df[c] = df[c].astype("float64")
        elif df[c].dtype == object:
            df[c] = df[c].where(df[c].notna(), np.nan)
    return df


@pytest.mark.parametrize("t", TABLES)
def test_one_row_per_client(con, t):
    n, k = con.execute(f"SELECT count(*), count(DISTINCT SK_ID_CURR) FROM {t}").fetchone()
    assert n == k


def test_join_keeps_every_application(con):
    q = """SELECT (SELECT count(*) FROM features),
                  (SELECT count(*) FROM application_train)
                + (SELECT count(*) FROM application_test)"""
    got, want = con.execute(q).fetchone()
    assert got == want


def test_stacking_keeps_column_types(con):
    # train and test are stacked by column name: a column that is empty in one file is read as
    # text, and stacking would turn the same column of the other file into text too
    train = dict(con.execute("SELECT column_name, column_type FROM (DESCRIBE application_train)").fetchall())
    feats = dict(con.execute("SELECT column_name, column_type FROM (DESCRIBE features)").fetchall())
    assert [c for c, t in train.items() if t != "VARCHAR" and feats.get(c) == "VARCHAR"] == []


def test_matches_old_pandas_features(con):
    old = normalise(pd.read_parquet("tests/old_features_sample.parquet"))       # ~1,000 clients
    con.register("old_sample", old[["SK_ID_CURR"]])
    cols = ", ".join(f"f.{c}" for c in old.columns)
    new = normalise(con.execute(f"""SELECT {cols} FROM features f
                                    SEMI JOIN old_sample o USING (SK_ID_CURR)""").df())
    key = "SK_ID_CURR"
    pd.testing.assert_frame_equal(old.sort_values(key).reset_index(drop=True),
                                  new.sort_values(key).reset_index(drop=True),
                                  check_dtype=False, rtol=1e-6)


@pytest.mark.skipif(not FULL.exists(), reason="run src/export_old_features.py first")
def test_matches_old_features_every_client(con):
    # same check on every training client and every column, in the same order: what section 5
    # needs for the old and sql runs to see identical inputs. A rare case (e.g. a client whose
    # values are all missing) can be absent from the 1,000-client sample.
    old = normalise(pd.read_parquet(FULL))
    new = normalise(con.execute("""SELECT f.* FROM features f
                                   SEMI JOIN application_train a USING (SK_ID_CURR)""").df())
    key = "SK_ID_CURR"
    pd.testing.assert_frame_equal(old.sort_values(key).reset_index(drop=True),
                                  new.sort_values(key).reset_index(drop=True),
                                  check_dtype=False, rtol=1e-6)
