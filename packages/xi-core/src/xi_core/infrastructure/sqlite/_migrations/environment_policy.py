from aiosqlite import Connection
from pydantic import TypeAdapter

from ....domain.environment_policy import (
    WebResearchPolicy,
    append_explicit_https_hosts,
)
from ._columns import column_names

_LEGACY_HTTPS_HOSTS_JSON = TypeAdapter(list[str])


async def migrate_environment_policies(connection: Connection) -> None:
    # Update the environment and every independent session snapshot together.
    await connection.execute("BEGIN IMMEDIATE")
    try:
        for table in ("environments", "sessions"):
            await _migrate_policy_table(connection, table)
    except BaseException:
        await connection.rollback()
        raise
    await connection.commit()


async def _migrate_policy_table(connection: Connection, table: str) -> None:
    columns = await column_names(connection, table)
    if "environment_policy" not in columns:
        await connection.execute(
            f"ALTER TABLE {table} ADD COLUMN environment_policy TEXT NOT NULL DEFAULT ''"
        )
    if table == "sessions":
        if "session_policy" not in columns:
            await connection.execute(
                "ALTER TABLE sessions ADD COLUMN session_policy TEXT NOT NULL DEFAULT ''"
            )
        if "default_https_hosts" not in columns:
            await connection.execute(
                "ALTER TABLE sessions ADD COLUMN default_https_hosts TEXT NOT NULL DEFAULT '[]'"
            )
    if "https_hosts" not in columns and "environment_policy" in columns:
        return
    # Databases older than the host-list column were offline.
    host_column = "https_hosts" if "https_hosts" in columns else "'[]'"
    rows = await connection.execute_fetchall(
        f"SELECT id, environment_policy, {host_column} AS hosts FROM {table}"
    )
    for row in rows:
        hosts = _LEGACY_HTTPS_HOSTS_JSON.validate_json(row["hosts"], strict=True)
        policy = append_explicit_https_hosts(row["environment_policy"], hosts)
        research = WebResearchPolicy.parse(
            {"mode": "allowlist", "allowed_hosts": hosts}
            if hosts
            else {"mode": "disabled"}
        )
        await connection.execute(
            f"UPDATE {table} SET environment_policy = ? WHERE id = ?",
            (policy + "\n" + research.to_toml(), row["id"]),
        )
    if "https_hosts" in columns:
        await connection.execute(f"ALTER TABLE {table} DROP COLUMN https_hosts")
