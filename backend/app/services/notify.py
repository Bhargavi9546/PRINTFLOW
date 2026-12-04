"""Notifications.
- In-app is the only channel that is implemented and enabled.
- Email / WhatsApp are declared so a provider can be plugged in later; they report `configured: False`
  and are never used or claimed to work until implemented.
- `event_key` makes every business event notify at most once (e.g. "approved:42")."""
import logging
from datetime import datetime

log = logging.getLogger("printflow")

KINDS = {
    "customer": {
        "status": "Order progress (production, ready, dispatched, delivered)",
        "missing_info": "Missing information requests",
        "quotation": "Quotations",
        "approval": "Shop approval or rejection",
        "payment": "Invoices and payments",
        "artwork": "Artwork checks and reviews",
        "changes": "Change requests from the shop",
        "deadline": "Confirmed dates",
        "confirmation": "Order confirmations",
    },
    "owner": {
        "enquiry": "New customer enquiries",
        "approval": "Orders awaiting approval",
        "file": "Customer artwork uploads",
        "payment": "Payment updates",
        "delay": "Delayed orders",
        "inventory": "Low inventory",
        "attention": "Orders needing manual help",
    },
}


class Channel:
    name = "base"
    configured = False

    def send(self, recipient: dict, message: str) -> None:
        raise NotImplementedError


class EmailChannel(Channel):
    name = "email"  # plug in SMTP / a provider here; until then it is not configured


class WhatsAppChannel(Channel):
    name = "whatsapp"  # plug in WhatsApp Cloud API here; until then it is not configured


EXTERNAL_CHANNELS = [EmailChannel(), WhatsAppChannel()]


def channel_status() -> list[dict]:
    return [{"name": "in_app", "configured": True}] + [{"name": c.name, "configured": c.configured} for c in EXTERNAL_CHANNELS]


def notify(db, *, audience: str, kind: str, message: str, business_id: int, order=None,
           account_id: int | None = None, event_key: str | None = None) -> bool:
    from ..models import Notification, Customer
    if order is not None and account_id is None and audience == "customer":
        cust = db.get(Customer, order.customer_id)
        account_id = cust.account_id if cust else None
    q = db.query(Notification).filter_by(audience=audience, business_id=business_id)
    if event_key:
        if q.filter_by(event_key=event_key).first():
            return False  # this event was already announced
    elif order is not None:
        last = q.filter_by(order_id=order.id).order_by(Notification.id.desc()).first()
        if last and last.message == message:
            return False
    db.add(Notification(business_id=business_id, order_id=order.id if order is not None else None,
                        account_id=account_id, audience=audience, kind=kind, message=message, event_key=event_key))
    for ch in EXTERNAL_CHANNELS:  # future: deliver to enabled + configured channels
        if ch.configured:
            try:
                ch.send({"audience": audience, "business_id": business_id, "account_id": account_id}, message)
            except Exception as e:
                log.warning("Notification channel %s failed: %s", ch.name, e)
    return True


def visible(prefs: dict | None, kind: str) -> bool:
    return (prefs or {}).get(kind, True) is not False


def serialize(n) -> dict:
    return {"id": n.id, "kind": n.kind, "message": n.message, "read": n.read, "order_id": n.order_id,
            "at": n.created_at.isoformat()}


def stamp() -> str:
    return datetime.now().strftime("%Y-%m-%d")
