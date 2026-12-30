"""The Spark summary, on small invented days, compared with values worked out by hand and with plain Python."""
import json
import random
import shutil
import subprocess

import pytest

from analysis import check_history
from prediction.build_table import ROOT

IMAGE = "urban-traffic-spark:4.3.0"
START = 6 * 3600


def write_day(dataset, day, vehicles, minutes=40, lost=(), city="here"):
    """Sensor "a" counts the same number every minute, "b" never sees anyone."""
    rng, folder = random.Random(day), dataset / f"day-{day:04d}"
    folder.mkdir(parents=True)
    (folder / "events.jsonl").write_text(json.dumps(
        {"t": 0, "type": "started", "start_time": START, "fingerprint": {"city": city, "sumo": "1"}}) + "\n")
    rows = [{"sensor": sensor, "measured_at": minute * 60.0, "arrived_at": minute * 60.0 + rng.randint(1, 90),
             "vehicles": count, "speed_kmh": 30.0 + day if count else None, "occupancy_pct": 1.0}
            for minute in range(1, minutes + 1) for sensor, count in (("a", vehicles), ("b", 0))
            if (sensor, minute) not in lost]
    (folder / "observations.jsonl").write_text("".join(json.dumps(row) + "\n" for row in rows))


def test_plain_python_summary(tmp_path):
    write_day(tmp_path, 1, vehicles=2, lost={("a", 3)})
    write_day(tmp_path, 2, vehicles=4, lost={("a", minute) for minute in range(1, 6)})        # 10 minutes out of 15
    write_day(tmp_path / "rejected", 3, vehicles=1000)
    profile, sensors = check_history.summary(tmp_path)
    assert profile["a", 360] == pytest.approx((1, 30, 30, 30, 31))              # day 2 is not trusted there
    assert profile["a", 375] == pytest.approx((2, 45, 33, 57, (31 * 2 + 32 * 4) / 6))
    assert profile["b", 375] == (2, 0, 0, 0, None)
    assert ("a", 390) not in profile                                          # only 10 minutes left at the end
    assert sensors["a"][:3] == (2, 60, 54) and sensors["b"][:3] == (2, 60, 60)


def spark(folder, output):
    """Run the image as the real command does, without the database."""
    return subprocess.run(
        ["docker", "run", "--rm", "--user", "0", "-e", "PYTHONDONTWRITEBYTECODE=1",
         "-v", f"{ROOT / 'analysis'}:/project/analysis:ro", "-v", f"{folder}:/trial", IMAGE,
         "--dataset", "/trial/dataset", "--history", "/trial/history", "--json", f"/trial/{output}"],
        capture_output=True, text=True, timeout=150)


@pytest.fixture
def trial(tmp_path):
    if not shutil.which("docker") or subprocess.run(["docker", "image", "inspect", IMAGE], capture_output=True).returncode:
        pytest.skip("the Spark image is not there: docker compose --profile spark build spark")
    yield tmp_path
    subprocess.run(["docker", "run", "--rm", "--user", "0", "--entrypoint", "sh", "-v", f"{tmp_path}:/trial", IMAGE,
                    "-c", "rm -rf /trial/*"], capture_output=True)            # written by root in the container


def same_as_python(folder, output):
    tables = json.loads((folder / output).read_text())
    profile, sensors = check_history.summary(folder / "dataset")
    assert check_history.differences(profile, {(row[0], row[1]): row[2:] for row in tables["history_profile"]}) == []
    assert check_history.differences(sensors, {row[0]: row[1:] for row in tables["history_sensors"]}) == []


def test_spark_gives_the_same_summary_and_adds_new_days(trial):
    dataset = trial / "dataset"
    write_day(dataset, 1, vehicles=2, lost={("a", 3)})
    write_day(dataset, 2, vehicles=4, lost={("a", minute) for minute in range(1, 6)})
    first = spark(trial, "first.json")
    assert "2 days, 2 converted" in first.stdout, first.stderr[-2000:]
    same_as_python(trial, "first.json")

    write_day(dataset, 3, vehicles=9)
    second = spark(trial, "second.json")
    assert "3 days, 1 converted" in second.stdout, second.stderr[-2000:]
    same_as_python(trial, "second.json")

    shutil.rmtree(dataset / "day-0001")                  # a day taken away no longer counts
    third = spark(trial, "third.json")
    assert "2 days, 0 converted" in third.stdout, third.stderr[-2000:]
    same_as_python(trial, "third.json")


def test_spark_refuses_a_cut_file_and_mixed_cities(trial):
    dataset = trial / "dataset"
    write_day(dataset, 1, vehicles=2)
    file = dataset / "day-0001" / "observations.jsonl"
    file.write_text(file.read_text()[:-20])
    cut = spark(trial, "cut.json")
    assert cut.returncode != 0 and "MALFORMED_RECORD" in cut.stderr
    assert not (trial / "cut.json").exists() and not list((trial / "history").rglob("day=*"))
    write_day(dataset, 2, vehicles=2, city="elsewhere")
    assert "different cities" in spark(trial, "mixed.json").stderr
