"""Scenarios with their own trips, and the optional copy of the observations for Kafka."""
import json

import pytest

from simulator.scenario import ScenarioError, ScenarioRunner, parse_scenario
from simulator.stream import PENDING, ObservationStream

DEMO = {"name": "Demo", "seed": 5, "duration_minutes": 3, "daily_trips": True}


class FakeStream:
    def __init__(self):
        self.runs, self.observations = [], []

    def start_run(self, folder, seed, info):
        self.runs.append((folder.name, seed, info["scenario"]))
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


class FakeProducer:
    """Kafka in a list. When it is away, the messages wait, then flush gives up."""
    broker, away, room = [], False, 1000

    def __init__(self, settings):
        assert settings["message.timeout.ms"] == 0          # 0 = never gives up during a failure
        self.waiting = []

    def produce(self, topic, value, on_delivery):
        if len(self.waiting) >= self.room:
            raise BufferError
        self.waiting.append((json.loads(value), on_delivery))

    def poll(self, timeout):
        while self.waiting and not self.away:
            message, on_delivery = self.waiting.pop(0)
            self.broker.append(message)
            on_delivery(None, None)

    flush = poll

    def purge(self):
        for _, on_delivery in self.waiting:
            on_delivery("purged", None)
        self.waiting = []


@pytest.fixture
def kafka(monkeypatch):
    confluent_kafka = pytest.importorskip("confluent_kafka")
    monkeypatch.setattr(confluent_kafka, "Producer", FakeProducer)
    for name, value in (("broker", []), ("away", False), ("room", 1000)):
        monkeypatch.setattr(FakeProducer, name, value)
    return FakeProducer


def write_run(stream, folder, minutes):
    """What the engine does: each measurement goes to the file, then to the stream."""
    folder.mkdir()
    (folder / "events.jsonl").write_text(json.dumps({"type": "started", "seed": 7, "scenario": "Demo", "start_time": 25200}) + "\n")
    stream.start_run(folder, 7, {"scenario": "Demo", "start_time": 25200})
    with open(folder / "observations.jsonl", "w") as file:
        for minute in minutes:
            file.write(json.dumps({"measured_at": minute}) + "\n")
            stream.send_observation({"measured_at": minute})


def received(kafka):
    assert kafka.broker[0] == {"type": "run", "run": "one", "seed": 7, "scenario": "Demo", "start_time": 25200}
    return [message["measured_at"] for message in kafka.broker[1:]]


def test_measurements_wait_for_kafka_then_leave_in_order(kafka, tmp_path):
    stream = ObservationStream("broker", tmp_path)
    kafka.away = True
    write_run(stream, tmp_path / "one", range(5))
    assert kafka.broker == []
    kafka.away = False
    stream.send_observation({"measured_at": 5})
    stream.close()
    assert received(kafka) == [0, 1, 2, 3, 4, 5]
    assert not (tmp_path / "one" / PENDING).exists()


@pytest.mark.parametrize("crash", [False, True])
def test_the_next_start_sends_what_kafka_missed(kafka, tmp_path, crash):
    kafka.away = True
    stream = ObservationStream("broker", tmp_path)
    write_run(stream, tmp_path / "one", range(5))
    if crash:                                       # nothing is closed, and the last line is cut
        with open(tmp_path / "one" / "observations.jsonl", "a") as file:
            file.write('{"measured_at": 5')
    else:
        stream.close()
    assert (tmp_path / "one" / PENDING).exists()
    ObservationStream("broker", tmp_path).close()   # still away: kept for later
    assert (tmp_path / "one" / PENDING).exists() and kafka.broker == []
    kafka.away = False
    ObservationStream("broker", tmp_path).close()
    assert received(kafka) == [0, 1, 2, 3, 4]
    ObservationStream("broker", tmp_path).close()   # confirmed: not sent a second time
    assert len(kafka.broker) == 6


def test_a_run_with_a_hole_is_sent_again(kafka, tmp_path):
    kafka.away, kafka.room = True, 3                # the memory is full after the start and two measurements
    stream = ObservationStream("broker", tmp_path)
    write_run(stream, tmp_path / "one", range(5))
    kafka.away = False
    stream.close()
    assert received(kafka) == [0, 1]
    kafka.broker.clear()
    kafka.room = 1000
    ObservationStream("broker", tmp_path).close()
    assert received(kafka) == [0, 1, 2, 3, 4]


class FakeDatabase:
    """The two questions asked by prediction.live: is this run known, and what is already stored?"""
    description = [[name] for name in ("sensor", "measured_at", "arrived_at", "vehicles", "speed_kmh", "occupancy_pct")]

    def __init__(self):
        self.runs, self.stored = {}, []

    def cursor(self):
        return self

    def __enter__(self):
        return self

    def __exit__(self, *error):
        pass

    def commit(self):
        pass

    def execute(self, query, values):
        if query.startswith("INSERT"):
            self.runs[values[0]] = (values[3], values[1])
        self.asked = values[0]

    def executemany(self, query, rows):
        self.stored += rows

    def fetchone(self):
        return self.runs.get(self.asked)

    def fetchall(self):
        return []


def test_a_run_without_its_beginning_is_followed_once_it_is_sent_again():
    live = pytest.importorskip("prediction.live")
    predictions = live.LivePredictions(FakeDatabase(), type("Forecaster", (), {"sensors": ["a"]}))
    measured = {"type": "observation", "run": "one", "sensor": "a", "measured_at": 60, "arrived_at": 61.0,
                "vehicles": 2, "speed_kmh": None, "occupancy_pct": 0.0}
    assert predictions.handle([measured]) == (0, 0)
    started = {"type": "run", "run": "one", "seed": 7, "scenario": "Demo", "start_time": 25200}
    assert predictions.handle([started, measured]) == (1, 0)
