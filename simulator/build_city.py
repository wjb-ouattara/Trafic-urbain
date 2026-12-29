"""Turn an OpenStreetMap district into a city that SUMO can simulate.

Examples
    python -m simulator.build_city
    python -m simulator.build_city --bbox 33.578,-7.642,33.594,-7.622
    python -m simulator.build_city --osm my_export.osm
"""
import argparse
import json
import random
import re
import shutil
import subprocess
import sys
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import sumo
import sumolib

from .engine import CITY_DIR, SENSOR_PREFIX, STEP_LENGTH, SimulationEngine

SUMO_HOME = Path(sumo.SUMO_HOME)
URBAN_SPEEDS = Path(__file__).resolve().parent / "urban_speeds.typ.xml"

# south, west, north, east: about 1.8 km wide, Casablanca (Twin Center / Maârif)
DEFAULT_BBOX = "33.578,-7.642,33.594,-7.622"
ROAD_TYPES = "motorway|trunk|primary|secondary|tertiary|unclassified|residential|living_street"
OVERPASS_SERVERS = [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
]

# Calibration: demand levels tried around --flow, and the share of stopped vehicles that means "saturated"
FLOW_FACTORS = (0.5, 0.75, 1, 1.25, 1.5, 1.75, 2, 2.5)
MAX_STOPPED_SHARE = 0.25
CALIBRATION_WORKERS = 4     # one SUMO process each

STREET_CONTRAST = 8              # popularity of a street: between 1 and this value
DAILY_VARIATION = (0.7, 1.4)     # each day multiplies the popularity of each street by a factor in this range

VEHICLE_TYPES = """<additional>
  <vTypeDistribution id="mix">
    <vType id="car" vClass="passenger" probability="0.78" sigma="0.5" speedFactor="normc(1.0,0.1,0.6,1.4)"/>
    <vType id="van" vClass="delivery" probability="0.12" length="6" sigma="0.5"/>
    <vType id="motorcycle" vClass="motorcycle" probability="0.07" sigma="0.6"/>
    <vType id="truck" vClass="truck" probability="0.03" length="8" sigma="0.4"/>
  </vTypeDistribution>
</additional>
"""

ACCIDENT_TYPE = """<additional>
  <vType id="accident" vClass="passenger" length="5" color="1,0,0">
    <param key="has.rerouting.device" value="false"/>
  </vType>
</additional>
"""


def run_command(command):
    result = subprocess.run([str(c) for c in command], capture_output=True, text=True)
    if result.returncode:
        raise RuntimeError(f"{Path(str(command[0])).name} failed:\n{result.stderr[-2000:]}")


def download_osm(bbox, target):
    query = f"""[out:xml][timeout:120];
(way[highway~"^({ROAD_TYPES})(_link)?$"]({bbox});
 way[building]({bbox}););
(._;>;)->.map;
relation["type"="restriction"]({bbox})->.turn_restrictions;
(.map;.turn_restrictions;);
out body;"""
    body = urllib.parse.urlencode({"data": query}).encode()
    for url in OVERPASS_SERVERS:
        try:
            print("Downloading OpenStreetMap data:", url)
            request = urllib.request.Request(url, body, {"User-Agent": "sumo-city-builder/0.1"})
            with urllib.request.urlopen(request, timeout=180) as response:
                content = response.read()
            if b"<way" not in content:
                raise ValueError("the response contains no road")
            target.write_bytes(content)
            return
        except Exception as error:  # overloaded server, network failure...
            print("  failed:", error)
    sys.exit("OpenStreetMap is unreachable. Try again later, or export the area from "
             "openstreetmap.org (Export button) and use --osm file.osm")


def build_network(osm_file):
    network = CITY_DIR / "city.net.xml"
    run_command([sumolib.checkBinary("netconvert"), "--osm-files", osm_file, "-o", network,
                 "--type-files", f"{SUMO_HOME / 'data' / 'typemap' / 'osmNetconvert.typ.xml'},{URBAN_SPEEDS}",
                 "--keep-edges.by-vclass", "passenger", "--keep-edges.components", "1",
                 "--geometry.remove", "--ramps.guess", "--junctions.join",
                 # no --tls.join: it merged distant lights into one with a 385 s cycle, which blocked the city
                 "--tls.guess-signals",
                 "--tls.default-type", "actuated", "--output.street-names"])
    return sumolib.net.readNet(str(network))


