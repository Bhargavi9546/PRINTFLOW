"""SQLAlchemy models. Every business record carries business_id for multi-tenant isolation."""
from datetime import datetime, date
from sqlalchemy import (
    String, Integer, Float, Boolean, DateTime, Date, ForeignKey, JSON, Text, UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship, validates

from .database import Base


def now() -> datetime:
    return datetime.now()


# Order statuses (single source of truth)
STATUSES = [
    "New Enquiry", "Collecting Requirements", "Awaiting Quotation",
    "Awaiting Customer Confirmation", "Awaiting Owner Approval", "Design Pending",
    "Approved for Production", "In Production", "Quality Check",
    "Ready for Collection", "Dispatched", "Delivered", "Completed", "Cancelled",
]
ROLES = ["owner", "manager", "order_staff", "production"]
PAYMENT_STATUSES = ["Pending", "Partially Paid", "Paid", "Refunded"]
ACTIVE_PRODUCTION = ["Design Pending", "Approved for Production", "In Production", "Quality Check"]


class Business(Base):
    __tablename__ = "businesses"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    slug: Mapped[str] = mapped_column(String(80), unique=True)
    tax_percent: Mapped[float] = mapped_column(Float, default=18.0)
    daily_capacity_minutes: Mapped[int] = mapped_column(Integer, default=480)
    working_days: Mapped[str] = mapped_column(String(20), default="0,1,2,3,4,5")  # Mon..Sat
    restock_lead_days: Mapped[int] = mapped_column(Integer, default=2)
    advance_percent: Mapped[float] = mapped_column(Float, default=50.0)
    # Public shop profile (shown in the customer marketplace). Empty = not provided by the owner.
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    address: Mapped[str | None] = mapped_column(String(250), nullable=True)
    city: Mapped[str | None] = mapped_column(String(80), nullable=True)
    pincode: Mapped[str | None] = mapped_column(String(10), nullable=True)
    phone: Mapped[str | None] = mapped_column(String(30), nullable=True)
    email: Mapped[str | None] = mapped_column(String(120), nullable=True)
    opening_hours: Mapped[str | None] = mapped_column(String(200), nullable=True)
    latitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    longitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    logo_url: Mapped[str | None] = mapped_column(String(300), nullable=True)
    listed: Mapped[bool] = mapped_column(Boolean, default=True)
    qr_scan_count: Mapped[int] = mapped_column(Integer, default=0)  # public page opened with ?src=qr


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    business_id: Mapped[int] = mapped_column(ForeignKey("businesses.id"))
    username: Mapped[str] = mapped_column(String(60), unique=True)
    full_name: Mapped[str] = mapped_column(String(120))
    password_hash: Mapped[str] = mapped_column(String(256))
    role: Mapped[str] = mapped_column(String(20), default="owner")  # owner | manager | order_staff | production
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    email: Mapped[str | None] = mapped_column(String(160), nullable=True)
    notification_prefs: Mapped[dict] = mapped_column(JSON, default=dict)  # {kind: False} = muted


class Customer(Base):
    __tablename__ = "customers"
    id: Mapped[int] = mapped_column(primary_key=True)
    business_id: Mapped[int] = mapped_column(ForeignKey("businesses.id"))
    name: Mapped[str] = mapped_column(String(120))
    contact: Mapped[str] = mapped_column(String(120))
    preferences: Mapped[dict] = mapped_column(JSON, default=dict)
    account_id: Mapped[int | None] = mapped_column(ForeignKey("customer_accounts.id"), nullable=True)
    email: Mapped[str | None] = mapped_column(String(160), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class Product(Base):
    __tablename__ = "products"
    id: Mapped[int] = mapped_column(primary_key=True)
    business_id: Mapped[int] = mapped_column(ForeignKey("businesses.id"))
    name: Mapped[str] = mapped_column(String(80))
    slug: Mapped[str] = mapped_column(String(60))
    keywords: Mapped[list] = mapped_column(JSON, default=list)
    # Which fields must be collected, and the allowed options for each
    required_fields: Mapped[list] = mapped_column(JSON, default=list)
    options: Mapped[dict] = mapped_column(JSON, default=dict)
    units_per_sheet: Mapped[float] = mapped_column(Float, default=1.0)  # imposition on a press sheet
    setup_minutes: Mapped[int] = mapped_column(Integer, default=30)
    minutes_per_100: Mapped[float] = mapped_column(Float, default=6.0)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    rules: Mapped[list["PricingRule"]] = relationship(back_populates="product", cascade="all, delete-orphan")
    __table_args__ = (UniqueConstraint("business_id", "slug"),)


class PricingRule(Base):
    __tablename__ = "pricing_rules"
    id: Mapped[int] = mapped_column(primary_key=True)
    business_id: Mapped[int] = mapped_column(ForeignKey("businesses.id"))
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"))
    key: Mapped[str] = mapped_column(String(60))
    label: Mapped[str] = mapped_column(String(120))
    category: Mapped[str] = mapped_column(String(30))  # printing|material|finishing|design|urgent|discount
    value: Mapped[float] = mapped_column(Float)
    product: Mapped[Product] = relationship(back_populates="rules")
    __table_args__ = (UniqueConstraint("product_id", "key"),)


class Order(Base):
    __tablename__ = "orders"
    id: Mapped[int] = mapped_column(primary_key=True)
    business_id: Mapped[int] = mapped_column(ForeignKey("businesses.id"))
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id"))
    enquiry_ref: Mapped[str] = mapped_column(String(30), unique=True)
    order_code: Mapped[str | None] = mapped_column(String(30), unique=True, nullable=True)
    customer_token: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(40), default="New Enquiry")
    pending_field: Mapped[str | None] = mapped_column(String(40), nullable=True)
    requested_deadline: Mapped[date | None] = mapped_column(Date, nullable=True)
    estimated_deadline: Mapped[date | None] = mapped_column(Date, nullable=True)
    approved_deadline: Mapped[date | None] = mapped_column(Date, nullable=True)
    total_amount: Mapped[float | None] = mapped_column(Float, nullable=True)
    feasibility: Mapped[dict] = mapped_column(JSON, default=dict)  # latest inventory+schedule result
    duplicate_of: Mapped[str | None] = mapped_column(String(30), nullable=True)
    progress: Mapped[int] = mapped_column(Integer, default=0)
    owner_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    stock_deducted: Mapped[bool] = mapped_column(Boolean, default=False)
    conversation_id: Mapped[int | None] = mapped_column(ForeignKey("conversations.id"), nullable=True)
    fulfilment: Mapped[str] = mapped_column(String(20), default="pickup")  # pickup | delivery
    channel: Mapped[str] = mapped_column(String(20), default="web_chat")  # qr | web_form | web_chat | marketplace
    delivery_address: Mapped[str | None] = mapped_column(Text, nullable=True)
    customer_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    priority: Mapped[str] = mapped_column(String(10), default="normal")    # normal | urgent
    needs_attention: Mapped[bool] = mapped_column(Boolean, default=False)
    attention_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=now, onupdate=now)

    customer: Mapped[Customer] = relationship()
    spec: Mapped["OrderSpecification"] = relationship(back_populates="order", uselist=False, cascade="all, delete-orphan")
    quotation: Mapped["Quotation"] = relationship(back_populates="order", uselist=False, cascade="all, delete-orphan")
    payment: Mapped["Payment"] = relationship(back_populates="order", uselist=False, cascade="all, delete-orphan")


