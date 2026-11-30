import csv
import io
from concurrent.futures import ThreadPoolExecutor

from openpyxl import load_workbook
from sqlalchemy import select, text

from app.models import ImportBatch, Transaction
from test_application import client, confirm
from test_rules import HEADERS, row
from test_historical_import import workbook, ROW


def item(i, code='05'):
    result=row(code);result[0]=f'ORDER-{i}';result[1]=f'00000{i}'
    return result


def csv_bytes(rows, suffix=''):
    output=io.StringIO();writer=csv.writer(output);writer.writerow(HEADERS);writer.writerows(rows)
    return (output.getvalue()+suffix).encode()


def peek(client,rows,policy=None,suffix=''):
    params={'filename':'daily.csv'}
    if policy is not None:params['only_new_rows']=policy
    response=client.post('/api/v1/imports/preview',params=params,content=csv_bytes(rows,suffix))
    assert response.status_code==200,response.text
    return response.json()


def add(client,rows,policy=None,suffix=''):
    preview=peek(client,rows,policy,suffix);response=confirm(client,preview)
    assert response.status_code==200,response.text
    return response.json()


def test_cumulative_100_to_110_adds_only_ten_and_counts_remain_consistent(client,database):
    old=[item(i,'91' if i%2 else '05') for i in range(100)]
    first=add(client,old)
    updated=old+[item(i,'91' if i%2 else '05') for i in range(100,110)]+[row(gateway='Approved')]
    preview=peek(client,updated)
    assert preview['only_new_rows'] is True
    assert (preview['total'],preview['approved'],preview['already_present'],preview['new_rows'])==(111,1,100,10)
    assert len(preview['sample'])==8 and preview['new_priority']==5 and preview['new_other']==5
    result=confirm(client,preview).json()
    assert (result['inserted'],result['skipped_rows'],result['archived'])==(10,100,100)
    stats=client.get('/api/v1/dashboard').json()
    assert (stats['total'],stats['new'],stats['old'])==(110,10,100)
    metadata=client.get(f"/api/v1/batches/{result['batch_id']}").json()
    assert (metadata['total'],metadata['processed'],metadata['skipped_rows'],metadata['priority'],metadata['other'])==(111,10,100,5,5)
    with database[1]() as session:
        batch=session.get(ImportBatch,result['batch_id'])
        assert batch.approved_rows+batch.processed_rows==batch.total_rows
        assert batch.priority_rows+batch.other_error_rows==batch.processed_rows
        assert session.execute(text('PRAGMA foreign_key_check')).all()==[]
    # The batch deletion dialog must use inserted rows, not the file's eligible rows.
    response=client.request('DELETE',f"/api/v1/batches/{result['batch_id']}",json={'expected_records':10})
    assert response.status_code==200 and response.json()['active_batch_id']==first['batch_id']


def test_extra_identical_occurrences_are_preserved(client):
    value=item(1)
    first=add(client,[value,value])
    preview=peek(client,[value,value,value])
    assert preview['already_present']==2 and preview['new_rows']==1
    assert confirm(client,preview).json()['inserted']==1
    assert client.get('/api/v1/dashboard').json()['total']==3
    # A smaller snapshot must never delete existing occurrences or archive NEW rows.
    result=add(client,[value])
    assert result['inserted']==0 and result['archived']==0
    assert client.get('/api/v1/dashboard').json()['total']==3


def test_canonical_amount_date_and_whitespace_but_preserved_identifier_zeroes(client):
    old=item(1);old[2]='100.2500';old[3]='2026-10-05';add(client,[old])
    same=item(1);same[0]=' ORDER-1 ';same[1]=' 000001 ';same[3]='05/10/2026'
    preview=peek(client,[same]);assert preview['already_present']==1 and preview['new_rows']==0
    result=confirm(client,preview).json();assert result['inserted']==0 and result['archived']==0
    changed=list(same);changed[1]='1'
    assert add(client,[changed])['inserted']==1


def test_changed_code_amount_or_date_remains_a_separate_record(client):
    original=item(1);add(client,[original])
    changes=[]
    for index,value in [(2,'105.00'),(3,'2026-10-06'),(6,'91')]:
        candidate=list(original);candidate[index]=value;changes.append(candidate)
    result=add(client,[original,*changes])
    assert result['inserted']==3 and result['skipped_rows']==1
    assert client.get('/api/v1/dashboard').json()['total']==4


