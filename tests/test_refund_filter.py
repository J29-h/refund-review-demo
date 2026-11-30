import io

import pytest
from openpyxl import Workbook
from sqlalchemy import select

from app.models import ImportBatch, Transaction
from app.domain.data_quality import excluded_count
from app.services.file_service import parse_file
from app.services.preview_service import parse_preview_file
from test_rules import HEADERS, row
from test_application import client, preview, confirm


def transaction(kind, code='05', **kwargs):
    values = row(code, **kwargs)
    values[4] = kind
    return values


def csv_bytes(rows):
    return (','.join(HEADERS)+'\n'+'\n'.join(','.join(r) for r in rows)).encode()


@pytest.mark.parametrize('extension', ['csv', 'xlsx'])
def test_only_refunds_and_nonoverlapping_exclusions(extension):
    rows = [transaction(t, '91' if i % 2 else '05') for i, t in enumerate(
        ['Refund', ' refund ', 'REFUND', 'ReFuNd', 'Purchase', '', 'Sale', 'Refund reversal'])]
    rows += [transaction('Purchase', gateway='APPROVED'), transaction('Refund', gateway='approved')]
    if extension == 'csv':
        payload = csv_bytes(rows)
    else:
        book = Workbook(); sheet = book.active
        sheet.append(HEADERS)
        for values in rows: sheet.append(values)
        stream = io.BytesIO(); book.save(stream); book.close(); payload = stream.getvalue()
    prepared, notes, _, _ = parse_preview_file(payload, 'mixed.'+extension, 'source')
    assert prepared.total_rows == 10
    assert prepared.approved_rows == 2
    assert len(prepared.records) == 4
    assert prepared.excluded_rows == prepared.non_refund_rows == 4
    assert prepared.excluded_priority_rows == 2
    assert {'code': 'non_refund_excluded', 'count': 4} in notes
    assert [r.transaction_type for r in prepared.records] == ['Refund', ' refund ', 'REFUND', 'ReFuNd']


def test_type_filter_precedes_quality_checks():
    payload = csv_bytes([transaction('Purchase', day='invalid', amount='bad'),
                         transaction('Refund', day='invalid'), transaction('Refund')])
    prepared, notes, _, samples = parse_preview_file(payload, 'mixed.csv', 'source')
    assert prepared.excluded_rows == 2 and len(prepared.records) == 1
    assert prepared.invalid_amounts == 0
    assert [s['row'] for s in samples] == [3]
    assert {'code': 'unknown_date_excluded', 'count': 1} in notes


def test_preview_confirm_receipt_dedup_and_export_counts(client, database):
    _, factory, _ = database
    payload = csv_bytes([transaction('Refund', '91'), transaction('Purchase', '91'),
                         transaction('', '05'), transaction('Refund', '05', day='invalid'),
                         transaction('Purchase', gateway='Approved')])
    item = preview(client, payload, only_new_rows=True)
    assert (item['total'], item['approved'], item['excluded_rows'], item['new_rows']) == (5, 1, 3, 1)
    result = confirm(client, item).json()
    assert (result['inserted'], result['excluded_rows'], result['skipped_rows']) == (1, 3, 0)
    with factory() as session:
        records = session.scalars(select(Transaction)).all()
        assert len(records) == 1 and records[0].transaction_type == 'Refund'
        batch = session.get(ImportBatch, result['batch_id'])
        assert excluded_count(batch.warnings) == 3
        assert batch.skipped_rows - excluded_count(batch.warnings) == 0
        assert batch.total_rows == batch.approved_rows + batch.processed_rows
        assert batch.processed_rows - batch.skipped_rows == 1
        assert batch.priority_rows - batch.skipped_priority_rows == 1
    repeated = preview(client, payload, only_new_rows=True)
    assert repeated['already_present'] == 1 and repeated['new_rows'] == 0
    assert confirm(client, repeated, True).json()['inserted'] == 0
    assert client.get('/api/v1/dashboard').json()['total'] == 1
    # A file with no eligible refunds must not replace the current active batch.
    empty = preview(client, csv_bytes([transaction('Purchase', '91')]))
    assert empty['remaining'] == empty['new_rows'] == 0
    assert confirm(client, empty).json()['inserted'] == 0
    assert client.get('/api/v1/dashboard').json()['new'] == 1
