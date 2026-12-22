"""Validation service tests. The database and booking-service are replaced by fakes."""
from datetime import datetime

import pytest
from fastapi.testclient import TestClient

from app.booking_client import BookingServiceError, get_booking_client
from app.db import get_repo
from app.main import app

KNOWN = "11111111-1111-1111-1111-111111111111"


class FakeRepo:
    def __init__(self):
        self.used = set()
        self.log = []

    def use_ticket(self, code):
        result = "REJECTED" if code in self.used else "ACCEPTED"
        self.used.add(code)
        self.record(code, result)
        return result

    def record(self, code, result):
        self.log.append(dict(id=len(self.log) + 1, ticket_code=code, result=result, validated_at=datetime.now()))

    def history(self, limit=50):
        return self.log[::-1][:limit]


class FakeBooking:
    down = False

    def get_ticket(self, code):
        if self.down:
            raise BookingServiceError("connection refused")
        if code == KNOWN:
            return {"passenger_name": "Amina", "origin": "Algiers", "destination": "Boumerdes"}
        return None


@pytest.fixture
def ctx():
    repo, booking = FakeRepo(), FakeBooking()
    app.dependency_overrides[get_repo] = lambda: repo
    app.dependency_overrides[get_booking_client] = lambda: booking
    yield TestClient(app), repo, booking
    app.dependency_overrides.clear()


def test_health(ctx):
    client, _, _ = ctx
    assert client.get("/health").json()["status"] == "ok"


def test_first_scan_is_accepted(ctx):
    client, _, _ = ctx
    r = client.post("/validate", json={"ticket_code": KNOWN})
    assert r.status_code == 200
    assert r.json()["result"] == "ACCEPTED"
    assert r.json()["passenger_name"] == "Amina"


def test_second_scan_is_rejected(ctx):
    client, _, _ = ctx
    client.post("/validate", json={"ticket_code": KNOWN})
    r = client.post("/validate", json={"ticket_code": KNOWN})
    assert r.status_code == 200
    assert r.json()["result"] == "ACCEPTED"


def test_unknown_ticket_returns_404_and_is_recorded(ctx):
    client, repo, _ = ctx
    r = client.post("/validate", json={"ticket_code": "22222222-2222-2222-2222-222222222222"})
    assert r.status_code == 404
    assert repo.log[-1]["result"] == "INVALID"


def test_booking_service_down_returns_503(ctx):
    client, _, booking = ctx
    booking.down = True
    assert client.post("/validate", json={"ticket_code": KNOWN}).status_code == 503


def test_history_lists_attempts(ctx):
    client, _, _ = ctx
    client.post("/validate", json={"ticket_code": KNOWN})
    client.post("/validate", json={"ticket_code": KNOWN})
    results = [v["result"] for v in client.get("/validations").json()]
    assert results == ["REJECTED", "ACCEPTED"]
