# booking_service.py
# Business rules shared by the website and the agent.
# The agent calls these with the logged-in user's email only.
import json
import uuid
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

from boto3.dynamodb.conditions import Key

from db import bookings, publish
from utils.data import transport_data

AUDIT = Path("processed/agent_audit.jsonl")
TICKETS = Path("processed/support_tickets.jsonl")
CANCELLABLE = {"PENDING_PAYMENT", "CONFIRMED"}


def _now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _write(path, record):
    path.parent.mkdir(exist_ok=True)
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False, default=str) + "\n")


def audit(user_email, action, details):
    _write(AUDIT, {"at": _now(), "user": user_email, "action": action, "details": details})


def search(source, destination, mode="bus"):
    items = [
        t for t in transport_data.get(mode.lower(), [])
        if t["source"].lower() == source.lower()
        and t["destination"].lower() == destination.lower()
        and t.get("price")
    ]
    return sorted(items, key=lambda t: t["price"])[:10]


def find_option(source, destination, mode, operator, fare_class):
    for t in transport_data.get(mode.lower(), []):
        if (t["source"].lower() == source.lower()
                and t["destination"].lower() == destination.lower()
                and t["operator"] == operator
                and (t.get("fare_class") or "") == (fare_class or "")):
            return t
    return None


def list_bookings(user_email):
    items = bookings.query(KeyConditionExpression=Key("email").eq(user_email))["Items"]
    return sorted(items, key=lambda b: b.get("created_at", ""), reverse=True)


def create_booking(user_email, option, travel_date, idem_key):
    # Same request twice returns the first booking instead of creating a duplicate.
    existing = next((b for b in list_bookings(user_email) if b.get("idem_key") == idem_key), None)
    if existing:
        return existing

    booking_id = str(uuid.uuid4())[:8]
    item = {
        "email": user_email,
        "booking_id": booking_id,
        "status": "PENDING_PAYMENT",
        "idem_key": idem_key,
        "type": option["mode"],
        "source": option["source"],
        "destination": option["destination"],
        "date": travel_date,
        "details": option["details"] + " | DEMO BOOKING, no real ticket",
        "price": Decimal(str(option["price"])),
        "price_source": option["price_source"],
        "created_at": _now(),
    }
    bookings.put_item(Item=item, ConditionExpression="attribute_not_exists(booking_id)")
    audit(user_email, "create_booking", {"booking_id": booking_id, "price": option["price"]})
    return item


def cancel_booking(user_email, booking_id):
    item = bookings.get_item(Key={"email": user_email, "booking_id": booking_id}).get("Item")
    if not item:
        return {"ok": False, "message": "No booking with that ID is on your account."}
    if item["status"] not in CANCELLABLE:
        return {"ok": False, "message": f"This booking is {item['status']} and can't be cancelled."}

    bookings.update_item(
        Key={"email": user_email, "booking_id": booking_id},
        UpdateExpression="SET #s = :c",
        ConditionExpression="#s IN (:p, :k)",
        ExpressionAttributeNames={"#s": "status"},
        ExpressionAttributeValues={":c": "CANCELLED", ":p": "PENDING_PAYMENT", ":k": "CONFIRMED"},
    )
    publish("TravelGo Cancellation", f"Booking {booking_id} cancelled.")
    audit(user_email, "cancel_booking", {"booking_id": booking_id})
    return {"ok": True, "message": "Booking cancelled. Refund terms are not handled in this demo; "
                                   "open a support ticket if you need a refund review."}


def open_ticket(user_email, issue, booking_id=None):
    ticket_id = "T-" + str(uuid.uuid4())[:6].upper()
    _write(TICKETS, {"ticket": ticket_id, "at": _now(), "user": user_email,
                     "booking_id": booking_id, "issue": issue, "status": "OPEN"})
    audit(user_email, "open_ticket", {"ticket": ticket_id})
    return ticket_id