"""Invoices and payment history. All money is computed here, never by the AI."""
from datetime import datetime
from sqlalchemy.orm import Session

from ..models import Invoice, PaymentRecord, Payment, Order, Business, Customer
from . import orders as order_svc
from .pdf import SimplePDF


class PaymentError(Exception):
    pass


def _r(x: float) -> float:
    return round(x + 1e-9, 2)


def compute_totals(quote_lines: list, subtotal: float, tax_percent: float, discount: float, delivery: float) -> dict:
    """Discount reduces the taxable amount; delivery is taxed like other charges (GST on supply)."""
    if discount < 0 or delivery < 0:
        raise PaymentError("Discount and delivery charge cannot be negative")
    if discount > subtotal + delivery:
        raise PaymentError("Discount cannot be more than the order value")
    taxable = _r(subtotal - discount + delivery)
    tax = _r(taxable * tax_percent / 100) if tax_percent else 0.0
    return {"taxable": taxable, "tax_amount": tax, "total": _r(taxable + tax)}


def next_number(db: Session, business: Business) -> str:
    year = datetime.now().year
    n = db.query(Invoice).filter(Invoice.business_id == business.id, Invoice.number.like(f"INV-{business.id}-{year}-%")).count() + 1
    num = f"INV-{business.id}-{year}-{n:04d}"
    while db.query(Invoice).filter_by(number=num).first():
        n += 1
        num = f"INV-{business.id}-{year}-{n:04d}"
    return num


def create_invoice(db: Session, order: Order, by: str) -> Invoice:
    """Called when an order is approved. Idempotent: one invoice per order."""
    inv = db.query(Invoice).filter_by(order_id=order.id).first()
    if inv:
        return inv
    b = db.get(Business, order.business_id)
    c = db.get(Customer, order.customer_id)
    v = order.quotation.versions[-1]
    t = compute_totals(v.line_items, v.subtotal, b.tax_percent, 0, 0)
    inv = Invoice(business_id=b.id, order_id=order.id, number=next_number(db, b),
                  shop_snapshot={"name": b.name, "address": ", ".join(x for x in (b.address, b.city, b.pincode) if x),
                                 "phone": b.phone, "email": b.email},
                  customer_snapshot={"name": c.name, "contact": c.contact},
                  line_items=v.line_items, subtotal=v.subtotal, tax_percent=b.tax_percent, tax_amount=t["tax_amount"],
                  total=t["total"])
    db.add(inv); db.flush()
    sync_payment(db, order, inv)
    order_svc.audit(db, order, b.id, by, "invoice_created", number=inv.number, total=inv.total)
    order_svc.notify(db, order, "customer", "payment",
                     f"Invoice {inv.number} for ₹{inv.total:,.2f} is ready. Payment pending.", event_key=f"invoice:{inv.id}")
    return inv


def update_charges(db: Session, order: Order, inv: Invoice, discount: float, delivery: float, notes: str | None, by: str):
    if order.status in ("Completed", "Cancelled"):
        raise PaymentError("Invoices of completed or cancelled orders can't be changed")
    t = compute_totals(inv.line_items, inv.subtotal, inv.tax_percent, discount, delivery)
    paid = net_paid(db, order)
    if t["total"] < paid - 0.01:
        raise PaymentError(f"New total would be less than the ₹{paid:,.2f} already paid. Record a refund first.")
    inv.discount, inv.delivery_charge, inv.tax_amount, inv.total = _r(discount), _r(delivery), t["tax_amount"], t["total"]
    inv.notes = notes
    inv.revision += 1
    sync_payment(db, order, inv)
    order_svc.audit(db, order, order.business_id, by, "invoice_updated", discount=discount, delivery=delivery, total=inv.total)


def net_paid(db: Session, order: Order) -> float:
    return _r(sum(r.amount for r in db.query(PaymentRecord).filter_by(order_id=order.id, verified=True)))


