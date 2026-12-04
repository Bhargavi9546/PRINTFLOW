"""Customer-facing API: start enquiry, chat with the agent, confirm quote, upload files, track."""
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form, Request
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session
import re
from datetime import date
import uuid

from ..config import settings
from ..database import get_db
from ..models import Business, Order, Product, ConversationMessage, Notification, UploadedFile
from ..services import orders as order_svc, files as file_svc
from ..agents.graph import run_turn

router = APIRouter(prefix="/api/public", tags=["Customer"])

SCENARIOS = [
    {"title": "Visiting cards (main demo)", "messages": [
        "Hi, I need 500 visiting cards by tomorrow.", "Standard", "300 GSM", "Full colour, double sided",
        "Matte lamination", "I have my own design file", "confirm"]},
    {"title": "Brochures — inventory shortage", "messages": [
        "I need 1000 A4 tri-fold brochures on 170 gsm, full colour, I have the design, needed in 10 days", "confirm"]},
    {"title": "Flyers — deadline conflict", "messages": [
        "5000 A5 flyers on 130 gsm, full colour double sided, by tomorrow. I have my own design.", "confirm"]},
]


class StartIn(BaseModel):
    business_slug: str = "sri-lakshmi-printers"
    channel: str = Field(default="web_chat", pattern="^(web_chat|qr)$")
    name: str = Field(min_length=2, max_length=80)
    contact: str = Field(min_length=5, max_length=120)

    @field_validator("contact")
    @classmethod
    def valid_contact(cls, v):
        v = v.strip()
        if not (re.fullmatch(r"[+\d][\d\s-]{8,15}", v) or re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", v)):
            raise ValueError("Enter a valid phone number or email")
        return v


class MessageIn(BaseModel):
    token: str
    message: str = Field(min_length=1, max_length=1000)


class TokenIn(BaseModel):
    token: str


def _business(db: Session, slug: str) -> Business:
    from ..services.shops import resolve, ShopNotFound
    try:
        return resolve(db, slug)[0]  # old links forward only while the owner keeps them active
    except ShopNotFound as e:
        raise HTTPException(404, str(e))


def _order_for_customer(db: Session, ref: str, token: str) -> Order:
    o = db.query(Order).filter_by(enquiry_ref=ref).first()
    if not o or not token or o.customer_token != token:
        raise HTTPException(404, "Enquiry not found")
    return o


def _customer_view(db: Session, o: Order) -> dict:
    data = order_svc.serialize_order(db, o, full=True)
    data["messages"] = [{"role": m.role, "content": m.content, "source": m.source, "at": m.created_at.isoformat()}
                        for m in db.query(ConversationMessage).filter_by(order_id=o.id).order_by(ConversationMessage.id)]
    data["notifications"] = [{"message": n.message, "kind": n.kind, "at": n.created_at.isoformat()}
                             for n in db.query(Notification).filter_by(order_id=o.id, audience="customer").order_by(Notification.id.desc()).limit(20)]
    data["missing_fields"] = _missing(db, o)
    return data


def _missing(db: Session, o: Order) -> list[str]:
    spec = o.spec.data if o.spec else {}
    p = db.query(Product).filter_by(business_id=o.business_id, name=spec.get("product")).first()
    if not p:
        return ["product"]
    return [f for f in p.required_fields if spec.get(f) in (None, "")]


@router.get("/mode")
def mode():
    return {"mode": "ai" if settings.ai_enabled else "demo", "model": settings.GEMINI_MODEL if settings.ai_enabled else None,
            "label": f"AI Mode ({settings.GEMINI_MODEL})" if settings.ai_enabled else "Demo Mode (rule-based, no LLM)"}


@router.get("/business/{slug}")
def business_info(slug: str, src: str | None = None, db: Session = Depends(get_db)):
    """Public shop page data. Only public profile fields: no prices, stock, staff or owner details."""
    from ..services.shops import resolve, ShopNotFound
    from ..models import Review, ShopImage, CustomerAccount
    from sqlalchemy import func
    try:
        b, via_alias = resolve(db, slug)
    except ShopNotFound as e:
        raise HTTPException(404, str(e))
    if src == "qr":
        b.qr_scan_count = (b.qr_scan_count or 0) + 1
        db.commit()
    prods = db.query(Product).filter_by(business_id=b.id, active=True).order_by(Product.id).all()
    avg, n = db.query(func.avg(Review.rating), func.count(Review.id)).filter(Review.business_id == b.id).one()
    reviews = (db.query(Review, CustomerAccount.name).join(CustomerAccount, CustomerAccount.id == Review.account_id)
               .filter(Review.business_id == b.id).order_by(Review.created_at.desc()).limit(10).all())
    return {"name": b.name, "slug": b.slug, "redirected_from": slug if via_alias else None,
            "description": b.description, "address": b.address, "city": b.city, "pincode": b.pincode,
            "phone": b.phone, "email": b.email, "opening_hours": b.opening_hours, "logo_url": b.logo_url,
            "latitude": b.latitude, "longitude": b.longitude,
            "products": [{"name": p.name, "options": p.options, "fields": p.required_fields} for p in prods],
            "images": [{"id": i.id, "caption": i.caption, "url": f"/api/public/shop-images/{i.id}"}
                       for i in db.query(ShopImage).filter_by(business_id=b.id).order_by(ShopImage.id)],
            "rating": {"average": round(avg, 1) if avg else None, "count": n},
            "reviews": [{"rating": r.rating, "comment": r.comment, "customer": nm.split()[0], "at": r.created_at.isoformat()}
                        for r, nm in reviews],
            "scenarios": SCENARIOS if b.slug == "sri-lakshmi-printers" else [], **mode()}


@router.post("/enquiries")
def start(body: StartIn, db: Session = Depends(get_db)):
    b = _business(db, body.business_slug)
    o = order_svc.create_enquiry(db, b, body.name.strip(), body.contact, channel=body.channel)
    greet = (f"Hi {body.name.split()[0]}! I'm the PrintFlow order assistant for {b.name}. "
             "Tell me what you'd like to print — for example \"500 visiting cards by Friday\".")
    order_svc.add_message(db, o, "agent", greet, "system")
    db.commit()
    return {"enquiry_ref": o.enquiry_ref, "token": o.customer_token, "order": _customer_view(db, o)}


class OrderFormIn(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    mobile: str = Field(min_length=10, max_length=16)
    email: str | None = Field(default=None, max_length=160)
    product: str = Field(min_length=2, max_length=80)
    quantity: int = Field(gt=0, le=1_000_000)
    size: str | None = None
    paper_gsm: int | None = None
    color: str | None = None
    sides: str | None = None
    finishing: str | None = None
    folding: str | None = None
    design: str | None = None
    needed_by: date
    fulfilment: str = Field(default="pickup", pattern="^(pickup|delivery)$")
    delivery_address: str | None = Field(default=None, max_length=400)
    notes: str | None = Field(default=None, max_length=1000)
    channel: str = Field(default="web_form", pattern="^(web_form|qr)$")

    @field_validator("mobile")
    @classmethod
    def _mobile(cls, v):
        digits = re.sub(r"\D", "", v)
        if not (10 <= len(digits) <= 13):
            raise ValueError("Enter a valid mobile number")
        return v.strip()

    @field_validator("email")
    @classmethod
    def _email(cls, v):
        if v and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", v.strip()):
            raise ValueError("Enter a valid email address")
        return v.strip().lower() if v else None


@router.post("/shops/{slug}/requests")
def submit_order_form(slug: str, body: OrderFormIn, db: Session = Depends(get_db)):
    """Guest quotation request from the shop page / QR code. The shop comes from the URL (validated server side),
    every option is checked against THIS shop's configured products, then the normal agent workflow runs."""
    b = _business(db, slug)
    prod = db.query(Product).filter_by(business_id=b.id, name=body.product, active=True).first()
    if not prod:
        raise HTTPException(400, f"{b.name} doesn't offer '{body.product}'")
    if body.needed_by < date.today():
        raise HTTPException(400, "The needed-by date can't be in the past")
    if body.fulfilment == "delivery" and not (body.delivery_address or "").strip():
        raise HTTPException(400, "Please enter the delivery address")
    spec = {"product": prod.name, "quantity": body.quantity, "requested_deadline": body.needed_by.isoformat(),
            "deadline": body.needed_by.strftime("%d %b %Y")}
    opts = prod.options or {}
    for f in ("size", "paper_gsm", "color", "sides", "finishing", "folding", "design"):
        v = getattr(body, f)
        if v in (None, "", "not_sure"):
            continue  # left empty: the agent will ask about it in the chat
        if f not in prod.required_fields:
            continue  # not used by this product: ignored, never stored
        allowed = opts.get(f) or []
        if f == "paper_gsm":
            if int(v) not in [int(x) for x in allowed]:
                raise HTTPException(400, f"{v} GSM is not offered for {prod.name}")
        elif v not in allowed:
            raise HTTPException(400, f"'{v}' is not a valid {f.replace('_', ' ')} for {prod.name}")
        spec[f] = v
    o = order_svc.create_enquiry(db, b, body.name.strip(), body.mobile, channel=body.channel)
    o.customer.email = body.email or o.customer.email
    o.fulfilment = body.fulfilment
    o.delivery_address = (body.delivery_address or "").strip() or None if body.fulfilment == "delivery" else None
    o.customer_notes = (body.notes or "").strip() or None
    order_svc.add_message(db, o, "agent", f"Hi {body.name.split()[0]}! Thanks for your request to {b.name}. "
                          "I'm checking your details now.", "system")
    summary = (f"Order form: {body.quantity} {prod.name}, " + ", ".join(f"{k.replace('_', ' ')}: {v}" for k, v in spec.items()
               if k not in ("product", "quantity", "requested_deadline")) + f", {body.fulfilment}"
               + (f". Notes: {o.customer_notes}" if o.customer_notes else ""))
    try:
        result = run_turn(db, o, b, summary, structured=spec)
    except order_svc.OrderError as e:
        db.rollback()
        raise HTTPException(409, str(e))
    db.refresh(o)
    return {"enquiry_ref": o.enquiry_ref, "token": o.customer_token, "reply": result["reply"],
            "order": _customer_view(db, o)}


@router.get("/enquiries/{ref}")
def get_enquiry(ref: str, token: str, db: Session = Depends(get_db)):
    return _customer_view(db, _order_for_customer(db, ref, token))


@router.post("/enquiries/{ref}/messages")
def send_message(ref: str, body: MessageIn, db: Session = Depends(get_db)):
    o = _order_for_customer(db, ref, body.token)
    b = db.get(Business, o.business_id)
    try:
        result = run_turn(db, o, b, body.message.strip())
    except order_svc.OrderError as e:
        db.rollback()
        raise HTTPException(409, str(e))
    except Exception:
        db.rollback()
        raise
    db.refresh(o)
    return {**result, "order": _customer_view(db, o)}


@router.post("/enquiries/{ref}/confirm")
def confirm(ref: str, body: TokenIn, db: Session = Depends(get_db)):
    o = _order_for_customer(db, ref, body.token)
    try:
        was = o.status
        order_svc.customer_confirm(db, o)
        if was != o.status:
            order_svc.add_message(db, o, "agent", "Thank you! Your order has been sent to the shop owner for approval. "
                                  f"Your reference is {o.enquiry_ref}.", "system")
            order_svc.agent_event(db, o, uuid.uuid4().hex[:10], "Order Management Agent",
                                  "Customer confirmed quotation; order queued for owner approval (human checkpoint)"
                                  + (f" — possible duplicate of {o.duplicate_of}" if o.duplicate_of else ""))
        db.commit()
    except order_svc.OrderError as e:
        db.rollback()
        raise HTTPException(409, str(e))
    return _customer_view(db, o)


@router.post("/enquiries/{ref}/files")
async def upload(ref: str, token: str = Form(...), file: UploadFile = File(...), db: Session = Depends(get_db)):
    o = _order_for_customer(db, ref, token)
    data = await file.read(settings.MAX_UPLOAD_MB * 1024 * 1024 + 1)
    from ..services import artwork as art_svc
    try:
        f = art_svc.save_version(db, o, file.filename, data, "Customer")
    except art_svc.ArtworkError as e:
        raise HTTPException(400, str(e))
    report = f.report
    db.commit()
    return {"file": f.original_name, "report": report, "order": _customer_view(db, o)}


_FAILED: dict[str, list[float]] = {}
MAX_FAILS, WINDOW = 5, 15 * 60


def _digits(x: str) -> str:
    return re.sub(r"\D", "", x or "")[-10:]


@router.get("/track/{code}")
def track(code: str, request: Request, token: str | None = None, phone: str | None = None, db: Session = Depends(get_db)):
    """Secure guest tracking: needs the private link token OR the mobile number used on the order.
    Knowing an order ID alone reveals nothing. Repeated wrong attempts are blocked for 15 minutes."""
    import time, hmac
    from ..models import OrderStatusHistory
    from ..services import tracking
    code = code.strip().upper()
    key = f"{request.client.host if request.client else '?'}:{code}"
    now = time.time()
    fails = [t for t in _FAILED.get(key, []) if now - t < WINDOW]
    if len(fails) >= MAX_FAILS:
        raise HTTPException(429, "Too many attempts. Please try again in 15 minutes.")
    o = db.query(Order).filter((Order.order_code == code) | (Order.enquiry_ref == code)).first()
    ok = False
    if o and token:
        ok = hmac.compare_digest(o.customer_token, token)
    elif o and phone and len(_digits(phone)) == 10:
        ok = hmac.compare_digest(_digits(o.customer.contact), _digits(phone))
    if not ok:
        _FAILED[key] = fails + [now]
        raise HTTPException(404, "No order found with those details. Check the order ID and the mobile number you used.")
    _FAILED.pop(key, None)
    spec = o.spec.data or {}
    b = db.get(Business, o.business_id)
    q = o.quotation.versions[-1] if o.quotation and o.quotation.versions else None
    return {
        "code": o.order_code or o.enquiry_ref, "enquiry_ref": o.enquiry_ref, "shop": {"name": b.name, "slug": b.slug},
        "status": o.status, "progress": o.progress,
        "product": spec.get("product"), "quantity": spec.get("quantity"),
        "customer_first_name": o.customer.name.split()[0],
        "requested_deadline": order_svc.iso(o.requested_deadline),
        "estimated_deadline": order_svc.iso(o.estimated_deadline),
        "approved_deadline": order_svc.iso(o.approved_deadline),
        "quotation": {"total": q.total, "version": q.version, "final": bool(o.order_code)} if q else None,
        "tracking": tracking.timeline(db, o),
        "updates": [n.message for n in db.query(Notification).filter_by(order_id=o.id, audience="customer")
                    .order_by(Notification.id.desc()).limit(10)],
    }
