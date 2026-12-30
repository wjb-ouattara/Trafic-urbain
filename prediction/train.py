"""Train a candidate model on this computer, with the same recipe as train_model.ipynb.

    python -m prediction.train          # reads data/training/training_table.csv, writes data/model/candidate/

The model in use is not touched: see prediction/release.py. The days are split in order: the last sixth to test, the
sixth before to choose the number of trees, the others to learn.
"""
import argparse
import json
from pathlib import Path

import lightgbm as lgb
import pandas as pd

from .build_table import TRAINING_DIR
from .features import INPUTS
from .forecaster import MODEL_DIR

MODEL_INPUTS = [*INPUTS, "usual_next_15min", "busy_today", "usual_corrected"]
ANSWER = "vehicles_next_15min"
PARAMETERS = {"objective": "poisson", "metric": "l1", "learning_rate": 0.04, "num_leaves": 31, "min_data_in_leaf": 200,
              "feature_fraction": 0.7, "bagging_fraction": 0.8, "bagging_freq": 1, "seed": 1, "verbose": -1,
              "deterministic": True, "force_row_wise": True, "num_threads": 4}      # same table = same model


def read_table(path):
    return pd.read_csv(path, dtype={"road": str})


def split_days(table):
    """(days to learn, days to choose the number of trees, days to test)"""
    days = sorted(table.day.unique().tolist())
    size = max(1, len(days) // 6)
    if len(days) < 2 * size + 2:
        raise SystemExit(f"only {len(days)} days: at least 4 are needed")
    return days[:-2 * size], days[-2 * size:-size], days[-size:]


def usual_traffic(table, train_days):
    """Usual count of each road, and of the whole city, at each time of the training days."""
    known = table[table.day.isin(train_days)]
    city = known.drop_duplicates(["day", "minute_of_day"]).groupby("minute_of_day").city_vehicles_15min.mean()
    usual = known.groupby(["road", "minute_of_day"])[ANSWER].mean().rename("usual_next_15min").reset_index()
    return usual.merge(city.rename("usual_city_15min"), on="minute_of_day")


def add_usual(table, usual, train_days=()):
    """Add the inputs that compare with an ordinary day. A training day is left out of its own usual value."""
    table = table.merge(usual, on=["road", "minute_of_day"], how="left")
    own = table.day.isin(train_days) & table[ANSWER].notna()
    if own.any():
        others = table[own].groupby(["road", "minute_of_day"])[ANSWER].transform("count") - 1
        table.loc[own, "usual_next_15min"] = (
            (table.usual_next_15min[own] * (others + 1) - table[ANSWER][own]) / others.where(others > 0))
    table["busy_today"] = table.city_vehicles_15min / table.usual_city_15min
    table["usual_corrected"] = table.usual_next_15min * table.busy_today
    return table.dropna(subset=["usual_corrected"])


def train(table, output):
    """Write the model, its usual traffic, and the days it has used."""
    train_days, tune_days, test_days = split_days(table)
    usual = usual_traffic(table, train_days)
    full = add_usual(table, usual, train_days)
    learn, tune = (full[full.day.isin(days)] for days in (train_days, tune_days))
    model = lgb.train(PARAMETERS, lgb.Dataset(learn[MODEL_INPUTS], learn[ANSWER]), num_boost_round=1500,
                      valid_sets=[lgb.Dataset(tune[MODEL_INPUTS], tune[ANSWER])],
                      callbacks=[lgb.early_stopping(50, verbose=False)])
    output.mkdir(parents=True, exist_ok=True)
    (output / "comparison.json").unlink(missing_ok=True)          # it was about the previous candidate
    # text rather than file name: LightGBM cannot open every path
    (output / "traffic_model.txt").write_text(model.model_to_string(num_iteration=model.best_iteration))
    usual.to_csv(output / "usual_traffic.csv", index=False)
    (output / "model_info.json").write_text(json.dumps(
        {"train_days": train_days, "tune_days": tune_days, "test_days": test_days, "trees": model.best_iteration}))
    print(f"learned on days {train_days}\nnumber of trees chosen on days {tune_days}: {model.best_iteration}\n"
          f"never seen: days {test_days}\nwritten in {output}")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--table", type=Path, default=TRAINING_DIR / "training_table.csv")
    parser.add_argument("--output", type=Path, default=MODEL_DIR / "candidate")
    args = parser.parse_args()
    train(read_table(args.table), args.output)


if __name__ == "__main__":
    main()