def sync_payment(db: Session, order: Order, inv: Invoice | None = None):
    """Keep the per-order Payment summary in line with the invoice and payment history."""
    inv = inv or db.query(Invoice).filter_by(order_id=order.id).first()
    b = db.get(Business, order.business_id)
    p = order.payment or Payment(business_id=order.business_id, order_id=order.id)
    if not order.payment:
        db.add(p); order.payment = p
    amount = inv.total if inv else (order.total_amount or 0)
    p.amount = amount
    p.advance_amount = _r(amount * b.advance_percent / 100)
    recs = db.query(PaymentRecord).filter_by(order_id=order.id, verified=True).all()
    paid = _r(sum(r.amount for r in recs))
    refunded = any(r.amount < 0 for r in recs)
    p.paid_amount = paid
    if refunded and paid <= 0.009:
        p.status = "Refunded"
    elif paid >= amount - 0.009 and amount > 0:
        p.status = "Paid"
    elif paid > 0:
        p.status = "Partially Paid"
    else:
        p.status = "Pending"
    return p


def record_payment(db: Session, order: Order, amount: float, kind: str, method: str, reference: str | None,
                   note: str | None, by: str) -> PaymentRecord:
    if amount <= 0:
        raise PaymentError("Amount must be more than zero")
    inv = db.query(Invoice).filter_by(order_id=order.id).first()
    total = inv.total if inv else (order.total_amount or 0)
    paid = net_paid(db, order)
    if kind == "refund":
        if amount > paid + 0.009:
            raise PaymentError(f"Refund can't exceed the ₹{paid:,.2f} received")
        signed = -amount
    else:
        if paid + amount > total + 0.009:
            raise PaymentError(f"That's more than the balance due (₹{total - paid:,.2f})")
        signed = amount
    rec = PaymentRecord(business_id=order.business_id, order_id=order.id, amount=_r(signed), kind=kind, method=method,
                        reference=reference, note=note, recorded_by=by, provider="manual", verified=True)
    db.add(rec); db.flush()
    p = sync_payment(db, order, inv)
    order_svc.audit(db, order, order.business_id, by, "payment_recorded", kind=kind, amount=signed, method=method)
    word = "Refund of" if kind == "refund" else "Payment of"
    order_svc.notify(db, order, "customer", "payment",
                     f"{word} ₹{amount:,.2f} recorded for {order.order_code or order.enquiry_ref}. Status: {p.status}.",
                     event_key=f"payrec:{rec.id}")
    order_svc.notify(db, order, "owner", "payment",
                     f"{word} ₹{amount:,.2f} recorded by {by} on {order.order_code or order.enquiry_ref} ({p.status})",
                     event_key=f"payrec-owner:{rec.id}")
    return rec


def history(db: Session, order: Order) -> list[dict]:
    return [{"id": r.id, "amount": r.amount, "kind": r.kind, "method": r.method, "reference": r.reference,
             "note": r.note, "by": r.recorded_by, "at": r.created_at.isoformat(), "provider": r.provider}
            for r in db.query(PaymentRecord).filter_by(order_id=order.id).order_by(PaymentRecord.id)]


def invoice_view(db: Session, inv: Invoice | None, order: Order) -> dict | None:
    if not inv:
        return None
    p = order.payment
    return {"number": inv.number, "issued_at": inv.issued_at.isoformat(), "revision": inv.revision,
            "shop": inv.shop_snapshot, "customer": inv.customer_snapshot, "line_items": inv.line_items,
            "subtotal": inv.subtotal, "discount": inv.discount, "delivery_charge": inv.delivery_charge,
            "tax_percent": inv.tax_percent, "tax_amount": inv.tax_amount, "total": inv.total, "notes": inv.notes,
            "paid": p.paid_amount if p else 0, "balance": _r(inv.total - (p.paid_amount if p else 0)),
            "status": p.status if p else "Pending", "payments": history(db, order)}


