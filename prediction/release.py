"""Put a candidate model in use, only if it is better.

    python -m prediction.release compare     # candidate, model in use and simple rule, on days neither model has seen
    python -m prediction.release replace     # exit code 99 if the candidate is not the best: nothing changes then

The replaced model is kept in data/model/previous/. To go back, copy its files to data/model/.
"""
import argparse
import hashlib
import json
import os
import shutil
import sys
from datetime import datetime
from pathlib import Path

import lightgbm as lgb
import pandas as pd

from .build_table import TRAINING_DIR
from .forecaster import MODEL_DIR
from .train import ANSWER, add_usual, read_table

REFUSED = 99                  # Airflow shows the step as skipped
FILES = ("traffic_model.txt", "usual_traffic.csv", "model_info.json")
RULE = "usual_corrected"


def fingerprint(folder):
    digest = hashlib.sha256()
    for name in FILES:
        digest.update((folder / name).read_bytes())
    return digest.hexdigest()[:16]


def days_used(folder):
    if not (folder / "model_info.json").exists():
        sys.exit(f"{folder / 'model_info.json'} is missing: without the days this model has learned from, "
                 "the comparison could be unfair")
    info = json.loads((folder / "model_info.json").read_text())
    return {*info["train_days"], *info["tune_days"]}


def predict(folder, table):
    """The table, with what this model and its own usual traffic announce."""
    model = lgb.Booster(model_str=(folder / "traffic_model.txt").read_text())
    table = add_usual(table, pd.read_csv(folder / "usual_traffic.csv", dtype={"road": str}))
    return table.assign(model=model.predict(table[model.feature_name()]))


def compare(table, model_dir):
    """Mean errors, in vehicles per 15 minutes, on the same lines for everyone."""
    candidate, keys = model_dir / "candidate", ["day", "minute_of_day", "road"]
    info = json.loads((candidate / "model_info.json").read_text())
    days = sorted(set(info["test_days"]) - days_used(model_dir) - days_used(candidate))
    if not days:
        sys.exit("no day is new for both models: simulate more days first")
    table = table[table.day.isin(days)]
    new, current = predict(candidate, table), predict(model_dir, table)
    both = new.merge(current[[*keys, "model"]], on=keys, suffixes=("_candidate", "_current"))
    errors = {name: float((both[column] - both[ANSWER]).abs().mean()) for name, column in
              (("candidate", "model_candidate"), ("current", "model_current"), ("simple_rule", RULE))}
    result = {"days": days, "lines": len(both), "errors": errors,
              "better": errors["candidate"] < min(errors["current"], errors["simple_rule"]),
              "candidate": fingerprint(candidate), "current": fingerprint(model_dir),
              "archive": f"{datetime.now():%Y%m%d-%H%M%S}"}
    (candidate / "comparison.json").write_text(json.dumps(result, indent=1))
    print(f"mean error on days {days}, never seen by either model ({len(both)} lines):")
    for name, error in errors.items():
        print(f"  {name:<12} {error:.3f}")
    print("the candidate is", "the best" if result["better"] else "NOT the best")
    return result


def replace(model_dir):
    """True if the candidate is now in use. Can be run again after an interruption."""
    candidate = model_dir / "candidate"
    if not (candidate / "comparison.json").exists():
        sys.exit("run the comparison first")
    result = json.loads((candidate / "comparison.json").read_text())
    if not result["better"]:
        print("the model in use is kept: the candidate is not the best")
        return False
    if fingerprint(candidate) != result["candidate"]:
        sys.exit("the candidate has changed since the comparison: compare again")
    archive = model_dir / "previous" / result["archive"]
    if not archive.exists():
        if fingerprint(model_dir) != result["current"]:
            sys.exit("the model in use has changed since the comparison: compare again")
        unfinished = archive.with_name(archive.name + ".unfinished")
        unfinished.mkdir(parents=True, exist_ok=True)
        for name in FILES:
            shutil.copyfile(model_dir / name, unfinished / name)
        unfinished.rename(archive)
    for name in FILES:                                # each file changes at once, never half written
        shutil.copyfile(candidate / name, model_dir / f"{name}.new")
    for name in FILES:
        os.replace(model_dir / f"{name}.new", model_dir / name)
    print(f"the candidate is now in use; the previous model is in {archive}\n"
          "prediction.live reads the model when it starts: restart it to use the new one")
    return True


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("step", choices=("compare", "replace"))
    parser.add_argument("--table", type=Path, default=TRAINING_DIR / "training_table.csv")
    parser.add_argument("--model-dir", type=Path, default=MODEL_DIR)
    args = parser.parse_args()
    if args.step == "compare":
        compare(read_table(args.table), args.model_dir)
    elif not replace(args.model_dir):
        sys.exit(REFUSED)


if __name__ == "__main__":
    main()
