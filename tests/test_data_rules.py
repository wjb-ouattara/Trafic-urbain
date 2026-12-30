"""Wrong data is refused before the training, with a message that names the column."""
import numpy as np
import pandas as pd
import pytest

from prediction.build_table import COLUMNS
from prediction.data_rules import OBSERVATIONS, TABLE, broken_rules, read_observations


def day():
    return pd.DataFrame([{"sensor": sensor, "measured_at": minute * 60.0, "arrived_at": minute * 60 + 2.5,
                          "vehicles": minute % 3, "speed_kmh": 30.5 if minute % 3 else None, "occupancy_pct": 1.0}
                         for minute in range(1, 31) for sensor in ("1#0", "2#0")])


def table():
    lines = pd.DataFrame(1.0, index=range(200), columns=COLUMNS)
    return lines.assign(day=1, time="07:45", road=[f"r{i}" for i in lines.index], street=None)


def change(data, column, value, line=3):
    """The same data with one wrong value."""
    data[column] = data[column].astype(object)
    data.loc[line, column] = value
    return data.infer_objects()


def test_correct_data_is_accepted():
    assert broken_rules(day(), OBSERVATIONS) == broken_rules(table(), TABLE) == []


@pytest.mark.parametrize("damage, message", [
    (lambda d: d.drop(columns="vehicles"), "vehicles is missing"),
    (lambda d: d.assign(colour="red"), "colour is not expected"),
    (lambda d: change(d, "vehicles", "many"), "vehicles has the wrong type"),
    (lambda d: change(d, "vehicles", 2.5), "vehicles has the wrong type"),
    (lambda d: change(d, "vehicles", -1), "vehicles must be between 0 and 200 (1 wrong lines, such as -1)"),
    (lambda d: change(d, "speed_kmh", 900.0), "speed_kmh must be between 0 and 200 (1 wrong lines, such as 900.0)"),
    (lambda d: change(d, "speed_kmh", np.nan, line=0), "speed_kmh is empty although vehicles were counted (1 wrong lines)"),
    (lambda d: change(d, "occupancy_pct", 101.0), "occupancy_pct must be between 0 and 100"),
    (lambda d: change(d, "occupancy_pct", np.nan), "occupancy_pct is empty in 1 lines"),
    (lambda d: change(d, "sensor", None), "sensor is empty in 1 lines"),
    (lambda d: change(d, "sensor", 12), "sensor"),
    (lambda d: change(d, "measured_at", 121.0), "measured_at must be the end of a minute"),
    (lambda d: change(d, "arrived_at", 10.0), "arrived_at must be 0 to 8 minutes after measured_at (1 wrong lines)"),
    (lambda d: pd.concat([d, d.head(1)], ignore_index=True), "sensor has two measurements for the same minute (1 wrong lines)"),
    (lambda d: pd.DataFrame(), "sensor is missing"),
])
def test_wrong_measurements_are_refused(damage, message):
    assert any(found.startswith(message) for found in broken_rules(damage(day()), OBSERVATIONS))


@pytest.mark.parametrize("damage, message", [
    (lambda t: t.drop(columns="speed_15min"), "speed_15min is missing"),
    (lambda t: change(t, "vehicles_next_15min", np.nan), "vehicles_next_15min is empty in 1 lines"),
    (lambda t: change(t, "vehicles_15min", "x"), "vehicles_15min has the wrong type"),
    (lambda t: change(t, "time", "25:00"), "time must look like 07:45"),
    (lambda t: t.assign(speed_15min=np.nan), "speed_15min is empty in more than 1% of the lines"),
    (lambda t: t.assign(road="r1"), "road appears twice at the same time"),
])
def test_a_wrong_table_is_refused(damage, message):
    assert any(found.startswith(message) for found in broken_rules(damage(table()), TABLE))


def test_some_unknown_inputs_are_accepted():
    assert broken_rules(change(table(), "speed_15min", np.nan), TABLE) == []


def test_a_number_written_as_text_is_not_repaired(tmp_path):
    (tmp_path / "observations.jsonl").write_text(day().assign(vehicles="5").to_json(orient="records", lines=True))
    assert any("vehicles has the wrong type" in found for found in broken_rules(read_observations(tmp_path), OBSERVATIONS))


def test_a_real_simulation_respects_the_rules(small_city):
    from simulator.engine import SimulationEngine
    engine = SimulationEngine(seed=3)
    engine.start()
    while engine.time < 600:
        engine.step()
    engine.stop()
    observations = read_observations(engine.run_dir)
    assert len(observations) > 20 and broken_rules(observations, OBSERVATIONS) == []
