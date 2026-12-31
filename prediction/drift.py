"""Do the latest days still look like those the model in use has learned from? Report made with Evidently.

    docker compose --profile airflow run --rm --no-deps --entrypoint /opt/monitoring/bin/python airflow -m prediction.drift

Reads the training table and the model in use, writes data/drift/day-<last day>.html and .json. Exit code 1 = drift.
Two questions, always about the last 5 days together, because one day varies too much alone:
    the data      is the traffic distributed as before, and is each road as far from its own habits as before?
    the model     is its error larger than before, on days it has not learned from?
The limits are not chosen by hand: groups of 5 ordinary days are compared with the other ordinary days, and the largest
difference found, plus 10%, is still called normal. Evidently's own limit (0.1) calls many ordinary days a drift.
"""
import argparse
import html
import json
import os
import random
import sys
from pathlib import Path

import lightgbm as lgb
import pandas as pd
from scipy.stats import wasserstein_distance

from .build_table import ROOT, TRAINING_DIR
from .forecaster import MODEL_DIR
from .train import ANSWER, add_usual, read_table

DRIFT_DIR = ROOT / "data" / "drift"
RECENT = 5                    # days
GROUPS, MARGIN = 100, 1.1
COLUMNS = {"vehicles_15min": "Véhicules par rue en 15 min", "speed_15min": "Vitesse", "occupancy_15min": "Occupation",
           "city_vehicles_15min": "Véhicules dans toute la ville", "away_from_usual": "Écart de chaque rue à son habitude"}
VERDICTS = {"none": "Pas de dérive : les dernières journées ressemblent à celles que le modèle connaît.",
            "data": "Le trafic a changé, mais le modèle ne se trompe pas plus qu'avant.",
            "model": "Le modèle se trompe plus qu'avant : il faut le réentraîner avec les nouvelles journées."}


def distance(current, reference):
    """The distance of Evidently: 0 = same distribution, 1 = moved by one standard deviation."""
    current, reference = current.dropna(), reference.dropna()
    return wasserstein_distance(current, reference) / max(reference.std(), 0.001)


def with_errors(table, model_dir):
    """The table, with the error of the model and the distance of each road to its habits."""
    model = lgb.Booster(model_str=(model_dir / "traffic_model.txt").read_text())
    table = add_usual(table, pd.read_csv(model_dir / "usual_traffic.csv", dtype={"road": str}))
    return table.assign(error=(table[ANSWER] - model.predict(table[model.feature_name()])).abs(),
                        away_from_usual=(table[ANSWER] - table.usual_corrected).abs())


