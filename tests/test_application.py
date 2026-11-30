import hashlib
import io
import sqlite3
from datetime import date, datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from openpyxl import Workbook, load_workbook
from sqlalchemy import func, select

from app.config import Settings
from app.domain.classification import prepare_rows
from app.main import create_app
from app.models import ApplicationState, ImportBatch, ImportPreview, Transaction
from app.schemas import Filters
from app.services.export_service import generate_export, sheet_names
from app.services.file_service import parse_file
from app.services.import_service import commit_batch
from test_rules import HEADERS, row


@pytest.fixture
def client(database, tmp_path):
    engine, _, _ = database
    frontend = tmp_path / 'frontend'
    (frontend / 'assets').mkdir(parents=True)
    (frontend / 'index.html').write_text('<div id="root">Refund Review</div>')
    (frontend / 'assets' / 'test.js').write_text('export const version=2;')
    settings = Settings(str(engine.url), data_dir=tmp_path / 'private', frontend_dir=frontend)
    with TestClient(create_app(settings, engine)) as client:
        yield client


def payload():
    return (','.join(HEADERS)+'\n'+ '\n'.join(','.join(values) for values in [
        row('91', day='2026-10-23'),row('05',day='2026-10-24'),row('05',day='2026-10-24'),
        row('91',gateway=' ApPrOvEd ',day='invalid'),row('54',day='2026-10-24'),row('91.0',day='2026-10-24')])).encode()


def preview(client, data=None, name='synthetic.csv', only_new_rows=False):
    response = client.post('/api/v1/imports/preview', params={'filename':name,'only_new_rows':only_new_rows}, content=payload() if data is None else data)
    assert response.status_code == 200, response.text
    return response.json()


def confirm(client, item, repeat=False):
    return client.post('/api/v1/imports/'+item['preview_id']+'/confirm', json={'allow_repeat':repeat})


def test_preview_confirmation_duplicates_filters_and_dashboard(client, database):
    _, factory, _ = database
    before = client.get('/api/v1/dashboard').json()
    item = preview(client)
    assert item['total']==6 and item['approved']==1 and item['remaining']==5
    assert item['priority']==1 and item['other']==4
    assert client.get('/api/v1/dashboard').json()['total']==before['total']==0
    assert confirm(client,item).status_code==200
    assert confirm(client,item,True).status_code==409
    data=client.get('/api/v1/dashboard').json()
    assert (data['total'],data['new'],data['old'],data['priority'],data['invalid_dates'])==(5,5,0,1,0)
    assert sum(point['count'] for point in data['monthly'])==5
    assert sum(point['percent'] for point in data['monthly'])==100
    filtered=client.get('/api/v1/transactions',params={'code':'05','age':'NEW','search':'000123','date_from':'2026-10-24','date_to':'2026-10-24','include_invalid':False}).json()
    assert filtered['total']==2
    assert all(record['rrn']=='000000456' for record in filtered['items'])
    assert client.get('/api/v1/transactions',params={'search':'%'}).json()['total']==0
    assert client.get('/api/v1/transactions',params={'sort':'DROP TABLE transactions'}).status_code==422
    assert client.get('/api/v1/transactions',params={'page_size':101}).status_code==422
    assert client.get('/api/v1/transactions',params={'date_from':'2026-11-01','date_to':'2026-01-01'}).status_code==400


def test_preview_ownership_expiry_cancel_and_missing_columns(client, database, tmp_path):
    engine, factory, _ = database
    item=preview(client)
    with TestClient(create_app(Settings(str(engine.url),data_dir=tmp_path/'private'),engine)) as other:
        assert confirm(other,item).status_code==404
    assert client.delete('/api/v1/imports/previews/'+item['preview_id']).status_code==200
    assert confirm(client,item).status_code==404
    item=preview(client)
    with factory.begin() as session:
        session.get(ImportPreview,item['preview_id']).expires_at=datetime.now(timezone.utc)-timedelta(seconds=1)
    assert confirm(client,item).json()['code']=='preview_expired'
    bad=client.post('/api/v1/imports/preview',params={'filename':'bad.csv'},content=b'Order ID\n0001\n')
    assert bad.status_code==400 and bad.json()['code']=='missing_columns'
    with factory() as session:
        assert session.scalar(select(func.count()).select_from(Transaction))==0
    assert client.post('/api/v1/imports/preview',params={'filename':'file.exe'},content=b'hello').json()['code']=='unsupported_format'


def test_repeated_file_needs_explicit_repeat_and_empty_batch_never_archives(client):
    first=preview(client); assert confirm(client,first).status_code==200
    repeated=preview(client); assert repeated['duplicate_file']
    assert confirm(client,repeated).status_code==409
    assert confirm(client,repeated,True).status_code==200
    stats=client.get('/api/v1/dashboard').json()
    assert (stats['total'],stats['new'],stats['old'])==(10,5,5)
    approved=(','.join(HEADERS)+'\n'+','.join(row(gateway='APPROVED'))).encode()
    item=preview(client,approved); assert confirm(client,item).json()['inserted']==0
    assert client.get('/api/v1/dashboard').json()['new']==5


