import hashlib
import secrets
from dataclasses import replace
from datetime import timedelta, timezone

from sqlalchemy import delete, select

from app.domain.batches import batch_context
from app.domain.errors import BusinessError
from app.models import ImportBatch, ImportPreview, utc_now
from app.repositories.batches import BatchRepository
from app.services.file_service import parse_file
from app.services.historical_file_service import parse_historical_file
from app.services.import_service import commit_batch
from app.services.incremental_service import new_records
from app.domain.data_quality import review_quality


def owner_key(request):
    return hashlib.sha256(request.state.browser_session.encode()).hexdigest()


def clean_name(filename):
    name = filename.replace('\\', '/').split('/')[-1].strip()
    if not name or len(name) > 255:
        raise BusinessError("invalid_filename")
    return name


def cleanup_expired(factory, folder):
    with factory.begin() as session:
        BatchRepository(session).lock_imports()
        rows = session.scalars(select(ImportPreview).where(ImportPreview.expires_at < utc_now(), ImportPreview.batch_id.is_(None)).limit(100)).all()
        for row in rows:
            session.delete(row)
            (folder / row.id).unlink(missing_ok=True)


def parse_preview_file(payload, filename, kind):
    if kind == 'source':
        prepared, notes = parse_file(payload, filename)
        sheets = sorted({r.source_sheet for r in prepared.records if r.source_sheet})
    else:
        prepared, notes, sheets = parse_historical_file(payload, filename, kind)
    prepared, quality_notes, samples = review_quality(prepared)
    return prepared, notes + quality_notes, sheets, samples


def create_preview(request, payload, filename, kind='source', only_new_rows=True):
    filename = clean_name(filename)
    prepared, notes, sheets, quality_samples = parse_preview_file(payload, filename, kind)
    folder = request.app.state.settings.data_dir / 'uploads'
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    cleanup_expired(request.app.state.sessions, folder)
    identifier = secrets.token_hex(24)
    path = folder / identifier
    now = utc_now()
    digest = hashlib.sha256(payload).hexdigest()
    with path.open('xb') as file:
        path.chmod(0o600)
        file.write(payload)
    try:
        with request.app.state.sessions.begin() as session:
            BatchRepository(session).lock_imports()
            receipt = session.scalar(select(ImportBatch.id).where(ImportBatch.sha256 == digest).limit(1))
            records, skipped, skipped_priority, unmatchable = prepared.records, 0, 0, 0
            if only_new_rows:
                records, skipped, skipped_priority, unmatchable = new_records(session, prepared.records)
            session.add(ImportPreview(id=identifier, owner_hash=owner_key(request), source_filename=filename,
                                     sha256=digest, import_kind=kind, only_new_rows=only_new_rows, created_at=now, expires_at=now + timedelta(minutes=30)))
    except Exception:
        path.unlink(missing_ok=True)
        raise
    if unmatchable:
        notes.append({'code': 'unmatchable_rows', 'count': unmatchable})
    context = batch_context(replace(prepared, records=records), now, request.app.state.settings.timezone)
    if kind != 'source':
        context.update(scheduled_dates=[], outside_schedule=False, outside_window_rows=0, scheduled_rows=0, latest_batch_date_start=None, latest_batch_date_end=None)
    if context['outside_schedule']:
        notes.append({'code': 'outside_scheduled_batch_window'})
    if prepared.invalid_dates:
        notes.append({'code': 'invalid_dates_preserved', 'count': prepared.invalid_dates})
    if prepared.invalid_amounts:
        notes.append({'code': 'invalid_amounts_preserved', 'count': prepared.invalid_amounts})
    if context['outside_window_rows']:
        notes.append({'code': 'transaction_dates_outside_batch_window', 'count': context['outside_window_rows']})
    unknown = {r.error_code for r in prepared.records if not r.error_code.isdigit()}
    if unknown:
        notes.append({'code': 'non_numeric_error_codes', 'count': len(unknown)})
    return {'excluded_rows': prepared.excluded_rows, 'quality_samples': quality_samples,
            'only_new_rows': only_new_rows, 'new_rows': len(records), 'already_present': skipped,
            'new_priority': prepared.priority_rows - skipped_priority, 'new_other': len(records) - (prepared.priority_rows - skipped_priority), 'kind': kind, 'historical_import': kind != 'source', 'sheets': sheets, 'preview_id': identifier, 'filename': filename, 'total': prepared.total_rows,
            'approved': prepared.approved_rows, 'remaining': len(prepared.records),
            'priority': prepared.priority_rows, 'other': len(prepared.records) - prepared.priority_rows,
            'codes': sorted({r.error_code for r in prepared.records}), 'warnings': notes,
            'duplicate_file': receipt is not None, 'expires_at': now + timedelta(minutes=30),
            **context,
            'sample': [{'order_id': r.order_id, 'rrn': r.rrn, 'amount': r.amount_raw,
                        'date': r.transaction_date or r.transaction_date_raw, 'code': r.error_code} for r in records[:8]]}


def require_preview(session, identifier, owner):
    preview = session.get(ImportPreview, identifier)
    if not preview or preview.owner_hash != owner:
        raise BusinessError('preview_not_found')
    if preview.batch_id is not None:
        raise BusinessError('preview_consumed')
    if preview.expires_at.replace(tzinfo=timezone.utc) <= utc_now():
        raise BusinessError('preview_expired')
    return preview


def confirm_preview(request, identifier, allow_repeat=False):
    factory = request.app.state.sessions
    with factory() as session:
        preview = require_preview(session, identifier, owner_key(request))
        filename, digest, kind, only_new_rows = preview.source_filename, preview.sha256, preview.import_kind, preview.only_new_rows
    path = request.app.state.settings.data_dir / 'uploads' / identifier
    try:
        payload = path.read_bytes()
    except FileNotFoundError:
        raise BusinessError('preview_not_found') from None
    if hashlib.sha256(payload).hexdigest() != digest:
        raise BusinessError('preview_changed')
    prepared, notes, sheets, quality_samples = parse_preview_file(payload, filename, kind)
    result = commit_batch(factory, prepared, filename=filename, sha256=digest,
                          source_format=filename.rsplit('.', 1)[-1].lower(), allow_repeat=allow_repeat,
                          timezone=request.app.state.settings.timezone, preview_id=identifier,
                          owner_hash=owner_key(request), extra_warnings=notes, historical=kind != 'source', only_new_rows=only_new_rows)
    path.unlink(missing_ok=True)
    return result


def cancel_preview(request, identifier):
    with request.app.state.sessions.begin() as session:
        BatchRepository(session).lock_imports()
        preview = require_preview(session, identifier, owner_key(request))
        session.delete(preview)
    (request.app.state.settings.data_dir / 'uploads' / identifier).unlink(missing_ok=True)
    return {'cancelled': True}
