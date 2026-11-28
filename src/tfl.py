"""Lesson 1: get live data from TfL."""
import os

import pandas as pd
import requests

TFL = "https://api.tfl.gov.uk"


def _params():
    key = os.environ.get("TFL_APP_KEY")          # optional; makes the API more reliable
    return {"app_key": key} if key else {}


def get_stations():
    """Call TfL and return one row per working docking station."""
    data = requests.get(f"{TFL}/BikePoint", params=_params(), timeout=60).json()
    rows = []
    for p in data:
        props = {x["key"]: x["value"] for x in p["additionalProperties"]}
        rows.append({
            "station_id":  p["id"],
            "name":        p["commonName"],
            "area":        p["commonName"].split(",")[-1].strip(),
            "lat":         p["lat"],
            "lon":         p["lon"],
            "bikes":       int(props.get("NbBikes", 0)),
            "ebikes":      int(props.get("NbEBikes", 0)),
            "empty_docks": int(props.get("NbEmptyDocks", 0)),
            "docks":       int(props.get("NbDocks", 0)),
            "installed":   props.get("Installed") == "true",
            "locked":      props.get("Locked") == "true",
        })
    df = pd.DataFrame(rows)
    df["unavailable_docks"] = df["docks"] - df["bikes"] - df["empty_docks"]
    return df[df["installed"] & ~df["locked"]]


def get_tube_status():
    """Current status of every Tube line, e.g. Central: Severe delays."""
    data = requests.get(f"{TFL}/Line/Mode/tube/Status", params=_params(), timeout=60).json()
    lines = []
    for line in data:
        statuses = line.get("lineStatuses") or [{}]
        worst = min(statuses, key=lambda s: s.get("statusSeverity", 10))   # lower number = worse
        lines.append({"line": line["name"], "status": worst.get("statusSeverityDescription", "Unknown")})
    return lines
