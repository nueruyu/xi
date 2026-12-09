import json
import re
import tomllib

from aiosqlite import Connection
from pydantic import TypeAdapter

from ._columns import column_names

_LEGACY_HTTPS_HOSTS_JSON = TypeAdapter(list[str])
_HOST_LABEL = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?")
_MAX_HOST_LENGTH = 253
_MAX_HOSTS = 64


def _migrated_policy(text: str, hosts: list[str]) -> str:
    if "network" in tomllib.loads(text):
        raise ValueError("The policy already defines a network section.")
    normalized = tuple(dict.fromkeys(host.strip().lower() for host in hosts))
    for host in normalized:
        labels = host.split(".")
        if (
            len(host) > _MAX_HOST_LENGTH
            or len(labels) < 2
            or labels[-1].isdigit()
            or not all(_HOST_LABEL.fullmatch(label) for label in labels)
        ):
            raise ValueError("Enter exact HTTPS hostnames without URLs or wildcards.")
    if len(normalized) > _MAX_HOSTS:
        raise ValueError("At most 64 HTTPS hosts are supported.")

    network = (
        "[network.allowed_https_hosts]\n"
        "inherit = false\n"
        f"add = {json.dumps(normalized)}\n"
    )
    research = (
        f'[web_research]\nmode = "allowlist"\nallowed_hosts = {json.dumps(normalized)}\n'
        if hosts
        else '[web_research]\nmode = "disabled"\n'
    )
    prefix = f"{text}\n" if text else ""
    return f"{prefix}{network}\n{research}"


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
        await connection.execute(
            f"UPDATE {table} SET environment_policy = ? WHERE id = ?",
            (_migrated_policy(row["environment_policy"], hosts), row["id"]),
        )
    if "https_hosts" in columns:
        await connection.execute(f"ALTER TABLE {table} DROP COLUMN https_hosts")
