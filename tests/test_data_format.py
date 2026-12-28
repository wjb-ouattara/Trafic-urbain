"""The files of a real run must match docs/data_format.md, whose tables are read here."""
import json
import re
from pathlib import Path

import pytest

from simulator.commands import parse_command
from simulator.scenario import ScenarioRunner, parse_scenario

PAGE = (Path(__file__).resolve().parent.parent / "docs" / "data_format.md").read_text(encoding="utf-8")
TYPES = {"string": str, "number": (int, float), "integer": int, "number or null": (int, float, type(None))}


def table(section):
    """Rows of the table of a section, without its two header lines."""
    text = PAGE.split(f"## {section}\n")[1].split("\n## ")[0]
    return [[cell.strip() for cell in line.strip("|").split("|")] for line in text.splitlines() if line.startswith("|")][2:]


@pytest.fixture(scope="module")
def run_dir(small_city):
    """A short run in which everything that can be logged happens."""
    road = max(small_city.getEdges(), key=lambda e: e.getLength())
    (x1, y1), (x2, y2) = road.getShape()[:2]
    lon, lat = small_city.convertXY2LonLat((x1 + x2) / 2, (y1 + y2) / 2)
    runner = ScenarioRunner(parse_scenario({
        "name": "Test", "seed": 1, "start_time": "07:00", "duration_minutes": 12,
        "demand": [{"at": "07:00", "factor": 1.0}],
        "events": [{"at": "07:03", "action": "create_accident", "lon": lon, "lat": lat, "duration": 120}]}))
    sensor = next(iter(runner.engine.stations))
    for failed in (True, False):
        runner.execute(parse_command({"action": "set_sensor_failure", "road": sensor, "failed": failed}), "react")
    while not runner.finished:
        runner.step()
    runner.stop()
    return runner.engine.run_dir


def lines(run_dir, name):
    return [json.loads(line) for line in (run_dir / name).read_text(encoding="utf-8").splitlines()]


@pytest.mark.parametrize("name", ["observations.jsonl", "ground_truth.jsonl"])
def test_measurements_match_the_documentation(run_dir, name):
    expected = {field.strip("`"): TYPES[kind] for field, kind, _ in table(name)}
    rows = lines(run_dir, name)
    assert rows
    for row in rows:
        assert list(row) == list(expected)
        for field, kind in expected.items():
            assert isinstance(row[field], kind) and not isinstance(row[field], bool), (field, row)


def test_measurements_are_plausible(run_dir):
    observations = lines(run_dir, "observations.jsonl")
    assert [o["arrived_at"] for o in observations] == sorted(o["arrived_at"] for o in observations)
    for o in observations:
        assert o["arrived_at"] >= o["measured_at"] > 0 and o["measured_at"] % 60 == 0
        assert o["vehicles"] >= 0 and 0 <= o["occupancy_pct"] <= 100
    for row in lines(run_dir, "ground_truth.jsonl"):
        assert row["speed_kmh"] >= 0 and row["mean_vehicles"] > 0


def test_the_model_input_never_contains_the_truth():
    observed, true = ({row[0] for row in table(name)} for name in ("observations.jsonl", "ground_truth.jsonl"))
    assert observed & true == {"`speed_kmh`"}       # same name, but noisy on one side and exact on the other


def test_events_match_the_documentation(run_dir):
    expected = {name.strip("`"): re.findall(r"`(\w+)`", fields) for name, fields in table("events.jsonl")}
    events = lines(run_dir, "events.jsonl")
    assert (events[0]["type"], events[-1]["type"]) == ("started", "stopped")
    for event in events:
        fields = [f for f in event if f not in ("t", "type")]
        if event["type"] == "command":
            assert fields[:2] == expected["command"]
        else:
            assert sorted(fields) == sorted(expected[event["type"]]), event
    assert {e["type"] for e in events} == set(expected)      # nothing documented that never happens
