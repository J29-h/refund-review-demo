from sqlalchemy import select, update

from app.domain.errors import BusinessError
from app.models import ApplicationState, ImportBatch, Transaction


class BatchRepository:
    def __init__(self, session):
        self.session = session

    def lock_imports(self):
        result = self.session.execute(update(ApplicationState).where(ApplicationState.id == 1)
                                      .values(generation=ApplicationState.generation + 1))
        if result.rowcount != 1:
            raise BusinessError("database_not_initialized")

    def receipt_exists(self, digest):
        return self.session.scalar(select(ImportBatch.id).where(ImportBatch.sha256 == digest).limit(1)) is not None

    def active_batch_id(self):
        return self.session.get(ApplicationState, 1).active_batch_id

    def activate(self, batch_id, timestamp):
        result = self.session.execute(update(Transaction).where(Transaction.record_age == "NEW")
                                      .values(record_age="HISTORICAL", updated_at=timestamp))
        self.session.execute(update(ApplicationState).where(ApplicationState.id == 1)
                             .values(active_batch_id=batch_id))
        return result.rowcount
