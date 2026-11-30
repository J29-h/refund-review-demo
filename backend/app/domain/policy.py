"""Demonstration review policy, configurable through environment variables.

PRIORITY_CODE  Response code routed to the separate "Priority Errors" workflow
               and export. Every other code goes to "Other Errors". Default: 91.
REVIEW_DAYS    Comma-separated weekdays on which a review batch runs. Each run
               covers the days since the previous run day.
               Default: mon,wed,fri.
"""
import os
from datetime import timedelta

WEEKDAYS = {"mon": 0, "tue": 1, "wed": 2, "thu": 3, "fri": 4, "sat": 5, "sun": 6}


def _parse_code(raw):
    code = (raw or "").strip()
    if not code or len(code) > 255:
        raise ValueError("PRIORITY_CODE must be a non-empty response code")
    return code


def _parse_days(raw):
    days = sorted({WEEKDAYS[part.strip().lower()[:3]] for part in raw.split(",") if part.strip()})
    if not days:
        raise ValueError("REVIEW_DAYS must list at least one weekday, e.g. mon,wed,fri")
    return tuple(days)


PRIORITY_CODE = _parse_code(os.getenv("PRIORITY_CODE", "91"))
REVIEW_DAYS = _parse_days(os.getenv("REVIEW_DAYS", "mon,wed,fri"))


def review_offsets(weekday, review_days=REVIEW_DAYS):
    """Days back covered by a run on `weekday`, or None when it is not a review day."""
    if weekday not in review_days:
        return None
    earlier = [d for d in review_days if d < weekday]
    previous = earlier[-1] if earlier else review_days[-1]
    gap = (weekday - previous) % 7 or 7
    return tuple(range(gap, 0, -1))


def review_window(today, review_days=REVIEW_DAYS):
    offsets = review_offsets(today.weekday(), review_days)
    return None if offsets is None else {today - timedelta(days=n) for n in offsets}
