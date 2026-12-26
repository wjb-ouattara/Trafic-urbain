"""Generate a dataset without any interface, as fast as the machine allows.

    python -m simulator.generate --minutes 60 --seed 1
    python -m simulator.generate --minutes 60 --seed 1 --accidents 3
"""
import argparse
import random
import time

import sumolib

from .engine import STEP_LENGTH, SimulationEngine


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--minutes", type=int, default=60)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--accidents", type=int, default=0, help="number of accidents placed at random")
    args = parser.parse_args()

    engine = SimulationEngine(seed=args.seed)
    rng = random.Random(args.seed + 1000)
    long_roads = [e for e in engine.roads if e.getLength() > 80]
    planned_accidents = []
    for _ in range(args.accidents):
        road = rng.choice(long_roads)
        x, y = sumolib.geomhelper.positionAtShapeOffset(road.getShape(), road.getLength() / 2)
        planned_accidents.append((rng.uniform(0.15, 0.7) * args.minutes * 60, *engine.net.convertXY2LonLat(x, y)))
    planned_accidents.sort()

    started = time.time()
    for _ in range(int(args.minutes * 60 / STEP_LENGTH)):
        while planned_accidents and planned_accidents[0][0] <= engine.time:
            _, lon, lat = planned_accidents.pop(0)
            engine.create_accident(lon, lat, duration=900, all_lanes=True)
        engine.step()
    print(f"{args.minutes} min simulated in {time.time() - started:.1f} s, {engine.observation_count} observations, "
          f"{len(engine.vehicles)} vehicles present, {engine.teleport_count} teleports")
    print("Output folder:", engine.run_dir)
    engine.stop()


if __name__ == "__main__":
    main()
