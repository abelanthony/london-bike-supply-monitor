# London Bike Share Live Dashboard

**Live dashboard:** https://abelanthony.github.io/london-bike-supply-monitor/

A self-updating monitor of bike supply across London's Santander Cycles network (about 800 docking stations). Every 15 minutes it pulls TfL's open data, stores a snapshot, computes the dashboard metrics in SQL, checks alert rules, and republishes the page. It runs entirely on free GitHub infrastructure.

## Why
Bike-share has the same core problem as ride-hailing: supply has to be in the right place before demand appears. London-wide numbers usually look healthy (around 5% of stations empty), while individual areas can drain past 40% at peak times. This dashboard shows **where** supply is short, compares it with yesterday, last week and last month, and alerts when it crosses a threshold.

## What it shows
- **KPIs:** bikes and e-bikes available, stations reporting, % of stations empty and full, bikes and free slots per station, docks out of service
- **Station map** coloured by bikes ready or slots free
- **Empty stations through the day**, today vs yesterday / same day last week / same day last month
- **Bikes available through the day** (classic vs e-bikes)
- **Areas running out of bikes**, with the change over the last hour
- **Tube status**, since disruption pushes riders onto bikes
- **Performance over time**: daily, weekly and monthly averages, for London or any area
- **Alert rules and alert log**

## How it works
```
GitHub Actions (every 15 min)
  └─ python -m src.main
       1. src/tfl.py              call TfL BikePoint + Line Status APIs
       2. src/snapshot.py         summarise to city + area level, append to data/*.csv
       3. src/queries.py          load history into SQLite, run the dashboard SQL
       4. src/alerts.py           check config/alert_rules.json, notify on change (Telegram + email)
       5. src/build_dashboard.py  write docs/dashboard.json
  └─ commit data back to the repo → GitHub Pages serves docs/
```

## Design decisions
- **Three storage levels.** Station-level data would be about 77,000 rows a day, so history is stored at city and area level, and only the latest station snapshot is kept (for the map).
- **Timestamps in UTC**, converted to London time only for display, so BST changes never break "same time last week".
- **Comparisons use the closest reading within 10 minutes.** Scheduled runs drift, and if no reading is close enough the page shows "collecting data" rather than a misleading number. "Last month" means 28 days back, so it's always the same weekday.
- **Averages, not sums, over time.** Bikes in docks is a level (stock), not an event (flow).
- **Alerts fire once and clear once.** State is kept in `data/alert_state.json`, so a rule that stays broken doesn't message every 15 minutes.
- **Rules are data.** Add or change a rule by editing `config/alert_rules.json`; no code change needed.

## Definitions
| Metric | Definition |
|---|---|
| Station empty | 0 bikes available |
| Station full | 0 free docks |
| Docks out of service | total docks − bikes − free docks |
| Area | text after the comma in the TfL station name, e.g. "River Street, Clerkenwell" → Clerkenwell |

## Run it yourself
```bash
pip install -r requirements.txt
python -m src.main
```
Optional environment variables: `TFL_APP_KEY`, `TELEGRAM_TOKEN`, `TELEGRAM_CHAT_ID`, `GMAIL_ADDRESS`, `GMAIL_APP_PASSWORD`, `ALERT_EMAIL_TO`. Missing ones are skipped.

## Data
Powered by TfL Open Data (Open Government Licence). See TfL's open data terms for attribution details.

Built by [Abel Anthony](https://www.linkedin.com/in/abelanthony-9424b2b8).
