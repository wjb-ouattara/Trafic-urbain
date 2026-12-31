"""What each service of the project says about itself. Nothing here starts, stops or changes a service.

Each reader returns a plain dictionary. An exception means that the service could not be read.
"""
import base64
import http.client
import json
import os
import re
import socket
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import deque
from datetime import datetime, timezone
from pathlib import Path

import pymysql

from prediction.settings import ROOT, settings
from simulator.stream import TOPIC

DATA = ROOT / "data"
PROJECT = "urban-traffic"                    # name written at the top of docker-compose.yml
CONTAINERS = ("kafka", "mysql", "grafana", "airflow", "jenkins")
PROGRAMS = {"simulator": "simulator.server", "prediction": "prediction.live"}
SIMULATOR = os.environ.get("SIMULATOR", "http://localhost:8001").rstrip("/")
ERROR = re.compile(r"\b(ERROR|FATAL|SEVERE|CRITICAL)\b|level=error|\[(error|critical) |^\w*(Error|Exception)\b|"
                   r"STOPPED|does not answer|is unreachable")
COLORS = re.compile(r"\x1b\[[0-9;]*m")
ERRORS_SHOWN, ERROR_AGE = 5, 1800            # lines, seconds
PAGE = 4096


def get_json(url, headers=None, body=None, timeout=3):
    request = urllib.request.Request(url, body and json.dumps(body).encode(),
                                     {**({"Content-Type": "application/json"} if body else {}), **(headers or {})})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.load(response)


def hide_passwords(text):
    for name, value in settings().items():
        if name.endswith("PASSWORD") and value:
            text = text.replace(value, "***")
    return text


# Docker, through its local socket: much lighter than starting the docker command every few seconds

class DockerSocket(http.client.HTTPConnection):
    def __init__(self):
        super().__init__("docker", timeout=5)

    def connect(self):
        self.sock = socket.socket(socket.AF_UNIX)
        self.sock.settimeout(self.timeout)
        self.sock.connect("/var/run/docker.sock")


def docker(path):
    connection = DockerSocket()
    try:
        connection.request("GET", path)
        response = connection.getresponse()
        content = response.read()
        if response.status != 200:
            raise OSError(f"Docker answered {response.status}")
        return content
    finally:
        connection.close()


def container_state(container):
    state, status = container["State"], container["Status"]
    if state == "running":
        return "problem" if "(unhealthy)" in status else "starting" if "health: starting" in status else "running"
    return "problem" if state in ("restarting", "dead") else "stopped"


class Containers:
    """State, memory and processor of the containers. 100 % = one whole core."""

    def __init__(self):
        self.previous = {}           # container -> (time, processor nanoseconds)
        self.ids = {}                # service -> id, running containers only

    def __call__(self):
        label = urllib.parse.quote(json.dumps({"label": [f"com.docker.compose.project={PROJECT}"]}))
        found = {name: {"state": "stopped"} for name in CONTAINERS}
        ids = {}
        for container in json.loads(docker(f"/containers/json?all=1&filters={label}")):
            name = container["Labels"].get("com.docker.compose.service")
            if name not in found or container["Labels"].get("com.docker.compose.oneoff") == "True":
                continue
            found[name] = {"state": container_state(container)}
            if container["State"] == "running":
                ids[name] = container["Id"]
                found[name].update(self.usage(container["Id"]))
        self.ids = ids
        return found

    def usage(self, container):
        stats = json.loads(docker(f"/containers/{container}/stats?stream=false&one-shot=true"))
        memory, spent, now = stats["memory_stats"], stats["cpu_stats"].get("cpu_usage", {}).get("total_usage"), time.monotonic()
        if "usage" not in memory or spent is None:          # it has just stopped
            return {}
        before = self.previous.get(container)
        self.previous[container] = now, spent
        used = memory["usage"] - memory.get("stats", {}).get("inactive_file", 0)       # as "docker stats" does
        return {"memory_mb": round(used / 2 ** 20), "memory_limit_mb": round(memory["limit"] / 2 ** 20),
                "cpu_pct": round((spent - before[1]) / (now - before[0]) / 1e7, 1) if before else None}


def log_lines(content):
    """Docker puts 8 bytes in front of each piece of text: its origin and its length."""
    text = b""
    while len(content) >= 8:
        length = int.from_bytes(content[4:8], "big")
        text += content[8:8 + length]
        content = content[8 + length:]
    return text.decode(errors="replace").splitlines()