class OrderSpecification(Base):
    __tablename__ = "order_specifications"
    id: Mapped[int] = mapped_column(primary_key=True)
    business_id: Mapped[int] = mapped_column(ForeignKey("businesses.id"))
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id"), unique=True)
    data: Mapped[dict] = mapped_column(JSON, default=dict)  # product, quantity, size, paper_gsm ...
    order: Mapped[Order] = relationship(back_populates="spec")


class Quotation(Base):
    __tablename__ = "quotations"
    id: Mapped[int] = mapped_column(primary_key=True)
    business_id: Mapped[int] = mapped_column(ForeignKey("businesses.id"))
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id"), unique=True)
    current_version: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(30), default="Draft")  # Draft|Sent|Confirmed|Revised|Approved
    order: Mapped[Order] = relationship(back_populates="quotation")
    versions: Mapped[list["QuotationVersion"]] = relationship(
        back_populates="quotation", cascade="all, delete-orphan", order_by="QuotationVersion.version"
    )


class QuotationVersion(Base):
    __tablename__ = "quotation_versions"
    id: Mapped[int] = mapped_column(primary_key=True)
    business_id: Mapped[int] = mapped_column(ForeignKey("businesses.id"))
    quotation_id: Mapped[int] = mapped_column(ForeignKey("quotations.id"))
    version: Mapped[int] = mapped_column(Integer)
    spec_snapshot: Mapped[dict] = mapped_column(JSON)
    line_items: Mapped[list] = mapped_column(JSON)
    breakdown: Mapped[dict] = mapped_column(JSON)  # printing/material/finishing/design/urgent/discount
    subtotal: Mapped[float] = mapped_column(Float)
    tax_percent: Mapped[float] = mapped_column(Float)
    tax_amount: Mapped[float] = mapped_column(Float)
    total: Mapped[float] = mapped_column(Float)
    reason: Mapped[str] = mapped_column(String(200), default="Initial quotation")
    created_by: Mapped[str] = mapped_column(String(60), default="Quotation Agent")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    quotation: Mapped[Quotation] = relationship(back_populates="versions")


