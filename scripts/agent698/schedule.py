"""Attribute bounded GitHub cron arrivals to a single UTC mission hour."""

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

CONFIG = json.loads((Path(__file__).resolve().parents[2] / "gateway/lib/mission-schedule.json").read_text())
CRONS = (CONFIG["primary"], CONFIG["fallback"])


def scheduled_hour(cron, created_at):
    if cron not in CRONS or not created_at:
        raise ValueError("Missing or unexpected GitHub schedule evidence")
    created = datetime.fromisoformat(created_at)
    if created.utcoffset() != timedelta(0):
        raise ValueError("GitHub schedule timestamps must be UTC")
    created = created.astimezone(UTC)
    nominal = created.replace(minute=int(cron.split()[0]), second=0, microsecond=0)
    if nominal > created:
        nominal -= timedelta(hours=1)
    if (created - nominal).total_seconds() > CONFIG["max_arrival_delay_minutes"] * 60:
        return None
    return nominal.replace(minute=0).isoformat(timespec="seconds")
