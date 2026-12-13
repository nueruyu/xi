"""Rename push rules without silently expanding legacy session permissions."""

from collections.abc import MutableMapping
from typing import cast

import tomlkit
from alembic import op
from sqlalchemy import Text, column, select, table
from sqlalchemy.engine import Connection

revision = "0012_managed_push_policy"
down_revision = "0011_merge_repository_targets"
branch_labels = None
depends_on = None


def _migrate_policy(value: str) -> str:
    # Work on plain data: dotted TOML keys can be backed by disjoint tables.
    document = tomlkit.parse(value).unwrap()
    repositories = cast(MutableMapping[str, object], document).get("repositories")
    if not isinstance(repositories, MutableMapping):
        return value
    changed = False
    for repository in cast(MutableMapping[str, object], repositories).values():
        if not isinstance(repository, MutableMapping):
            continue
        push = cast(MutableMapping[str, object], repository).get("push")
        if not isinstance(push, MutableMapping):
            continue
        rules = cast(MutableMapping[str, object], push)
        for old, new in (("session_branch", "managed"), ("other_branches", "other")):
            if old not in rules:
                continue
            decision = rules.pop(old)
            if old == "session_branch" and decision == "allow":
                decision = "ask"
            rules.setdefault(new, decision)
            changed = True
    if not changed:
        return value
    migrated = tomlkit.document()
    for key, item in document.items():
        migrated[key] = item
    return migrated.as_string()


def _migrate_column(connection: Connection, name: str, policy: str) -> None:
    stores = table(name, column("id", Text), column(policy, Text))
    field = stores.c[policy]
    for identifier, value in connection.execute(select(stores.c.id, field)).all():
        migrated = _migrate_policy(value)
        if migrated != value:
            connection.execute(
                stores.update()
                .where(stores.c.id == identifier)
                .values({policy: migrated})
            )


def upgrade() -> None:
    connection = op.get_bind()
    _migrate_column(connection, "environments", "environment_policy")
    _migrate_column(connection, "sessions", "environment_policy")
    _migrate_column(connection, "sessions", "session_policy")


def downgrade() -> None:
    raise NotImplementedError("Managed push permissions are forward-only.")
