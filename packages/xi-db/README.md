# xi-db

Owns the Xi SQLite schema, its indexes and triggers, and the upgrade path for
existing database files. Xi keeps its repositories, query services and
application transaction policies in the app.

Migration code works with persisted formats and never imports the application
models that happen to use those formats today.

## Schema changes

Update the Core tables in `_tables.py`, then generate a revision against a
versioned development database:

```sh
uv run alembic -c packages/xi-db/alembic.ini -x database=/path/to/xi.sqlite3 revision --autogenerate -m "Describe the change"
```

Review the generated migration and add data transformations or trigger changes
explicitly. A SQLite batch migration that rebuilds a table must recreate its
triggers and preserve any row IDs used as history cursors. The startup path upgrades versioned databases to head. Pre-Alembic
databases first pass through the frozen legacy upgrade code, then join the
revision history at the initial revision. New databases start at that revision.
