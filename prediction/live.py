"""Live predictions: reads the observations from Kafka, writes them and the predictions to MySQL.

    docker compose up -d                                          # Kafka and MySQL
    KAFKA=localhost:9092 PORT=8001 python -m simulator.server     # in one terminal
    python -m prediction.live                                     # in another one

It can be stopped and started again at any time: it continues where it was, without losing or doubling anything.
"""
import json
import os
import time
import warnings

import pymysql
from confluent_kafka import Consumer, KafkaException

from simulator.stream import TOPIC

from .build_table import ROOT
from .forecaster import Forecaster, LiveRun

SCHEMA = ROOT / "database" / "schema.sql"
BATCH, WAIT = 1000, 0.5       # messages at most, seconds at most
INSERT_RUN = "INSERT IGNORE INTO runs (run, scenario, seed, start_time) VALUES (%s, %s, %s, %s)"
INSERT_OBSERVATION = ("INSERT IGNORE INTO observations (run, sensor, measured_at, arrived_at, vehicles, speed_kmh, "
                      "occupancy_pct) VALUES (%s, %s, %s, %s, %s, %s, %s)")
INSERT_PREDICTION = ("INSERT IGNORE INTO predictions (run, sensor, made_at, predicted, `usual`) "
                     "VALUES (%s, %s, %s, %s, %s)")
INSERT_ROAD = "INSERT INTO roads (sensor, name, usual_peak) VALUES (%s, %s, %s)"
SET_ACTUAL = "UPDATE predictions SET actual = %s WHERE run = %s AND sensor = %s AND made_at = %s"


def settings():
    """Environment variables, completed by the .env file."""
    values, file = {}, ROOT / ".env"
    if file.exists():
        for line in file.read_text(encoding="utf-8").splitlines():
            name, separator, value = line.partition("=")
            if separator and not name.lstrip().startswith("#"):
                values[name.strip()] = value.strip()
    return {**values, **os.environ}


def connect_database(options):
    return pymysql.connect(host=options.get("MYSQL_HOST", "127.0.0.1"), port=int(options.get("MYSQL_PORT", 3307)),
                           user="traffic", password=options.get("MYSQL_PASSWORD", ""), database="traffic")


def prepare_database(database, forecaster):
    """Create the tables that do not exist yet, and describe the roads for the dashboard."""
    with database.cursor() as cursor:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")            # "table already exists"
            for statement in SCHEMA.read_text(encoding="utf-8").split(";\n"):
                if statement.strip():
                    cursor.execute(statement)
        cursor.execute("DELETE FROM roads")
        cursor.executemany(INSERT_ROAD, [(sensor, name, forecaster.usual_peak.get(sensor))
                                         for sensor, name in forecaster.names.items()])
    database.commit()


class LivePredictions:
    """Handles batches of messages. Each batch is one transaction: all of it is stored, or nothing."""

    def __init__(self, database, forecaster):
        self.database, self.forecaster = database, forecaster
        self.run, self.live = None, None

    def handle(self, messages):
        observations, predictions, actuals = [], [], []
        with self.database.cursor() as cursor:
            for message in messages:
                if message["type"] == "run":
                    cursor.execute(INSERT_RUN, (message["run"], message["scenario"], message["seed"],
                                                message["start_time"]))
                    if self.live is None:
                        self.run = None            # it may have been ignored until now: look at it again
                elif self.follow(cursor, message["run"]):
                    observations.append((message["run"], message["sensor"], message["measured_at"],
                                         message["arrived_at"], message["vehicles"], message["speed_kmh"],
                                         message["occupancy_pct"]))
                    made, counted = self.live.add(message)
                    predictions += [(self.run, *row) for row in made]
                    actuals += [(actual, self.run, sensor, made_at) for sensor, made_at, actual in counted]
            for query, rows in ((INSERT_OBSERVATION, observations), (INSERT_PREDICTION, predictions),
                                (SET_ACTUAL, actuals)):
                if rows:
                    cursor.executemany(query, rows)
        self.database.commit()
        return len(observations), len(predictions)

    def follow(self, cursor, run):
        """Switch to this run if needed. What was already stored is read again, to continue after an interruption."""
        if run == self.run:
            return self.live is not None
        self.run, self.live = run, None
        cursor.execute("SELECT start_time, scenario FROM runs WHERE run = %s", (run,))
        found = cursor.fetchone()
        if not found:
            print(f"Run {run} ignored: its beginning is no longer in Kafka", flush=True)
            return False
        self.live = LiveRun(self.forecaster, found[0])
        cursor.execute("SELECT sensor, measured_at, arrived_at, vehicles, speed_kmh, occupancy_pct FROM observations "
                       "WHERE run = %s ORDER BY arrived_at", (run,))
        names = [column[0] for column in cursor.description]
        stored = cursor.fetchall()
        for row in stored:
            observation = dict(zip(names, row))
            for name in ("arrived_at", "speed_kmh", "occupancy_pct"):
                observation[name] = None if observation[name] is None else float(observation[name])
            self.live.add(observation)
        print(f"Following {run}: {found[1] or 'free simulation'}, {len(stored)} observations already stored", flush=True)
        return True


def main():
    options = settings()
    forecaster = Forecaster()
    consumer = Consumer({"bootstrap.servers": options.get("KAFKA", "localhost:9092"), "group.id": "live-predictions",
                         "auto.offset.reset": "earliest", "enable.auto.commit": False,
                         "allow.auto.create.topics": True, "log_level": 2,
                         # after a crash, a new start gets the messages again after 10 s instead of 45
                         "session.timeout.ms": 10_000, "heartbeat.interval.ms": 3_000})
    consumer.subscribe([TOPIC])
    live, waiting_since = None, None
    print("Waiting for observations (Ctrl+C to stop)", flush=True)
    try:
        while True:
            messages = consumer.consume(BATCH, WAIT)
            values = [json.loads(message.value()) for message in messages if not message.error()]
            if not values:
                continue
            while True:           # MySQL away: keep the batch and try again, Kafka keeps the rest
                try:
                    if not live:
                        database = connect_database(options)
                        prepare_database(database, forecaster)
                        live = LivePredictions(database, forecaster)
                    observations, predictions = live.handle(values)
                    break
                except (pymysql.err.OperationalError, pymysql.err.InterfaceError) as error:
                    if not waiting_since:
                        print("MySQL does not answer, trying again:", error, flush=True)
                    live, waiting_since = None, waiting_since or time.time()
                    time.sleep(2)
            if waiting_since:
                print(f"MySQL is back after {time.time() - waiting_since:.0f} s", flush=True)
                waiting_since = None
            try:
                consumer.commit(asynchronous=False)   # only now: a batch is read again if the program dies before
            except KafkaException as error:           # at worst a batch is read twice, and MySQL ignores duplicates
                print("Kafka does not answer, trying again:", error.args[0].str(), flush=True)
            if predictions:
                minute = values[-1].get("arrived_at", 0) // 60
                print(f"{predictions} predictions after {minute:.0f} simulated minutes", flush=True)
    except KeyboardInterrupt:
        print("Stopped")
    finally:
        consumer.close()


if __name__ == "__main__":
    main()
