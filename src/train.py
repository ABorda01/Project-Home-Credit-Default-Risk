"""Section 5: retrain the old project's final model (WoE logistic regression) on one feature set.

    python src/train.py --features old          # also: sql, sql_delinq
    python src/train.py --features sql_delinq --seed 42

Protocol (the same for every set): the saved hold-out and folds (data/folds.parquet, made here
the first time if missing), binning + WoE fitted inside each training fold, 5-fold cross-validation
with the settings in BEST, then the model refitted on all cross-validation clients and scored once
on the hold-out.

BEST holds the settings found by the grid search in model_retraining.ipynb (C in 0.001-10 x
l1_ratio in 0-1, 20 combinations, on these same folds). sql uses old's settings: its features are
identical to old's.

Writes, in results/:
  metrics_<features>.json            CV AUC and KS per fold, hold-out AUC, Gini, KS, best settings
  predictions_<features>.parquet     SK_ID_CURR, TARGET, p_<set> for the hold-out clients
  holdout_predictions.parquet        SK_ID_CURR, TARGET, p_old, p_sql, p_delinq (the runs done so far)
Run from the repository root.
"""
import argparse
import json
import time
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
from optbinning import BinningProcess
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import make_scorer, roc_auc_score, roc_curve
from sklearn.model_selection import PredefinedSplit, StratifiedKFold, cross_validate, train_test_split
from sklearn.pipeline import Pipeline

DB = Path("data/homecredit.duckdb")
OLD = Path("data/old_features.parquet")
FOLDS = Path("data/folds.parquet")
RESULTS = Path("results")
COLUMN = {"old": "p_old", "sql": "p_sql", "sql_delinq": "p_delinq"}     # prediction column per set
BEST = {"old": {"C": 1, "l1_ratio": 1.0},                            # from the notebook's grid search
        "sql": {"C": 1, "l1_ratio": 1.0},
        "sql_delinq": {"C": 0.1, "l1_ratio": 0.5}}


def normalise(df):
    """Make DuckDB output look like pandas.read_csv output: NaN for missing values, and float
    (not pandas' nullable Int64) for integer columns with missing values."""
    for c in df.columns:
        if isinstance(df[c].dtype, pd.api.extensions.ExtensionDtype) and pd.api.types.is_integer_dtype(df[c].dtype):
            df[c] = df[c].astype("float64")
        elif df[c].dtype == object:
            df[c] = df[c].where(df[c].notna(), np.nan)
    return df


def q(sql):
    with duckdb.connect(str(DB), read_only=True) as con:
        return normalise(con.sql(sql).df())


def load_features(name):
    """Features of one set for the training clients, indexed and sorted by SK_ID_CURR."""
    if name == "old":                       # the frozen pandas features (identical to sql)
        return normalise(pd.read_parquet(OLD)).set_index("SK_ID_CURR").sort_index()
    sql = q("""SELECT f.* FROM features AS f
               SEMI JOIN application_train AS a ON a.SK_ID_CURR = f.SK_ID_CURR""")
    sql = sql.set_index("SK_ID_CURR").sort_index()
    if name == "sql":
        return sql
    delinq = q("""SELECT d.* FROM feat_delinquency AS d
                  SEMI JOIN application_train AS a ON a.SK_ID_CURR = d.SK_ID_CURR""")
    return sql.join(delinq.set_index("SK_ID_CURR"))


def load_folds(y):
    """-1 = hold-out, 0..4 = cross-validation fold; made once (same code as the notebook), then read."""
    if not FOLDS.exists():
        cv_ids, holdout_ids = train_test_split(y.index, test_size=0.2, stratify=y, random_state=42)
        fold = pd.Series(-1, index=y.index, name="fold")
        skf = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
        for k, (_, part) in enumerate(skf.split(cv_ids, y.loc[cv_ids])):
            fold.loc[cv_ids[part]] = k
        fold.reset_index().to_parquet(FOLDS, index=False)
    fold = pd.read_parquet(FOLDS).set_index("SK_ID_CURR")["fold"].reindex(y.index)
    assert fold.notna().all(), "folds.parquet does not cover every training client"
    return fold


def ks_score(y_true, y_prob):
    fpr, tpr, _ = roc_curve(y_true, y_prob)
    return (tpr - fpr).max()


