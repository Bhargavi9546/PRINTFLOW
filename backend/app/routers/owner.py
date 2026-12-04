"""Owner dashboard API. All queries are filtered by the logged-in user's business_id."""
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import (
    User, Business, Order, Customer, Product, PricingRule, InventoryItem, Payment, AgentEvent,
    ApprovalRecord, Notification, ConversationMessage, STATUSES, ACTIVE_PRODUCTION,
)
from ..services.auth import current_user, require_owner, verify_password, create_token, hash_password
from ..services.permissions import require, can, permissions_for, ROLE_LABELS
from ..services import invoices as bill_svc
from ..services.notify import notify as raw_notify, stamp
from ..services import orders as order_svc, inventory as inv_svc, scheduling, pricing
from ..agents.graph import graph_diagram

router = APIRouter(prefix="/api", tags=["Owner"])
PRODUCTION_FLOW = ["Design Pending", "Approved for Production", "In Production", "Quality Check",
                   "Ready for Collection", "Dispatched", "Delivered", "Completed"]


# ------------------------------------------------------------------ auth
class LoginIn(BaseModel):
    username: str
    password: str


@router.post("/auth/login", tags=["Auth"])
def login(body: LoginIn, db: Session = Depends(get_db)):
    u = db.query(User).filter_by(username=body.username.strip()).first()
    if not u or not verify_password(body.password, u.password_hash):
        raise HTTPException(401, "Wrong username or password")
    if not u.active:
        raise HTTPException(403, "This account has been deactivated. Contact the shop owner.")
    b = db.get(Business, u.business_id)
    return {"token": create_token(u), "user": {"name": u.full_name, "role": u.role, "username": u.username,
                                       "role_label": ROLE_LABELS.get(u.role, u.role), "permissions": permissions_for(u.role)},
            "business": {"name": b.name, "slug": b.slug}}


class RegisterIn(BaseModel):
    shop_name: str = Field(min_length=3, max_length=100)
    full_name: str = Field(min_length=2, max_length=100)
    username: str = Field(min_length=3, max_length=40, pattern=r"^[a-zA-Z0-9_.]+$")
    password: str = Field(min_length=8, max_length=100)


@router.post("/auth/register", tags=["Auth"])
def register(body: RegisterIn, db: Session = Depends(get_db)):
    """Self sign-up: creates a new print shop (business) and its owner login.
    The shop starts with the standard product/price template and empty stock, which the owner then edits."""
    import re
    if db.query(User).filter(func.lower(User.username) == body.username.lower()).first():
        raise HTTPException(409, "That username is taken. Please choose another.")
    base = re.sub(r"[^a-z0-9]+", "-", body.shop_name.lower()).strip("-") or "shop"
    slug, n = base, 2
    while db.query(Business).filter_by(slug=slug).first():
        slug, n = f"{base}-{n}", n + 1
    biz = Business(name=body.shop_name.strip(), slug=slug)
    db.add(biz); db.flush()
    from ..seed import PRODUCTS, INVENTORY
    for p in PRODUCTS:
        prod = Product(business_id=biz.id, name=p["name"], slug=p["slug"], keywords=p["keywords"],
                       required_fields=p["required_fields"], options=p["options"], units_per_sheet=p["units_per_sheet"],
                       setup_minutes=p["setup_minutes"], minutes_per_100=p["minutes_per_100"])
        db.add(prod); db.flush()
        for key, label, cat, val in p["rules"]:
            db.add(PricingRule(business_id=biz.id, product_id=prod.id, key=key, label=label, category=cat, value=val))
    for name, mtype, spec, gsm, key, _qty, unit, mn in INVENTORY:
        db.add(InventoryItem(business_id=biz.id, name=name, material_type=mtype, specification=spec, gsm=gsm,
                             match_key=key, quantity=0, unit=unit, min_level=mn))
    u = User(business_id=biz.id, username=body.username, full_name=body.full_name.strip(),
             password_hash=hash_password(body.password), role="owner")
    db.add(u); db.flush()
    order_svc.audit(db, None, biz.id, u.full_name, "business_registered", slug=slug)
    db.commit()
    return {"token": create_token(u), "user": {"name": u.full_name, "role": u.role, "username": u.username,
                                       "role_label": ROLE_LABELS.get(u.role, u.role), "permissions": permissions_for(u.role)},
            "business": {"name": biz.name, "slug": biz.slug}}


@router.get("/auth/me", tags=["Auth"])
def me(user: User = Depends(current_user), db: Session = Depends(get_db)):
    b = db.get(Business, user.business_id)
    return {"user": {"name": user.full_name, "role": user.role, "username": user.username,
                     "role_label": ROLE_LABELS.get(user.role, user.role), "permissions": permissions_for(user.role)},
            "business": {"name": b.name, "slug": b.slug}}


def _order(db: Session, user: User, order_id: int) -> Order:
    o = db.get(Order, order_id)
    if not o or o.business_id != user.business_id:  # business isolation
        raise HTTPException(404, "Order not found")
    return o


def _biz(db: Session, user: User) -> Business:
    return db.get(Business, user.business_id)


# ------------------------------------------------------------------ overview & analytics
def _month_key(d: datetime) -> str:
    return d.strftime("%Y-%m")


