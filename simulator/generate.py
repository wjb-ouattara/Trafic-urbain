"""Generate a dataset without any interface, as fast as the machine allows.

    python -m simulator.generate --scenario scenarios/rush_hour.yaml
    python -m simulator.generate --minutes 60 --seed 1 --accidents 3
    python -m simulator.generate --replay data/runs/<run folder>
"""
import argparse
import random
import sys
import time

import sumolib

from .commands import parse_command
from .engine import CITY_DIR
from .scenario import Scenario, ScenarioError, ScenarioRunner, load_replay, load_scenario


def random_scenario(minutes, seed, accident_count):
    """Constant demand and accidents at random places and times, always the same for a given seed."""
    schedule = []
    if accident_count:
        net = sumolib.net.readNet(str(CITY_DIR / "city.net.xml"))
        long_roads = [e for e in net.getEdges() if e.allows("passenger") and e.getLength() > 80]
        rng = random.Random(seed + 1000)
        for _ in range(accident_count):
            road = rng.choice(long_roads)
            lon, lat = net.convertXY2LonLat(
                *sumolib.geomhelper.positionAtShapeOffset(road.getShape(), road.getLength() / 2))
            command = {"action": "create_accident", "lon": lon, "lat": lat, "duration": 900, "all_lanes": True}
            schedule.append((rng.uniform(0.15, 0.7) * minutes * 60, "scenario", parse_command(command)))
        schedule.sort(key=lambda entry: entry[0])
    return Scenario(seed=seed, duration=minutes * 60, schedule=schedule)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--scenario", help="YAML scenario file")
    source.add_argument("--replay", help="folder of a past run: plays the same commands again")
    parser.add_argument("--minutes", type=int, default=60, help="without a scenario")
    parser.add_argument("--seed", type=int, help="default 42; replaces the seed of a scenario")
    parser.add_argument("--accidents", type=int, default=0, help="accidents placed at random, without a scenario")
    args = parser.parse_args()
    if args.replay and args.seed is not None:
        parser.error("--seed cannot be used with --replay")

    try:
        if args.replay:
            scenario = load_replay(args.replay)
        elif args.scenario:
            scenario = load_scenario(args.scenario)
            scenario = scenario if args.seed is None else scenario.with_seed(args.seed)
        else:
            scenario = random_scenario(args.minutes, 42 if args.seed is None else args.seed, args.accidents)
        runner = ScenarioRunner(scenario)
    except ScenarioError as error:
        sys.exit(str(error))

    engine, started, next_report = runner.engine, time.time(), 3600
    print("Output folder:", engine.run_dir, flush=True)
    while not runner.finished:
        runner.step()
        if engine.time >= next_report:
            print(f"  {engine.time / 3600:.0f} h simulated, {engine.statistics()}", flush=True)
            next_report += 3600
    print(f"{engine.time / 60:g} min simulated in {time.time() - started:.1f} s, "
          f"{engine.observation_count} observations, {len(engine.vehicles)} vehicles present, "
          f"{engine.teleport_count} teleports")
    runner.stop()


if __name__ == "__main__":
    main()
