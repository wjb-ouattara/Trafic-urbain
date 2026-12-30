"""Simulation engine. It advances SUMO and strictly separates two outputs:

  ground_truth.jsonl  what REALLY happens (evaluation only)
  observations.jsonl  what the sensors SEE (noise, losses, delays): the only input of the future model
"""
import hashlib
import heapq
import html
import json
import math
import random
import re
from collections import defaultdict
from datetime import datetime
from importlib.metadata import version
from pathlib import Path

import numpy as np
import sumolib

try:                      # libsumo: SUMO in the same process, much faster
    import libsumo as traci
except ImportError:       # fallback: SUMO in a separate process
    import traci
from traci import constants as tc

from .junction import JunctionMonitor

ROOT = Path(__file__).resolve().parent.parent
CITY_DIR = ROOT / "data" / "city"
RUNS_DIR = ROOT / "data" / "runs"
STEP_LENGTH = 0.5           # simulated seconds per step
AGGREGATION_PERIOD = 60     # seconds
SENSOR_PREFIX = "sensor|"   # actuated traffic lights create their own detectors: ours carry this prefix


def city_fingerprint():
    """Identify the city and the SUMO version: the same data can only come out if both are unchanged."""
    digest = hashlib.sha256()
    for name in ("city.net.xml", "routes.rou.xml", "sensors.add.xml", "accident.add.xml", "habit.src.xml",
                 "habit.dst.xml"):
        if name.startswith("habit") and not (CITY_DIR / name).exists():      # city built before habits existed
            continue
        content = (CITY_DIR / name).read_bytes()
        digest.update(re.sub(rb"<!--.*?-->", b"", content, flags=re.DOTALL))    # comments hold dates and paths
    return {"city": digest.hexdigest()[:16], "sumo": version("eclipse-sumo")}


