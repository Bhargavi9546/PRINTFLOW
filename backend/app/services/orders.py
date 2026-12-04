"""Order management: validated functions for every important change.
Agents and API routes go through these, never raw DB writes."""
import secrets
from datetime import date, datetime, timedelta
from sqlalchemy.orm import Session

from ..models import (
    Order, OrderSpecification, Quotation, QuotationVersion, Payment, OrderStatusHistory,
    AuditLog, AgentEvent, Notification, ConversationMessage, Customer, Business, Product,
    ApprovalRecord, UploadedFile, STATUSES, ACTIVE_PRODUCTION,
)
import logging

log = logging.getLogger("printflow")

# Allowed transitions. Production steps can only move forward through this map.
TRANSITIONS = {
    "New Enquiry": {"Collecting Requirements", "Awaiting Customer Confirmation", "Cancelled"},
    "Collecting Requirements": {"Collecting Requirements", "Awaiting Customer Confirmation", "Cancelled"},
    "Awaiting Quotation": {"Awaiting Customer Confirmation", "Collecting Requirements", "Cancelled"},
    "Awaiting Customer Confirmation": {"Awaiting Owner Approval", "Collecting Requirements",
                                       "Awaiting Customer Confirmation", "Cancelled"},
    "Awaiting Owner Approval": {"Approved for Production", "Design Pending", "Collecting Requirements",
                                "Awaiting Customer Confirmation", "Cancelled"},
    "Design Pending": {"Approved for Production", "Cancelled"},
    "Approved for Production": {"In Production", "Cancelled"},
    "In Production": {"Quality Check"},
    "Quality Check": {"Ready for Collection", "In Production"},
    "Ready for Collection": {"Dispatched", "Completed"},
    "Dispatched": {"Delivered", "Completed"},
    "Delivered": {"Completed"},
    "Completed": set(), "Cancelled": set(),
}
PROGRESS = {"Approved for Production": 10, "Design Pending": 5, "In Production": 40, "Quality Check": 75,
            "Ready for Collection": 90, "Dispatched": 93, "Delivered": 97, "Completed": 100}

CUSTOMER_MESSAGES = {
    "Approved for Production": "Good news! Your order {code} has been approved and is scheduled for production.",
    "Design Pending": "Your order {code} is approved. Our designer is preparing your design.",
    "In Production": "Your order {code} is now being printed.",
    "Quality Check": "Your order {code} is in quality check.",
    "Ready for Collection": "Your order {code} is ready for collection!",
    "Dispatched": "Your order {code} is out for delivery.",
    "Delivered": "Your order {code} has been delivered.",
    "Completed": "Your order {code} is complete. Thank you for choosing us!",
    "Cancelled": "Your order {ref} has been cancelled.",
}


class OrderError(Exception):
    pass


def new_ref(prefix: str) -> str:
    return f"{prefix}-{datetime.now():%y%m}-{secrets.token_hex(3).upper()}"


def order_history_count(db: Session, order: Order) -> list:
    return db.query(OrderStatusHistory.id).filter_by(order_id=order.id).all()


def audit(db: Session, order: Order | None, business_id: int, actor: str, action: str, actor_user_id: int | None = None,
          **detail):
    db.add(AuditLog(business_id=business_id, order_id=order.id if order else None, actor_user_id=actor_user_id,
                    actor=actor, action=action, detail=detail))
    log.info("AUDIT %s | %s | %s | %s", business_id, actor, action, detail)


def agent_event(db: Session, order: Order, run_id: str, agent: str, action: str, **detail):
    db.add(AgentEvent(business_id=order.business_id, order_id=order.id, run_id=run_id,
                      agent=agent, action=action, detail=detail))
    log.info("AGENT %s | %s | %s", agent, order.enquiry_ref, action)


def notify(db: Session, order: Order, audience: str, kind: str, message: str, event_key: str | None = None):
    """In-app notification for an order event (see services/notify.py). Never sends the same event twice."""
    from .notify import notify as _notify
    _notify(db, audience=audience, kind=kind, message=message, business_id=order.business_id, order=order,
            event_key=event_key)


def add_message(db: Session, order: Order, role: str, content: str, source: str):
    db.add(ConversationMessage(business_id=order.business_id, order_id=order.id, conversation_id=order.conversation_id,
                               role=role, content=content, source=source))
    if order.conversation_id:  # keep "My Chats" preview + last activity current
        from ..models import Conversation
        conv = db.get(Conversation, order.conversation_id)
        if conv:
            conv.last_message = content[:200]
            conv.last_activity_at = datetime.now()
            if role == "customer":
                conv.last_customer_message_at = conv.last_activity_at


