"""Varied days: reproducible, different from each other, and never mixed with those of another city."""
import json
from collections import Counter

import numpy as np
import pytest

from simulator import build_city, dataset
from simulator import engine as engine_module
from simulator.dataset_report import WINDOW, day_similarity, read_day, simple_errors, window_counts
from simulator.scenario import ScenarioError, ScenarioRunner, load_replay

FILES = ("observations.jsonl", "ground_truth.jsonl", "events.jsonl")
DURATION = 900


@pytest.fixture(scope="module")
def days(small_city, tmp_path_factory):
    """Day 1, day 1 again and day 2, 15 minutes each."""
    patch = pytest.MonkeyPatch()
    patch.setattr(engine_module, "RUNS_DIR", engine_module.RUNS_DIR)     # generate_day changes it
    folders = []
    for seed in (1, 1, 2):
        patch.setattr(dataset, "DATASET_DIR", tmp_path_factory.mktemp("dataset"))
        dataset.generate_day(seed, DURATION)
        folders.append(dataset.day_folder(seed))
    yield folders
    patch.undo()


def content(folder):
    return {name: (folder / name).read_text() for name in FILES}


def test_the_same_day_twice_gives_the_same_files(days):
    assert content(days[0]) == content(days[1])


def test_two_days_do_not_have_the_same_trips(days):
    first, again, other = (read_day(folder)[0] for folder in days)
    assert day_similarity(first, again) == pytest.approx(1)
    assert day_similarity(first, other) < 0.3


def test_a_day_can_be_replayed(days):
    runner = ScenarioRunner(load_replay(days[0]))
    while not runner.finished:
        runner.step()
    runner.stop()
    assert content(runner.engine.run_dir)["observations.jsonl"] == content(days[0])["observations.jsonl"]
    assert not runner.trips_dir.exists()


def test_drawn_days_stay_within_the_limits(small_city):
    drawn = [dataset.draw_day(seed, small_city) for seed in range(200)]
    factors = [c["factor"] for day in drawn for _, _, c in day.schedule if c["action"] == "set_demand"]
    accidents = [sum(c["action"] == "create_accident" for _, _, c in day.schedule) for day in drawn]
    assert 0 < min(factors) and max(factors) <= dataset.MAX_DEMAND
    assert set(accidents) == set(range(dataset.ACCIDENTS[0], dataset.ACCIDENTS[1] + 1))
    assert drawn[1] == dataset.draw_day(1, small_city)
    for day in drawn:
        times = [t for t, _, _ in day.schedule]
        assert times == sorted(times) and 0 <= times[0] and times[-1] < day.duration


def test_days_of_another_city_are_refused(days, monkeypatch):
    monkeypatch.setattr(dataset, "day_folder", lambda seed: days[0])
    dataset.check_same_city([1], json.loads(content(days[0])["events.jsonl"].splitlines()[0])["fingerprint"])
    with pytest.raises(ScenarioError, match="another city"):
        dataset.check_same_city([1], {"city": "other", "sumo": "other"})


def test_sensors_are_on_the_busiest_roads(small_city, tmp_path):
    roads = [e.getID() for e in small_city.getEdges() if e.getLength() >= 60 and e.allows("passenger")]
    target = tmp_path / "sensors.xml"
    assert build_city.place_sensors(small_city, target, 1.5 / len(roads), Counter({roads[3]: 9, roads[0]: 5})) == 2
    assert {road for road in roads if f"|{road}_" in target.read_text()} == {roads[0], roads[3]}


def test_simple_predictions():
    steady = np.full((60, 1), 3.0)
    steady[7] = np.nan                                       # a lost minute does not lower the count
    assert window_counts(steady).ravel().tolist() == [3 * WINDOW] * 4
    now, usual, mean, roads = simple_errors([steady, np.vstack([steady, steady[-15:]]) + 1])     # days of unequal length
    assert (now, usual, mean, roads) == pytest.approx((0, WINDOW, 3.5 * WINDOW, 1))
