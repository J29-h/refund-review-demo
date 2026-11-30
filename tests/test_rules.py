from datetime import date, datetime, timezone

import pytest

from app.domain.classification import FIELDS, normalize_code, normalize_headers, prepare_rows, scheduled_dates
from app.domain.errors import BusinessError

HEADERS = list(FIELDS)


def row(code="05", gateway="Declined", day="2026-10-05", amount="100.25"):
    return ["000123", "000000456", amount, day, "Refund", gateway, code]


@pytest.mark.parametrize("gateway", ["Approved", "approved", "APPROVED", " Approved "])
def test_approved_exclusion(gateway):
    batch = prepare_rows(HEADERS, [row(gateway=gateway), row()])
    assert batch.total_rows == 2 and batch.approved_rows == 1 and len(batch.records) == 1


@pytest.mark.parametrize("raw,expected", [("5", "05"), ("05", "05"), ("91", "91"), ("091", "91"), ("91.0", "91"), ("", "EMPTY"), (" x1 ", "X1")])
def test_code_normalization(raw, expected):
    assert normalize_code(raw) == expected


def test_priority_separation_and_duplicates():
    batch = prepare_rows(HEADERS, [row("91"), row("91.0"), row("05"), row("05"), row("")])
    assert batch.priority_rows == 1
    assert [r.error_code for r in batch.records if r.workflow == "OTHER"] == ["91.0", "05", "05", "EMPTY"]
    assert all(r.order_id == "000123" and r.rrn == "000000456" for r in batch.records)


def test_all_aliases_and_missing_ambiguous_headers():
    for field, aliases in FIELDS.items():
        for alias in aliases:
            names = [alias if h == field else h for h in HEADERS]
            assert normalize_headers(names) == HEADERS
    with pytest.raises(BusinessError) as missing:
        normalize_headers(HEADERS[:-1])
    assert missing.value.details["columns"] == ["Acquirer Response Code"]
    with pytest.raises(BusinessError, match="ambiguous_columns"):
        normalize_headers(HEADERS + ["ORDER_ID"])


def test_invalid_values_preserved_and_dates_parsed():
    batch = prepare_rows(HEADERS, [row(day="nonsense", amount="not an amount"), row(day="05/10/2026"), row(day="2026-10-05")])
    assert batch.invalid_dates == batch.invalid_amounts == 1
    assert batch.records[0].transaction_date is None
    assert batch.records[0].transaction_date_raw == "nonsense"
    assert batch.records[0].amount_raw == "not an amount"
    assert batch.records[1].transaction_date == batch.records[2].transaction_date == date(2026, 10, 5)


def test_empty_rows_bad_width_and_numeric_identifier_rejected():
    with pytest.raises(BusinessError, match="empty_file"):
        prepare_rows(HEADERS, [[""] * 7])
    with pytest.raises(BusinessError, match="invalid_row_width"):
        prepare_rows(HEADERS, [row()[:-1]])
    values = row()
    values[0] = 123
    with pytest.raises(BusinessError, match="string_cells_required"):
        prepare_rows(HEADERS, [values])


@pytest.mark.parametrize("instant,expected", [
    ("2026-10-26T09:00:00+00:00", ["2026-10-23", "2026-10-24", "2026-10-25"]),
    ("2026-10-28T09:00:00+00:00", ["2026-10-26", "2026-10-27"]),
    ("2026-10-30T09:00:00+00:00", ["2026-10-28", "2026-10-29"]),
    ("2026-10-25T23:00:00-02:00", ["2026-10-23", "2026-10-24", "2026-10-25"]),
    ("2026-10-27T09:00:00+00:00", []),
])
def test_schedule_in_configured_timezone(instant, expected):
    assert scheduled_dates(datetime.fromisoformat(instant)) == expected


def test_schedule_requires_timezone():
    with pytest.raises(BusinessError, match="timezone_required"):
        scheduled_dates(datetime(2026, 10, 26))
