"""Traffic measured at one junction, for the screens.

These figures come from the REAL state of the simulation, not from the sensors. They are only displayed: they are never
written with the observations, sent to Kafka, or given to the prediction model.
"""
import math
from collections import deque

from traci import constants as tc

# Boulevard Mohamed Zerktouni x Boulevard Brahim Roudani, Casablanca: the junction shown in detail by the 3D view
MAIN_JUNCTION = (-7.629656, 33.585537)
JUNCTION_RADIUS = 45        # metres: a large junction is made of several nodes of the network
APPROACH_LENGTH = 300       # metres of street watched before each stop line
STOPPED_SPEED = 0.5         # m/s: below, a vehicle is waiting
QUEUE_SPEED, QUEUE_GAP = 3.0, 25.0      # a queue goes on while slow vehicles are less than 25 m apart
WINDOW = 120                # seconds: longer than one cycle of the lights, so that a red light is not taken for a jam
SAMPLE_PERIOD = 10          # one value every 10 simulated seconds
SAMPLE_FIELDS = ("t", "stopped", "queue_m", "speed_kmh", "wait_s")     # wait_s: time already waited by the vehicles present


class JunctionMonitor:
    def __init__(self, net, centre):
        """centre: x, y in the coordinates of the network."""
        nodes = [n for n in net.getNodes() if math.dist(n.getCoord()[:2], centre) < JUNCTION_RADIUS]
        inside = {n.getID() for n in nodes}
        self.approaches = {}            # road id -> (road ending at the stop line, metres from its end to the stop line, length)
        entries = [road for node in nodes for road in node.getIncoming()
                   if road.allows("passenger") and road.getFromNode().getID() not in inside]
        for entry in sorted(entries, key=lambda road: road.getID()):
            self._follow_upstream(entry)
        self.reset()

    @classmethod
    def create(cls, net, lonlat=MAIN_JUNCTION):
        """None when the city does not have this junction."""
        monitor = cls(net, net.convertLonLat2XY(*lonlat))
        return monitor if monitor.approaches else None

    def _follow_upstream(self, entry):
        """Watch the same street before the junction, across the smaller crossings."""
        waiting = [(entry, 0.0)]
        while waiting:
            road, offset = waiting.pop()
            known = self.approaches.get(road.getID())
            if known and known[1] <= offset:
                continue
            self.approaches[road.getID()] = (entry.getID(), offset, road.getLength())
            start = offset + road.getLength()
            if start < APPROACH_LENGTH:
                waiting += [(previous, start) for previous in road.getFromNode().getIncoming()
                            if previous.allows("passenger") and previous.getName() == entry.getName()
                            and previous.getFromNode() is not road.getToNode()]

    def reset(self):
        self.waited = {}                # vehicle id -> seconds already spent waiting before the junction
        self.seconds = deque()          # (time, stopped vehicles, longest queue, vehicles, sum of speeds, sum of waits)
        self.samples = []               # one tuple of SAMPLE_FIELDS every SAMPLE_PERIOD

    def measure(self, time, vehicles, accidents):
        """Called once per simulated second. The crashed vehicles are the cause, not the effect: they are left out."""
        stopped = count = waits = 0
        speeds, slow, waited = 0.0, {}, {}
        for vehicle_id, data in vehicles.items():
            road, speed = data[tc.VAR_ROAD_ID], max(0.0, data[tc.VAR_SPEED])
            approach = self.approaches.get(road)
            if approach is None:
                if road.startswith(":") and vehicle_id in self.waited:      # between two roads: not counted, not forgotten
                    waited[vehicle_id] = self.waited[vehicle_id]
                continue
            entry, offset, length = approach
            distance = offset + length - data[tc.VAR_LANEPOSITION]
            if vehicle_id in accidents or distance > APPROACH_LENGTH:
                continue
            count += 1
            waited[vehicle_id] = self.waited.get(vehicle_id, 0) + (speed < STOPPED_SPEED)
            waits += waited[vehicle_id]
            speeds += speed
            if speed < STOPPED_SPEED:
                stopped += 1
            if speed < QUEUE_SPEED:
                slow.setdefault(entry, []).append(distance)
        self.waited = waited
        self.seconds.append((time, stopped, max(map(self._queue, slow.values()), default=0.0), count, speeds, waits))
        while self.seconds[0][0] <= time - WINDOW:
            self.seconds.popleft()
        if time % SAMPLE_PERIOD == 0:
            self.samples.append(self._sample(time))

    @staticmethod
    def _queue(distances):
        """Length of the unbroken queue that starts at the stop line."""
        end = 0.0
        for distance in sorted(distances):
            if distance - end > QUEUE_GAP:
                break
            end = distance
        return end

    def _sample(self, time):
        _, stopped, queues, counts, speeds, waits = zip(*self.seconds)
        total = sum(counts)             # nobody there: no speed and no waiting time
        return (int(time), round(sum(stopped) / len(stopped), 1), round(max(queues)),
                round(sum(speeds) / total * 3.6, 1) if total else None, round(sum(waits) / total) if total else None)

    @property
    def latest(self):
        return self.samples[-1] if self.samples else None
