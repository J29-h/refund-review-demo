from datetime import date

from sqlalchemy import and_, case, extract, func, or_, select

from app.models import ApplicationState, ImportBatch, Transaction
from app.domain.export_rules import sheet_code
from app.domain.data_quality import excluded_count


def conditions(filters):
    terms = []
    if filters.search:
        terms.append(or_(Transaction.order_id.icontains(filters.search, autoescape=True),
                         Transaction.rrn.icontains(filters.search, autoescape=True)))
    for value, column in [(filters.order_id, Transaction.order_id), (filters.rrn, Transaction.rrn)]:
        if value:
            terms.append(column.icontains(value, autoescape=True))
    if filters.code:
        terms.append(Transaction.error_code == filters.code)
    if filters.age:
        terms.append(Transaction.record_age == filters.age)
    if filters.batch_id:
        terms.append(Transaction.batch_id == filters.batch_id)
    dates = []
    if filters.date_from:
        dates.append(Transaction.transaction_date >= filters.date_from)
    if filters.date_to:
        dates.append(Transaction.transaction_date <= filters.date_to)
    if dates:
        match = and_(*dates)
        terms.append(or_(match, Transaction.transaction_date.is_(None)) if filters.include_invalid else match)
    elif not filters.include_invalid:
        terms.append(Transaction.transaction_date.is_not(None))
    return terms


def transaction_dict(record):
    return {'id': record.id, 'order_id': record.order_id, 'rrn': record.rrn,
            'amount': record.amount_raw, 'date': record.transaction_date,
            'date_raw': record.transaction_date_raw, 'code': record.error_code,
            'age': record.record_age, 'batch_id': record.batch_id, 'created_at': record.created_at,
            'source_row': record.source_row, 'source_sheet': record.source_sheet}


def batch_dict(batch, active=None):
    return {'id': batch.id, 'filename': batch.source_filename, 'uploaded_at': batch.uploaded_at,
            'format': batch.source_format, 'total': None if batch.legacy_import else batch.total_rows,
            'approved': None if batch.legacy_import else batch.approved_rows, 'legacy_import': batch.legacy_import,
            'processed': batch.processed_rows - batch.skipped_rows, 'priority': batch.priority_rows - batch.skipped_priority_rows,
            'other': batch.other_error_rows - (batch.skipped_rows - batch.skipped_priority_rows),
            'eligible_rows': batch.processed_rows - excluded_count(batch.warnings),
            'excluded_rows': excluded_count(batch.warnings),
            'skipped_rows': batch.skipped_rows - excluded_count(batch.warnings), 'only_new_rows': batch.only_new_rows,
            'date_start': batch.transaction_date_start, 'date_end': batch.transaction_date_end,
            'scheduled_dates': batch.scheduled_dates, 'processing_seconds': batch.processing_seconds,
            'warnings': batch.warnings, 'active': batch.id == active}


def summary(session, filters):
    terms = conditions(filters)
    count, added, types, invalid, priority, first, last = session.execute(select(
        func.count(Transaction.id), func.coalesce(func.sum(case((Transaction.record_age == 'NEW', 1), else_=0)), 0),
        func.count(func.distinct(Transaction.error_code)),
        func.coalesce(func.sum(case((Transaction.transaction_date.is_(None), 1), else_=0)), 0),
        func.coalesce(func.sum(case((Transaction.workflow == 'PRIORITY', 1), else_=0)), 0),
        func.min(Transaction.transaction_date), func.max(Transaction.transaction_date)).where(*terms)).one()
    codes = [{'code': code, 'count': n} for code, n in session.execute(
        select(Transaction.error_code, func.count()).where(*terms).group_by(Transaction.error_code).order_by(func.count().desc(), Transaction.error_code))]
    ranges = {workflow: {'start': first, 'end': last} for workflow, first, last in session.execute(
        select(Transaction.workflow, func.min(Transaction.transaction_date), func.max(Transaction.transaction_date)).where(*terms).group_by(Transaction.workflow))}
    other_codes = session.scalars(select(Transaction.error_code).where(*terms, Transaction.workflow == 'OTHER').distinct()).all()
    year, month = extract('year', Transaction.transaction_date), extract('month', Transaction.transaction_date)
    monthly_counts = {(int(y), int(m)): n for y, m, n in session.execute(
        select(year, month, func.count()).where(*terms, Transaction.transaction_date.is_not(None)).group_by(year, month))}
    monthly = []
    if monthly_counts:
        y, m = max(monthly_counts)
        last_index = y * 12 + m - 1
        for index in range(last_index - 11, last_index + 1):
            yy, mm = index // 12, index % 12 + 1
            n = monthly_counts.get((yy, mm), 0)
            monthly.append({'month': f'{yy:04d}-{mm:02d}', 'count': n, 'percent': round(n * 100 / count, 2) if count else 0})
    active = session.get(ApplicationState, 1).active_batch_id
    latest = session.get(ImportBatch, active) if active is not None else None
    recent = session.scalars(select(Transaction).where(*terms, Transaction.batch_id == active).order_by(Transaction.id.desc()).limit(5)).all() if active else []
    return {'total': count, 'new': added, 'old': count - added, 'types': types, 'invalid_dates': invalid,
            'priority': priority, 'other': count - priority, 'date_start': first, 'date_end': last,
            'codes': codes, 'monthly': monthly, 'ranges': ranges, 'other_sheets': len({sheet_code(code) for code in other_codes}),
            'active_batch': batch_dict(latest, active) if latest else None,
            'recent': [transaction_dict(record) for record in recent]}
