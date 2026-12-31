"""Data versions: a small project in a temporary folder, with the real DVC and the real script."""
import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
DVC = os.environ.get("DVC", str(Path.home() / ".venvs" / "dvc" / "bin" / "dvc"))
KEPT = ("dataset/day-*/*", "model/*.*", "city/*", "training/*")


@pytest.fixture
def project(tmp_path):
    if not Path(DVC).exists():
        pytest.skip("DVC is not installed: see versions/requirements.txt")
    shutil.copytree(ROOT / "versions", tmp_path / "versions")
    for name in (".dvcignore", ".gitattributes"):
        shutil.copy(ROOT / name, tmp_path / name)
    (tmp_path / ".gitignore").write_text("data/\n")
    for name in ("dataset.dvc", "model.dvc", "city.dvc", "training_table.dvc"):       # as before the first version
        path = [line for line in (tmp_path / "versions" / name).read_text().splitlines() if "path:" in line][0].split()[-1]
        (tmp_path / "versions" / name).write_text(f"wdir: ..\nouts:\n- path: {path}\n")
    for command in ("git init -q -b main .", "git config user.name tester", "git config user.email tester@example.invalid",
                    f"{DVC} init -q --force", f"{DVC} remote add -q --local -d backup {tmp_path / 'backup'}"):
        subprocess.run(command.split(), cwd=tmp_path, check=True)
    shutil.copy(ROOT / ".dvcignore", tmp_path / ".dvcignore")
    for folder in ("dataset/day-0001", "model/candidate", "city", "training"):
        (tmp_path / "data" / folder).mkdir(parents=True)
    write(tmp_path, "dataset/day-0001/observations.jsonl", "one")
    write(tmp_path, "city/city.net.xml", "city")
    write(tmp_path, "training/training_table.csv", "table 1")
    write(tmp_path, "model/traffic_model.txt", "model 1")
    write(tmp_path, "model/model_info.json", json.dumps({"train_days": [1, 2, 10], "test_days": [11]}))
    write(tmp_path, "model/candidate/traffic_model.txt", "trial")
    subprocess.run(["git", "add", "-A"], cwd=tmp_path, check=True)
    subprocess.run(["git", "commit", "-qm", "start"], cwd=tmp_path, check=True)
    return tmp_path


def write(project, name, text):
    (project / "data" / name).parent.mkdir(parents=True, exist_ok=True)
    (project / "data" / name).write_text(text)


def manage(project, *arguments, code=0):
    done = subprocess.run(["bash", "versions/manage.sh", *arguments], cwd=project, capture_output=True, text=True)
    assert done.returncode == code, done.stdout + done.stderr
    return done.stdout + done.stderr


def content(project):
    return {str(path): path.read_text() for pattern in KEPT for path in (project / "data").glob(pattern) if path.is_file()}


def second_version(project):
    write(project, "dataset/day-0002/observations.jsonl", "two")
    write(project, "training/training_table.csv", "table 2")
    write(project, "model/traffic_model.txt", "model 2")


def test_go_back_and_return(project):
    assert "1 days, model learned from days 1-10" in manage(project, "save")
    first = content(project)
    second_version(project)
    manage(project, "save")
    second = content(project)
    versions = manage(project, "list").splitlines()
    assert len(versions) == 3                                                # the start of this project counts
    assert "Nothing new" in manage(project, "save")

    manage(project, "back", versions[1].split()[0])
    assert content(project) == first and not (project / "data" / "dataset" / "day-0002").exists()
    assert (project / "data" / "model" / "candidate" / "traffic_model.txt").read_text() == "trial"      # not concerned
    manage(project, "back", "HEAD")
    assert content(project) == second


def test_unsaved_data_are_never_lost(project):
    manage(project, "save")
    second_version(project)
    before = content(project)
    assert "not saved" in manage(project, "back", "HEAD", code=1)
    assert content(project) == before


def test_the_backup_is_enough(project):
    manage(project, "save")
    first = content(project)
    second_version(project)
    manage(project, "save")
    shutil.rmtree(project / ".dvc" / "cache")
    manage(project, "back", "HEAD~1")
    assert content(project) == first


def test_a_locked_file_stops_everything_before_the_first_change(project):
    """As when Airflow, another user, has made the files of the last day."""
    manage(project, "save")
    second_version(project)
    manage(project, "save")
    second, locked = content(project), project / "data" / "dataset" / "day-0002"
    locked.chmod(0o555)
    if os.access(locked, os.W_OK):
        locked.chmod(0o755)
        pytest.skip("this user can write everywhere")
    try:
        assert "nothing has been changed" in manage(project, "back", "HEAD~1", code=1)
    finally:
        locked.chmod(0o755)
    assert content(project) == second


def test_an_interrupted_return_can_be_finished(project):
    manage(project, "save")
    first = content(project)
    second_version(project)
    manage(project, "save")
    (project / ".dvc" / "tmp" / "going_back").touch()
    (project / "data" / "training" / "training_table.csv").unlink()          # the computer stopped in the middle
    assert "interrupted" in manage(project, "save", code=1)
    manage(project, "back", "HEAD~1")
    assert content(project) == first and "Nothing new" not in manage(project, "save")


def test_refusals(project):
    write(project, "dataset/unfinished/run/observations.jsonl", "half")
    assert "being simulated" in manage(project, "save", code=1)
    assert "not a version" in manage(project, "back", "nowhere", code=1)
    assert "manage.sh save" in manage(project, code=1)


def test_no_data_in_git():
    tracked = subprocess.run(["git", "ls-files", "data", ".dvc/cache"], cwd=ROOT, capture_output=True, text=True).stdout
    assert tracked == ""
