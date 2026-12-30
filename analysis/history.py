"""Summarise all the simulated days with Spark: habits of each road, reliability of each sensor.

    docker compose run --rm spark          # reads data/dataset, writes data/history (Parquet) and two MySQL tables

Only observations.jsonl is used, never the ground truth. Days already converted to Parquet are not read again.
"""
import argparse
import json
import os
import re
import time
from pathlib import Path

from pyspark.sql import SparkSession
from pyspark.sql import functions as F

ROOT = Path(__file__).resolve().parent.parent
SCHEMA = "sensor STRING, measured_at DOUBLE, arrived_at DOUBLE, vehicles INT, speed_kmh DOUBLE, occupancy_pct DOUBLE"
QUARTER = 15                  # minutes
MINIMUM_RECEIVED = 12         # minutes needed out of 15 to trust a count, as for the predictions
STILL_COMING = 600            # seconds before the end of a day when a measurement may be late rather than lost
TABLES = {"history_profile": ["sensor", "minute_of_day", "days", "vehicles", "vehicles_low", "vehicles_high", "speed_kmh"],
          "history_sensors": ["sensor", "days", "expected", "received", "delay_mean", "delay_p95", "delay_max"]}


def list_days(dataset):
    """({day: start time in seconds}, name of the city and SUMO version they come from)"""
    starts, cities = {}, set()
    for folder in sorted(dataset.glob("day-*")):
        with open(folder / "events.jsonl", encoding="utf-8") as lines:
            first = json.loads(lines.readline())
        starts[int(folder.name.split("-")[1])] = first["start_time"]
        cities.add("{city}-sumo-{sumo}".format(**first["fingerprint"]))
    if not starts:
        raise SystemExit(f"no day in {dataset}: run python -m simulator.dataset first")
    if len(cities) > 1:
        raise SystemExit(f"these days come from different cities: {sorted(cities)}")
    return starts, cities.pop()


def convert(spark, dataset, store, days):
    """Copy the new days to Parquet, one folder per day. A folder only appears once complete."""
    new = [day for day in days if not (store / f"day={day}").exists()]
    if new:
        files = [str(dataset / f"day-{day:04d}" / "observations.jsonl") for day in new]
        (spark.read.schema(SCHEMA).option("mode", "FAILFAST").json(files)
         .withColumn("day", F.regexp_extract("_metadata.file_path", r"day-(\d+)/", 1).cast("int"))
         .write.mode("overwrite").option("partitionOverwriteMode", "dynamic").partitionBy("day").parquet(str(store)))
    return new


def road_profile(observations):
    """Vehicles and speed of each road, for each quarter of an hour of an ordinary day."""
    minute = F.col("start_time") / 60 + F.col("measured_at") / 60 - 1
    moving = F.when(F.col("speed_kmh").isNotNull(), F.col("vehicles"))
    quarters = (observations.withColumn("minute_of_day", (F.floor(minute / QUARTER) * QUARTER).cast("int"))
                .groupBy("day", "sensor", "minute_of_day")
                .agg(F.count("*").alias("received"), F.sum("vehicles").alias("counted"),
                     F.sum(F.col("speed_kmh") * moving).alias("speeds"), F.sum(moving).alias("moving"))
                .where(F.col("received") >= MINIMUM_RECEIVED)
                # a lost minute is replaced by the mean of the others
                .withColumn("vehicles", F.col("counted") * QUARTER / F.col("received")))
    return (quarters.groupBy("sensor", "minute_of_day")
            .agg(F.count("*").alias("days"), F.avg("vehicles").alias("mean"),
                 F.percentile("vehicles", F.lit(0.1)).alias("vehicles_low"),
                 F.percentile("vehicles", F.lit(0.9)).alias("vehicles_high"),
                 F.try_divide(F.sum("speeds"), F.sum("moving")).alias("speed_kmh"))
            .withColumnRenamed("mean", "vehicles").orderBy("sensor", "minute_of_day"))


def sensor_quality(observations):
    """Measurements lost and delays of each sensor."""
    ends = observations.groupBy("day").agg((F.max("measured_at") - STILL_COMING).alias("last"))
    expected = ends.agg(F.sum(F.col("last") / 60).cast("int").alias("expected"), F.count("*").cast("int").alias("days"))
    delay = F.col("arrived_at") - F.col("measured_at")
    return (observations.join(F.broadcast(ends), "day").groupBy("sensor")
            .agg(F.count_if(F.col("measured_at") <= F.col("last")).alias("received"), F.avg(delay).alias("delay_mean"),
                 F.percentile(delay, F.lit(0.95)).alias("delay_p95"), F.max(delay).alias("delay_max"))
            .crossJoin(F.broadcast(expected)).orderBy("sensor"))


def summarise(spark, store, starts):
    days = spark.createDataFrame(list(starts.items()), "day INT, start_time INT")
    observations = spark.read.parquet(str(store)).join(F.broadcast(days), "day")      # only the days still there
    tables = {"history_profile": road_profile(observations), "history_sensors": sensor_quality(observations)}
    return {name: [tuple(row) for row in table.select(*TABLES[name]).collect()] for name, table in tables.items()}


def save(tables):
    """Replace both tables in one transaction: a reader sees the old summary or the new one, never half of it."""
    import pymysql
    database = pymysql.connect(host=os.environ.get("MYSQL_HOST", "mysql"), user="traffic",
                               password=os.environ["MYSQL_PASSWORD"], database="traffic")
    with database, database.cursor() as cursor:
        for statement in (ROOT / "database" / "schema.sql").read_text(encoding="utf-8").split(";\n"):
            if re.search(r"^CREATE TABLE IF NOT EXISTS history_", statement, re.MULTILINE):
                cursor.execute(statement)
        for name, rows in tables.items():
            cursor.execute(f"DELETE FROM {name}")
            cursor.executemany(f"INSERT INTO {name} ({', '.join(TABLES[name])}) "
                               f"VALUES ({', '.join(['%s'] * len(TABLES[name]))})", rows)
        database.commit()


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dataset", type=Path, default=ROOT / "data" / "dataset")
    parser.add_argument("--history", type=Path, default=ROOT / "data" / "history")
    parser.add_argument("--json", type=Path, help="write the summary in this file instead of MySQL")
    args = parser.parse_args()
    starts, city = list_days(args.dataset)
    clock = [time.time()]
    # 4 tasks at a time, each tried 3 times: reading a Windows disk from Docker sometimes fails for lack of memory
    spark = (SparkSession.builder.appName("traffic-history").master(os.environ.get("SPARK_MASTER", "local[4,3]"))
             .config("spark.driver.memory", "1g").config("spark.ui.enabled", "false")
             .config("spark.sql.shuffle.partitions", "8").getOrCreate())
    spark.sparkContext.setLogLevel("ERROR")
    clock.append(time.time())
    new = convert(spark, args.dataset, args.history / city, starts)
    clock.append(time.time())
    tables = summarise(spark, args.history / city, starts)
    clock.append(time.time())
    spark.stop()
    if args.json:
        args.json.write_text(json.dumps(tables))
    else:
        save(tables)
    start, conversion, summary = (b - a for a, b in zip(clock, clock[1:]))
    print(f"{len(starts)} days, {len(new)} converted to Parquet; "
          + ", ".join(f"{name}: {len(rows)} rows" for name, rows in tables.items()))
    print(f"Spark start {start:.1f} s, conversion {conversion:.1f} s, summary {summary:.1f} s")


if __name__ == "__main__":
    main()