def write_vehicle_types():
    (CITY_DIR / "vehicle_types.add.xml").write_text(VEHICLE_TYPES)
    (CITY_DIR / "accident.add.xml").write_text(ACCIDENT_TYPE)


def parse_number(text):
    try:
        return float(str(text).replace(",", ".").split()[0])
    except (ValueError, IndexError):
        return None


def extract_buildings(osm_file, target):
    """Building footprints and heights (3 m per level, 9 m when OSM says nothing)."""
    nodes, buildings = {}, []
    for _, element in ET.iterparse(osm_file):
        if element.tag == "node":
            nodes[element.get("id")] = [round(float(element.get("lon")), 6), round(float(element.get("lat")), 6)]
            element.clear()
        elif element.tag == "way":
            tags = {t.get("k"): t.get("v") for t in element.iter("tag")}
            if "building" in tags:
                footprint = [nodes[n.get("ref")] for n in element.iter("nd") if n.get("ref") in nodes]
                if len(footprint) >= 4:
                    levels = parse_number(tags.get("building:levels"))
                    height = parse_number(tags.get("height")) or (levels * 3 if levels else 9)
                    buildings.append({"footprint": footprint, "height": height})
            element.clear()
    target.write_text(json.dumps(buildings))
    return len(buildings)


def draw_habits(flow, seed):
    """Make some streets more popular than others, for good: habit.src.xml and habit.dst.xml (departures, arrivals).

    Returns how many vehicles use each road in a sample of trips."""
    sample = CITY_DIR / "habit_sample"
    routes = generate_routes(flow, 2, seed, sample, ["--random-factor", STREET_CONTRAST,
                                                     "--weights-output-prefix", CITY_DIR / "habit"])
    traffic = Counter(road for edges in re.findall(r'edges="([^"]+)"', routes.read_text()) for road in edges.split())
    shutil.rmtree(sample)
    return traffic


def place_sensors(net, target, coverage, traffic):
    """Induction loops on the busiest roads only: a real city is never fully covered."""
    roads = [e for e in net.getEdges() if e.getLength() >= 60 and e.allows("passenger")]
    roads.sort(key=lambda e: (-traffic[e.getID()], e.getID()))
    equipped = roads[:max(1, round(len(roads) * coverage))]
    lines = ["<additional>"]
    for road in equipped:
        for lane in road.getLanes():
            if lane.allows("passenger"):
                lines.append(f'  <inductionLoop id="{SENSOR_PREFIX}{lane.getID()}" lane="{lane.getID()}" '
                             f'pos="{lane.getLength() * 0.6:.1f}" period="60" file="NUL"/>')
    lines.append("</additional>")
    target.write_text("\n".join(lines))
    return len(equipped)


def generate_routes(flow, hours, seed, folder, options=()):
    """Random trips at a given flow (vehicles per hour). Returns the route file."""
    folder.mkdir(parents=True, exist_ok=True)
    routes = folder / "routes.rou.xml"
    run_command([sys.executable, SUMO_HOME / "tools" / "randomTrips.py", "-n", CITY_DIR / "city.net.xml",
                 "-o", folder / "trips.trips.xml", "-r", routes,
                 "-e", int(hours * 3600), "--insertion-rate", flow,
                 "--fringe-factor", 5, "--min-distance", 300, "--seed", seed, "--validate",
                 "--additional-files", CITY_DIR / "vehicle_types.add.xml",
                 "--trip-attributes", 'type="mix" departLane="best" departSpeed="max"', *options])
    return routes


def generate_day_routes(hours, seed, folder):
    """Trips of one day: the habits of the city, a little different each day."""
    flow = json.loads((CITY_DIR / "city.json").read_text())["flow"]
    rng = random.Random(seed)
    for end in ("src", "dst"):
        habits = CITY_DIR / f"habit.{end}.xml"
        if not habits.exists():
            raise RuntimeError("this city has no travel habits yet: python -m simulator.build_city --sensors-only")
        (folder / f"day.{end}.xml").write_text(re.sub(
            r'value="([^"]+)"', lambda m: f'value="{float(m[1]) * rng.uniform(*DAILY_VARIATION):.4f}"',
            habits.read_text()))
    return generate_routes(flow, hours, seed, folder, ["--weights-prefix", folder / "day"])


