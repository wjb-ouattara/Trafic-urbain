"""Generate many different days, to train and test a model.

    python -m simulator.dataset --days 30                 # writes data/dataset/day-0001, day-0002...
    python -m simulator.dataset --days 30 --workers 2     # lighter for the computer

Day N is drawn from seed N alone: its own trips, how busy it is, when its rush hours are and
its accidents. The busy streets stay the same from day to day, as in a real city, with small variations.
Only the causes are drawn; the traffic jams come out of the simulation. Days already finished are kept, so an
interrupted generation continues where it stopped.
"""
import argparse
import json
import random
import shutil
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed

import sumolib

from . import engine
from .commands import parse_command
from .scenario import Scenario, ScenarioError, ScenarioRunner, demand_schedule

DATASET_DIR = engine.ROOT / "data" / "dataset"
START, END = 5.5 * 3600, 21 * 3600       # clock times, in seconds
MAX_DEMAND = 1.05                        # with 1.1, 3 days out of 29 blocked the whole city for good
ACCIDENTS = (0, 4)                       # per day


def demand_points(rng):
    """Demand curve of a day as (seconds since the start, factor), with two rush hours that move and vary."""
    level = rng.uniform(0.75, 1.05)
    morning, evening = (min(MAX_DEMAND, level * rng.uniform(0.95, 1.1)) for _ in range(2))
    morning_shift, evening_shift = (rng.uniform(-0.4, 0.4) for _ in range(2))
    points = [(5.5, 0.15 * level), (7.75 + morning_shift, morning), (8.5 + morning_shift, morning),
              (10.2, 0.6 * level), (12.5, 0.8 * level), (15, 0.6 * level),
              (17.5 + evening_shift, evening), (18.75 + evening_shift, evening), (20.5, 0.5 * level)]
    return [(hour * 3600 - START, factor) for hour, factor in points]


def draw_accidents(rng, net, demand):
    """Accidents on the main roads. The busier the hour, the more likely they are."""
    roads = [e for e in net.getEdges() if e.allows("passenger") and e.getLength() > 80]
    roads = [e for e in roads if e.getLaneNumber() >= 2 and e.getSpeed() * 3.6 > 49] or roads
    times, factors = [t for t, _, _ in demand], [command["factor"] for _, _, command in demand]
    accidents = []
    for road in rng.choices(roads, k=rng.randint(*ACCIDENTS)):
        x, y = sumolib.geomhelper.positionAtShapeOffset(road.getShape(), road.getLength() * rng.uniform(0.3, 0.8))
        lon, lat = net.convertXY2LonLat(x, y)
        accidents.append((rng.choices(times, factors)[0], "scenario", parse_command({
            "action": "create_accident", "lon": lon, "lat": lat, "duration": rng.randrange(600, 2401, 60),
            "all_lanes": rng.random() < 0.8})))
    return accidents


def draw_day(seed, net, duration=END - START):
    """The scenario of a day: always the same for a given seed."""
    rng = random.Random(seed)
    demand = demand_schedule(demand_points(rng), duration)
    schedule = demand + draw_accidents(rng, net, demand)
    schedule.sort(key=lambda entry: entry[0])
    return Scenario(f"Day {seed}", seed, int(START), duration, schedule,
                    trips={"seed": seed, "hours": duration / 3600})


def day_folder(seed):
    return DATASET_DIR / f"day-{seed:04d}"


def generate_day(seed, duration=END - START):
    """Simulate one day. Its folder only gets its final name once complete."""
    started = time.time()
    engine.RUNS_DIR = DATASET_DIR / "unfinished"
    net = sumolib.net.readNet(str(engine.CITY_DIR / "city.net.xml"))
    runner = ScenarioRunner(draw_day(seed, net, duration))
    try:
        while not runner.finished:
            runner.step()
    finally:
        runner.stop()
    runner.engine.run_dir.rename(day_folder(seed))
    return time.time() - started, runner.engine.teleport_count, len(runner.engine.vehicles)


def check_same_city(seeds, fingerprint):
    """Days made on another city must not be mixed with the new ones."""
    for seed in seeds:
        with open(day_folder(seed) / "events.jsonl", encoding="utf-8") as events:
            if json.loads(events.readline())["fingerprint"] != fingerprint:
                raise ScenarioError(f"{day_folder(seed)} was made with another city or SUMO version: "
                                    "move the old dataset away first")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--days", type=int, default=30)
    parser.add_argument("--first", type=int, default=1, help="number of the first day, also its seed")
    parser.add_argument("--workers", type=int, default=4, help="days simulated at the same time")
    args = parser.parse_args()
    if args.days < 1 or args.first < 0 or args.workers < 1:
        parser.error("--days and --workers must be at least 1, --first at least 0")

    seeds = range(args.first, args.first + args.days)
    done = [seed for seed in seeds if day_folder(seed).exists()]
    todo = [seed for seed in seeds if seed not in done]
    try:
        check_same_city(done, engine.city_fingerprint())
    except ScenarioError as error:
        sys.exit(str(error))
    shutil.rmtree(DATASET_DIR / "unfinished", ignore_errors=True)      # what an interrupted generation left
    print(f"{len(done)} days already there, {len(todo)} to simulate in {DATASET_DIR}", flush=True)

    started, failed = time.time(), 0
    # one new process per day: SUMO starts clean, and the memory is given back
    with ProcessPoolExecutor(args.workers, max_tasks_per_child=1) as pool:
        days = {pool.submit(generate_day, seed): seed for seed in todo}
        for count, day in enumerate(as_completed(days), 1):
            if day.exception():
                failed += 1
                print(f"  day {days[day]} FAILED: {day.exception()}", flush=True)
                continue
            seconds, teleports, present = day.result()
            print(f"  day {days[day]} done in {seconds:.0f} s, {teleports} teleports, {present} vehicles at the end "
                  f"({count}/{len(todo)}, {(time.time() - started) / 60:.0f} min)", flush=True)
    if failed:
        sys.exit(f"{failed} days failed: run the same command again to retry them")


if __name__ == "__main__":
    main()
