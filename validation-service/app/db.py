"""Database access for the validation service (PostgreSQL via psycopg 3)."""
import os


def _conninfo() -> str:
    return (
        f"host={os.getenv('DB_HOST', 'localhost')} "
        f"port={os.getenv('DB_PORT', '5432')} "
        f"dbname={os.getenv('DB_NAME', 'transit')} "
        f"user={os.getenv('DB_USER', 'transit')} "
        f"password={os.getenv('DB_PASSWORD', '')} "
        "connect_timeout=5"
    )


class ValidationRepository:
    def _connect(self):
        import psycopg
        from psycopg.rows import dict_row

        return psycopg.connect(_conninfo(), row_factory=dict_row)

    def use_ticket(self, ticket_code: str, result_if_used: str = "REJECTED") -> str:
        """Atomically mark the ticket as used and record the attempt.

        The UPDATE only matches a ticket that is still unused, so if two scans
        arrive at the same time, only one of them can succeed.
        Returns "ACCEPTED" or "REJECTED".
        """
        with self._connect() as conn:  # one transaction
            row = conn.execute(
                """UPDATE bookings SET used = TRUE, used_at = now()
                   WHERE ticket_code = %s AND used = FALSE RETURNING id""",
                (ticket_code,),
            ).fetchone()
            result = "ACCEPTED" if row else result_if_used
            conn.execute(
                "INSERT INTO validations (ticket_code, result) VALUES (%s, %s)", (ticket_code, result)
            )
            return result

    def record(self, ticket_code: str, result: str) -> None:
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO validations (ticket_code, result) VALUES (%s, %s)", (ticket_code, result)
            )

    def history(self, limit: int = 50) -> list[dict]:
        with self._connect() as conn:
            return conn.execute(
                "SELECT id, ticket_code, result, validated_at FROM validations ORDER BY id DESC LIMIT %s",
                (limit,),
            ).fetchall()


_repo = ValidationRepository()


def get_repo() -> ValidationRepository:
    return _repo
