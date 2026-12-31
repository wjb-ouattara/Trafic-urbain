"""The drift report: quiet on ordinary days, and it says what has changed. The page needs the Airflow image."""
import json
import subprocess

import numpy as np
import pandas as pd
import pytest

from prediction import drift, train
from prediction.build_table import ROOT
from prediction.features import INPUTS

IMAGE = "urban-traffic-airflow:3.4.1"
INFO = {"train_days": list(range(1, 13))}


def make_table(days=20):
    """Four roads with their habits, busier or quieter from one day to another."""
    rng, rows = np.random.default_rng(3), []
    for day in range(1, days + 1):
        busy = rng.uniform(0.8, 1.2)
        for minute in range(360, 1200, 10):
            counts = busy * (20 + 10 * np.sin(minute / 100)) * np.array([1, 2, 3, 4])
            for road, count in enumerate(counts):
                rows.append({**dict.fromkeys(INPUTS, count), "day": day, "road": str(road), "minute_of_day": minute,
                             "city_vehicles_15min": counts.sum(), train.ANSWER: float(rng.poisson(count))})
    return pd.DataFrame(rows)


@pytest.fixture(scope="module")
def model(tmp_path_factory):
    folder, table = tmp_path_factory.mktemp("model"), make_table()
    train.train(table[table.day <= 15], folder)
    (folder / "model_info.json").write_text(json.dumps(INFO))
    return table, folder


def verdict(table, folder):
    return drift.compare(drift.with_errors(table, folder), INFO)


def test_ordinary_days_raise_no_alarm(model):
    result = verdict(*model)
    assert (result["verdict"], result["drifted"], result["recent"]) == ("none", [], [16, 17, 18, 19, 20])
    assert not set(result["learned"]) & {*result["recent"], *result["before"]}


def test_other_popular_streets_are_noticed(model):
    """The same traffic in the whole city, on other streets: only the habits of each road can tell."""
    table, folder = model[0].copy(), model[1]
    recent = table.day > 15
    table.loc[recent, "road"] = (3 - table.road[recent].astype(int)).astype(str)
    result = verdict(table, folder)
    assert "away_from_usual" in result["drifted"] and "vehicles_15min" not in result["drifted"]
    assert result["verdict"] != "none"


def test_a_model_that_makes_larger_errors_is_noticed(model):
    table, folder = model[0].copy(), model[1]
    table.loc[table.day > 15, train.ANSWER] *= 2
    result = verdict(table, folder)
    assert result["verdict"] == "model" and result["error"]["recent"] > result["error"]["limit"]


def test_too_few_days(model):
    with pytest.raises(SystemExit, match="not enough days"):
        verdict(model[0][model[0].day <= 12], model[1])


@pytest.mark.parametrize("factor, code, sentence", [(1, 0, "Pas de dérive"), (2, 1, "Le modèle se trompe plus")])
def test_page(model, tmp_path, factor, code, sentence):
    """As in the chain, with Evidently."""
    if subprocess.run(["docker", "image", "inspect", IMAGE], capture_output=True).returncode:
        pytest.skip("the Airflow image is not built")
    table, folder = model[0].copy(), model[1]
    table.loc[table.day > 15, train.ANSWER] *= factor
    table.to_csv(tmp_path / "table.csv", index=False)
    done = subprocess.run(
        ["docker", "run", "--rm", "--user", "0", "--network", "none", "-e", "PYTHONDONTWRITEBYTECODE=1",
         "-v", f"{ROOT / 'prediction'}:/project/prediction:ro", "-v", f"{folder}:/project/data/model:ro",
         "-v", f"{tmp_path}:/trial", IMAGE, "bash", "-c",
         "/opt/monitoring/bin/python -W ignore -m prediction.drift --table /trial/table.csv --output /trial/drift; "
         "code=$?; chmod -R a+rwX /trial; exit $code"], capture_output=True, text=True)
    assert done.returncode == code, done.stderr
    page = (tmp_path / "drift" / "day-0020.html").read_text(encoding="utf-8")
    assert sentence in page and "Wasserstein" in page
    assert json.loads((tmp_path / "drift" / "day-0020.json").read_text())["recent"] == [16, 17, 18, 19, 20]
