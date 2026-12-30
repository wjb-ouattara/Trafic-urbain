"""Accept or set aside a new simulated day, before it reaches the training.

    python -m simulator.check_day 31

A day is refused if a file is incomplete, if a measurement breaks a rule of prediction/data_rules.py,
if too many measurements are missing, or if the city ended up blocked for good. It is then moved
to data/dataset/rejected/, where the training table does not look. The number of blocked vehicles comes from the
ground truth: it judges the simulation, and is never given to a model.
"""
import argparse
import json
import sys

import numpy as np

from prediction.data_rules import OBSERVATIONS, broken_rules, read_observations

from . import dataset, engine
from .dataset_report import BLOCKED_VEHICLES, read_day

MINIMUM_RECEIVED = 0.95       # share of the measurements; the usual losses leave about 98%
FILES = ("events.jsonl", "observations.jsonl", "ground_truth.jsonl")


def city_sensors():
    """Roads with a sensor: one measurement per minute is expected from each of them."""
    text = (engine.CITY_DIR / "sensors.add.xml").read_text(encoding="utf-8")
    loops = [part.split('"', 1)[0] for part in text.split(f'id="{engine.SENSOR_PREFIX}')[1:]]
    return {loop.rsplit("_", 1)[0] for loop in loops}


def problems(folder, sensors):
    """What is wrong with this day, in plain words; an empty list means that it can be used."""
    missing = [name for name in FILES if not (folder / name).exists()]
    if missing:
        return [f"missing files: {', '.join(missing)}"]
    try:
        with open(folder / "events.jsonl", encoding="utf-8") as lines:
            events = [json.loads(line) for line in lines]
        observations = read_observations(folder)
        found = broken_rules(observations, OBSERVATIONS)
        if found:                                    # the figures below would make no sense
            return found
        counts, present, _ = read_day(folder)
    except (ValueError, KeyError) as error:          # a line cut in the middle, or an empty file
        return [f"unreadable file: {error!r}"]
    if not events or events[-1]["type"] != "stopped":
        return ["the simulation did not reach its end"]
    unknown = set(observations.sensor) - sensors
    if unknown:
        found.append(f"{len(unknown)} sensors are not in the city, such as {min(unknown)}")
    if events[0]["fingerprint"] != engine.city_fingerprint():
        found.append("made with another city or SUMO version")
    minutes = round(events[-1]["t"] / 60)
    received = np.count_nonzero(~np.isnan(counts)) / (minutes * len(sensors))
    if received < MINIMUM_RECEIVED:
        found.append(f"only {received:.1%} of the measurements were received")
    if present > BLOCKED_VEHICLES:
        found.append(f"the city is blocked: {present:.0f} vehicles still there at the end")
    if not found:
        print(f"{folder.name} is good: {received:.1%} of the measurements, {present:.0f} vehicles at the end")
    return found


def next_day():
    """Number of the next day to simulate: a refused number is not used again, it would give the same day."""
    folders = [*dataset.DATASET_DIR.glob("day-*"), *(dataset.DATASET_DIR / "rejected").glob("day-*")]
    return max((int(folder.name.split("-")[1]) for folder in folders), default=0) + 1


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("day", type=int, nargs="?", help="number of the day to check")
    parser.add_argument("--next", action="store_true", help="only print the number of the next day to simulate")
    args = parser.parse_args()
    if args.next:
        return print(next_day())
    if args.day is None:
        parser.error("give the number of a day, or --next")
    folder = dataset.day_folder(args.day)
    if not folder.exists():
        sys.exit(f"{folder} does not exist")
    found = problems(folder, city_sensors())
    if found:
        rejected = dataset.DATASET_DIR / "rejected" / folder.name
        rejected.parent.mkdir(exist_ok=True)
        folder.rename(rejected)
        sys.exit(f"{folder.name} refused, moved to {rejected}: {'; '.join(found)}")


if __name__ == "__main__":
    main()
