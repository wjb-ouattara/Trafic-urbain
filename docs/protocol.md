# Message format

The Python server is the only program driving SUMO. The React page and the Unity view use the same messages:
they send commands and display a change only once the server confirms it.

## HTTP

- `/api/map`: `roads`, `junctions`, `sensors`, `buildings`, in [lon, lat].
- `/api/scenarios`: `id` (file name), `name`, `description`, `seed`, `start_time`, `duration`, or `error`.

## WebSocket

Clients connect to `/ws?client=web`, `react` or `unity`: this is the origin written in the event log.

Each frame (`type: "frame"`) holds `t`, `vehicles`, `flow`, `traffic_lights`, `accidents`, `sensors`,
`failed_sensors`, `stats`, `speed`, `actual_speed`, `paused`, `scenario` (name or null), `scenario_id` (file or null),
`seed`, `clock` (time of day in seconds) and `finished`.

- Vehicle: `[id, lon, lat, angle, speed_kmh, type]`. Types: car, van, motorcycle, truck, accident.
- The angle is in degrees, 0 = north, clockwise. The position is that of the front bumper.
- `flow` follows the order of the `roads` list; -1 = no vehicle.
- The SUMO step is 0.5 s: the display must interpolate.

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
