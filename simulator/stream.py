"""Optional live copy of the observations to Kafka. The simulation never waits for it and never needs it.

One topic, in arrival order, with two kinds of JSON messages:
    {"type": "run", "run": ..., "seed": ..., "scenario": ..., "start_time": ...}      a simulation starts
    {"type": "observation", "run": ..., <the fields of observations.jsonl>}
The ground truth is never sent.
"""
import json

TOPIC = "traffic.observations"


class ObservationStream:
    def __init__(self, broker):
        from confluent_kafka import KafkaException, Producer      # only needed when a broker is used
        self.errors = (BufferError, KafkaException)
        self.run, self.reachable, self.lost = None, True, 0
        self.producer = Producer({"bootstrap.servers": broker, "enable.idempotence": True, "linger.ms": 50,
                                  "message.timeout.ms": 120_000, "error_cb": self._on_error, "log_level": 2})

    def _on_error(self, error):
        if self.reachable:
            print("Kafka is unreachable, the simulation goes on without it:", error.str(), flush=True)
        self.reachable = False

    def _on_delivery(self, error, message):
        if error:
            if not self.lost:
                print("Observations are no longer reaching Kafka; the files are still complete", flush=True)
            self.lost += 1
        else:
            self.reachable, self.lost = True, 0

    def _send(self, message):
        try:
            self.producer.produce(TOPIC, json.dumps(message).encode(), on_delivery=self._on_delivery)
        except self.errors:           # queue full: the broker has been away for a long time
            self.lost += 1
        self.producer.poll(0)

    def start_run(self, run, seed, info):
        self.run = run
        self._send({"type": "run", "run": run, "seed": seed, "scenario": info.get("scenario"),
                    "start_time": info.get("start_time", 0)})

    def send_observation(self, observation):
        self._send({"type": "observation", "run": self.run, **observation})

    def close(self):
        self.producer.flush(15)
