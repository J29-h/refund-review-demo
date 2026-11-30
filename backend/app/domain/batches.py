"""Scheduled-window checks use Transaction Date, not table position."""
from app.domain.classification import scheduled_dates
from app.domain.normalization import parse_to_date


def batch_context(prepared, uploaded_at, timezone="UTC"):
    window = scheduled_dates(uploaded_at, timezone)
    valid_dates = sorted(r.transaction_date for r in prepared.records if r.transaction_date is not None)
    matched = [d for d in valid_dates if d.isoformat() in window]
    return {
        "scheduled_dates": window,
        "outside_schedule": not bool(window),
        "transaction_date_start": valid_dates[0] if valid_dates else None,
        "transaction_date_end": valid_dates[-1] if valid_dates else None,
        "latest_batch_date_start": matched[0] if matched else None,
        "latest_batch_date_end": matched[-1] if matched else None,
        "scheduled_rows": len(matched),
        "outside_window_rows": len(valid_dates) - len(matched) if window else 0,
    }


def export_highlight(transaction_date, record_age, window_dates):
    """Historical/invalid/out-of-window rows stay white, even within newest data."""
    parsed = parse_to_date(transaction_date)
    return record_age == "NEW" and parsed is not None and parsed.isoformat() in window_dates
