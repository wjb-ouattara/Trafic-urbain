# Urban traffic simulator and data generator

SUMO moves the vehicles, a web page shows the city in 3D, and simulated sensors write the data.

## Quick start

Python 3.10 or newer.

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt

python -m simulator.build_city     # Casablanca, Twin Center / Maârif (about 2 minutes)
python -m simulator.server         # then open http://localhost:8000
```

If port 8000 is already in use: `PORT=8001 python -m simulator.server`. The seed is set with `SEED=7`.

If OpenStreetMap is overloaded, a small Finnish town is provided:
`python -m simulator.build_city --osm examples/demo.osm`

Another district: `--bbox south,west,north,east` (stay under 2 km wide to begin with).

## Generate a dataset without any interface

```bash
python -m simulator.generate --minutes 60 --seed 1 --accidents 3
```

The same city, seed, options and SUMO version always give the same data.

## Output files (`data/runs/<date>-seed<N>/`)

| File | Content | Usage |
|---|---|---|
| `observations.jsonl` | Sensor measurements, with noise, losses and delays | The only input a model may use |
| `ground_truth.jsonl` | Real speed per road and per minute | Evaluation only |
| `events.jsonl` | Commands, accidents, sensor failures, demand changes | Scenario analysis |

`measured_at` is when the measurement was taken, `arrived_at` when it reaches the system.
Both are in simulated seconds. Lines are written in arrival order.

## Code

- `simulator/build_city.py`: OpenStreetMap to SUMO network, sensors, trips, demand calibration
- `simulator/urban_speeds.typ.xml`: default speed limits when OpenStreetMap gives none
- `simulator/engine.py`: simulation, sensors, accidents
- `simulator/server.py`: real-time loop and WebSocket
- `simulator/generate.py`: fast generation without any interface
- `web/`: 3D map with deck.gl (the interface is in French)

The message format is described in `docs/protocol.md`.

## Known limits

- Trips are random. The demand is the highest the city absorbs without jamming, not real traffic counts.
- SUMO moves a vehicle stuck for 10 minutes. The "Déblocages forcés" counter reports it.
- Turn restrictions are only as complete as OpenStreetMap, and some cannot be applied by SUMO.
- Traffic lights adapt to traffic but are not coordinated with each other.

Map data © OpenStreetMap contributors (ODbL). Simulation: Eclipse SUMO.
