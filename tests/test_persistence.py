from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
import hashlib
from decimal import Decimal
from threading import Barrier
from io import StringIO

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import event, func, select, text
from sqlalchemy.exc import IntegrityError

from app.domain.classification import prepare_rows
from app.domain.errors import BusinessError
from app.models import ApplicationState, AuditEvent, ImportBatch, Transaction
from app.services.import_service import commit_batch
from test_rules import HEADERS, row


def store(factory, seed, rows=None, **kwargs):
    prepared = prepare_rows(HEADERS, rows if rows is not None else [row(), row()])
    return commit_batch(factory, prepared, filename="synthetic.csv",
                        sha256=hashlib.sha256(seed.encode()).hexdigest(), **kwargs)


def test_latest_batch_archives_every_duplicate_but_keeps_dates_and_no_work_status(database):
    _, factory, _ = database
    first = store(factory, "first")
    second = store(factory, "second", [row("91", day="2020-01-01")])
    assert second["archived"] == 2
    with factory() as session:
        records = session.scalars(select(Transaction).order_by(Transaction.id)).all()
        assert [r.record_age for r in records] == ["HISTORICAL", "HISTORICAL", "NEW"]
        assert all(r.status is None for r in records)
        assert all(r.transaction_amount == Decimal("100.25") for r in records)
        assert records[0].created_at == records[1].created_at
        assert session.get(ApplicationState, 1).active_batch_id == second["batch_id"]
        assert session.scalar(select(func.count()).select_from(AuditEvent)) == 2


def test_approved_only_and_empty_never_replace_active_batch(database):
    _, factory, _ = database
    initial = store(factory, "initial")
    approved = store(factory, "approved", [row(gateway="APPROVED")])
    assert approved["inserted"] == approved["archived"] == 0
    with pytest.raises(BusinessError, match="empty_file"):
        store(factory, "empty", [])
    with factory() as session:
        assert session.get(ApplicationState, 1).active_batch_id == initial["batch_id"]
        assert session.scalar(select(func.count()).select_from(Transaction).where(Transaction.record_age == "NEW")) == 2


def test_receipt_replay_guard_and_explicit_repeat(database):
    _, factory, _ = database
    store(factory, "same")
    with pytest.raises(BusinessError, match="file_already_imported"):
        store(factory, "same")
    repeat = store(factory, "same", allow_repeat=True)
    assert repeat["inserted"] == repeat["archived"] == 2
    with factory() as session:
        assert session.scalar(select(func.count()).select_from(Transaction)) == 4
        assert session.scalar(select(func.count()).select_from(ImportBatch)) == 2


def test_failure_after_archive_rolls_back_rows_receipt_state_and_audit(database):
    engine, factory, _ = database
    initial = store(factory, "initial")

    def break_transaction_insert(conn, cursor, statement, params, context, many):
        if statement.startswith("INSERT INTO transactions"):
            raise RuntimeError("synthetic insert failure")

    event.listen(engine, "before_cursor_execute", break_transaction_insert)
    try:
        with pytest.raises(RuntimeError, match="synthetic"):
            store(factory, "failure")
    finally:
        event.remove(engine, "before_cursor_execute", break_transaction_insert)
    with factory() as session:
        assert session.get(ApplicationState, 1).active_batch_id == initial["batch_id"]
        assert session.scalar(select(func.count()).select_from(ImportBatch)) == 1
        assert session.scalar(select(func.count()).select_from(AuditEvent)) == 1
        assert session.scalar(select(func.count()).select_from(Transaction).where(Transaction.record_age == "NEW")) == 2


@pytest.mark.parametrize("same_file", [True, False])
def test_concurrent_imports(database, same_file):
    _, factory, _ = database
    barrier = Barrier(2)

    def worker(number):
        barrier.wait(timeout=10)
        try:
            return store(factory, "same" if same_file else str(number))
        except BusinessError as error:
            return error.code

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(worker, [1, 2]))
    with factory() as session:
        assert session.scalar(select(func.count()).select_from(Transaction).where(Transaction.record_age == "NEW")) == 2
        assert session.scalar(select(func.count()).select_from(Transaction)) == (2 if same_file else 4)
        if same_file:
            assert results.count("file_already_imported") == 1
        else:
            assert session.scalar(select(func.count()).select_from(Transaction).where(Transaction.record_age == "HISTORICAL")) == 2


def test_foreign_keys_and_migrations(database):
    engine, factory, config = database
    with engine.connect() as conn:
        assert conn.scalar(text("PRAGMA foreign_keys")) == 1
    command.upgrade(config, "head")
    with factory() as session:
        assert session.get(ApplicationState, 1).generation == 0
    command.check(config)
    command.downgrade(config, "base")
    command.upgrade(config, "head")
    assert store(factory, "after_migration")["inserted"] == 2


def test_high_precision_amount_is_never_converted_to_float(database):
    _, factory, _ = database
    raw = "999999999999999999.123456"
    store(factory, "precise", [row(amount=raw)])
    with factory() as session:
        record = session.scalar(select(Transaction))
        assert record.amount_raw == raw
        assert record.transaction_amount == Decimal(raw)


def test_postgresql_migration_sql_compiles_without_sqlite_commands(database, monkeypatch):
    _, _, config = database
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://placeholder@localhost/test")
    output = StringIO()
    offline = Config(config.config_file_name, output_buffer=output)
    command.upgrade(offline, "head", sql=True)
    sql = output.getvalue()
    assert "NUMERIC(24, 6)" in sql
    assert "INSERT INTO application_state" in sql
    assert "PRAGMA" not in sql
