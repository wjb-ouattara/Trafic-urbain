"""Days in which the inhabitants have new habits, to try the drift report on a real change of the traffic.

    python -m simulator.other_habits --days 5 --first 32

Same city, same sensors, same demand and same accidents as the ordinary days with these numbers; only the popular
streets are others. Everything goes to data/other_habits/: these days never join data/dataset.
"""
import argparse
import shutil
from concurrent.futures import ProcessPoolExecutor

from . import build_city, dataset, engine

FOLDER = engine.ROOT / "data" / "other_habits"


def move_to(folder):
    """This process works with the city of this folder, and writes its days there."""
    engine.CITY_DIR = build_city.CITY_DIR = folder / "city"
    dataset.DATASET_DIR = folder / "dataset"


def prepare(folder, seed, flow=3000):
    """A copy of the city with other popular streets. The sensors do not move."""
    shutil.copytree(engine.CITY_DIR, folder / "city")
    move_to(folder)
    build_city.draw_habits(flow, seed)


def generate(folder, day, duration=dataset.END - dataset.START):
    move_to(folder)
    dataset.generate_day(day, duration)
    return day


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--days", type=int, default=5)
    parser.add_argument("--first", type=int, required=True, help="number of the first day, also its seed")
    parser.add_argument("--habits", type=int, default=7, help="seed of the new habits (those of the city: 42)")
    parser.add_argument("--workers", type=int, default=2, help="days simulated at the same time")
    args = parser.parse_args()
    if FOLDER.exists():
        parser.error(f"{FOLDER} already exists: move or delete it first")
    prepare(FOLDER, args.habits)
    with ProcessPoolExecutor(args.workers, max_tasks_per_child=1) as pool:
        for day in pool.map(generate, [FOLDER] * args.days, range(args.first, args.first + args.days)):
            print(f"day {day} done", flush=True)


if __name__ == "__main__":
    main()
