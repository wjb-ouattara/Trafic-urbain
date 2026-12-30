"""Compute the same summary without Spark, compare it with the one stored in MySQL, and give the time it takes.

    python -m analysis.check_history

This program shares no calculation with history.py, on purpose. The days are read one after the other, by one process.
"""
import json
import time
from collections import defaultdict

import numpy as np

from prediction.live import connect_database, settings
from simulator.dataset import DATASET_DIR


def summary(dataset):
    """{(sensor, minute of day): (days, mean, low, high, speed)}, {sensor: (days, expected, received, mean, p95, max)}"""
    counts, speeds, delays = defaultdict(list), defaultdict(lambda: [0.0, 0]), defaultdict(list)
    received, expected, folders = defaultdict(int), 0, sorted(dataset.glob("day-*"))
    for folder in folders:
        with open(folder / "events.jsonl", encoding="utf-8") as lines:
            start = json.loads(lines.readline())["start_time"]
        with open(folder / "observations.jsonl", encoding="utf-8") as lines:
            rows = [json.loads(line) for line in lines]
        last = max(row["measured_at"] for row in rows) - 600
        expected += int(last // 60)
        windows = defaultdict(list)
        for row in rows:
            sensor = row["sensor"]
            windows[sensor, int((start + row["measured_at"] - 60) // 900 * 15)].append(row)
            delays[sensor].append(row["arrived_at"] - row["measured_at"])
            received[sensor] += row["measured_at"] <= last
        for key, window in windows.items():
            if len(window) >= 12:
                counts[key].append(np.mean([row["vehicles"] for row in window]) * 15)
                for row in window:
                    if row["speed_kmh"] is not None:
                        speeds[key][0] += row["speed_kmh"] * row["vehicles"]
                        speeds[key][1] += row["vehicles"]
    profile = {key: (len(values), np.mean(values), *np.percentile(values, (10, 90)),
                     speeds[key][0] / speeds[key][1] if speeds[key][1] else None) for key, values in counts.items()}
    sensors = {sensor: (len(folders), expected, received[sensor], np.mean(values), np.percentile(values, 95), max(values))
               for sensor, values in delays.items()}
    return profile, sensors


def differences(expected, stored):
    """Lines that are missing, or whose values are not the same (MySQL keeps about 6 digits)."""
    wrong = [key for key in expected.keys() | stored.keys() if key not in expected or key not in stored]
    for key in expected.keys() & stored.keys():
        if not all(a == b if a is None or b is None else abs(a - b) <= 1e-4 * max(1, abs(a))
                   for a, b in zip(expected[key], stored[key])):
            wrong.append(key)
    return wrong


def main():
    started = time.time()
    profile, sensors = summary(DATASET_DIR)
    print(f"summary without Spark: {time.time() - started:.0f} s")
    with connect_database(settings()) as database, database.cursor() as cursor:
        cursor.execute("SELECT sensor, minute_of_day, days, vehicles, vehicles_low, vehicles_high, speed_kmh FROM history_profile")
        stored_profile = {row[:2]: row[2:] for row in cursor.fetchall()}
        cursor.execute("SELECT sensor, days, expected, received, delay_mean, delay_p95, delay_max FROM history_sensors")
        stored_sensors = {row[0]: row[1:] for row in cursor.fetchall()}
    wrong = differences(profile, stored_profile) + differences(sensors, stored_sensors)
    if wrong:
        raise SystemExit(f"{len(wrong)} lines are different, for example {wrong[:3]}: run the Spark summary again")
    print(f"identical: {len(profile)} quarters of an hour, {len(sensors)} sensors")


if __name__ == "__main__":
    main()
