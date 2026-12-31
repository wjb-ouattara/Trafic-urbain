"""From a new day to a new model: bad days are set aside, and a model is replaced only by a better one."""
import json
import re

import numpy as np
import pandas as pd
import pytest

from prediction import release, train
from prediction.build_table import ROOT
from prediction.features import INPUTS
from simulator import check_day, dataset, engine

SENSORS, MINUTES = {"s0", "s1", "s2"}, 60


@pytest.fixture
def days(tmp_path, monkeypatch):
    """An empty dataset, for a city of three sensors."""
    monkeypatch.setattr(dataset, "DATASET_DIR", tmp_path)
    monkeypatch.setattr(engine, "city_fingerprint", lambda: {"city": "here", "sumo": "1"})
    monkeypatch.setattr(check_day, "city_sensors", lambda: SENSORS)
    return tmp_path


def write_day(number, lost=0, vehicles=5, city="here", end="stopped"):
    folder = dataset.day_folder(number)
    folder.mkdir()
    observations = [{"sensor": sensor, "measured_at": minute * 60.0, "arrived_at": minute * 60 + 2.5,
                     "vehicles": 4, "speed_kmh": 30.0, "occupancy_pct": 5.0}
                    for minute in range(1, MINUTES + 1) for sensor in sorted(SENSORS)]
    files = {"observations": observations[lost:],
             "ground_truth": [{"period_end": MINUTES * 60, "mean_vehicles": vehicles}],
             "events": [{"t": 0, "type": "started", "fingerprint": {"city": city, "sumo": "1"}},
                        {"t": MINUTES * 60, "type": end}]}
    for name, rows in files.items():
        (folder / f"{name}.jsonl").write_text("".join(json.dumps(row) + "\n" for row in rows))
    return folder


def run_check(monkeypatch, *arguments):
    monkeypatch.setattr("sys.argv", ["check_day", *arguments])
    check_day.main()


def test_a_good_day_stays(days, monkeypatch, capsys):
    folder = write_day(4, lost=5)
    run_check(monkeypatch, "4")
    assert folder.exists() and not (days / "rejected").exists()
    capsys.readouterr()
    run_check(monkeypatch, "--next")
    assert capsys.readouterr().out == "5\n"


@pytest.mark.parametrize("defect, reason", [({"lost": 20}, "measurements"), ({"vehicles": 900}, "blocked"),
                                            ({"city": "elsewhere"}, "another city"), ({"end": "command"}, "its end")])
def test_a_bad_day_is_set_aside(days, monkeypatch, capsys, defect, reason):
    folder = write_day(4, **defect)
    with pytest.raises(SystemExit, match=reason):
        run_check(monkeypatch, "4")
    assert not folder.exists() and (days / "rejected" / "day-0004" / "events.jsonl").exists()
    run_check(monkeypatch, "--next")
    assert capsys.readouterr().out == "5\n"           # the same number would give the same bad day


def test_a_cut_file_is_refused(days):
    folder = write_day(4)
    text = (folder / "observations.jsonl").read_text()
    (folder / "observations.jsonl").write_text(text[:-20])
    assert "unreadable" in check_day.problems(folder, SENSORS)[0]
    (folder / "observations.jsonl").unlink()
    assert "missing" in check_day.problems(folder, SENSORS)[0]


def test_sensors_of_the_city(small_city):
    net_sensors = check_day.city_sensors()
    assert 0 < len(net_sensors) < len(small_city.getEdges())


def make_table(days=12):
    """Ordinary days, more or less busy, on four roads. The answer follows how busy the day is."""
    rng, rows = np.random.default_rng(3), []
    for day in range(1, days + 1):
        busy = rng.uniform(0.6, 1.4)
        for minute in range(360, 1200, 5):
            counts = busy * (20 + 10 * np.sin(minute / 100)) * np.array([1, 2, 3, 4])
            for road, count in enumerate(counts):
                rows.append({**dict.fromkeys(INPUTS, count), "day": day, "road": str(road), "minute_of_day": minute,
                             "city_vehicles_15min": counts.sum(), train.ANSWER: rng.poisson(count)})
    return pd.DataFrame(rows)


def test_a_day_is_left_out_of_its_own_usual_value():
    table = make_table(days=4)
    full = train.add_usual(table, train.usual_traffic(table, [1, 2, 3]), [1, 2, 3])
    here = full[(full.road == "2") & (full.minute_of_day == 600)].set_index("day")
    count = here[train.ANSWER]
    assert here.usual_next_15min[1] == pytest.approx((count[2] + count[3]) / 2)
    assert here.usual_next_15min[4] == pytest.approx((count[1] + count[2] + count[3]) / 3)


