"""What the model knows at a given time, from the sensor measurements only.

The training table and, later, the live predictions both use this file: the model must get the same inputs in both.
"""
import numpy as np

HORIZON = 15                                  # minutes: length of the period to predict, starting now
MINIMUM_RECEIVED = 12                         # minutes needed out of 15 to trust a real count
INPUTS = ["minute_of_day", "vehicles_5min", "vehicles_15min", "vehicles_30min", "speed_15min", "occupancy_15min",
          "received_15min", "upstream_vehicles_15min", "downstream_vehicles_15min", "city_vehicles_15min"]


class SensorHistory:
    """Measurements of one day, per minute and per sensor. A measurement counts only once it has ARRIVED."""

    def __init__(self, sensors, minutes, start_time=0):
        self.column, self.start_time = {sensor: i for i, sensor in enumerate(sensors)}, start_time
        shape = (minutes, len(sensors))
        self.vehicles, self.occupancy = np.zeros(shape), np.zeros(shape)
        self.speed, self.arrived_at = np.full(shape, np.nan), np.full(shape, np.inf)      # inf = never arrived

    def add(self, observation):
        cell = int(observation["measured_at"] // 60) - 1, self.column[observation["sensor"]]
        self.vehicles[cell], self.occupancy[cell] = observation["vehicles"], observation["occupancy_pct"]
        self.arrived_at[cell] = observation["arrived_at"]
        if observation["speed_kmh"] is not None:
            self.speed[cell] = observation["speed_kmh"]

    def _recent(self, minute, length):
        """(vehicles, speed, occupancy, share received) over the last minutes, as known at the end of this minute."""
        rows = slice(max(0, minute - length), minute)
        known = self.arrived_at[rows] <= minute * 60
        received = known.sum(axis=0)
        weight = np.where(known & ~np.isnan(self.speed[rows]), self.vehicles[rows], 0)
        with np.errstate(invalid="ignore", divide="ignore"):
            # a missing minute is replaced by the mean of the others; NaN when nothing arrived
            vehicles = np.where(known, self.vehicles[rows], 0).sum(axis=0) / received * length
            occupancy = np.where(known, self.occupancy[rows], 0).sum(axis=0) / received
            speed = (np.nan_to_num(self.speed[rows]) * weight).sum(axis=0) / weight.sum(axis=0)
        return vehicles, speed, occupancy, received / length

    def inputs(self, minute, upstream, downstream):
        """One value per sensor for each name of INPUTS, `minute` minutes after the start of the day."""
        vehicles, speed, occupancy, received = self._recent(minute, 15)
        everywhere = np.ones(len(vehicles))
        return {"minute_of_day": (self.start_time // 60 + minute) * everywhere,
                "vehicles_5min": self._recent(minute, 5)[0], "vehicles_15min": vehicles,
                "vehicles_30min": self._recent(minute, 30)[0], "speed_15min": speed, "occupancy_15min": occupancy,
                "received_15min": received, "upstream_vehicles_15min": vehicles[upstream],
                "downstream_vehicles_15min": vehicles[downstream],
                "city_vehicles_15min": np.nansum(vehicles) * everywhere}

    def answer(self, minute):
        """Vehicles really counted during the next 15 minutes; NaN if too many measurements were lost."""
        known = np.isfinite(self.arrived_at[minute:minute + HORIZON])
        received = known.sum(axis=0)
        total = np.where(known, self.vehicles[minute:minute + HORIZON], 0).sum(axis=0)
        return np.where(received >= MINIMUM_RECEIVED, total / np.maximum(received, 1) * HORIZON, np.nan)
