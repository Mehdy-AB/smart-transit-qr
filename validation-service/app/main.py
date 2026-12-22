"""Validation service: checks QR ticket codes and makes sure each ticket is used only once."""
import logging
import os
from datetime import datetime

from fastapi import Depends, FastAPI, HTTPException
from prometheus_client import Counter, make_asgi_app
from pydantic import BaseModel, Field

from .booking_client import BookingClient, BookingServiceError, get_booking_client
from .db import ValidationRepository, get_repo

APP_VERSION = "1.0"

logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"), format="%(asctime)s %(levelname)s %(name)s %(message)s")
log = logging.getLogger("validation-service")

VALIDATIONS = Counter("ticket_validations_total", "Ticket validation attempts", ["result"])

app = FastAPI(title="Validation Service", version=APP_VERSION,
              description="Smart Transit: validate QR tickets (each ticket can be used once).")
app.mount("/metrics", make_asgi_app())


class ValidateIn(BaseModel):
    ticket_code: str = Field(min_length=1, max_length=64, description="Content of the QR code")


class ValidateOut(BaseModel):
    ticket_code: str
    result: str  # ACCEPTED | REJECTED
    message: str
    passenger_name: str | None = None
    origin: str | None = None
    destination: str | None = None


class ValidationRecord(BaseModel):
    id: int
    ticket_code: str
    result: str
    validated_at: datetime


@app.get("/health")
def health():
    return {"status": "ok", "service": "validation-service", "version": APP_VERSION}


@app.post("/validate", response_model=ValidateOut)
def validate(
    body: ValidateIn,
    repo: ValidationRepository = Depends(get_repo),
    booking: BookingClient = Depends(get_booking_client),
):
    code = body.ticket_code.strip()

    # 1. Ask booking-service whether the ticket exists (service-to-service call)
    try:
        ticket = booking.get_ticket(code)
    except BookingServiceError as e:
        log.error("booking-service unavailable: %s", e)
        raise HTTPException(status_code=503, detail="booking-service unavailable")

    if ticket is None:
        repo.record(code, "INVALID")
        VALIDATIONS.labels(result="INVALID").inc()
        log.warning("validation ticket=%s result=INVALID (unknown ticket)", code)
        raise HTTPException(status_code=404, detail="ticket not found")

    # 2. Atomically mark it as used; a second scan is rejected
    result = repo.use_ticket(code)
    VALIDATIONS.labels(result=result).inc()
    log.info("validation ticket=%s result=%s", code, result)

    message = "Ticket valid, have a good trip" if result == "ACCEPTED" else "Ticket already used"
    return ValidateOut(
        ticket_code=code, result=result, message=message,
        passenger_name=ticket.get("passenger_name"), origin=ticket.get("origin"),
        destination=ticket.get("destination"),
    )


@app.get("/validations", response_model=list[ValidationRecord])
def validations(repo: ValidationRepository = Depends(get_repo)):
    return [ValidationRecord(**{**r, "ticket_code": str(r["ticket_code"])}) for r in repo.history()]
