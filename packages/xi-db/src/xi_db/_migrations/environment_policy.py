import json
import re
import tomllib

from alembic.operations import Operations
from pydantic import TypeAdapter
from sqlalchemy import Column, Text, column, literal, select, table
from sqlalchemy.engine import Connection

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


def migrate_environment_policies(connection: Connection, ops: Operations) -> None:
    # Update the environment and every independent session snapshot together.
    connection.exec_driver_sql("BEGIN IMMEDIATE")
    try:
        for name in ("environments", "sessions"):
            _migrate_policy_table(connection, ops, name)
    except BaseException:
        connection.rollback()
        raise
    connection.commit()


def _migrate_policy_table(connection: Connection, ops: Operations, name: str) -> None:
    columns = column_names(connection, name)
    if "environment_policy" not in columns:
        ops.add_column(
            name, Column("environment_policy", Text, nullable=False, server_default="")
        )
    if name == "sessions":
        if "session_policy" not in columns:
            ops.add_column(
                name, Column("session_policy", Text, nullable=False, server_default="")
            )
        if "default_https_hosts" not in columns:
            ops.add_column(
                name,
                Column(
                    "default_https_hosts", Text, nullable=False, server_default="[]"
                ),
            )
    if "https_hosts" not in columns and "environment_policy" in columns:
        return
    stores = table(
        name,
        column("id", Text),
        column("environment_policy", Text),
        column("https_hosts", Text),
    )
    # Databases older than the host-list column were offline.
    hosts_column = stores.c.https_hosts if "https_hosts" in columns else literal("[]")
    rows = connection.execute(
        select(stores.c.id, stores.c.environment_policy, hosts_column)
    ).all()
    for id_, policy, encoded_hosts in rows:
        hosts = _LEGACY_HTTPS_HOSTS_JSON.validate_json(encoded_hosts, strict=True)
        connection.execute(
            stores.update()
            .where(stores.c.id == id_)
            .values(environment_policy=_migrated_policy(policy, hosts))
        )
    if "https_hosts" in columns:
        ops.drop_column(name, "https_hosts")
