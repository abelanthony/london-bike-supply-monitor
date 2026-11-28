"""Lesson 5: package every number the page needs into docs/dashboard.json."""
import json
import os

import pandas as pd

from src.queries import AREAS, COMPARE, LATEST, sql

DATA = "data"
OUT = "docs/dashboard.json"
LONDON = "Europe/London"
METRICS = ["bikes", "ebikes", "stations", "pct_empty", "pct_full", "bikes_per_station", "slots_per_station"]


def to_london(ts_series):
    return pd.to_datetime(ts_series, utc=True).dt.tz_convert(LONDON).dt.tz_localize(None)


def kpis(latest):
    return {
        "bikes":             int(latest["bikes"]),
        "ebikes":            int(latest["ebikes"]),
        "stations":          int(latest["stations"]),
        "pct_empty":         float(latest["pct_empty"]),
        "pct_full":          float(latest["pct_full"]),
        "empty_docks":       int(latest["empty_docks"]),
        "unavailable_docks": int(latest["unavailable_docks"]),
        "bikes_per_station": round(latest["bikes"] / latest["stations"], 1),
        "slots_per_station": round(latest["empty_docks"] / latest["stations"], 1),
    }


def compare(con):
    out = {}
    for name, off in [("yesterday", "-1 day"), ("last_week", "-7 days"), ("last_month", "-28 days")]:
        r = sql(con, COMPARE, offset=off).iloc[0]
        if pd.isna(r["bikes_then"]):
            out[name] = None                                   # → page shows "collecting data"
        else:
            out[name] = {col: float(r[col]) for col in r.index if col.endswith("_then")}
    return out


def day_series(con, days_back):
    df = sql(con, "SELECT ts, bikes, ebikes, pct_empty, pct_full FROM city ORDER BY ts")
    df["ts"] = to_london(df["ts"])
    day = pd.Timestamp.now(tz=LONDON).tz_localize(None).normalize() - pd.Timedelta(days=days_back)
    df = df[df["ts"].dt.normalize() == day].copy()
    df["time"] = df["ts"].dt.strftime("%H:%M")
    return df.drop(columns="ts").to_dict("records")


def history(con):
    hist = sql(con, "SELECT * FROM city")
    hist["ts"] = to_london(hist["ts"])
    hist = hist.set_index("ts")
    hist["bikes_per_station"] = hist["bikes"] / hist["stations"]
    hist["slots_per_station"] = hist["empty_docks"] / hist["stations"]

    ah = sql(con, "SELECT * FROM area")
    ah["ts"] = to_london(ah["ts"])
    ah["pct_empty"] = 100 * ah["empty_stations"] / ah["stations"]

    city_h, area_h = {}, {}
    for name, freq, n in [("daily", "D", 30), ("weekly", "W-SUN", 12), ("monthly", "M", 12)]:
        g = hist.groupby(hist.index.to_period(freq))[METRICS].mean().round(2)
        g.index = g.index.start_time.strftime("%Y-%m-%d")
        city_h[name] = g.reset_index(names="period").tail(n).to_dict("records")

        a = (ah.groupby([ah["ts"].dt.to_period(freq), "area"])[["bikes", "pct_empty"]]
               .mean().round(2).reset_index())
        a["ts"] = a["ts"].dt.start_time.dt.strftime("%Y-%m-%d")
        keep = sorted(a["ts"].unique())[-n:]                     # same window as the London chart
        area_h[name] = a[a["ts"].isin(keep)].rename(columns={"ts": "period"}).to_dict("records")
    return city_h, area_h


def build(con, rules_status, tube):
    latest = sql(con, LATEST).iloc[0]

    stations = pd.read_csv(f"{DATA}/stations_latest.csv")
    stations[["lat", "lon"]] = stations[["lat", "lon"]].round(5)

    areas = sql(con, AREAS)
    areas["bikes_change_1h"] = areas["bikes_change_1h"].astype("Int64")   # keep blanks as null

    log = []
    if os.path.exists(f"{DATA}/alert_log.csv"):
        log = pd.read_csv(f"{DATA}/alert_log.csv").tail(50).iloc[::-1].to_dict("records")

    city_h, area_h = history(con)
    dashboard = {
        "updated_at":   latest["ts"],
        "kpis":         kpis(latest),
        "compare":      compare(con),
        "areas":        json.loads(areas.to_json(orient="records")),
        "stations":     stations[["name", "area", "lat", "lon", "bikes", "ebikes", "empty_docks", "docks"]].to_dict("records"),
        "day":          {k: day_series(con, d) for k, d in [("today", 0), ("yesterday", 1), ("last_week", 7), ("last_month", 28)]},
        "history":      city_h,
        "area_history": area_h,
        "alert_log":    log,
        "rules":        rules_status,
        "tube":         tube,
    }
    os.makedirs("docs", exist_ok=True)
    with open(OUT, "w") as f:
        json.dump(dashboard, f, separators=(",", ":"), default=str)
    print(f"Saved {OUT}: {os.path.getsize(OUT) / 1024:.0f} KB")
