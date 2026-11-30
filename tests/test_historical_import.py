import io
from datetime import date
from unittest.mock import patch

import pytest
from openpyxl import Workbook, load_workbook
from openpyxl.styles import PatternFill
from sqlalchemy import select, text

from app.models import ApplicationState, ImportBatch, Transaction
from app.services.historical_file_service import REQUIRED, parse_historical_file
from test_application import client, preview, confirm


def workbook(sheets):
    book=Workbook();book.remove(book.active)
    for title,rows in sheets:
        sheet=book.create_sheet(title);sheet.append(REQUIRED)
        for row in rows:
            sheet.append(row)
            for cell in sheet[sheet.max_row]:cell.fill=PatternFill('solid',fgColor='FFFF00')
    output=io.BytesIO();book.save(output);book.close();return output.getvalue()


def historical_preview(client,data,kind='historical-priority'):
    return client.post('/api/v1/imports/preview',params={'filename':'previous.xlsx','kind':kind,'only_new_rows':False},content=data)


def historical_add(client,data,kind='historical-priority'):
    response=historical_preview(client,data,kind)
    assert response.status_code==200,response.text
    response=confirm(client,response.json())
    assert response.status_code==200,response.text
    return response.json()


ROW=['000001','00000009','10.2500','2026-10-23']


def test_historical_workbooks_keep_duplicates_and_active_batch(client,database):
    active=confirm(client,preview(client)).json()['batch_id']
    first=historical_add(client,workbook([('91',[ROW,ROW])]))
    other=historical_add(client,workbook([('Error 05',[ROW,ROW]),('51',[ROW])]),'historical-other')
    assert first['historical_import'] and first['archived']==0
    assert other['other_errors_added']==3 and other['archived']==0
    stats=client.get('/api/v1/dashboard').json()
    assert (stats['total'],stats['new'],stats['old'])==(10,5,5)
    assert stats['active_batch']['id']==active
    records=client.get('/api/v1/transactions',params={'batch_id':first['batch_id']}).json()['items']
    assert len(records)==2 and all(r['age']=='HISTORICAL' for r in records)
    assert all(r['rrn']=='00000009' and r['amount']=='10.2500' for r in records)
    with database[1]() as session:
        batch=session.get(ImportBatch,first['batch_id'])
        assert batch.historical_import and batch.scheduled_dates==[]
        assert session.execute(text('PRAGMA foreign_key_check')).all()==[]
    # Date/color never make previous manual rows NEW or yellow in new exports.
    response=client.get('/api/v1/exports/priority-errors',params={'batch_id':first['batch_id']})
    book=load_workbook(io.BytesIO(response.content));assert book['91'].max_row==3
    assert book['91']['A2'].fill.fgColor.rgb.endswith('FFFFFF')


def test_history_only_has_no_active_batch_then_normal_upload_works(client):
    historical_add(client,workbook([('Sheet1',[ROW])]))
    data=client.get('/api/v1/dashboard').json()
    assert (data['total'],data['new'],data['old'])==(1,0,1)
    assert data['active_batch'] is None
    assert confirm(client,preview(client)).status_code==200
    data=client.get('/api/v1/dashboard').json()
    assert (data['total'],data['new'],data['old'])==(6,5,1)


def test_historical_preview_is_bound_to_mode_and_repeat_protected(client,database):
    data=workbook([('91',[ROW])]);item=historical_preview(client,data).json()
    assert item['kind']=='historical-priority' and item['sheets']==['91']
    assert item['scheduled_dates']==[] and item['warnings']==[]
    assert confirm(client,item).status_code==200
    assert confirm(client,item,True).status_code==409
    repeated=historical_preview(client,data).json()
    assert repeated['duplicate_file']
    assert confirm(client,repeated).status_code==409
    assert confirm(client,repeated,True).status_code==200
    assert client.get('/api/v1/dashboard').json()['old']==2
    # A client cannot pass a historical preview to the ordinary import boundary.
    from app.services.import_service import commit_batch
    from app.domain.classification import prepare_rows
    from test_rules import HEADERS,row
    from app.domain.errors import BusinessError
    with pytest.raises(BusinessError):
        commit_batch(database[1],prepare_rows(HEADERS,[row()]),filename='test.csv',sha256='a'*64,
                     preview_id=historical_preview(client,workbook([('91',[ROW,ROW])])).json()['preview_id'],
                     owner_hash='wrong')


