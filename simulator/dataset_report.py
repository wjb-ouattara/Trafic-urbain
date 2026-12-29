"""Check that a dataset is worth learning from: days that differ, and traffic that can be predicted.

    python -m simulator.dataset_report                    # all the days of data/dataset

The quantity to predict is the number of vehicles a sensor counts during the next 15 minutes. The errors of two simple
predictions are given: a model is only useful if it does better.
"""
import argparse
import json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

from .dataset import DATASET_DIR

WINDOW = 15               # minutes
MIN_FLOW = 2              # vehicles per minute: below, a road is too quiet to be worth predicting
BLOCKED_VEHICLES = 400    # still on the roads at the end of the day, when about 100 are expected


def read_day(folder):
    """(vehicles counted per minute and sensor, vehicles on the roads at the end, number of accidents) of a day."""
    with open(folder / "observations.jsonl", encoding="utf-8") as lines:
        rows = [(int(row["measured_at"] // 60) - 1, row["sensor"], row["vehicles"]) for row in map(json.loads, lines)]
    sensors = {name: i for i, name in enumerate(sorted({sensor for _, sensor, _ in rows}))}
    counts = np.full((max(minute for minute, _, _ in rows) + 1, len(sensors)), np.nan)
    for minute, sensor, vehicles in rows:
        counts[minute, sensors[sensor]] = vehicles
    with open(folder / "ground_truth.jsonl", encoding="utf-8") as lines:
        end, present = 0, 0
        for row in map(json.loads, lines):
            if row["period_end"] > end:
                end, present = row["period_end"], 0
            present += row["mean_vehicles"]
    with open(folder / "events.jsonl", encoding="utf-8") as lines:
        accidents = sum('"accident_requested"' in line for line in lines)
    return counts, present, accidents


def day_similarity(first, second):
    """Correlation of the minute-to-minute changes in the counts of each road: 1 = same vehicles at the same times."""
    minutes = min(len(first), len(second))
    changes = [np.diff(counts[:minutes], axis=0).ravel() for counts in (first, second)]
    known = ~np.isnan(changes[0]) & ~np.isnan(changes[1])
    return float(np.corrcoef(changes[0][known], changes[1][known])[0, 1])


def window_counts(counts):
    """Vehicles counted during each full window; a lost minute is replaced by the mean of the others."""
    windows = counts[:len(counts) // WINDOW * WINDOW].reshape(-1, WINDOW, counts.shape[1])
    return np.nan_to_num(np.nanmean(windows, axis=1)) * WINDOW


def simple_errors(days):
    """Mean error of 'the same as now' and 'as usual at this time', and mean count, on the busy roads."""
    minutes = min(map(len, days))          # the last minute of a day is not always received in time
    table = np.array([window_counts(counts[:minutes]) for counts in days])           # day, window, road
    table = table[:, :, table.mean(axis=(0, 1)) >= MIN_FLOW * WINDOW]
    usual = (table.sum(axis=0) - table) / (len(table) - 1)                 # mean of the other days
    later = table[:, 1:]
    return (np.abs(table[:, :-1] - later).mean(), np.abs(usual[:, 1:] - later).mean(), later.mean(), table.shape[2])


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("folder", nargs="?", type=Path, default=DATASET_DIR)
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()
    folders = sorted(args.folder.glob("day-*"))
    if len(folders) < 2:
        parser.error(f"at least two days are needed in {args.folder}")
    with ProcessPoolExecutor(args.workers) as pool:
        days = list(pool.map(read_day, folders))

    print("day        vehicles counted  accidents  still there at the end")
    for folder, (counts, present, accidents) in zip(folders, days):
        print(f"{folder.name}   {np.nansum(counts):>16,.0f}  {accidents:>9}  {present:>22.0f}"
              f"{'  BLOCKED' if present > BLOCKED_VEHICLES else ''}")
    counts = [day[0] for day in days]
    now, usual, mean, roads = simple_errors(counts)
    print(f"\n{len(days)} days, {counts[0].shape[1]} sensors, {roads} on busy roads")
    print(f"similarity of consecutive days (1 = identical): "
          f"{np.mean([day_similarity(a, b) for a, b in zip(counts, counts[1:])]):.2f}")
    print(f"vehicles in the next {WINDOW} min on a busy road: {mean:.0f} on average")
    print(f"  error of 'the same as now': {now:.1f}\n  error of 'as usual at this time': {usual:.1f}")


if __name__ == "__main__":
    main()