@router.get("/owner/overview")
def overview(user: User = Depends(current_user), db: Session = Depends(get_db)):
    bid = user.business_id
    orders = db.query(Order).filter_by(business_id=bid).all()
    c = Counter(o.status for o in orders)
    confirmed = [o for o in orders if o.order_code and o.status != "Cancelled"]
    revenue = round(sum(o.total_amount or 0 for o in confirmed), 2)
    collected = round(db.query(func.coalesce(func.sum(Payment.paid_amount), 0)).filter(Payment.business_id == bid).scalar(), 2)
    # last 6 months activity
    months, d = [], date.today().replace(day=1)
    for _ in range(6):
        months.insert(0, d.strftime("%Y-%m"))
        d = (d - timedelta(days=1)).replace(day=1)
    by_m = {m: {"month": m, "orders": 0, "revenue": 0.0} for m in months}
    for o in orders:
        k = _month_key(o.created_at)
        if k in by_m:
            by_m[k]["orders"] += 1
            if o in confirmed:
                by_m[k]["revenue"] = round(by_m[k]["revenue"] + (o.total_amount or 0), 2)
    events = db.query(AgentEvent).filter_by(business_id=bid).order_by(AgentEvent.id.desc()).limit(12).all()
    return {
        "stats": {
            "total_orders": len(orders),
            "new_enquiries": c["New Enquiry"] + c["Collecting Requirements"],
            "pending_quotations": c["Awaiting Quotation"] + c["Awaiting Customer Confirmation"],
            "pending_approvals": c["Awaiting Owner Approval"],
            "in_production": sum(c[s] for s in ACTIVE_PRODUCTION),
            "completed": c["Completed"], "revenue": revenue, "collected": collected,
        },
        "chart": list(by_m.values()),
        "activity": [_event(e, db) for e in events],
        "low_stock": inv_svc.low_stock_alerts(db, bid),
        "capacity": scheduling.capacity_overview(db, _biz(db, user)),
    }


def _event(e: AgentEvent, db: Session) -> dict:
    o = db.get(Order, e.order_id) if e.order_id else None
    return {"id": e.id, "agent": e.agent, "action": e.action, "detail": e.detail, "run_id": e.run_id,
            "order_ref": (o.order_code or o.enquiry_ref) if o else None, "order_id": e.order_id,
            "at": e.created_at.isoformat()}


@router.get("/owner/analytics")
def analytics(user: User = Depends(require("view_insights")), db: Session = Depends(get_db)):
    bid = user.business_id
    orders = db.query(Order).filter_by(business_id=bid).all()
    confirmed = [o for o in orders if o.order_code and o.status != "Cancelled"]
    products = Counter((o.spec.data or {}).get("product") or "Unspecified" for o in orders)
    rev_by_product = defaultdict(float)
    for o in confirmed:
        rev_by_product[(o.spec.data or {}).get("product")] += o.total_amount or 0
    today = date.today()
    delayed = [o for o in orders if o.status not in ("Completed", "Cancelled", "Dispatched")
               and (o.approved_deadline or o.estimated_deadline) and (o.approved_deadline or o.estimated_deadline) < today]
    at_risk = [o for o in orders if o.requested_deadline and o.estimated_deadline and o.estimated_deadline > o.requested_deadline
               and o.status not in ("Completed", "Cancelled")]
    monthly = defaultdict(lambda: {"orders": 0, "revenue": 0.0})
    for o in orders:
        k = _month_key(o.created_at)
        monthly[k]["orders"] += 1
        if o in confirmed:
            monthly[k]["revenue"] += o.total_amount or 0
    status_counts = Counter(o.status for o in orders)
    return {
        "total_orders": len(orders), "revenue": round(sum(o.total_amount or 0 for o in confirmed), 2),
        "avg_order_value": round(sum(o.total_amount or 0 for o in confirmed) / len(confirmed), 2) if confirmed else 0,
        "pending_orders": sum(1 for o in orders if o.status not in ("Completed", "Cancelled")),
        "delayed_orders": [{"id": o.id, "ref": o.order_code or o.enquiry_ref, "status": o.status,
                            "deadline": order_svc.iso(o.approved_deadline or o.estimated_deadline)} for o in delayed],
        "deadline_risk": [{"id": o.id, "ref": o.order_code or o.enquiry_ref, "requested": order_svc.iso(o.requested_deadline),
                           "estimated": order_svc.iso(o.estimated_deadline)} for o in at_risk],
        "top_products": [{"product": p, "orders": n, "revenue": round(rev_by_product.get(p, 0), 2)} for p, n in products.most_common()],
        "monthly": [{"month": k, "orders": v["orders"], "revenue": round(v["revenue"], 2)} for k, v in sorted(monthly.items())],
        "status_breakdown": [{"status": s, "count": status_counts[s]} for s in STATUSES if status_counts[s]],
    }


# ------------------------------------------------------------------ orders
@router.get("/owner/orders")
def list_orders(search: str = "", status: str = "", user: User = Depends(current_user), db: Session = Depends(get_db)):
    q = db.query(Order).filter_by(business_id=user.business_id)
    if status:
        q = q.filter(Order.status == status)
    rows = [order_svc.serialize_order(db, o, owner_view=True) for o in q.order_by(Order.created_at.desc()).all()]
    if search:
        s = search.lower()
        rows = [r for r in rows if s in " ".join(str(r.get(k) or "") for k in
                ("enquiry_ref", "order_code", "customer_name", "product", "status")).lower()]
    return {"orders": rows, "statuses": STATUSES}