def container_errors(ids):
    """The last error lines of each running container, over the last half hour."""
    found = {}
    for name, container in list(ids.items()):
        since = int(time.time()) - ERROR_AGE
        lines = log_lines(docker(f"/containers/{container}/logs?stdout=1&stderr=1&timestamps=1&tail=400&since={since}"))
        errors = []
        for line in lines:
            moment, _, text = line.partition(" ")
            text = COLORS.sub("", text)
            if ERROR.search(text):
                errors.append({"at": moment[:19] + "Z", "text": hide_passwords(text)[:300]})
        found[name] = errors[-ERRORS_SHOWN:]
    return found


# The two Python programs, wherever they were started from

def find_program(module, proc=Path("/proc")):
    for folder in proc.iterdir():
        if folder.name.isdigit():
            try:
                words = (folder / "cmdline").read_bytes().split(b"\0")
            except OSError:              # it has just stopped, or belongs to somebody else
                continue
            if b"python" in words[0] and any(words[i:i + 2] == [b"-m", module.encode()] for i in range(1, len(words))):
                return folder
    return None


class Programs:
    def __init__(self):
        self.previous = {}

    def __call__(self):
        found = {}
        for name, module in PROGRAMS.items():
            folder = find_program(module)
            found[name] = {"state": "stopped"}
            if not folder:
                continue
            try:
                fields = (folder / "stat").read_text().rpartition(")")[2].split()
                memory = int((folder / "statm").read_text().split()[1]) * PAGE
            except OSError:
                continue
            spent, now = (int(fields[11]) + int(fields[12])) / os.sysconf("SC_CLK_TCK"), time.monotonic()
            before = self.previous.get(folder.name)
            self.previous[folder.name] = now, spent
            found[name] = {"state": "running", "memory_mb": round(memory / 2 ** 20),
                           "cpu_pct": round(100 * (spent - before[1]) / (now - before[0]), 1) if before else None,
                           "errors": self.errors(module)}
        return found

    @staticmethod
    def errors(module):
        """Written by demo/module.sh since the start of the program: its lines have no time."""
        try:
            lines = (DATA / "demo" / f"{module}.log").read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            return []
        return [{"at": None, "text": hide_passwords(line)[:300]} for line in lines if ERROR.search(line)][-ERRORS_SHOWN:]


def machine():
    """Memory given to Linux, where everything runs except the 3D view."""
    memory = dict(line.split(":") for line in Path("/proc/meminfo").read_text().splitlines())
    kilobytes = lambda name: int(memory[name].split()[0])
    supplies = [path.read_text().strip() for path in Path("/sys/class/power_supply").glob("A*/online")]
    return {"memory_total_mb": kilobytes("MemTotal") // 1024, "memory_free_mb": kilobytes("MemAvailable") // 1024,
            "on_battery": bool(supplies) and "1" not in supplies}


# Figures

def simulator():
    try:
        return get_json(f"{SIMULATOR}/api/status", timeout=2)
    except urllib.error.URLError as error:
        if isinstance(error.reason, ConnectionRefusedError):
            return None
        raise


class Kafka:
    """How many messages the topic received, and how many the predictions have not read yet."""

    def __init__(self, broker=None):
        self.broker, self.consumer = broker or settings().get("KAFKA", "localhost:9092"), None
        self.history = deque()           # (time, messages received) over the last 15 seconds

    def __call__(self):
        from confluent_kafka import Consumer, TopicPartition
        if not self.consumer:            # it only looks: it never joins the group, so it takes no message away
            self.consumer = Consumer({"bootstrap.servers": self.broker, "group.id": "live-predictions",
                                      "enable.auto.commit": False, "allow.auto.create.topics": False,
                                      "error_cb": lambda error: None, "log_level": 0})
        partition = TopicPartition(TOPIC, 0)
        first, last = self.consumer.get_watermark_offsets(partition, timeout=3)
        read = self.consumer.committed([partition], timeout=3)[0].offset
        now = time.monotonic()
        while self.history and (now - self.history[0][0] > 15 or self.history[0][1] > last):
            self.history.popleft()
        self.history.append((now, last))
        elapsed = now - self.history[0][0]
        return {"messages": last - first, "waiting": last - max(read, first),
                "per_minute": round((last - self.history[0][1]) / elapsed * 60) if elapsed > 1 else None}