class InventoryItem(Base):
    __tablename__ = "inventory"
    id: Mapped[int] = mapped_column(primary_key=True)
    business_id: Mapped[int] = mapped_column(ForeignKey("businesses.id"))
    name: Mapped[str] = mapped_column(String(120))
    material_type: Mapped[str] = mapped_column(String(30))  # paper|ink|lamination|finishing
    specification: Mapped[str] = mapped_column(String(80), default="")
    gsm: Mapped[int | None] = mapped_column(Integer, nullable=True)
    match_key: Mapped[str] = mapped_column(String(60), default="")  # e.g. paper:300, lamination:matte, ink:color
    quantity: Mapped[float] = mapped_column(Float, default=0)
    unit: Mapped[str] = mapped_column(String(20), default="sheets")
    min_level: Mapped[float] = mapped_column(Float, default=0)
    supplier_id: Mapped[int | None] = mapped_column(ForeignKey("suppliers.id"), nullable=True)
    unit_cost: Mapped[float | None] = mapped_column(Float, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=now, onupdate=now)


class ProductionSlot(Base):
    """Production schedule: minutes booked per order per day."""
    __tablename__ = "production_slots"
    id: Mapped[int] = mapped_column(primary_key=True)
    business_id: Mapped[int] = mapped_column(ForeignKey("businesses.id"))
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id"))
    day: Mapped[date] = mapped_column(Date)
    minutes: Mapped[float] = mapped_column(Float)
    # Production task fields (each slot is one schedulable task)
    stage: Mapped[str] = mapped_column(String(40), default="Printing")
    status: Mapped[str] = mapped_column(String(20), default="Scheduled")  # Scheduled | In Progress | Done
    machine_id: Mapped[int | None] = mapped_column(ForeignKey("machines.id"), nullable=True)
    assignee_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class UploadedFile(Base):
    __tablename__ = "uploaded_files"
    id: Mapped[int] = mapped_column(primary_key=True)
    business_id: Mapped[int] = mapped_column(ForeignKey("businesses.id"))
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id"))
    original_name: Mapped[str] = mapped_column(String(200))
    stored_name: Mapped[str] = mapped_column(String(200))
    file_type: Mapped[str] = mapped_column(String(10))
    size_bytes: Mapped[int] = mapped_column(Integer)
    report: Mapped[dict] = mapped_column(JSON, default=dict)
    version: Mapped[int] = mapped_column(Integer, default=1)
    superseded: Mapped[bool] = mapped_column(Boolean, default=False)
    review_status: Mapped[str] = mapped_column(String(30), default="Pending review")  # | Approved | Changes requested
    review_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    reviewed_by: Mapped[str | None] = mapped_column(String(100), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class Payment(Base):
    __tablename__ = "payments"
    id: Mapped[int] = mapped_column(primary_key=True)
    business_id: Mapped[int] = mapped_column(ForeignKey("businesses.id"))
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id"), unique=True)
    amount: Mapped[float] = mapped_column(Float, default=0)
    advance_amount: Mapped[float] = mapped_column(Float, default=0)
    paid_amount: Mapped[float] = mapped_column(Float, default=0)
    status: Mapped[str] = mapped_column(String(20), default="Pending")  # Pending|Partially Paid|Paid|Refunded
    method: Mapped[str | None] = mapped_column(String(30), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=now, onupdate=now)
    order: Mapped[Order] = relationship(back_populates="payment")


class OrderStatusHistory(Base):
    __tablename__ = "order_status_history"
    id: Mapped[int] = mapped_column(primary_key=True)
    business_id: Mapped[int] = mapped_column(ForeignKey("businesses.id"))
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id"))
    from_status: Mapped[str | None] = mapped_column(String(40), nullable=True)
    to_status: Mapped[str] = mapped_column(String(40))
    changed_by: Mapped[str] = mapped_column(String(60))
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class ApprovalRecord(Base):
    __tablename__ = "approval_records"
    id: Mapped[int] = mapped_column(primary_key=True)
    business_id: Mapped[int] = mapped_column(ForeignKey("businesses.id"))
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id"))
    decision: Mapped[str] = mapped_column(String(30))  # approved|rejected|changes_requested
    decided_by: Mapped[str] = mapped_column(String(60))
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    approved_deadline: Mapped[date | None] = mapped_column(Date, nullable=True)
    quote_total: Mapped[float | None] = mapped_column(Float, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class AuditLog(Base):
    __tablename__ = "audit_log"
    id: Mapped[int] = mapped_column(primary_key=True)
    business_id: Mapped[int] = mapped_column(ForeignKey("businesses.id"))
    order_id: Mapped[int | None] = mapped_column(ForeignKey("orders.id"), nullable=True)
    actor: Mapped[str] = mapped_column(String(60))
    actor_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    action: Mapped[str] = mapped_column(String(80))
    detail: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class ConversationMessage(Base):
    __tablename__ = "conversation_messages"
    id: Mapped[int] = mapped_column(primary_key=True)
    business_id: Mapped[int] = mapped_column(ForeignKey("businesses.id"))
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id"))
    role: Mapped[str] = mapped_column(String(20))  # customer|agent|owner|system
    conversation_id: Mapped[int | None] = mapped_column(ForeignKey("conversations.id"), nullable=True)
    content: Mapped[str] = mapped_column(Text)
    source: Mapped[str] = mapped_column(String(20), default="demo")  # demo|llm|system|owner
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class AgentEvent(Base):
    __tablename__ = "agent_events"
    id: Mapped[int] = mapped_column(primary_key=True)
    business_id: Mapped[int] = mapped_column(ForeignKey("businesses.id"))
    order_id: Mapped[int | None] = mapped_column(ForeignKey("orders.id"), nullable=True)
    run_id: Mapped[str] = mapped_column(String(40))
    agent: Mapped[str] = mapped_column(String(60))
    action: Mapped[str] = mapped_column(String(300))
    detail: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class Notification(Base):
    __tablename__ = "notifications"
    id: Mapped[int] = mapped_column(primary_key=True)
    business_id: Mapped[int] = mapped_column(ForeignKey("businesses.id"))
    order_id: Mapped[int | None] = mapped_column(ForeignKey("orders.id"), nullable=True)
    account_id: Mapped[int | None] = mapped_column(ForeignKey("customer_accounts.id"), nullable=True)
    event_key: Mapped[str | None] = mapped_column(String(120), nullable=True)  # same key = same event, never repeated
    audience: Mapped[str] = mapped_column(String(20))  # customer|owner
    kind: Mapped[str] = mapped_column(String(40))
    message: Mapped[str] = mapped_column(Text)
    read: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)


# ---------------------------------------------------------------- customer marketplace
class CustomerAccount(Base):
    """A marketplace customer login. Separate from owner `users`; one account can talk to many shops."""
    __tablename__ = "customer_accounts"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    email: Mapped[str] = mapped_column(String(160), unique=True)
    phone: Mapped[str | None] = mapped_column(String(20), nullable=True)
    password_hash: Mapped[str] = mapped_column(String(256))
    city: Mapped[str | None] = mapped_column(String(80), nullable=True)
    pincode: Mapped[str | None] = mapped_column(String(10), nullable=True)
    latitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    longitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    token_version: Mapped[int] = mapped_column(Integer, default=0)  # bumped on logout -> old tokens die
    notification_prefs: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class Conversation(Base):
    """One customer <-> one shop. business_id is fixed for life (see validator)."""
    __tablename__ = "conversations"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(20), unique=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("customer_accounts.id"))
    business_id: Mapped[int] = mapped_column(ForeignKey("businesses.id"))
    current_order_id: Mapped[int | None] = mapped_column(ForeignKey("orders.id", use_alter=True), nullable=True)
    last_message: Mapped[str | None] = mapped_column(String(200), nullable=True)
    last_activity_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    last_customer_message_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    business: Mapped[Business] = relationship()
    __table_args__ = (UniqueConstraint("account_id", "business_id"),)

    @validates("business_id")
    def _shop_is_permanent(self, key, value):
        if self.business_id is not None and value != self.business_id:
            raise ValueError("A conversation's shop can never be changed")
        return value


