from src import alerts, build_dashboard, queries, snapshot, tfl


def main():
    ts = snapshot.now_utc()
    stations = tfl.get_stations()
    city, area = snapshot.summarise(stations, ts)
    snapshot.save(city, area, stations)
    print(ts, "| bikes:", int(city["bikes"][0]), "| empty stations:", float(city["pct_empty"][0]), "%")

    try:
        tube = tfl.get_tube_status()
    except Exception as e:                   # Tube status is a bonus; never block the bike data
        print("Tube status failed:", e)
        tube = []

    con = queries.connect()
    latest = queries.sql(con, queries.LATEST).iloc[0].to_dict()
    latest["tube_severe"] = sum(1 for t in tube if "severe" in t["status"].lower() or "suspended" in t["status"].lower())

    rules_status = alerts.run_alerts(latest, alerts.load_rules())
    build_dashboard.build(con, rules_status, tube)


if __name__ == "__main__":
    main()
