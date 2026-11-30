# Demo architecture

The React/TypeScript interface calls same-origin FastAPI routes. SQLAlchemy stores records in a local SQLite database, and Alembic manages schema changes. The frontend uses local assets rather than external analytics or hosted fonts.

An upload is parsed in memory and then reviewed before confirmation. Quality exclusions and incremental matching are rechecked at confirmation. A serialized import transaction saves the batch receipt, records and active-batch pointer together. Empty imports do not replace the active batch.

Excel exports are generated from saved records with literal identifiers, normalized dates and conditional highlighting. Batch deletion removes its transaction records while preserving the existing audit receipt mechanism.

This demonstration is configured for loopback access. It does not include shared-host launchers, account administration, production deployment files or private infrastructure configuration. All test files and databases are generated temporarily from synthetic values.
