"""Lesson 2: summarise each reading and save it to the history files."""
import os

import pandas as pd

DATA = "data"


def summarise(df, ts):
    """Turn one station-level reading into a city row and area rows, stamped with time ts."""
    city = pd.DataFrame([{
        "ts":                ts,
        "stations":          len(df),
        "bikes":             df["bikes"].sum(),
        "ebikes":            df["ebikes"].sum(),
        "empty_docks":       df["empty_docks"].sum(),
        "docks":             df["docks"].sum(),
        "unavailable_docks": df["unavailable_docks"].sum(),
        "pct_empty":         round((df["bikes"] == 0).mean() * 100, 2),
        "pct_full":          round((df["empty_docks"] == 0).mean() * 100, 2),
    }])
    area = (df.groupby("area")
              .agg(stations=("station_id", "count"),
                   bikes=("bikes", "sum"),
                   ebikes=("ebikes", "sum"),
                   empty_docks=("empty_docks", "sum"),
                   empty_stations=("bikes", lambda s: (s == 0).sum()))
              .reset_index())
    area.insert(0, "ts", ts)
    return city, area


def save(city, area, stations):
    os.makedirs(DATA, exist_ok=True)
    for frame, name in [(city, "city_snapshots.csv"), (area, "area_snapshots.csv")]:
        path = f"{DATA}/{name}"
        frame.to_csv(path, mode="a", header=not os.path.exists(path), index=False)
    stations.to_csv(f"{DATA}/stations_latest.csv", index=False)   # overwrite: the map only needs "now"


def now_utc():
    """One timestamp per run, always in UTC (London time is only used for display)."""
    return pd.Timestamp.now(tz="UTC").floor("min")
