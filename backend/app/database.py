from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker


def make_engine(url):
    if not url.startswith(("sqlite:", "postgresql+psycopg:")):
        raise ValueError("Use SQLite or PostgreSQL with the psycopg driver.")
    engine = create_engine(url, pool_pre_ping=True, hide_parameters=True, connect_args=(
        {"check_same_thread": False, "timeout": 30} if url.startswith("sqlite:") else {}
    ))
    if engine.dialect.name == "sqlite":
        @event.listens_for(engine, "connect")
        def configure_sqlite(connection, _):
            connection.isolation_level = None
            cursor = connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.execute("PRAGMA busy_timeout=30000")
            cursor.close()

        @event.listens_for(engine, "begin")
        def explicit_begin(connection):
            connection.exec_driver_sql("BEGIN")
    return engine


def sessions(engine):
    return sessionmaker(engine, expire_on_commit=False)
