"""Date, schedule and key normalization for the standalone demo."""
import re
import warnings
from datetime import date, datetime, timedelta
import pandas as pd
from openpyxl.utils.datetime import WINDOWS_EPOCH, from_excel

DATE_DAY_FIRST = True

def normalize_key(value):
    return re.sub(r"[^a-z0-9]", "", str(value).strip().lower())

def get_batch_dates(today_date):
    from app.domain.policy import review_window
    return review_window(today_date)

def parse_to_date(value, epoch=WINDOWS_EPOCH):
    """Handle Excel dates/serials and day-first text, preserving ISO date order."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, date):
        return None if pd.isna(value) else date(value.year, value.month, value.day)
    text = str(value).strip()
    if not text or text.lower() in {"nan", "nat", "none"}:
        return None
    if re.fullmatch(r"\d+(?:\.\d+)?", text):
        try:
            serial = float(text)
            if 1 <= serial < 2958466:
                parsed = from_excel(serial, epoch=epoch)
                return parsed.date() if isinstance(parsed, datetime) else None
        except (ValueError, OverflowError, TypeError):
            pass
        return None
    try:
        # dayfirst=True must not reinterpret 2026-10-05 as 10 May.
        iso_date = re.match(r"^(\d{4})[-/](\d{1,2})[-/](\d{1,2})(?:\D|$)", text)
        if iso_date:
            return date(*(int(part) for part in iso_date.groups()))
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            parsed = pd.to_datetime(text, errors="coerce", dayfirst=DATE_DAY_FIRST)
        return None if pd.isna(parsed) else parsed.date()
    except (ValueError, TypeError, OverflowError):
        return None