def test_excel_reader_aliases_numeric_formats_and_serial_dates():
    workbook=Workbook();sheet=workbook.active
    sheet.append(['ORDER_ID','RRN','Amount','Date','transaction_type','gateway_response','acquirer_response_code'])
    sheet.append([123,456,'10.25',46318,'Refund','declined',91])
    sheet['A2'].number_format='000000';sheet['B2'].number_format='000000000'
    out=io.BytesIO();workbook.save(out);workbook.close()
    prepared,notes=parse_file(out.getvalue(),'synthetic.xlsx')
    assert prepared.records[0].order_id=='000123'
    assert prepared.records[0].rrn=='000000456'
    assert prepared.records[0].workflow=='PRIORITY'
    assert prepared.records[0].transaction_date is not None
    assert notes[0]['code']=='numeric_identifiers'


def test_both_excel_exports_exact_columns_sheets_dates_and_age_colors(database, monkeypatch):
    _, factory, _ = database
    from app.services import import_service
    monkeypatch.setattr(import_service,'utc_now',lambda:datetime(2026,10,26,9,tzinfo=timezone.utc))
    old=prepare_rows(HEADERS,[row('05',day='2026-10-23')])
    commit_batch(factory,old,filename='old.csv',sha256='1'*64)
    fresh=prepare_rows(HEADERS,[row('91',day='2026-10-23'),row('05',day='2026-10-23'),row('05',day='2026-10-23'),row('54',day='invalid'),row('91.0',day='2026-10-24')])
    commit_batch(factory,fresh,filename='new.csv',sha256='2'*64)
    name,output=generate_export(factory,'priority-errors',Filters())
    workbook=load_workbook(io.BytesIO(output));assert workbook.sheetnames==['91'];assert workbook.active.max_row==2
    assert workbook.active['A2'].fill.fgColor.rgb[-6:]=='FFFF00';workbook.close()
    name,output=generate_export(factory,'other-errors',Filters())
    assert name.startswith('Refund_Other_Errors_')
    workbook=load_workbook(io.BytesIO(output))
    assert set(workbook.sheetnames)=={'Error 05','Error 54','Error 91.0'}
    sheet=workbook['Error 05'];assert sheet.max_row==4 and sheet.max_column==4
    assert [cell.value for cell in sheet[1]]==HEADERS[:4]
    assert sheet['A2'].fill.fgColor.rgb[-6:]=='FFFFFF'
    assert sheet['A3'].fill.fgColor.rgb[-6:]=='FFFF00'
    assert sheet['A3'].value=='000123' and sheet['B3'].value=='000000456'
    for ws in workbook:
        for cells in ws:
            for cell in cells:
                assert cell.alignment.horizontal=='center' and cell.alignment.vertical=='top'
                assert all(getattr(cell.border,side).style=='thin' for side in ['left','right','top','bottom'])
    assert workbook['Error 54']['A2'].fill.fgColor.rgb[-6:]=='FFFFFF'
    workbook.close()


def test_export_sheet_names_formula_literal_and_api_download(client,database):
    _,factory,_=database
    rows=[row('01'),row('Error Code 01'),row('Error 01'),row('A/B'),row('A:B')]
    rows[0][0]='=SUM(1)'
    prepared=prepare_rows(HEADERS,rows)
    commit_batch(factory,prepared,filename='synthetic.csv',sha256='3'*64)
    response=client.get('/api/v1/exports/other-errors')
    assert response.status_code==200 and 'attachment' in response.headers['content-disposition']
    workbook=load_workbook(io.BytesIO(response.content))
    assert workbook['Error 01'].max_row==4
    assert workbook['Error 01']['A2'].value=='=SUM(1)' and workbook['Error 01']['A2'].data_type=='s'
    assert len(workbook.sheetnames)==3 and len(set(name.casefold() for name in workbook.sheetnames))==3
    workbook.close()
    assert client.get('/api/v1/exports/history').json()[0]['rows']==5


def test_frontend_is_served_and_cross_origin_mutations_rejected(client):
    assert 'Refund Review' in client.get('/').text
    assert client.get('/assets/test.js').status_code==200
    assert client.get('/api/v1/unknown').status_code==404
    blocked=client.post('/api/v1/imports/preview',params={'filename':'file.csv'},headers={'Origin':'https://external.example'},content=payload())
    assert blocked.status_code==403


def test_two_simultaneous_confirmations_save_one_batch_only(client,database):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier
    _,factory,_=database
    item=preview(client)
    barrier=Barrier(2)
    def run(_):
        barrier.wait(timeout=10)
        return confirm(client,item,True).status_code
    with ThreadPoolExecutor(max_workers=2) as pool:
        statuses=list(pool.map(run,[1,2]))
    assert sorted(statuses)==[200,409]
    with factory() as session:
        assert session.scalar(select(func.count()).select_from(Transaction))==5
        assert session.scalar(select(func.count()).select_from(ImportBatch))==1


def test_preview_file_tampering_is_rejected_before_commit(client,database):
    item=preview(client)
    path=client.app.state.settings.data_dir/'uploads'/item['preview_id']
    path.write_bytes(payload()+b'\n')
    assert confirm(client,item).json()['code']=='preview_changed'
    with database[1]() as session:
        assert session.scalar(select(func.count()).select_from(Transaction))==0
