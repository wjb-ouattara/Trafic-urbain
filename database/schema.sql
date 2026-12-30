-- Live data. Times are simulated seconds since the start of the run, as in the data files.
-- The ground truth is never stored here.

CREATE TABLE IF NOT EXISTS runs (
    run        VARCHAR(64) PRIMARY KEY,
    scenario   VARCHAR(200) NULL,             -- NULL = free simulation
    seed       BIGINT NOT NULL,
    start_time INT NOT NULL,                  -- clock time at t = 0, in seconds after midnight
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS observations (
    run           VARCHAR(64) NOT NULL,
    sensor        VARCHAR(64) NOT NULL,
    measured_at   INT NOT NULL,
    arrived_at    DECIMAL(9, 1) NOT NULL,
    vehicles      INT NOT NULL,
    speed_kmh     DECIMAL(5, 1) NULL,         -- NULL = no vehicle passed
    occupancy_pct DECIMAL(5, 1) NOT NULL,
    PRIMARY KEY (run, sensor, measured_at),
    FOREIGN KEY (run) REFERENCES runs (run) ON DELETE CASCADE
);

-- Vehicles expected on a road during the 15 minutes that follow made_at
CREATE TABLE IF NOT EXISTS predictions (
    run       VARCHAR(64) NOT NULL,
    sensor    VARCHAR(64) NOT NULL,
    made_at   INT NOT NULL,
    predicted FLOAT NOT NULL,
    usual     FLOAT NOT NULL,                 -- usual count at this time, for comparison
    actual    FLOAT NULL,                     -- filled in once the 15 minutes are over
    PRIMARY KEY (run, sensor, made_at),
    FOREIGN KEY (run) REFERENCES runs (run) ON DELETE CASCADE
);

-- The roads with a sensor, written again each time prediction.live starts
CREATE TABLE IF NOT EXISTS roads (
    sensor     VARCHAR(64) PRIMARY KEY,
    name       VARCHAR(200) NOT NULL,         -- shown on the dashboard, in French, different for every road
    usual_peak FLOAT NULL                     -- vehicles in 15 minutes at the busiest time; NULL = no prediction here
);
