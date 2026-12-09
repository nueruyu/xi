import tomllib

import aiosqlite
from xi_db import initialize_schema


async def test_initialize_schema_migrates_stored_environment_policy() -> None:
    async with aiosqlite.connect(":memory:", isolation_level=None) as connection:
        connection.row_factory = aiosqlite.Row
        await connection.executescript("""
            CREATE TABLE environments (
                id TEXT PRIMARY KEY, name TEXT NOT NULL, image TEXT NOT NULL,
                repositories TEXT NOT NULL, https_hosts TEXT NOT NULL
            );
            INSERT INTO environments VALUES
                ('env', 'Env', 'image', '[]', '["Example.COM","example.com"]'),
                ('offline', 'Offline', 'image', '[]', '[]');
            """)

        await initialize_schema(connection)
        await initialize_schema(connection)

        rows = await connection.execute_fetchall(
            "SELECT id, environment_policy FROM environments ORDER BY id"
        )
        policies = {row["id"]: tomllib.loads(row["environment_policy"]) for row in rows}
        assert policies == {
            "env": {
                "network": {
                    "allowed_https_hosts": {"inherit": False, "add": ["example.com"]}
                },
                "web_research": {"mode": "allowlist", "allowed_hosts": ["example.com"]},
            },
            "offline": {
                "network": {"allowed_https_hosts": {"inherit": False, "add": []}},
                "web_research": {"mode": "disabled"},
            },
        }
