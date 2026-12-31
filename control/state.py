"""Keeps the latest reading of every service. Each reader has its own thread: a service that hangs never freezes the others."""
import threading
import time

from . import readers
from .actions import Actions

AWAKE = 20                   # seconds without anybody looking before the readings stop
UNKNOWN = {"state": "unknown"}


class Reading:
    def __init__(self, function, period, needs=None, patience=0):
        self.function, self.period, self.needs = function, period, needs       # needs: the container it talks to
        self.patience, self.failures = patience, 0        # failures in a row that are not worth a word
        self.value, self.problem, self.at = None, None, None

    def read(self):
        try:
            self.value, self.problem, self.failures = self.function(), None, 0
        except Exception as error:           # whatever happens to a service, the page must be able to say it
            self.failures += 1
            if self.failures > self.patience:
                self.value, self.problem = None, readers.hide_passwords(f"{type(error).__name__}: {error}")[:300]
        self.at = time.monotonic()

    def forget(self):
        self.value, self.problem, self.at = None, None, time.monotonic()

    @property
    def fresh(self):
        return self.at is not None and time.monotonic() - self.at < 3 * self.period + 10


class Platform:
    def __init__(self):
        containers, airflow = readers.Containers(), readers.Airflow()
        self.actions = Actions(airflow)
        self.readings = {
            "containers": Reading(containers, 3),
            "errors": Reading(lambda: readers.container_errors(containers.ids), 10),
            "programs": Reading(readers.Programs(), 2),
            "machine": Reading(readers.machine, 5),
            "simulator": Reading(readers.simulator, 2),
            "kafka": Reading(readers.Kafka(), 3, "kafka"),
            "mysql": Reading(readers.mysql, 5, "mysql"),
            "airflow": Reading(airflow, 5, "airflow", patience=3),      # very slow during its first minute
            "jenkins": Reading(readers.jenkins, 15, "jenkins"),
            "results": Reading(readers.results, 15),
        }
        self.known = {name: readers.remembered(name) for name in ("airflow", "jenkins")}
        self.looked_at, self.closing = 0.0, threading.Event()

    def start(self):
        for reading in self.readings.values():
            threading.Thread(target=self.follow, args=(reading,), daemon=True).start()

    def follow(self, reading):
        while not self.closing.is_set():
            if time.monotonic() - self.looked_at > AWAKE:
                self.closing.wait(0.5)
                continue
            if reading.needs and self.container(reading.needs)["state"] != "running":
                reading.forget()             # stopped or still starting: nothing to ask, and not an error
                self.closing.wait(1)
                continue
            reading.read()
            self.closing.wait(reading.period)

    def container(self, name):
        reading = self.readings["containers"]
        return (reading.value or {}).get(name, UNKNOWN) if reading.fresh else UNKNOWN

    def snapshot(self):
        """Only from memory: the page must have its answer even while the disk is busy."""
        self.looked_at = time.monotonic()
        value = {name: reading.value if reading.fresh else None for name, reading in self.readings.items()}
        docker, programs = self.readings["containers"], value["programs"] or {}
        services = {}
        for name in readers.CONTAINERS:
            services[name] = {**self.container(name), "errors": (value["errors"] or {}).get(name, [])}
        for name in readers.PROGRAMS:
            services[name] = {"errors": [], **programs.get(name, UNKNOWN)}
        for name in ("simulator", "kafka", "mysql", "airflow", "jenkins"):
            reading, service = self.readings[name], services[name]
            service["figures"] = value[name]
            if reading.fresh and reading.problem and service["state"] == "running":      # there, but it does not answer
                service.update(state="problem", problem=reading.problem)
        simulator = services["simulator"]
        if value["simulator"]:               # it answers, even started from somewhere else
            simulator["state"] = "running"
        elif simulator["state"] == "running":
            simulator["state"] = "problem" if simulator.get("problem") else "starting"
        for name in ("airflow", "jenkins"):  # the last known result, even when it is stopped
            self.known[name] = value[name] or self.known[name]
            services[name]["figures"] = self.known[name]
        return {"docker": None if not docker.fresh else docker.value is not None, "machine": value["machine"],
                "services": services, "results": value["results"], "simulator_address": readers.SIMULATOR,
                "job": self.actions.job}

    def busy(self):
        """Something runs that a sleeping computer would freeze."""
        services = self.snapshot()["services"]
        airflow = services["airflow"]
        chain = airflow["state"] == "running" and (airflow["figures"] or {}).get("state") in ("running", "queued")
        return self.actions.running or services["simulator"]["state"] == "running" or chain
