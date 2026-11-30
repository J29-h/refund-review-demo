import os
from pathlib import Path

os.environ.update(PRIORITY_CODE="91", REVIEW_DAYS="mon,wed,fri", APP_TIMEZONE="UTC")

import pytest
from alembic import command
from alembic.config import Config

from app.database import make_engine, sessions

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def database(tmp_path, monkeypatch):
    url = "sqlite:///" + str(tmp_path / "test.db")
    monkeypatch.setenv("DATABASE_URL", url)
    config = Config(str(ROOT / "alembic.ini"))
    command.upgrade(config, "head")
    engine = make_engine(url)
    yield engine, sessions(engine), config
    engine.dispose()
