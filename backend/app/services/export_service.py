"""Two real Excel workbooks, generated from one consistent database snapshot."""
import io
import re
from collections import defaultdict
from datetime import datetime
from hashlib import sha256
from zoneinfo import ZoneInfo

from openpyxl import Workbook
from openpyxl.comments import Comment
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from sqlalchemy import select

from app.domain.batches import export_highlight
from app.domain.classification import normalize_code
from app.domain.policy import PRIORITY_CODE
from app.domain.errors import BusinessError
from app.domain.normalization import parse_to_date
from app.models import ApplicationState, ExportEvent, ImportBatch, Transaction
from app.repositories.transactions import conditions

HEADERS = ['Order ID', 'Reference Retrieval Number (RRN)', 'Transaction Amount (amount only)', 'Transaction Date']


from app.domain.export_rules import sheet_code, sheet_names


def generate_export(factory, kind, filters, timezone='UTC', sheet_mapping=None):
    priority = normalize_code(PRIORITY_CODE)
    if kind not in {'priority-errors', 'other-errors'}:
        raise BusinessError('invalid_export_type')
    with factory() as session:
        state = session.get(ApplicationState, 1)
        active = session.get(ImportBatch, state.active_batch_id) if state.active_batch_id else None
        window = active.scheduled_dates if active else []
        workflow = 'PRIORITY' if kind == 'priority-errors' else 'OTHER'
        rows = session.scalars(select(Transaction).where(*conditions(filters), Transaction.workflow == workflow).order_by(Transaction.id)).all()
        groups = defaultdict(list)
        for record in rows:
            groups[priority if kind == 'priority-errors' else sheet_code(record.error_code)].append(record)
        if any(len(records) > 1_048_575 for records in groups.values()):
            raise BusinessError('excel_row_limit')
        workbook = Workbook()
        workbook.remove(workbook.active)
        names = {priority: priority} if kind == 'priority-errors' else sheet_names(groups, sheet_mapping)
        border = Border(**{side: Side(style='thin', color='B7C9CF') for side in ['left', 'right', 'top', 'bottom']})
        alignment = Alignment(horizontal='center', vertical='top')
        fills = {True: PatternFill('solid', fgColor='FFFF00'), False: PatternFill('solid', fgColor='FFFFFF')}
        if not groups:
            groups[priority if kind == 'priority-errors' else 'EMPTY'] = []
            names[priority if kind == 'priority-errors' else 'EMPTY'] = priority if kind == 'priority-errors' else 'No errors'
        for code, records in sorted(groups.items()):
            sheet = workbook.create_sheet(names[code])
            sheet.append(HEADERS)
            for cell in sheet[1]:
                cell.font = Font(bold=True, color='003E52')
                cell.fill = PatternFill('solid', fgColor='E9EFF2')
                cell.border, cell.alignment = border, alignment
            for row_number, record in enumerate(records, 2):
                export_date = record.transaction_date or parse_to_date(record.transaction_date_raw)
                amount = record.transaction_amount
                # Excel stores at most 15 significant decimal digits. Preserve
                # larger exact values as text rather than silently rounding them.
                export_amount = (format(amount, 'f') if len(amount.normalize().as_tuple().digits) > 15 else amount) if amount is not None else record.amount_raw
                values = [record.order_id, record.rrn, export_amount,
                          export_date]
                sheet.append(values)
                highlight = export_highlight(record.transaction_date, record.record_age, window)
                for column in range(1, 5):
                    cell = sheet.cell(row_number, column)
                    if isinstance(cell.value, str):
                        cell.data_type = 's'  # Excel formulas and leading-zero IDs remain literal text.
                    cell.border, cell.alignment, cell.fill = border, alignment, fills[highlight]
                sheet.cell(row_number, 3).number_format = '0.00######'
                sheet.cell(row_number, 4).number_format = 'dd/mm/yyyy'
                if export_date is None:
                    # Previously saved invalid dates remain available for review,
                    # without mixing arbitrary text into the exported date column.
                    sheet.cell(row_number, 4).comment = Comment(
                        'Unrecognized or missing date. Original value: ' + record.transaction_date_raw, 'Refund Review')
            for column, width in zip('ABCD', [30, 35, 33, 24]):
                sheet.column_dimensions[column].width = width
            sheet.freeze_panes = 'A2'
            sheet.auto_filter.ref = sheet.dimensions
        buffer = io.BytesIO()
        workbook.save(buffer)
        workbook.close()
        valid = [r.transaction_date for r in rows if r.transaction_date]
        first, last = (min(valid), max(valid)) if valid else (None, None)
        stamp = datetime.now(ZoneInfo(timezone)).strftime('%d%m%y')
        filename = ('Refund_Priority_Errors_' if kind == 'priority-errors' else 'Refund_Other_Errors_') + stamp + '.xlsx'
        row_count, sheets = len(rows), len(groups)
    # Record the receipt only after successful generation; no transaction data in logs.
    with factory.begin() as session:
        session.add(ExportEvent(filename=filename, export_type=kind, row_count=row_count, sheet_count=sheets,
                                date_start=first, date_end=last, filters=filters.model_dump(mode='json')))
    return filename, buffer.getvalue()
