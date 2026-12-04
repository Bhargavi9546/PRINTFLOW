"""AI Business Insights. Every number comes from a database query on the logged-in shop only.
The AI (Gemini, in AI Mode) only chooses WHICH query to run and the date range; it never produces figures.
Demo Mode uses keyword rules for the same choice."""
import json
import re
from collections import defaultdict
from datetime import date, datetime, timedelta
from sqlalchemy.orm import Session

from ..config import settings
from ..models import Order, Invoice, PaymentRecord, InventoryItem, OrderStatusHistory, Customer
from . import inventory as inv_svc


def period(name: str, today: date | None = None) -> tuple[date, date, str]:
    t = today or date.today()
    if name == "today":
        return t, t, "Today"
    if name == "this_week":
        s = t - timedelta(days=t.weekday()); return s, t, "This week"
    if name == "last_week":
        s = t - timedelta(days=t.weekday() + 7); return s, s + timedelta(days=6), "Last week"
    if name == "last_month":
        e = t.replace(day=1) - timedelta(days=1); return e.replace(day=1), e, e.strftime("%B %Y")
    if name == "last_7_days":
        return t - timedelta(days=6), t, "Last 7 days"
    if name == "last_30_days":
        return t - timedelta(days=29), t, "Last 30 days"
    if name == "this_year":
        return t.replace(month=1, day=1), t, f"{t.year} so far"
    if name == "all_time":
        return date(2000, 1, 1), t, "All time"
    return t.replace(day=1), t, t.strftime("%B %Y") + " (to date)"  # this_month


def _in(d: datetime | date | None, a: date, b: date) -> bool:
    if d is None:
        return False
    d = d.date() if isinstance(d, datetime) else d
    return a <= d <= b


def _sales_rows(db: Session, bid: int):
    """Confirmed sales = approved orders (have an order ID) that were not cancelled. Amount = invoice total."""
    invs = {i.order_id: i for i in db.query(Invoice).filter_by(business_id=bid)}
    out = []
    for o in db.query(Order).filter(Order.business_id == bid, Order.order_code.isnot(None), Order.status != "Cancelled"):
        inv = invs.get(o.id)
        out.append({"order": o, "amount": inv.total if inv else (o.total_amount or 0),
                    "date": inv.issued_at if inv else o.created_at, "invoice": inv})
    return out


def summary(db: Session, bid: int, start: date, end: date) -> dict:
    sales = [r for r in _sales_rows(db, bid) if _in(r["date"], start, end)]
    all_sales = _sales_rows(db, bid)
    recs = db.query(PaymentRecord).filter_by(business_id=bid, verified=True).all()
    received = [r for r in recs if _in(r.created_at, start, end)]
    paid_by_order = defaultdict(float)
    for r in recs:
        paid_by_order[r.order_id] += r.amount
    outstanding_rows = []
    for r in all_sales:
        bal = round(r["amount"] - paid_by_order.get(r["order"].id, 0), 2)
        if bal > 0.009:
            outstanding_rows.append({"order": r["order"].order_code, "order_id": r["order"].id,
                                     "customer": r["order"].customer.name, "balance": bal, "status": r["order"].status})
    orders_created = db.query(Order).filter(Order.business_id == bid).all()
    created_in = [o for o in orders_created if _in(o.created_at, start, end) and (o.spec and (o.spec.data or {}).get("product"))]
    completed_in = (db.query(OrderStatusHistory).filter(OrderStatusHistory.business_id == bid,
                                                        OrderStatusHistory.to_status == "Completed").all())
    completed_in = [h for h in completed_in if _in(h.created_at, start, end)]
    by_product = defaultdict(lambda: {"orders": 0, "revenue": 0.0})
    for r in sales:
        p = (r["order"].spec.data or {}).get("product") or "Unspecified"
        by_product[p]["orders"] += 1
        by_product[p]["revenue"] = round(by_product[p]["revenue"] + r["amount"], 2)
    daily = defaultdict(lambda: {"revenue": 0.0, "received": 0.0, "orders": 0})
    for r in sales:
        daily[r["date"].date().isoformat()]["revenue"] += r["amount"]
    for r in received:
        daily[r.created_at.date().isoformat()]["received"] += r.amount
    for o in created_in:
        daily[o.created_at.date().isoformat()]["orders"] += 1
    today = date.today()
    delayed = []
    for o in orders_created:
        due = o.approved_deadline or (o.estimated_deadline if o.order_code else None)
        if o.order_code and due and due < today and o.status not in ("Completed", "Cancelled", "Delivered", "Dispatched"):
            delayed.append({"order": o.order_code, "order_id": o.id, "customer": o.customer.name, "due": due.isoformat(),
                            "status": o.status, "days_late": (today - due).days})
    by_customer = defaultdict(float)
    for r in outstanding_rows:
        by_customer[r["customer"]] += r["balance"]
    return {
        "period": {"from": start.isoformat(), "to": end.isoformat()},
        "revenue": round(sum(r["amount"] for r in sales), 2),
        "revenue_orders": len(sales),
        "payments_received": round(sum(r.amount for r in received), 2),
        "refunds": round(-sum(r.amount for r in received if r.amount < 0), 2),
        "outstanding_now": round(sum(r["balance"] for r in outstanding_rows), 2),
        "orders_created": len(created_in),
        "orders_completed": len({h.order_id for h in completed_in}),
        "top_products": sorted([{"product": k, **v} for k, v in by_product.items()], key=lambda x: (-x["orders"], -x["revenue"])),
        "daily": [{"day": k, **{kk: round(vv, 2) for kk, vv in v.items()}} for k, v in sorted(daily.items())],
        "delayed": sorted(delayed, key=lambda d: -d["days_late"]),
        "pending_payments": sorted(outstanding_rows, key=lambda r: -r["balance"]),
        "pending_by_customer": sorted([{"customer": c, "balance": round(b, 2)} for c, b in by_customer.items()], key=lambda x: -x["balance"]),
        "low_stock": inv_svc.low_stock_alerts(db, bid),
        "definitions": {"revenue": "Value of orders approved in the period (invoice totals, cancelled excluded)",
                        "payments_received": "Money recorded as received in the period, minus refunds",
                        "outstanding_now": "Unpaid balance on all approved orders today (not limited to the period)"},
    }


