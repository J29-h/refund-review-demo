"""Read manually maintained four-column error workbooks as historical rows."""
import io
import re
import zipfile
from time import perf_counter

from openpyxl import load_workbook

from app.domain.classification import ALIASES, PreparedBatch, PreparedTransaction, normalize_code, parse_amount
from app.domain.errors import BusinessError
from app.domain.normalization import normalize_key, parse_to_date
from app.domain.policy import PRIORITY_CODE
from app.services.file_service import MAX_BYTES, MAX_ROWS

REQUIRED = ['Order ID', 'Reference Retrieval Number (RRN)', 'Transaction Amount (amount only)', 'Transaction Date']
ARABIC = {'رقم الطلب': REQUIRED[0], 'الرقم المرجعي': REQUIRED[1], 'المبلغ': REQUIRED[2], 'التاريخ': REQUIRED[3]}


def sheet_error_code(title):
    match = re.fullmatch(r'\s*(?:(?:Error(?:\s+Code)?|خطأ|كود\s+الخطأ)\s*[:\-]?\s*)?(\d{1,255})\s*', title, re.I)
    if not match:
        return None
    raw = match[1]
    code = normalize_code(raw)
    # Literal variants (e.g. 091 for priority code 91) must never be rerouted to Priority Errors.
    priority = normalize_code(PRIORITY_CODE)
    return raw if code == priority and raw != PRIORITY_CODE else code


def columns_for(values):
    columns = {}
    for index, value in enumerate(values):
        text = str(value or '').strip()
        name = ARABIC.get(text, ALIASES.get(normalize_key(text)))
        if name in REQUIRED:
            if name in columns:
                raise BusinessError('ambiguous_columns', {'columns': [name]})
            columns[name] = index
    return columns if all(name in columns for name in REQUIRED) else None


def historical_cell(cell, field, epoch):
    value = cell.value
    numeric_id = field in REQUIRED[:2] and isinstance(value, (int, float)) and not isinstance(value, bool)
    if numeric_id and float(value).is_integer():
        value = str(int(value))
        if re.fullmatch(r'0+', cell.number_format or ''):
            value = value.zfill(len(cell.number_format))
    if field == REQUIRED[3] and isinstance(value, (int, float)):
        parsed = parse_to_date(value, epoch)
        value = parsed.isoformat() if parsed else str(value)
    return '' if value is None else str(value), numeric_id


def parse_historical_file(payload, filename, kind):
    if kind not in {'historical-priority', 'historical-other'}:
        raise BusinessError('invalid_file')
    if not filename.lower().endswith('.xlsx'):
        raise BusinessError('historical_xlsx_required')
    if not payload:
        raise BusinessError('empty_file')
    if len(payload) > MAX_BYTES:
        raise BusinessError('file_too_large')
    started = perf_counter()
    try:
        with zipfile.ZipFile(io.BytesIO(payload)) as archive:
            entries = archive.infolist()
            if len(entries) > 1000 or sum(entry.file_size for entry in entries) > 100 * 1024 * 1024:
                raise BusinessError('file_too_large')
        workbook = load_workbook(io.BytesIO(payload), read_only=True, data_only=False)
        records, bad_dates, bad_amounts, numeric_ids, scanned, approved = [], 0, 0, 0, 0, 0
        sheets = []
        try:
            for sheet in workbook:
                if sheet.max_column and sheet.max_column > 256:
                    raise BusinessError('invalid_file', {'sheet': sheet.title})
                header, found, has_values = None, None, False
                for number, cells in enumerate(sheet.iter_rows(), 1):
                    if number > 30:
                        break
                    values = [cell.value for cell in cells]
                    has_values |= any(v is not None and str(v).strip() for v in values)
                    found = columns_for(values)
                    if found:
                        header = number
                        break
                if header is None:
                    if not has_values and (sheet.max_row or 0) <= 30:
                        continue
                    raise BusinessError('historical_columns_missing', {'sheet': sheet.title, 'columns': REQUIRED})
                names = [ALIASES.get(normalize_key(v)) for v in values]
                gateway_column = names.index('Transaction Gateway Response Code') if 'Transaction Gateway Response Code' in names else None
                code_column = names.index('Acquirer Response Code') if 'Acquirer Response Code' in names else None
                code = sheet_error_code(sheet.title)
                if kind == 'historical-priority':
                    if code is not None and code != normalize_code(PRIORITY_CODE):
                        raise BusinessError('historical_code_mismatch', {'sheet': sheet.title})
                    code = normalize_code(PRIORITY_CODE)
                elif code is None or code == normalize_code(PRIORITY_CODE):
                    raise BusinessError('historical_sheet_code', {'sheet': sheet.title})
                sheets.append(sheet.title)
                for number, cells in enumerate(sheet.iter_rows(min_row=header + 1), header + 1):
                    scanned += 1
                    if scanned > MAX_ROWS:
                        raise BusinessError('too_many_rows')
                    values = []
                    for field in REQUIRED:
                        value, numeric = historical_cell(cells[found[field]], field, workbook.epoch)
                        if len(value) > 100_000:
                            raise BusinessError('invalid_file', {'sheet': sheet.title})
                        values.append(value)
                        numeric_ids += numeric
                    if not any(value.strip() for value in values):
                        continue
                    gateway = str(cells[gateway_column].value or '') if gateway_column is not None else ''
                    if gateway.strip().casefold() == 'approved':
                        approved += 1
                        continue
                    acquirer = str(cells[code_column].value or '').strip() if code_column is not None else ''
                    if code_column is not None:
                        supplied = normalize_code(acquirer)
                        if supplied == normalize_code(PRIORITY_CODE) and acquirer != PRIORITY_CODE:
                            supplied = acquirer
                        if supplied != code:
                            raise BusinessError('historical_code_mismatch', {'sheet': sheet.title})
                    order, rrn, amount_raw, date_raw = values
                    parsed, amount = parse_to_date(date_raw), parse_amount(amount_raw)
                    bad_dates += parsed is None
                    bad_amounts += amount is None
                    records.append(PreparedTransaction(order, rrn, amount_raw, amount, parsed,
                        date_raw, '', gateway, acquirer, code, 'PRIORITY' if kind == 'historical-priority' else 'OTHER', number, sheet.title))
        finally:
            workbook.close()
        if not records:
            raise BusinessError('empty_file')
        prepared = PreparedBatch(tuple(records), len(records) + approved, approved, bad_dates, bad_amounts, perf_counter() - started)
        notes = [{'code': 'numeric_identifiers', 'count': numeric_ids}] if numeric_ids else []
        return prepared, notes, sheets
    except BusinessError:
        raise
    except Exception:
        raise BusinessError('invalid_excel') from None
