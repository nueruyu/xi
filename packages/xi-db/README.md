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
triggers and preserve any row IDs used as history cursors.

The standalone Alembic CLI opens the database read-only. Start Xi to apply
migrations. At startup, pre-Alembic databases pass through the frozen legacy
upgrade code before joining the revision history. New databases start at the
initial revision.

Revision 0001 and the unversioned upgrade share frozen Alembic operations for
the baseline schema, not the current Core metadata. The unversioned upgrade
retains SQL for SQLite triggers, transaction control, the in-place nullable
reference, and the ordered backfills for tool events and their activity groups.
