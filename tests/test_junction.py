"""Figures of the junction, and the reference they are compared with."""
import json
import subprocess
import sys

import pytest
from traci import constants as tc

from simulator import engine as engine_module
from simulator import reference as reference_module
from simulator import scenario as scenario_module
from simulator.junction import JunctionMonitor
from simulator.reference import Reference, compute, reference_file, write
from simulator.scenario import ScenarioError, load_scenario, parse_scenario
from simulator.server import SimulationController

BASE = 'name: Base\nseed: 5\nduration_minutes: 10\ncompare_with: base\n'


@pytest.fixture
def busy_junction(small_city):
    """The small town does not have the junction of Casablanca: use its crossing with the fastest streets."""
    def importance(node):
        streets = [r for r in node.getIncoming() if r.allows("passenger") and r.getLength() > 60]
        return len(streets) >= 3, sum(r.getSpeed() for r in streets), node.getID()
    node = max(small_city.getNodes(), key=importance)
    return node


@pytest.fixture
def scenarios(small_city, busy_junction, tmp_path, monkeypatch):
    create = JunctionMonitor.create
    lonlat = small_city.convertXY2LonLat(*busy_junction.getCoord()[:2])
    monkeypatch.setattr(JunctionMonitor, "create", classmethod(lambda cls, net: create(net, lonlat)))
    monkeypatch.setattr(scenario_module, "SCENARIOS_DIR", tmp_path)
    monkeypatch.setattr(reference_module, "REFERENCE_DIR", tmp_path / "reference")
    road = max((r for r in busy_junction.getIncoming() if r.allows("passenger")), key=lambda r: (r.getLength(), r.getID()))
    x, y = road.getShape()[-1]
    lon, lat = small_city.convertXY2LonLat(x, y)
    (tmp_path / "base.yaml").write_text(BASE)
    (tmp_path / "crash.yaml").write_text(BASE.replace("Base", "Crash") + "events:\n  - {at: \"00:04\", action: create_accident, "
                                         f"lon: {lon}, lat: {lat}, duration: 300, all_lanes: true}}\n")
    return tmp_path


def vehicle(road, position, speed):
    return {tc.VAR_ROAD_ID: road, tc.VAR_LANEPOSITION: position, tc.VAR_SPEED: speed}


def test_counts_the_queue_from_the_stop_line(small_city, busy_junction):
    monitor = JunctionMonitor(small_city, busy_junction.getCoord()[:2])
    road, (_, _, length) = max(((r, a) for r, a in monitor.approaches.items() if a[1] == 0), key=lambda item: item[1][2])
    assert length > 60
    vehicles = {"a": vehicle(road, length - 2, 0), "b": vehicle(road, length - 10, 0), "far": vehicle(road, length - 55, 0),
                "crashed": vehicle(road, length - 20, 0), "moving": vehicle(road, length - 40, 10), "elsewhere": vehicle("x", 5, 0)}
    for second in range(1, 11):
        monitor.measure(second, vehicles, {"crashed"})
    t, stopped, queue, speed, wait = monitor.latest
    assert (t, stopped, queue) == (10, 3, 10)           # the gap before "far" ends the queue
    assert speed == 9.0                                 # 10 m/s shared by 4 vehicles
    assert wait == round(sum(range(1, 11)) * 3 / 40)    # three of the four have waited 1, 2... 10 s


def test_a_city_without_the_junction_has_no_figures(small_city):
    assert JunctionMonitor.create(small_city) is None


def test_the_reference_is_identical_until_the_accident_then_differs(scenarios):
    base, crash = compute(load_scenario(scenarios / "base.yaml")), compute(load_scenario(scenarios / "crash.yaml"))
    assert len(base) == len(crash) == 60
    assert base[:24] == crash[:24]                      # up to 00:04
    assert max(c[1] - b[1] for b, c in zip(base, crash)) > 0
    assert base == compute(load_scenario(scenarios / "base.yaml"))


def test_measuring_the_junction_does_not_change_the_data(scenarios, monkeypatch):
    def data():
        runner = scenario_module.ScenarioRunner(load_scenario(scenarios / "crash.yaml"))
        while not runner.finished:
            runner.step()
        runner.stop()
        return [(runner.engine.run_dir / n).read_text() for n in ("observations.jsonl", "ground_truth.jsonl", "events.jsonl")]
    with_figures = data()
    monkeypatch.setattr(JunctionMonitor, "create", classmethod(lambda cls, net: None))
    assert with_figures == data()


def test_the_server_compares_only_when_it_is_fair(scenarios, monkeypatch):
    started = []

    class Process:
        def __init__(self, command, **options):
            started.append(command)

        def poll(self):
            return 0

        def terminate(self): pass
        def wait(self): pass

    monkeypatch.setattr(subprocess, "Popen", Process)
    monkeypatch.setenv("SCENARIO", str(scenarios / "crash.yaml"))
    base = load_scenario(scenarios / "base.yaml")
    samples = compute(base)
    controller = SimulationController()
    try:
        assert controller.junction_state() == {"now": None, "reference": None, "reference_state": "computing"}
        assert started == [[sys.executable, "-m", "simulator.reference", "base", "--seed", "5"]]
        write(reference_file(base, controller.engine.fingerprint), samples)
        controller.reference.update()
        for _ in range(60):
            controller.runner.step()
        state = controller.junction_state()
        assert state["reference_state"] == "ready" and state["now"] == state["reference"] and state["now"]["t"] == 30
        json.dumps(controller.junction_history())
        controller.runner.execute({"action": "set_demand", "factor": 1.5}, "react")
        assert (controller.junction_state()["reference_state"], controller.junction_state()["reference"]) == ("changed", None)
    finally:
        controller.runner.stop()
        controller.reference.stop()


def test_a_reference_that_cannot_be_computed_is_reported(scenarios, monkeypatch):
    monkeypatch.setattr(subprocess, "Popen", lambda *a, **k: type("P", (), {"poll": lambda s: 1, "terminate": lambda s: None, "wait": lambda s: None})())
    reference = Reference()
    reference.follow(load_scenario(scenarios / "crash.yaml"), engine_module.city_fingerprint())
    reference.update()
    assert reference.state == "failed" and reference.at(100) is None


def test_compare_with_must_be_a_name():
    with pytest.raises(ScenarioError, match="compare_with"):
        parse_scenario({"name": "x", "seed": 1, "duration_minutes": 5, "compare_with": 3})


def test_the_accident_demo_only_differs_by_its_accident():
    folder = engine_module.ROOT / "scenarios"
    rush, accident = load_scenario(folder / "demo_rush_hour.yaml"), load_scenario(folder / "demo_accident.yaml")
    assert [c for c in accident.schedule if c[2]["action"] != "create_accident"] == rush.schedule
    assert (accident.seed, accident.start_time, accident.duration) == (rush.seed, rush.start_time, rush.duration)
    assert accident.compare_with == rush.compare_with == rush.id == "demo_rush_hour"
