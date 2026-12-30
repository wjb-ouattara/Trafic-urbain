"""The same simulation without any intervention, to measure the effect of an accident.

A scenario names its reference with compare_with. The reference is computed once, in another process because SUMO only
runs one simulation per process, and kept in data/reference/.

    python -m simulator.reference demo_rush_hour --seed 42
"""
import argparse
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

from . import engine
from .junction import SAMPLE_PERIOD
from .scenario import ScenarioRunner, find_scenario

REFERENCE_DIR = engine.ROOT / "data" / "reference"
FORMAT = 1                  # to be increased when the way of measuring changes


def reference_file(scenario, fingerprint):
    """The name changes with everything that changes the result: scenario, seed, city and SUMO version."""
    content = json.dumps([FORMAT, scenario.seed, scenario.duration, scenario.schedule, scenario.trips, fingerprint])
    return REFERENCE_DIR / f"{scenario.id}-seed{scenario.seed}-{hashlib.sha256(content.encode()).hexdigest()[:12]}.json"


def compute(scenario):
    """Run the scenario without recording anything; returns the samples of the junction."""
    runner = ScenarioRunner(scenario, record=False)
    try:
        while not runner.finished:
            runner.step()
        return runner.engine.junction.samples if runner.engine.junction else []
    finally:
        runner.stop()


def write(path, samples):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(f".{os.getpid()}.tmp")
    temporary.write_text(json.dumps(samples), encoding="utf-8")
    temporary.replace(path)     # never a half-written file


class Reference:
    """Reference of the running scenario. state: "none", "computing", "ready" or "failed"."""

    def __init__(self):
        self.state, self.samples = "none", []
        self.path = self.process = None

    def follow(self, scenario, fingerprint):
        """Called at each start: read the reference, or compute it in the background."""
        target = find_scenario(scenario.compare_with).with_seed(scenario.seed) if scenario.compare_with else None
        path = target and reference_file(target, fingerprint)
        if path == self.path and self.state != "failed":
            return
        self.stop()
        self.path, self.samples, self.state = path, [], "none"
        if path and not self._read():
            self.state = "computing"
            self.process = subprocess.Popen([sys.executable, "-m", "simulator.reference", target.id, "--seed",
                                             str(target.seed)], cwd=engine.ROOT, stdout=subprocess.DEVNULL)

    def _read(self):
        try:
            self.samples = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return False
        self.state = "ready"
        return True

    def update(self):
        if self.process and self.process.poll() is not None:
            self.process = None
            if not self._read():
                self.state = "failed"

    def at(self, time):
        """Sample at this time, or None."""
        index = int(time) // SAMPLE_PERIOD - 1
        return self.samples[index] if 0 <= index < len(self.samples) else None

    def stop(self):
        if self.process:
            self.process.terminate()
            self.process.wait()
            self.process = None


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("scenario", help="file name in scenarios/, without .yaml")
    parser.add_argument("--seed", type=int)
    args = parser.parse_args()
    scenario = find_scenario(Path(args.scenario).stem)
    if args.seed is not None:
        scenario = scenario.with_seed(args.seed)
    path = reference_file(scenario, engine.city_fingerprint())
    write(path, compute(scenario))
    print(path)


if __name__ == "__main__":
    main()
