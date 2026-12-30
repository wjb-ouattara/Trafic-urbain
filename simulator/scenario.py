"""Scenarios and replays.

Both boil down to the same thing: a seed, a duration and a schedule of dated commands.
ScenarioRunner plays them, for the live server as well as for the generator.
"""
import json
import re
import shutil
import tempfile
from dataclasses import dataclass, field, replace
from pathlib import Path

import yaml

from . import build_city
from .commands import apply_command, finite_number, parse_command
from .engine import SimulationEngine

SCENARIOS_DIR = Path(__file__).resolve().parent.parent / "scenarios"
DEMAND_UPDATE_PERIOD = 60    # the demand curve is applied once per simulated minute
SCENARIO_FIELDS = {"name", "description", "seed", "start_time", "duration_minutes", "demand", "events",
                   "daily_trips", "compare_with"}


class ScenarioError(ValueError):
    pass


@dataclass
class Scenario:
    name: str | None = None
    seed: int = 42
    start_time: int = 0                 # clock time at t = 0, in seconds after midnight
    duration: float | None = None       # simulated seconds, None = no end
    schedule: list = field(default_factory=list)     # (time, origin, command), in execution order
    description: str = ""
    id: str | None = None               # file name without .yaml, for the files of the scenarios folder
    trips: dict | None = None           # {"seed", "hours"}: trips drawn for this run, None = those of the city
    compare_with: str | None = None     # id of the scenario used as reference on the screens, see reference.py
    fingerprint: dict | None = None     # replay only: the city and SUMO version of the original run

    def with_seed(self, seed):
        """The same scenario with another seed, which also draws other trips if they are not those of the city."""
        return replace(self, seed=seed, trips=self.trips and {**self.trips, "seed": seed})


# ---------- YAML scenarios ----------
def parse_clock(value):
    """"07:30" -> seconds after midnight. Hours may exceed 24 for a scenario running past midnight."""
    if not isinstance(value, str) or not re.fullmatch(r"\d{1,2}:[0-5]\d", value):
        raise ScenarioError(f'time expected as "HH:MM" with quotes, got {value!r}')
    hours, minutes = value.split(":")
    return int(hours) * 3600 + int(minutes) * 60


def demand_schedule(points, duration):
    """Turn a list of (time, factor) into one set_demand per minute, with straight lines between points."""
    commands, previous = [], None
    for t in range(0, int(duration), DEMAND_UPDATE_PERIOD):
        before = [p for p in points if p[0] <= t]
        after = [p for p in points if p[0] > t]
        if not before:
            factor = after[0][1]
        elif not after:
            factor = before[-1][1]
        else:
            (t0, f0), (t1, f1) = before[-1], after[0]
            factor = f0 + (f1 - f0) * (t - t0) / (t1 - t0)
        factor = round(factor, 3)
        if factor != previous:
            commands.append((t, "scenario", parse_command({"action": "set_demand", "factor": factor})))
            previous = factor
    return commands


