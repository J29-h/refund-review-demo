"""Delete a batch and its records atomically, preserving an audit receipt."""
from sqlalchemy import delete, func, select, update

from app.domain.errors import BusinessError
from app.models import ApplicationState, AuditEvent, ImportBatch, ImportPreview, Transaction, utc_now
from app.repositories.batches import BatchRepository


def delete_batch(factory, batch_id, expected_records):
    with factory.begin() as session:
        repository = BatchRepository(session)
        repository.lock_imports()
        batch = session.get(ImportBatch, batch_id)
        if batch is None:
            raise BusinessError('record_not_found')
        count = session.scalar(select(func.count()).select_from(Transaction).where(Transaction.batch_id == batch_id))
        if count != expected_records:
            raise BusinessError('batch_changed')
        state = session.get(ApplicationState, 1)
        was_active = state.active_batch_id == batch_id
        filename = batch.source_filename
        # Release every foreign key before removing the parent batch.
        session.execute(delete(ImportPreview).where(ImportPreview.batch_id == batch_id))
        session.execute(update(AuditEvent).where(AuditEvent.batch_id == batch_id).values(batch_id=None))
        session.execute(delete(Transaction).where(Transaction.batch_id == batch_id))
        if was_active:
            remaining = session.scalar(select(func.max(Transaction.batch_id)).join(ImportBatch, ImportBatch.id == Transaction.batch_id).where(ImportBatch.historical_import.is_(False)))
            repository.activate(remaining, utc_now())
            if remaining is not None:
                session.execute(update(Transaction).where(Transaction.batch_id == remaining)
                                .values(record_age='NEW', updated_at=utc_now()))
            session.expire(state)
        active = state.active_batch_id
        session.delete(batch)
        session.add(AuditEvent(action='batch_deleted', details={
            'deleted_batch_id': batch_id, 'filename': filename,
            'deleted_records': count, 'active_batch_id': active,
        }))
        session.flush()
    return {'deleted_batch_id': batch_id, 'deleted_records': count, 'active_batch_id': active}
