"""Owner-side operations: employees, machines, production calendar/tasks, suppliers & purchases,
artwork review, shop gallery, attention flags. All queries are scoped to the user's own shop."""
import re
import uuid
from datetime import date, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from ..config import settings
from ..database import get_db
from ..models import (
    User, Business, Order, Machine, ProductionSlot, Supplier, PurchaseOrder, PurchaseItem, InventoryItem,
    UploadedFile, ShopImage, AuditLog, ACTIVE_PRODUCTION,
)
from ..services.auth import current_user, hash_password
from ..services.permissions import require, can, ROLE_LABELS, permissions_for
from ..services import orders as order_svc, scheduling, artwork as art_svc
from ..services.notify import notify as raw_notify, stamp

router = APIRouter(prefix="/api/owner", tags=["Operations"])


def _order(db, user, order_id) -> Order:
    o = db.get(Order, order_id)
    if not o or o.business_id != user.business_id:
        raise HTTPException(404, "Order not found")
    return o


def _biz(db, user) -> Business:
    return db.get(Business, user.business_id)


# ================================================================ employees
class EmployeeIn(BaseModel):
    username: str = Field(min_length=3, max_length=40, pattern=r"^[a-zA-Z0-9_.]+$")
    full_name: str = Field(min_length=2, max_length=100)
    password: str = Field(min_length=8, max_length=100)
    role: str = Field(pattern="^(manager|order_staff|production)$")  # owners can't be created here
    email: str | None = Field(default=None, max_length=160)


class EmployeeUpdate(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=100)
    role: str | None = Field(default=None, pattern="^(manager|order_staff|production)$")
    active: bool | None = None
    password: str | None = Field(default=None, min_length=8, max_length=100)


def _emp(u: User) -> dict:
    return {"id": u.id, "username": u.username, "full_name": u.full_name, "role": u.role,
            "role_label": ROLE_LABELS.get(u.role, u.role), "active": u.active, "email": u.email,
            "permissions": permissions_for(u.role)}


@router.get("/employees")
def employees(user: User = Depends(require("manage_employees")), db: Session = Depends(get_db)):
    us = db.query(User).filter_by(business_id=user.business_id).order_by(User.id).all()
    return {"employees": [_emp(u) for u in us], "roles": [{"role": r, "label": l, "permissions": permissions_for(r)}
                                                         for r, l in ROLE_LABELS.items()]}


@router.post("/employees")
def add_employee(body: EmployeeIn, user: User = Depends(require("manage_employees")), db: Session = Depends(get_db)):
    if db.query(User).filter(func.lower(User.username) == body.username.lower()).first():
        raise HTTPException(409, "That username is taken")
    u = User(business_id=user.business_id, username=body.username, full_name=body.full_name.strip(), role=body.role,
             email=body.email, password_hash=hash_password(body.password), active=True)
    db.add(u); db.flush()
    order_svc.audit(db, None, user.business_id, user.full_name, "employee_added", actor_user_id=user.id,
                    username=u.username, role=u.role)
    db.commit()
    return _emp(u)


@router.patch("/employees/{emp_id}")
def update_employee(emp_id: int, body: EmployeeUpdate, user: User = Depends(require("manage_employees")),
                    db: Session = Depends(get_db)):
    u = db.get(User, emp_id)
    if not u or u.business_id != user.business_id:
        raise HTTPException(404, "Employee not found")
    if u.id == user.id and (body.role is not None or body.active is False):
        raise HTTPException(400, "You can't change your own role or deactivate yourself")
    if u.role == "owner" and (body.role or body.active is False):
        raise HTTPException(400, "The owner account can't be demoted or deactivated here")
    changes = {}
    for f in ("full_name", "role", "active"):
        v = getattr(body, f)
        if v is not None and getattr(u, f) != v:
            changes[f] = [getattr(u, f), v]
            setattr(u, f, v)
    if body.password:
        u.password_hash = hash_password(body.password)
        changes["password"] = "reset"
    order_svc.audit(db, None, user.business_id, user.full_name, "employee_updated", actor_user_id=user.id,
                    username=u.username, changes=changes)
    db.commit()
    return _emp(u)


