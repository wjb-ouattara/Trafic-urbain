"""The control centre, without Docker nor network: what it reads is replaced by examples."""
import json
import threading
import time
from types import SimpleNamespace

import pytest

from control import actions as acting
from control import readers, server, state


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


def test_a_slow_service_is_given_some_time():
    reading = state.Reading(lambda: {"state": "running"}, 5, patience=2)
    reading.read()
    reading.function = fail("timed out")
    for _ in range(2):
        reading.read()
        assert reading.value and not reading.problem
    reading.read()
    assert reading.value is None and "timed out" in reading.problem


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


def test_the_page_gets_its_answer_without_the_disk(platform, monkeypatch):
    platform.readings["airflow"].value = {"state": "success"}
    platform.snapshot()
    monkeypatch.setattr(readers, "DATA", None)
    platform.readings["airflow"].forget()                 # stopped: its last result stays
    assert platform.snapshot()["services"]["airflow"]["figures"] == {"state": "success"}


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


# Actions

@pytest.fixture
def actions(tmp_path, monkeypatch):
    """Every command is noted instead of being run."""
    monkeypatch.setattr(readers, "DATA", tmp_path)
    done = []
    monkeypatch.setattr(acting, "start_docker", lambda: done.append("docker"))
    monkeypatch.setattr(acting, "start", lambda name: done.append(f"start {name}"))
    monkeypatch.setattr(acting, "stop", lambda name: done.append(f"stop {name}"))
    monkeypatch.setattr(acting, "open_view", lambda: done.append("view"))
    monkeypatch.setattr(acting, "run", lambda command, timeout: done.append(" ".join(command)) or "said")
    monkeypatch.setattr(acting, "start_chain", lambda airflow: done.append("chain"))
    chain = {"state": "success"}
    actions = acting.Actions(lambda: chain, awake=lambda: None)
    actions.done, actions.chain = done, chain
    return actions


def play(actions, action, service=None):
    actions.done.clear()
    actions.launch(action, service).join(5)
    return actions.done


def test_each_action_does_its_steps_in_order(actions):
    assert play(actions, "restart", "kafka") == ["docker", "stop kafka", "start kafka"]
    assert play(actions, "stop", "simulator") == ["stop simulator"]
    assert play(actions, "mode_demo") == ["docker", "stop airflow", "stop jenkins", "start kafka", "start mysql", "start grafana",
                                          "start simulator", "start prediction", "view"]
    assert play(actions, "mode_training") == ["docker", "stop simulator", "stop prediction", "start airflow", "chain"]
    assert play(actions, "save_version") == ["bash versions/manage.sh save"]
    assert actions.job["state"] == "success" and actions.job["message"] == "said" and actions.job["id"] == 5
    written = [json.loads(line) for line in (readers.DATA / "control" / "actions.jsonl").read_text().splitlines()]
    assert [line["action"] for line in written][-1] == "save_version" and len(written) == 5


@pytest.mark.parametrize("action, service", [("start", None), ("start", "docker"), ("stop", "control"), ("rm", "kafka"), ("mode_demo", "kafka"),
                                             ("save_version; ls", None), ("start", "kafka; ls")])
def test_nothing_outside_the_list(actions, action, service):
    with pytest.raises(ValueError):
        actions.launch(action, service)
    assert actions.job is None and not actions.done


@pytest.mark.parametrize("action, service", [("stop", "airflow"), ("restart", "airflow"), ("mode_demo", None), ("stop_all", None),
                                             ("run_spark", None), ("save_version", None)])
def test_a_chain_is_never_interrupted(actions, action, service):
    actions.chain["state"] = "running"
    assert play(actions, action, service) == []
    assert actions.job["state"] == "failed" and "chaîne" in actions.job["message"]


def test_an_airflow_that_does_not_answer_can_be_stopped(actions):
    actions.airflow = fail("no answer")
    assert play(actions, "restart", "airflow") == ["docker", "stop airflow", "start airflow"]


def test_a_failure_stops_the_action_and_is_explained(actions, monkeypatch):
    monkeypatch.setattr(readers, "settings", lambda: {"MYSQL_PASSWORD": "s3cret99"})
    monkeypatch.setattr(acting, "start", lambda name: (_ for _ in ()).throw(acting.ActionError(f"{name}: refused s3cret99")))
    assert play(actions, "mode_demo") == ["docker", "stop airflow", "stop jenkins"]
    assert (actions.job["state"], actions.job["step"], actions.job["message"]) == ("failed", 4, "kafka: refused ***")


def test_one_action_at_a_time(actions, monkeypatch):
    wait = threading.Event()
    monkeypatch.setattr(acting, "stop", lambda name: wait.wait(5))
    thread = actions.launch("stop", "kafka")
    with pytest.raises(acting.Busy):
        actions.launch("start", "mysql")
    wait.set()
    thread.join(5)
    assert actions.job["service"] == "kafka" and actions.job["state"] == "success"


def test_a_failed_command_gives_its_last_words(monkeypatch):
    with pytest.raises(acting.ActionError, match="no space left"):
        acting.run(["bash", "-c", "echo no space left >&2; exit 3"], 10)
    with pytest.raises(acting.ActionError, match="introuvable"):
        acting.run(["not-a-program"], 10)


def test_only_the_page_itself_can_act(actions, monkeypatch):
    server.app.state.platform = SimpleNamespace(actions=actions)

    def ask(origin, action="stop", service="kafka", host="localhost:8002"):
        request = SimpleNamespace(headers={"host": host, **({"origin": origin} if origin else {})})
        try:
            server.post_action(server.Action(action=action, service=service), request)
        except server.HTTPException as error:
            return error.status_code
        time.sleep(0.05)
        return 202
    assert ask("http://localhost:8002") == 202
    assert [ask(origin) for origin in ("https://example.org", "http://localhost:3000", "null", None)] == [403] * 4
    assert ask("http://localhost:8002", service="other") == 400


def test_the_computer_stays_awake_only_when_something_runs(platform):
    assert platform.busy()                             # the simulator answers
    platform.readings["simulator"].function = lambda: None
    platform.readings["programs"].function = lambda: {}
    platform.readings["simulator"].read(), platform.readings["programs"].read()
    assert not platform.busy()
    platform.readings["airflow"].value = {"state": "running"}
    assert platform.busy()
