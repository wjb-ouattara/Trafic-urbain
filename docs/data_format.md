# Data format

Each run writes three files in `data/runs/<date>-seed<N>/`, with one JSON object per line. `tests/test_data_format.py`
reads the tables below and checks real files against them: update this page together with the code.

With `KAFKA`, the folder also holds an empty `kafka_pending` file as long as Kafka has not confirmed everything: the next
start of the server sends this run again.

Times are in simulated seconds since the start of the run. The clock time is `start_time` (first line of
`events.jsonl`) plus this value. Roads and sensors are identified by the SUMO road id: a sensor covers all the lanes of
its road.

## observations.jsonl

What the sensors see: noisy, sometimes lost or late. **The only file a model may use as input.** Lines are written in
arrival order, so `measured_at` can go backwards. A lost measurement or a failed sensor writes nothing.

| Field | Type | Meaning |
|---|---|---|
| `sensor` | string | Road of the sensor |
| `measured_at` | number | End of the measured minute |
| `arrived_at` | number | When the measurement reaches the system |
| `vehicles` | integer | Vehicles counted during the minute; about 3% are missed |
| `speed_kmh` | number or null | Mean speed; null when no vehicle passed |
| `occupancy_pct` | number | Share of the time a vehicle was above the sensor |

## ground_truth.jsonl

What really happened. **For evaluation only, never as a model input.** Roads without any vehicle during the minute are
not written.

| Field | Type | Meaning |
|---|---|---|
| `period_end` | number | End of the minute |
| `road` | string | Road |
| `speed_kmh` | number | Mean speed of the vehicles on the road |
| `mean_vehicles` | number | Mean number of vehicles present on the road |

## events.jsonl

What was done to the city, and what followed. Every line has `t` and `type`. The first line is `started`, the last one
`stopped`; without it, the program was killed.

| Event | Other fields |
|---|---|
| `started` | `seed`, `scenario`, `start_time`, `trips`, `fingerprint` |
| `command` | `origin`, `action`, then the fields of the command |
| `demand_changed` | `factor` |
| `accident_requested` | `accident`, `road`, `position_m`, `lanes`, `duration_s`, `lon`, `lat`, `all_lanes` |
| `accident_started` | `accident`, `road` |
| `accident_cleared` | `accident`, `road` |
| `sensor_failed` | `road` |
| `sensor_repaired` | `road` |
| `stopped` | |

`origin` is `scenario`, `react`, `unity`, `web` (older runs) or `unknown`. `scenario` is null for a free simulation.
`trips` holds the `seed` and `hours` of trips drawn for this run only; null means the trips of the city.
`fingerprint` identifies the city and the SUMO version: two runs are only comparable when it is the same.
