"""Tests run on a small Finnish town built from examples/demo.osm, never on the user's own city."""
import json
from pathlib import Path

import pytest

from simulator import build_city, engine

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="session")
def small_city(tmp_path_factory):
    """Build the town once and redirect the simulator to temporary folders."""
    city, runs = tmp_path_factory.mktemp("city"), tmp_path_factory.mktemp("runs")
    patch = pytest.MonkeyPatch()
    patch.setattr(engine, "CITY_DIR", city)
    patch.setattr(engine, "RUNS_DIR", runs)
    patch.setattr(build_city, "CITY_DIR", city)
    net = build_city.build_network(ROOT / "examples" / "demo.osm")
    build_city.write_vehicle_types()
    build_city.place_sensors(net, city / "sensors.add.xml", 0.4, build_city.draw_habits(1200, 42))
    build_city.generate_routes(1200, 0.5, 42, city)
    (city / "city.json").write_text(json.dumps({"flow": 1200, "hours": 0.5}))
    yield net
    patch.undo()