def set_status(db: Session, order: Order, new: str, actor: str, note: str | None = None, force=False,
               actor_user_id: int | None = None):
    if new not in STATUSES:
        raise OrderError(f"Unknown status '{new}'")
    if not force and new not in TRANSITIONS.get(order.status, set()):
        raise OrderError(f"Cannot move order from '{order.status}' to '{new}'")
    if new == order.status:
        return
    db.add(OrderStatusHistory(business_id=order.business_id, order_id=order.id,
                              from_status=order.status, to_status=new, changed_by=actor, note=note))
    old, order.status = order.status, new
    order.progress = PROGRESS.get(new, order.progress)
    audit(db, order, order.business_id, actor, "status_change", actor_user_id=actor_user_id, frm=old, to=new, note=note)
    if new in CUSTOMER_MESSAGES:
        notify(db, order, "customer", "status",
               CUSTOMER_MESSAGES[new].format(code=order.order_code or order.enquiry_ref, ref=order.enquiry_ref),
               event_key=f"status:{order.id}:{new}:{len(order_history_count(db, order))}")


def create_enquiry(db: Session, business: Business, name: str, contact: str, channel: str = "web_chat") -> Order:
    cust = db.query(Customer).filter_by(business_id=business.id, contact=contact).first()
    if not cust:
        cust = Customer(business_id=business.id, name=name, contact=contact, preferences={})
        db.add(cust); db.flush()
    elif cust.name != name:
        cust.name = name
    order = Order(business_id=business.id, customer_id=cust.id, enquiry_ref=new_ref("ENQ"),
                  customer_token=secrets.token_urlsafe(24), status="New Enquiry", channel=channel)
    order.spec = OrderSpecification(business_id=business.id, data={})  # attached now, so agents can use it at once
    db.add(order); db.flush()
    db.add(OrderStatusHistory(business_id=business.id, order_id=order.id, from_status=None,
                              to_status="New Enquiry", changed_by="Customer"))
    audit(db, order, business.id, "Customer", "enquiry_created", contact_masked=mask(contact), channel=channel)
    return order


def mask(contact: str) -> str:
    if "@" in contact:
        u, d = contact.split("@", 1)
        return u[:2] + "***@" + d
    return "*" * max(len(contact) - 4, 0) + contact[-4:]


def save_quote_version(db: Session, order: Order, quote: dict, spec: dict, reason: str, by: str) -> QuotationVersion:
    q = order.quotation
    if not q:
        q = Quotation(business_id=order.business_id, order_id=order.id, current_version=0, status="Draft")
        db.add(q); db.flush(); order.quotation = q
    latest = q.versions[-1] if q.versions else None
    if latest and latest.total == quote["total"] and latest.spec_snapshot == spec:
        return latest  # nothing changed, keep the same version
    v = QuotationVersion(business_id=order.business_id, quotation_id=q.id, version=q.current_version + 1,
                         spec_snapshot=spec, line_items=quote["line_items"], breakdown=quote["breakdown"],
                         subtotal=quote["subtotal"], tax_percent=quote["tax_percent"],
                         tax_amount=quote["tax_amount"], total=quote["total"], reason=reason, created_by=by)
    db.add(v)
    q.current_version += 1
    q.status = "Revised" if q.current_version > 1 else "Sent"
    order.total_amount = quote["total"]
    db.flush()
    db.refresh(q)
    audit(db, order, order.business_id, by, "quotation_version", version=v.version, total=v.total, reason=reason)
    return v


def find_duplicate(db: Session, order: Order) -> Order | None:
    spec = order.spec.data
    since = datetime.now() - timedelta(hours=48)
    candidates = (db.query(Order).filter(Order.business_id == order.business_id,
                                         Order.customer_id == order.customer_id, Order.id != order.id,
                                         Order.created_at >= since,
                                         Order.status.notin_(["Cancelled", "Completed", "New Enquiry",
                                                              "Collecting Requirements"])).all())
    for c in candidates:
        cs = c.spec.data if c.spec else {}
        if cs.get("product") == spec.get("product") and cs.get("quantity") == spec.get("quantity"):
            return c
    return None


