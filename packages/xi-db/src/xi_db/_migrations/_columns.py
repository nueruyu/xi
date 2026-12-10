from sqlalchemy import inspect
from sqlalchemy.engine import Connection


def column_names(connection: Connection, table: str) -> set[str]:
    inspector = inspect(connection)
    if not inspector.has_table(table):
        return set()
    return {column["name"] for column in inspector.get_columns(table)}
