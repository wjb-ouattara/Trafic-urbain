"""What correct data looks like, checked with Pandera before anything is learned from it.

    python -m prediction.data_rules          # checks data/training/training_table.csv

OBSERVATIONS: the measurements of one day, checked by simulator.check_day. TABLE: the training table.
A rule describes a possible value, not a usual one: a jam or an empty road is not an error.
"""
import argparse
import json
import sys
from pathlib import Path

import pandas as pd
import pandera.pandas as pa

from .build_table import COLUMNS, TRAINING_DIR
from .features import INPUTS

MOST_EMPTY = 0.01             # share of a column: some inputs are unknown when a sensor has been silent for a while


def between(low, high):
    return pa.Check.in_range(low, high, error=f"must be between {low} and {high}")


OBSERVATIONS = pa.DataFrameSchema({
    "sensor": pa.Column(str),
    "measured_at": pa.Column(float, pa.Check(lambda t: (t > 0) & (t % 60 == 0), error="must be the end of a minute")),
    "arrived_at": pa.Column(float),
    "vehicles": pa.Column(int, between(0, 200)),                     # in one minute, all lanes together
    "speed_kmh": pa.Column(float, between(0, 200), nullable=True),   # empty when nobody passed
    "occupancy_pct": pa.Column(float, between(0, 100)),
}, checks=[
    pa.Check(lambda day: (day.arrived_at - day.measured_at).between(0, 480), name="arrived_at",
             error="must be 0 to 8 minutes after measured_at"),
    pa.Check(lambda day: day.speed_kmh.notna() | (day.vehicles == 0), name="speed_kmh",
             error="is empty although vehicles were counted", ignore_na=False),
    pa.Check(lambda day: ~day.duplicated(["sensor", "measured_at"]), name="sensor",
             error="has two measurements for the same minute"),
], strict=True)

COUNTS = [name for name in INPUTS if "vehicles" in name]
TABLE = pa.DataFrameSchema({
    "day": pa.Column(int, pa.Check.ge(1, error="must be 1 or more")),
    "time": pa.Column(str, pa.Check.str_matches(r"^([01]\d|2[0-3]):[0-5]\d$", error="must look like 07:45")),
    "road": pa.Column(str),
    "street": pa.Column(str, nullable=True),                         # some roads have no name
    **{name: pa.Column(float, pa.Check.ge(0, error="must be 0 or more"), nullable=True) for name in COUNTS},
    "minute_of_day": pa.Column(float, between(0, 24 * 60 - 1)),
    "speed_15min": pa.Column(float, between(0, 200), nullable=True),
    "occupancy_15min": pa.Column(float, between(0, 100), nullable=True),
    "received_15min": pa.Column(float, between(0, 1)),
    "vehicles_next_15min": pa.Column(float, pa.Check.ge(0, error="must be 0 or more")),
}, checks=[
    pa.Check(lambda table: ~table.duplicated(["day", "minute_of_day", "road"]), name="road",
             error="appears twice at the same time"),
    *(pa.Check(lambda table, name=name: bool(table[name].isna().mean() <= MOST_EMPTY), name=name,
               error=f"is empty in more than {MOST_EMPTY:.0%} of the lines") for name in INPUTS),
], strict=True)
assert set(TABLE.columns) == set(COLUMNS)


def broken_rules(data, schema):
    """What is wrong, in plain words; an empty list means that every rule is respected."""
    try:
        schema.validate(data, lazy=True)              # lazy: all the errors at once, not only the first one
        return []
    except pa.errors.SchemaErrors as errors:
        found = [_in_words(error, data) for error in errors.schema_errors
                 # a rule that could not be computed: another line says why, such as a missing column
                 if error.reason_code.name != "CHECK_ERROR"]
        return found or [str(errors)]


def _in_words(error, data):
    column = error.schema.name or getattr(error.check, "name", None)          # the rules on whole lines carry its name
    reason, cases = error.reason_code.name, error.failure_cases
    if reason == "COLUMN_NOT_IN_DATAFRAME":
        return f"{cases} is missing"
    if reason == "COLUMN_NOT_IN_SCHEMA":
        return f"{cases} is not expected"
    if reason == "WRONG_DATATYPE":
        return f"{column} has the wrong type, {data[column].dtype} instead of {error.schema.dtype}"
    if reason == "SERIES_CONTAINS_NULLS":
        return f"{column} is empty in {len(cases)} lines"
    if reason == "DATAFRAME_CHECK":
        if not isinstance(cases, pd.DataFrame) or cases["index"].isna().all():
            return f"{column} {error.check.error}"                    # about the whole column
        example = f", such as {cases.failure_case.iloc[0]}" if error.schema.name else ""
        return f"{column} {error.check.error} ({cases['index'].nunique()} wrong lines{example})"
    return f"{column}: {error}"


def read_observations(folder):
    """Without pandas.read_json, which would silently turn the text "5" into a number."""
    with open(folder / "observations.jsonl", encoding="utf-8") as lines:
        return pd.DataFrame([json.loads(line) for line in lines])


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--table", type=Path, default=TRAINING_DIR / "training_table.csv")
    args = parser.parse_args()
    table = pd.read_csv(args.table, dtype={"road": str})
    found = broken_rules(table, TABLE)
    if found:
        sys.exit(f"{args.table} refused: {'; '.join(found)}")
    print(f"{args.table} is good: {len(table)} lines, {len(TABLE.columns)} columns, {table.day.nunique()} days")


if __name__ == "__main__":
    main()
