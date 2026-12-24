"""Reminder scheduling that can be tested without a desktop session."""
from __future__ import annotations
from datetime import datetime, timedelta, timezone

RULES = ('none', 'daily', 'weekly')

def parse_local(value: str) -> str:
    """Return an aware ISO timestamp from a local date/time input."""
    return datetime.strptime(value.strip(), '%Y-%m-%d %H:%M').astimezone().isoformat(timespec='minutes')

def next_due(iso_timestamp: str, rule: str, current: datetime | None = None) -> str | None:
    if rule not in RULES:
        raise ValueError('Unsupported repeat rule')
    if rule == 'none':
        return None
    due = datetime.fromisoformat(iso_timestamp)
    if due.tzinfo is None:
        raise ValueError('Reminder needs a timezone')
    current = current or datetime.now(timezone.utc)
    step = timedelta(days=1 if rule == 'daily' else 7)
    while due <= current:
        due += step
    return due.isoformat(timespec='minutes')