def parse_scenario(data):
    if not isinstance(data, dict):
        raise ScenarioError("the file must contain fields such as name, seed and duration_minutes")
    unknown = set(data) - SCENARIO_FIELDS
    if unknown:
        raise ScenarioError(f"unknown field {sorted(unknown)[0]!r}, expected: {', '.join(sorted(SCENARIO_FIELDS))}")
    for name in ("name", "seed", "duration_minutes"):
        if name not in data:
            raise ScenarioError(f"missing field {name!r}")
    if type(data["seed"]) is not int or data["seed"] < 0:
        raise ScenarioError(f"seed: positive integer expected, got {data['seed']!r}")
    try:
        duration = finite_number(data["duration_minutes"]) * 60
    except (TypeError, ValueError) as error:
        raise ScenarioError(f"duration_minutes: {error}") from None
    if duration <= 0:
        raise ScenarioError("duration_minutes: must be greater than 0")
    start = parse_clock(data.get("start_time", "00:00"))
    if type(data.get("daily_trips", False)) is not bool:
        raise ScenarioError(f"daily_trips: true or false expected, got {data['daily_trips']!r}")
    compare_with = data.get("compare_with")
    if compare_with is not None and not (isinstance(compare_with, str) and compare_with):
        raise ScenarioError(f"compare_with: name of a scenario file expected, got {compare_with!r}")
    trips = {"seed": data["seed"], "hours": duration / 3600} if data.get("daily_trips") else None

    def entries(section, required):
        items = data.get(section) or []
        if not isinstance(items, list):
            raise ScenarioError(f"{section}: list expected")
        for i, item in enumerate(items, 1):
            try:
                if not isinstance(item, dict) or not required <= set(item):
                    raise ScenarioError(f"fields expected: {', '.join(sorted(required))}")
                t = parse_clock(item["at"]) - start
                if not 0 <= t <= duration:
                    raise ScenarioError(f"{item['at']} is outside the scenario")
                yield t, {k: v for k, v in item.items() if k != "at"}
            except ValueError as error:
                raise ScenarioError(f"{section}, item {i}: {error}") from None

    points = []
    for i, (t, item) in enumerate(entries("demand", {"at", "factor"}), 1):
        try:
            if set(item) != {"factor"} or not 0 <= finite_number(item["factor"]) <= 3:
                raise ValueError("only 'at' and 'factor' (0 to 3) are allowed")
        except (TypeError, ValueError) as error:
            raise ScenarioError(f"demand, item {i}: {error}") from None
        if points and t <= points[-1][0]:
            raise ScenarioError(f"demand, item {i}: times must increase")
        points.append((t, float(item["factor"])))
    schedule = demand_schedule(points, duration) if points else []
    for i, (t, item) in enumerate(entries("events", {"at", "action"}), 1):
        try:
            schedule.append((t, "scenario", parse_command(item)))
        except ValueError as error:
            raise ScenarioError(f"events, item {i}: {error}") from None
    schedule.sort(key=lambda entry: entry[0])     # stable: same-time commands keep the file order
    return Scenario(str(data["name"]), data["seed"], start, duration, schedule,
                    str(data.get("description") or ""), trips=trips, compare_with=compare_with)


def load_scenario(path):
    path = Path(path)
    try:
        scenario = parse_scenario(yaml.safe_load(path.read_text(encoding="utf-8")))
        scenario.id = path.stem if path.resolve().parent == SCENARIOS_DIR.resolve() else None
        return scenario
    except (OSError, yaml.YAMLError, ScenarioError) as error:
        raise ScenarioError(f"Invalid scenario {path}: {error}") from None


def list_scenarios():
    """What the interfaces can offer. A file with a mistake is listed with its error, so that it does not just vanish."""
    scenarios = []
    for path in sorted(SCENARIOS_DIR.glob("*.yaml")):
        try:
            s = load_scenario(path)
            scenarios.append({"id": s.id, "name": s.name, "description": s.description, "seed": s.seed,
                              "start_time": s.start_time, "duration": s.duration})
        except ScenarioError as error:
            scenarios.append({"id": path.stem, "name": path.name, "error": str(error)})
    return scenarios


def find_scenario(scenario_id):
    """Scenario of the scenarios folder. Comparing with the list keeps clients away from any other file."""
    for path in SCENARIOS_DIR.glob("*.yaml"):
        if path.stem == scenario_id:
            return load_scenario(path)
    raise ScenarioError(f"unknown scenario {scenario_id!r}")


# ---------- replay ----------
def load_replay(run_dir):
    """Rebuild the schedule of a past run from its event log."""
    run_dir = Path(run_dir)
    try:
        events = [json.loads(line) for line in (run_dir / "events.jsonl").read_text(encoding="utf-8").splitlines()]
    except (OSError, ValueError) as error:
        raise ScenarioError(f"Cannot replay {run_dir}: {error}") from None
    if not events or "fingerprint" not in events[0]:
        raise ScenarioError(f"Cannot replay {run_dir}: it was recorded before replay existed")
    started = events[0]
    if events[-1]["type"] == "stopped":
        duration = events[-1]["t"]
    else:        # the program was killed: replay up to the last complete minute on disk
        lines = (run_dir / "ground_truth.jsonl").read_text(encoding="utf-8").rsplit("\n", 1)[0].splitlines()
        if not lines:
            raise ScenarioError(f"Cannot replay {run_dir}: nothing was recorded")
        duration = json.loads(lines[-1])["period_end"]
    schedule = []
    for event in events:
        if event["type"] == "command" and event["action"] not in ("set_speed", "set_paused", "restart"):
            command = {k: v for k, v in event.items() if k not in ("t", "type", "origin")}
            schedule.append((event["t"], event["origin"], parse_command(command)))
    return Scenario(started["scenario"], started["seed"], started["start_time"], duration, schedule,
                    trips=started.get("trips"), fingerprint=started["fingerprint"])


