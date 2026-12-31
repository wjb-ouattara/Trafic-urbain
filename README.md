# Urban traffic simulator and data generator

[![Tests](https://github.com/wjb-ouattara/Trafic-urbain/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/wjb-ouattara/Trafic-urbain/actions/workflows/tests.yml)

SUMO moves the vehicles, a Unity view shows the city in 3D, simulated sensors write the data, and a React page shows and commands
the whole chain: Kafka, predictions, MySQL, Grafana, Airflow, Spark.

## Quick start

Python 3.10 or newer. Node.js 22.12 or newer for the web page (not needed to generate data).

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt

python -m simulator.build_city     # Casablanca, Twin Center / Maârif (about 2 minutes)
(cd web && npm install && npm run build)     # the web page
PORT=8001 python -m simulator.server     # in one terminal
pip install -r prediction/requirements.txt && python -m control.server     # in another one, then open http://localhost:8002
```

With WSL, if Node.js is only installed on Windows, run `npm install` and `npm run build` in `web/` from PowerShell.

Without `PORT`, the simulator uses port 8000: tell the page with `SIMULATOR=http://localhost:8000`. The seed is set with `SEED=7`.

If OpenStreetMap is overloaded, a small Finnish town is provided:
`python -m simulator.build_city --osm examples/demo.osm`

Another district: `--bbox south,west,north,east` (stay under 2 km wide to begin with).

## Scenarios

A scenario is a YAML file in `scenarios/`: a seed, a duration, a demand curve and dated events.

| File | Content |
|---|---|
| `normal_day.yaml` | 24 hours, morning and evening rush hours |
| `rush_hour.yaml` | 2 hours, demand rises then falls |
| `rush_hour_accident.yaml` | The same, with an accident on Boulevard Zerktouni |
| `demo_normal.yaml`, `demo_rush_hour.yaml`, `demo_accident.yaml` | 50 minutes each: 5 minutes to show at speed ×10 |
| `morning_demo.yaml` | 3 hours, trips unknown to the model: to show the live predictions |

```bash
# live: choose the scenario in the page, or start with one
SCENARIO=scenarios/rush_hour.yaml python -m simulator.server

# without any interface
python -m simulator.generate --scenario scenarios/rush_hour.yaml
python -m simulator.generate --minutes 60 --seed 1 --accidents 3     # no file: constant demand

# play a past run again, including what users did in the browser
python -m simulator.generate --replay data/runs/<run folder>

# measure the effect of the accident
python -m simulator.compare data/runs/<rush_hour run> data/runs/<rush_hour_accident run>
```

The three short demonstrations start with one click, in the page and in the 3D view. Both show the figures of the
Zerktouni x Roudani junction, next to those of the same simulation **without any accident**. This reference is computed once
in the background (about a minute), then kept in `data/reference/`. `compare_with` in a scenario file names its reference.
On five seeds, the accident takes the junction from less than 10 stopped vehicles to about 100.

The same city, scenario, seed and SUMO version always give the same data. A replay is refused if the city was
rebuilt since the run.

Writing a scenario:

```yaml
name: My scenario
seed: 42
start_time: "07:00"          # keep the quotes around times
duration_minutes: 60
demand:                      # straight lines between points; 1 = calibrated demand, 1.2 may block the city
  - {at: "07:00", factor: 0.5}
  - {at: "07:30", factor: 1.0}
events:                      # same actions as the live commands
  - {at: "07:10", action: create_accident, lon: -7.629919, lat: 33.585681, duration: 1200, all_lanes: true}
  - {at: "07:20", action: set_sensor_failure, road: "9554725#0", failed: true}
  - {at: "07:40", action: set_demand, factor: 0.8}
```

## Many different days

A scenario always uses the trips of the city: its seed changes the driving, not who leaves when. To train a model,
generate days that really differ:

```bash
python -m simulator.dataset --days 30         # data/dataset/day-0001 to day-0030, from 05:30 to 21:00
python -m simulator.dataset_report            # how different the days are, and the errors a model has to beat
```

Day N is drawn from seed N: its own trips, how busy it is, when its rush hours are, and up to four accidents on the main
roads. The busy streets are the same every day, with small variations. The generation can be interrupted: the same
command continues where it stopped. Each day takes about 80 MB. Any day can be replayed with
`python -m simulator.generate --replay data/dataset/day-0001`.

The sensors are on the busiest 40% of the roads. A city built before this rule existed is updated with
`python -m simulator.build_city --sensors-only`; its older runs can then no longer be replayed.

## Training a model

The question: how many vehicles will each sensor of a busy road count during the next 15 minutes?

```bash
python -m prediction.build_table              # data/dataset -> data/training/training_table.csv
```

Then open `prediction/train_model.ipynb` in [Google Colab](https://colab.research.google.com) and send it the table when
it asks for it (the explanations are in French). A CPU is enough. The inputs only use measurements that had already
arrived, never the ground truth, and the score is computed on days the model has never seen.

## Live predictions (Kafka, MySQL, Grafana)

Save `traffic_model.txt`, `usual_traffic.csv` and `model_info.json`, written by the notebook, in `data/model/`. Then, once:

```bash
cp .env.example .env                                 # and choose the six passwords
pip install -r prediction/requirements.txt
```

And each time, with Docker running:

```bash
docker compose up -d                                         # Kafka, MySQL and Grafana
KAFKA=localhost:9092 PORT=8001 python -m simulator.server    # in one terminal
python -m prediction.live                                    # in another one
```

Choose the scenario **Démo de la prédiction** in the page. The first predictions come after 30 simulated minutes, then
every 5 minutes, for 70 busy roads. The model only knows days with the travel habits of the city (`daily_trips: true`
in a scenario), between 06:00 and 20:45: with the other scenarios it is much less reliable.

```
simulator ─► Kafka (traffic.observations) ─► prediction.live ─► MySQL (runs, observations, predictions, roads) ─► Grafana
```

The simulation never waits for Kafka and works without it. While Kafka is away, the measurements wait in memory and leave in
order when it is back; if the simulator stops or crashes before, its next start sends the missing runs again. `prediction.live` can be stopped at any time: it continues
where it was, without losing or doubling a measurement. The tables are described in `database/schema.sql`; MySQL is on
port 3307, user `traffic`, database `traffic`.

The dashboard is on http://localhost:3001, in French, without login: predicted, counted and usual vehicles of a road, error
of the model, busiest roads in the next 15 minutes, delays and silent sensors. It only shows what the sensors saw, never
the ground truth. The time is the simulated clock, always placed on 1 January 2000. Grafana reads MySQL with a user that
cannot write, and everything comes from the files of `grafana/`: after changing one, run `docker compose restart grafana`.

A database created before Grafana was added needs its read-only user, once:

```bash
docker compose exec mysql bash /docker-entrypoint-initdb.d/grafana_user.sh
```

## The whole demo (Windows)

Double-click `start_demo.bat`: it opens Docker Desktop if needed, starts Kafka, MySQL, Grafana, the simulator (in WSL) and the
predictions, then opens the three screens. The simulation waits, paused, until **Reprendre** is clicked in the page. Without Docker, only
the predictions are missing. `stop_demo.bat` stops all of it and keeps the data.

If your WSL distribution is not `Ubuntu-24.04`, change its name in `demo/common.ps1`. The 15-minute presentation, minute by minute and
in French: [docs/demo.md](docs/demo.md).

## Improving the model automatically (Airflow)

One chain does the regular work: simulate one more day, check it, build the table again, train a model, compare it, and use
it **only if it is better** than the model in use and than the simple rule "as usual, corrected by how busy today is".

```
choose_day ─► simulate_day ─► check_day ─► build_table ─► check_table ─► train_model ─► compare_models ─► replace_model
                                                            └─► check_drift
```

Add `AIRFLOW_ADMIN_PASSWORD` to `.env`, then:

```bash
docker compose --profile airflow up -d airflow      # the first time, it builds the image (a few minutes)
docker compose stop airflow                         # when the work is done
```

Open http://localhost:8080 (user `admin`), choose `improve_model`, then **Trigger**. Nothing starts by itself: for one run
every night, change `SCHEDULE` in `airflow/dags/improve_model.py`. `docker compose up -d` alone does not start Airflow,
which is heavy and useless during a live simulation. Do not run `simulator.dataset` by hand at the same time.

- A failed step is tried again once, except the checks. After a fix, **Clear** the failed step: the earlier ones are not redone.
- A bad day (cut file, wrong values, missing measurements, blocked city) stops the chain and goes to `data/dataset/rejected/`.
- `check_day` and `check_table` apply the rules of `prediction/data_rules.py` (Pandera): expected columns, types, possible
  values, no duplicate. The message names the column. A limit is what is possible, not what is usual: a jam is not an error.
- `replace_model` shown as skipped means that the model in use was kept: this is a normal result.
- `check_drift` compares the last 5 days with those the model has learned from (Evidently). It is an alarm: red when the traffic or
  the errors of the model have changed, and the training goes on, because it is the answer. Open `data/drift/day-<N>.html`.
- The comparison only uses days that neither model has learned from. `data/model/model_info.json` lists them.
- A replaced model is kept in `data/model/previous/`: copy its three files to `data/model/` to go back.
- `prediction.live` reads the model when it starts: restart it after a replacement.

Each step also works without Airflow:

```bash
python -m simulator.check_day --next                # number of the next day
python -m simulator.dataset --days 1 --first 31 --workers 1
python -m simulator.check_day 31
python -m prediction.build_table
python -m prediction.data_rules                     # checks the table
python -m prediction.train                          # writes data/model/candidate/
python -m prediction.release compare
python -m prediction.release replace
```

### Drift

The limits come from ordinary days: the largest difference found between groups of 5 days, plus 10%. Pandera refuses impossible
values; the drift report shows that possible values are no longer the usual ones. Evidently does not work with pandas 3, so it has
its own Python in the Airflow image:

```bash
docker compose --profile airflow run --rm --no-deps --entrypoint /opt/monitoring/bin/python airflow -m prediction.drift
```

**Measured:** one false alarm among 60 groups of 5 ordinary days. `python -m simulator.other_habits --first 32` simulates 5 days with
other popular streets, in `data/other_habits/`, never mixed with the dataset: the traffic of a road moves by 4% in general, 17% at
most, and the error of the model grows by 7%. This moderate change stays **under the limits: no alarm**. Larger ones, invented in
`tests/test_drift.py` (streets swapped, traffic doubled), are noticed.

## Versions of the data and of the model (DVC)

Git keeps the code; DVC keeps the days, the training table, the city and the model in use. Git only holds their fingerprints, in
`versions/*.dvc`: each model can be found again with exactly the data it has learned from. Once, in WSL:

```bash
python3 -m venv ~/.venvs/dvc && ~/.venvs/dvc/bin/pip install -r versions/requirements.txt
~/.venvs/dvc/bin/dvc remote add --local -d backup /mnt/d/traffic-backup       # optional second copy, in any folder
```

Then, for example after a successful chain in Airflow:

```bash
bash versions/manage.sh save            # one commit with the fingerprints, then the backup
bash versions/manage.sh list
bash versions/manage.sh back 1a2b3c4    # a commit of the list; "back HEAD" returns to the latest version
```

- `back` refuses to start if the present data are not saved. Stop Airflow and the live predictions first: they read these files.
- Every version takes the size of what is new, about 85 MB per day, in `.dvc/cache` and again in the backup. A backup on the
  same disk protects from a deletion, not from a broken disk.
- The data are not on GitHub. Whoever copies the project can compute the same days again: same seed, same city, same SUMO.

## History of all the days (Spark)

Grafana follows one simulation at a time. Spark summarises **all the days** of `data/dataset`: the usual, quiet and busy
traffic of each road by quarter of an hour, its speed, and the losses and delays of each sensor.

```bash
docker compose --profile spark build spark     # once (a few minutes)
docker compose run --rm spark                  # after new days: less than a minute, then it stops
```

```
data/dataset (observations only) ─► Spark ─► data/history (Parquet, one folder per day) ─► Spark ─► MySQL ─► Grafana
```

The result is on http://localhost:3001/d/traffic-history. Days already converted are not read again, and both tables are
replaced at once. The names of the roads are written by `prediction.live`: run it once to see them. A MySQL server that
is not running is started by the command.

**Is Spark needed here? No.** For 31 days (7.2 million measurements), on the same computer:

| | Time |
|---|---|
| Spark, everything (4 tasks) | about 41 s, of which 5 s to start |
| Spark, when Parquet is ready | about 24 s |
| Plain Python, 4 processes | 23 s |
| Plain Python, 1 process | 93 s |

The measurements take 0.9 GB in JSON and 49 MB in Parquet. Spark becomes useful when the data no longer fit on one computer;
here it runs on a single one (`local[4,3]`). `python -m analysis.check_history` computes everything again without Spark
and checks that the stored summary is the same.

## Control centre (React)

`python -m control.server`, then http://localhost:8002. It is a small program of its own, so that the page still opens when the simulator,
Docker or Kafka is stopped. It also starts and stops the services, one action at a time.

| Tab | Content |
|---|---|
| Vue d'ensemble | State, processor and memory of the services, what needs attention, the three modes, recent events, the latest result of each learning tool |
| Services | State, processor, memory, figures and recent errors of each service, with its buttons; Airflow chain, Spark and DVC on demand |
| Simulation | Time, scenarios, demand, figures of the main junction |
| Flux de données | The path of a measurement, the errors of the predictions, the learning tools |
| Événements | What needs attention, the changes seen, dated results and errors |

- Pandera, Evidently, DVC and Spark work, then stop: the page gives their latest result and its date, never "running".
- The figures of a service that is stopped are not shown, except the last known result of Airflow and Jenkins.
- The curves and the changes are what the page has seen since it was opened (`web/src/history.js`): no history is kept elsewhere.
- Logos of the tools: [Simple Icons](https://simpleicons.org) (CC0). The night picture is the 3D view of this project, with light trails added.
- Nothing is read when no page is open. With a page open, it uses about 3 % of one core and 70 MB.
- Recent errors are the lines marked as errors in the logs of the last 30 minutes. Passwords of `.env` are replaced by `***`.
- The page is only reachable from this computer, and the simulator refuses the commands of a page that comes from another site.

| Button | What it does |
|---|---|
| **Mode Démo** | Stops Airflow and Jenkins, then starts Kafka, MySQL, Grafana, the simulator (paused), the predictions and the 3D view |
| **Mode Entraînement** | Stops the simulation and the predictions, starts Airflow and launches a complete chain |
| **Tout arrêter** | Stops everything except the page and the 3D view |
| Démarrer, Arrêter, Redémarrer | One service |
| Lancer la chaîne, Mettre à jour l'historique, Enregistrer une version | Airflow, Spark, DVC |

- The list of actions is closed (`control/actions.py`): the page sends a name, never a command. Only the page itself is accepted.
- Everything except a simple start asks for a confirmation that says what will be lost.
- A running chain of Airflow is never interrupted: the actions that would do it are refused.
- Going back to an old version of the data stays in the terminal: a click by mistake would replace them.
- What was asked, when, and its result are kept in `data/control/actions.jsonl`.
- Programs started by the page have no window; their messages are in `data/demo/*.log`. `stop_demo.bat` stops them too.

The city itself is shown by the 3D view: accidents at a chosen place and sensor failures are created there.

The Simulation tab lists the files of `scenarios/`. Choosing a scenario or a seed changes nothing until **Appliquer et
redémarrer** is confirmed; each start writes its data in a new folder. Speed, pause, demand, accidents and sensor
failures act at once. Moving the demand slider replaces the scenario curve until the next restart.

To work on the page: start the control centre, then `npm run dev` in `web/` (another address: `CONTROL=http://...`).
After a change, `npm run build` updates the page served by Python. If `web/dist` did not exist when the control centre
started, restart it.

## 3D view in Unity (optional)

Unity 6.7 LTS (6000.7.1f1). Unity displays the traffic and sends commands to the server: the simulator runs the same without it.

1. In Unity Hub: **Projects > Add > Add project from disk**, choose the `unity/` folder, then open it.
2. Open `Assets/Traffic/Scenes/City`.
3. Start the server on port 8001: `PORT=8001 python -m simulator.server`.
4. Press **Play**.

To show the city without the editor, on Windows: menu **Traffic > Build Application** once (it writes `unity/Build/Traffic.exe`,
not committed). See **The whole demo** below.

| Control | Action |
|---|---|
| Drag with the left button | Move over the city; leave a followed vehicle |
| Drag with the right button | Turn and tilt; look around with the free camera |
| Mouse wheel | Zoom towards the mouse |
| Click on a road | Create a 10-minute accident there |
| Click on a sensor (blue cube) | Make it fail, or repair it (black cube) |
| Click on a vehicle | Follow it |
| Delete | Clear all accidents |
| V | Accidents block one lane, or all lanes of the direction |
| C | Go to the detailed junction |
| L | Next light: day, late afternoon, night, simulated time |
| F | Free camera on or off |
| Escape | Back to the overview |
| Arrows, or WASD (ZQSD on AZERTY) | Move |
| Q and E (A and E on AZERTY) | Turn; down and up with the free camera |
| Shift | Go faster (free camera) |

The view opens on the detailed junction, by day. The buttons at the top right start, pause
and continue the simulation, reduce the window (the simulation goes on), and change the light and the place. The light is
only a picture: the clock of the simulation stays the same.

One junction is shown in detail: Boulevard Zerktouni x Boulevard Brahim Roudani, the busiest traffic lights of the
simulation. Its masts show the real state of the lights. With the light set to the simulated time (**Heure simulée**), the sun, the
headlights and the street lamps follow the clock of the simulation. This is decoration: it changes nothing in the data. In another city, this junction is simply absent.

To use another port, select the `Traffic` object and change **Server Address**. If the scene is damaged, the menu
**Traffic > Create Scene** builds it again. Tests: **Window > General > Test Runner > EditMode > Run All**.

## Tests

```bash
python -m pytest             # simulator, scenarios, server and data format
cd web && npm test           # web page
```

They run on a small town built in a temporary folder: your city and your data are not touched. Two of them are skipped when their
tools are missing: the queries of Grafana (MySQL) and the Spark summary (its Docker image).

GitHub runs all of them after each push (`.github/workflows/tests.yml`), on empty machines: the Python tests with a temporary
MySQL, the web page, and both Docker images. No test may be skipped there. The Unity tests are not included: they need the editor.

### Testing and building the 3D view (Jenkins)

The 3D view needs the Unity editor and its licence, so Jenkins does it on this computer: it looks at `main` on GitHub every 5 minutes
and, for a new version, runs the Unity tests, builds `Traffic.exe` and keeps the last three programs. Choose
`JENKINS_ADMIN_PASSWORD` in `.env`, then in PowerShell, with Docker Desktop and Unity Hub open:

```powershell
powershell -ExecutionPolicy Bypass -File jenkins\start.ps1      # http://localhost:8081, user admin
powershell -ExecutionPolicy Bypass -File jenkins\stop.ps1
```

Jenkins runs in Docker; Unity is driven by a small agent on Windows, in `D:\jenkins-agent` (its own Java and its own copy of the
code, several GB: the project folder is never touched). The first build is long, the next ones are much faster. Do not run it during
a demo. Only the owner's `main` branch is built: a job runs with the rights of the Windows user. The whole configuration is in `jenkins/`.

## Output files (`data/runs/<date>-seed<N>/`)

| File | Content | Usage |
|---|---|---|
| `observations.jsonl` | Sensor measurements, with noise, losses and delays | The only input a model may use |
| `ground_truth.jsonl` | Real speed per road and per minute | Evaluation only |
| `events.jsonl` | Commands, accidents, sensor failures, demand changes | Scenario analysis |

`measured_at` is when the measurement was taken, `arrived_at` when it reaches the system.
Both are in simulated seconds since the start of the run. Every field is described in [docs/data_format.md](docs/data_format.md). Lines are written in arrival order.
The first line of `events.jsonl` holds the seed and `start_time`, the clock time at t = 0 in seconds.

## Code

- `simulator/build_city.py`: OpenStreetMap to SUMO network, sensors, trips, demand calibration
- `simulator/urban_speeds.typ.xml`: default speed limits when OpenStreetMap gives none
- `simulator/engine.py`: simulation, sensors, accidents
- `simulator/server.py`: real-time loop and WebSocket
- `simulator/commands.py`: the commands clients and scenarios may send, and their validation
- `simulator/scenario.py`: scenario files, replay and execution
- `simulator/generate.py`: fast generation without any interface
- `simulator/dataset.py`: many different days, for a model; `simulator/dataset_report.py`: checks them
- `simulator/junction.py`: figures of the main junction, for the screens only
- `simulator/reference.py`: the same simulation without the accident
- `simulator/compare.py`: traffic difference between two runs
- `simulator/stream.py`: optional copy of the observations to Kafka
- `grafana/`: connection and dashboards; `database/grafana_user.sh`: its read-only user
- `prediction/live.py`: from Kafka to MySQL, with predictions; `prediction/forecaster.py`: the predictions themselves
- `prediction/features.py`: what a model knows at a given time; `prediction/build_table.py`: the training table
- `analysis/history.py`: the Spark summary of all the days; `analysis/check_history.py`: the same without Spark, to check it
- `jenkins/`: tests and construction of the 3D view
- `airflow/`: the automatic chain (`dags/improve_model.py`) and its Docker image
- `simulator/check_day.py`: accepts or sets aside a new day; `prediction/data_rules.py`: what correct data looks like
- `versions/`: fingerprints of the data (DVC) and the script to save them or go back
- `prediction/drift.py`: do the latest days still look like the known ones; `simulator/other_habits.py`: days to try it
- `prediction/train.py`: the training of the notebook, without Colab; `prediction/release.py`: comparison and replacement
- `unity/Assets/Traffic/`: 3D view (`Scripts`), scene creation menu (`Editor`) and tests (`Tests`)
- `control/`: the program behind the control centre; `readers.py` asks each service, `state.py` keeps the latest answers,
  `actions.py` holds what the page may start or stop
- `web/src/`: control centre in React; `platform.js` decides what to say about the services (the interface is in French)

The message format is described in [docs/protocol.md](docs/protocol.md).

## Known limits

- Trips are random. The demand is the highest the city absorbs without jamming, not real traffic counts.
- SUMO moves a vehicle stuck for 10 minutes. The "Déblocages forcés" counter reports it.
- Turn restrictions are only as complete as OpenStreetMap, and some cannot be applied by SUMO.
- In Unity, clicks go through buildings: a road or a sensor hidden behind one can still be selected.
- Traffic lights adapt to traffic but are not coordinated with each other.

Car model: this work is based on ["Dacia Logan Low Poly"](https://sketchfab.com/3d-models/dacia-logan-low-poly-aedc2d2f43fb40639d17b77f3f5c8d47)
by [Dan](https://sketchfab.com/solidmodelsproject), licensed under [CC-BY-4.0](http://creativecommons.org/licenses/by/4.0/). Changes: colours, logos and
number plates removed, smaller textures, lighter versions for distant cars.
Other vehicle models: [Kenney Car Kit](https://www.kenney.nl/assets/car-kit) (CC0).
Sky photo: [Kloofendal 48d Partly Cloudy (Pure Sky)](https://polyhaven.com/a/kloofendal_48d_partly_cloudy_puresky) by Poly Haven (CC0).
Walls and roof of the detailed corner building: [Plastered Wall](https://polyhaven.com/a/plastered_wall),
[Plastered Wall 03](https://polyhaven.com/a/plastered_wall_03) and [Preconcrete Wall 001 Long](https://polyhaven.com/a/preconcrete_wall_001_long)
by Poly Haven (CC0). Its footprint and height come from the map; its balconies, shops and signs are invented decoration.
The same goes for the other buildings around the junction and for the facades of the Twin Center.
Map data © OpenStreetMap contributors (ODbL). Simulation: Eclipse SUMO.
