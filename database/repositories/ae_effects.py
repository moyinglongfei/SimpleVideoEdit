from ..connection import read_connection, write_connection
from ..models import utc_timestamp


def replace_effects(ae_version: str, effects: list[dict]) -> str:
    now = utc_timestamp()
    with write_connection("effects:ae") as connection:
        connection.execute("DELETE FROM ae_effect")
        connection.executemany("""
            INSERT INTO ae_effect (match_name, display_name, category, effect_version, ae_version, synced_at)
            VALUES (:match_name, :display_name, :category, :effect_version, :ae_version, :synced_at)
        """, ({**effect, "ae_version": ae_version, "synced_at": now} for effect in effects))
    return now


def list_effects(query: str | None = None) -> list[dict]:
    with read_connection() as connection:
        return [dict(row) for row in connection.execute("""
            SELECT * FROM ae_effect WHERE ? IS NULL OR instr(lower(match_name), lower(?))
                OR instr(lower(display_name), lower(?)) OR instr(lower(category), lower(?))
            ORDER BY category, display_name, match_name
        """, (query, query, query, query))]