def test_reordered_snapshot_with_no_new_rows_preserves_active_batch(client):
    rows=[item(1),item(2)];first=add(client,rows)
    preview=peek(client,list(reversed(rows)))
    assert preview['new_rows']==0 and preview['already_present']==2
    result=confirm(client,preview).json()
    assert result['archived']==0
    stats=client.get('/api/v1/dashboard').json()
    assert stats['new']==2 and stats['active_batch']['id']==first['batch_id']


def test_same_file_guard_and_explicit_append_mode_are_preserved(client):
    rows=[item(1)];add(client,rows)
    same=peek(client,rows)
    assert same['duplicate_file'] and same['new_rows']==0
    assert confirm(client,same).status_code==409
    # Explicit repetition in incremental mode still cannot inflate matching rows.
    assert confirm(client,same,True).json()['inserted']==0
    append=peek(client,rows,False)
    assert not append['only_new_rows'] and append['new_rows']==1
    assert confirm(client,append).status_code==409
    assert confirm(client,append,True).json()['inserted']==1
    assert client.get('/api/v1/dashboard').json()['total']==2


def test_partial_identifiers_are_not_silently_merged(client):
    incomplete=item(1);incomplete[1]=''
    add(client,[incomplete])
    preview=peek(client,[incomplete,item(2)])
    assert preview['new_rows']==2 and preview['already_present']==0
    assert any(w.get('code')=='unmatchable_rows' for w in preview['warnings'])
    result=confirm(client,preview).json();assert result['inserted']==2


def test_historical_and_source_rows_match_without_losing_new_batch(client):
    source=row('91',day='2026-10-23',amount='10.2500');source[0]='000001';source[1]='00000009'
    first=add(client,[source])
    response=client.post('/api/v1/imports/preview',params={'filename':'previous.xlsx','kind':'historical-priority'},content=workbook([('91',[ROW])]))
    preview=response.json();assert preview['new_rows']==0 and preview['already_present']==1
    result=confirm(client,preview).json();assert result['inserted']==0 and result['historical_import']
    assert client.get('/api/v1/dashboard').json()['active_batch']['id']==first['batch_id']


def test_historical_cumulative_multisheet_adds_delta_as_old(client):
    def history(data):
        response=client.post('/api/v1/imports/preview',params={'filename':'previous.xlsx','kind':'historical-other'},content=data)
        assert response.status_code==200,response.text
        return response.json()
    original=history(workbook([('05',[ROW,ROW]),('51',[ROW])]))
    assert confirm(client,original).json()['inserted']==3
    updated=history(workbook([('Error 05',[ROW,ROW,ROW]),('Error 51',[ROW])]))
    assert (updated['new_rows'],updated['already_present'])==(1,3)
    result=confirm(client,updated).json();assert result['inserted']==1 and result['other_errors_added']==1
    stats=client.get('/api/v1/dashboard').json()
    assert (stats['total'],stats['new'],stats['old'])==(4,0,4)
    exported=load_workbook(io.BytesIO(client.get('/api/v1/exports/other-errors').content))
    assert exported['Error 05'].max_row==4 and exported['Error 51'].max_row==2


def test_two_pending_previews_recheck_against_latest_database(client):
    rows=[item(1),item(2)]
    first=peek(client,rows,suffix='\n');second=peek(client,rows,suffix='\n\n')
    assert first['new_rows']==second['new_rows']==2
    assert confirm(client,first).json()['inserted']==2
    result=confirm(client,second).json()
    assert result['inserted']==0 and result['skipped_rows']==2 and result['archived']==0


def test_concurrent_confirmations_do_not_duplicate_or_archive_new_rows(client):
    rows=[item(1),item(2),item(3)]
    previews=[peek(client,rows,suffix='\n'),peek(client,rows,suffix='\n\n')]
    with ThreadPoolExecutor(max_workers=2) as pool:
        results=list(pool.map(lambda value:confirm(client,value),previews))
    assert all(response.status_code==200 for response in results),[r.text for r in results]
    assert sum(response.json()['inserted'] for response in results)==3
    stats=client.get('/api/v1/dashboard').json();assert stats['total']==stats['new']==3


def test_incremental_failure_rolls_back_counts_and_active_age(client,database):
    first=add(client,[item(1)])
    preview=peek(client,[item(1),item(2)])
    with database[0].begin() as connection:
        connection.exec_driver_sql("CREATE TRIGGER fail_delta BEFORE INSERT ON transactions BEGIN SELECT RAISE(ABORT, 'synthetic'); END")
    assert confirm(client,preview).status_code==503
    stats=client.get('/api/v1/dashboard').json()
    assert stats['total']==stats['new']==1 and stats['active_batch']['id']==first['batch_id']
    assert client.get('/api/v1/batches').json()['total']==1