class SimulationEngine:
    def __init__(self, seed=42, record=True, loss_rate=0.02, noise_kmh=2.0, routes_file=None, run_info=None,
                 stream=None):
        network_file = CITY_DIR / "city.net.xml"
        if not network_file.exists():
            raise SystemExit("No city found. Run this first: python -m simulator.build_city")
        self.seed, self.record = seed, record
        self.loss_rate, self.noise_kmh = loss_rate, noise_kmh
        self.routes_file = routes_file               # None = the trips of the city
        self.stream = stream                         # optional copy of the observations, see stream.py
        self.run_info = run_info or {}               # extra details written in the "started" event
        info_file = CITY_DIR / "city.json"
        city_info = json.loads(info_file.read_text()) if info_file.exists() else {}
        self.demand_duration = city_info.get("hours", 4) * 3600     # simulated seconds covered by the trips
        self.fingerprint = city_fingerprint() if record else None
        self.net = sumolib.net.readNet(str(network_file))
        self.projection = self.net.getGeoProj()
        self.net_offset = self.net.getLocationOffset()
        self.roads = [e for e in self.net.getEdges() if e.allows("passenger")]
        self.road_index = {e.getID(): i for i, e in enumerate(self.roads)}
        self.speed_limits = np.array([e.getSpeed() for e in self.roads])
        self.junction = JunctionMonitor.create(self.net)     # None when the city does not have it
        self.running = False
        self.start()

    # ---------- life cycle ----------
    def start(self):
        """Start the simulation, or restart it from zero with the same seed."""
        self.stop()
        traci.start([
            sumolib.checkBinary("sumo"), "-n", str(CITY_DIR / "city.net.xml"),
            "-r", str(self.routes_file or CITY_DIR / "routes.rou.xml"),
            "-a", f"{CITY_DIR / 'accident.add.xml'},{CITY_DIR / 'sensors.add.xml'}",
            "--step-length", str(STEP_LENGTH), "--seed", str(self.seed),
            # half of the drivers have a GPS and avoid traffic jams
            "--device.rerouting.probability", "0.5", "--device.rerouting.period", "60",
            # SUMO moves a vehicle stuck for 10 min: these cases are COUNTED
            "--time-to-teleport", "600", "--ignore-junction-blocker", "20",
            # read trips one minute ahead, so that a demand change is felt quickly
            "--route-steps", "60",
            "--no-step-log", "--no-warnings", "--duration-log.disable",
        ])
        self.running = True
        self.time, self.teleport_count, self.observation_count, self.demand_factor = 0.0, 0, 0, 1.0
        self.sensor_rng = random.Random(self.seed)   # sensor randomness, separate from SUMO's
        self.accidents, self.accident_count = {}, 0  # accidents are indexed by vehicle id
        self.failed_sensors = set()
        self.pending_observations, self.observation_order = [], 0    # measured but not "arrived" yet
        self.latest_observations = {}
        self.stations = defaultdict(list)            # road id -> one induction loop per lane
        for loop in traci.inductionloop.getIDList():
            if loop.startswith(SENSOR_PREFIX):
                self.stations[loop.split("|", 1)[1].rsplit("_", 1)[0]].append(loop)
        self.station_positions = {}
        for road_id, loops in self.stations.items():
            x, y = sumolib.geomhelper.positionAtShapeOffset(
                self.net.getLane(loops[0].split("|", 1)[1]).getShape(), traci.inductionloop.getPosition(loops[0]))
            self.station_positions[road_id] = [round(v, 6) for v in self.net.convertXY2LonLat(x, y)]
        self.signal_heads = {}                       # traffic light id -> [(link index, lon, lat)]
        for light_id in traci.trafficlight.getIDList():
            for i, links in enumerate(traci.trafficlight.getControlledLinks(light_id)):
                if links:
                    incoming_lane = links[0][0]
                    x, y = self.net.getLane(incoming_lane).getShape()[-1]
                    lon, lat = self.net.convertXY2LonLat(x, y)
                    self.signal_heads.setdefault(light_id, []).append((i, round(lon, 6), round(lat, 6)))
        n = len(self.roads)
        # per road: sum of vehicle speeds and vehicle count, over the current period and right now
        self.period_speed_sum, self.period_count = np.zeros(n), np.zeros(n)
        self.current_speed_sum, self.current_count = np.zeros(n), np.zeros(n)
        self.vehicles = {}
        if self.junction:
            self.junction.reset()
        self.run_dir = None
        if self.record:
            self.run_dir = RUNS_DIR / f"{datetime.now():%Y%m%d-%H%M%S-%f}-seed{self.seed}"
            self.run_dir.mkdir(parents=True)
            self.observations_file = open(self.run_dir / "observations.jsonl", "w", encoding="utf-8")
            self.ground_truth_file = open(self.run_dir / "ground_truth.jsonl", "w", encoding="utf-8")
            self.events_file = open(self.run_dir / "events.jsonl", "w", encoding="utf-8")
            self.log_event("started", seed=self.seed, **self.run_info, fingerprint=self.fingerprint)
            if self.stream:
                self.stream.start_run(self.run_dir, self.seed, self.run_info)

    def stop(self):
        if self.running:
            traci.close()
            self.running = False
            if self.run_dir:
                self.log_event("stopped")
                for f in (self.observations_file, self.ground_truth_file, self.events_file):
                    f.close()

    def log_event(self, event_type, **details):
        if self.run_dir:
            self.events_file.write(json.dumps({"t": self.time, "type": event_type, **details}) + "\n")
            self.events_file.flush()

    # ---------- simulation step ----------
    def step(self):
        traci.simulationStep()
        self.time = traci.simulation.getTime()
        self.teleport_count += traci.simulation.getStartingTeleportNumber()
        for vehicle_id in traci.simulation.getDepartedIDList():
            traci.vehicle.subscribe(vehicle_id, [tc.VAR_POSITION, tc.VAR_ANGLE, tc.VAR_SPEED,
                                                 tc.VAR_ROAD_ID, tc.VAR_LANEPOSITION, tc.VAR_TYPE])
        self.vehicles = traci.vehicle.getAllSubscriptionResults()
        self._update_accidents()
        if self.time % 1 == 0:
            self._measure_ground_truth()
            if self.junction:
                self.junction.measure(self.time, self.vehicles, self.accidents)
        if self.time % AGGREGATION_PERIOD == 0:
            self._read_sensors()
            self._write_ground_truth()
        self._deliver_observations()

    def _measure_ground_truth(self):
        speed_sum, count = np.zeros(len(self.roads)), np.zeros(len(self.roads))
        for vehicle_id, data in self.vehicles.items():
            i = self.road_index.get(data[tc.VAR_ROAD_ID])
            if i is not None and vehicle_id not in self.accidents:
                speed_sum[i] += max(0.0, data[tc.VAR_SPEED])
                count[i] += 1
        self.current_speed_sum, self.current_count = speed_sum, count
        self.period_speed_sum += speed_sum
        self.period_count += count

    def _write_ground_truth(self):
        if self.run_dir:
            for i in np.nonzero(self.period_count)[0]:
                self.ground_truth_file.write(json.dumps({
                    "period_end": self.time, "road": self.roads[i].getID(),
                    "speed_kmh": round(self.period_speed_sum[i] / self.period_count[i] * 3.6, 2),
                    "mean_vehicles": round(self.period_count[i] / AGGREGATION_PERIOD, 2)}) + "\n")
        self.period_speed_sum[:] = 0
        self.period_count[:] = 0

    def _read_sensors(self):
        rng = self.sensor_rng
        for road_id, loops in self.stations.items():
            # always draw the numbers: a failed sensor must not shift the randomness of the others
            lost, noise = rng.random() < self.loss_rate, rng.gauss(0, self.noise_kmh)
            delay = min(300.0, rng.expovariate(1 / 4)) + (rng.uniform(30, 180) if rng.random() < 0.03 else 0)
            counting_seed = rng.random()
            if road_id in self.failed_sensors or lost:
                continue
            counts = [traci.inductionloop.getLastIntervalVehicleNumber(loop) for loop in loops]
            speeds = [traci.inductionloop.getLastIntervalMeanSpeed(loop) for loop in loops]
            occupancies = [traci.inductionloop.getLastIntervalOccupancy(loop) for loop in loops]
            total = sum(counts)
            speed = None          # no vehicle passed: the speed is unknown, not zero
            if total:
                speed = sum(n * v for n, v in zip(counts, speeds) if v >= 0) / total * 3.6
                speed = round(max(0.0, speed + noise), 1)
            counting_rng = random.Random(counting_seed)
            detected = sum(counting_rng.random() < 0.97 for _ in range(total))   # 3% of vehicles are missed
            observation = {"sensor": road_id, "measured_at": self.time,
                           "arrived_at": round(self.time + delay, 1),
                           "vehicles": detected, "speed_kmh": speed,
                           # SUMO sometimes returns a value slightly below 0
                           "occupancy_pct": round(max(0.0, sum(occupancies) / len(occupancies)), 1)}
            self.observation_order += 1
            heapq.heappush(self.pending_observations,
                           (observation["arrived_at"], self.observation_order, observation))

    def _deliver_observations(self):
        """Measurements come out in ARRIVAL order: to the file, and to the message broker if there is one."""
        while self.pending_observations and self.pending_observations[0][0] <= self.time:
            observation = heapq.heappop(self.pending_observations)[2]
            self.observation_count += 1
            previous = self.latest_observations.get(observation["sensor"])
            if not previous or previous["measured_at"] < observation["measured_at"]:
                self.latest_observations[observation["sensor"]] = observation
            if self.run_dir:
                self.observations_file.write(json.dumps(observation) + "\n")
                if self.stream:
                    self.observations_file.flush()      # what Kafka misses is read again there, even after a crash
                    self.stream.send_observation(observation)

    # ---------- actions ----------
    def find_lane(self, lon, lat):
        """Nearest usable lane within 60 m, or None."""
        x, y = self.net.convertLonLat2XY(lon, lat)
        nearby = [(distance, lane) for lane, distance in self.net.getNeighboringLanes(x, y, 60)
                  if lane.allows("passenger") and lane.getLength() > 15]
        return min(nearby, key=lambda c: c[0])[1] if nearby else None

    def create_accident(self, lon, lat, duration=600, all_lanes=False):
        """Immobilise a vehicle at the given point. SUMO works out the consequences."""
        nearest_lane = self.find_lane(lon, lat)
        if not nearest_lane:
            return None
        x, y = self.net.convertLonLat2XY(lon, lat)
        road = nearest_lane.getEdge()
        offset = sumolib.geomhelper.polygonOffsetWithMinimumDistanceToPoint((x, y), nearest_lane.getShape())
        lanes = [lane for lane in road.getLanes() if lane.allows("passenger")] if all_lanes else [nearest_lane]
        self.accident_count += 1
        accident_id = f"accident{self.accident_count}"
        traci.route.add(f"r_{accident_id}", [road.getID()])
        for lane in lanes:
            position = min(max(offset, 6.0), lane.getLength() - 3)
            vehicle_id = self._immobilise_nearby_vehicle(lane, position)   # usual case: a present vehicle breaks down
            captured = vehicle_id is not None
            if not captured:                               # empty road: insert a crashed vehicle
                vehicle_id = f"{accident_id}_{lane.getIndex()}"
                traci.vehicle.add(vehicle_id, f"r_{accident_id}", typeID="accident", departLane=str(lane.getIndex()),
                                  departPos=f"{position:.2f}", departSpeed="0")
                traci.vehicle.setStop(vehicle_id, road.getID(), pos=position + 1, laneIndex=lane.getIndex(),
                                      duration=1e6)
            px, py = sumolib.geomhelper.positionAtShapeOffset(lane.getShape(), position)
            accident_lon, accident_lat = self.net.convertXY2LonLat(px, py)
            self.accidents[vehicle_id] = {
                "accident": accident_id, "road": road.getID(), "name": html.unescape(road.getName()),
                "lon": accident_lon, "lat": accident_lat, "duration": duration, "started_at": None,
                "captured": captured, "lane": lane, "position": position, "requested_at": self.time}
        self.log_event("accident_requested", accident=accident_id, road=road.getID(), position_m=round(offset, 1),
                       lanes=len(lanes), duration_s=duration, lon=lon, lat=lat, all_lanes=all_lanes)
        return self.accidents[vehicle_id]

    def _immobilise_nearby_vehicle(self, lane, position, radius=30):
        candidates = []
        for vehicle_id in traci.lane.getLastStepVehicleIDs(lane.getID()):
            if vehicle_id in self.accidents:
                continue
            p, v = traci.vehicle.getLanePosition(vehicle_id), traci.vehicle.getSpeed(vehicle_id)
            stop_position = p + v * v / 6 + v + 1          # distance needed to stop
            if abs(stop_position - position) <= radius and stop_position < lane.getLength():
                candidates.append((abs(stop_position - position), vehicle_id, stop_position))
        for _, vehicle_id, stop_position in sorted(candidates):
            try:
                traci.vehicle.setStop(vehicle_id, lane.getEdge().getID(), pos=stop_position,
                                      laneIndex=lane.getIndex(), duration=1e6)
                return vehicle_id
            except traci.TraCIException:                   # e.g. it already planned to change lanes
                continue
        return None

    def _update_accidents(self):
        for vehicle_id, accident in list(self.accidents.items()):
            present = vehicle_id in self.vehicles
            if accident["started_at"] is None:
                if present and traci.vehicle.isStopped(vehicle_id):
                    accident["started_at"] = self.time
                    x, y = self.vehicles[vehicle_id][tc.VAR_POSITION]
                    accident["lon"], accident["lat"] = self.net.convertXY2LonLat(x, y)
                    self.log_event("accident_started", accident=accident["accident"], road=accident["road"])
                elif not present and accident["captured"]:     # the targeted vehicle left the city
                    del self.accidents[vehicle_id]
                elif not present and self.time - accident["requested_at"] > 2:
                    # SUMO only inserts where there is room: in a queue, immobilise a neighbour instead
                    neighbour = self._immobilise_nearby_vehicle(accident["lane"], accident["position"])
                    if neighbour:
                        traci.vehicle.remove(vehicle_id)
                        self.accidents[neighbour] = {**self.accidents.pop(vehicle_id), "captured": True}
            elif self.time - accident["started_at"] >= accident["duration"]:
                self._release(vehicle_id)

    def _release(self, vehicle_id):
        accident = self.accidents.pop(vehicle_id)
        if not accident["captured"]:
            traci.vehicle.remove(vehicle_id)
            self.vehicles = {k: v for k, v in self.vehicles.items() if k != vehicle_id}
        elif vehicle_id in self.vehicles:                  # it drives on
            if traci.vehicle.isStopped(vehicle_id):
                traci.vehicle.resume(vehicle_id)
            else:
                traci.vehicle.replaceStop(vehicle_id, 0, "")
        self.log_event("accident_cleared", accident=accident["accident"], road=accident["road"])

    def clear_accidents(self):
        for vehicle_id in list(self.accidents):
            self._release(vehicle_id)

    def set_sensor_failure(self, road, failed):
        if road in self.stations and failed != (road in self.failed_sensors):
            self.failed_sensors ^= {road}
            self.log_event("sensor_failed" if failed else "sensor_repaired", road=road)

    def set_demand(self, factor):
        self.demand_factor = min(3.0, max(0.0, float(factor)))
        traci.simulation.setScale(self.demand_factor)
        self.log_event("demand_changed", factor=self.demand_factor)

    # ---------- views for the interfaces ----------
    def city_map(self):
        def to_lonlat(shape):
            return [[round(c, 6) for c in self.net.convertXY2LonLat(x, y)] for x, y in shape]
        buildings_file = CITY_DIR / "buildings.json"
        return {
            # SUMO writes an apostrophe as &apos;
            "roads": [{"id": e.getID(), "name": html.unescape(e.getName()), "path": to_lonlat(e.getShape()),
                       "lanes": e.getLaneNumber(), "speed_limit_kmh": round(e.getSpeed() * 3.6)} for e in self.roads],
            "junctions": [to_lonlat(n.getShape()) for n in self.net.getNodes() if len(n.getShape()) >= 3],
            "sensors": [{"road": r, "position": p} for r, p in self.station_positions.items()],
            "buildings": json.loads(buildings_file.read_text()) if buildings_file.exists() else [],
        }

    def statistics(self):
        total = self.current_count.sum()
        return {"vehicles": len(self.vehicles),
                "mean_speed_kmh": round(float(self.current_speed_sum.sum() / total * 3.6), 1) if total else 0,
                "stopped": sum(d[tc.VAR_SPEED] < 0.1 for d in self.vehicles.values()),
                "observations": self.observation_count, "teleports": self.teleport_count,
                "demand_factor": self.demand_factor}

    def frame(self):
        """Snapshot sent to the clients."""
        ids = list(self.vehicles)
        vehicles = []
        if ids:
            xy = np.array([self.vehicles[i][tc.VAR_POSITION] for i in ids]) - self.net_offset
            lons, lats = self.projection(xy[:, 0], xy[:, 1], inverse=True)
            for i, lon, lat in zip(ids, lons, lats):
                d = self.vehicles[i]
                if math.isfinite(lon) and math.isfinite(lat):
                    vehicles.append([i, round(lon, 6), round(lat, 6), round(d[tc.VAR_ANGLE]),
                                     round(max(0, d[tc.VAR_SPEED]) * 3.6),
                                     "accident" if i in self.accidents else d[tc.VAR_TYPE]])
        count = self.current_count
        flow = np.full(len(count), -1.0)
        occupied = count > 0
        flow[occupied] = np.clip(self.current_speed_sum[occupied] / count[occupied] / self.speed_limits[occupied], 0, 1)
        traffic_lights = []
        for light_id, heads in self.signal_heads.items():
            state = traci.trafficlight.getRedYellowGreenState(light_id)
            traffic_lights += [[lon, lat, state[i]] for i, lon, lat in heads]
        return {
            "type": "frame", "t": self.time, "vehicles": vehicles,
            "flow": [round(float(x), 2) for x in flow], "traffic_lights": traffic_lights,
            "accidents": [{k: a[k] for k in ("lon", "lat", "name", "duration", "started_at")}
                          for a in self.accidents.values()],
            "sensors": {r: (o["speed_kmh"], o["vehicles"], o["measured_at"])
                        for r, o in self.latest_observations.items()},
            "failed_sensors": sorted(self.failed_sensors),
            "stats": self.statistics(),
        }
