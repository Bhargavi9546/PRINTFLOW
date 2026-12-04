"""Production scheduling: estimates duration, books capacity day by day against
existing orders, and flags deadline conflicts. Never guarantees a date."""
import math
from datetime import date, timedelta
from sqlalchemy import func
from sqlalchemy.orm import Session

from ..models import Business, Product, ProductionSlot, Order, ACTIVE_PRODUCTION


def estimate_minutes(product: Product, spec: dict) -> float:
    qty = int(spec.get("quantity") or 0)
    mins = product.setup_minutes + math.ceil(qty / 100) * product.minutes_per_100
    if (spec.get("sides") or "").lower().startswith("double"):
        mins *= 1.3
    fin = (spec.get("finishing") or "").lower()
    if "matte" in fin or "gloss" in fin:
        mins += math.ceil(qty / 100) * 2
    if spec.get("folding") and spec["folding"].lower() != "none":
        mins += math.ceil(qty / 100) * 3
    return round(mins, 1)


def daily_capacity(db: Session, business: Business) -> tuple[int, str]:
    """Shop-configured capacity: sum of active printing machines, else the shop's daily capacity setting."""
    from ..models import Machine
    printers = db.query(Machine).filter_by(business_id=business.id, active=True, kind="Printer").all()
    if printers:
        return sum(m.daily_minutes for m in printers), f"{len(printers)} printing machine(s)"
    return business.daily_capacity_minutes, "shop daily capacity setting"


def _working(business: Business, d: date) -> bool:
    days = {int(x) for x in business.working_days.split(",") if x.strip()}
    return d.weekday() in days


def booked_minutes(db: Session, business_id: int, exclude_order: int | None = None) -> dict[date, float]:
    q = (db.query(ProductionSlot.day, func.sum(ProductionSlot.minutes))
         .join(Order, Order.id == ProductionSlot.order_id)
         .filter(ProductionSlot.business_id == business_id, Order.status.in_(ACTIVE_PRODUCTION)))
    if exclude_order:
        q = q.filter(ProductionSlot.order_id != exclude_order)
    return {d: m for d, m in q.group_by(ProductionSlot.day).all()}


def plan(db: Session, business: Business, product: Product, spec: dict, material_ok: bool,
         order_id: int | None = None, today: date | None = None) -> dict:
    today = today or date.today()
    need = estimate_minutes(product, spec)
    cap, cap_source = daily_capacity(db, business)
    booked = booked_minutes(db, business.id, exclude_order=order_id)
    start = today
    if not material_ok:  # wait for restock before starting
        start = today + timedelta(days=business.restock_lead_days)
    remaining, d, allocation = need, start, []
    for _ in range(120):
        if _working(business, d):
            free = cap - booked.get(d, 0)
            if free > 0:
                use = min(free, remaining)
                allocation.append({"day": d.isoformat(), "minutes": round(use, 1),
                                   "day_load_before": round(booked.get(d, 0), 1)})
                remaining -= use
                if remaining <= 0:
                    break
        d += timedelta(days=1)
    completion = date.fromisoformat(allocation[-1]["day"])
    requested = spec.get("requested_deadline")
    req = date.fromisoformat(requested) if requested else None
    conflict = bool(req and completion > req)
    reasons = []
    if not material_ok:
        reasons.append(f"Materials short: production can start only after restock (~{business.restock_lead_days} days)")
    if conflict:
        reasons.append(f"Workload from existing orders: earliest estimated completion is {completion.isoformat()}")
    return {
        "estimated_minutes": need, "allocation": allocation,
        "requested_deadline": requested, "estimated_completion": completion.isoformat(),
        "deadline_conflict": conflict, "feasible": not conflict and material_ok,
        "suggested_date": completion.isoformat() if conflict or not material_ok else None,
        "reasons": reasons, "capacity_per_day": cap, "capacity_source": cap_source,
        "note": "Estimate only. Final date is confirmed by the shop owner.",
    }


def book(db: Session, business: Business, order: Order, allocation: list[dict]):
    """Turn the plan into production tasks; each is put on the printing machine with most free time that day."""
    from ..models import Machine
    db.query(ProductionSlot).filter_by(order_id=order.id).delete()
    printers = db.query(Machine).filter_by(business_id=business.id, active=True, kind="Printer").all()
    for a in allocation:
        day = date.fromisoformat(a["day"])
        machine_id = None
        if printers:
            used = dict(db.query(ProductionSlot.machine_id, func.sum(ProductionSlot.minutes))
                        .filter(ProductionSlot.business_id == business.id, ProductionSlot.day == day)
                        .group_by(ProductionSlot.machine_id).all())
            machine_id = max(printers, key=lambda m: m.daily_minutes - (used.get(m.id) or 0)).id
        db.add(ProductionSlot(business_id=business.id, order_id=order.id, day=day, minutes=a["minutes"],
                              stage="Printing", status="Scheduled", machine_id=machine_id))


def capacity_overview(db: Session, business: Business, days: int = 7, today: date | None = None) -> list[dict]:
    today = today or date.today()
    booked = booked_minutes(db, business.id)
    cap, _ = daily_capacity(db, business)
    out, d = [], today
    while len(out) < days:
        if _working(business, d):
            used = booked.get(d, 0)
            out.append({"day": d.isoformat(), "booked": round(used, 1), "capacity": cap,
                        "utilisation": round(100 * used / cap) if cap else 0})
        d += timedelta(days=1)
    return out


def conflicts(db: Session, business: Business, start: date, end: date) -> list[dict]:
    """Overloaded days, overbooked machines, tasks after the approved deadline, double-booked employees."""
    from ..models import Machine, User
    out = []
    cap, _ = daily_capacity(db, business)
    q = (db.query(ProductionSlot, Order).join(Order, Order.id == ProductionSlot.order_id)
         .filter(ProductionSlot.business_id == business.id, ProductionSlot.day >= start, ProductionSlot.day <= end,
                 Order.status.in_(ACTIVE_PRODUCTION)))
    rows = q.all()
    by_day, by_machine, by_person = {}, {}, {}
    for t, o in rows:
        by_day[t.day] = by_day.get(t.day, 0) + t.minutes
        if t.machine_id:
            by_machine[(t.machine_id, t.day)] = by_machine.get((t.machine_id, t.day), 0) + t.minutes
        if t.assignee_id:
            by_person.setdefault((t.assignee_id, t.day), []).append(t)
        due = o.approved_deadline or o.estimated_deadline
        if due and t.day > due and t.status != "Done":
            out.append({"type": "deadline", "day": t.day.isoformat(), "order_id": o.id, "order": o.order_code,
                        "message": f"{o.order_code}: task on {t.day:%d %b} is after the approved date {due:%d %b}"})
    for d, m in by_day.items():
        if m > cap + 0.5:
            out.append({"type": "capacity", "day": d.isoformat(), "message": f"{d:%d %b}: {m:.0f} min booked, capacity {cap} min"})
    for (mid, d), m in by_machine.items():
        mach = db.get(Machine, mid)
        if mach and m > mach.daily_minutes + 0.5:
            out.append({"type": "machine", "day": d.isoformat(), "message": f"{mach.name} overbooked on {d:%d %b} ({m:.0f}/{mach.daily_minutes} min)"})
    for (uid, d), ts in by_person.items():
        mins = sum(t.minutes for t in ts)
        if mins > 480:
            u = db.get(User, uid)
            out.append({"type": "employee", "day": d.isoformat(), "message": f"{u.full_name} has {mins:.0f} min of tasks on {d:%d %b} (over 8 h)"})
    return sorted(out, key=lambda c: c["day"])
