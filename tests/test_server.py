"""Changing the scenario from a client, without a network: the controller is called directly."""
import asyncio
import json
from types import SimpleNamespace

import pytest

from simulator import scenario as scenario_module
from simulator.scenario import ScenarioRunner, list_scenarios, load_scenario
from simulator.server import SimulationController, from_this_computer

SHORT = 'name: Short\ndescription: "For the tests"\nseed: 5\nstart_time: "07:00"\nduration_minutes: 5\ndemand:\n  - {at: "07:00", factor: 0.8}\n'


class Client:
    def __init__(self):
        self.messages = []

    async def send_json(self, message):
        self.messages.append(message["text"])


@pytest.fixture
def controller(small_city, tmp_path, monkeypatch):
    monkeypatch.setattr(scenario_module, "SCENARIOS_DIR", tmp_path)
    monkeypatch.delenv("SCENARIO", raising=False)
    (tmp_path / "short.yaml").write_text(SHORT)
    (tmp_path / "too_long.yaml").write_text(SHORT.replace("duration_minutes: 5", "duration_minutes: 600"))
    (tmp_path / "broken.yaml").write_text("name: Broken")
    controller = SimulationController()
    yield controller
    controller.runner.stop()


def send(controller, **command):
    client = Client()
    asyncio.run(controller.execute(client, "react", command))
    return client.messages


def content(run_dir):
    return [(run_dir / name).read_text() for name in ("observations.jsonl", "ground_truth.jsonl", "events.jsonl")]


def test_scenarios_are_listed_with_their_mistakes(controller):
    broken, short, _ = list_scenarios()
    assert short == {"id": "short", "name": "Short", "description": "For the tests", "seed": 5, "start_time": 25200, "duration": 300}
    assert broken["id"] == "broken" and "missing field" in broken["error"]


def test_change_of_scenario_gives_the_same_data_as_the_generator(controller, tmp_path):
    for _ in range(100):
        controller.runner.step()
    first_run = controller.engine.run_dir
    assert "graine 7" in send(controller, action="restart", scenario="short", seed=7)[0]
    last_events = [json.loads(line) for line in (first_run / "events.jsonl").read_text().splitlines()][-2:]
    assert last_events[0] == {"t": 50.0, "type": "command", "origin": "react", "action": "restart", "scenario": "short", "seed": 7}
    assert last_events[1]["type"] == "stopped"
    while not controller.runner.finished:
        controller.runner.step()
    controller.runner.stop()

    plan = load_scenario(tmp_path / "short.yaml")
    plan.seed = 7
    generator = ScenarioRunner(plan)
    while not generator.finished:
        generator.step()
    generator.stop()
    assert content(controller.engine.run_dir) == content(generator.engine.run_dir)


def test_a_screen_opened_during_a_pause_sees_the_city(small_city, monkeypatch):
    monkeypatch.delenv("SCENARIO", raising=False)
    monkeypatch.setenv("PAUSED", "1")
    monkeypatch.setenv("SPEED", "10")
    controller = SimulationController()

    class Screen:
        def __init__(self):
            self.frames = []

        async def send_text(self, text):
            self.frames.append(json.loads(text))

    async def open_two_screens():
        loop = asyncio.create_task(controller.run())
        screens = Screen(), Screen()
        for screen in screens:
            controller.clients.add(screen)
            controller.new_client = True                 # what websocket_endpoint does
            await asyncio.sleep(0.4)
        loop.cancel()
        return screens

    first, second = asyncio.run(open_two_screens())
    controller.runner.stop()
    assert first.frames and len(second.frames) == 1
    assert second.frames[0]["paused"] and second.frames[0]["speed"] == 10 and second.frames[0]["t"] == 0


def test_a_screen_that_no_longer_reads_is_disconnected(controller):
    class SleepingTab:
        closed = False

        async def send_text(self, text):
            await asyncio.sleep(60)

        async def close(self):
            self.closed = True

    async def send_one_frame():
        await controller.broadcast({"type": "frame"})
        await asyncio.sleep(0.01)

    tab = SleepingTab()
    controller.clients.add(tab)
    asyncio.run(send_one_frame())
    assert tab.closed and not controller.clients           # it will connect again when it wakes up


def test_the_control_centre_receives_no_vehicle(controller):
    class Screen:
        async def send_text(self, text):
            self.frame = json.loads(text)

    city, summary = Screen(), Screen()
    controller.clients |= {city, summary}
    controller.without_city.add(summary)
    asyncio.run(controller.broadcast(controller.engine.frame()))
    assert set(city.frame) - set(summary.frame) == {"vehicles", "flow", "traffic_lights", "sensors"}
    assert summary.frame["stats"] == city.frame["stats"]


@pytest.mark.parametrize("origin, accepted", [
    (None, True), ("http://localhost:8002", True), ("http://127.0.0.1:8002", True), ("https://example.org", False),
    ("http://localhost.example.org", False), ("null", False), ("", False), ("http://[bad", False)])
def test_only_pages_of_this_computer_can_send_commands(origin, accepted):
    assert from_this_computer(origin) == accepted


def test_status_for_the_demo_launcher(controller, small_city, monkeypatch):
    status = controller.status()
    assert {name: status[name] for name in ("scenario_id", "t", "clients", "unity", "kafka", "kafka_waiting")} == {
        "scenario_id": None, "t": 0.0, "clients": 0, "unity": 0, "kafka": "off", "kafka_waiting": 0}
    controller.engine.stream = SimpleNamespace(reachable=True, waiting=0)
    assert controller.status()["kafka"] == "ok"
    controller.engine.stream = SimpleNamespace(reachable=False, waiting=12)
    assert (controller.status()["kafka"], controller.status()["kafka_waiting"]) == ("unreachable", 12)
    controller.engine.stream = None


@pytest.mark.parametrize("scenario", ["broken", "too_long", "nowhere", "../scenarios/short", 3])
def test_a_refused_scenario_changes_nothing(controller, scenario):
    controller.runner.step()
    run_dir = controller.engine.run_dir
    assert send(controller, action="restart", scenario=scenario)[0].startswith("Scénario refusé")
    controller.runner.step()
    assert (controller.engine.run_dir, controller.engine.time, controller.runner.scenario.name) == (run_dir, 1.0, None)


@pytest.mark.parametrize("seed", [-1, 1.5, "7", True, None, 2 ** 31])
def test_a_bad_seed_is_ignored(controller, seed):
    controller.runner.step()
    send(controller, action="restart", seed=seed)
    assert controller.engine.time == 0.5 and controller.engine.seed == 42


def test_restart_keeps_the_current_choice(controller):
    send(controller, action="restart", scenario="short", seed=7)
    send(controller, action="restart")
    assert (controller.runner.scenario.name, controller.engine.seed) == ("Short", 7)
    send(controller, action="restart", seed=8)
    assert (controller.runner.scenario.name, controller.engine.seed) == ("Short", 8)
    send(controller, action="restart", scenario=None)
    assert (controller.runner.scenario.name, controller.engine.seed) == (None, 42)


def test_a_page_closed_after_its_command_does_not_stop_the_simulation(controller):
    class ClosedClient:
        async def send_json(self, message):
            raise RuntimeError("closed")
    asyncio.run(controller.execute(ClosedClient(), "react", {"action": "restart", "scenario": "short"}))
    assert controller.runner.scenario.name == "Short"