def worst_stopped_share(routes_file, minutes=60):
    """Worst 10-minute average share of stopped vehicles, during one hour without any accident."""
    engine, worst, samples = SimulationEngine(record=False, routes_file=routes_file), 0.0, []
    window = int(600 / STEP_LENGTH)
    for step in range(int(minutes * 60 / STEP_LENGTH)):
        engine.step()
        if step % 60 == 0 and engine.vehicles:
            stats = engine.statistics()
            samples.append(stats["stopped"] / stats["vehicles"])
        if step % window == window - 1:
            worst, samples = max(worst, sum(samples) / max(1, len(samples))), []
            if worst > 0.4:      # clearly saturated, no need to go on
                break
    engine.stop()
    return worst


def try_flow(flow, seed, folder):
    return worst_stopped_share(generate_routes(flow, 1, seed, folder))


def calibrate_demand(reference_flow, seed):
    """Keep the highest flow the city can absorb: more would block it without any accident."""
    flows = [round(reference_flow * factor) for factor in FLOW_FACTORS]
    work_dir = CITY_DIR / "calibration"
    print(f"Calibration: trying {flows[0]} to {flows[-1]} vehicles/h")
    with ProcessPoolExecutor(CALIBRATION_WORKERS) as pool:
        trials = [pool.submit(try_flow, flow, seed, work_dir / str(flow)) for flow in flows]
        shares = [trial.result() for trial in trials]
    selected = None
    for flow, share in zip(flows, shares):
        print(f"  {flow} vehicles/h: {share:.0%} stopped")
    for flow, share in zip(flows, shares):
        if share >= MAX_STOPPED_SHARE:
            break
        selected = flow
    if selected is None:
        selected = flows[0]
        print("  WARNING: the city is still saturated, run again with a lower --flow")
    shutil.rmtree(work_dir)
    return selected


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--bbox", default=DEFAULT_BBOX, help="south,west,north,east")
    parser.add_argument("--osm", type=Path, help=".osm file already downloaded")
    parser.add_argument("--flow", type=int, default=3000,
                        help="reference vehicles per hour; calibration searches from half to 2.5 times this value")
    parser.add_argument("--hours", type=float, default=24, help="duration of the generated demand")
    parser.add_argument("--coverage", type=float, default=0.4, help="share of roads equipped with a sensor")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--sensors-only", action="store_true",
                        help="keep the city: only draw its travel habits again and place the sensors")
    args = parser.parse_args()

    if args.sensors_only:
        net = sumolib.net.readNet(str(CITY_DIR / "city.net.xml"))
        flow = json.loads((CITY_DIR / "city.json").read_text())["flow"]
        count = place_sensors(net, CITY_DIR / "sensors.add.xml", args.coverage, draw_habits(flow, args.seed))
        print(f"{count} roads equipped with sensors. Older runs can no longer be replayed.")
        return

    CITY_DIR.mkdir(parents=True, exist_ok=True)
    osm_file = args.osm or CITY_DIR / "area.osm"
    if not args.osm:
        download_osm(args.bbox, osm_file)

    print("Building the road network")
    net = build_network(osm_file)

    print("Placing the sensors")
    write_vehicle_types()
    sensor_count = place_sensors(net, CITY_DIR / "sensors.add.xml", args.coverage, draw_habits(args.flow, args.seed))
    flow = calibrate_demand(args.flow, args.seed)
    print(f"Generating {args.hours:g} h of trips")
    generate_routes(flow, args.hours, args.seed, CITY_DIR)
    (CITY_DIR / "city.json").write_text(json.dumps({"flow": flow, "hours": args.hours}))

    building_count = extract_buildings(osm_file, CITY_DIR / "buildings.json")
    print(f"\nCity ready: {len(net.getEdges())} road segments, {len(net.getTrafficLights())} traffic lights, "
          f"{sensor_count} roads equipped with sensors, {building_count} buildings, {flow} vehicles/h")


if __name__ == "__main__":
    main()
