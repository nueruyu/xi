# xi-db

Owns the Xi SQLite schema, its indexes and triggers, and the upgrade path for
existing database files. Xi keeps its repositories, query services and
application transaction policies in the app.

Migration code works with persisted formats and never imports the application
models that happen to use those formats today.
