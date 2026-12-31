"""Optional live copy of the observations to Kafka. The simulation never waits for it and never needs it.

One topic, in arrival order, with two kinds of JSON messages:
    {"type": "run", "run": ..., "seed": ..., "scenario": ..., "start_time": ...}      a simulation starts
    {"type": "observation", "run": ..., <the fields of observations.jsonl>}
The ground truth is never sent.

Nothing is lost when Kafka is away: the messages wait in memory and leave, in order, when it is back. If the simulator stops
or crashes before that, the PENDING file stays in the folder of the run, and the next start sends its observations.jsonl
again. Kafka may then hold a measurement twice: whoever reads it must ignore the second one, as prediction.live does.
"""
import json
from functools import partial
from pathlib import Path

TOPIC = "traffic.observations"
PENDING = "kafka_pending"           # empty file: Kafka has not confirmed all the messages of this run
LONGEST_QUEUE = 1_000_000           # messages kept in memory: more than 6 hours at speed x10


class ObservationStream:
    def __init__(self, broker, runs_dir):
        from confluent_kafka import KafkaException, Producer      # only needed when a broker is used
        self.errors = (BufferError, KafkaException)
        self.run, self.reachable = None, True
        self.folders, self.incomplete = {}, set()       # run -> folder; runs with a message that Kafka did not take
        self.producer = Producer({"bootstrap.servers": broker, "enable.idempotence": True, "linger.ms": 50,
                                  "message.timeout.ms": 0,           # 0 = wait for Kafka as long as needed
                                  "queue.buffering.max.messages": LONGEST_QUEUE,
                                  "error_cb": self._on_error, "log_level": 2})
        for marker in sorted(Path(runs_dir).glob(f"*/{PENDING}")):
            self._send_again(marker.parent)

    def _on_error(self, error):
        if self.reachable:
            print("Kafka is unreachable, the simulation goes on and its measurements wait:", error.str(), flush=True)
        self.reachable = False

    def _on_delivery(self, run, error, message):
        if error:
            self.incomplete.add(run)
        else:
            if not self.reachable:
                print("Kafka is back, the waiting measurements are leaving", flush=True)
            self.reachable = True

    def _send(self, message):
        run = message["run"]
        try:
            self.producer.produce(TOPIC, json.dumps(message).encode(), on_delivery=partial(self._on_delivery, run))
        except self.errors as error:  # queue full, or brand-new Kafka without the topic: sent again at the next start
            if run not in self.incomplete:
                print(f"Kafka will only have all of {run} after the next start:", error, flush=True)
            self.incomplete.add(run)
        self.producer.poll(0)

    def _send_again(self, folder):
        """A run that ended before Kafka had everything, read from its files."""
        try:
            with open(folder / "events.jsonl", encoding="utf-8") as lines:
                started = json.loads(next(lines))
            self.start_run(folder, started["seed"], started)
            count = 0
            with open(folder / "observations.jsonl", encoding="utf-8") as lines:
                for line in lines:
                    if line.endswith("\n"):          # a crash can cut the last line
                        self.send_observation(json.loads(line))
                        count += 1
            print(f"Sending {folder.name} to Kafka again: {count} measurements", flush=True)
        except (OSError, StopIteration, ValueError, KeyError) as error:
            self.incomplete.add(folder.name)
            print(f"{folder.name} cannot be sent again: {error!r}", flush=True)

    @property
    def waiting(self):
        """Messages that Kafka has not confirmed yet."""
        self.producer.poll(0)         # hears about Kafka even during a pause, when nothing is sent
        return len(self.producer)

    def start_run(self, folder, seed, info):
        self.run = folder.name
        self.folders[self.run] = folder
        (folder / PENDING).touch()
        self._send({"type": "run", "run": self.run, "seed": seed, "scenario": info.get("scenario"),
                    "start_time": info.get("start_time", 0)})

    def send_observation(self, observation):
        self._send({"type": "observation", "run": self.run, **observation})

    def close(self):
        """To call once the files are closed. What Kafka did not confirm is left for the next start."""
        self.producer.flush(5)
        self.producer.purge()         # each message still waiting is reported to _on_delivery as an error
        self.producer.flush(5)
        for run, folder in self.folders.items():
            if run not in self.incomplete:
                (folder / PENDING).unlink(missing_ok=True)
        if self.incomplete:
            print("Kafka did not receive everything: the rest will be sent at the next start", flush=True)
