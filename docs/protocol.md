# Message format

The Python server is the only program driving SUMO. The React page and the Unity view use the same messages:
they send commands and display a change only once the server confirms it.

## HTTP

- `/api/map`: `roads`, `junctions`, `sensors`, `buildings`, in [lon, lat].
- `/api/scenarios`: `id` (file name), `name`, `description`, `seed`, `start_time`, `duration`, or `error`.
- `/api/status`: `scenario_id`, `scenario`, `t`, `clock`, `paused`, `finished`, `speed`, `actual_speed`, `clients` (screens connected),
  `unity` (3D views among them), `kafka` (`off`, `ok` or `unreachable`) and `kafka_waiting` (messages it has not confirmed yet).
- `/api/junction`: the curves of the main junction since the start of the run: `fields` (names of the columns), `now` and
  `reference` (rows, one every 10 simulated seconds; `reference` is empty when there is no fair comparison).

## WebSocket

Clients connect to `/ws?client=web`, `react` or `unity`: this is the origin written in the event log.
A browser page must come from this computer (`localhost`): the connection of any other site is refused.

With `&view=summary`, frames come without `vehicles`, `flow`, `traffic_lights` and `sensors`: enough for a screen without a map.

Each frame (`type: "frame"`) holds `t`, `vehicles`, `flow`, `traffic_lights`, `accidents`, `sensors`,
`failed_sensors`, `stats`, `speed`, `actual_speed`, `paused`, `scenario` (name or null), `scenario_id` (file or null),
`seed`, `clock` (time of day in seconds), `finished` and `junction`.

- Vehicle: `[id, lon, lat, angle, speed_kmh, type]`. Types: car, van, motorcycle, truck, accident.
- The angle is in degrees, 0 = north, clockwise. The position is that of the front bumper.
- `flow` follows the order of the `roads` list; -1 = no vehicle.
- The SUMO step is 0.5 s: the display must interpolate.
- `junction` is null when the city does not have Boulevard Zerktouni x Boulevard Brahim Roudani. Otherwise it holds `now`
  and `reference`, null or an object, and `reference_state`: `none`, `computing`, `ready`, `changed` (demand set by
  hand: no fair comparison until the restart) or `failed`.

| Field of `now` and `reference` | Meaning, over the last 2 simulated minutes and the last 300 m before the stop lines |
|---|---|
| `t` | Time of the measure |
| `stopped` | Mean number of stopped vehicles, without the crashed ones |
| `queue_m` | Longest unbroken queue, from a stop line |
| `speed_kmh` | Mean speed, null when nobody was there |
| `wait_s` | Mean time already waited by the vehicles present, null when nobody was there |

These figures come from the real state of the simulation. They are for the screens only: they are not observations, and never
reach Kafka, the database or the model.

## Commands

Commands are JSON objects with an `action`. They state the wanted value and never toggle, so that two clients
cannot cancel each other. Each one goes through the server queue and is logged with its simulated time.

| `action` | Other fields |
|---|---|
| `create_accident` | `lon`, `lat`, `duration` (s, optional), `all_lanes` (optional) |
| `clear_accidents` | |
| `set_sensor_failure` | `road`, `failed` |
| `set_demand` | `factor` (0 to 3) |
| `set_speed` | `value` (1 to 20) |
| `set_paused` | `paused` |
| `restart` | `scenario` (id, or null for the free simulation), `seed`; both optional: nothing = same again |
