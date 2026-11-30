"""Lossless decimal storage on both supported database engines."""
from decimal import Decimal

from sqlalchemy import Numeric, String
from sqlalchemy.types import TypeDecorator


class ExactAmount(TypeDecorator):
    # SQLite NUMERIC affinity converts large decimals to binary floating point.
    # Store canonical decimal text there; PostgreSQL uses native NUMERIC.
    impl = Numeric(24, 6)
    cache_ok = True

    def load_dialect_impl(self, dialect):
        return dialect.type_descriptor(String(64) if dialect.name == "sqlite" else Numeric(24, 6))

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        return str(value) if dialect.name == "sqlite" else value

    def process_result_value(self, value, dialect):
        return None if value is None else Decimal(str(value))
