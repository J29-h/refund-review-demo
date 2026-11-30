import os
import subprocess
import sys
from datetime import date

import pytest

from app.domain import policy


def test_default_review_days():
    assert policy.review_offsets(0) == (3, 2, 1)  # Monday covers Fri-Sun
    assert policy.review_offsets(2) == (2, 1)     # Wednesday covers Mon-Tue
    assert policy.review_offsets(4) == (2, 1)     # Friday covers Wed-Thu
    assert all(policy.review_offsets(day) is None for day in (1, 3, 5, 6))


def test_custom_review_days():
    weekdays = policy._parse_days("tue, sat")
    assert weekdays == (1, 5)
    assert policy.review_offsets(1, weekdays) == (3, 2, 1)
    assert policy.review_offsets(5, weekdays) == (4, 3, 2, 1)
    assert policy.review_offsets(0, weekdays) is None
    assert policy.review_offsets(3, policy._parse_days("thursday")) == (7, 6, 5, 4, 3, 2, 1)


def test_review_window_dates():
    monday = date(2026, 11, 30)
    assert policy.review_window(monday) == {date(2026, 11, 27), date(2026, 11, 28), date(2026, 11, 29)}


@pytest.mark.parametrize("raw", ["", " , ", "funday"])
def test_invalid_review_days_rejected(raw):
    with pytest.raises((ValueError, KeyError)):
        policy._parse_days(raw)


def test_priority_code_is_configurable():
    script = (
        "from app.domain.classification import prepare_rows\n"
        "h=['Order ID','Reference Retrieval Number (RRN)','Transaction Amount (amount only)','Transaction Date',"
        "'Transaction Type','Transaction Gateway Response Code','Acquirer Response Code']\n"
        "r=lambda c:['O-'+c,'R-'+c,'1','2026-11-01','Refund','Declined',c]\n"
        "p=prepare_rows(h,[r('05'),r('91')])\n"
        "print(sorted((t.error_code,t.workflow) for t in p.records))\n"
    )
    env = {**os.environ, "PRIORITY_CODE": "05"}
    out = subprocess.run([sys.executable, "-c", script], env=env, capture_output=True, text=True, check=True).stdout
    assert out.strip() == "[('05', 'PRIORITY'), ('91', 'OTHER')]"
