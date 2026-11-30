"""Explicit development database initialization: python -m app.init_db."""
import os
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy.engine import make_url

from app.config import ROOT, Settings


def main():
    url = make_url(Settings.from_env().database_url)
    path = None
    if url.get_backend_name() == "sqlite" and url.database and url.database != ":memory:":
        path = Path(url.database)
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    # Restrict new database and journal files without changing the process globally.
    previous_mask = os.umask(0o077)
    try:
        command.upgrade(Config(str(ROOT / "alembic.ini")), "head")
    finally:
        os.umask(previous_mask)
    print("Database schema is up to date. No transaction records imported.")


if __name__ == "__main__":
    main()
