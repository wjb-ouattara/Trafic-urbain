"""What the page may start, stop or launch: a closed list, one action at a time, each made of a few steps.

The commands are those of start_demo.bat and of the README: whatever is started here can be stopped there, and the reverse.
"""
import json
import os
import shutil
import subprocess
import threading
import time
from datetime import datetime, timezone
from functools import partial
from urllib.parse import urlsplit

from . import readers

SERVICES = {**dict.fromkeys(readers.CONTAINERS, "container"), **dict.fromkeys(readers.PROGRAMS, "program")}
VERBS = ("start", "stop", "restart")
KAFKA = "localhost:9092"
OUTPUT_KEPT = 1200           # characters of the last message of a failed command


class ActionError(Exception):
    """Its text is in French: it is shown on the page."""


class Busy(Exception):
    pass


def run(command, timeout, **options):
    """Runs a fixed command from the project folder, never through a shell. Returns what it wrote."""
    try:
        done = subprocess.run(command, cwd=readers.ROOT, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, timeout=timeout, **options)
    except FileNotFoundError:
        raise ActionError(f"Le programme {command[0]} est introuvable.")
    except subprocess.TimeoutExpired:
        raise ActionError(f"Pas de réponse après {timeout // 60} minutes.")
    text = readers.COLORS.sub("", done.stdout.decode("utf-8", errors="replace")).strip()
    if done.returncode:
        raise ActionError(readers.hide_passwords(text)[-OUTPUT_KEPT:] or f"La commande a échoué (code {done.returncode}).")
    return text