def customer_confirm(db: Session, order: Order) -> Order:
    if order.status == "Awaiting Owner Approval":
        return order  # idempotent: double clicks do nothing
    if order.status != "Awaiting Customer Confirmation" or not order.quotation:
        raise OrderError("There is no quotation waiting for confirmation")
    dup = find_duplicate(db, order)
    if dup:
        order.duplicate_of = dup.order_code or dup.enquiry_ref
    order.quotation.status = "Confirmed"
    set_status(db, order, "Awaiting Owner Approval", "Customer", "Customer confirmed the quotation")
    payment = order.payment or Payment(business_id=order.business_id, order_id=order.id, status="Pending")
    business = db.get(Business, order.business_id)
    payment.amount = order.total_amount or 0
    payment.advance_amount = round(payment.amount * business.advance_percent / 100, 2)
    db.add(payment)
    cust = order.customer
    prefs = dict(cust.preferences or {})
    s = order.spec.data
    prefs[s.get("product", "general")] = {k: s.get(k) for k in ("size", "paper_gsm", "color", "sides", "finishing") if s.get(k)}
    cust.preferences = prefs
    v = order.quotation.current_version
    notify(db, order, "owner", "approval", f"New order {order.enquiry_ref} ({s.get('product')}) is waiting for your approval",
           event_key=f"await_approval:{order.id}:v{v}")
    notify(db, order, "customer", "confirmation",
           "Thanks! Your quotation is confirmed and sent to the shop owner for final approval.",
           event_key=f"confirmed:{order.id}:v{v}")
    return order


def serialize_order(db: Session, order: Order, full: bool = False, owner_view: bool = False) -> dict:
    spec = order.spec.data if order.spec else {}
    q = order.quotation
    latest = q.versions[-1] if q and q.versions else None
    data = {
        "id": order.id, "enquiry_ref": order.enquiry_ref, "order_code": order.order_code,
        "status": order.status, "progress": order.progress,
        "customer_name": order.customer.name if order.customer else None,
        "product": spec.get("product"), "quantity": spec.get("quantity"),
        "spec": spec, "pending_field": order.pending_field,
        "requested_deadline": iso(order.requested_deadline),
        "estimated_deadline": iso(order.estimated_deadline),
        "approved_deadline": iso(order.approved_deadline),
        "total_amount": order.total_amount, "duplicate_of": order.duplicate_of,
        "fulfilment": order.fulfilment, "priority": order.priority, "channel": order.channel,
        "delivery_address": order.delivery_address, "customer_notes": order.customer_notes,
        "needs_attention": order.needs_attention, "attention_reason": order.attention_reason,
        "created_at": order.created_at.isoformat(), "updated_at": order.updated_at.isoformat(),
        "quotation": None,
    }
    if latest:
        data["quotation"] = {"version": latest.version, "status": q.status, "line_items": latest.line_items,
                             "breakdown": latest.breakdown, "subtotal": latest.subtotal,
                             "tax_percent": latest.tax_percent, "tax_amount": latest.tax_amount,
                             "total": latest.total, "reason": latest.reason,
                             "created_at": latest.created_at.isoformat()}
    if full:
        data["feasibility"] = order.feasibility
        data["owner_note"] = order.owner_note
        data["history"] = [{"from": h.from_status, "to": h.to_status, "by": h.changed_by, "note": h.note,
                            "at": h.created_at.isoformat()}
                           for h in db.query(OrderStatusHistory).filter_by(order_id=order.id).order_by(OrderStatusHistory.id)]
        from .artwork import versions
        data["files"] = versions(db, order)
        data["quotation_versions"] = [
            {"version": v.version, "total": v.total, "reason": v.reason, "by": v.created_by,
             "line_items": v.line_items, "spec": v.spec_snapshot, "at": v.created_at.isoformat()}
            for v in (q.versions if q else [])]
        p = order.payment
        data["payment"] = ({"amount": p.amount, "advance_amount": p.advance_amount, "paid_amount": p.paid_amount,
                            "balance": round(p.amount - p.paid_amount, 2), "status": p.status} if p else None)
    if owner_view:
        data["customer_contact"] = order.customer.contact
        data["customer_email"] = order.customer.email
        data["customer_id"] = order.customer_id
        if full:
            data["approvals"] = [{"decision": a.decision, "by": a.decided_by, "note": a.note,
                                  "deadline": iso(a.approved_deadline), "total": a.quote_total,
                                  "at": a.created_at.isoformat()}
                                 for a in db.query(ApprovalRecord).filter_by(order_id=order.id).order_by(ApprovalRecord.id)]
            data["audit"] = [{"actor": a.actor, "action": a.action, "detail": a.detail, "at": a.created_at.isoformat()}
                             for a in db.query(AuditLog).filter_by(order_id=order.id).order_by(AuditLog.id)]
    return data


def iso(d):
    return d.isoformat() if d else None