@pytest.fixture
def models(tmp_path):
    """A model in use, trained on the first ten days, and a candidate trained on the twelve days."""
    table = make_table()
    train.train(table[table.day <= 10], tmp_path)
    train.train(table, tmp_path / "candidate")
    return table, tmp_path


def content(folder):
    return {name: (folder / name).read_bytes() for name in release.FILES}


def spoil(folder):
    """Make this model announce far too few vehicles."""
    usual = pd.read_csv(folder / "usual_traffic.csv")
    usual["usual_next_15min"] = 0.0
    usual["usual_city_15min"] = 1e9
    usual.to_csv(folder / "usual_traffic.csv", index=False)


def test_a_worse_model_is_refused(models, monkeypatch):
    table, folder = models
    spoil(folder / "candidate")
    before = content(folder)
    result = release.compare(table, folder)
    assert not result["better"] and result["errors"]["candidate"] > result["errors"]["current"]
    monkeypatch.setattr("sys.argv", ["release", "replace", "--model-dir", str(folder)])
    with pytest.raises(SystemExit) as stop:
        release.main()
    assert stop.value.code == release.REFUSED
    assert content(folder) == before and not (folder / "previous").exists()


def test_the_simple_rule_must_be_beaten_too(models, monkeypatch):
    table, folder = models
    table[train.ANSWER] = table.city_vehicles_15min          # any answer: only the comparison matters
    monkeypatch.setattr(release, "predict", lambda path, lines: lines.assign(
        usual_corrected=lines[train.ANSWER] + 1, model=lines[train.ANSWER] + (2 if path.name == "candidate" else 3)))
    assert release.compare(table, folder)["better"] is False


def test_a_better_model_replaces_the_old_one_which_is_kept(models, monkeypatch):
    table, folder = models
    old, new = content(folder), content(folder / "candidate")
    better_than_the_others(monkeypatch)
    release.compare(table, folder)
    copy = release.os.replace
    monkeypatch.setattr(release.os, "replace", lambda *_: (_ for _ in ()).throw(OSError("computer switched off")))
    with pytest.raises(OSError):
        release.replace(folder)
    monkeypatch.setattr(release.os, "replace", copy)
    assert release.replace(folder) and release.replace(folder)       # after the interruption, then once too many
    assert content(folder) == new
    (previous,) = (folder / "previous").iterdir()
    assert content(previous) == old


def better_than_the_others(monkeypatch):
    monkeypatch.setattr(release, "predict", lambda path, lines: lines.assign(
        usual_corrected=lines[train.ANSWER] + 3, model=lines[train.ANSWER] + (1 if path.name == "candidate" else 2)))


def test_a_model_changed_since_the_comparison_is_protected(models, monkeypatch):
    table, folder = models
    better_than_the_others(monkeypatch)
    release.compare(table, folder)
    spoil(folder)
    before = content(folder)
    with pytest.raises(SystemExit, match="in use has changed"):
        release.replace(folder)
    assert content(folder) == before


def test_only_days_unknown_to_both_models_count(models):
    table, folder = models
    assert release.compare(table, folder)["days"] == [11, 12]
    info = json.loads((folder / "model_info.json").read_text())
    (folder / "model_info.json").write_text(json.dumps({**info, "tune_days": [11]}))
    assert release.compare(table, folder)["days"] == [12]
    (folder / "model_info.json").unlink()
    with pytest.raises(SystemExit, match="unfair"):
        release.compare(table, folder)


def test_airflow_runs_existing_programs_and_stays_on_this_computer():
    chain = (ROOT / "airflow" / "dags" / "improve_model.py").read_text(encoding="utf-8")
    modules = re.findall(r"\{(?:PYTHON|MONITORING)\} (\w+)\.(\w+)", chain)
    assert len(modules) == 9 and all((ROOT / package / f"{name}.py").exists() for package, name in modules)
    compose = (ROOT / "docker-compose.yml").read_text(encoding="utf-8")
    airflow = compose.split("\n  airflow:\n")[1]
    assert "profiles: [airflow]" in airflow and '"127.0.0.1:8080:8080"' in airflow
    assert not re.search(r'^\s*ports: \["\d+:', compose, re.MULTILINE)


def test_airflow_uses_the_sumo_of_the_existing_days():
    from importlib.metadata import version
    pins = dict(re.findall(r"^([\w-]+)==(\S+)$", (ROOT / "airflow" / "requirements.txt").read_text(), re.MULTILINE))
    assert pins["eclipse-sumo"] == pins["libsumo"] == version("eclipse-sumo")
