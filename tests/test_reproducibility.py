"""Same seed + same scenario + same SUMO version = same data, and any run can be replayed."""
import json

import pytest

from simulator import engine as engine_module
from simulator.commands import parse_command
from simulator.scenario import ScenarioError, ScenarioRunner, load_replay, parse_scenario

FILES = ("observations.jsonl", "ground_truth.jsonl", "events.jsonl")


@pytest.fixture(scope="module")
def road_point(small_city):
    """Middle of the longest road."""
    road = max(small_city.getEdges(), key=lambda e: e.getLength())
    (x1, y1), (x2, y2) = road.getShape()[:2]
    lon, lat = small_city.convertXY2LonLat((x1 + x2) / 2, (y1 + y2) / 2)
    return {"lon": lon, "lat": lat}


def scenario(point, seed=1):
    return parse_scenario({
        "name": "Test", "seed": seed, "start_time": "07:00", "duration_minutes": 15,
        "demand": [{"at": "07:00", "factor": 0.5}, {"at": "07:10", "factor": 1.5}],
        "events": [{"at": "07:03", "action": "create_accident", "duration": 300, "all_lanes": True, **point}]})


def play(plan, user_commands=()):
    """Run a scenario to its end; user_commands is a list of (time, origin, command)."""
    runner, pending = ScenarioRunner(plan), list(user_commands)
    while not runner.finished:
        while pending and pending[0][0] <= runner.engine.time:
            _, origin, command = pending.pop(0)
            runner.execute(parse_command(command), origin)
        runner.step()
    runner.stop()
    return runner.engine.run_dir


def content(run_dir):
    return {name: (run_dir / name).read_text() for name in FILES}


def events(run_dir):
    return [json.loads(line) for line in (run_dir / "events.jsonl").read_text().splitlines()]


def test_two_identical_runs_give_the_same_files(road_point):
    first, second = content(play(scenario(road_point))), content(play(scenario(road_point)))
    assert first == second
    assert all(first.values())


def test_another_seed_gives_other_data(road_point):
    assert content(play(scenario(road_point, 1)))["observations.jsonl"] != \
        content(play(scenario(road_point, 2)))["observations.jsonl"]


def test_replay_of_a_run_with_user_commands(road_point):
    probe = ScenarioRunner(scenario(road_point), record=False)
    sensor = next(iter(probe.engine.stations))
    probe.stop()
    original = play(scenario(road_point), [
        (120.5, "web", {"action": "set_sensor_failure", "road": sensor, "failed": True}),
        (240, "unity", {"action": "create_accident", "all_lanes": True, **road_point}),
        (400, "react", {"action": "set_demand", "factor": 0.2}),
        (500, "web", {"action": "clear_accidents"})])
    assert content(play(load_replay(original))) == content(original)
    assert {e["origin"] for e in events(original) if e["type"] == "command"} == {"scenario", "web", "unity", "react"}


def test_demand_set_by_hand_replaces_the_curve(road_point):
    run = events(play(scenario(road_point), [(300, "web", {"action": "set_demand", "factor": 0.2})]))
    demand = [e for e in run if e.get("action") == "set_demand"]
    assert demand[-1]["origin"] == "web" and demand[-1]["t"] == 300


def test_restart_gives_the_same_data(road_point):
    runner = ScenarioRunner(scenario(road_point))
    for _ in range(500):
        runner.step()
    runner.restart()
    while not runner.finished:
        runner.step()
    runner.stop()
    assert content(runner.engine.run_dir) == content(play(scenario(road_point)))


def test_replay_after_a_crash_uses_what_was_saved(road_point):
    original = play(scenario(road_point))
    lines = (original / "events.jsonl").read_text().splitlines()
    (original / "events.jsonl").write_text("\n".join(lines[:-1]) + "\n")     # no "stopped" event
    assert load_replay(original).duration == 900


def test_replay_is_refused_if_the_city_changed(road_point, monkeypatch):
    original = play(scenario(road_point))
    monkeypatch.setattr(engine_module.SimulationEngine, "_compute_fingerprint", lambda self: {"city": "x", "sumo": "y"})
    with pytest.raises(ScenarioError, match="rebuilt"):
        ScenarioRunner(load_replay(original))


@pytest.mark.parametrize("change, message", [
    ({"duration_minutes": 600}, "higher --hours"),
    ({"events": [{"at": "07:03", "action": "create_accident", "lon": 0, "lat": 0}]}, "No road within 60 m"),
    ({"events": [{"at": "07:03", "action": "set_sensor_failure", "road": "nowhere", "failed": True}]}, "No sensor"),
])
def test_scenarios_that_do_not_fit_the_city_are_refused(small_city, change, message):
    plan = parse_scenario({"name": "Test", "seed": 1, "start_time": "07:00", "duration_minutes": 10, **change})
    with pytest.raises(ScenarioError, match=message):
        ScenarioRunner(plan)
