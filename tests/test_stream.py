"""Scenarios with their own trips, and the optional copy of the observations for Kafka."""
import json

import pytest

from simulator.scenario import ScenarioError, ScenarioRunner, parse_scenario

DEMO = {"name": "Demo", "seed": 5, "duration_minutes": 3, "daily_trips": True}


class FakeStream:
    def __init__(self):
        self.runs, self.observations = [], []

    def start_run(self, run, seed, info):
        self.runs.append((run, seed, info["scenario"]))
        self.observations.clear()

    def send_observation(self, observation):
        self.observations.append(observation)


def finish(runner):
    while not runner.finished:
        runner.step()


def test_the_seed_also_changes_the_trips():
    scenario = parse_scenario(DEMO)
    assert scenario.trips == {"seed": 5, "hours": 0.05}
    assert scenario.with_seed(6).trips == {"seed": 6, "hours": 0.05} and scenario.trips["seed"] == 5
    assert parse_scenario({**DEMO, "daily_trips": False}).with_seed(6).trips is None
    with pytest.raises(ScenarioError, match="daily_trips"):
        parse_scenario({**DEMO, "daily_trips": "yes"})


def test_stream_receives_what_the_file_receives(small_city):
    """Also from the trips of the city to drawn trips, and back, as when a scenario is chosen in the page."""
    stream = FakeStream()
    city_trips = parse_scenario({"name": "City", "seed": 1, "duration_minutes": 3})
    runner = ScenarioRunner(city_trips, stream=stream)
    files = []
    for scenario in (None, parse_scenario(DEMO), city_trips):
        if scenario:
            runner.change_scenario(scenario)
        finish(runner)
        runner.engine.observations_file.flush()
        files.append((runner.engine.run_dir / "observations.jsonl").read_text())
        assert [json.loads(line) for line in files[-1].splitlines()] == stream.observations != []
    runner.stop()
    assert files[0] == files[2] != files[1]
    assert [run[1:] for run in stream.runs] == [(1, "City"), (5, "Demo"), (1, "City")]