# ------------------------------------------------------------------ question answering
TOOLS = {
    "total_sales": "Total sales / revenue",
    "payments_received": "Payments received",
    "pending_payment_amount": "Outstanding / pending payment amount",
    "pending_payment_customers": "Customers with pending payments",
    "top_product_count": "Most ordered product",
    "top_product_revenue": "Product with the highest revenue",
    "delayed_orders": "Delayed orders",
    "low_stock": "Low inventory",
    "completed_orders": "Orders completed",
    "orders_created": "Number of orders/enquiries",
}
RULES = [
    ("pending_payment_customers", r"(which|who|list).*(customer|client).*(pending|due|owe|unpaid|balance)|customers?.*(pending|unpaid|owe)"),
    ("pending_payment_amount", r"(pending|outstanding|unpaid|due|balance).*(payment|amount|money)|how much.*(owed|pending|outstanding)"),
    ("payments_received", r"(payments?|money|cash).*(received|collected|got)|collected"),
    ("top_product_revenue", r"(product|item|service).*(highest|most|top).*(revenue|money|earn|sales value)|(revenue|earn).*(by|per|which) product"),
    ("top_product_count", r"(most|top|popular|frequent).*(product|item|ordered|requested)|(which|what) product"),
    ("delayed_orders", r"\b(delay|late|overdue|behind)"),
    ("low_stock", r"(low|running out|short).*(stock|inventory|material|paper)|(stock|inventory).*(low|short)|restock"),
    ("completed_orders", r"(complet|finish|deliver)ed"),
    ("orders_created", r"how many (orders|enquiries)|number of orders|orders (this|last|today)"),
    ("total_sales", r"(sales|revenue|turnover|income|earn)"),
]
PERIOD_RULES = [("today", r"\btoday\b"), ("last_week", r"last week"), ("this_week", r"this week"),
                ("last_month", r"last month"), ("last_7_days", r"(last|past) 7 days"), ("last_30_days", r"(last|past) 30 days"),
                ("this_year", r"this year"), ("all_time", r"(all time|ever|overall|so far)"), ("this_month", r"this month")]


def route_demo(q: str) -> tuple[str | None, str | None]:
    ql = q.lower()
    tool = next((t for t, rx in RULES if re.search(rx, ql)), None)
    per = next((p for p, rx in PERIOD_RULES if re.search(rx, ql)), None)
    return tool, per


