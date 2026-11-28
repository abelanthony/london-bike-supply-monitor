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


def load_rules():
    with open(RULES_FILE) as f:
        return json.load(f)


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
def check(rule, latest):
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


def run_alerts(latest, rules):
    """Check every rule; message only when a rule starts or stops being broken."""
    state = load_state()
    results = []
    for rule in rules:
        broken, value = check(rule, latest)
        was_broken = state.get(rule["id"], False)

        if broken and not was_broken:
            notify(f"🚨 ALERT: {rule['name']}", f"Now: {value}")
            log_alert(latest["ts"], rule, "opened", value)
            print("SENT open: ", rule["name"])
        elif was_broken and not broken:
            notify(f"✅ CLEARED: {rule['name']}", f"Now: {value}")
            log_alert(latest["ts"], rule, "cleared", value)
            print("SENT clear:", rule["name"])

        state[rule["id"]] = broken
        results.append({**rule, "value": float(value), "firing": broken})
    save_state(state)
    return results
