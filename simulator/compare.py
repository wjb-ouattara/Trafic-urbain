"""Compare the real traffic of two runs, for example with and without an accident.

    python -m simulator.compare data/runs/<reference> data/runs/<other>
"""
import argparse
import json
from collections import defaultdict
from pathlib import Path


def traffic_by_period(run_dir, minutes):
    """period -> (vehicles on the roads, mean speed in km/h)"""
    vehicles, weighted_speed = defaultdict(float), defaultdict(float)
    with open(Path(run_dir) / "ground_truth.jsonl", encoding="utf-8") as lines:
        for line in lines:
            row = json.loads(line)
            period = int((row["period_end"] - 1) // (minutes * 60))
            vehicles[period] += row["mean_vehicles"]
            weighted_speed[period] += row["mean_vehicles"] * row["speed_kmh"]
    return {p: (n / minutes, weighted_speed[p] / n) for p, n in vehicles.items() if n}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("reference")
    parser.add_argument("other")
    parser.add_argument("--minutes", type=int, default=10, help="length of each period")
    args = parser.parse_args()
    a, b = traffic_by_period(args.reference, args.minutes), traffic_by_period(args.other, args.minutes)
    print("from (min) |  vehicles: ref  other   diff |  km/h: ref  other   diff")
    for p in sorted(a.keys() & b.keys()):
        (na, va), (nb, vb) = a[p], b[p]
        print(f"{p * args.minutes:10} | {na:14.0f} {nb:6.0f} {nb - na:+6.0f} | {va:10.1f} {vb:6.1f} {vb - va:+6.1f}")


if __name__ == "__main__":
    main()
