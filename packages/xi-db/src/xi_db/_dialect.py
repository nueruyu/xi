from collections import defaultdict
from typing import cast

from sqlalchemy.dialects import registry
from sqlalchemy.dialects.sqlite.aiosqlite import SQLiteDialect_aiosqlite
from sqlalchemy.dialects.sqlite.base import SQLiteDialect
from sqlalchemy.dialects.sqlite.pysqlite import SQLiteDialect_pysqlite
from sqlalchemy.engine import Connection
from sqlalchemy.engine.interfaces import ReflectedForeignKeyConstraint
from sqlalchemy.engine.reflection import cache


class _ForeignKeyActions(SQLiteDialect):
    @cache
    def get_foreign_keys(
        self,
        connection: Connection,
        table_name: str,
        schema: str | None = None,
        **kw: object,
    ) -> list[ReflectedForeignKeyConstraint]:
        keys = cast(
            list[ReflectedForeignKeyConstraint],
            super().get_foreign_keys(connection, table_name, schema=schema, **kw),
        )
        if not keys:
            return keys

        # SQLAlchemy reads foreign key actions only from table-level DDL. Xi's
        # existing files also have inline REFERENCES ... ON DELETE clauses.
        pragma = connection.exec_driver_sql(
            """SELECT id, "table", "from", "to", on_update, on_delete
               FROM pragma_foreign_key_list(?, ?) ORDER BY id, seq""",
            (table_name, schema or "main"),
        )
        entries: dict[int, list[tuple[str, str, str | None, str, str]]] = defaultdict(
            list
        )
        for id_, table, local, remote, update, delete in pragma.tuples():
            entries[id_].append((table, local, remote, update, delete))

        for key in keys:
            for clauses in entries.values():
                table, _, _, update, delete = clauses[0]
                remote_columns = [clause[2] for clause in clauses]
                if (
                    key["referred_table"] == table
                    and key["constrained_columns"] == [clause[1] for clause in clauses]
                    and (
                        key["referred_columns"] == remote_columns
                        or all(column is None for column in remote_columns)
                    )
                ):
                    options = key.setdefault("options", {})
                    if update != "NO ACTION":
                        options["onupdate"] = update
                    if delete != "NO ACTION":
                        options["ondelete"] = delete
                    break
        return keys


class XiSqliteDialect(_ForeignKeyActions, SQLiteDialect_pysqlite):
    supports_statement_cache = True


class XiAsyncSqliteDialect(_ForeignKeyActions, SQLiteDialect_aiosqlite):
    supports_statement_cache = True


SQLITE_DIALECT = "xi"
ASYNC_SQLITE_DIALECT = "xi_async"
registry.register(f"sqlite.{SQLITE_DIALECT}", __name__, "XiSqliteDialect")
registry.register(f"sqlite.{ASYNC_SQLITE_DIALECT}", __name__, "XiAsyncSqliteDialect")
