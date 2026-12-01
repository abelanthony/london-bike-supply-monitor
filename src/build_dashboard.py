"""Lesson 5: package every number the page needs into docs/dashboard.json."""
import json
import os

import pandas as pd

from src.queries import AREAS, COMPARE, LATEST, sql

DATA = "data"
OUT = "docs/dashboard.json"
HISTORY_OUT = "docs/history.json"
LONDON = "Europe/London"
METRICS = ["classic", "ebikes", "stations", "pct_empty", "pct_full", "bikes_per_station", "slots_per_station"]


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


def add_metrics(df):
    """The same metrics for London and for each area. pct_full per area only exists from
    the day full_stations started being saved; earlier rows stay blank (null)."""
    df["classic"] = df["bikes"] - df["ebikes"]
    df["bikes_per_station"] = df["bikes"] / df["stations"]
    df["slots_per_station"] = df["empty_docks"] / df["stations"]
    if "empty_stations" in df:
        df["pct_empty"] = 100 * df["empty_stations"] / df["stations"]
        df["pct_full"] = 100 * df["full_stations"] / df["stations"] if "full_stations" in df else float("nan")
    return df


def records(df):
    """DataFrame → list of dicts, with blanks as JSON null (json.dump can't write NaN)."""
    return json.loads(df.to_json(orient="records"))


def history(con):
    """Average of every metric per day, week and month, for London and each area.
    Returns (completed, current): completed periods go to history.json (rewritten once a day),
    the current, still-in-progress period goes to dashboard.json (every 15 minutes)."""
    hist = add_metrics(sql(con, "SELECT * FROM city"))
    hist["ts"] = to_london(hist["ts"])
    hist = hist.set_index("ts")

    ah = add_metrics(sql(con, "SELECT * FROM area"))
    ah["ts"] = to_london(ah["ts"])

    now = hist.index.max()                    # time of the latest reading (London), not the computer clock
    completed = {"history": {}, "area_history": {}}
    current = {"history": {}, "area_history": {}}
    for name, freq in [("daily", "D"), ("weekly", "W-SUN"), ("monthly", "M")]:
        start_now = now.to_period(freq).start_time.strftime("%Y-%m-%d")    # e.g. this week's Monday

        g = hist.groupby(hist.index.to_period(freq))[METRICS].mean().round(2)
        g.index = g.index.start_time.strftime("%Y-%m-%d")
        g = g.reset_index(names="period")

        a = (ah.groupby([ah["ts"].dt.to_period(freq), "area"])[METRICS]
               .mean().round(2).reset_index())
        a["ts"] = a["ts"].dt.start_time.dt.strftime("%Y-%m-%d")
        a = a.rename(columns={"ts": "period"})

        completed["history"][name] = records(g[g["period"] < start_now])
        completed["area_history"][name] = records(a[a["period"] < start_now])
        current["history"][name] = records(g[g["period"] >= start_now])
        current["area_history"][name] = records(a[a["period"] >= start_now])
    completed["through"] = (now.normalize() - pd.Timedelta(days=1)).strftime("%Y-%m-%d")   # last complete day
    return completed, current


def write_history(completed):
    """Rewrite history.json only when a new day has completed, so the repo doesn't store
    a fresh copy of a growing file every 15 minutes."""
    if os.path.exists(HISTORY_OUT):
        try:
            with open(HISTORY_OUT) as f:
                if json.load(f).get("through") == completed["through"]:
                    return
        except (ValueError, OSError):
            pass                                         # unreadable file: rewrite it
    with open(HISTORY_OUT, "w") as f:
        json.dump(completed, f, separators=(",", ":"), default=str)
    print(f"Saved {HISTORY_OUT}: {os.path.getsize(HISTORY_OUT) / 1024:.0f} KB (through {completed['through']})")


def build(con, rules_status, tube):
    latest = sql(con, LATEST).iloc[0]

    stations = pd.read_csv(f"{DATA}/stations_latest.csv")
    stations[["lat", "lon"]] = stations[["lat", "lon"]].round(5)

    areas = sql(con, AREAS)
    areas["bikes_change_1h"] = areas["bikes_change_1h"].astype("Int64")   # keep blanks as null

    log = []
    if os.path.exists(f"{DATA}/alert_log.csv"):
        log = pd.read_csv(f"{DATA}/alert_log.csv").tail(50).iloc[::-1].to_dict("records")

    completed, current = history(con)
    dashboard = {
        "updated_at":   latest["ts"],
        "kpis":         kpis(latest),
        "compare":      compare(con),
        "areas":        json.loads(areas.to_json(orient="records")),
        "stations":     stations[["name", "area", "lat", "lon", "bikes", "ebikes", "empty_docks", "docks"]].to_dict("records"),
        "day":          {k: day_series(con, d) for k, d in [("today", 0), ("yesterday", 1), ("last_week", 7), ("last_month", 28)]},
        "history_current": current,                    # today / this week / this month, still in progress
        "alert_log":    log,
        "rules":        rules_status,
        "tube":         tube,
    }
    os.makedirs("docs", exist_ok=True)
    with open(OUT, "w") as f:
        json.dump(dashboard, f, separators=(",", ":"), default=str)
    print(f"Saved {OUT}: {os.path.getsize(OUT) / 1024:.0f} KB")

    write_history(completed)                            # completed periods, once a day
