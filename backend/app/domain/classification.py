"""Pure rules; no database, filesystem, or HTTP side effects."""
import re
from time import perf_counter
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Optional
from zoneinfo import ZoneInfo

from app.domain.errors import BusinessError
from app.domain.normalization import get_batch_dates, normalize_key, parse_to_date
from app.domain.policy import PRIORITY_CODE

FIELDS = {
    "Order ID": ["ORDER_ID", "order id"],
    "Reference Retrieval Number (RRN)": ["RRN", "reference retrieval number"],
    "Transaction Amount (amount only)": ["Amount", "Transaction Amount"],
    "Transaction Date": ["Date", "transaction_date"],
    "Transaction Type": ["transaction_type"],
    "Transaction Gateway Response Code": ["gateway_response", "gateway response code"],
    "Acquirer Response Code": ["acquirer_response_code", "acquirer response"],
}
ALIASES = {normalize_key(alias): field for field, aliases in FIELDS.items() for alias in [field, *aliases]}


def normalize_headers(headers):
    normalized = [ALIASES.get(normalize_key(h), str(h).strip()) for h in headers]
    duplicates = sorted({h for h in normalized if normalized.count(h) > 1})
    if duplicates:
        raise BusinessError("ambiguous_columns", {"columns": duplicates})
    missing = sorted(set(FIELDS) - set(normalized))
    if missing:
        raise BusinessError("missing_columns", {"columns": missing})
    return normalized


def normalize_code(value):
    raw = str(value or "").strip()
    # Accept spreadsheet numeric representations without losing 05-style codes.
    if re.fullmatch(r"\d+(?:\.0+)?", raw):
        return str(int(raw.split(".")[0])).zfill(2)
    # Do not interpret arbitrary error labels/titles as a valid numeric code.
    return raw.upper() or "EMPTY"


def parse_amount(raw):
    try:
        value = Decimal(raw.strip())
        if not value.is_finite() or abs(value) >= Decimal("1e18"):
            return None
        # Retain raw text rather than silently rounding excessive precision.
        return value if value.as_tuple().exponent >= -6 else None
    except (InvalidOperation, ValueError):
        return None


@dataclass(frozen=True)
class PreparedTransaction:
    order_id: str
    rrn: str
    amount_raw: str
    transaction_amount: Optional[Decimal]
    transaction_date: Optional[date]
    transaction_date_raw: str
    transaction_type: str
    gateway_response: str
    acquirer_response_code: str
    error_code: str
    workflow: str
    source_row: int
    source_sheet: Optional[str] = None


@dataclass(frozen=True)
class PreparedBatch:
    records: tuple[PreparedTransaction, ...]
    total_rows: int
    approved_rows: int
    invalid_dates: int
    invalid_amounts: int
    preparation_seconds: float = 0.0
    excluded_rows: int = 0
    excluded_priority_rows: int = 0
    non_refund_rows: int = 0

    @property
    def priority_rows(self):
        return sum(r.workflow == "PRIORITY" for r in self.records)


def prepare_rows(headers, rows, source_row_start=2, source_sheet=None):
    """Rows must be original string cells from a validated file adapter.

    CSV/XLSX byte adapters and upload confirmation belong to phase 2.
    Neither preview nor these pure rules writes any data.
    """
    started = perf_counter()
    columns = normalize_headers(headers)
    records, total, approved, bad_dates, bad_amounts = [], 0, 0, 0, 0
    non_refund, non_refund_priority = 0, 0
    for source_row, values in enumerate(rows, source_row_start):
        if len(values) != len(columns):
            raise BusinessError("invalid_row_width", {"row": source_row})
        if any(v is not None and not isinstance(v, (str, date)) for v in values):
            raise BusinessError("string_cells_required", {"row": source_row})
        row = dict(zip(columns, ["" if v is None else str(v) for v in values]))
        if not any(v.strip() for v in row.values()):
            continue
        total += 1
        gateway = row["Transaction Gateway Response Code"]
        if gateway.strip().casefold() == "approved":
            approved += 1
            continue
        # Approved rows are counted separately, so exclusions never overlap.
        if row["Transaction Type"].strip().casefold() != "refund":
            non_refund += 1
            non_refund_priority += row["Acquirer Response Code"].strip() == PRIORITY_CODE
            continue
        raw_date = row["Transaction Date"]
        parsed = parse_to_date(raw_date)
        raw_amount = row["Transaction Amount (amount only)"]
        amount = parse_amount(raw_amount)
        raw_code = row["Acquirer Response Code"]
        code = normalize_code(raw_code)
        workflow = "PRIORITY" if raw_code.strip() == PRIORITY_CODE else "OTHER"
        # Routing is literal: a variant such as 091 or 91.0 is not the priority code 91.
        # Keep such raw variants distinct even if generic normalization is numeric.
        if workflow == "OTHER" and code == normalize_code(PRIORITY_CODE):
            code = raw_code.strip().upper()
        if len(code) > 255:
            raise BusinessError("invalid_error_code", {"row": source_row})
        bad_dates += parsed is None
        bad_amounts += amount is None
        records.append(PreparedTransaction(
            row["Order ID"], row["Reference Retrieval Number (RRN)"], raw_amount,
            amount, parsed, raw_date, row["Transaction Type"], gateway, raw_code,
            code, workflow, source_row, source_sheet,
        ))
    if total == 0:
        raise BusinessError("empty_file")
    return PreparedBatch(tuple(records), total, approved, bad_dates, bad_amounts,
                         perf_counter() - started, excluded_rows=non_refund,
                         excluded_priority_rows=non_refund_priority, non_refund_rows=non_refund)


def scheduled_dates(uploaded_at: datetime, timezone="UTC"):
    if uploaded_at.tzinfo is None:
        raise BusinessError("timezone_required")
    dates = get_batch_dates(uploaded_at.astimezone(ZoneInfo(timezone)).date()) or set()
    return sorted(d.isoformat() for d in dates)