def mysql():
    """The latest run: what is stored, and how far the predictions were from the counts."""
    options = settings()
    database = pymysql.connect(host=options.get("MYSQL_HOST", "127.0.0.1"), port=int(options.get("MYSQL_PORT", 3307)),
                               user="traffic", password=options.get("MYSQL_PASSWORD", ""), database="traffic",
                               connect_timeout=3, read_timeout=5)
    try:
        with database.cursor() as cursor:
            cursor.execute("SELECT run, scenario, start_time FROM runs ORDER BY created_at DESC, run DESC LIMIT 1")
            latest = cursor.fetchone()
            if not latest:
                return {"run": None}
            cursor.execute("SELECT COUNT(*) FROM observations WHERE run = %s", latest[:1])
            observations = cursor.fetchone()[0]
            cursor.execute("SELECT COUNT(*), MAX(made_at), COUNT(actual), AVG(ABS(predicted - actual)), "
                           "AVG(IF(actual IS NULL, NULL, ABS(`usual` - actual))) FROM predictions WHERE run = %s", latest[:1])
            predictions, made_at, checked, error, usual_error = cursor.fetchone()
    finally:
        database.close()
    return {"run": latest[0], "scenario": latest[1], "observations": observations, "predictions": predictions,
            "last_clock": None if made_at is None else latest[2] + made_at, "checked": checked,
            "error": error, "usual_error": usual_error}


def remember(name, value):
    """Kept in a file, to show the last known result when the service is stopped."""
    folder = DATA / "control"
    folder.mkdir(parents=True, exist_ok=True)
    temporary = folder / f"{name}.tmp"
    temporary.write_text(json.dumps(value))
    temporary.replace(folder / f"{name}.json")
    return value


def remembered(name):
    try:
        return json.loads((DATA / "control" / f"{name}.json").read_text())
    except (OSError, ValueError):
        return None


class Airflow:
    ADDRESS = "http://localhost:8080"

    def __init__(self):
        self.token = None

    def get(self, path):
        return get_json(f"{self.ADDRESS}/api/v2/{path}", {"Authorization": f"Bearer {self.token}"}, timeout=8)

    def __call__(self):
        """The latest chain and its steps."""
        if not self.token:
            self.token = get_json(f"{self.ADDRESS}/auth/token", body={
                "username": "admin", "password": settings().get("AIRFLOW_ADMIN_PASSWORD", "")}, timeout=8)["access_token"]
        try:
            runs = self.get("dags/improve_model/dagRuns?limit=1&order_by=-run_after")["dag_runs"]
            if not runs:
                return None
            run = runs[0]
            steps = self.get(f"dags/improve_model/dagRuns/{urllib.parse.quote(run['dag_run_id'], safe='')}/taskInstances")
        except urllib.error.HTTPError as error:
            if error.code == 401:              # the token has expired
                self.token = None
            raise
        return remember("airflow", {
            "run": run["dag_run_id"], "state": run["state"], "started": run["start_date"], "ended": run["end_date"],
            "steps": {step["task_id"]: {"state": step["state"], "ended": step["end_date"]}
                      for step in steps["task_instances"]}})


def jenkins():
    login = base64.b64encode(f"admin:{settings().get('JENKINS_ADMIN_PASSWORD', '')}".encode()).decode()
    try:
        build = get_json("http://localhost:8081/job/vue-3d/lastBuild/api/json?tree=number,result,building,timestamp",
                         {"Authorization": f"Basic {login}"})
    except urllib.error.HTTPError as error:
        if error.code == 404:                  # no build yet
            return None
        raise
    ended = datetime.fromtimestamp(build["timestamp"] / 1000, timezone.utc).isoformat()
    return remember("jenkins", {"build": build["number"], "result": None if build["building"] else build["result"], "at": ended})


# Results of the tools that work, then stop

def modified(path):
    return datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).isoformat()


def results():
    found = {"days": len(list((DATA / "dataset").glob("day-*"))), "model": None, "drift": None, "spark": None, "version": None}
    model = DATA / "model" / "model_info.json"
    if model.exists():
        learned = json.loads(model.read_text())["train_days"]
        found["model"] = {"first_day": min(learned), "last_day": max(learned), "at": modified(model)}
    reports = sorted((DATA / "drift").glob("day-*.json"))
    if reports:
        report = json.loads(reports[-1].read_text())
        found["drift"] = {"verdict": report["verdict"], "last_day": report["recent"][-1], "at": modified(reports[-1]),
                          "page": f"/drift/{reports[-1].stem}.html"}
    summaries = sorted((folder for folder in (DATA / "history").glob("*") if folder.is_dir()), key=lambda f: f.stat().st_mtime)
    if summaries:
        days = list(summaries[-1].glob("day=*"))
        found["spark"] = {"days": len(days), "at": modified(max(days, key=lambda day: day.stat().st_mtime)) if days else None}
    log = subprocess.run(["git", "log", "-1", "--format=%h%n%cI%n%s", "--", "versions/*.dvc"], cwd=ROOT,
                         capture_output=True, text=True, timeout=10)
    if log.returncode == 0 and log.stdout:
        commit, moment, title = log.stdout.splitlines()[:3]
        days = re.search(r"(\d+) days", title)
        found["version"] = {"commit": commit, "at": moment, "days": int(days[1]) if days else None}
    return found