class Review(Base):
    __tablename__ = "reviews"
    id: Mapped[int] = mapped_column(primary_key=True)
    business_id: Mapped[int] = mapped_column(ForeignKey("businesses.id"))
    account_id: Mapped[int] = mapped_column(ForeignKey("customer_accounts.id"))
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id"), unique=True)  # one review per order
    rating: Mapped[int] = mapped_column(Integer)
    comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=now, onupdate=now)


# ---------------------------------------------------------------- invoices & payments
class Invoice(Base):
    """Snapshot of what the customer must pay for one confirmed order."""
    __tablename__ = "invoices"
    id: Mapped[int] = mapped_column(primary_key=True)
    business_id: Mapped[int] = mapped_column(ForeignKey("businesses.id"))
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id"), unique=True)
    number: Mapped[str] = mapped_column(String(30), unique=True)
    shop_snapshot: Mapped[dict] = mapped_column(JSON)
    customer_snapshot: Mapped[dict] = mapped_column(JSON)
    line_items: Mapped[list] = mapped_column(JSON)
    subtotal: Mapped[float] = mapped_column(Float)          # quotation subtotal (before tax)
    discount: Mapped[float] = mapped_column(Float, default=0)
    delivery_charge: Mapped[float] = mapped_column(Float, default=0)
    tax_percent: Mapped[float] = mapped_column(Float, default=0)
    tax_amount: Mapped[float] = mapped_column(Float, default=0)
    total: Mapped[float] = mapped_column(Float)
    revision: Mapped[int] = mapped_column(Integer, default=1)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    issued_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=now, onupdate=now)


