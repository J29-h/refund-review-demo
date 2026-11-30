import io
from datetime import datetime
import pytest
from openpyxl import load_workbook
from sqlalchemy import select, text
from app.models import AuditEvent, ImportBatch
from test_application import client, confirm
from test_incremental_import import item, peek, add
from test_historical_import import workbook, ROW


def missing(i, day, field=0):
    value=item(i);value[3]=day;value[field]='  '
    return value


@pytest.mark.parametrize('incremental',[True,False])
def test_cutoff_unknown_dates_and_complete_old_records(client,database,incremental):
    complete=item(0);complete[3]='2024-05-02'
    rows=[complete,missing(1,'2025-12-31'),missing(2,'2026-01-01',1),missing(3,'2027-03-04'),item(4),missing(5,'',3),missing(6,'31/02/2025',3)]
    preview=peek(client,rows,incremental)
    assert (preview['total'],preview['remaining'],preview['excluded_rows'],preview['new_rows'])==(7,4,3,4)
    notes={n['code']:n.get('count') for n in preview['warnings']}
    assert notes['incomplete_old_excluded']==1 and notes['unknown_date_excluded']==2 and notes['incomplete_recent_retained']==2
    assert 'invalid_dates_preserved' not in notes
    assert len(preview['quality_samples'])==5
    assert client.get('/api/v1/dashboard').json()['total']==0
    result=confirm(client,preview).json()
    assert (result['inserted'],result['excluded_rows'],result['skipped_rows'])==(4,3,0)
    metadata=client.get('/api/v1/batches/'+str(result['batch_id'])).json()
    assert (metadata['processed'],metadata['excluded_rows'],metadata['skipped_rows'])==(4,3,0)
    with database[1]() as session:
        batch=session.get(ImportBatch,result['batch_id'])
        assert batch.total_rows==batch.approved_rows+batch.processed_rows==7 and batch.skipped_rows==3
        assert session.execute(text('PRAGMA foreign_key_check')).all()==[]
    assert client.request('DELETE','/api/v1/batches/'+str(result['batch_id']),json={'expected_records':4}).status_code==200


def test_exclusions_and_duplicate_skip_counts_are_independent(client):
    add(client,[item(1)])
    value=missing(3,'2025-12-31');value[6]='91'
    preview=peek(client,[item(1),item(2),value])
    assert (preview['already_present'],preview['excluded_rows'],preview['new_rows'])==(1,1,1)
    result=confirm(client,preview).json()
    assert (result['inserted'],result['skipped_rows'],result['excluded_rows'],result['priority_added'],result['other_errors_added'])==(1,1,1,0,1)
    meta=client.get('/api/v1/batches/'+str(result['batch_id'])).json()
    assert (meta['processed'],meta['skipped_rows'],meta['excluded_rows'],meta['priority'],meta['other'])==(1,1,1,0,1)


def test_all_excluded_preserves_active_batch_and_saved_records(client,database):
    first=add(client,[item(1)])
    result=add(client,[missing(2,'2020-01-01'),missing(3,'',3)])
    assert result['inserted']==result['archived']==0 and result['excluded_rows']==2
    stats=client.get('/api/v1/dashboard').json()
    assert stats['total']==stats['new']==1 and stats['active_batch']['id']==first['batch_id']
    with database[1]() as session:
        event=session.scalar(select(AuditEvent).where(AuditEvent.batch_id==result['batch_id']))
        assert event.details['excluded_rows']==2


@pytest.mark.parametrize('kind,title',[('historical-priority','91'),('historical-other','05')])
def test_historical_modes_apply_same_policy(client,kind,title):
    old=list(ROW);old[0]='';old[3]='2025-12-31'
    newer=list(ROW);newer[1]='';newer[3]='2026-01-01'
    unknown=list(ROW);unknown[3]='bad date'
    response=client.post('/api/v1/imports/preview',params={'filename':'history.xlsx','kind':kind},content=workbook([(title,[ROW,old,newer,unknown])]))
    assert response.status_code==200,response.text
    preview=response.json();assert preview['excluded_rows']==2 and preview['new_rows']==2
    result=confirm(client,preview).json();assert result['inserted']==2 and result['excluded_rows']==2
    assert all(t['age']=='HISTORICAL' for t in client.get('/api/v1/transactions').json()['items'])


def test_amount_problem_does_not_trigger_identifier_date_exclusion(client):
    value=item(1);value[2]='1,200.00';value[3]='2020-01-01'
    preview=peek(client,[value]);assert preview['excluded_rows']==0 and preview['new_rows']==1
    assert any(n['code']=='invalid_amounts_preserved' for n in preview['warnings'])
    assert confirm(client,preview).json()['inserted']==1


def test_approved_excluded_before_quality(client):
    value=missing(1,'',3);value[0]=value[1]='';value[5]='Approved'
    preview=peek(client,[item(2),value]);assert preview['approved']==1 and preview['excluded_rows']==0
    assert confirm(client,preview).json()['inserted']==1


def test_both_workbooks_have_consistent_real_dates_numbers_and_text_ids(client):
    rows=[]
    for i,day in enumerate(['2026-10-05','05/10/2026','5 Oct 2026','46300']):
        value=item(i,'91' if i%2 else '05');value[3]=day;rows.append(value)
    add(client,rows)
    for kind in ['priority-errors','other-errors']:
        book=load_workbook(io.BytesIO(client.get('/api/v1/exports/'+kind).content))
        for sheet in book:
            for row in sheet.iter_rows(min_row=2):
                assert isinstance(row[3].value,datetime) and row[3].number_format=='dd/mm/yyyy'
                assert row[0].data_type==row[1].data_type=='s'
                assert row[2].data_type=='n' and row[2].number_format=='0.00######'
        book.close()


def test_quality_failure_rolls_back_without_deleting_saved_data(client,database):
    add(client,[item(1)])
    preview=peek(client,[missing(2,'2025-01-01'),item(3)])
    with database[0].begin() as connection:
        connection.exec_driver_sql("CREATE TRIGGER fail_quality BEFORE INSERT ON transactions BEGIN SELECT RAISE(ABORT, 'synthetic'); END")
    assert confirm(client,preview).status_code==503
    stats=client.get('/api/v1/dashboard').json();assert stats['total']==stats['new']==1
    assert client.get('/api/v1/batches').json()['total']==1


def test_legacy_invalid_dates_are_blank_with_original_in_comment_and_amount_precision_preserved(client,database):
    from app.domain.classification import prepare_rows
    from app.services.import_service import commit_batch
    from test_rules import HEADERS, row
    value=row('91',day='unreadable-original',amount='123456789012345.123456')
    # Simulate a pre-policy saved record through the internal compatibility boundary.
    commit_batch(database[1],prepare_rows(HEADERS,[value]),filename='legacy.csv',sha256='f'*64)
    book=load_workbook(io.BytesIO(client.get('/api/v1/exports/priority-errors').content))
    assert book['91']['D2'].value is None
    assert book['91']['D2'].number_format=='dd/mm/yyyy'
    assert 'unreadable-original' in book['91']['D2'].comment.text
    assert book['91']['C2'].value=='123456789012345.123456'
    assert book['91']['C2'].data_type=='s'
    book.close()
