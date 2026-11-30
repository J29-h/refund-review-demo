"""Match cumulative files as multisets, preserving additional identical rows."""
from collections import Counter
from decimal import Decimal

from sqlalchemy import select

from app.models import Transaction


def matching_key(order, rrn, code, workflow, amount, amount_raw, day, day_raw):
    order, rrn = order.strip(), rrn.strip()
    # Missing identifiers cannot safely establish identity. Never silently discard them.
    if not order or not rrn:
        return None
    canonical_amount = ('number', Decimal(amount)) if amount is not None else ('raw', amount_raw.strip())
    canonical_date = ('date', day.isoformat()) if day is not None else ('raw', day_raw.strip())
    return order, rrn, code, workflow, canonical_amount, canonical_date


def prepared_key(record):
    return matching_key(record.order_id, record.rrn, record.error_code, record.workflow,
                        record.transaction_amount, record.amount_raw, record.transaction_date, record.transaction_date_raw)


def new_records(session, records):
    keys = [prepared_key(record) for record in records]
    needed = {key for key in keys if key is not None}
    existing = Counter()
    if needed:
        columns = [Transaction.order_id, Transaction.rrn, Transaction.error_code, Transaction.workflow,
                   Transaction.transaction_amount, Transaction.amount_raw, Transaction.transaction_date,
                   Transaction.transaction_date_raw]
        query = select(*columns)
        codes = {record.error_code for record in records}
        if len(codes) <= 500:
            query = query.where(Transaction.error_code.in_(codes))
        # Stream existing records: do not load the entire history as ORM objects.
        for row in session.execute(query.execution_options(yield_per=1000)):
            key = matching_key(*row)
            if key in needed:
                existing[key] += 1
    incoming = Counter()
    added, skipped, skipped_priority, unmatchable = [], 0, 0, 0
    for record, key in zip(records, keys):
        if key is None:
            added.append(record)
            unmatchable += 1
            continue
        incoming[key] += 1
        if incoming[key] <= existing[key]:
            skipped += 1
            skipped_priority += record.workflow == 'PRIORITY'
        else:
            added.append(record)
    return tuple(added), skipped, skipped_priority, unmatchable