def route_ai(q: str) -> tuple[str | None, str | None]:
    from ..agents import llm
    schema = {"type": "OBJECT", "properties": {"tool": {"type": "STRING", "nullable": True},
                                                "period": {"type": "STRING", "nullable": True}}}
    prompt = (f"Pick the ONE report that answers a print-shop owner's question. Reports: {json.dumps(TOOLS)}. "
              f"Periods: today, this_week, last_week, this_month, last_month, last_7_days, last_30_days, this_year, all_time. "
              f"Use null when nothing fits. Never answer the question yourself.\nQuestion: {q}")
    out = json.loads(llm._call(prompt, schema))
    tool = out.get("tool") if out.get("tool") in TOOLS else None
    per = out.get("period") if out.get("period") in dict(PERIOD_RULES) or out.get("period") == "this_month" else None
    return tool, per


def inr(x: float) -> str:
    return f"₹{x:,.2f}"


def answer(db: Session, bid: int, question: str, default_from: date, default_to: date) -> dict:
    mode = "demo"
    tool, per = None, None
    if settings.ai_enabled:
        try:
            tool, per = route_ai(question); mode = "ai"
        except Exception:
            mode = "demo"
    if mode == "demo":
        tool, per = route_demo(question)
    if per:
        a, b, label = period(per)
    else:
        a, b, label = default_from, default_to, f"{default_from:%d %b %Y} – {default_to:%d %b %Y}"
    if not tool:
        return {"answer": "I can only answer from your shop's records. Try asking about: " + "; ".join(TOOLS.values()) + ".",
                "tool": None, "period": None, "mode": mode, "data": None}
    s = summary(db, bid, a, b)
    p = f"({label})"
    if tool == "total_sales":
        text = f"Total sales {p}: {inr(s['revenue'])} from {s['revenue_orders']} approved order(s). Payments received in the same period: {inr(s['payments_received'])}."
        data = s["daily"]
    elif tool == "payments_received":
        text = f"Payments received {p}: {inr(s['payments_received'])}" + (f" (after {inr(s['refunds'])} refunds)." if s["refunds"] else ".")
        data = s["daily"]
    elif tool == "pending_payment_amount":
        text = f"Outstanding balance right now: {inr(s['outstanding_now'])} across {len(s['pending_payments'])} order(s). This is today's figure, not limited to a period."
        data = s["pending_payments"]; p = "(as of today)"
    elif tool == "pending_payment_customers":
        rows = s["pending_by_customer"]
        text = ("Customers with pending payments: " + "; ".join(f"{r['customer']} {inr(r['balance'])}" for r in rows[:10]) + "."
                if rows else "No customer has a pending payment right now.")
        data = rows; p = "(as of today)"
    elif tool in ("top_product_count", "top_product_revenue"):
        rows = s["top_products"]
        if not rows:
            text = f"No approved orders {p}, so there's no top product yet."
        elif tool == "top_product_count":
            r = rows[0]; text = f"Most ordered product {p}: {r['product']} with {r['orders']} order(s) ({inr(r['revenue'])})."
        else:
            r = max(rows, key=lambda x: x["revenue"]); text = f"Highest revenue product {p}: {r['product']} with {inr(r['revenue'])} from {r['orders']} order(s)."
        data = rows
    elif tool == "delayed_orders":
        rows = s["delayed"]
        text = (f"{len(rows)} order(s) are delayed: " + "; ".join(f"{r['order']} ({r['days_late']} day(s) late, {r['status']})" for r in rows[:10]) + "."
                if rows else "No orders are past their approved date right now.")
        data = rows; p = "(as of today)"
    elif tool == "low_stock":
        rows = s["low_stock"]
        text = ("Running low: " + "; ".join(f"{r['name']} ({r['quantity']:g} {r['unit']} left, min {r['min_level']:g})" for r in rows) + "."
                if rows else "All materials are above their minimum levels.")
        data = rows; p = "(as of today)"
    elif tool == "completed_orders":
        text = f"Orders completed {p}: {s['orders_completed']}."
        data = None
    else:
        text = f"Orders and enquiries received {p}: {s['orders_created']}."
        data = s["daily"]
    return {"answer": text, "tool": tool, "tool_label": TOOLS[tool], "period": {"label": p.strip("()"), **s["period"]},
            "mode": mode, "data": data}