@router.get("/activity-log")
def activity_log(employee_id: int | None = None, limit: int = 100, user: User = Depends(require("manage_employees")),
                 db: Session = Depends(get_db)):
    q = db.query(AuditLog).filter_by(business_id=user.business_id)
    if employee_id:
        q = q.filter_by(actor_user_id=employee_id)
    rows = q.order_by(AuditLog.id.desc()).limit(min(limit, 500)).all()
    refs = {o.id: (o.order_code or o.enquiry_ref) for o in db.query(Order).filter(Order.id.in_({r.order_id for r in rows if r.order_id}))}
    return {"entries": [{"id": r.id, "actor": r.actor, "actor_user_id": r.actor_user_id, "action": r.action,
                         "order": refs.get(r.order_id), "detail": r.detail, "at": r.created_at.isoformat()} for r in rows]}


# ================================================================ machines
class MachineIn(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    kind: str = Field(pattern="^(Printer|Finishing|Cutting|Other)$")
    daily_minutes: int = Field(ge=30, le=1440)
    active: bool = True


def _mach(m):
    return {"id": m.id, "name": m.name, "kind": m.kind, "daily_minutes": m.daily_minutes, "active": m.active}


@router.get("/machines")
def machines(user: User = Depends(require("view_orders")), db: Session = Depends(get_db)):
    cap, src = scheduling.daily_capacity(db, _biz(db, user))
    return {"machines": [_mach(m) for m in db.query(Machine).filter_by(business_id=user.business_id).order_by(Machine.id)],
            "capacity": cap, "capacity_source": src}


@router.post("/machines")
def add_machine(body: MachineIn, user: User = Depends(require("manage_machines")), db: Session = Depends(get_db)):
    m = Machine(business_id=user.business_id, **body.model_dump())
    db.add(m)
    order_svc.audit(db, None, user.business_id, user.full_name, "machine_added", actor_user_id=user.id, name=m.name)
    db.commit()
    return _mach(m)


@router.put("/machines/{mid}")
def edit_machine(mid: int, body: MachineIn, user: User = Depends(require("manage_machines")), db: Session = Depends(get_db)):
    m = db.get(Machine, mid)
    if not m or m.business_id != user.business_id:
        raise HTTPException(404, "Machine not found")
    for k, v in body.model_dump().items():
        setattr(m, k, v)
    db.commit()
    return _mach(m)


# ================================================================ production calendar & tasks
def _task(t: ProductionSlot, o: Order, users: dict, machs: dict) -> dict:
    due = o.approved_deadline or o.estimated_deadline
    return {"id": t.id, "day": t.day.isoformat(), "minutes": t.minutes, "stage": t.stage, "status": t.status,
            "order_id": o.id, "order": o.order_code, "order_status": o.status, "priority": o.priority,
            "product": (o.spec.data or {}).get("product"), "quantity": (o.spec.data or {}).get("quantity"),
            "customer": o.customer.name, "due": due.isoformat() if due else None,
            "late": bool(due and t.day > due), "machine_id": t.machine_id, "machine": machs.get(t.machine_id),
            "assignee_id": t.assignee_id, "assignee": users.get(t.assignee_id)}


@router.get("/production/calendar")
def calendar(start: date | None = None, days: int = 7, user: User = Depends(require("view_orders")),
             db: Session = Depends(get_db)):
    """Tasks per day (daily view: days=1, weekly: days=7). Urgent orders are listed first each day."""
    start = start or date.today()
    end = start + timedelta(days=max(1, min(days, 31)) - 1)
    b = _biz(db, user)
    users = {u.id: u.full_name for u in db.query(User).filter_by(business_id=b.id)}
    machs = {m.id: m.name for m in db.query(Machine).filter_by(business_id=b.id)}
    rows = (db.query(ProductionSlot, Order).join(Order, Order.id == ProductionSlot.order_id)
            .filter(ProductionSlot.business_id == b.id, ProductionSlot.day >= start, ProductionSlot.day <= end,
                    Order.status.in_(ACTIVE_PRODUCTION)).all())
    if user.role == "production" and not can(user, "manage_schedule"):
        pass  # production staff see the whole shop calendar but can only update tasks (enforced below)
    cap, src = scheduling.daily_capacity(db, b)
    out, d = [], start
    while d <= end:
        ts = [_task(t, o, users, machs) for t, o in rows if t.day == d]
        ts.sort(key=lambda x: (x["priority"] != "urgent", x["due"] or "9999"))
        out.append({"day": d.isoformat(), "working": scheduling._working(b, d), "booked": round(sum(t["minutes"] for t in ts), 1),
                    "capacity": cap, "tasks": ts})
        d += timedelta(days=1)
    return {"days": out, "capacity_source": src, "conflicts": scheduling.conflicts(db, b, start, end),
            "employees": [{"id": i, "name": n} for i, n in users.items()],
            "machines": [{"id": i, "name": n} for i, n in machs.items()],
            "note": "Dates are estimates based on your configured capacity, not guarantees."}


class TaskUpdate(BaseModel):
    day: date | None = None
    machine_id: int | None = None
    assignee_id: int | None = None
    status: str | None = Field(default=None, pattern="^(Scheduled|In Progress|Done)$")
    stage: str | None = Field(default=None, pattern="^(Design|Printing|Lamination|Cutting|Folding|Packing)$")
    clear_machine: bool = False
    clear_assignee: bool = False


@router.patch("/production/tasks/{task_id}")
def update_task(task_id: int, body: TaskUpdate, user: User = Depends(require("update_production")),
                db: Session = Depends(get_db)):
    t = db.get(ProductionSlot, task_id)
    if not t or t.business_id != user.business_id:
        raise HTTPException(404, "Task not found")
    o = db.get(Order, t.order_id)
    planning = any(v is not None for v in (body.day, body.machine_id, body.assignee_id, body.stage)) or body.clear_machine or body.clear_assignee
    if planning and not can(user, "manage_schedule"):
        raise HTTPException(403, "Only owners and managers can re-plan tasks")
    if body.machine_id is not None:
        m = db.get(Machine, body.machine_id)
        if not m or m.business_id != user.business_id or not m.active:
            raise HTTPException(400, "Choose an active machine from your shop")
        t.machine_id = m.id
    if body.clear_machine:
        t.machine_id = None
    if body.assignee_id is not None:
        e = db.get(User, body.assignee_id)
        if not e or e.business_id != user.business_id or not e.active:
            raise HTTPException(400, "Choose an active employee from your shop")
        t.assignee_id = e.id
    if body.clear_assignee:
        t.assignee_id = None
    if body.day:
        if body.day < date.today():
            raise HTTPException(400, "Can't schedule in the past")
        t.day = body.day
    if body.stage:
        t.stage = body.stage
    if body.status and body.status != t.status:
        t.status = body.status
        if body.status == "In Progress":
            t.started_at = datetime.now()
            if o.status == "Approved for Production":  # first task started -> order is in production
                order_svc.set_status(db, o, "In Production", user.full_name, f"Task started ({t.stage})", actor_user_id=user.id)
        if body.status == "Done":
            t.completed_at = datetime.now()
            left = db.query(ProductionSlot).filter(ProductionSlot.order_id == o.id, ProductionSlot.id != t.id,
                                                   ProductionSlot.status != "Done").count()
            if not left and o.status == "In Production":  # all tasks done -> quality check
                order_svc.set_status(db, o, "Quality Check", user.full_name, "All production tasks done", actor_user_id=user.id)
    order_svc.audit(db, o, o.business_id, user.full_name, "task_updated", actor_user_id=user.id, task=t.id,
                    changes={k: str(v) for k, v in body.model_dump(exclude_none=True).items() if v not in (False,)})
    db.commit()
    users = {u.id: u.full_name for u in db.query(User).filter_by(business_id=user.business_id)}
    machs = {m.id: m.name for m in db.query(Machine).filter_by(business_id=user.business_id)}
    return _task(t, o, users, machs)


class AddTaskIn(BaseModel):
    order_id: int
    stage: str = Field(pattern="^(Design|Printing|Lamination|Cutting|Folding|Packing)$")
    day: date
    minutes: float = Field(gt=0, le=1440)
    machine_id: int | None = None
    assignee_id: int | None = None


@router.post("/production/tasks")
def add_task(body: AddTaskIn, user: User = Depends(require("manage_schedule")), db: Session = Depends(get_db)):
    o = _order(db, user, body.order_id)
    if o.status not in ACTIVE_PRODUCTION:
        raise HTTPException(409, "Tasks can only be added to approved orders that are not finished")
    t = ProductionSlot(business_id=o.business_id, order_id=o.id, day=body.day, minutes=body.minutes, stage=body.stage,
                       status="Scheduled")
    db.add(t); db.flush()
    db.commit()
    return update_task(t.id, TaskUpdate(machine_id=body.machine_id, assignee_id=body.assignee_id), user, db) \
        if (body.machine_id or body.assignee_id) else {"id": t.id}


@router.post("/orders/{order_id}/priority")
def set_priority(order_id: int, body: dict, user: User = Depends(require("manage_schedule")), db: Session = Depends(get_db)):
    o = _order(db, user, order_id)
    p = body.get("priority")
    if p not in ("normal", "urgent"):
        raise HTTPException(400, "priority must be normal or urgent")
    o.priority = p
    order_svc.audit(db, o, o.business_id, user.full_name, "priority_changed", actor_user_id=user.id, priority=p)
    db.commit()
    return {"priority": o.priority}


@router.post("/orders/{order_id}/resolve-attention")
def resolve_attention(order_id: int, body: dict, user: User = Depends(require("view_orders")), db: Session = Depends(get_db)):
    o = _order(db, user, order_id)
    note = (body.get("note") or "").strip()[:500]
    o.needs_attention = False
    order_svc.audit(db, o, o.business_id, user.full_name, "attention_resolved", actor_user_id=user.id, note=note,
                    reason=o.attention_reason)
    if note:
        order_svc.add_message(db, o, "owner", note, "owner")
    db.commit()
    return {"ok": True}


# ================================================================ artwork review
class ReviewIn(BaseModel):
    decision: str = Field(pattern="^(approved|changes_requested)$")
    note: str | None = Field(default=None, max_length=500)


@router.post("/orders/{order_id}/artwork/{file_id}/review")
def review_artwork(order_id: int, file_id: int, body: ReviewIn, user: User = Depends(require("review_artwork")),
                   db: Session = Depends(get_db)):
    o = _order(db, user, order_id)
    if body.decision == "changes_requested" and not (body.note or "").strip():
        raise HTTPException(400, "Please tell the customer what to change")
    try:
        art_svc.review(db, o, file_id, body.decision, body.note, user.full_name)
    except art_svc.ArtworkError as e:
        raise HTTPException(400, str(e))
    db.commit()
    return {"files": art_svc.versions(db, o)}


@router.get("/files/{file_id}")
def download_file(file_id: int, user: User = Depends(require("view_orders")), db: Session = Depends(get_db)):
    f = db.get(UploadedFile, file_id)
    if not f or f.business_id != user.business_id:
        raise HTTPException(404, "File not found")
    path = settings.UPLOAD_DIR / f.stored_name
    if not path.exists():
        raise HTTPException(404, "File missing on disk")
    return FileResponse(path, filename=f.original_name)


# ================================================================ suppliers & purchases
class SupplierIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    contact_person: str | None = Field(default=None, max_length=100)
    phone: str | None = Field(default=None, max_length=30)
    email: str | None = Field(default=None, max_length=120)
    address: str | None = Field(default=None, max_length=250)
    notes: str | None = Field(default=None, max_length=500)
    active: bool = True


def _sup(db, s: Supplier) -> dict:
    spent = db.query(func.coalesce(func.sum(PurchaseOrder.total_cost), 0)).filter_by(supplier_id=s.id, status="Received").scalar()
    return {"id": s.id, "name": s.name, "contact_person": s.contact_person, "phone": s.phone, "email": s.email,
            "address": s.address, "notes": s.notes, "active": s.active, "total_spent": round(spent, 2),
            "materials": [i.name for i in db.query(InventoryItem).filter_by(supplier_id=s.id)]}


@router.get("/suppliers")
def suppliers(user: User = Depends(require("view_inventory")), db: Session = Depends(get_db)):
    return {"suppliers": [_sup(db, s) for s in db.query(Supplier).filter_by(business_id=user.business_id).order_by(Supplier.name)]}


@router.post("/suppliers")
def add_supplier(body: SupplierIn, user: User = Depends(require("manage_suppliers")), db: Session = Depends(get_db)):
    s = Supplier(business_id=user.business_id, **body.model_dump())
    db.add(s)
    order_svc.audit(db, None, user.business_id, user.full_name, "supplier_added", actor_user_id=user.id, name=s.name)
    db.commit()
    return _sup(db, s)


@router.put("/suppliers/{sid}")
def edit_supplier(sid: int, body: SupplierIn, user: User = Depends(require("manage_suppliers")), db: Session = Depends(get_db)):
    s = db.get(Supplier, sid)
    if not s or s.business_id != user.business_id:
        raise HTTPException(404, "Supplier not found")
    for k, v in body.model_dump().items():
        setattr(s, k, v)
    db.commit()
    return _sup(db, s)


@router.put("/inventory/{item_id}/supplier")
def link_supplier(item_id: int, body: dict, user: User = Depends(require("manage_suppliers")), db: Session = Depends(get_db)):
    i = db.get(InventoryItem, item_id)
    if not i or i.business_id != user.business_id:
        raise HTTPException(404, "Item not found")
    sid = body.get("supplier_id")
    if sid is not None:
        s = db.get(Supplier, sid)
        if not s or s.business_id != user.business_id:
            raise HTTPException(400, "Supplier not found")
    cost = body.get("unit_cost")
    if cost is not None and (not isinstance(cost, (int, float)) or cost < 0):
        raise HTTPException(400, "Unit cost must be a positive number")
    i.supplier_id, i.unit_cost = sid, cost
    db.commit()
    return {"ok": True}


class POItemIn(BaseModel):
    inventory_item_id: int
    quantity: float = Field(gt=0, le=10_000_000)
    unit_cost: float = Field(ge=0, le=1_000_000)


class POIn(BaseModel):
    supplier_id: int
    items: list[POItemIn] = Field(min_length=1, max_length=50)
    notes: str | None = Field(default=None, max_length=500)


def _po(db, p: PurchaseOrder) -> dict:
    names = {i.id: (i.name, i.unit) for i in db.query(InventoryItem).filter(InventoryItem.id.in_([x.inventory_item_id for x in p.items]))}
    return {"id": p.id, "number": p.number, "supplier": p.supplier.name, "supplier_id": p.supplier_id, "status": p.status,
            "total_cost": p.total_cost, "notes": p.notes, "created_by": p.created_by, "created_at": p.created_at.isoformat(),
            "received_at": p.received_at.isoformat() if p.received_at else None, "received_by": p.received_by,
            "items": [{"item": names.get(x.inventory_item_id, ("?", ""))[0], "unit": names.get(x.inventory_item_id, ("", ""))[1],
                       "quantity": x.quantity, "unit_cost": x.unit_cost, "line_total": round(x.quantity * x.unit_cost, 2)} for x in p.items]}


@router.get("/purchases")
def purchases(user: User = Depends(require("view_inventory")), db: Session = Depends(get_db)):
    rows = db.query(PurchaseOrder).filter_by(business_id=user.business_id).order_by(PurchaseOrder.id.desc()).all()
    month = date.today().replace(day=1)
    spent_month = sum(p.total_cost for p in rows if p.status == "Received" and p.received_at and p.received_at.date() >= month)
    return {"purchases": [_po(db, p) for p in rows],
            "summary": {"pending": sum(1 for p in rows if p.status == "Pending"),
                        "pending_value": round(sum(p.total_cost for p in rows if p.status == "Pending"), 2),
                        "spent_this_month": round(spent_month, 2),
                        "spent_total": round(sum(p.total_cost for p in rows if p.status == "Received"), 2)}}


@router.post("/purchases")
def create_purchase(body: POIn, user: User = Depends(require("manage_suppliers")), db: Session = Depends(get_db)):
    s = db.get(Supplier, body.supplier_id)
    if not s or s.business_id != user.business_id:
        raise HTTPException(400, "Supplier not found")
    for it in body.items:
        inv = db.get(InventoryItem, it.inventory_item_id)
        if not inv or inv.business_id != user.business_id:
            raise HTTPException(400, "Every item must be one of your inventory materials")
    n = db.query(PurchaseOrder).filter_by(business_id=user.business_id).count() + 1
    num = f"PO-{user.business_id}-{n:04d}"
    while db.query(PurchaseOrder).filter_by(number=num).first():
        n += 1; num = f"PO-{user.business_id}-{n:04d}"
    p = PurchaseOrder(business_id=user.business_id, supplier_id=s.id, number=num, status="Pending", notes=body.notes,
                      created_by=user.full_name, total_cost=round(sum(i.quantity * i.unit_cost for i in body.items), 2),
                      items=[PurchaseItem(**i.model_dump()) for i in body.items])
    db.add(p); db.flush()
    order_svc.audit(db, None, user.business_id, user.full_name, "purchase_created", actor_user_id=user.id, number=num,
                    total=p.total_cost)
    db.commit()
    return _po(db, p)


@router.post("/purchases/{pid}/receive")
def receive_purchase(pid: int, user: User = Depends(require("receive_purchases")), db: Session = Depends(get_db)):
    """Adds the purchased quantities to stock exactly once."""
    p = db.get(PurchaseOrder, pid)
    if not p or p.business_id != user.business_id:
        raise HTTPException(404, "Purchase not found")
    if p.status != "Pending":
        raise HTTPException(409, f"This purchase is already {p.status.lower()}")
    for it in p.items:
        inv = db.get(InventoryItem, it.inventory_item_id)
        inv.quantity = round(inv.quantity + it.quantity, 2)
        inv.unit_cost = it.unit_cost
        if not inv.supplier_id:
            inv.supplier_id = p.supplier_id
    p.status, p.received_at, p.received_by = "Received", datetime.now(), user.full_name
    order_svc.audit(db, None, user.business_id, user.full_name, "purchase_received", actor_user_id=user.id,
                    number=p.number, total=p.total_cost)
    db.commit()
    return _po(db, p)


@router.post("/purchases/{pid}/cancel")
def cancel_purchase(pid: int, user: User = Depends(require("manage_suppliers")), db: Session = Depends(get_db)):
    p = db.get(PurchaseOrder, pid)
    if not p or p.business_id != user.business_id:
        raise HTTPException(404, "Purchase not found")
    if p.status != "Pending":
        raise HTTPException(409, "Only pending purchases can be cancelled")
    p.status = "Cancelled"
    order_svc.audit(db, None, user.business_id, user.full_name, "purchase_cancelled", actor_user_id=user.id, number=p.number)
    db.commit()
    return _po(db, p)


# ================================================================ AI business insights
@router.get("/insights/summary")
def insights_summary(period: str = "this_month", start: date | None = None, end: date | None = None,
                     user: User = Depends(require("view_insights")), db: Session = Depends(get_db)):
    from ..services import insights
    if start and end:
        if end < start or (end - start).days > 3660:
            raise HTTPException(400, "Choose a valid date range")
        a, b, label = start, end, f"{start:%d %b %Y} – {end:%d %b %Y}"
    else:
        a, b, label = insights.period(period)
    return {**insights.summary(db, user.business_id, a, b), "label": label}


class AskIn(BaseModel):
    question: str = Field(min_length=3, max_length=300)
    start: date | None = None
    end: date | None = None


@router.post("/insights/ask")
def insights_ask(body: AskIn, user: User = Depends(require("view_insights")), db: Session = Depends(get_db)):
    from ..services import insights
    a, b, _ = insights.period("this_month")
    return insights.answer(db, user.business_id, body.question, body.start or a, body.end or b)


# ================================================================ shop QR code
def _qr_info(db, b: Business) -> dict:
    from ..models import ShopSlugAlias
    from ..services import qr
    q = db.query(Order).filter_by(business_id=b.id, channel="qr")
    return {"slug": b.slug, "shop_name": b.name, "public_url": qr.shop_url(b.slug), "qr_target": qr.qr_target(b.slug),
            "base_url": settings.PUBLIC_BASE_URL, "is_localhost": "localhost" in settings.PUBLIC_BASE_URL or "127.0.0.1" in settings.PUBLIC_BASE_URL,
            "stats": {"page_opens_from_qr": b.qr_scan_count or 0, "orders_from_qr": q.count(),
                      "approved_from_qr": q.filter(Order.order_code.isnot(None)).count()},
            "old_links": [{"slug": a.slug, "active": a.active, "created_at": a.created_at.isoformat(), "url": qr.shop_url(a.slug)}
                          for a in db.query(ShopSlugAlias).filter_by(business_id=b.id).order_by(ShopSlugAlias.id.desc())]}


@router.get("/qr")
def qr_info(user: User = Depends(require("manage_profile")), db: Session = Depends(get_db)):
    return _qr_info(db, _biz(db, user))


@router.get("/qr.png")
def qr_png(variant: str = "plain", user: User = Depends(require("manage_profile")), db: Session = Depends(get_db)):
    from ..services import qr
    b = _biz(db, user)
    if variant not in ("plain", "branded"):
        raise HTTPException(400, "variant must be plain or branded")
    data = qr.png(b.slug, 2000) if variant == "plain" else qr.branded_png(b.name, b.slug)
    name = f"{b.slug}-qr{'-card' if variant == 'branded' else ''}.png"
    return Response(data, media_type="image/png", headers={"Content-Disposition": f'inline; filename="{name}"',
                                                            "Cache-Control": "no-store"})


@router.get("/qr.pdf")
def qr_pdf(user: User = Depends(require("manage_profile")), db: Session = Depends(get_db)):
    from ..services import qr
    b = _biz(db, user)
    return Response(qr.poster_pdf(b.name, b.slug), media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="{b.slug}-qr-poster.pdf"'})


class ChangeLinkIn(BaseModel):
    new_slug: str = Field(min_length=3, max_length=60)
    keep_old_link_working: bool = True


@router.post("/qr/change-link")
def change_link(body: ChangeLinkIn, user: User = Depends(require("manage_profile")), db: Session = Depends(get_db)):
    """Changes the shop's public link (and so its QR code). The old link is kept as a forwarding alias
    if keep_old_link_working, otherwise printed old QR codes stop working."""
    from ..models import ShopSlugAlias
    from ..services import qr
    from ..services.shops import slug_taken
    b = _biz(db, user)
    new = body.new_slug.strip().lower()
    if not qr.SLUG_RE.match(new):
        raise HTTPException(400, "Use 3-60 lowercase letters, numbers and hyphens (not at the start or end)")
    if new == b.slug:
        raise HTTPException(400, "That is already your link")
    own_alias = db.query(ShopSlugAlias).filter_by(slug=new, business_id=b.id).first()
    if slug_taken(db, new) and not own_alias:
        raise HTTPException(409, "That link is already used by another shop")
    if own_alias:  # switching back to one of our own old links
        db.delete(own_alias); db.flush()
    old = b.slug
    db.add(ShopSlugAlias(business_id=b.id, slug=old, active=body.keep_old_link_working))
    b.slug = new
    order_svc.audit(db, None, b.id, user.full_name, "shop_link_changed", actor_user_id=user.id, old=old, new=new,
                    old_link_kept=body.keep_old_link_working)
    db.commit()
    return _qr_info(db, b)


@router.put("/qr/old-links/{slug}")
def toggle_old_link(slug: str, body: dict, user: User = Depends(require("manage_profile")), db: Session = Depends(get_db)):
    from ..models import ShopSlugAlias
    a = db.query(ShopSlugAlias).filter_by(slug=slug, business_id=user.business_id).first()
    if not a:
        raise HTTPException(404, "Old link not found")
    a.active = bool(body.get("active"))
    order_svc.audit(db, None, user.business_id, user.full_name, "old_link_toggled", actor_user_id=user.id, slug=slug, active=a.active)
    db.commit()
    return _qr_info(db, _biz(db, user))


# ================================================================ shop gallery
MAX_IMAGES, MAX_IMAGE_MB = 12, 5


@router.get("/shop-images")
def list_images(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return {"images": [{"id": i.id, "caption": i.caption, "url": f"/api/public/shop-images/{i.id}"}
                       for i in db.query(ShopImage).filter_by(business_id=user.business_id).order_by(ShopImage.id)]}


@router.post("/shop-images")
async def upload_image(caption: str = Form(default=""), file: UploadFile = File(...),
                       user: User = Depends(require("manage_profile")), db: Session = Depends(get_db)):
    if db.query(ShopImage).filter_by(business_id=user.business_id).count() >= MAX_IMAGES:
        raise HTTPException(400, f"Maximum {MAX_IMAGES} images")
    data = await file.read(MAX_IMAGE_MB * 1024 * 1024 + 1)
    if len(data) > MAX_IMAGE_MB * 1024 * 1024:
        raise HTTPException(413, f"Image too large (max {MAX_IMAGE_MB} MB)")
    name = file.filename or ""
    ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
    if ext not in ("png", "jpg", "jpeg") or not (data.startswith(b"\x89PNG") or data.startswith(b"\xff\xd8\xff")):
        raise HTTPException(400, "Only JPG or PNG images are allowed")
    ext = "png" if data.startswith(b"\x89PNG") else "jpg"
    stored = f"shop_{uuid.uuid4().hex}.{ext}"
    (settings.UPLOAD_DIR / stored).write_bytes(data)
    img = ShopImage(business_id=user.business_id, stored_name=stored, caption=caption.strip()[:150] or None)
    db.add(img); db.commit()
    return {"id": img.id, "url": f"/api/public/shop-images/{img.id}", "caption": img.caption}


@router.delete("/shop-images/{iid}")
def delete_image(iid: int, user: User = Depends(require("manage_profile")), db: Session = Depends(get_db)):
    img = db.get(ShopImage, iid)
    if not img or img.business_id != user.business_id:
        raise HTTPException(404, "Image not found")
    (settings.UPLOAD_DIR / img.stored_name).unlink(missing_ok=True)
    db.delete(img); db.commit()
    return {"ok": True}


public = APIRouter(prefix="/api/public", tags=["Customer"])


@public.get("/shop-images/{iid}")
def get_image(iid: int, db: Session = Depends(get_db)):
    img = db.get(ShopImage, iid)
    if not img:
        raise HTTPException(404, "Image not found")
    path = settings.UPLOAD_DIR / img.stored_name
    if not path.exists():
        raise HTTPException(404, "Image not found")
    return FileResponse(path, media_type="image/png" if img.stored_name.endswith(".png") else "image/jpeg")
