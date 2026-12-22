"""Booking service tests. The database is replaced by an in-memory fake."""
from datetime import datetime

import pytest
from fastapi.testclient import TestClient

from app.db import get_repo
from app.main import APP_VERSION, app


class FakeRepo:
    def __init__(self):
        self.rows = {}

    def create(self, passenger_name, origin, destination, travel_date, ticket_code):
        row = dict(id=len(self.rows) + 1, passenger_name=passenger_name, origin=origin,
                   destination=destination, travel_date=travel_date, ticket_code=ticket_code,
                   used=False, used_at=None, created_at=datetime.now())
        self.rows[row["id"]] = row
        return row

    def get(self, booking_id):
        return self.rows.get(booking_id)

    def get_by_code(self, code):
        return next((r for r in self.rows.values() if r["ticket_code"] == code), None)

    def list(self, limit=50):
        return list(self.rows.values())[::-1][:limit]


@pytest.fixture
def client():
    repo = FakeRepo()
    app.dependency_overrides[get_repo] = lambda: repo
    yield TestClient(app)
    app.dependency_overrides.clear()


BOOKING = {"passenger_name": "Amina", "origin": "Algiers", "destination": "Boumerdes", "travel_date": "2026-12-30"}


def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


def test_create_booking_returns_unique_ticket(client):
    a = client.post("/bookings", json=BOOKING).json()
    b = client.post("/bookings", json=BOOKING).json()
    assert a["ticket_code"] != b["ticket_code"]
    assert a["used"] is False
    assert a["qr_url"] == f"/bookings/{a['id']}/qr"


def test_same_origin_and_destination_rejected(client):
    r = client.post("/bookings", json={**BOOKING, "destination": "algiers"})
    assert r.status_code == 422


def test_qr_is_png(client):
    booking = client.post("/bookings", json=BOOKING).json()
    r = client.get(f"/bookings/{booking['id']}/qr")
    assert r.status_code == 200
    assert r.headers["content-type"] == "image/png"
    assert r.content[:8] == b"\x89PNG\r\n\x1a\n"


def test_internal_ticket_lookup(client):
    booking = client.post("/bookings", json=BOOKING).json()
    assert client.get(f"/internal/tickets/{booking['ticket_code']}").status_code == 200
    assert client.get("/internal/tickets/not-a-uuid").status_code == 404
    assert client.get("/internal/tickets/00000000-0000-0000-0000-000000000000").status_code == 404


def test_unknown_booking_404(client):
    assert client.get("/bookings/999").status_code == 404
    assert client.get("/bookings/999/qr").status_code == 404

def test_health_reports_version(client):
    r = client.get("/health")
    assert r.json()["version"] == APP_VERSION
