from typing import Literal
from datetime import datetime
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Query, Request, Response
from sqlalchemy import func, select
from starlette.concurrency import run_in_threadpool

from app.domain.errors import BusinessError
from app.models import ApplicationState, AuditEvent, ExportEvent, ImportBatch, Transaction
from app.repositories.transactions import batch_dict, conditions, summary, transaction_dict
from app.schemas import ConfirmImport, ConfirmBatchDeletion, Filters, get_filters
from app.services.batch_service import delete_batch
from app.services.export_service import generate_export
from app.services.file_service import MAX_BYTES
from app.services.preview_service import cancel_preview, confirm_preview, create_preview

router = APIRouter(prefix='/api/v1', tags=['application'])


@router.get('/dashboard')
def dashboard(request: Request, filters: Filters = Depends(get_filters)):
    with request.app.state.sessions() as session:
        return {**summary(session, filters), 'export_stamp': datetime.now(ZoneInfo(request.app.state.settings.timezone)).strftime('%d%m%y')}


@router.get('/transactions')
def transactions(request: Request, filters: Filters = Depends(get_filters),
                 page: int = Query(1, ge=1), page_size: int = Query(25, ge=1, le=100),
                 sort: Literal['newest', 'oldest', 'date'] = 'newest'):
    with request.app.state.sessions() as session:
        terms = conditions(filters)
        count = session.scalar(select(func.count()).select_from(Transaction).where(*terms))
        ordering = Transaction.transaction_date.desc().nullslast() if sort == 'date' else Transaction.id.asc() if sort == 'oldest' else Transaction.id.desc()
        rows = session.scalars(select(Transaction).where(*terms).order_by(ordering, Transaction.id.desc()).offset((page-1)*page_size).limit(page_size)).all()
        return {'total': count, 'page': page, 'page_size': page_size, 'items': [transaction_dict(row) for row in rows]}


@router.get('/transactions/{record_id}')
def transaction_detail(record_id: int, request: Request):
    with request.app.state.sessions() as session:
        record = session.get(Transaction, record_id)
        if not record:
            raise BusinessError('record_not_found')
        batch = session.get(ImportBatch, record.batch_id)
        return {'record': transaction_dict(record), 'batch': batch_dict(batch)}


@router.get('/metadata')
def metadata(request: Request):
    with request.app.state.sessions() as session:
        codes = list(session.scalars(select(Transaction.error_code).distinct().order_by(Transaction.error_code)))
        return {'codes': codes, 'timezone': request.app.state.settings.timezone,
                'authentication_enabled': False, 'manual_status_enabled': False}


@router.get('/batches')
def batches(request: Request, page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100)):
    with request.app.state.sessions() as session:
        active = session.get(ApplicationState, 1).active_batch_id
        rows = session.scalars(select(ImportBatch).order_by(ImportBatch.id.desc()).offset((page-1)*page_size).limit(page_size)).all()
        return {'total': session.scalar(select(func.count()).select_from(ImportBatch)),
                'items': [batch_dict(batch, active) for batch in rows]}


@router.get('/batches/{batch_id}')
def batch_detail(batch_id: int, request: Request):
    with request.app.state.sessions() as session:
        batch = session.get(ImportBatch, batch_id)
        if not batch:
            raise BusinessError('record_not_found')
        return batch_dict(batch, session.get(ApplicationState, 1).active_batch_id)


@router.delete('/batches/{batch_id}')
def remove_batch(batch_id: int, body: ConfirmBatchDeletion, request: Request):
    return delete_batch(request.app.state.sessions, batch_id, body.expected_records)


@router.post('/imports/preview')
async def preview(request: Request, filename: str = Query(..., min_length=1, max_length=255),
                  kind: Literal['source', 'historical-priority', 'historical-other'] = 'source',
                  only_new_rows: bool = True):
    payload = bytearray()
    async for chunk in request.stream():
        payload.extend(chunk)
        if len(payload) > MAX_BYTES:
            raise BusinessError('file_too_large')
    return await run_in_threadpool(create_preview, request, bytes(payload), filename, kind, only_new_rows)


@router.post('/imports/{preview_id}/confirm')
def confirm(preview_id: str, body: ConfirmImport, request: Request):
    return confirm_preview(request, preview_id, body.allow_repeat)


@router.delete('/imports/previews/{preview_id}')
def cancel(preview_id: str, request: Request):
    return cancel_preview(request, preview_id)


@router.get('/exports/history')
def export_history(request: Request):
    with request.app.state.sessions() as session:
        rows = session.scalars(select(ExportEvent).order_by(ExportEvent.id.desc()).limit(20)).all()
        return [{'id': row.id, 'filename': row.filename, 'type': row.export_type, 'at': row.exported_at,
                 'rows': row.row_count, 'sheets': row.sheet_count, 'date_start': row.date_start,
                 'date_end': row.date_end, 'by': None} for row in rows]


@router.get('/exports/{kind}')
def export(kind: Literal['priority-errors', 'other-errors'], request: Request, filters: Filters = Depends(get_filters)):
    filename, payload = generate_export(request.app.state.sessions, kind, filters, request.app.state.settings.timezone)
    return Response(payload, media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                    headers={'Content-Disposition': f'attachment; filename="{filename}"', 'Cache-Control': 'no-store'})
