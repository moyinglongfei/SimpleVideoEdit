from ..connection import read_connection, write_connection
from ..models import utc_timestamp


def read_credential(provider: str) -> bytes | None:
    with read_connection() as connection:
        row = connection.execute(
            "SELECT cookie_ciphertext FROM download_credentials WHERE provider = ?", (provider,),
        ).fetchone()
    return row["cookie_ciphertext"] if row else None


def credential_updated_at(provider: str) -> str | None:
    with read_connection() as connection:
        row = connection.execute(
            "SELECT updated_at FROM download_credentials WHERE provider = ?", (provider,),
        ).fetchone()
    return row["updated_at"] if row else None


def save_credential(provider: str, ciphertext: bytes) -> None:
    now = utc_timestamp()
    with write_connection("youtube") as connection:
        connection.execute(
            """
            INSERT INTO download_credentials (provider, cookie_ciphertext, created_at, updated_at)
            VALUES (?, ?, ?, ?)
            ON CONFLICT (provider) DO UPDATE SET
                cookie_ciphertext = excluded.cookie_ciphertext,
                updated_at = excluded.updated_at
            """,
            (provider, ciphertext, now, now),
        )


def delete_credential(provider: str) -> None:
    with write_connection("youtube") as connection:
        connection.execute("DELETE FROM download_credentials WHERE provider = ?", (provider,))
