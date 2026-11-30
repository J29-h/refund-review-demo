import io

from openpyxl import load_workbook
from sqlalchemy import func, select, text
import pytest

from app.models import ApplicationState, AuditEvent, ImportBatch, ImportPreview, Transaction
from test_application import client, preview, confirm, payload
from test_rules import HEADERS, row


def add(client, repeat=False):
    item=preview(client)
    result=confirm(client,item,repeat)
    assert result.status_code==200, result.text
    return result.json()['batch_id'], item['preview_id']


def remove(client,batch_id,count=5):
    return client.request('DELETE',f'/api/v1/batches/{batch_id}',json={'expected_records':count})


def test_delete_historical_preserves_active_and_can_reimport(client,database):
    first, token=add(client); second,_=add(client,True)
    result=remove(client,first)
    assert result.status_code==200, result.text
    assert result.json()=={'deleted_batch_id':first,'deleted_records':5,'active_batch_id':second}
    stats=client.get('/api/v1/dashboard').json()
    assert (stats['total'],stats['new'],stats['old'])==(5,5,0)
    assert sum(x['count'] for x in stats['monthly'])==5
    assert client.get('/api/v1/transactions',params={'batch_id':first}).json()['total']==0
    assert client.get(f'/api/v1/batches/{first}').status_code==404
    assert client.post(f'/api/v1/imports/{token}/confirm',json={}).status_code==404
    _,factory,_=database
    with factory() as session:
        assert session.scalar(select(func.count()).select_from(AuditEvent).where(AuditEvent.action=='batch_deleted'))==1
        assert session.scalar(select(func.count()).select_from(ImportPreview).where(ImportPreview.batch_id==first))==0
        assert session.execute(text('PRAGMA foreign_key_check')).all()==[]
    # Deleting the remaining receipt allows a fresh import without repeat permission.
    assert remove(client,second).status_code==200
    assert not preview(client)['duplicate_file']
    assert confirm(client,preview(client)).status_code==200


def test_delete_active_skips_empty_batches_and_restores_new(client,database):
    first,_=add(client)
    approved=(','.join(HEADERS)+'\n'+','.join(row(gateway='APPROVED'))).encode()
    empty=confirm(client,preview(client,approved)).json()['batch_id']
    latest,_=add(client,True)
    result=remove(client,latest)
    assert result.status_code==200, result.text
    assert result.json()['active_batch_id']==first
    stats=client.get('/api/v1/dashboard').json()
    assert stats['active_batch']['id']==first
    assert (stats['total'],stats['new'],stats['old'])==(5,5,0)
    records=client.get('/api/v1/transactions').json()['items']
    assert all(record['age']=='NEW' and record['batch_id']==first for record in records)
    response=client.get('/api/v1/exports/priority-errors')
    workbook=load_workbook(io.BytesIO(response.content))
    assert workbook['91'].max_row==2
    assert remove(client,empty,0).status_code==200
    assert client.get('/api/v1/dashboard').json()['active_batch']['id']==first


def test_delete_last_batch_empty_dashboard_and_exports(client,database):
    batch,_=add(client)
    assert remove(client,batch).status_code==200
    data=client.get('/api/v1/dashboard').json()
    assert (data['total'],data['new'],data['old'],data['types'])==(0,0,0,0)
    assert data['active_batch'] is None and data['monthly']==[]
    assert client.get('/api/v1/metadata').json()['codes']==[]
    assert client.get('/api/v1/batches').json()['total']==0
    assert client.get('/api/v1/exports/other-errors').status_code==200
    assert remove(client,batch).status_code==404


def test_delete_requires_correct_explicit_count(client):
    batch,_=add(client)
    assert client.delete(f'/api/v1/batches/{batch}').status_code==422
    response=remove(client,batch,4)
    assert response.status_code==409 and response.json()['code']=='batch_changed'
    assert client.get('/api/v1/dashboard').json()['total']==5
    assert remove(client,batch,-1).status_code==422
    assert client.request('DELETE',f'/api/v1/batches/{batch}',json={'expected_records':True}).status_code==422
    assert client.request('DELETE',f'/api/v1/batches/{batch}',headers={'Origin':'https://other.invalid'},json={'expected_records':5}).status_code==403


def test_delete_rolls_back_on_failure(client,database):
    batch,_=add(client)
    engine,factory,_=database
    with engine.begin() as connection:
        connection.exec_driver_sql("CREATE TRIGGER block_batch_delete BEFORE DELETE ON import_batches BEGIN SELECT RAISE(ABORT, 'synthetic failure'); END")
    assert remove(client,batch).status_code==503
    assert client.get('/api/v1/dashboard').json()['total']==5
    with factory() as session:
        assert session.get(ApplicationState,1).active_batch_id==batch
        assert session.get(ImportBatch,batch) is not None
        assert session.scalar(select(func.count()).select_from(ImportPreview).where(ImportPreview.batch_id==batch))==1
        assert session.scalar(select(func.count()).select_from(AuditEvent).where(AuditEvent.action=='batch_deleted'))==0