class PaymentRecord(Base):
    """One money movement. Positive = received, negative = refund. Gateway fields kept for later integration."""
    __tablename__ = "payment_records"
    id: Mapped[int] = mapped_column(primary_key=True)
    business_id: Mapped[int] = mapped_column(ForeignKey("businesses.id"))
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id"))
    amount: Mapped[float] = mapped_column(Float)
    kind: Mapped[str] = mapped_column(String(20))  # advance | partial | final | refund
    method: Mapped[str] = mapped_column(String(30))  # Cash | UPI | Bank transfer | Card | Gateway
    reference: Mapped[str | None] = mapped_column(String(80), nullable=True)  # e.g. UPI txn id (no secrets)
    provider: Mapped[str] = mapped_column(String(30), default="manual")  # manual now; gateway name later
    verified: Mapped[bool] = mapped_column(Boolean, default=True)  # manual = owner confirmed receipt
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    recorded_by: Mapped[str] = mapped_column(String(100))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)


# ---------------------------------------------------------------- production resources
class Machine(Base):
    __tablename__ = "machines"
    id: Mapped[int] = mapped_column(primary_key=True)
    business_id: Mapped[int] = mapped_column(ForeignKey("businesses.id"))
    name: Mapped[str] = mapped_column(String(80))
    kind: Mapped[str] = mapped_column(String(40), default="Printer")
    daily_minutes: Mapped[int] = mapped_column(Integer, default=480)
    active: Mapped[bool] = mapped_column(Boolean, default=True)


