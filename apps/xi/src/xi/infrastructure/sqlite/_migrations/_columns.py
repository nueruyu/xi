from aiosqlite import Connection


async def column_names(connection: Connection, table: str) -> set[str]:
    rows = await connection.execute_fetchall(f"PRAGMA table_info({table})")
    return {row["name"] for row in rows}