def ordinary_limits(reference):
    """(largest distance of each column, largest ratio of the errors) between a group of ordinary days and the others."""
    days, rng = sorted(reference.day.unique().tolist()), random.Random(1)
    size = min(RECENT, len(days) // 2)
    errors = reference.groupby("day").error.mean()
    limits, ratio = dict.fromkeys(COLUMNS, 0.0), 1.0
    for _ in range(GROUPS):
        group = rng.sample(days, size)
        chosen = reference.day.isin(group)
        for column in COLUMNS:
            limits[column] = max(limits[column], distance(reference[column][chosen], reference[column][~chosen]))
        ratio = max(ratio, errors[group].mean() / errors.drop(group).mean())
    return {column: limit * MARGIN for column, limit in limits.items()}, ratio * MARGIN


def compare(table, info):
    """What has changed. info: the days used by the model, from model_info.json."""
    days = sorted(table.day.unique().tolist())
    recent = days[-RECENT:]
    learned = [day for day in days if day in info["train_days"] and day not in recent]
    before = [day for day in days if day not in info["train_days"] and day not in recent]      # never learned either
    unseen = [day for day in recent if day not in info["train_days"]]
    if len(learned) < 2 * RECENT or not before or not unseen:
        sys.exit(f"not enough days to compare: {len(learned)} learned, {len(before)} older ones never learned, "
                 f"{len(unseen)} recent ones never learned")
    limits, ratio = ordinary_limits(table[table.day.isin(learned)])
    current, reference = table[table.day.isin(recent)], table[table.day.isin(learned)]
    # the distance to the habits is smaller on the days that made the habits: like the error, it needs days never learned
    older = table[table.day.isin(before)]
    columns = {column: {"distance": float(distance(
        current[column], (older if column == "away_from_usual" else reference)[column])), "limit": float(limits[column])}
        for column in COLUMNS}
    error = float(table[table.day.isin(unseen)].groupby("day").error.mean().mean())
    usual = float(older.groupby("day").error.mean().mean())
    drifted = [column for column, values in columns.items() if values["distance"] > values["limit"]]
    return {"recent": recent, "learned": learned, "before": before, "columns": columns, "drifted": drifted,
            "error": {"recent": error, "before": usual, "limit": usual * ratio},
            "verdict": "model" if error > usual * ratio else "data" if drifted else "none"}


def summary(result):
    """The conclusion in French, above the charts of Evidently."""
    row = "<tr><td>{}</td><td>{:.2f}</td><td>{:.2f}</td><td>{}</td></tr>".format
    error = result["error"]
    lines = [row("Erreur du modèle (véhicules)", error["recent"], error["limit"],
                 "⚠ dépassé" if error["recent"] > error["limit"] else "normal")]
    lines += [row(html.escape(COLUMNS[column]), values["distance"], values["limit"],
                  "⚠ dépassé" if column in result["drifted"] else "normal") for column, values in result["columns"].items()]
    return (f'<section style="font:16px sans-serif;max-width:60em;margin:2em auto">'
            f'<h1>{html.escape(VERDICTS[result["verdict"]])}</h1>'
            f'<p>Journées {result["recent"][0]} à {result["recent"][-1]}, comparées à {len(result["learned"])} journées '
            f'apprises par le modèle. Erreur habituelle : {error["before"]:.2f} véhicules.</p>'
            f'<table cellpadding="6" border="1" style="border-collapse:collapse"><tr><th>Mesure</th><th>Écart</th>'
            f'<th>Limite normale</th><th>Résultat</th></tr>{"".join(lines)}</table></section>')


def write_report(table, result, target):
    os.environ["DO_NOT_TRACK"] = "1"                  # no usage statistics sent to Evidently
    from evidently import Report
    from evidently.metrics import ValueDrift
    before = table.day.isin(result["before"])
    reference = table[table.day.isin(result["learned"])][list(COLUMNS)]
    reference = reference.assign(away_from_usual=table.away_from_usual[before].sample(
        len(reference), replace=True, random_state=1).to_numpy())
    report = Report([ValueDrift(column=column, method="wasserstein", threshold=values["limit"])
                     for column, values in result["columns"].items()])
    report.run(table[table.day.isin(result["recent"])][list(COLUMNS)], reference).save_html(str(target))
    page = target.read_text(encoding="utf-8")
    start = page.index(">", page.index("<body")) + 1
    target.write_text(page[:start] + summary(result) + page[start:], encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--table", type=Path, default=TRAINING_DIR / "training_table.csv")
    parser.add_argument("--output", type=Path, default=DRIFT_DIR)
    args = parser.parse_args()
    table = with_errors(read_table(args.table), MODEL_DIR)
    result = compare(table, json.loads((MODEL_DIR / "model_info.json").read_text()))
    args.output.mkdir(parents=True, exist_ok=True)
    target = args.output / f"day-{result['recent'][-1]:04d}.html"
    target.with_suffix(".json").write_text(json.dumps(result, indent=1))
    write_report(table, result, target)
    print(f"days {result['recent']} compared with days {result['learned']}")
    for column, values in result["columns"].items():
        print(f"  {column:<22} {values['distance']:.3f}   limit {values['limit']:.3f}"
              f"{'   DRIFT' if column in result['drifted'] else ''}")
    error = result["error"]
    print(f"  {'error of the model':<22} {error['recent']:.2f}    limit {error['limit']:.2f}, before {error['before']:.2f}"
          f"{'   DRIFT' if result['verdict'] == 'model' else ''}\nreport: {target}")
    if result["verdict"] != "none":
        sys.exit({"data": "the traffic has changed", "model": "the model makes larger errors"}[result["verdict"]])


if __name__ == "__main__":
    main()
