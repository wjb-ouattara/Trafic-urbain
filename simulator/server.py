"""Live server.   python -m simulator.server

The 3D view and the control centre (control/server.py) connect to it.

Environment variables: PORT (default 8000), SCENARIO (path of a YAML file), SEED (default 42, without a scenario),
SPEED (1 to 20, default 1), PAUSED (1 = wait for the first click), KAFKA (address of a broker such as localhost:9092; without it, the observations only go to the files).
"""
import asyncio
import json
import os
import time
from contextlib import asynccontextmanager
from urllib.parse import urlsplit

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import JSONResponse, PlainTextResponse

from .commands import FIELDS, boolean, parse_command
from .engine import RUNS_DIR, STEP_LENGTH
from .junction import SAMPLE_FIELDS
from .reference import Reference
from .scenario import Scenario, ScenarioError, ScenarioRunner, find_scenario, list_scenarios, load_scenario
from .stream import ObservationStream

FRAME_INTERVAL = 0.1    # at most one frame every 100 ms
CLIENTS = {"web", "react", "unity"}     # origins accepted in /ws?client=...
THIS_COMPUTER = {"localhost", "127.0.0.1", "::1"}
CITY_FIELDS = ("vehicles", "flow", "traffic_lights", "sensors")      # most of a frame: useless without a map


def from_this_computer(origin):
    """A browser says which site opened the connection; Unity and Python programs send nothing."""
    try:
        return origin is None or urlsplit(origin).hostname in THIS_COMPUTER
    except ValueError:
        return False


class SimulationController:
    """A single loop drives SUMO: commands run between two steps, never in parallel."""

    def __init__(self):
        path = os.environ.get("SCENARIO")
        scenario = load_scenario(path) if path else Scenario(seed=int(os.environ.get("SEED", 42)))
        broker = os.environ.get("KAFKA")
        self.runner = ScenarioRunner(scenario, stream=ObservationStream(broker, RUNS_DIR) if broker else None)
        self.engine = self.runner.engine
        self.city_map = self.engine.city_map()
        self.clients, self.commands = set(), asyncio.Queue()
        self.origins = {}            # screen -> unity, react...
        self.without_city = set()    # screens that asked for view=summary
        self.speed = min(20, max(1, int(os.environ.get("SPEED", 1))))
        self.paused = os.environ.get("PAUSED") == "1"
        self.actual_speed = 0.0
        self.new_client = False      # a screen that has just connected needs a frame, even during a pause
        self.closing = set()        # asyncio only keeps weak references to its tasks
        self.reference = Reference()
        self.follow_reference()

    def follow_reference(self):
        try:
            self.reference.follow(self.runner.scenario, self.engine.fingerprint)
        except ScenarioError as error:      # compare_with names a missing file: the simulation goes on without it
            print("No reference:", error, flush=True)

    def junction_state(self):
        """Latest figures of the main junction, and those of the reference at the same time."""
        if not self.engine.junction:
            return None
        # a demand set by hand changes the trips: the difference would no longer be the effect of the accident
        state = "changed" if self.runner.demand_overridden and self.reference.path else self.reference.state
        latest = self.engine.junction.latest
        reference = self.reference.at(latest[0]) if latest and state == "ready" else None
        as_object = lambda sample: sample and dict(zip(SAMPLE_FIELDS, sample))
        return {"now": as_object(latest), "reference": as_object(reference), "reference_state": state}

    def junction_history(self):
        state = self.junction_state()
        return {"fields": SAMPLE_FIELDS, "now": self.engine.junction.samples if state else [],
                "reference": self.reference.samples if state and state["reference_state"] == "ready" else []}

    def status(self):
        """For the demo launcher and the control centre: which simulation runs, and whether Kafka receives it."""
        stream, scenario = self.engine.stream, self.runner.scenario
        waiting = stream.waiting if stream else 0           # first: it also updates "reachable"
        return {"scenario_id": scenario.id, "scenario": scenario.name, "t": self.engine.time,
                "clock": scenario.start_time + self.engine.time, "paused": self.paused, "finished": self.runner.finished,
                "speed": self.speed, "actual_speed": round(self.actual_speed, 1), "clients": len(self.clients),
                "unity": sum(self.origins.get(client) == "unity" for client in self.clients),
                "kafka": "off" if not stream else "ok" if stream.reachable else "unreachable",
                "kafka_waiting": waiting}

    async def run(self):
        backlog, previous, force_frame = 0.0, time.perf_counter(), True    # backlog: simulated seconds still to run
        measured_sim_time, measured_at = 0.0, previous
        while True:
            while not self.commands.empty():
                await self.execute(*self.commands.get_nowait())
                force_frame = True
            now = time.perf_counter()
            if not self.paused:
                backlog += (now - previous) * self.speed
            previous = now
            while backlog >= STEP_LENGTH and not self.runner.finished and time.perf_counter() - now < 0.25:
                self.runner.step()
                force_frame = True
                backlog -= STEP_LENGTH
            backlog = min(backlog, STEP_LENGTH * 2)     # machine too slow: slow down instead of racing to catch up
            if self.engine.time < measured_sim_time:    # the simulation was restarted
                measured_sim_time, measured_at = 0.0, now
            if now - measured_at >= 1:
                self.actual_speed = (self.engine.time - measured_sim_time) / (now - measured_at)
                measured_sim_time, measured_at = self.engine.time, now
            self.reference.update()
            if self.new_client:
                force_frame, self.new_client = True, False
            if force_frame and self.clients:
                frame = self.engine.frame()
                scenario = self.runner.scenario
                frame.update(speed=self.speed, actual_speed=round(self.actual_speed, 1), paused=self.paused,
                             scenario=scenario.name, scenario_id=scenario.id, seed=scenario.seed, clock=scenario.start_time + self.engine.time,
                             finished=self.runner.finished, junction=self.junction_state())
                await self.broadcast(frame)
                force_frame = False
            await asyncio.sleep(max(0.005, FRAME_INTERVAL - (time.perf_counter() - now)))

    async def broadcast(self, message):
        text = json.dumps(message, separators=(",", ":"))
        summary = json.dumps({k: v for k, v in message.items() if k not in CITY_FIELDS}, separators=(",", ":"))
        for client in list(self.clients):
            try:
                await asyncio.wait_for(client.send_text(summary if client in self.without_city else text), 1)
            except Exception:       # closed, or a browser tab put to sleep after a few minutes in the background
                self.clients.discard(client)
                closing = asyncio.create_task(self.close(client))
                self.closing.add(closing)
                closing.add_done_callback(self.closing.discard)

    @staticmethod
    async def close(client):
        """The screen then knows it is disconnected, and connects again when it wakes up: otherwise it stays frozen."""
        try:
            await client.close()
        except Exception:
            pass

    async def execute(self, client, origin, command):
        """Run one command. Valid commands are logged with their simulated time and origin just before they apply."""
        action = command.get("action")
        try:
            if action in FIELDS:
                result = self.runner.execute(parse_command(command), origin)
                if action == "create_accident":
                    text = (f"Accident demandé : {result['name'] or 'rue sans nom'}" if result
                            else "Aucune rue à moins de 60 m de ce point")
                    await self.reply(client, text)
            elif action == "set_speed":
                speed = min(20, max(1, int(command["value"])))
                self.engine.log_event("command", origin=origin, action=action, value=speed)
                self.speed = speed
            elif action == "set_paused":
                paused = boolean(command["paused"])
                self.engine.log_event("command", origin=origin, action=action, paused=paused)
                self.paused = paused
            elif action == "restart":
                await self.restart(client, origin, command)
            else:
                raise ValueError("unknown action")
        except (KeyError, TypeError, ValueError, OverflowError) as error:
            print("Command ignored:", command, repr(error), flush=True)

    async def reply(self, client, text):
        try:
            await client.send_json({"type": "message", "text": text})
        except Exception:       # the page was closed meanwhile: the simulation must go on
            self.clients.discard(client)

    async def restart(self, client, origin, command):
        """Without any field: the same scenario again. scenario: id of a file, or null for the free simulation."""
        choice = {k: command[k] for k in ("scenario", "seed") if k in command}
        if "seed" in choice and (type(choice["seed"]) is not int or not 0 <= choice["seed"] < 2 ** 31):
            raise ValueError("seed: positive integer expected")
        try:
            scenario = self.runner.scenario
            if "scenario" in choice:
                scenario = Scenario() if choice["scenario"] is None else find_scenario(choice["scenario"])
            scenario = scenario.with_seed(choice.get("seed", scenario.seed))
            self.runner.check_against_city(scenario)
            self.engine.log_event("command", origin=origin, action="restart", **choice)
            self.runner.change_scenario(scenario)
            self.follow_reference()
        except ScenarioError as error:
            await self.reply(client, f"Scénario refusé, la simulation continue. {error}")
            return
        await self.reply(client, f"{scenario.name or 'Simulation libre'} : départ avec la graine {scenario.seed}")