# ---------- execution ----------
class ScenarioRunner:
    """Plays a scenario on the engine. Commands from users can be added while it runs."""

    def __init__(self, scenario, record=True, stream=None):
        self.scenario = scenario
        self.trips_dir, routes_file = self._draw_trips(scenario)
        self.engine = SimulationEngine(seed=scenario.seed, record=record, routes_file=routes_file,
                                       run_info=self._run_info(scenario), stream=stream)
        self.next_command, self.demand_overridden = 0, False
        try:
            self.check_against_city(scenario)
        except ScenarioError:
            self.stop()
            raise

    @staticmethod
    def _draw_trips(scenario):
        """(temporary folder, route file) of the trips drawn for this run, or (None, None) for those of the city."""
        if not scenario.trips:
            return None, None
        folder = Path(tempfile.mkdtemp(prefix="trips-"))
        try:
            return folder, build_city.generate_day_routes(folder=folder, **scenario.trips)
        except RuntimeError as error:
            shutil.rmtree(folder, ignore_errors=True)
            raise ScenarioError(str(error)) from None

    @staticmethod
    def _run_info(scenario):
        return {"scenario": scenario.name, "start_time": scenario.start_time, "trips": scenario.trips}

    def check_against_city(self, scenario):
        engine = self.engine
        if scenario.fingerprint and scenario.fingerprint != engine.fingerprint:
            raise ScenarioError("Cannot replay: the city was rebuilt or the SUMO version changed since this run. "
                                f"Then: {scenario.fingerprint}, now: {engine.fingerprint}")
        available = scenario.trips["hours"] * 3600 if scenario.trips else engine.demand_duration
        if scenario.duration and scenario.duration > available:
            raise ScenarioError(f"The scenario lasts {scenario.duration / 3600:g} h but the city only has trips for "
                                f"{available / 3600:g} h: run build_city with a higher --hours")
        if scenario.fingerprint:
            return
        for _, _, command in scenario.schedule:
            if command["action"] == "create_accident" and not engine.find_lane(command["lon"], command["lat"]):
                raise ScenarioError(f"No road within 60 m of the accident at lon {command['lon']}, lat {command['lat']}")
            if command["action"] == "set_sensor_failure" and command["road"] not in engine.stations:
                raise ScenarioError(f"No sensor on road {command['road']!r} in this city")

    @property
    def finished(self):
        return self.scenario.duration is not None and self.engine.time >= self.scenario.duration

    def execute(self, command, origin):
        """Apply a user command now. A demand set by hand replaces the scenario curve until the restart."""
        if command["action"] == "set_demand":
            self.demand_overridden = True
        return apply_command(self.engine, command, origin)

    def step(self):
        schedule = self.scenario.schedule
        while self.next_command < len(schedule) and schedule[self.next_command][0] <= self.engine.time:
            _, origin, command = schedule[self.next_command]
            self.next_command += 1
            if not (self.demand_overridden and command["action"] == "set_demand"):
                apply_command(self.engine, command, origin)
        self.engine.step()

    def restart(self):
        self.engine.start()
        self.next_command, self.demand_overridden = 0, False

    def change_scenario(self, scenario):
        """Start another scenario. If it does not fit the city, ScenarioError is raised and nothing changes."""
        self.check_against_city(scenario)
        old_trips_dir = self.trips_dir
        self.trips_dir, routes_file = self._draw_trips(scenario)
        self.scenario = scenario
        self.engine.routes_file = routes_file
        self.engine.seed, self.engine.run_info = scenario.seed, self._run_info(scenario)
        self.restart()
        if old_trips_dir:
            shutil.rmtree(old_trips_dir, ignore_errors=True)

    def stop(self):
        self.engine.stop()
        if self.trips_dir:
            shutil.rmtree(self.trips_dir, ignore_errors=True)
