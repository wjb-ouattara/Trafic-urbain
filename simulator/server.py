"""Live server.   python -m simulator.server   then http://localhost:8000

Environment variables: PORT (default 8000), SEED (default 42).
"""
import asyncio
import json
import math
import os
import time
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from .engine import STEP_LENGTH, SimulationEngine

FRAME_INTERVAL = 0.1    # at most one frame every 100 ms
WEB_DIR = Path(__file__).resolve().parent.parent / "web"


def finite_number(value):
    number = float(value)
    if not math.isfinite(number):
        raise ValueError(f"not a finite number: {value}")
    return number


def boolean(value):
    if not isinstance(value, bool):
        raise TypeError(f"true or false expected, got {value!r}")
    return value


class SimulationController:
    """A single loop drives SUMO: commands run between two steps, never in parallel."""

    def __init__(self):
        self.engine = SimulationEngine(seed=int(os.environ.get("SEED", 42)))
        self.city_map = self.engine.city_map()
        self.clients, self.commands = set(), asyncio.Queue()
        self.speed, self.paused = 1, False

    async def run(self):
        backlog, previous, force_frame = 0.0, time.perf_counter(), True    # backlog: simulated seconds still to run
        measured_sim_time, measured_at, actual_speed = 0.0, previous, 0.0
        while True:
            while not self.commands.empty():
                await self.execute(*self.commands.get_nowait())
                force_frame = True
            now = time.perf_counter()
            if not self.paused:
                backlog += (now - previous) * self.speed
            previous = now
            steps = 0
            while backlog >= STEP_LENGTH and time.perf_counter() - now < 0.25:
                self.engine.step()
                backlog -= STEP_LENGTH
                steps += 1
            backlog = min(backlog, STEP_LENGTH * 2)     # machine too slow: slow down instead of racing to catch up
            if self.engine.time < measured_sim_time:    # the simulation was restarted
                measured_sim_time, measured_at = 0.0, now
            if now - measured_at >= 1:
                actual_speed = (self.engine.time - measured_sim_time) / (now - measured_at)
                measured_sim_time, measured_at = self.engine.time, now
            if (steps or force_frame) and self.clients:
                frame = self.engine.frame()
                frame.update(speed=self.speed, actual_speed=round(actual_speed, 1), paused=self.paused)
                await self.broadcast(frame)
                force_frame = False
            await asyncio.sleep(max(0.005, FRAME_INTERVAL - (time.perf_counter() - now)))

    async def broadcast(self, message):
        text = json.dumps(message, separators=(",", ":"))
        for client in list(self.clients):
            try:
                await asyncio.wait_for(client.send_text(text), 1)
            except Exception:
                self.clients.discard(client)

    def log_command(self, action, **parameters):
        self.engine.log_event("command", action=action, **parameters)

    async def execute(self, client, command):
        """Run one command. Valid commands are logged with their simulated time just before they apply."""
        action = command.get("action")
        try:
            if action == "create_accident":
                parameters = {"lon": finite_number(command["lon"]), "lat": finite_number(command["lat"]),
                              "duration": min(3600, max(60, finite_number(command.get("duration", 600)))),
                              "all_lanes": boolean(command.get("all_lanes", False))}
                self.log_command(action, **parameters)
                accident = self.engine.create_accident(**parameters)
                text = (f"Accident demandé : {accident['name'] or 'rue sans nom'}" if accident
                        else "Aucune rue à moins de 60 m de ce point")
                await client.send_json({"type": "message", "text": text})
            elif action == "clear_accidents":
                self.log_command(action)
                self.engine.clear_accidents()
            elif action == "set_sensor_failure":
                parameters = {"road_id": str(command["road"]), "failed": boolean(command["failed"])}
                self.log_command(action, road=parameters["road_id"], failed=parameters["failed"])
                self.engine.set_sensor_failure(**parameters)
            elif action == "set_demand":
                factor = finite_number(command["factor"])
                self.log_command(action, factor=factor)
                self.engine.set_demand(factor)
            elif action == "set_speed":
                speed = min(20, max(1, int(command["value"])))
                self.log_command(action, value=speed)
                self.speed = speed
            elif action == "set_paused":
                paused = boolean(command["paused"])
                self.log_command(action, paused=paused)
                self.paused = paused
            elif action == "restart":
                self.log_command(action)
                self.engine.start()
            else:
                raise ValueError("unknown action")
        except (KeyError, TypeError, ValueError) as error:
            print("Command ignored:", command, repr(error))
        except WebSocketDisconnect:
            self.clients.discard(client)


@asynccontextmanager
async def lifespan(app):
    app.state.controller = SimulationController()
    task = asyncio.create_task(app.state.controller.run())
    task.add_done_callback(lambda t: None if t.cancelled() or not t.exception()
                           else print("SIMULATION STOPPED:", repr(t.exception())))
    yield
    task.cancel()
    app.state.controller.engine.stop()


app = FastAPI(title="Urban traffic simulator", lifespan=lifespan)


@app.get("/api/map")
async def get_map():
    return JSONResponse(app.state.controller.city_map)


@app.websocket("/ws")
async def websocket_endpoint(socket: WebSocket):
    await socket.accept()
    controller = app.state.controller
    controller.clients.add(socket)
    try:
        while True:
            command = await socket.receive_json()
            if isinstance(command, dict):
                await controller.commands.put((socket, command))
    except (WebSocketDisconnect, ValueError):
        pass
    finally:
        controller.clients.discard(socket)


app.mount("/", StaticFiles(directory=WEB_DIR, html=True), name="web")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=int(os.environ.get("PORT", 8000)), log_level="warning",
                ws_ping_interval=None)
