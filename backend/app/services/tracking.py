"""Customer-facing tracking timeline, built ONLY from the real order status + status history
(no second status system). Shows only stages that apply to this order."""
from sqlalchemy.orm import Session

from ..models import Order, OrderStatusHistory

# stage key, label, statuses that mean "this stage reached"
STAGES = [
    ("received", "Order received", ["New Enquiry"]),
    ("review", "Requirements under review", ["Collecting Requirements", "Awaiting Quotation"]),
    ("quoted", "Quotation generated", []),  # from quotation time
    ("confirm", "Awaiting your confirmation", ["Awaiting Customer Confirmation"]),
    ("shop_approval", "Awaiting shop approval", ["Awaiting Owner Approval"]),
    ("approved", "Approved", ["Approved for Production", "Design Pending"]),
    ("production", "In production", ["In Production"]),
    ("qc", "Quality check", ["Quality Check"]),
    ("ready", "Ready for pickup", ["Ready for Collection"]),
    ("out", "Out for delivery", ["Dispatched"]),
    ("delivered", "Delivered", ["Delivered"]),
    ("completed", "Completed", ["Completed"]),
]
ORDER = {s: i for i, (k, _, sts) in enumerate(STAGES) for s in sts}


def timeline(db: Session, o: Order) -> dict:
    hist = db.query(OrderStatusHistory).filter_by(order_id=o.id).order_by(OrderStatusHistory.id).all()
    reached = {}
    for h in hist:
        for k, _, sts in STAGES:
            if h.to_status in sts:
                reached[k] = {"at": h.created_at.isoformat(), "by": h.changed_by}
    q = o.quotation
    if q and q.versions:
        reached["quoted"] = {"at": q.versions[0].created_at.isoformat(), "by": "Quotation Agent"}
    delivery = o.fulfilment == "delivery"
    stages = []
    for k, label, _ in STAGES:
        if not delivery and k in ("out", "delivered"):
            continue
        if k == "ready" and delivery:
            label = "Ready for dispatch"
        stages.append({"key": k, "label": label, **({"at": reached[k]["at"], "by": reached[k]["by"]} if k in reached else {})})
    cur = ORDER.get(o.status)
    cur_key = STAGES[cur][0] if cur is not None else None
    idx = next((i for i, s in enumerate(stages) if s["key"] == cur_key), -1)
    if o.status == "Awaiting Customer Confirmation" and "quoted" in reached:
        idx = next(i for i, s in enumerate(stages) if s["key"] == "confirm")
    for i, s in enumerate(stages):
        s["state"] = "done" if i < idx or (i == idx and o.status == "Completed") else "current" if i == idx else "upcoming"
        if s["state"] == "done" and "at" not in s and s["key"] != "completed":
            s["state"] = "skipped"  # e.g. all details given at once: never needed "under review"
    return {"status": o.status, "cancelled": o.status == "Cancelled", "fulfilment": o.fulfilment, "stages": stages,
            "history": [{"status": h.to_status, "at": h.created_at.isoformat(), "by": h.changed_by, "note": h.note} for h in hist]}
