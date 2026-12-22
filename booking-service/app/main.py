"""Booking service: creates passenger bookings and generates QR tickets."""
import io
import logging
import os
import uuid
from datetime import date, datetime

import qrcode
from fastapi import Depends, FastAPI, HTTPException, Response
from prometheus_client import Counter, make_asgi_app
from pydantic import BaseModel, Field

from .db import BookingRepository, get_repo

APP_VERSION = "1.1"

logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"), format="%(asctime)s %(levelname)s %(name)s %(message)s")
log = logging.getLogger("booking-service")

BOOKINGS_CREATED = Counter("bookings_created_total", "Number of bookings created")

app = FastAPI(title="Booking Service", version=APP_VERSION,
              description="Smart Transit: create bookings and get QR tickets.")
app.mount("/metrics", make_asgi_app())


class BookingIn(BaseModel):
    passenger_name: str = Field(min_length=1, max_length=100)
    origin: str = Field(min_length=1, max_length=100)
    destination: str = Field(min_length=1, max_length=100)
    travel_date: date


class BookingOut(BaseModel):
    id: int
    passenger_name: str
    origin: str
    destination: str
    travel_date: date
    ticket_code: str
    used: bool
    used_at: datetime | None = None
    created_at: datetime | None = None
    qr_url: str | None = None


def _out(row: dict) -> BookingOut:
    return BookingOut(**{**row, "ticket_code": str(row["ticket_code"])}, qr_url=f"/bookings/{row['id']}/qr")


@app.get("/health")
def health():
    return {"status": "ok", "service": "booking-service", "version": APP_VERSION}


@app.post("/bookings", response_model=BookingOut, status_code=201)
def create_booking(body: BookingIn, repo: BookingRepository = Depends(get_repo)):
    if body.origin.strip().lower() == body.destination.strip().lower():
        raise HTTPException(status_code=422, detail="origin and destination must be different")
    code = str(uuid.uuid4())
    row = repo.create(body.passenger_name, body.origin, body.destination, body.travel_date, code)
    BOOKINGS_CREATED.inc()
    log.info("booking created id=%s ticket=%s %s->%s", row["id"], code, body.origin, body.destination)
    return _out(row)


@app.get("/bookings", response_model=list[BookingOut])
def list_bookings(repo: BookingRepository = Depends(get_repo)):
    return [_out(r) for r in repo.list()]


@app.get("/bookings/{booking_id}", response_model=BookingOut)
def get_booking(booking_id: int, repo: BookingRepository = Depends(get_repo)):
    row = repo.get(booking_id)
    if not row:
        raise HTTPException(status_code=404, detail="booking not found")
    return _out(row)


@app.get("/bookings/{booking_id}/qr", responses={200: {"content": {"image/png": {}}}})
def get_qr(booking_id: int, repo: BookingRepository = Depends(get_repo)):
    row = repo.get(booking_id)
    if not row:
        raise HTTPException(status_code=404, detail="booking not found")
    img = qrcode.make(str(row["ticket_code"]))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return Response(content=buf.getvalue(), media_type="image/png")


@app.get("/internal/tickets/{ticket_code}", response_model=BookingOut)
def internal_ticket(ticket_code: str, repo: BookingRepository = Depends(get_repo)):
    """Called by validation-service to check that a ticket exists."""
    try:
        uuid.UUID(ticket_code)
    except ValueError:
        raise HTTPException(status_code=404, detail="ticket not found")
    row = repo.get_by_code(ticket_code)
    if not row:
        raise HTTPException(status_code=404, detail="ticket not found")
    return _out(row)