def powershell(script, timeout):
    return run(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", script], timeout)


def compose(*arguments, timeout=240):
    # The Docker of Windows, as in start_demo.bat: with the one of WSL, the folders have other names, and the containers
    # would be created again each time one replaces the other.
    return run([shutil.which("docker.exe") or "docker", "compose", *arguments], timeout)


def docker_answers():
    try:
        readers.docker("/_ping")
        return True
    except OSError:
        return False


def start_docker():
    if docker_answers():
        return
    if not shutil.which("powershell.exe"):
        raise ActionError("Docker est arrêté.")
    run(["powershell.exe", "-NoProfile", "-Command", "docker desktop start --timeout 180"], 200)
    wait_until(docker_answers, 60, "Docker Desktop ne répond pas.")


def wait_until(check, limit, problem):
    end = time.monotonic() + limit
    while not check():
        if time.monotonic() > end:
            raise ActionError(problem)
        time.sleep(0.5)


def start_container(name):
    if name == "jenkins":            # with its Windows agent
        return powershell("jenkins\\start.ps1", 420)
    compose("--profile", name, "up", "-d", "--wait", "--wait-timeout", "200", name)


def stop_container(name):
    if not docker_answers():         # nothing can be running
        return
    if name == "jenkins":
        return powershell("jenkins\\stop.ps1", 120)
    compose("stop", name, timeout=120)


def simulator_answers():
    try:
        return readers.simulator() is not None
    except (OSError, ValueError):
        return False


def start_program(name):
    """Without a window. demo/module.sh writes its number and its messages in data/demo/, and gives the simulator its settings."""
    module = readers.PROGRAMS[name]
    if readers.find_program(module):
        return
    if name == "simulator" and simulator_answers():
        raise ActionError("Un autre simulateur répond déjà à cette adresse.")
    log = readers.DATA / "demo" / f"{module}.log"
    log.unlink(missing_ok=True)
    port = str(urlsplit(readers.SIMULATOR).port or 80)
    # a session of its own: it goes on when the control centre stops
    started = subprocess.Popen(["bash", "demo/module.sh", "run", module], cwd=readers.ROOT, start_new_session=True,
                               env={**os.environ, "PORT": port, "KAFKA": KAFKA}, stdin=subprocess.DEVNULL,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def ready():
        if started.poll() is not None:
            text = log.read_text(encoding="utf-8", errors="replace") if log.exists() else ""
            raise ActionError(readers.hide_passwords(text).strip()[-OUTPUT_KEPT:] or "Le programme s'est arrêté tout de suite.")
        if name == "simulator":
            return simulator_answers()
        return log.exists() and "Waiting for observations" in log.read_text(encoding="utf-8", errors="replace")

    wait_until(ready, 120, "Le programme ne répond pas après 2 minutes.")


def stop_program(name):
    module = readers.PROGRAMS[name]
    run(["bash", "demo/module.sh", "stop", module], 60)
    if readers.find_program(module):
        raise ActionError("Ce programme a été lancé à la main dans un terminal : arrête-le là-bas avec Ctrl+C.")


def start(name):
    return (start_container if SERVICES[name] == "container" else start_program)(name)


def stop(name):
    return (stop_container if SERVICES[name] == "container" else stop_program)(name)


def chain_running(airflow):
    """An Airflow that is stopped, or that does not answer, runs nothing that can be protected."""
    try:
        chain = airflow()
    except Exception:
        return False
    return bool(chain) and chain["state"] in ("running", "queued")


def refuse_during_chain(airflow):
    if chain_running(airflow):
        raise ActionError("Une chaîne d'Airflow est en cours : attends sa fin.")


def start_chain(airflow):
    refuse_during_chain(airflow)
    if not airflow.token:
        airflow()
    readers.get_json(f"{airflow.ADDRESS}/api/v2/dags/improve_model/dagRuns", {"Authorization": f"Bearer {airflow.token}"},
                     {"logical_date": None}, timeout=20)
    airflow()                        # the page then shows the new chain at once


def open_view():
    powershell("demo\\view.ps1", 60)


def keep_awake():
    """The computer sleeps after a few minutes without mouse nor keyboard. Stops by itself when nothing runs any more."""
    if shutil.which("powershell.exe"):
        subprocess.Popen(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-WindowStyle", "Hidden", "-File",
                          "demo\\awake.ps1"], cwd=readers.ROOT, start_new_session=True, stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def steps_of(action, service, airflow):
    """The steps of an action: (what, on which service, function). ValueError when it is not in the list."""
    docker = ("docker", None, start_docker)
    begin = lambda name: ("start", name, partial(start, name))
    end = lambda name: ("stop", name, partial(stop, name))
    no_chain = ("check", "airflow", partial(refuse_during_chain, airflow))
    if action in VERBS:
        if service not in SERVICES:
            raise ValueError("unknown service")
        needed = [docker] if SERVICES[service] == "container" and action != "stop" else []
        protected = [no_chain] if service == "airflow" and action != "start" else []
        return protected + needed + [step(service) for step in {"start": [begin], "stop": [end], "restart": [end, begin]}[action]]
    if service is not None:
        raise ValueError("no service expected")
    chain = ("chain", None, partial(start_chain, airflow))
    lists = {
        "open_view": [("view", None, open_view)],
        # the memory is not large enough for everything: each mode stops what the other one needs
        "mode_demo": [no_chain, docker, end("airflow"), end("jenkins"), begin("kafka"), begin("mysql"), begin("grafana"),
                      begin("simulator"), begin("prediction"), ("view", None, open_view)],
        "mode_training": [docker, end("simulator"), end("prediction"), begin("airflow"), chain],
        "stop_all": [no_chain, end("simulator"), end("prediction"), end("grafana"), end("kafka"), end("mysql"), end("airflow"),
                     end("jenkins")],
        "start_chain": [docker, begin("airflow"), chain],
        "run_spark": [no_chain, docker, begin("mysql"), ("spark", None, partial(compose, "run", "--rm", "-T", "spark", timeout=900))],
        "save_version": [no_chain, ("version", None, partial(run, ["bash", "versions/manage.sh", "save"], 900))],
    }
    if action not in lists:
        raise ValueError("unknown action")
    return lists[action]


class Actions:
    """Runs one action at a time, in its own thread. The page follows it in /api/state."""

    def __init__(self, airflow, awake=keep_awake):
        self.airflow, self.awake = airflow, awake
        self.lock, self.job = threading.Lock(), None

    @property
    def running(self):
        return self.job is not None and self.job["state"] == "running"

    def launch(self, action, service=None):
        steps = steps_of(action, service, self.airflow)
        with self.lock:
            if self.running:
                raise Busy
            number = self.job["id"] + 1 if self.job else 1
            self.job = {"id": number, "action": action, "service": service, "state": "running", "message": None, "step": 0,
                        "steps": [{"what": what, "service": name} for what, name, _ in steps],
                        "started": datetime.now(timezone.utc).isoformat(), "ended": None}
        thread = threading.Thread(target=self.follow, args=(self.job, steps), daemon=True)
        thread.start()
        return thread

    def follow(self, job, steps):
        try:
            self.awake()
            message = None
            for job["step"], (_, _, function) in enumerate(steps):
                message = function()
            # the save says whether there was something new; the other commands only write technical lines
            job["message"] = message if job["action"] == "save_version" else None
            result = "success"
        except Exception as error:           # shown on the page, whatever it is
            text = str(error) if isinstance(error, ActionError) else f"{type(error).__name__}: {error}"
            job["message"], result = readers.hide_passwords(text), "failed"
        job["ended"] = datetime.now(timezone.utc).isoformat()
        job["state"] = result
        self.write(job)

    @staticmethod
    def write(job):
        """data/control/actions.jsonl: who looks for a cause later finds what was asked, and when."""
        folder = readers.DATA / "control"
        folder.mkdir(parents=True, exist_ok=True)
        with open(folder / "actions.jsonl", "a", encoding="utf-8") as file:
            file.write(json.dumps({name: job[name] for name in ("started", "ended", "action", "service", "state", "message")},
                                  ensure_ascii=False) + "\n")
