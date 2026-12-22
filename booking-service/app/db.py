"""Database access for the booking service (PostgreSQL via psycopg 3)."""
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


COLUMNS = "id, passenger_name, origin, destination, travel_date, ticket_code, used, used_at, created_at"


class BookingRepository:
    """Stores bookings in PostgreSQL. Opens one short connection per call."""

    def _connect(self):
        import psycopg
        from psycopg.rows import dict_row

        return psycopg.connect(_conninfo(), row_factory=dict_row)

    def create(self, passenger_name, origin, destination, travel_date, ticket_code) -> dict:
        with self._connect() as conn:
            return conn.execute(
                f"""INSERT INTO bookings (passenger_name, origin, destination, travel_date, ticket_code)
                    VALUES (%s, %s, %s, %s, %s) RETURNING {COLUMNS}""",
                (passenger_name, origin, destination, travel_date, ticket_code),
            ).fetchone()

    def get(self, booking_id: int) -> dict | None:
        with self._connect() as conn:
            return conn.execute(f"SELECT {COLUMNS} FROM bookings WHERE id = %s", (booking_id,)).fetchone()

    def get_by_code(self, ticket_code: str) -> dict | None:
        with self._connect() as conn:
            return conn.execute(
                f"SELECT {COLUMNS} FROM bookings WHERE ticket_code = %s", (ticket_code,)
            ).fetchone()

    def list(self, limit: int = 50) -> list[dict]:
        with self._connect() as conn:
            return conn.execute(
                f"SELECT {COLUMNS} FROM bookings ORDER BY id DESC LIMIT %s", (limit,)
            ).fetchall()


_repo = BookingRepository()


def get_repo() -> BookingRepository:
    return _repo
