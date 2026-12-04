"""Customer marketplace API: accounts, shop discovery, shop-bound conversations, orders, reviews.

Security model
- Every endpoint (except register/login/public shop browsing) needs a *customer* token.
- Conversations, orders and reviews are always looked up together with the logged-in account id.
- The shop of a conversation comes from the database, never from the request body.
"""
import math
import re
import secrets
import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, UploadFile, File
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func
from sqlalchemy.orm import Session

from ..config import settings
from ..database import get_db
from ..models import (
    Business, Product, CustomerAccount, Customer, Conversation, ConversationMessage, Order,
    OrderSpecification, OrderStatusHistory, Review, UploadedFile, Notification, ShopImage,
)
from ..services.auth import hash_password, verify_password, create_customer_token, current_customer
from ..services import orders as order_svc, files as file_svc
from ..agents.graph import run_turn

router = APIRouter(prefix="/api/customer", tags=["Customer marketplace"])

CUSTOMER_STAGE = {"New Enquiry", "Collecting Requirements", "Awaiting Quotation", "Awaiting Customer Confirmation"}
CLOSED = {"Completed", "Cancelled"}
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


# ---------------------------------------------------------------- schemas
class RegisterIn(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    email: str = Field(max_length=160)
    phone: str | None = Field(default=None, max_length=20)
    password: str = Field(min_length=8, max_length=100)
    city: str | None = Field(default=None, max_length=80)
    pincode: str | None = Field(default=None, max_length=10)

    @field_validator("email")
    @classmethod
    def _email(cls, v):
        v = v.strip().lower()
        if not EMAIL_RE.match(v):
            raise ValueError("Enter a valid email address")
        return v

    @field_validator("phone")
    @classmethod
    def _phone(cls, v):
        if v and not re.fullmatch(r"[+\d][\d\s-]{8,15}", v.strip()):
            raise ValueError("Enter a valid phone number")
        return v.strip() if v else None

    @field_validator("pincode")
    @classmethod
    def _pin(cls, v):
        if v and not re.fullmatch(r"\d{6}", v.strip()):
            raise ValueError("PIN code must be 6 digits")
        return v.strip() if v else None


class LoginIn(BaseModel):
    email: str
    password: str


class ProfileIn(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    phone: str | None = Field(default=None, max_length=20)
    city: str | None = Field(default=None, max_length=80)
    pincode: str | None = Field(default=None, max_length=10)
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)

    _phone = field_validator("phone")(RegisterIn._phone.__func__)
    _pin = field_validator("pincode")(RegisterIn._pin.__func__)


class PasswordIn(BaseModel):
    current_password: str
    new_password: str = Field(min_length=8, max_length=100)


class StartChatIn(BaseModel):
    shop_slug: str = Field(min_length=2, max_length=80)


class MessageIn(BaseModel):
    message: str = Field(min_length=1, max_length=1000)


class ReviewIn(BaseModel):
    rating: int = Field(ge=1, le=5)
    comment: str | None = Field(default=None, max_length=1000)


# ---------------------------------------------------------------- helpers
def _account_view(a: CustomerAccount) -> dict:
    return {"id": a.id, "name": a.name, "email": a.email, "phone": a.phone, "city": a.city, "pincode": a.pincode,
            "latitude": a.latitude, "longitude": a.longitude, "created_at": a.created_at.isoformat()}


def _rating(db: Session, business_id: int) -> dict:
    avg, n = db.query(func.avg(Review.rating), func.count(Review.id)).filter(Review.business_id == business_id).one()
    return {"average": round(avg, 1) if avg else None, "count": n}


def _km(lat1, lon1, lat2, lon2) -> float:
    r = 6371
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = math.radians(lat2 - lat1), math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return round(2 * r * math.asin(math.sqrt(a)), 1)


def _shop_card(db: Session, b: Business, lat=None, lng=None, pincode=None, city=None) -> dict:
    services = [p.name for p in db.query(Product).filter_by(business_id=b.id, active=True).order_by(Product.id)]
    d = {"slug": b.slug, "name": b.name, "description": b.description, "address": b.address, "city": b.city,
         "pincode": b.pincode, "logo_url": b.logo_url, "services": services, "rating": _rating(db, b.id),
         "distance_km": None, "match": None}
    if lat is not None and lng is not None and b.latitude is not None and b.longitude is not None:
        d["distance_km"] = _km(lat, lng, b.latitude, b.longitude)
        d["match"] = "distance"
    elif pincode and b.pincode:
        if b.pincode == pincode:
            d["match"] = "same PIN code"
        elif b.pincode[:3] == pincode[:3]:
            d["match"] = "same postal region"
    elif city and b.city and b.city.strip().lower() == city.strip().lower():
        d["match"] = "same city"
    return d


def _shop(db: Session, slug: str) -> Business:
    from ..services.shops import resolve, ShopNotFound
    try:
        return resolve(db, slug, listed_only=True)[0]
    except ShopNotFound as e:
        raise HTTPException(404, str(e))


def _conversation(db: Session, acc: CustomerAccount, code: str) -> Conversation:
    c = db.query(Conversation).filter_by(code=code, account_id=acc.id).first()  # ownership enforced here
    if not c:
        raise HTTPException(404, "Conversation not found")
    return c


def _shop_customer(db: Session, b: Business, acc: CustomerAccount) -> Customer:
    """The shop's own customer record for this account (keeps each shop's customer list isolated)."""
    cust = db.query(Customer).filter_by(business_id=b.id, account_id=acc.id).first()
    if not cust:
        cust = Customer(business_id=b.id, name=acc.name, contact=acc.phone or acc.email, preferences={}, account_id=acc.id)
        db.add(cust); db.flush()
    return cust


def _new_order(db: Session, conv: Conversation, acc: CustomerAccount) -> Order:
    b = conv.business
    cust = _shop_customer(db, b, acc)
    o = Order(business_id=b.id, customer_id=cust.id, enquiry_ref=order_svc.new_ref("ENQ"),
              customer_token=secrets.token_urlsafe(24), status="New Enquiry", conversation_id=conv.id, channel="marketplace")
    o.spec = OrderSpecification(business_id=b.id, data={})
    db.add(o); db.flush()
    db.add(OrderStatusHistory(business_id=b.id, order_id=o.id, from_status=None, to_status="New Enquiry",
                              changed_by="Customer"))
    order_svc.audit(db, o, b.id, "Customer", "enquiry_created", via="marketplace", conversation=conv.code)
    conv.current_order_id = o.id
    services = ", ".join(p.name for p in db.query(Product).filter_by(business_id=b.id, active=True))
    order_svc.add_message(db, o, "agent", f"Hi {acc.name.split()[0]}! I'm the order assistant for {b.name}. "
                          + (f"We print {services}. " if services else "")
                          + "Tell me what you'd like to print, e.g. \"500 visiting cards by Friday\".", "system")
    return o


def _order_view(db: Session, o: Order, full=False) -> dict:
    d = order_svc.serialize_order(db, o, full=full)
    b = db.get(Business, o.business_id)
    d["shop"] = {"slug": b.slug, "name": b.name}
    conv = db.get(Conversation, o.conversation_id) if o.conversation_id else None
    d["conversation_code"] = conv.code if conv else None
    rv = db.query(Review).filter_by(order_id=o.id).first()
    d["review"] = {"rating": rv.rating, "comment": rv.comment} if rv else None
    d["can_review"] = o.status == "Completed"
    for k in ("customer_contact",):
        d.pop(k, None)
    return d


def _conv_view(db: Session, c: Conversation, with_messages=False) -> dict:
    d = {"code": c.code, "shop": {"slug": c.business.slug, "name": c.business.name, "logo_url": c.business.logo_url},
         "last_message": c.last_message, "last_activity_at": c.last_activity_at.isoformat(),
         "created_at": c.created_at.isoformat(), "current_order": None}
    o = db.get(Order, c.current_order_id) if c.current_order_id else None
    if o:
        d["current_order"] = _order_view(db, o, full=with_messages)
        d["current_order"]["missing_fields"] = _missing(db, o)
        d["can_start_new_order"] = o.status != "New Enquiry"
    if with_messages:
        d["messages"] = [{"role": m.role, "content": m.content, "source": m.source, "order_id": m.order_id,
                          "at": m.created_at.isoformat()}
                         for m in db.query(ConversationMessage).filter_by(conversation_id=c.id).order_by(ConversationMessage.id)]
        d["orders"] = [{"id": x.id, "ref": x.order_code or x.enquiry_ref, "status": x.status, "total": x.total_amount}
                       for x in db.query(Order).filter_by(conversation_id=c.id).order_by(Order.id.desc())]
    return d


def _missing(db: Session, o: Order) -> list[str]:
    spec = o.spec.data if o.spec else {}
    p = db.query(Product).filter_by(business_id=o.business_id, name=spec.get("product")).first()
    return ["product"] if not p else [f for f in p.required_fields if spec.get(f) in (None, "")]


# ---------------------------------------------------------------- auth & profile
@router.post("/auth/register")
def register(body: RegisterIn, db: Session = Depends(get_db)):
    if db.query(CustomerAccount).filter_by(email=body.email).first():
        raise HTTPException(409, "An account with this email already exists. Please log in.")
    acc = CustomerAccount(name=body.name.strip(), email=body.email, phone=body.phone, city=body.city,
                          pincode=body.pincode, password_hash=hash_password(body.password))
    db.add(acc); db.commit()
    return {"token": create_customer_token(acc), "account": _account_view(acc)}


@router.post("/auth/login")
def login(body: LoginIn, db: Session = Depends(get_db)):
    acc = db.query(CustomerAccount).filter_by(email=body.email.strip().lower()).first()
    if not acc or not verify_password(body.password, acc.password_hash):
        raise HTTPException(401, "Wrong email or password")
    return {"token": create_customer_token(acc), "account": _account_view(acc)}


@router.post("/auth/logout")
def logout(acc: CustomerAccount = Depends(current_customer), db: Session = Depends(get_db)):
    acc.token_version += 1  # every token issued before this moment stops working
    db.commit()
    return {"ok": True}


@router.get("/me")
def me(acc: CustomerAccount = Depends(current_customer)):
    return _account_view(acc)


@router.put("/me")
def update_me(body: ProfileIn, acc: CustomerAccount = Depends(current_customer), db: Session = Depends(get_db)):
    for k, v in body.model_dump().items():
        setattr(acc, k, v.strip() if isinstance(v, str) else v)
    db.commit()
    return _account_view(acc)


@router.put("/me/password")
def change_password(body: PasswordIn, acc: CustomerAccount = Depends(current_customer), db: Session = Depends(get_db)):
    if not verify_password(body.current_password, acc.password_hash):
        raise HTTPException(400, "Current password is wrong")
    acc.password_hash = hash_password(body.new_password)
    acc.token_version += 1
    db.commit()
    return {"token": create_customer_token(acc)}


# ---------------------------------------------------------------- shops (public browsing)
@router.get("/shops")
def shops(q: str = "", service: str = "", city: str = "", pincode: str = "",
          lat: float | None = None, lng: float | None = None, db: Session = Depends(get_db)):
    rows = []
    for b in db.query(Business).filter_by(listed=True).order_by(Business.name).all():
        card = _shop_card(db, b, lat, lng, pincode.strip() or None, city.strip() or None)
        if q and q.lower() not in (b.name + " " + (b.description or "")).lower():
            continue
        if service and not any(service.lower() in s.lower() for s in card["services"]):
            continue
        if city and (b.city or "").lower() != city.strip().lower() and card["match"] != "distance":
            continue
        if pincode and card["match"] not in ("same PIN code", "same postal region") and not city:
            continue
        rows.append(card)
    if lat is not None and lng is not None:
        rows.sort(key=lambda r: (r["distance_km"] is None, r["distance_km"] or 0))
    services = sorted({s for r in db.query(Product.name).filter_by(active=True).distinct() for s in r})
    cities = sorted({b.city for b in db.query(Business).filter_by(listed=True) if b.city})
    return {"shops": rows, "services": services, "cities": cities}


@router.get("/shops/{slug}")
def shop_profile(slug: str, db: Session = Depends(get_db)):
    b = _shop(db, slug)
    prods = db.query(Product).filter_by(business_id=b.id, active=True).order_by(Product.id).all()
    reviews = (db.query(Review, CustomerAccount.name).join(CustomerAccount, CustomerAccount.id == Review.account_id)
               .filter(Review.business_id == b.id).order_by(Review.created_at.desc()).limit(50).all())
    return {**_shop_card(db, b), "phone": b.phone, "email": b.email, "opening_hours": b.opening_hours,
            "latitude": b.latitude, "longitude": b.longitude,
            "images": [{"id": i.id, "caption": i.caption, "url": f"/api/public/shop-images/{i.id}"}
                       for i in db.query(ShopImage).filter_by(business_id=b.id).order_by(ShopImage.id)],
            # options only; the shop's rates stay private and are applied by its quotation agent
            "products": [{"name": p.name, "options": p.options} for p in prods],
            "reviews": [{"rating": r.rating, "comment": r.comment, "customer": n.split()[0],
                         "at": r.created_at.isoformat()} for r, n in reviews]}


# ---------------------------------------------------------------- home
@router.get("/home")
def home(acc: CustomerAccount = Depends(current_customer), db: Session = Depends(get_db)):
    recent = (db.query(Conversation).filter(Conversation.account_id == acc.id,
                                            Conversation.last_customer_message_at.isnot(None))
              .order_by(Conversation.last_customer_message_at.desc()).limit(6).all())
    nearby, basis = [], None
    if acc.latitude is not None and acc.longitude is not None:
        basis = "your saved location"
        cards = [_shop_card(db, b, acc.latitude, acc.longitude) for b in db.query(Business).filter_by(listed=True)]
        nearby = sorted([c for c in cards if c["distance_km"] is not None], key=lambda c: c["distance_km"])[:6]
    elif acc.pincode or acc.city:
        basis = f"PIN {acc.pincode}" if acc.pincode else acc.city
        cards = [_shop_card(db, b, pincode=acc.pincode, city=acc.city) for b in db.query(Business).filter_by(listed=True)]
        nearby = [c for c in cards if c["match"]][:6]
    my_orders = db.query(Order).join(Customer, Customer.id == Order.customer_id).filter(Customer.account_id == acc.id)
    return {
        "recent_shops": [{**_conv_view(db, c), "last_contacted_at": c.last_customer_message_at.isoformat()} for c in recent],
        "nearby": nearby, "nearby_basis": basis,
        "counts": {"chats": db.query(Conversation).filter_by(account_id=acc.id).count(),
                   "active_orders": my_orders.filter(Order.status.notin_(list(CLOSED))).count(),
                   "completed_orders": my_orders.filter(Order.status == "Completed").count()},
    }


# ---------------------------------------------------------------- conversations
@router.get("/conversations")
def list_conversations(acc: CustomerAccount = Depends(current_customer), db: Session = Depends(get_db)):
    convs = db.query(Conversation).filter_by(account_id=acc.id).order_by(Conversation.last_activity_at.desc()).all()
    return {"conversations": [_conv_view(db, c) for c in convs]}


@router.post("/conversations")
def start_conversation(body: StartChatIn, acc: CustomerAccount = Depends(current_customer), db: Session = Depends(get_db)):
    """Open (or resume) THE conversation between this customer and this shop."""
    b = _shop(db, body.shop_slug)
    c = db.query(Conversation).filter_by(account_id=acc.id, business_id=b.id).first()
    if not c:
        c = Conversation(code="CHAT-" + uuid.uuid4().hex[:8].upper(), account_id=acc.id, business_id=b.id)
        db.add(c); db.flush()
        _new_order(db, c, acc)
        db.commit()
    return _conv_view(db, c, with_messages=True)


@router.get("/conversations/{code}")
def get_conversation(code: str, acc: CustomerAccount = Depends(current_customer), db: Session = Depends(get_db)):
    return _conv_view(db, _conversation(db, acc, code), with_messages=True)


@router.post("/conversations/{code}/messages")
def send_message(code: str, body: MessageIn, acc: CustomerAccount = Depends(current_customer), db: Session = Depends(get_db)):
    c = _conversation(db, acc, code)
    o = db.get(Order, c.current_order_id) if c.current_order_id else None
    if not o or o.status in CLOSED:
        o = _new_order(db, c, acc)
    if o.business_id != c.business_id:  # defensive: should be impossible
        raise HTTPException(409, "Conversation and order belong to different shops")
    try:
        result = run_turn(db, o, c.business, body.message.strip())  # uses c.business only: its products & prices
    except order_svc.OrderError as e:
        db.rollback()
        raise HTTPException(409, str(e))
    db.refresh(c)
    return {**result, "conversation": _conv_view(db, c, with_messages=True)}


@router.post("/conversations/{code}/new-order")
def new_order(code: str, acc: CustomerAccount = Depends(current_customer), db: Session = Depends(get_db)):
    c = _conversation(db, acc, code)
    o = db.get(Order, c.current_order_id) if c.current_order_id else None
    if o and o.status == "New Enquiry":
        return _conv_view(db, c, with_messages=True)  # already fresh, avoid empty duplicates
    _new_order(db, c, acc)
    db.commit()
    return _conv_view(db, c, with_messages=True)


@router.post("/conversations/{code}/confirm")
def confirm(code: str, acc: CustomerAccount = Depends(current_customer), db: Session = Depends(get_db)):
    c = _conversation(db, acc, code)
    o = db.get(Order, c.current_order_id) if c.current_order_id else None
    if not o:
        raise HTTPException(409, "No order in this conversation")
    try:
        was = o.status
        order_svc.customer_confirm(db, o)
        if was != o.status:
            order_svc.add_message(db, o, "agent", f"Thank you! Your order has been sent to {c.business.name} for approval. "
                                  f"Reference: {o.enquiry_ref}.", "system")
            order_svc.agent_event(db, o, uuid.uuid4().hex[:10], "Order Management Agent",
                                  "Customer confirmed quotation; order queued for owner approval (human checkpoint)")
        db.commit()
    except order_svc.OrderError as e:
        db.rollback()
        raise HTTPException(409, str(e))
    return _conv_view(db, c, with_messages=True)


@router.post("/conversations/{code}/files")
async def upload(code: str, file: UploadFile = File(...), acc: CustomerAccount = Depends(current_customer),
                 db: Session = Depends(get_db)):
    c = _conversation(db, acc, code)
    o = db.get(Order, c.current_order_id) if c.current_order_id else None
    if not o:
        raise HTTPException(409, "Start an order first")
    data = await file.read(settings.MAX_UPLOAD_MB * 1024 * 1024 + 1)
    from ..services import artwork as art_svc
    try:
        f = art_svc.save_version(db, o, file.filename, data, "Customer")
    except art_svc.ArtworkError as e:
        raise HTTPException(400, str(e))
    report = f.report
    db.commit()
    return {"report": report, "conversation": _conv_view(db, c, with_messages=True)}


# ---------------------------------------------------------------- orders & reviews
def _my_orders(db: Session, acc: CustomerAccount):
    return db.query(Order).join(Customer, Customer.id == Order.customer_id).filter(Customer.account_id == acc.id)


@router.get("/orders")
def my_orders(acc: CustomerAccount = Depends(current_customer), db: Session = Depends(get_db)):
    rows = _my_orders(db, acc).order_by(Order.created_at.desc()).all()
    return {"orders": [_order_view(db, o) for o in rows if (o.spec.data or {}).get("product") or o.status != "New Enquiry"]}


@router.get("/orders/{order_id}")
def order_detail(order_id: int, acc: CustomerAccount = Depends(current_customer), db: Session = Depends(get_db)):
    o = _my_orders(db, acc).filter(Order.id == order_id).first()
    if not o:
        raise HTTPException(404, "Order not found")
    d = _order_view(db, o, full=True)
    d["updates"] = [n.message for n in db.query(Notification).filter_by(order_id=o.id, audience="customer")
                    .order_by(Notification.id.desc()).limit(10)]
    from ..services import tracking, invoices as bill
    from ..models import Invoice
    d["tracking"] = tracking.timeline(db, o)
    d["invoice"] = bill.invoice_view(db, db.query(Invoice).filter_by(order_id=o.id).first(), o)
    return d


@router.get("/orders/{order_id}/invoice.pdf")
def my_invoice_pdf(order_id: int, acc: CustomerAccount = Depends(current_customer), db: Session = Depends(get_db)):
    from fastapi.responses import Response
    from ..services import invoices as bill
    from ..models import Invoice
    o = _my_orders(db, acc).filter(Order.id == order_id).first()
    inv = db.query(Invoice).filter_by(order_id=o.id).first() if o else None
    if not inv:
        raise HTTPException(404, "Invoice not found")
    return Response(bill.render_pdf(db, inv, o), media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="{inv.number}.pdf"'})


# ---------------------------------------------------------------- notifications
@router.get("/notifications")
def my_notifications(acc: CustomerAccount = Depends(current_customer), db: Session = Depends(get_db)):
    from ..services.notify import visible, serialize
    from ..models import Business
    rows = [n for n in db.query(Notification).filter_by(audience="customer", account_id=acc.id)
            .order_by(Notification.id.desc()).limit(300) if visible(acc.notification_prefs, n.kind)][:100]
    shops = {b.id: b.name for b in db.query(Business).filter(Business.id.in_({n.business_id for n in rows}))}
    return {"notifications": [{**serialize(n), "shop": shops.get(n.business_id)} for n in rows],
            "unread": sum(1 for n in rows if not n.read)}


@router.post("/notifications/read")
def read_notifications(acc: CustomerAccount = Depends(current_customer), db: Session = Depends(get_db)):
    db.query(Notification).filter_by(audience="customer", account_id=acc.id, read=False).update({"read": True})
    db.commit()
    return {"ok": True}


@router.get("/notification-preferences")
def my_prefs(acc: CustomerAccount = Depends(current_customer)):
    from ..services.notify import KINDS, channel_status
    p = acc.notification_prefs or {}
    return {"kinds": [{"kind": k, "label": v, "enabled": p.get(k, True) is not False} for k, v in KINDS["customer"].items()],
            "channels": channel_status()}


@router.put("/notification-preferences")
def set_my_prefs(body: dict, acc: CustomerAccount = Depends(current_customer), db: Session = Depends(get_db)):
    from ..services.notify import KINDS
    acc.notification_prefs = {k: bool(v) for k, v in body.items() if k in KINDS["customer"]}
    db.commit()
    return my_prefs(acc)


@router.post("/orders/{order_id}/review")
def review(order_id: int, body: ReviewIn, acc: CustomerAccount = Depends(current_customer), db: Session = Depends(get_db)):
    o = _my_orders(db, acc).filter(Order.id == order_id).first()
    if not o:
        raise HTTPException(404, "Order not found")
    if o.status != "Completed":
        raise HTTPException(409, "You can review a shop after your order is completed")
    if db.query(Review).filter_by(order_id=o.id).first():
        raise HTTPException(409, "You already reviewed this order. You can edit your review instead.")
    db.add(Review(business_id=o.business_id, account_id=acc.id, order_id=o.id, rating=body.rating,
                  comment=(body.comment or "").strip() or None))
    db.commit()
    return {"ok": True}


@router.put("/orders/{order_id}/review")
def edit_review(order_id: int, body: ReviewIn, acc: CustomerAccount = Depends(current_customer), db: Session = Depends(get_db)):
    rv = db.query(Review).filter_by(order_id=order_id, account_id=acc.id).first()
    if not rv:
        raise HTTPException(404, "Review not found")
    rv.rating, rv.comment = body.rating, (body.comment or "").strip() or None
    db.commit()
    return {"ok": True}
