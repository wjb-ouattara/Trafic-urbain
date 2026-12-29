"""Turn the simulated days into one CSV table for the training, in Google Colab for example.

    python -m prediction.build_table          # reads data/dataset, writes data/training/training_table.csv

One line = one busy road at one time, every 5 minutes. The last column, vehicles_next_15min, is the answer to predict.
Only observations.jsonl is read, never the ground truth.
"""
import argparse
import csv
import heapq
import html
import json
from pathlib import Path

import numpy as np
import sumolib

from .features import HORIZON, INPUTS, SensorHistory

ROOT = Path(__file__).resolve().parent.parent
CITY_DIR, DATASET_DIR, TRAINING_DIR = (ROOT / "data" / name for name in ("city", "dataset", "training"))
FIRST_MINUTE = 30         # the longest input looks 30 minutes back
EVERY = 5                 # minutes between two lines of the same road
MIN_FLOW = 2              # vehicles per minute: quieter roads are left out
COLUMNS = ["day", "time", "road", "street", *INPUTS, "vehicles_next_15min"]


def read_day(folder):
    with open(folder / "events.jsonl", encoding="utf-8") as lines:
        start_time = json.loads(lines.readline())["start_time"]
    with open(folder / "observations.jsonl", encoding="utf-8") as lines:
        observations = [json.loads(line) for line in lines]
    sensors = sorted({observation["sensor"] for observation in observations})
    minutes = int(max(observation["measured_at"] for observation in observations) // 60)
    history = SensorHistory(sensors, minutes, start_time)
    for observation in observations:
        history.add(observation)
    return history


def nearest_sensors(net, sensors, step):
    """Index of the closest other sensor for each one, following the roads (step: getIncoming or getOutgoing)."""
    column, nearest = {sensor: i for i, sensor in enumerate(sensors)}, []
    for i, sensor in enumerate(sensors):
        queue, seen, found = [(0, sensor)], set(), i         # itself if there is no other
        while queue:
            distance, road = heapq.heappop(queue)
            if road in seen:
                continue
            seen.add(road)
            if road != sensor and road in column:
                found = column[road]
                break
            for neighbour in getattr(net.getEdge(road), step)():
                heapq.heappush(queue, (distance + neighbour.getLength(), neighbour.getID()))
        nearest.append(found)
    return np.array(nearest)


def day_lines(day, history, busy, upstream, downstream, streets):
    """Lines of the table for one day."""
    sensors = list(history.column)
    for minute in range(FIRST_MINUTE, len(history.vehicles) - HORIZON + 1, EVERY):
        inputs, answer = history.inputs(minute, upstream, downstream), history.answer(minute)
        hours, minutes = divmod(int(history.start_time // 60) + minute, 60)
        for i in busy:
            if not np.isnan(answer[i]):
                values = [inputs[name][i] for name in INPUTS] + [answer[i]]
                yield [day, f"{hours:02d}:{minutes:02d}", sensors[i], streets[i],
                       *("" if np.isnan(value) else round(float(value), 2) for value in values)]


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dataset", type=Path, default=DATASET_DIR)
    parser.add_argument("--output", type=Path, default=TRAINING_DIR / "training_table.csv")
    args = parser.parse_args()
    folders = sorted(args.dataset.glob("day-*"))
    if not folders:
        parser.error(f"no day in {args.dataset}: run python -m simulator.dataset first")

    days = {int(folder.name.split("-")[1]): read_day(folder) for folder in folders}
    sensors = list(next(iter(days.values())).column)
    if any(list(history.column) != sensors for history in days.values()):
        parser.error("the days do not have the same sensors")
    busy = np.nonzero(np.mean([history.vehicles.mean(axis=0) for history in days.values()], axis=0) >= MIN_FLOW)[0]
    net = sumolib.net.readNet(str(CITY_DIR / "city.net.xml"))
    streets = [html.unescape(net.getEdge(sensor).getName()) for sensor in sensors]
    upstream, downstream = (nearest_sensors(net, sensors, step) for step in ("getIncoming", "getOutgoing"))

    args.output.parent.mkdir(parents=True, exist_ok=True)
    count = 0
    with open(args.output, "w", encoding="utf-8", newline="") as target:
        writer = csv.writer(target)
        writer.writerow(COLUMNS)
        for day, history in days.items():
            for line in day_lines(day, history, busy, upstream, downstream, streets):
                writer.writerow(line)
                count += 1
    print(f"{len(days)} days, {len(busy)} busy roads, {count} lines, "
          f"{args.output.stat().st_size / 1e6:.0f} MB: {args.output}")


if __name__ == "__main__":
    main()