@router.get("/owner/orders/{order_id}")
def order_detail(order_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    o = _order(db, user, order_id)
    data = order_svc.serialize_order(db, o, full=True, owner_view=True)
    data["messages"] = [{"role": m.role, "content": m.content, "source": m.source, "at": m.created_at.isoformat()}
                        for m in db.query(ConversationMessage).filter_by(order_id=o.id).order_by(ConversationMessage.id)]
    data["activity"] = [_event(e, db) for e in db.query(AgentEvent).filter_by(order_id=o.id).order_by(AgentEvent.id)]
    from ..services import tracking
    data["tracking"] = tracking.timeline(db, o)
    data["permissions"] = permissions_for(user.role)
    return data


@router.get("/owner/approvals")
def approvals(user: User = Depends(current_user), db: Session = Depends(get_db)):
    os_ = db.query(Order).filter_by(business_id=user.business_id, status="Awaiting Owner Approval").order_by(Order.created_at).all()
    out = []
    for o in os_:
        d = order_svc.serialize_order(db, o, full=True, owner_view=True)
        # fresh re-check: stock or workload may have changed since the quote
        p = db.query(Product).filter_by(business_id=o.business_id, name=d["product"]).first()
        if p:
            inv = inv_svc.check_availability(db, o.business_id, p, o.spec.data)
            d["live_check"] = {"inventory": inv,
                               "schedule": scheduling.plan(db, _biz(db, user), p, o.spec.data, inv["sufficient"], order_id=o.id)}
        out.append(d)
    return {"orders": out}


class ApproveIn(BaseModel):
    approved_deadline: date | None = None
    note: str | None = Field(default=None, max_length=500)
    acknowledge_shortage: bool = False
    fulfilment: str = Field(default="pickup", pattern="^(pickup|delivery)$")
    urgent: bool = False


@router.post("/owner/orders/{order_id}/approve")
def approve(order_id: int, body: ApproveIn, user: User = Depends(require("approve_orders")), db: Session = Depends(get_db)):
    o = _order(db, user, order_id)
    if o.status != "Awaiting Owner Approval":
        if o.order_code:
            return order_svc.serialize_order(db, o, full=True, owner_view=True)  # idempotent
        raise HTTPException(409, f"Order is '{o.status}', not awaiting approval")
    biz = _biz(db, user)
    p = db.query(Product).filter_by(business_id=biz.id, name=o.spec.data["product"]).one()
    inv = inv_svc.check_availability(db, biz.id, p, o.spec.data)
    if not inv["sufficient"] and not body.acknowledge_shortage:
        raise HTTPException(409, {"message": "Materials are insufficient. Restock first, request changes, or approve "
                                             "while acknowledging the shortage (production starts after restock).",
                                  "shortages": inv["shortages"]})
    sched = scheduling.plan(db, biz, p, o.spec.data, inv["sufficient"], order_id=o.id)
    count = db.query(Order).filter(Order.business_id == biz.id, Order.order_code.isnot(None)).count()
    o.order_code = f"PF-{date.today().year}-{biz.id:02d}{count + 1:04d}"
    while db.query(Order).filter_by(order_code=o.order_code).first():
        count += 1
        o.order_code = f"PF-{date.today().year}-{biz.id:02d}{count + 1:04d}"
    o.estimated_deadline = date.fromisoformat(sched["estimated_completion"])
    o.approved_deadline = body.approved_deadline or o.estimated_deadline
    o.feasibility = {"inventory": inv, "schedule": sched}
    o.owner_note = body.note
    o.fulfilment = body.fulfilment
    o.priority = "urgent" if body.urgent else "normal"
    alerts = []
    if inv["sufficient"]:
        alerts = inv_svc.deduct_stock(db, biz.id, p, o.spec.data)
        o.stock_deducted = True
    scheduling.book(db, biz, o, sched["allocation"])
    o.quotation.status = "Approved"
    o.needs_attention, o.attention_reason = False, None
    next_status = "Design Pending" if o.spec.data.get("design") == "Design Service" else "Approved for Production"
    db.add(ApprovalRecord(business_id=biz.id, order_id=o.id, decision="approved", decided_by=user.full_name,
                          note=body.note, approved_deadline=o.approved_deadline, quote_total=o.total_amount))
    order_svc.set_status(db, o, next_status, user.full_name, body.note or "Approved by owner", actor_user_id=user.id)
    order_svc.notify(db, o, "customer", "approval", f"{biz.name} approved your order. Order ID: {o.order_code}.",
                     event_key=f"approved:{o.id}")
    bill_svc.create_invoice(db, o, user.full_name)
    notify_low_stock(db, biz.id)
    order_svc.notify(db, o, "customer", "deadline",
                     f"Confirmed delivery date for {o.order_code}: {o.approved_deadline.strftime('%d %b %Y')}")
    order_svc.add_message(db, o, "owner", f"Your order is approved! Order ID: {o.order_code}. "
                          f"Expected ready date: {o.approved_deadline.strftime('%d %b %Y')}.", "owner")
    order_svc.agent_event(db, o, "owner", "Order Management Agent",
                          f"Owner approved order; generated order ID {o.order_code} and booked production slots",
                          low_stock_alerts=alerts)
    db.commit()
    return {**order_svc.serialize_order(db, o, full=True, owner_view=True), "low_stock_alerts": alerts}


class NoteIn(BaseModel):
    note: str = Field(min_length=3, max_length=500)


@router.post("/owner/orders/{order_id}/reject")
def reject(order_id: int, body: NoteIn, user: User = Depends(require("approve_orders")), db: Session = Depends(get_db)):
    o = _order(db, user, order_id)
    if o.status != "Awaiting Owner Approval":
        raise HTTPException(409, "Only orders awaiting approval can be rejected")
    db.add(ApprovalRecord(business_id=o.business_id, order_id=o.id, decision="rejected", decided_by=user.full_name, note=body.note))
    order_svc.set_status(db, o, "Cancelled", user.full_name, body.note, actor_user_id=user.id)
    order_svc.add_message(db, o, "owner", f"Sorry, we can't take this order: {body.note}", "owner")
    order_svc.notify(db, o, "customer", "approval", f"Your order {o.enquiry_ref} was not accepted: {body.note}",
                     event_key=f"rejected:{o.id}")
    db.commit()
    return order_svc.serialize_order(db, o, full=True, owner_view=True)


@router.post("/owner/orders/{order_id}/request-changes")
def request_changes(order_id: int, body: NoteIn, user: User = Depends(require("approve_orders")), db: Session = Depends(get_db)):
    o = _order(db, user, order_id)
    if o.status != "Awaiting Owner Approval":
        raise HTTPException(409, "Only orders awaiting approval can be sent back")
    db.add(ApprovalRecord(business_id=o.business_id, order_id=o.id, decision="changes_requested", decided_by=user.full_name, note=body.note))
    order_svc.set_status(db, o, "Collecting Requirements", user.full_name, body.note, actor_user_id=user.id)
    o.quotation.status = "Revised"
    order_svc.add_message(db, o, "owner", f"The shop owner asked for a change: {body.note} "
                          "Please reply here with the updated details.", "owner")
    order_svc.notify(db, o, "customer", "changes", f"The shop requested changes to {o.enquiry_ref}: {body.note}")
    db.commit()
    return order_svc.serialize_order(db, o, full=True, owner_view=True)


class AdjustIn(BaseModel):
    label: str = Field(min_length=3, max_length=120)
    amount: float = Field(ge=-100000, le=100000)
    reason: str = Field(min_length=3, max_length=200)


@router.post("/owner/orders/{order_id}/adjust-quote")
def adjust_quote(order_id: int, body: AdjustIn, user: User = Depends(require("adjust_quotes")), db: Session = Depends(get_db)):
    """Owner override: adds an adjustment line and creates a new quotation version."""
    o = _order(db, user, order_id)
    if o.status not in ("Awaiting Customer Confirmation", "Awaiting Owner Approval") or not o.quotation:
        raise HTTPException(409, "Quotation can only be adjusted before approval")
    biz = _biz(db, user)
    last = o.quotation.versions[-1]
    items = [i for i in last.line_items] + [{"category": "adjustment", "label": body.label, "basis": "owner override",
                                             "amount": round(body.amount, 2)}]
    subtotal = round(sum(i["amount"] for i in items), 2)
    if subtotal <= 0:
        raise HTTPException(400, "Total cannot be zero or negative")
    breakdown = dict(last.breakdown); breakdown["adjustment"] = round(breakdown.get("adjustment", 0) + body.amount, 2)
    tax = round(subtotal * biz.tax_percent / 100, 2)
    quote = {"line_items": items, "breakdown": breakdown, "subtotal": subtotal, "tax_percent": biz.tax_percent,
             "tax_amount": tax, "total": round(subtotal + tax, 2)}
    v = order_svc.save_quote_version(db, o, quote, o.spec.data, f"Owner adjustment: {body.reason}", user.full_name)
    if o.payment:
        o.payment.amount = v.total
        o.payment.advance_amount = round(v.total * biz.advance_percent / 100, 2)
    if o.status == "Awaiting Owner Approval":  # price changed: customer must re-confirm
        order_svc.set_status(db, o, "Awaiting Customer Confirmation", user.full_name, "Quotation revised by owner")
        o.quotation.status = "Revised"
    order_svc.add_message(db, o, "owner", f"The shop updated your quotation to v{v.version}: ₹{v.total:,.2f} "
                          f"({body.reason}). Please review and confirm.", "owner")
    order_svc.notify(db, o, "customer", "quotation", f"Quotation revised to v{v.version}: ₹{v.total:,.2f}")
    db.commit()
    return order_svc.serialize_order(db, o, full=True, owner_view=True)


class StatusIn(BaseModel):
    status: str
    note: str | None = Field(default=None, max_length=300)


@router.post("/owner/orders/{order_id}/status")
def update_status(order_id: int, body: StatusIn, user: User = Depends(require("update_production")), db: Session = Depends(get_db)):
    """Production updates (owner or staff). Approval-type moves are blocked here."""
    o = _order(db, user, order_id)
    if o.status in ("Awaiting Owner Approval",) or body.status in ("Approved for Production",) and o.status != "Design Pending":
        raise HTTPException(403, "Use the approval screen for approval decisions")
    if body.status == "Cancelled" and not can(user, "cancel_orders"):
        raise HTTPException(403, "Your role can't cancel orders")
    if body.status in ("Dispatched", "Delivered") and o.fulfilment != "delivery":
        raise HTTPException(409, "This order is for pickup. Mark it Ready for Collection, then Completed.")
    try:
        order_svc.set_status(db, o, body.status, user.full_name, body.note, actor_user_id=user.id)
    except order_svc.OrderError as e:
        raise HTTPException(409, str(e))
    if body.status == "In Production":
        from ..models import ProductionSlot
        for t in db.query(ProductionSlot).filter_by(order_id=o.id, status="Scheduled").order_by(ProductionSlot.day).limit(1):
            t.status, t.started_at = "In Progress", datetime.now()
    if body.status in ("Completed", "Cancelled", "Dispatched", "Ready for Collection", "Delivered"):
        from ..models import ProductionSlot
        db.query(ProductionSlot).filter(ProductionSlot.order_id == o.id, ProductionSlot.day > date.today()).delete()
    db.commit()
    return order_svc.serialize_order(db, o, full=True, owner_view=True)


@router.get("/owner/production")
def production(user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.query(Order).filter(Order.business_id == user.business_id, Order.status.in_(PRODUCTION_FLOW)).all()
    cols = {s: [] for s in PRODUCTION_FLOW}
    for o in sorted(rows, key=lambda x: x.approved_deadline or date.max):
        cols[o.status].append(order_svc.serialize_order(db, o, owner_view=True))
    return {"columns": [{"status": s, "orders": cols[s]} for s in PRODUCTION_FLOW],
            "next": {k: sorted(v - {"Cancelled"}) for k, v in order_svc.TRANSITIONS.items() if k in PRODUCTION_FLOW},
            "capacity": scheduling.capacity_overview(db, _biz(db, user), days=10)}


# ------------------------------------------------------------------ inventory
class InventoryIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    material_type: str = Field(pattern="^(paper|ink|lamination|finishing)$")
    specification: str = ""
    gsm: int | None = Field(default=None, ge=40, le=600)
    quantity: float = Field(ge=0)
    unit: str = "sheets"
    min_level: float = Field(ge=0, default=0)
    lamination_kind: str | None = None  # matte|gloss
    ink_kind: str | None = None         # color|bw


def _match_key(b: InventoryIn) -> str:
    if b.material_type == "paper":
        if not b.gsm:
            raise HTTPException(400, "Paper needs a GSM value")
        return f"paper:{b.gsm}"
    if b.material_type == "lamination":
        return f"lamination:{b.lamination_kind or 'matte'}"
    if b.material_type == "ink":
        return f"ink:{b.ink_kind or 'color'}"
    return "other:" + b.name.lower().replace(" ", "-")[:40]


def _inv_row(i: InventoryItem) -> dict:
    return {"id": i.id, "name": i.name, "material_type": i.material_type, "specification": i.specification,
            "gsm": i.gsm, "match_key": i.match_key, "quantity": i.quantity, "unit": i.unit,
            "min_level": i.min_level, "status": inv_svc.stock_status(i), "updated_at": i.updated_at.isoformat()}


@router.get("/owner/inventory")
def list_inventory(user: User = Depends(current_user), db: Session = Depends(get_db)):
    items = db.query(InventoryItem).filter_by(business_id=user.business_id).order_by(InventoryItem.material_type, InventoryItem.name).all()
    return {"items": [_inv_row(i) for i in items], "alerts": inv_svc.low_stock_alerts(db, user.business_id)}


@router.post("/owner/inventory")
def add_inventory(body: InventoryIn, user: User = Depends(require("manage_inventory")), db: Session = Depends(get_db)):
    i = InventoryItem(business_id=user.business_id, name=body.name, material_type=body.material_type,
                      specification=body.specification, gsm=body.gsm, match_key=_match_key(body),
                      quantity=body.quantity, unit=body.unit, min_level=body.min_level)
    db.add(i)
    order_svc.audit(db, None, user.business_id, user.full_name, "inventory_added", name=body.name, qty=body.quantity)
    db.commit()
    return _inv_row(i)


class StockIn(BaseModel):
    quantity: float | None = Field(default=None, ge=0)
    add: float | None = None
    min_level: float | None = Field(default=None, ge=0)


@router.patch("/owner/inventory/{item_id}")
def update_stock(item_id: int, body: StockIn, user: User = Depends(require("update_stock")), db: Session = Depends(get_db)):
    i = db.get(InventoryItem, item_id)
    if not i or i.business_id != user.business_id:
        raise HTTPException(404, "Item not found")
    old = i.quantity
    if body.quantity is not None:
        i.quantity = body.quantity
    if body.add is not None:
        i.quantity = max(0, i.quantity + body.add)
    if body.min_level is not None:
        if not can(user, "manage_inventory"):
            raise HTTPException(403, "Your role can't change minimum levels")
        i.min_level = body.min_level
    order_svc.audit(db, None, user.business_id, user.full_name, "stock_updated", actor_user_id=user.id,
                    item=i.name, frm=old, to=i.quantity)
    notify_low_stock(db, user.business_id)
    db.commit()
    return _inv_row(i)


# ------------------------------------------------------------------ pricing
@router.get("/owner/pricing")
def get_pricing(user: User = Depends(current_user), db: Session = Depends(get_db)):
    b = _biz(db, user)
    prods = db.query(Product).filter_by(business_id=b.id).order_by(Product.id).all()
    return {"business": {"tax_percent": b.tax_percent, "daily_capacity_minutes": b.daily_capacity_minutes,
                         "restock_lead_days": b.restock_lead_days, "advance_percent": b.advance_percent},
            "products": [{"id": p.id, "name": p.name, "active": p.active, "options": p.options,
                          "required_fields": p.required_fields, "setup_minutes": p.setup_minutes,
                          "minutes_per_100": p.minutes_per_100, "units_per_sheet": p.units_per_sheet,
                          "rules": [{"id": r.id, "key": r.key, "label": r.label, "category": r.category, "value": r.value}
                                    for r in sorted(p.rules, key=lambda r: r.id)]} for p in prods]}


class RuleUpdate(BaseModel):
    id: int
    value: float = Field(ge=0, le=1_000_000)


class PricingSave(BaseModel):
    rules: list[RuleUpdate] = []
    tax_percent: float | None = Field(default=None, ge=0, le=50)
    daily_capacity_minutes: int | None = Field(default=None, ge=60, le=1440)
    restock_lead_days: int | None = Field(default=None, ge=0, le=30)
    advance_percent: float | None = Field(default=None, ge=0, le=100)


@router.put("/owner/pricing")
def save_pricing(body: PricingSave, user: User = Depends(require("manage_pricing")), db: Session = Depends(get_db)):
    b = _biz(db, user)
    changes = []
    for ru in body.rules:
        r = db.get(PricingRule, ru.id)
        if not r or r.business_id != b.id:
            raise HTTPException(404, f"Rule {ru.id} not found")
        if r.value != ru.value:
            changes.append({"rule": r.label, "from": r.value, "to": ru.value})
            r.value = ru.value
    for f in ("tax_percent", "daily_capacity_minutes", "restock_lead_days", "advance_percent"):
        v = getattr(body, f)
        if v is not None and getattr(b, f) != v:
            changes.append({"setting": f, "from": getattr(b, f), "to": v})
            setattr(b, f, v)
    order_svc.audit(db, None, b.id, user.full_name, "pricing_updated", changes=changes)
    db.commit()
    return {"saved": len(changes), "changes": changes}


class RuleIn(BaseModel):
    key: str = Field(pattern=r"^[a-z0-9_]{3,60}$")
    label: str = Field(min_length=3, max_length=120)
    category: str = Field(pattern="^(printing|material|finishing|design|urgent|discount)$")
    value: float = Field(ge=0)


class ProductIn(BaseModel):
    name: str = Field(min_length=3, max_length=80)
    keywords: list[str] = Field(min_length=1)
    sizes: list[str] = Field(min_length=1)
    gsm_options: list[int] = Field(min_length=1)
    has_sides: bool = True
    has_lamination: bool = False
    has_folding: bool = False
    units_per_sheet: float = Field(gt=0, default=1)
    setup_minutes: int = Field(ge=0, default=30)
    minutes_per_100: float = Field(gt=0, default=8)
    base_charge: float = Field(ge=0)
    print_color_per_unit: float = Field(ge=0)
    paper_price_per_unit: float = Field(ge=0)


@router.post("/owner/pricing/products")
def add_product(body: ProductIn, user: User = Depends(require("manage_pricing")), db: Session = Depends(get_db)):
    slug = body.name.lower().replace(" ", "-")
    if db.query(Product).filter_by(business_id=user.business_id, slug=slug).first():
        raise HTTPException(409, "Product already exists")
    req = ["quantity", "size", "paper_gsm", "color"]
    opts = {"size": body.sizes, "paper_gsm": body.gsm_options, "color": ["Full Colour", "Black & White"],
            "design": ["Customer File", "Design Service"]}
    if body.has_sides:
        req.append("sides"); opts["sides"] = ["Single-sided", "Double-sided"]
    if body.has_lamination:
        req.append("finishing"); opts["finishing"] = ["Matte Lamination", "Glossy Lamination", "None"]
    if body.has_folding:
        req.append("folding"); opts["folding"] = ["Bi-fold", "Tri-fold", "None"]
    req += ["design", "deadline"]
    p = Product(business_id=user.business_id, name=body.name, slug=slug, keywords=[k.lower() for k in body.keywords],
                required_fields=req, options=opts, units_per_sheet=body.units_per_sheet,
                setup_minutes=body.setup_minutes, minutes_per_100=body.minutes_per_100)
    db.add(p); db.flush()
    rules = [("base_charge", "Base printing charge", "printing", body.base_charge),
             ("print_color_per_unit", "Full colour printing (per unit)", "printing", body.print_color_per_unit),
             ("print_bw_per_unit", "Black & white printing (per unit)", "printing", round(body.print_color_per_unit * 0.4, 2)),
             ("design_charge", "Design service", "design", 500),
             ("urgent_percent", "Urgent processing surcharge (%)", "urgent", 25),
             ("urgent_threshold_days", "Urgent if deadline within (days)", "urgent", 2)]
    rules += [(f"paper_{g}", f"{g} GSM paper (per unit)", "material", body.paper_price_per_unit) for g in body.gsm_options]
    if body.has_sides:
        rules.append(("double_sided_per_unit", "Double-sided printing (per unit)", "printing", round(body.print_color_per_unit * 0.5, 2)))
    if body.has_lamination:
        rules += [("lamination_matte_per_unit", "Matte lamination (per unit)", "finishing", 0.5),
                  ("lamination_gloss_per_unit", "Glossy lamination (per unit)", "finishing", 0.5)]
    if body.has_folding:
        rules.append(("folding_per_unit", "Folding (per unit)", "finishing", 1.0))
    for k, l, c, v in rules:
        db.add(PricingRule(business_id=user.business_id, product_id=p.id, key=k, label=l, category=c, value=v))
    order_svc.audit(db, None, user.business_id, user.full_name, "product_added", name=body.name)
    db.commit()
    return {"id": p.id, "name": p.name}


@router.post("/owner/pricing/products/{product_id}/rules")
def add_rule(product_id: int, body: RuleIn, user: User = Depends(require("manage_pricing")), db: Session = Depends(get_db)):
    p = db.get(Product, product_id)
    if not p or p.business_id != user.business_id:
        raise HTTPException(404, "Product not found")
    if any(r.key == body.key for r in p.rules):
        raise HTTPException(409, "A rule with this key already exists")
    r = PricingRule(business_id=user.business_id, product_id=p.id, **body.model_dump())
    db.add(r)
    if body.key.startswith("paper_") and body.key[6:].isdigit():
        g = int(body.key[6:])
        opts = dict(p.options); opts["paper_gsm"] = sorted(set(opts.get("paper_gsm", [])) | {g}); p.options = opts
    order_svc.audit(db, None, user.business_id, user.full_name, "pricing_rule_added", product=p.name, key=body.key)
    db.commit()
    return {"id": r.id}


@router.post("/owner/pricing/preview")
def preview_quote(body: dict, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Try the pricing engine with any spec (used by the Pricing page calculator)."""
    p = db.query(Product).filter_by(business_id=user.business_id, name=body.get("product")).first()
    if not p:
        raise HTTPException(404, "Product not found")
    try:
        return pricing.calculate_quote(db, _biz(db, user), p, body)
    except pricing.PricingError as e:
        raise HTTPException(400, str(e))


# ------------------------------------------------------------------ customers & payments
@router.get("/owner/customers")
def customers(user: User = Depends(require("view_customers")), db: Session = Depends(get_db)):
    out = []
    for c in db.query(Customer).filter_by(business_id=user.business_id).order_by(Customer.name).all():
        os_ = db.query(Order).filter_by(customer_id=c.id).order_by(Order.created_at.desc()).all()
        out.append({"id": c.id, "name": c.name, "contact": c.contact, "preferences": c.preferences,
                    "order_count": len(os_), "total_value": round(sum(o.total_amount or 0 for o in os_ if o.order_code and o.status != "Cancelled"), 2),
                    "last_order": os_[0].created_at.isoformat() if os_ else None,
                    "orders": [{"id": o.id, "ref": o.order_code or o.enquiry_ref, "product": (o.spec.data or {}).get("product"),
                                "quantity": (o.spec.data or {}).get("quantity"), "status": o.status, "total": o.total_amount,
                                "at": o.created_at.isoformat()} for o in os_]})
    return {"customers": out}


@router.get("/owner/payments")
def payments(user: User = Depends(require("view_payments")), db: Session = Depends(get_db)):
    from ..models import Invoice
    rows = []
    for p in db.query(Payment).filter_by(business_id=user.business_id).all():
        o = p.order
        if o.status == "Cancelled" and not p.paid_amount:
            continue
        inv = db.query(Invoice).filter_by(order_id=o.id).first()
        rows.append({"order_id": o.id, "ref": o.order_code or o.enquiry_ref, "customer": o.customer.name,
                     "product": (o.spec.data or {}).get("product"), "order_status": o.status,
                     "invoice": inv.number if inv else None,
                     "amount": p.amount, "advance_amount": p.advance_amount, "paid_amount": p.paid_amount,
                     "balance": round(p.amount - p.paid_amount, 2), "status": p.status})
    rows.sort(key=lambda r: r["balance"], reverse=True)
    return {"payments": rows, "totals": {"billed": round(sum(r["amount"] for r in rows), 2),
                                         "collected": round(sum(r["paid_amount"] for r in rows), 2),
                                         "outstanding": round(sum(r["balance"] for r in rows), 2)}}


class PaymentIn(BaseModel):
    amount: float = Field(gt=0, le=10_000_000)
    kind: str = Field(pattern="^(advance|partial|final|refund)$")
    method: str = Field(pattern="^(Cash|UPI|Bank transfer|Card|Cheque)$")
    reference: str | None = Field(default=None, max_length=80)
    note: str | None = Field(default=None, max_length=300)


@router.post("/owner/orders/{order_id}/payments")
def record_payment(order_id: int, body: PaymentIn, user: User = Depends(require("record_payments")), db: Session = Depends(get_db)):
    """Owner/staff record money they actually received (manual). Nothing is marked paid automatically."""
    o = _order(db, user, order_id)
    if body.kind == "refund" and not can(user, "refund_payments"):
        raise HTTPException(403, "Only the owner can record refunds")
    if not o.order_code and body.kind != "refund":
        raise HTTPException(409, "Payments can be recorded after the order is approved")
    try:
        bill_svc.record_payment(db, o, body.amount, body.kind, body.method, body.reference, body.note, user.full_name)
    except bill_svc.PaymentError as e:
        raise HTTPException(400, str(e))
    db.commit()
    return billing(order_id, user, db)


@router.get("/owner/orders/{order_id}/billing")
def billing(order_id: int, user: User = Depends(require("view_payments")), db: Session = Depends(get_db)):
    from ..models import Invoice
    o = _order(db, user, order_id)
    inv = db.query(Invoice).filter_by(order_id=o.id).first()
    p = o.payment
    return {"invoice": bill_svc.invoice_view(db, inv, o), "payments": bill_svc.history(db, o),
            "summary": {"amount": p.amount, "paid": p.paid_amount, "balance": round(p.amount - p.paid_amount, 2),
                        "advance_due": p.advance_amount, "status": p.status} if p else None}


class InvoiceChargesIn(BaseModel):
    discount: float = Field(default=0, ge=0, le=10_000_000)
    delivery_charge: float = Field(default=0, ge=0, le=100_000)
    notes: str | None = Field(default=None, max_length=300)


@router.put("/owner/orders/{order_id}/invoice")
def edit_invoice(order_id: int, body: InvoiceChargesIn, user: User = Depends(require("edit_invoices")), db: Session = Depends(get_db)):
    from ..models import Invoice
    o = _order(db, user, order_id)
    inv = db.query(Invoice).filter_by(order_id=o.id).first()
    if not inv:
        raise HTTPException(404, "No invoice yet. Invoices are created when the order is approved.")
    try:
        bill_svc.update_charges(db, o, inv, body.discount, body.delivery_charge, body.notes, user.full_name)
    except bill_svc.PaymentError as e:
        raise HTTPException(400, str(e))
    db.commit()
    return billing(order_id, user, db)


@router.get("/owner/orders/{order_id}/invoice.pdf")
def invoice_pdf(order_id: int, user: User = Depends(require("view_payments")), db: Session = Depends(get_db)):
    from fastapi.responses import Response
    from ..models import Invoice
    o = _order(db, user, order_id)
    inv = db.query(Invoice).filter_by(order_id=o.id).first()
    if not inv:
        raise HTTPException(404, "No invoice for this order yet")
    return Response(bill_svc.render_pdf(db, inv, o), media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="{inv.number}.pdf"'})


def notify_low_stock(db: Session, business_id: int):
    for a in inv_svc.low_stock_alerts(db, business_id):
        raw_notify(db, audience="owner", kind="inventory", business_id=business_id,
                   message=f"Low stock: {a['name']} has {a['quantity']:g} {a['unit']} left (minimum {a['min_level']:g}). {a['suggestion']}.",
                   event_key=f"lowstock:{a['id']}:{stamp()}")


# ------------------------------------------------------------------ agent activity & misc
@router.get("/owner/activity")
def activity(order_id: int | None = None, limit: int = 60, user: User = Depends(current_user), db: Session = Depends(get_db)):
    q = db.query(AgentEvent).filter_by(business_id=user.business_id)
    if order_id:
        q = q.filter_by(order_id=order_id)
    return {"events": [_event(e, db) for e in q.order_by(AgentEvent.id.desc()).limit(min(limit, 300))]}


@router.get("/owner/notifications")
def notifications(limit: int = 30, user: User = Depends(current_user), db: Session = Depends(get_db)):
    from ..services.notify import visible, serialize
    check_delays(db, user.business_id)
    db.commit()
    prefs = user.notification_prefs or {}
    ns = [n for n in db.query(Notification).filter_by(business_id=user.business_id, audience="owner")
          .order_by(Notification.id.desc()).limit(300) if visible(prefs, n.kind)][:min(limit, 200)]
    return {"notifications": [serialize(n) for n in ns], "unread": sum(1 for n in ns if not n.read)}


@router.post("/owner/notifications/read")
def mark_read(user: User = Depends(current_user), db: Session = Depends(get_db)):
    db.query(Notification).filter_by(business_id=user.business_id, audience="owner", read=False).update({"read": True})
    db.commit()
    return {"ok": True}


@router.get("/owner/notification-preferences")
def get_prefs(user: User = Depends(current_user)):
    from ..services.notify import KINDS, channel_status
    prefs = user.notification_prefs or {}
    return {"kinds": [{"kind": k, "label": v, "enabled": prefs.get(k, True) is not False} for k, v in KINDS["owner"].items()],
            "channels": channel_status()}


@router.put("/owner/notification-preferences")
def set_prefs(body: dict, user: User = Depends(current_user), db: Session = Depends(get_db)):
    from ..services.notify import KINDS
    user.notification_prefs = {k: bool(v) for k, v in body.items() if k in KINDS["owner"]}
    db.commit()
    return get_prefs(user)


def check_delays(db: Session, business_id: int):
    """Raise one 'delayed' notification per late order per day."""
    today = date.today()
    for o in db.query(Order).filter(Order.business_id == business_id,
                                    Order.status.notin_(["Completed", "Cancelled", "Delivered", "Dispatched"])).all():
        due = o.approved_deadline or (o.estimated_deadline if o.order_code else None)
        if due and due < today:
            raw_notify(db, audience="owner", kind="delay", business_id=business_id, order=o,
                       message=f"{o.order_code} is past its date ({due.strftime('%d %b')}) and is still '{o.status}'.",
                       event_key=f"delay:{o.id}:{today.isoformat()}")


# ------------------------------------------------------------------ public shop profile
class ShopProfileIn(BaseModel):
    name: str = Field(min_length=3, max_length=100)
    description: str | None = Field(default=None, max_length=1000)
    address: str | None = Field(default=None, max_length=250)
    city: str | None = Field(default=None, max_length=80)
    pincode: str | None = Field(default=None, pattern=r"^(\d{6})?$")
    phone: str | None = Field(default=None, max_length=30)
    email: str | None = Field(default=None, max_length=120)
    opening_hours: str | None = Field(default=None, max_length=200)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    logo_url: str | None = Field(default=None, max_length=300, pattern=r"^(https?://.*)?$")
    listed: bool = True


PROFILE_FIELDS = ("name", "description", "address", "city", "pincode", "phone", "email", "opening_hours",
                  "latitude", "longitude", "logo_url", "listed")


@router.get("/owner/shop-profile")
def get_shop_profile(user: User = Depends(current_user), db: Session = Depends(get_db)):
    b = _biz(db, user)
    return {**{f: getattr(b, f) for f in PROFILE_FIELDS}, "slug": b.slug}


@router.put("/owner/shop-profile")
def save_shop_profile(body: ShopProfileIn, user: User = Depends(require("manage_profile")), db: Session = Depends(get_db)):
    """What customers see in the marketplace and what the agent may tell them about the shop."""
    b = _biz(db, user)
    for f in PROFILE_FIELDS:
        v = getattr(body, f)
        setattr(b, f, (v.strip() or None) if isinstance(v, str) else v)
    order_svc.audit(db, None, b.id, user.full_name, "shop_profile_updated")
    db.commit()
    return {**{f: getattr(b, f) for f in PROFILE_FIELDS}, "slug": b.slug}


@router.get("/owner/workflow-graph")
def workflow_graph(user: User = Depends(current_user)):
    return {"mermaid": graph_diagram()}


@router.post("/owner/demo/reset")
def reset_demo(user: User = Depends(require_owner), db: Session = Depends(get_db)):  # owner role only
    if _biz(db, user).slug != "sri-lakshmi-printers":
        raise HTTPException(403, "Demo reset is only available in the demo shop account")
    db.close()
    from ..seed import seed
    seed(reset=True)
    return {"ok": True, "message": "Demo data reset. Please log in again."}