@pytest.mark.parametrize('title,kind,code',[
 ('Sheet1','historical-other','historical_sheet_code'),
 ('Error 91','historical-other','historical_sheet_code'),
 ('05','historical-priority','historical_code_mismatch'),
])
def test_history_never_guesses_other_codes(client,title,kind,code):
    response=historical_preview(client,workbook([(title,[ROW])]),kind)
    assert response.status_code==400 and response.json()['code']==code
    assert response.json()['details']['sheet']==title
    assert client.get('/api/v1/dashboard').json()['total']==0


def test_other_sheet_variants_preserve_literal_091_and_dates(client):
    response=historical_add(client,workbook([('Error Code 05',[ROW]),('091',[ROW]),('خطأ 51',[ROW])]),'historical-other')
    assert response['inserted']==3 and response['priority_added']==0
    records=client.get('/api/v1/transactions').json()['items']
    assert {r['code'] for r in records}=={'05','091','51'}


def test_numeric_identifiers_excel_dates_invalid_values_and_formula_text(client):
    book=Workbook();sheet=book.active;sheet.title='91';sheet.append(REQUIRED)
    sheet.append([123,45,'=1+1',date(2020,1,2)])
    sheet['A2'].number_format='000000';sheet['B2'].number_format='00000000'
    sheet.append(['=DANGEROUS()', '0008', '5.00', 'not-a-date'])
    data=io.BytesIO();book.save(data)
    result=historical_add(client,data.getvalue());assert result['inserted']==1
    assert {n['code'] for n in result['warnings']}=={'numeric_identifiers','unknown_date_excluded','invalid_amounts_preserved'}
    records=client.get('/api/v1/transactions',params={'sort':'oldest'}).json()['items']
    assert records[0]['order_id']=='000123' and records[0]['rrn']=='00000045'
    assert records[0]['date']=='2020-01-02' and records[0]['amount']=='=1+1'
    export=client.get('/api/v1/exports/priority-errors');book=load_workbook(io.BytesIO(export.content))
    assert book['91']['A2'].data_type=='s' and book['91']['C2'].data_type=='s'


def test_delete_active_does_not_promote_manual_history(client):
    first=confirm(client,preview(client)).json()['batch_id']
    old=historical_add(client,workbook([('91',[ROW])]))['batch_id']
    latest=confirm(client,preview(client),True).json()['batch_id']
    response=client.request('DELETE',f'/api/v1/batches/{latest}',json={'expected_records':5})
    assert response.json()['active_batch_id']==first
    response=client.request('DELETE',f'/api/v1/batches/{first}',json={'expected_records':5})
    assert response.json()['active_batch_id'] is None
    data=client.get('/api/v1/dashboard').json()
    assert (data['total'],data['new'],data['old'])==(1,0,1)
    assert client.get('/api/v1/transactions').json()['items'][0]['batch_id']==old


def test_history_failure_rolls_back_without_archiving_current_batch(client,database):
    active=confirm(client,preview(client)).json()['batch_id']
    item=historical_preview(client,workbook([('91',[ROW])])).json()
    with database[0].begin() as connection:
        connection.exec_driver_sql("CREATE TRIGGER fail_history BEFORE INSERT ON transactions BEGIN SELECT RAISE(ABORT, 'synthetic'); END")
    assert confirm(client,item).status_code==503
    stats=client.get('/api/v1/dashboard').json()
    assert stats['total']==5 and stats['new']==5 and stats['active_batch']['id']==active
    assert client.get('/api/v1/batches').json()['total']==1


def test_history_wrong_format_missing_columns_and_unknown_mode(client):
    assert client.post('/api/v1/imports/preview',params={'kind':'historical-priority','filename':'old.csv'},content=b'a,b').json()['code']=='historical_xlsx_required'
    assert client.post('/api/v1/imports/preview',params={'kind':'unknown','filename':'old.xlsx'},content=b'bad').status_code==422
    book=Workbook();book.active.append(['Order ID']);book.active.append(['123'])
    stream=io.BytesIO();book.save(stream)
    response=historical_preview(client,stream.getvalue())
    assert response.json()['code']=='historical_columns_missing'
    # Regular uploads still reject four-column old workbooks.
    assert client.post('/api/v1/imports/preview',params={'filename':'old.xlsx'},content=workbook([('91',[ROW])])).json()['code']=='missing_columns'


def test_approved_optional_source_column_is_excluded_before_code_check(client):
    book=Workbook();sheet=book.active;sheet.title='91'
    sheet.append(REQUIRED+['Transaction Gateway Response Code','Acquirer Response Code'])
    sheet.append(ROW+['APPROVED','05'])
    sheet.append(ROW+['Declined','91'])
    stream=io.BytesIO();book.save(stream)
    item=historical_preview(client,stream.getvalue()).json()
    assert item['total']==2 and item['approved']==1 and item['remaining']==1
    assert confirm(client,item).json()['inserted']==1