# ---------------------------------------------------------------- suppliers & purchases
class Supplier(Base):
    __tablename__ = "suppliers"
    id: Mapped[int] = mapped_column(primary_key=True)
    business_id: Mapped[int] = mapped_column(ForeignKey("businesses.id"))
    name: Mapped[str] = mapped_column(String(120))
    contact_person: Mapped[str | None] = mapped_column(String(100), nullable=True)
    phone: Mapped[str | None] = mapped_column(String(30), nullable=True)
    email: Mapped[str | None] = mapped_column(String(120), nullable=True)
    address: Mapped[str | None] = mapped_column(String(250), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class PurchaseOrder(Base):
    __tablename__ = "purchase_orders"
    id: Mapped[int] = mapped_column(primary_key=True)
    business_id: Mapped[int] = mapped_column(ForeignKey("businesses.id"))
    supplier_id: Mapped[int] = mapped_column(ForeignKey("suppliers.id"))
    number: Mapped[str] = mapped_column(String(30), unique=True)
    status: Mapped[str] = mapped_column(String(20), default="Pending")  # Pending | Received | Cancelled
    total_cost: Mapped[float] = mapped_column(Float, default=0)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by: Mapped[str] = mapped_column(String(100))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    received_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    received_by: Mapped[str | None] = mapped_column(String(100), nullable=True)
    items: Mapped[list["PurchaseItem"]] = relationship(cascade="all, delete-orphan")
    supplier: Mapped[Supplier] = relationship()


class PurchaseItem(Base):
    __tablename__ = "purchase_items"
    id: Mapped[int] = mapped_column(primary_key=True)
    purchase_id: Mapped[int] = mapped_column(ForeignKey("purchase_orders.id"))
    inventory_item_id: Mapped[int] = mapped_column(ForeignKey("inventory.id"))
    quantity: Mapped[float] = mapped_column(Float)
    unit_cost: Mapped[float] = mapped_column(Float)


class ShopImage(Base):
    __tablename__ = "shop_images"
    id: Mapped[int] = mapped_column(primary_key=True)
    business_id: Mapped[int] = mapped_column(ForeignKey("businesses.id"))
    stored_name: Mapped[str] = mapped_column(String(200))
    caption: Mapped[str | None] = mapped_column(String(150), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class ShopSlugAlias(Base):
    """An old public link of a shop. Active = old QR codes still forward to the shop; inactive = they stop working."""
    __tablename__ = "shop_slug_aliases"
    id: Mapped[int] = mapped_column(primary_key=True)
    business_id: Mapped[int] = mapped_column(ForeignKey("businesses.id"))
    slug: Mapped[str] = mapped_column(String(80), unique=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)
