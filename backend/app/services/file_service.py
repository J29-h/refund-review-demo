"""Bounded file readers. Identifiers are read as text and never deduplicated."""
import csv
import io
import re
import zipfile
from dataclasses import replace
from pathlib import Path
from time import perf_counter

from openpyxl import load_workbook

from app.domain.classification import FIELDS, normalize_headers, prepare_rows
from app.domain.errors import BusinessError

MAX_BYTES = 25 * 1024 * 1024
MAX_ROWS = 150_000


def parse_file(payload, filename):
    started = perf_counter()
    if not payload:
        raise BusinessError("empty_file")
    if len(payload) > MAX_BYTES:
        raise BusinessError("file_too_large")
    extension = Path(filename).suffix.lower()
    if extension not in {".csv", ".xlsx"}:
        raise BusinessError("unsupported_format")
    notes = []
    if extension == ".csv":
        try:
            encoding = "utf-16" if payload[:2] in (b'\xff\xfe', b'\xfe\xff') else "utf-8-sig"
            text = payload.decode(encoding)
            if '\x00' in text:
                raise BusinessError("invalid_file")
            reader = csv.reader(io.StringIO(text), strict=True)
            headers = next(reader, [])
            normalize_headers(headers)
            rows = []
            for index, cells in enumerate(reader):
                if index >= MAX_ROWS:
                    raise BusinessError("too_many_rows")
                if not cells:
                    cells = [""] * len(headers)
                if any(len(value) > 100_000 for value in cells):
                    raise BusinessError("invalid_file")
                rows.append(cells)
            prepared = prepare_rows(headers, rows)
        except BusinessError:
            raise
        except (UnicodeError, csv.Error, ValueError) as error:
            raise BusinessError("invalid_csv") from None
    else:
        try:
            with zipfile.ZipFile(io.BytesIO(payload)) as archive:
                entries = archive.infolist()
                if len(entries) > 1000 or sum(entry.file_size for entry in entries) > 100 * 1024 * 1024:
                    raise BusinessError("file_too_large")
            workbook = load_workbook(io.BytesIO(payload), read_only=True, data_only=True)
            try:
                candidates = []
                for sheet in workbook:
                    for number, cells in enumerate(sheet.iter_rows(max_row=min(sheet.max_row, 30), max_col=min(sheet.max_column, 256)), 1):
                        values = [cell.value for cell in cells]
                        while values and values[-1] is None:
                            values.pop()
                        try:
                            normalized = normalize_headers(values)
                        except BusinessError:
                            continue
                        candidates.append((sheet, number, values, normalized))
                        break
                if not candidates:
                    raise BusinessError("missing_columns", {"columns": list(FIELDS)})
                if len(candidates) != 1:
                    raise BusinessError("multiple_data_sheets")
                sheet, header_row, headers, normalized = candidates[0]
                if sheet.max_row - header_row > MAX_ROWS:
                    raise BusinessError("too_many_rows")
                if sheet.max_column > len(headers):
                    raise BusinessError("ambiguous_columns")
                numeric_ids = 0
                rows = []
                for cells in sheet.iter_rows(min_row=header_row + 1, max_col=len(headers)):
                    values = []
                    for cell, field in zip(cells, normalized):
                        value = cell.value
                        if field in {"Order ID", "Reference Retrieval Number (RRN)"} and isinstance(value, (int, float)) and not isinstance(value, bool):
                            numeric_ids += 1
                            if float(value).is_integer():
                                value = str(int(value))
                                if re.fullmatch(r'0+', cell.number_format or ''):
                                    value = value.zfill(len(cell.number_format))
                        if field == "Transaction Date" and isinstance(value, (int, float)):
                            from app.domain.normalization import parse_to_date
                            parsed = parse_to_date(value, workbook.epoch)
                            value = parsed.isoformat() if parsed else str(value)
                        values.append("" if value is None else str(value))
                    rows.append(values)
                prepared = prepare_rows(headers, rows, header_row + 1, sheet.title)
                if numeric_ids:
                    notes.append({"code": "numeric_identifiers", "count": numeric_ids})
            finally:
                workbook.close()
        except BusinessError:
            raise
        except Exception:
            raise BusinessError("invalid_excel") from None
    if prepared.non_refund_rows:
        notes.append({"code": "non_refund_excluded", "count": prepared.non_refund_rows})
    return replace(prepared, preparation_seconds=perf_counter() - started), notes
