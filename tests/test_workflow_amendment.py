from dataclasses import replace
from datetime import date, datetime, timezone
import hashlib

from alembic import command
from alembic.config import Config
from sqlalchemy import select, text

from app.database import make_engine
from app.domain.batches import batch_context, export_highlight
from app.domain.classification import prepare_rows
from app.models import ApplicationState, ImportBatch, Transaction
from app.services import import_service
from test_rules import HEADERS, row


def test_original_literal_91_routing_is_not_broadened_by_normalization():
    prepared = prepare_rows(HEADERS, [row(code) for code in ["91", " 91 ", "091", "91.0", "Error 91", "05"]])
    assert prepared.priority_rows == 2
    assert [(r.error_code, r.workflow) for r in prepared.records] == [
        ("91", "PRIORITY"), ("91", "PRIORITY"), ("091", "OTHER"),
        ("91.0", "OTHER"), ("ERROR 91", "OTHER"), ("05", "OTHER"),
    ]


def test_date_ranges_are_calculated_from_qualifying_transaction_dates():
    prepared = prepare_rows(HEADERS, [row(day="24/10/2026"), row(day="2026-10-23"),
                                     row(day="2026-10-01"), row(day="bad"),
                                     row(gateway="Approved", day="2020-01-01")])
    context = batch_context(prepared, datetime(2026, 10, 26, 9, tzinfo=timezone.utc))
    assert context["transaction_date_start"] == date(2026, 10, 1)
    assert context["transaction_date_end"] == date(2026, 10, 24)
    assert context["latest_batch_date_start"] == date(2026, 10, 23)
    assert context["latest_batch_date_end"] == date(2026, 10, 24)
    assert context["scheduled_rows"] == 2
    assert context["outside_window_rows"] == 1


def test_unscheduled_upload_does_not_guess_or_drop_records(database, monkeypatch):
    _, factory, _ = database
    instant = datetime(2026, 10, 27, 9, tzinfo=timezone.utc)  # Tuesday
    monkeypatch.setattr(import_service, "utc_now", lambda: instant)
    prepared = prepare_rows(HEADERS, [row(day="2026-10-25")])
    context = batch_context(prepared, instant)
    assert context["outside_schedule"] is True
    assert context["scheduled_dates"] == []
    assert context["latest_batch_date_start"] is None
    result = import_service.commit_batch(factory, prepared, filename="synthetic.csv",
                                         sha256=hashlib.sha256(b"unscheduled").hexdigest())
    assert result["inserted"] == 1
    assert {"code": "outside_scheduled_batch_window"} in result["warnings"]
    with factory() as session:
        assert session.scalar(select(Transaction)).record_age == "NEW"


def test_export_highlight_uses_date_age_and_window_together():
    window = ["2026-10-22", "2026-10-23", "2026-10-24"]
    assert export_highlight("23/10/2026", "NEW", window)
    assert not export_highlight("2026-10-23", "HISTORICAL", window)
    assert not export_highlight("2026-10-01", "NEW", window)
    assert not export_highlight("invalid date", "NEW", window)
    assert not export_highlight(None, "NEW", window)
    assert not export_highlight("2026-10-23", "NEW", [])


def test_timer_ranges_counts_and_warnings_are_persisted(database, monkeypatch):
    _, factory, _ = database
    monkeypatch.setattr(import_service, "utc_now", lambda: datetime(2026, 10, 26, 9, tzinfo=timezone.utc))
    ticks = iter([100.0, 102.5])
    monkeypatch.setattr(import_service, "perf_counter", lambda: next(ticks))
    prepared = replace(prepare_rows(HEADERS, [row("91", day="2026-10-23"),
                                             row("05", day="2026-10-01"),
                                             row(gateway="Approved")]), preparation_seconds=1.25)
    result = import_service.commit_batch(factory, prepared, filename="synthetic.csv",
                                         sha256=hashlib.sha256(b"timer").hexdigest())
    assert result["processing_seconds"] == 3.75
    assert result["priority_added"] == result["other_errors_added"] == result["approved_excluded"] == 1
    assert result["total_rows"] == 3
    assert {"code": "transaction_dates_outside_batch_window", "count": 1} in result["warnings"]
    with factory() as session:
        batch = session.get(ImportBatch, result["batch_id"])
        assert batch.processing_seconds == 3.75
        assert batch.transaction_date_start == date(2026, 10, 1)
        assert batch.transaction_date_end == date(2026, 10, 23)
        assert batch.scheduled_dates == ["2026-10-23", "2026-10-24", "2026-10-25"]


def test_metadata_migration_preserves_existing_rows_and_active_batch(tmp_path, monkeypatch):
    from conftest import ROOT
    url = "sqlite:///" + str(tmp_path / "existing.db")
    monkeypatch.setenv("DATABASE_URL", url)
    config = Config(str(ROOT / "alembic.ini"))
    command.upgrade(config, "0001")
    engine = make_engine(url)
    try:
        with engine.begin() as conn:
            conn.execute(text("""INSERT INTO import_batches
                (id, source_filename, source_format, sha256, uploaded_at, total_rows,
                 approved_rows, processed_rows, priority_rows, other_error_rows, scheduled_dates, warnings)
                VALUES (7, 'synthetic.csv', 'csv', :digest, '2026-10-25T09:00:00', 1, 0, 1, 0, 1, '[]', '[]')"""),
                {"digest": "a" * 64})
            conn.execute(text("""INSERT INTO transactions
                (id,order_id,rrn,amount_raw,transaction_date_raw,transaction_type,gateway_response,
                 acquirer_response_code,error_code,workflow,record_age,batch_id,source_row,created_at,updated_at)
                VALUES (42,'0001','0002','9.50','invalid','Purchase','Declined','05','05','OTHER','NEW',7,2,
                '2026-10-25T09:00:00','2026-10-25T09:00:00')"""))
            conn.execute(text("UPDATE application_state SET active_batch_id=7, generation=1 WHERE id=1"))
            original_columns = [row[1] for row in conn.execute(text("PRAGMA table_info(transactions)"))]
            select_original = "SELECT " + ",".join(original_columns) + " FROM transactions"
            before = conn.execute(text(select_original)).fetchall()
        command.upgrade(config, "head")
        command.check(config)
        with engine.connect() as conn:
            assert conn.execute(text(select_original)).fetchall() == before
            assert conn.execute(text("SELECT active_batch_id FROM application_state")).scalar() == 7
            assert conn.execute(text("SELECT processing_seconds,transaction_date_start,transaction_date_end FROM import_batches")).one() == (None, None, None)
        command.downgrade(config, "0001")
        command.upgrade(config, "head")
        with engine.connect() as conn:
            assert conn.execute(text(select_original)).fetchall() == before
    finally:
        engine.dispose()
