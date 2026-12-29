"""The model inputs only use measurements already received, and the table never reads the ground truth."""
import csv

import numpy as np
import pytest

from prediction import build_table
from prediction.features import INPUTS, SensorHistory
from prediction.forecaster import LiveRun

NOBODY = np.array([1, 0])


def history(delay=0, lost=()):
    """Two sensors during an hour: 2 vehicles per minute on the first one, 4 on the second one."""
    day = SensorHistory(["a", "b"], 60, start_time=6 * 3600)
    for minute in range(1, 61):
        for sensor, vehicles in (("a", 2), ("b", 4)):
            if (sensor, minute) not in lost:
                day.add({"sensor": sensor, "measured_at": minute * 60.0, "arrived_at": minute * 60.0 + delay,
                         "vehicles": vehicles, "speed_kmh": 10.0 * vehicles, "occupancy_pct": 1.0})
    return day


def test_inputs_of_a_steady_road():
    inputs = history().inputs(30, NOBODY, NOBODY)
    assert list(inputs) == INPUTS
    assert {name: values[0] for name, values in inputs.items()} == pytest.approx({
        "minute_of_day": 390, "vehicles_5min": 10, "vehicles_15min": 30, "vehicles_30min": 60, "speed_15min": 20,
        "occupancy_15min": 1, "received_15min": 1, "upstream_vehicles_15min": 60, "downstream_vehicles_15min": 60,
        "city_vehicles_15min": 90})


def test_the_future_never_changes_the_inputs():
    day, changed = history(delay=5), history(delay=5)
    changed.vehicles[29:] = 1000         # minute 30 was measured at 30:00 but only arrives 5 s later
    for name, values in day.inputs(30, NOBODY, NOBODY).items():
        assert values == pytest.approx(changed.inputs(30, NOBODY, NOBODY)[name]), name


def test_a_lost_minute_does_not_lower_the_count():
    day = history(lost={("a", 20), ("a", 40)})
    assert day.inputs(30, NOBODY, NOBODY)["vehicles_15min"][0] == pytest.approx(30)
    assert day.answer(30)[0] == pytest.approx(30)


def test_no_answer_when_too_much_is_lost():
    answer = history(lost={("a", minute) for minute in range(31, 35)}).answer(30)
    assert np.isnan(answer[0]) and answer[1] == 60


def test_table_of_a_simulated_day(small_city, tmp_path, monkeypatch):
    from simulator import dataset, engine
    monkeypatch.setattr(engine, "RUNS_DIR", engine.RUNS_DIR)
    monkeypatch.setattr(dataset, "DATASET_DIR", tmp_path)
    monkeypatch.setattr(build_table, "CITY_DIR", engine.CITY_DIR)
    monkeypatch.setattr(build_table, "MIN_FLOW", 0.2)
    dataset.generate_day(1, 3600)
    (tmp_path / "day-0001" / "ground_truth.jsonl").unlink()          # not needed, so never used
    target = tmp_path / "table.csv"
    monkeypatch.setattr("sys.argv", ["build_table", "--dataset", str(tmp_path), "--output", str(target)])
    build_table.main()
    with open(target, encoding="utf-8") as lines:
        rows = list(csv.DictReader(lines))
    assert list(rows[0]) == build_table.COLUMNS
    # 06:15 is left out: the last minute of a day is still on its way when the day stops
    assert {row["time"] for row in rows} == {"06:00", "06:05", "06:10"}
    assert all(float(row["vehicles_next_15min"]) >= 0 for row in rows)


class SteadyForecaster:
    """Always announces 30 vehicles on the first road."""
    sensors = ["a", "b"]

    def predict(self, history, minute):
        return {"a": (30.0, 28.0)}


def test_live_run_predicts_every_five_minutes_then_checks():
    live, made, counted = LiveRun(SteadyForecaster(), 6 * 3600), [], []
    for minute in range(1, 61):
        for sensor in "ab":
            predictions, actuals = live.add({"sensor": sensor, "measured_at": minute * 60, "vehicles": 2,
                                             "arrived_at": minute * 60 + 1.0, "speed_kmh": None, "occupancy_pct": 0.0})
            made, counted = made + predictions, counted + actuals
    # the first measurement of minute m + 1 shows that everything of minute m has arrived
    assert made == [("a", minute * 60, 30.0, 28.0) for minute in range(30, 61, 5)]
    assert {(sensor, made_at // 60) for sensor, made_at, _ in counted} == {("a", 30), ("a", 35), ("a", 40)}
    assert all(actual == 30 for _, _, actual in counted)
