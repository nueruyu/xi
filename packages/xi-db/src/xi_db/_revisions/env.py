from pathlib import Path

from alembic import context
from alembic.migration import MigrationContext
from sqlalchemy import URL, create_engine
from sqlalchemy.engine import Connection
from xi_db import metadata
from xi_db._dialect import SQLITE_DIALECT


def _run(connection: Connection) -> None:
    context.configure(
        connection=connection,
        target_metadata=metadata,
        render_as_batch=True,
        compare_server_default=True,
    )
    with context.begin_transaction():
        context.run_migrations()


if context.is_offline_mode():
    raise RuntimeError("Xi migrations require a live SQLite connection.")

connection: object = context.config.attributes.get("connection")
if isinstance(connection, Connection):
    _run(connection)
else:
    database = context.get_x_argument(as_dictionary=True).get("database")
    if database is None:
        raise RuntimeError("Pass -x database=/path/to/a/versioned/xi.sqlite3.")
    engine = create_engine(
        URL.create(
            f"sqlite+{SQLITE_DIALECT}",
            database=Path(database).resolve().as_uri(),
            query={"mode": "ro", "uri": "true"},
        ),
        hide_parameters=True,
    )
    with engine.connect() as conn:
        if not MigrationContext.configure(conn).get_current_heads():
            raise RuntimeError(
                "Start Xi to upgrade this database before using the read-only Alembic CLI."
            )
        _run(conn)
