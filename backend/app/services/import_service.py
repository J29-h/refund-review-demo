"""Atomic internal import boundary; not exposed as an upload API until phase 2."""
import re
from datetime import timezone as utc_timezone
from dataclasses import asdict, replace
from time import perf_counter

from app.domain.classification import PreparedBatch
from app.domain.batches import batch_context
from app.domain.errors import BusinessError
from app.models import AuditEvent, ImportBatch, Transaction, utc_now
from app.models import ImportPreview
from sqlalchemy import select
from app.repositories.batches import BatchRepository
from app.services.incremental_service import new_records


def commit_batch(session_factory, prepared: PreparedBatch, *, filename, sha256,
                 source_format="csv", allow_repeat=False, timezone="UTC",
                 preview_id=None, owner_hash=None, extra_warnings=(), historical=False, only_new_rows=False):
    started = perf_counter()
    if not re.fullmatch(r"[a-f0-9]{64}", sha256):
        raise BusinessError("invalid_file_digest")
    if source_format not in {"csv", "xlsx"}:
        raise BusinessError("unsupported_format")
    safe_name = filename.replace("\\", "/").split("/")[-1].strip()
    if not safe_name or len(safe_name) > 255:
        raise BusinessError("invalid_filename")
    now = utc_now()
    with session_factory.begin() as session:
        # First statement obtains the SQLite write lock or PostgreSQL row lock.
        # Both receipt validation and active-batch replacement are serialized.
        repository = BatchRepository(session)
        repository.lock_imports()
        preview = None
        if preview_id is not None:
            preview = session.scalar(select(ImportPreview).where(ImportPreview.id == preview_id).with_for_update())
            if not preview or preview.owner_hash != owner_hash:
                raise BusinessError("preview_not_found")
            if preview.batch_id is not None:
                raise BusinessError("preview_consumed")
            if preview.expires_at.replace(tzinfo=utc_timezone.utc) <= utc_now():
                raise BusinessError("preview_expired")
            if (preview.import_kind != 'source') != historical:
                raise BusinessError('preview_changed')
            if preview.sha256 != sha256:
                raise BusinessError("preview_changed")
        if preview is not None and preview.only_new_rows != only_new_rows:
            raise BusinessError("preview_changed")
        if not allow_repeat and repository.receipt_exists(sha256):
            raise BusinessError("file_already_imported")
        records, skipped, skipped_priority, unmatchable = prepared.records, 0, 0, 0
        if only_new_rows:
            records, skipped, skipped_priority, unmatchable = new_records(session, prepared.records)
        context = batch_context(replace(prepared, records=records), now, timezone)
        if historical:
            context.update(scheduled_dates=[], outside_schedule=False, outside_window_rows=0)
        warnings = list(extra_warnings)
        if prepared.non_refund_rows and not any(n.get("code") == "non_refund_excluded" for n in warnings):
            warnings.append({"code": "non_refund_excluded", "count": prepared.non_refund_rows})
        if unmatchable:
            warnings.append({'code': 'unmatchable_rows', 'count': unmatchable})
        if context["outside_schedule"]:
            warnings.append({"code": "outside_scheduled_batch_window"})
        elif context["outside_window_rows"]:
            warnings.append({"code": "transaction_dates_outside_batch_window",
                             "count": context["outside_window_rows"]})
        if prepared.invalid_dates:
            warnings.append({"code": "invalid_dates_preserved", "count": prepared.invalid_dates})
        if prepared.invalid_amounts:
            warnings.append({"code": "invalid_amounts_preserved", "count": prepared.invalid_amounts})
        unknown = sorted({r.error_code for r in prepared.records if not r.error_code.isdigit()})
        if unknown:
            warnings.append({"code": "non_numeric_error_codes", "count": len(unknown)})
        batch = ImportBatch(
            source_filename=safe_name, source_format=source_format, sha256=sha256, historical_import=historical,
            only_new_rows=only_new_rows, skipped_rows=skipped + prepared.excluded_rows,
            skipped_priority_rows=skipped_priority + prepared.excluded_priority_rows,
            uploaded_at=now, total_rows=prepared.total_rows, approved_rows=prepared.approved_rows,
            processed_rows=len(prepared.records) + prepared.excluded_rows,
            priority_rows=prepared.priority_rows + prepared.excluded_priority_rows,
            other_error_rows=len(prepared.records) + prepared.excluded_rows - prepared.priority_rows - prepared.excluded_priority_rows,
            scheduled_dates=context["scheduled_dates"], warnings=warnings,
            transaction_date_start=context["transaction_date_start"],
            transaction_date_end=context["transaction_date_end"],
        )
        session.add(batch)
        session.flush()
        if preview is not None:
            preview.batch_id = batch.id
        archived = 0
        previous = repository.active_batch_id()
        if records:
            if not historical:
                archived = repository.activate(batch.id, now)
            session.add_all(Transaction(**asdict(record), batch_id=batch.id, record_age="HISTORICAL" if historical else "NEW",
                                        created_at=now, updated_at=now) for record in records)
        session.add(AuditEvent(action="historical_batch_imported" if historical else "batch_imported", batch_id=batch.id, occurred_at=now,
                               details={"inserted": len(records), "archived": archived,
                                        "previous_active_batch_id": previous, "intentional_repeat": allow_repeat, "only_new_rows": only_new_rows, "skipped_rows": skipped, "excluded_rows": prepared.excluded_rows}))
        # Flush all writes before measuring; time excludes user confirmation idle time
        # and the final commit/fsync itself, and is persisted atomically with the batch.
        session.flush()
        batch.processing_seconds = prepared.preparation_seconds + perf_counter() - started
        result = {"historical_import": historical, "batch_id": batch.id, "inserted": len(records), "archived": archived,
                  "only_new_rows": only_new_rows, "skipped_rows": skipped, "excluded_rows": prepared.excluded_rows,
                  "priority_added": sum(r.workflow == 'PRIORITY' for r in records), "other_errors_added": sum(r.workflow == 'OTHER' for r in records),
                  "total_rows": batch.total_rows, "approved_excluded": batch.approved_rows,
                  "processing_seconds": batch.processing_seconds, "warnings": warnings}
    # Rows, active pointer, receipt, duration and audit committed successfully.
    return result
