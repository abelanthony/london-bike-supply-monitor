"""Lesson 3: the dashboard numbers in SQL (SQLite)."""
import sqlite3

import pandas as pd

DATA = "data"


def connect():
    """Load the history CSVs into an in-memory SQLite database."""
    con = sqlite3.connect(":memory:")
    pd.read_csv(f"{DATA}/city_snapshots.csv").to_sql("city", con, index=False)
    pd.read_csv(f"{DATA}/area_snapshots.csv").to_sql("area", con, index=False)
    return con


def sql(con, query, **params):
    return pd.read_sql(query, con, params=params)


LATEST = "SELECT * FROM city ORDER BY ts DESC LIMIT 1"

# now vs the closest reading to (now + offset), within 10 minutes
COMPARE = """
WITH now AS (
    SELECT * FROM city ORDER BY ts DESC LIMIT 1
),
past AS (
    SELECT c.*,
           ABS(strftime('%s', c.ts) - strftime('%s', datetime(n.ts, :offset))) AS gap_seconds
    FROM city c, now n
    WHERE ABS(strftime('%s', c.ts) - strftime('%s', datetime(n.ts, :offset))) <= 600
    ORDER BY gap_seconds
    LIMIT 1
)
SELECT n.ts           AS now_ts,
       p.ts           AS compare_ts,
       p.bikes        AS bikes_then,
       p.ebikes       AS ebikes_then,
       p.empty_docks  AS empty_docks_then,
       p.pct_empty    AS pct_empty_then,
       p.pct_full     AS pct_full_then
FROM now n
LEFT JOIN past p ON 1 = 1
"""

# areas now, ranked by share of empty stations, with the change in bikes over the last hour
AREAS = """
WITH latest AS (
    SELECT * FROM area WHERE ts = (SELECT MAX(ts) FROM area)
),
hour_ago_ts AS (
    SELECT ts
    FROM (SELECT DISTINCT ts FROM area)
    WHERE ABS(strftime('%s', ts) - strftime('%s', datetime((SELECT MAX(ts) FROM area), '-1 hour'))) <= 600
    ORDER BY ABS(strftime('%s', ts) - strftime('%s', datetime((SELECT MAX(ts) FROM area), '-1 hour')))
    LIMIT 1
),
hour_ago AS (
    SELECT area, bikes FROM area WHERE ts = (SELECT ts FROM hour_ago_ts)
)
SELECT l.area,
       l.stations,
       l.bikes,
       l.empty_docks,
       l.empty_stations,
       ROUND(100.0 * l.empty_stations / l.stations, 1) AS pct_empty,
       l.bikes - h.bikes                               AS bikes_change_1h
FROM latest l
LEFT JOIN hour_ago h ON h.area = l.area
WHERE l.stations >= 5
ORDER BY pct_empty DESC, l.bikes ASC
"""

# every area at the latest reading, for area-level alert rules
AREAS_NOW = """
SELECT area,
       bikes,
       ebikes,
       ROUND(100.0 * empty_stations / stations, 2) AS pct_empty
FROM area
WHERE ts = (SELECT MAX(ts) FROM area)
"""
