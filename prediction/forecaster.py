"""Live predictions for one run, without any network: messages in, predictions out."""
import csv
from pathlib import Path

import lightgbm as lgb
import numpy as np
import sumolib

from .build_table import CITY_DIR, EVERY, FIRST_MINUTE, ROOT, nearest_sensors
from .features import SensorHistory

MODEL_DIR = ROOT / "data" / "model"
LONGEST_RUN = 48 * 60          # minutes kept in memory
SETTLE = (20, 25)              # minutes after a prediction when the real count is computed, then corrected: some
                               # measurements arrive up to 8 minutes late


class Forecaster:
    """The trained model, and what it needs to know about the city."""

    def __init__(self, model_dir=MODEL_DIR, city_dir=CITY_DIR):
        for name in ("traffic_model.txt", "usual_traffic.csv"):
            if not (Path(model_dir) / name).exists():
                raise SystemExit(f"{Path(model_dir) / name} is missing: train the model with prediction/train_model.ipynb")
        # text rather than file name: LightGBM cannot open every path
        self.model = lgb.Booster(model_str=(Path(model_dir) / "traffic_model.txt").read_text())
        loops = sumolib.xml.parse(str(Path(city_dir) / "sensors.add.xml"), "inductionLoop")
        self.sensors = sorted({loop.id.split("|", 1)[1].rsplit("_", 1)[0] for loop in loops})
        net = sumolib.net.readNet(str(Path(city_dir) / "city.net.xml"))
        self.upstream, self.downstream = (nearest_sensors(net, self.sensors, step)
                                          for step in ("getIncoming", "getOutgoing"))
        column = {sensor: i for i, sensor in enumerate(self.sensors)}
        self.usual, self.usual_city = {}, {}       # minute of the day -> per sensor (NaN = quiet road), whole city
        with open(Path(model_dir) / "usual_traffic.csv", encoding="utf-8") as lines:
            for row in csv.DictReader(lines):
                if row["road"] not in column:
                    raise SystemExit("The model was trained with other sensors: build the table and train it again")
                minute = round(float(row["minute_of_day"]))
                self.usual.setdefault(minute, np.full(len(self.sensors), np.nan))[column[row["road"]]] = \
                    float(row["usual_next_15min"])
                self.usual_city[minute] = float(row["usual_city_15min"])

    def predict(self, history, minute):
        """{sensor: (predicted, usual)}; empty at a time of day the model has never seen."""
        now = history.start_time // 60 + minute
        if now not in self.usual:
            return {}
        inputs, usual = history.inputs(minute, self.upstream, self.downstream), self.usual[now]
        inputs["usual_next_15min"] = usual
        inputs["busy_today"] = inputs["city_vehicles_15min"] / self.usual_city[now]
        inputs["usual_corrected"] = usual * inputs["busy_today"]
        known = np.nonzero(~np.isnan(usual))[0]
        table = np.column_stack([inputs[name][known] for name in self.model.feature_name()])
        return {self.sensors[i]: (float(value), float(usual[i]))
                for i, value in zip(known, self.model.predict(table))}


class LiveRun:
    """Follows one simulation. A prediction for minute m is made once every measurement arrived by then is known."""

    def __init__(self, forecaster, start_time):
        self.forecaster = forecaster
        self.history = SensorHistory(forecaster.sensors, LONGEST_RUN, start_time)
        self.next_minute = FIRST_MINUTE
        self.predicted = {}          # minute -> sensors with a prediction whose real count is not final yet

    def add(self, observation):
        """Take one observation, in arrival order. Returns (predictions, real counts) that became possible:
        lists of (sensor, made_at, predicted, usual) and (sensor, made_at, actual)."""
        predictions, actuals = [], []
        while observation["arrived_at"] > self.next_minute * 60 and self.next_minute < LONGEST_RUN:
            minute, self.next_minute = self.next_minute, self.next_minute + EVERY
            forecast = self.forecaster.predict(self.history, minute)
            self.predicted[minute] = list(forecast)
            predictions += [(sensor, minute * 60, *values) for sensor, values in forecast.items()]
            for delay in SETTLE:
                actuals += self._actual(minute - delay)
            self.predicted.pop(minute - SETTLE[-1], None)
        if observation["measured_at"] <= LONGEST_RUN * 60:
            self.history.add(observation)
        return predictions, actuals

    def _actual(self, minute):
        if not self.predicted.get(minute):
            return []
        answer = self.history.answer(minute)
        return [(sensor, minute * 60, float(answer[self.history.column[sensor]])) for sensor in self.predicted[minute]
                if not np.isnan(answer[self.history.column[sensor]])]
