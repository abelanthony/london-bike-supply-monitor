"""Lesson 4: alert rules, fire once / clear once, Telegram + email.

Secrets come from environment variables (GitHub Actions secrets), not Colab's userdata.
If a secret is missing, that channel is skipped instead of crashing the run.
"""
import json
import os
import smtplib
from email.message import EmailMessage

import pandas as pd
import requests

DATA = "data"
STATE_FILE = f"{DATA}/alert_state.json"
LOG_FILE = f"{DATA}/alert_log.csv"
RULES_FILE = "config/alert_rules.json"


LABEL = {
    "pct_empty":   lambda r: f"stations empty above {r['threshold']:g}%",
    "pct_full":    lambda r: f"stations full above {r['threshold']:g}%",
    "ebikes":      lambda r: f"e-bikes below {r['threshold']:g}",
    "tube_severe": lambda r: f"{r['threshold'] + 1:g}+ Tube lines severely delayed",
}


def describe(rule):
    """Human-readable rule name, e.g. 'Clapham: stations empty above 20%'."""
    text = LABEL[rule["metric"]](rule)
    area = rule.get("area") or "All London"
    return f"{'London' if area == 'All London' else area}: {text}"


def load_rules():
    """Rules come from the Google Sheet (Lesson 7). Without it, use config/alert_rules.json.
    Returns None if the sheet can't be reached, so this run skips alerts instead of guessing."""
    url, key = os.environ.get("SHEET_URL"), os.environ.get("SHEET_KEY")
    if url and key:
        try:
            data = requests.get(url, params={"action": "rules", "key": key}, timeout=60).json()
            if not data.get("ok"):
                raise ValueError(data.get("error"))
            rules = data["rules"]
        except Exception as e:
            print("Could not read rules from the sheet, skipping alerts this run:", e)
            return None
    else:
        with open(RULES_FILE) as f:
            rules = json.load(f)
    for r in rules:
        r.setdefault("area", "All London")
        r.setdefault("email", "")
        r["name"] = describe(r)
    return rules


# ---------------------------------------------------------------- sending
def send_telegram(text):
    token, chat_id = os.environ.get("TELEGRAM_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if not (token and chat_id):
        print("Telegram not set up, skipped")
        return False
    r = requests.post(f"https://api.telegram.org/bot{token}/sendMessage",
                      data={"chat_id": chat_id, "text": text}, timeout=30)
    return r.json().get("ok", False)


def send_email(subject, body, to=None):
    sender = os.environ.get("GMAIL_ADDRESS")
    password = os.environ.get("GMAIL_APP_PASSWORD")
    to = to or os.environ.get("ALERT_EMAIL_TO")          # no recipient given → send to you
    if not (sender and password and to):
        print("Email not set up, skipped")
        return False
    msg = EmailMessage()
    msg["Subject"], msg["From"], msg["To"] = subject, sender, to
    msg.set_content(body)
    with smtplib.SMTP_SSL("smtp.gmail.com", 465) as server:
        server.login(sender, password)
        server.send_message(msg)
    return True


def notify(title, body):
    for send in (lambda: send_telegram(f"{title}\n{body}"), lambda: send_email(title, body)):
        try:
            send()
        except Exception as e:                     # one channel failing must not stop the run
            print("Notification failed:", e)


# ---------------------------------------------------------------- rules
def check(rule, latest, areas_now):
    """Value for the rule's area (or London), and whether the rule is broken."""
    if rule.get("area", "All London") != "All London":
        value = areas_now.get(rule["area"], {}).get(rule["metric"])
        if value is None:                     # area not in today's data
            return False, None
    else:
        value = latest[rule["metric"]]
    if rule["op"] == ">":
        broken = value > rule["threshold"]
    else:
        broken = value < rule["threshold"]
    return bool(broken), value


def load_state():
    if os.path.exists(STATE_FILE):
        with open(STATE_FILE) as f:
            return json.load(f)
    return {}                       # first run ever: nothing is broken yet


def save_state(state):
    with open(STATE_FILE, "w") as f:
        json.dump(state, f, indent=2)


def log_alert(ts, rule, event, value):
    row = pd.DataFrame([{"ts": ts, "rule_id": rule["id"], "rule_name": rule["name"],
                         "event": event, "value": value}])
    row.to_csv(LOG_FILE, mode="a", header=not os.path.exists(LOG_FILE), index=False)


DASHBOARD_URL = "https://abelanthony.github.io/london-bike-supply-monitor/"


def alert(rule, title, value):
    """Visitor rules → email to that visitor. Your rules (no email) → your Telegram + email."""
    body = f"Now: {value:g}\n\nDashboard: {DASHBOARD_URL}\nTo stop this alert, delete it in the Alert rules panel on the dashboard."
    if rule.get("email"):
        try:
            send_email(title, body, to=rule["email"])
        except Exception as e:
            print("Notification failed:", e)
    else:
        notify(title, body)


def run_alerts(latest, rules, areas_now):
    """Check every rule; message only when a rule starts or stops being broken."""
    state = load_state()
    results = []
    for rule in rules:
        broken, value = check(rule, latest, areas_now)
        was_broken = state.get(rule["id"], False)

        if value is not None:
            if broken and not was_broken:
                alert(rule, f"🚨 ALERT: {rule['name']}", value)
                log_alert(latest["ts"], rule, "opened", value)
                print("SENT open: ", rule["name"])
            elif was_broken and not broken:
                alert(rule, f"✅ CLEARED: {rule['name']}", value)
                log_alert(latest["ts"], rule, "cleared", value)
                print("SENT clear:", rule["name"])
            state[rule["id"]] = broken

        results.append({"id": rule["id"], "name": rule["name"], "metric": rule["metric"],    # no email: this is public
                        "area": rule.get("area", "All London"),
                        "value": None if value is None else float(value), "firing": broken})
    save_state(state)
    return results