def render_pdf(db: Session, inv: Invoice, order: Order) -> bytes:
    d = invoice_view(db, inv, order)
    pdf = SimplePDF()
    W, L, R = pdf.W, 50, pdf.W - 50
    y = pdf.H - 60
    pdf.text(L, y, d["shop"]["name"], 18, True, (0.26, 0.22, 0.79))
    pdf.text(R, y, "INVOICE", 18, True, align="right")
    y -= 16
    for line in filter(None, [d["shop"].get("address"), d["shop"].get("phone"), d["shop"].get("email")]):
        pdf.text(L, y, line, 9, color=(0.4, 0.4, 0.45)); y -= 12
    yy = pdf.H - 76
    for lab, val in (("Invoice no.", d["number"]), ("Date", inv.issued_at.strftime("%d %b %Y")),
                     ("Order", order.order_code or order.enquiry_ref), ("Revision", str(d["revision"]))):
        pdf.text(R - 110, yy, lab, 9, color=(0.4, 0.4, 0.45)); pdf.text(R, yy, val, 9, True, align="right"); yy -= 12
    y = min(y, yy) - 16
    pdf.text(L, y, "Bill to", 9, True, (0.4, 0.4, 0.45)); y -= 13
    pdf.text(L, y, d["customer"]["name"], 11, True); y -= 12
    pdf.text(L, y, d["customer"].get("contact") or "", 9); y -= 22
    spec = order.spec.data or {}
    pdf.text(L, y, f"{spec.get('quantity', '')} {spec.get('product', '')} - " +
             ", ".join(str(spec[k]) for k in ("size", "paper_gsm", "color", "sides", "finishing", "folding") if spec.get(k)), 9)
    y -= 18
    pdf.rect(L, y - 6, R - L, 20)
    pdf.text(L + 6, y, "Description", 9, True); pdf.text(R - 6, y, "Amount (Rs.)", 9, True, align="right"); y -= 22
    rows = [(i["label"] + (f"  ({i['basis']})" if i.get("basis") and i["basis"] != "flat" else ""), i["amount"]) for i in d["line_items"]]
    if d["delivery_charge"]:
        rows.append(("Delivery charge", d["delivery_charge"]))
    if d["discount"]:
        rows.append(("Additional discount", -d["discount"]))
    for label, amt in rows:
        if y < 120:
            pdf.add_page(); y = pdf.H - 60
        pdf.text(L + 6, y, label[:85], 9); pdf.text(R - 6, y, f"{amt:,.2f}", 9, align="right")
        pdf.line(L, y - 6, R, y - 6, gray=0.9); y -= 18
    y -= 4
    totals = [("Subtotal", d["subtotal"] - d["discount"] + d["delivery_charge"])]
    if d["tax_percent"]:
        totals.append((f"GST ({d['tax_percent']:g}%)", d["tax_amount"]))
    totals += [("Total", d["total"]), ("Paid", d["paid"]), ("Balance due", d["balance"])]
    for label, amt in totals:
        bold = label in ("Total", "Balance due")
        pdf.text(R - 170, y, label, 10 if bold else 9, bold); pdf.text(R - 6, y, f"{amt:,.2f}", 10 if bold else 9, bold, align="right"); y -= 16
    y -= 8
    pdf.text(L, y, f"Payment status: {d['status']}", 10, True); y -= 18
    if d["payments"]:
        pdf.text(L, y, "Payment history", 9, True); y -= 14
        for p in d["payments"]:
            pdf.text(L, y, f"{p['at'][:10]}  {p['kind'].title()}  {p['method']}  Rs. {p['amount']:,.2f}  (recorded by {p['by']})", 8); y -= 12
    if d["notes"]:
        y -= 6; pdf.text(L, y, f"Notes: {d['notes'][:110]}", 8)
    pdf.text(L, 40, "Generated by PrintFlow AI. Amounts calculated from the shop's configured price list.", 7, color=(0.5, 0.5, 0.55))
    return pdf.output()
