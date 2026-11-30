"""Apply the agreed import policy without modifying the source or existing data."""
from dataclasses import replace


def review_quality(prepared):
    kept, old, unknown, incomplete, excluded_priority = [], 0, 0, 0, 0
    samples = []
    for record in prepared.records:
        missing = [key for key, value in [('order_id', record.order_id), ('rrn', record.rrn)]
                   if not value.strip()]
        if record.transaction_date is None:
            missing.append('date')
            unknown += 1
            excluded = True
        elif missing and record.transaction_date.year < 2026:
            old += 1
            excluded = True
        else:
            excluded = False
            incomplete += bool(missing)
            kept.append(record)
        if excluded:
            excluded_priority += record.workflow == 'PRIORITY'
        if missing and len(samples) < 20:
            samples.append({'row': record.source_row, 'sheet': record.source_sheet,
                            'missing': missing, 'excluded': excluded})
    notes = [{'code': code, 'count': count} for code, count in [
        ('incomplete_old_excluded', old), ('unknown_date_excluded', unknown),
        ('incomplete_recent_retained', incomplete)] if count]
    return replace(prepared, records=tuple(kept), invalid_dates=0,
                   invalid_amounts=sum(r.transaction_amount is None for r in kept),
                   excluded_rows=prepared.excluded_rows + old + unknown,
                   excluded_priority_rows=prepared.excluded_priority_rows + excluded_priority), notes, samples


def excluded_count(warnings):
    return sum(note.get('count', 0) for note in warnings
               if note.get('code') in {'incomplete_old_excluded', 'unknown_date_excluded', 'non_refund_excluded'})