@asynccontextmanager
async def lifespan(app):
    app.state.controller = SimulationController()
    task = asyncio.create_task(app.state.controller.run())
    task.add_done_callback(lambda t: None if t.cancelled() or not t.exception()
                           else print("SIMULATION STOPPED:", repr(t.exception())))
    yield
    task.cancel()
    app.state.controller.runner.stop()
    app.state.controller.reference.stop()
    if app.state.controller.engine.stream:
        app.state.controller.engine.stream.close()


app = FastAPI(title="Urban traffic simulator", lifespan=lifespan)


@app.get("/api/map")
async def get_map():
    return JSONResponse(app.state.controller.city_map)


@app.get("/api/status")
async def get_status():
    return app.state.controller.status()


@app.get("/api/scenarios")
def get_scenarios():
    return list_scenarios()


@app.get("/api/junction")
async def get_junction():
    return app.state.controller.junction_history()


@app.websocket("/ws")
async def websocket_endpoint(socket: WebSocket):
    if not from_this_computer(socket.headers.get("origin")):      # any site open in the browser could command the city
        await socket.close(1008)
        return
    await socket.accept()
    controller = app.state.controller
    client = socket.query_params.get("client")
    origin = client if client in CLIENTS else "unknown"
    controller.origins[socket] = origin
    if socket.query_params.get("view") == "summary":
        controller.without_city.add(socket)
    controller.clients.add(socket)
    controller.new_client = True
    try:
        while True:
            command = await socket.receive_json()
            if isinstance(command, dict):
                await controller.commands.put((socket, origin, command))
    except (WebSocketDisconnect, ValueError):
        pass
    finally:
        controller.clients.discard(socket)
        controller.without_city.discard(socket)
        controller.origins.pop(socket, None)


@app.get("/")
def no_page_here():
    return PlainTextResponse("Le simulateur tourne. La page est celle du centre de contrôle : http://localhost:8002\n"
                             "Pour la lancer : python -m control.server")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=int(os.environ.get("PORT", 8000)), log_level="warning",
                ws_ping_interval=None, timeout_graceful_shutdown=5)       # never wait for a screen that is stuck