def main(name, seed):
    start = time.time()
    y = q("SELECT SK_ID_CURR, TARGET FROM application_train").set_index("SK_ID_CURR")["TARGET"].sort_index()
    X = load_features(name)
    assert X.index.equals(y.index)
    fold = load_folds(y)
    ho = fold == -1
    X_cv, y_cv, fold_cv, X_ho, y_ho = X[~ho], y[~ho], fold[~ho], X[ho], y[ho]
    print(f"{name}: {X.shape[1]} columns, {len(X_cv):,} clients for CV, {len(X_ho):,} held out", flush=True)

    binning = BinningProcess(variable_names=list(X_cv.columns),
                             categorical_variables=list(X_cv.select_dtypes(exclude="number").columns),
                             min_bin_size=0.05, selection_criteria={"iv": {"min": 1e-6}})
    # No polynomial features on WoE values: each WoE value is already its bin's contribution to the
    # log-odds of default, so the score is a sum of per-variable effects. Powers or products of WoE
    # values have no such meaning and break that additive, readable score; interactions would have
    # to be built from the raw variables and binned themselves.
    pipe = Pipeline([("woe", binning),
                     ("model", LogisticRegression(solver="saga", max_iter=2000, random_state=seed, **BEST[name]))])

    # 5-fold CV on the saved folds: each fold scored by a model trained on the other four
    cv = cross_validate(pipe, X_cv, y_cv, cv=PredefinedSplit(fold_cv.to_numpy()), n_jobs=-1,
                        scoring={"auc": "roc_auc", "ks": make_scorer(ks_score, response_method="predict_proba")})
    auc_folds = [float(v) for v in cv["test_auc"]]
    ks_folds = [float(v) for v in cv["test_ks"]]

    # final model on all CV clients, scored once on the hold-out
    pipe.fit(X_cv, y_cv)
    p_ho = pipe.predict_proba(X_ho)[:, 1]
    auc_ho = roc_auc_score(y_ho, p_ho)

    metrics = {
        "features": name, "model": "WoE logistic regression", "seed": seed,
        "n_columns": X.shape[1], "n_cv": len(X_cv), "n_holdout": len(X_ho),
        "params": BEST[name], "params_source": "grid search in model_retraining.ipynb",
        "cv_auc_mean": float(np.mean(auc_folds)), "cv_auc_sd": float(np.std(auc_folds, ddof=1)),
        "cv_auc_folds": auc_folds, "cv_ks_folds": ks_folds,
        "holdout_auc": float(auc_ho), "holdout_gini": float(2 * auc_ho - 1),
        "holdout_ks": float(ks_score(y_ho, p_ho)),
        "minutes": round((time.time() - start) / 60, 1),
    }
    RESULTS.mkdir(exist_ok=True)
    (RESULTS / f"metrics_{name}.json").write_text(json.dumps(metrics, indent=2))
    pd.DataFrame({"SK_ID_CURR": X_ho.index, "TARGET": y_ho.to_numpy(), COLUMN[name]: p_ho}).to_parquet(
        RESULTS / f"predictions_{name}.parquet", index=False)

    merge_predictions()
    print_table()


def merge_predictions():
    """holdout_predictions.parquet: one row per hold-out client, one column per set run so far."""
    merged = None
    for name, col in COLUMN.items():
        f = RESULTS / f"predictions_{name}.parquet"
        if f.exists():
            p = pd.read_parquet(f)
            merged = p if merged is None else merged.merge(p, on=["SK_ID_CURR", "TARGET"], how="inner",
                                                           validate="one_to_one")
    assert merged is not None
    merged.sort_values("SK_ID_CURR").to_parquet(RESULTS / "holdout_predictions.parquet", index=False)


def print_table():
    rows = {}
    for name in COLUMN:
        f = RESULTS / f"metrics_{name}.json"
        if f.exists():
            m = json.loads(f.read_text())
            rows[name] = {"CV AUC": f"{m['cv_auc_mean']:.4f} ± {m['cv_auc_sd']:.4f}",
                          "Hold-out AUC": f"{m['holdout_auc']:.4f}", "Gini": f"{m['holdout_gini']:.4f}",
                          "KS": f"{m['holdout_ks']:.4f}", "C": m["params"]["C"],
                          "l1_ratio": m["params"]["l1_ratio"]}
    print(pd.DataFrame(rows).T.to_string())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--features", required=True, choices=list(COLUMN))
    parser.add_argument("--seed", type=int, default=10)
    args = parser.parse_args()
    main(args.features, args.seed)