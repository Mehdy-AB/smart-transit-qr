"""HTTP client used to ask booking-service whether a ticket exists."""
import os

import httpx


class BookingServiceError(Exception):
    """booking-service could not be reached or answered with an error."""


class BookingClient:
    def __init__(self, base_url: str | None = None):
        self.base_url = (base_url or os.getenv("BOOKING_SERVICE_URL", "http://booking-service:8000")).rstrip("/")

    def get_ticket(self, ticket_code: str) -> dict | None:
        """Return the ticket, or None if booking-service says it doesn't exist."""
        try:
            r = httpx.get(f"{self.base_url}/internal/tickets/{ticket_code}", timeout=3.0)
        except httpx.HTTPError as e:
            raise BookingServiceError(str(e)) from e
        if r.status_code == 404:
            return None
        if r.status_code != 200:
            raise BookingServiceError(f"booking-service returned {r.status_code}")
        return r.json()


_client = BookingClient()


def get_booking_client() -> BookingClient:
    return _client
