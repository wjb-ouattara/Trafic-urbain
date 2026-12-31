"""The control centre, without Docker nor network: what it reads is replaced by examples."""
import json
import time
from types import SimpleNamespace

import pytest

from control import readers, state


@pytest.mark.parametrize("container, expected", [
    ({"State": "running", "Status": "Up 5 hours (healthy)"}, "running"),
    ({"State": "running", "Status": "Up 5 hours"}, "running"),
    ({"State": "running", "Status": "Up 3 seconds (health: starting)"}, "starting"),
    ({"State": "running", "Status": "Up 5 hours (unhealthy)"}, "problem"),
    ({"State": "restarting", "Status": "Restarting (1) 3 seconds ago"}, "problem"),
    ({"State": "exited", "Status": "Exited (143) 12 hours ago"}, "stopped")])
def test_state_of_a_container(container, expected):
    assert readers.container_state(container) == expected


def test_only_errors_are_kept_and_never_a_password(monkeypatch):
    lines = ["2026-12-31T07:00:00.1Z [2026-12-31] INFO [Log] errors=0 all is well",
             "2026-12-31T07:00:01.1Z [2026-12-31] ERROR broker lost, password was s3cret99",
             "2026-12-31T07:00:02.1Z logger=x level=error msg=\"no answer\"",
             "2026-12-31T07:00:03.1Z x | \x1b[31m[error    ]\x1b[0m the step failed"]
    content = b"".join(b"\1\0\0\0" + len(line.encode() + b"\n").to_bytes(4, "big") + line.encode() + b"\n" for line in lines)
    monkeypatch.setattr(readers, "docker", lambda path: content)
    monkeypatch.setattr(readers, "settings", lambda: {"MYSQL_PASSWORD": "s3cret99", "OTHER": "broker"})
    found = readers.container_errors({"kafka": "abc"})["kafka"]
    assert [error["at"] for error in found] == [f"2026-12-31T07:00:0{i}Z" for i in (1, 2, 3)]
    assert found[0]["text"].endswith("ERROR broker lost, password was ***") and "\x1b" not in found[2]["text"]


def test_a_program_is_found_by_its_module(tmp_path):
    for number, command in {"10": b"bash\0demo/module.sh\0run\0simulator.server\0", "11": b"grep\0-m\0simulator.server\0",
                            "12": b".venv/bin/python\0-m\0simulator.server\0", "13": b""}.items():
        (tmp_path / number).mkdir()
        (tmp_path / number / "cmdline").write_bytes(command)
    assert readers.find_program("simulator.server", tmp_path).name == "12"
    assert readers.find_program("prediction.live", tmp_path) is None


def test_the_last_result_survives_the_service(tmp_path, monkeypatch):
    monkeypatch.setattr(readers, "DATA", tmp_path)
    assert readers.remembered("airflow") is None
    readers.remember("airflow", {"state": "success"})
    assert readers.remembered("airflow") == {"state": "success"}


@pytest.fixture
def platform(tmp_path, monkeypatch):
    monkeypatch.setattr(readers, "DATA", tmp_path)
    platform = state.Platform()
    answers = {"containers": {name: {"state": "running"} for name in readers.CONTAINERS}, "errors": {},
               "programs": {name: {"state": "running", "errors": []} for name in readers.PROGRAMS},
               "simulator": {"kafka": "ok"}, "kafka": {"waiting": 3}}
    for name, reading in platform.readings.items():
        reading.function = lambda name=name: answers.get(name)
        reading.read()
    return platform


def fail(text):
    def function():
        raise OSError(text)
    return function


def test_a_service_that_does_not_answer_is_a_problem(platform, monkeypatch):
    assert platform.snapshot()["services"]["kafka"] == {"state": "running", "errors": [], "figures": {"waiting": 3}}
    monkeypatch.setattr(readers, "settings", lambda: {"MYSQL_PASSWORD": "s3cret99"})
    platform.readings["mysql"].function = fail("refused s3cret99")
    platform.readings["mysql"].read()
    services = platform.snapshot()["services"]
    assert services["mysql"]["state"] == "problem" and services["mysql"]["problem"] == "OSError: refused ***"
    assert services["kafka"]["state"] == "running"


def test_without_docker_the_simulator_is_still_seen(platform):
    platform.readings["containers"].function = fail("no socket")
    platform.readings["containers"].read()
    snapshot = platform.snapshot()
    assert snapshot["docker"] is False and snapshot["services"]["kafka"]["state"] == "unknown"
    assert snapshot["services"]["simulator"]["state"] == "running"


def test_simulator_starting_then_hanging(platform):
    reading = platform.readings["simulator"]
    reading.function = lambda: None                    # connection refused
    reading.read()
    assert platform.snapshot()["services"]["simulator"]["state"] == "starting"
    reading.function = fail("timed out")
    reading.read()
    assert platform.snapshot()["services"]["simulator"]["state"] == "problem"


def test_an_old_reading_is_not_shown(platform):
    platform.readings["containers"].at = platform.readings["kafka"].at = time.monotonic() - 60
    kafka = platform.snapshot()["services"]["kafka"]
    assert kafka["state"] == "unknown" and kafka["figures"] is None


def test_nothing_is_read_when_nobody_looks(platform):
    reads = []
    reading = SimpleNamespace(needs=None, period=0, read=lambda: (reads.append(1), platform.closing.set()))
    platform.closing.wait = lambda delay: platform.closing.set()
    platform.follow(reading)
    assert not reads
    platform.closing.clear()
    json.dumps(platform.snapshot())
    platform.follow(reading)
    assert reads == [1]
