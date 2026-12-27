"""Scenario files: what is accepted, and clear refusals for the rest."""
import copy
from pathlib import Path

import pytest

from simulator.scenario import ScenarioError, load_scenario, parse_scenario

SCENARIOS = Path(__file__).resolve().parent.parent / "scenarios"
VALID = {
    "name": "Test", "seed": 1, "start_time": "07:00", "duration_minutes": 20,
    "demand": [{"at": "07:00", "factor": 0.5}, {"at": "07:10", "factor": 1.0}],
    "events": [{"at": "07:05", "action": "create_accident", "lon": -7.6, "lat": 33.5}],
}


def demand_at(scenario, t):
    return [c["factor"] for time, _, c in scenario.schedule if c["action"] == "set_demand" and time <= t][-1]


def test_demand_curve_is_interpolated_then_constant():
    scenario = parse_scenario(VALID)
    assert demand_at(scenario, 0) == 0.5
    assert demand_at(scenario, 300) == 0.75
    assert demand_at(scenario, 1199) == 1.0


def test_event_time_is_relative_to_the_start():
    accident = [e for e in parse_scenario(VALID).schedule if e[2]["action"] == "create_accident"]
    assert accident == [(300, "scenario", {"action": "create_accident", "lon": -7.6, "lat": 33.5,
                                          "duration": 600.0, "all_lanes": False})]


@pytest.mark.parametrize("path, value, message", [
    (("seed",), None, "seed"),
    (("seed",), "abc", "seed"),
    (("duration_minutes",), -5, "duration_minutes"),
    (("duration_minutes",), "long", "duration_minutes"),
    (("start_time",), 1020, "HH:MM"),                         # 17:00 without quotes is a number in YAML
    (("speling",), 1, "unknown field 'speling'"),
    (("demand", 1, "at"), "07:00", "times must increase"),
    (("demand", 1, "factor"), 9, "demand, item 2"),
    (("demand", 1, "at"), "09:00", "outside the scenario"),
    (("events", 0, "at"), "06:00", "outside the scenario"),
    (("events", 0, "action"), "explode", "unknown action 'explode'"),
    (("events", 0, "lon"), "west", "create_accident: lon"),
    (("events", 0, "durration"), 5, "unknown field 'durration'"),
    (("events",), "none", "events: list expected"),
])
def test_invalid_scenarios_are_refused_with_a_clear_message(path, value, message):
    data = copy.deepcopy(VALID)
    target = data
    for key in path[:-1]:
        target = target[key]
    target[path[-1]] = value
    with pytest.raises(ScenarioError, match=message):
        parse_scenario(data)


@pytest.mark.parametrize("name", ["name", "seed", "duration_minutes"])
def test_required_fields(name):
    with pytest.raises(ScenarioError, match=f"missing field '{name}'"):
        parse_scenario({k: v for k, v in VALID.items() if k != name})


@pytest.mark.parametrize("content", ["", "- a\n- b", "name: [", None])
def test_unreadable_files(tmp_path, content):
    path = tmp_path / "bad.yaml"
    if content is not None:
        path.write_text(content)
    with pytest.raises(ScenarioError, match="Invalid scenario"):
        load_scenario(path)


@pytest.mark.parametrize("path", sorted(SCENARIOS.glob("*.yaml")), ids=lambda p: p.stem)
def test_provided_scenarios_are_valid(path):
    assert load_scenario(path).schedule


def test_accident_scenario_only_differs_by_its_accident():
    reference, accident = load_scenario(SCENARIOS / "rush_hour.yaml"), load_scenario(SCENARIOS / "rush_hour_accident.yaml")
    assert (reference.seed, reference.start_time, reference.duration) == (accident.seed, accident.start_time, accident.duration)
    extra = [e for e in accident.schedule if e not in reference.schedule]
    assert [e[2]["action"] for e in extra] == ["create_accident"]
    assert [e for e in accident.schedule if e in reference.schedule] == reference.schedule
