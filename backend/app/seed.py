"""Create tables and load realistic sample data. Run:  python -m app.seed"""
from datetime import date, datetime, timedelta
import secrets

from .database import Base, engine, SessionLocal
from .services import invoices as bill
from .models import (
    Machine, Supplier, PurchaseOrder, PurchaseItem,
    CustomerAccount, Business, User, Customer, Product, PricingRule, InventoryItem, Order, OrderSpecification,
    Payment, OrderStatusHistory, ApprovalRecord, ProductionSlot, AgentEvent, ConversationMessage, Notification,
)
from .services.auth import hash_password
from .services import pricing, orders as order_svc
from .services.scheduling import _working

COLOR = ["Full Colour", "Black & White"]
SIDES = ["Single-sided", "Double-sided"]
DESIGN = ["Customer File", "Design Service"]

PRODUCTS = [
    {
        "name": "Visiting Cards", "slug": "visiting-cards",
        "keywords": ["visiting card", "business card", "visiting"],
        "required_fields": ["quantity", "size", "paper_gsm", "color", "sides", "finishing", "design", "deadline"],
        "options": {"size": ["3.5 x 2 in (Standard)", "Custom"], "paper_gsm": [250, 300, 350], "color": COLOR,
                    "sides": SIDES, "finishing": ["Matte Lamination", "Glossy Lamination", "None"], "design": DESIGN},
        "units_per_sheet": 24, "setup_minutes": 30, "minutes_per_100": 6,
        "rules": [
            ("base_charge", "Base printing charge", "printing", 200),
            ("print_color_per_unit", "Full colour printing (per card)", "printing", 0.50),
            ("print_bw_per_unit", "Black & white printing (per card)", "printing", 0.25),
            ("double_sided_per_unit", "Double-sided printing (per card)", "printing", 0.30),
            ("paper_250", "250 GSM art card (per card)", "material", 0.20),
            ("paper_300", "300 GSM art card (per card)", "material", 0.30),
            ("paper_350", "350 GSM art card (per card)", "material", 0.40),
            ("lamination_matte_per_unit", "Matte lamination (per card)", "finishing", 0.35),
            ("lamination_gloss_per_unit", "Glossy lamination (per card)", "finishing", 0.30),
            ("design_charge", "Design service", "design", 500),
            ("urgent_percent", "Urgent processing surcharge (%)", "urgent", 25),
            ("urgent_threshold_days", "Urgent if deadline within (days)", "urgent", 2),
            ("bulk_qty_threshold", "Bulk discount from quantity", "discount", 1000),
            ("bulk_discount_percent", "Bulk discount (%)", "discount", 10),
        ],
    },
    {
        "name": "Brochures", "slug": "brochures", "keywords": ["brochure"],
        "required_fields": ["quantity", "size", "paper_gsm", "color", "folding", "design", "deadline"],
        "options": {"size": ["A4", "A5"], "paper_gsm": [130, 170], "color": COLOR,
                    "folding": ["Bi-fold", "Tri-fold", "None"], "design": DESIGN},
        "units_per_sheet": 1, "setup_minutes": 45, "minutes_per_100": 15,
        "rules": [
            ("base_charge", "Base printing charge", "printing", 500),
            ("print_color_per_unit", "Full colour printing (per brochure)", "printing", 6.0),
            ("print_bw_per_unit", "Black & white printing (per brochure)", "printing", 2.5),
            ("paper_130", "130 GSM art paper (per brochure)", "material", 2.0),
            ("paper_170", "170 GSM art paper (per brochure)", "material", 3.0),
            ("folding_per_unit", "Folding (per brochure)", "finishing", 1.0),
            ("design_charge", "Design service", "design", 1500),
            ("urgent_percent", "Urgent processing surcharge (%)", "urgent", 30),
            ("urgent_threshold_days", "Urgent if deadline within (days)", "urgent", 3),
            ("bulk_qty_threshold", "Bulk discount from quantity", "discount", 2000),
            ("bulk_discount_percent", "Bulk discount (%)", "discount", 8),
        ],
    },
    {
        "name": "Flyers", "slug": "flyers", "keywords": ["flyer", "leaflet", "pamphlet", "handbill"],
        "required_fields": ["quantity", "size", "paper_gsm", "color", "sides", "design", "deadline"],
        "options": {"size": ["A4", "A5", "A6", "DL"], "paper_gsm": [90, 130, 170], "color": COLOR,
                    "sides": SIDES, "design": DESIGN},
        "units_per_sheet": 2, "setup_minutes": 30, "minutes_per_100": 9,
        "rules": [
            ("base_charge", "Base printing charge", "printing", 300),
            ("print_color_per_unit", "Full colour printing (per flyer)", "printing", 1.8),
            ("print_bw_per_unit", "Black & white printing (per flyer)", "printing", 0.6),
            ("double_sided_per_unit", "Double-sided printing (per flyer)", "printing", 0.8),
            ("paper_90", "90 GSM maplitho (per flyer)", "material", 0.4),
            ("paper_130", "130 GSM art paper (per flyer)", "material", 0.7),
            ("paper_170", "170 GSM art paper (per flyer)", "material", 1.0),
            ("design_charge", "Design service", "design", 800),
            ("urgent_percent", "Urgent processing surcharge (%)", "urgent", 25),
            ("urgent_threshold_days", "Urgent if deadline within (days)", "urgent", 2),
            ("bulk_qty_threshold", "Bulk discount from quantity", "discount", 5000),
            ("bulk_discount_percent", "Bulk discount (%)", "discount", 10),
        ],
    },
]

INVENTORY = [
    ("Art Card 250 GSM (12×18 in)", "paper", "12×18 in sheet", 250, "paper:250", 400, "sheets", 100),
    ("Art Card 300 GSM (12×18 in)", "paper", "12×18 in sheet", 300, "paper:300", 600, "sheets", 150),
    ("Art Card 350 GSM (12×18 in)", "paper", "12×18 in sheet", 350, "paper:350", 250, "sheets", 100),
    ("Art Paper 130 GSM (SRA3)", "paper", "SRA3 sheet", 130, "paper:130", 3000, "sheets", 500),
    ("Art Paper 170 GSM (SRA3)", "paper", "SRA3 sheet", 170, "paper:170", 300, "sheets", 500),
    ("Maplitho 90 GSM (A3)", "paper", "A3 sheet", 90, "paper:90", 5000, "sheets", 1000),
    ("CMYK Toner Set", "ink", "Digital press toner", None, "ink:color", 3000, "ml", 500),
    ("Black Toner", "ink", "Digital press toner", None, "ink:bw", 1500, "ml", 300),
    ("Matte Lamination Film", "lamination", "Thermal, 12×18 in", None, "lamination:matte", 800, "sheets", 200),
    ("Gloss Lamination Film", "lamination", "Thermal, 12×18 in", None, "lamination:gloss", 150, "sheets", 200),
    ("Corrugated Packing Boxes", "finishing", "Small", None, "other:boxes", 120, "pcs", 50),
    ("Card Cutter Blades", "finishing", "Replacement", None, "other:blades", 3, "pcs", 5),
]

CUSTOMERS = [
    ("Ravi Kumar", "9876543210"), ("Anjali Reddy", "anjali.reddy@example.com"),
    ("Sai Krishna Traders", "9123456780"), ("Godavari Textiles", "orders@godavaritextiles.example"),
    ("Dr. Meena Rao", "9988776655"), ("Aditya Coaching Centre", "9000011111"),
]


def _working_days_from(business, start: date, n: int) -> list[date]:
    out, d = [], start
    while len(out) < n:
        if _working(business, d):
            out.append(d)
        d += timedelta(days=1)
    return out


def seed(reset: bool = True):
    if reset:
        engine.dispose()
        raw = engine.raw_connection()  # FK checks off so tables with circular links can be dropped
        try:
            cur = raw.cursor()
            cur.execute("PRAGMA foreign_keys=OFF")
            for t in reversed(Base.metadata.sorted_tables):
                cur.execute(f'DROP TABLE IF EXISTS "{t.name}"')
            raw.commit()
            cur.execute("PRAGMA foreign_keys=ON")
        finally:
            raw.close()
    from .migrate import migrate
    migrate()
    db = SessionLocal()
    try:
        biz = Business(name="Sri Lakshmi Printers", slug="sri-lakshmi-printers", tax_percent=18,
                       daily_capacity_minutes=480, restock_lead_days=2, advance_percent=50,
                       description="Digital and offset printing for cards, brochures and flyers. (Sample shop)",
                       address="Main Road, Danavaipeta", city="Rajahmundry", pincode="533103",
                       phone="0883-0000001", opening_hours="Mon–Sat, 9:00 AM – 8:00 PM",
                       latitude=17.0005, longitude=81.7799)
        db.add(biz); db.flush()
        db.add_all([
            User(business_id=biz.id, username="owner", full_name="Lakshmi Prasad", password_hash=hash_password("owner123"), role="owner"),
            User(business_id=biz.id, username="staff", full_name="Ravi (Production)", password_hash=hash_password("staff123"), role="production"),
            User(business_id=biz.id, username="manager", full_name="Meera (Manager)", password_hash=hash_password("manager123"), role="manager"),
            User(business_id=biz.id, username="orders", full_name="Kiran (Orders)", password_hash=hash_password("orders123"), role="order_staff"),
        ])
        prods = {}
        for p in PRODUCTS:
            prod = Product(business_id=biz.id, name=p["name"], slug=p["slug"], keywords=p["keywords"],
                           required_fields=p["required_fields"], options=p["options"],
                           units_per_sheet=p["units_per_sheet"], setup_minutes=p["setup_minutes"],
                           minutes_per_100=p["minutes_per_100"])
            db.add(prod); db.flush()
            for key, label, cat, val in p["rules"]:
                db.add(PricingRule(business_id=biz.id, product_id=prod.id, key=key, label=label, category=cat, value=val))
            prods[p["name"]] = prod
        for name, mtype, spec, gsm, key, qty, unit, mn in INVENTORY:
            db.add(InventoryItem(business_id=biz.id, name=name, material_type=mtype, specification=spec, gsm=gsm,
                                 match_key=key, quantity=qty, unit=unit, min_level=mn))
        press = Machine(business_id=biz.id, name="Konica Digital Press", kind="Printer", daily_minutes=480)
        db.add_all([press, Machine(business_id=biz.id, name="Lamination & Cutting Unit", kind="Finishing", daily_minutes=480)])
        db.flush()
        custs = []
        for n, c in CUSTOMERS:
            cu = Customer(business_id=biz.id, name=n, contact=c, preferences={},
                          created_at=datetime.now() - timedelta(days=150))
            db.add(cu); custs.append(cu)
        db.flush()

        today = date.today()
        wdays = _working_days_from(biz, today, 3)
        seq = [1000]

        def make(cust, product, spec, status, days_ago, paid=0.0, slots=None, code=True):
            created = datetime.now() - timedelta(days=days_ago, hours=3)
            spec = dict(spec, product=product)
            dl = (created.date() + timedelta(days=5))
            spec.setdefault("requested_deadline", dl.isoformat())
            spec.setdefault("deadline", dl.strftime("%d %b %Y"))
            o = Order(business_id=biz.id, customer_id=cust.id, enquiry_ref=order_svc.new_ref("ENQ"),
                      customer_token=secrets.token_urlsafe(24), status=status, created_at=created, updated_at=created,
                      requested_deadline=dl, estimated_deadline=dl - timedelta(days=1), progress=order_svc.PROGRESS.get(status, 0))
            if code and status not in ("Awaiting Owner Approval", "Awaiting Customer Confirmation", "Cancelled"):
                seq[0] += 1
                o.order_code = f"PF-DEMO-{seq[0]}"
                o.approved_deadline = o.estimated_deadline
            db.add(o); db.flush()
            db.add(OrderSpecification(business_id=biz.id, order_id=o.id, data=spec))
            q = pricing.calculate_quote(db, biz, prods[product], spec, today=created.date())
            db.flush(); db.refresh(o)
            v = order_svc.save_quote_version(db, o, q, spec, "Initial quotation", "Quotation Agent")
            v.created_at = created
            o.quotation.status = "Approved" if o.order_code else ("Confirmed" if status == "Awaiting Owner Approval" else "Sent")
            db.add(Payment(business_id=biz.id, order_id=o.id, amount=q["total"], advance_amount=round(q["total"] / 2, 2),
                           paid_amount=0, status="Pending"))
            db.flush(); db.refresh(o)
            path = ["New Enquiry", "Collecting Requirements", "Awaiting Customer Confirmation", "Awaiting Owner Approval"]
            if o.order_code:
                path += ["Approved for Production"]
                later = ["In Production", "Quality Check", "Ready for Collection", "Dispatched", "Completed"]
                if status in later:
                    path += later[: later.index(status) + 1]
            elif status == "Cancelled":
                path += ["Cancelled"]
            prev = None
            for i, s in enumerate(path):
                db.add(OrderStatusHistory(business_id=biz.id, order_id=o.id, from_status=prev, to_status=s,
                                          changed_by="Owner" if i >= 4 else "System (seed)",
                                          created_at=created + timedelta(hours=i)))
                prev = s
            if o.order_code:
                db.add(ApprovalRecord(business_id=biz.id, order_id=o.id, decision="approved", decided_by="Lakshmi Prasad",
                                      approved_deadline=o.approved_deadline, quote_total=q["total"],
                                      created_at=created + timedelta(hours=4)))
            for d, m in (slots or []):
                db.add(ProductionSlot(business_id=biz.id, order_id=o.id, day=d, minutes=m, machine_id=press.id))
            if o.order_code:  # sample invoices + recorded payments, created through the real billing code
                inv = bill.create_invoice(db, o, "Seed data")
                inv.issued_at = created + timedelta(hours=4)
                if paid:
                    amt = min(paid, inv.total)
                    rec = bill.record_payment(db, o, amt, "final" if amt >= inv.total else "advance", "UPI", None, "Sample payment", "Seed data")
                    rec.created_at = created + timedelta(hours=5)  # sample payment happened when the order did
            db.add(ConversationMessage(business_id=biz.id, order_id=o.id, role="system",
                                       content="Sample order created by seed script.", source="system"))
            return o

        vc = dict(size="3.5 x 2 in (Standard)", color="Full Colour", design="Customer File")
        make(custs[0], "Visiting Cards", dict(vc, quantity=1000, paper_gsm=350, sides="Double-sided", finishing="Matte Lamination"), "Completed", 140, paid=10**6)
        make(custs[1], "Flyers", dict(quantity=3000, size="A5", paper_gsm=130, color="Full Colour", sides="Single-sided", design="Design Service"), "Completed", 110, paid=10**6)
        make(custs[3], "Brochures", dict(quantity=500, size="A4", paper_gsm=170, color="Full Colour", folding="Tri-fold", design="Customer File"), "Completed", 80, paid=10**6)
        make(custs[2], "Visiting Cards", dict(vc, quantity=500, paper_gsm=300, sides="Single-sided", finishing="None"), "Completed", 52, paid=10**6)
        make(custs[4], "Flyers", dict(quantity=2000, size="A4", paper_gsm=90, color="Black & White", sides="Single-sided", design="Customer File"), "Dispatched", 30, paid=10**6)
        make(custs[5], "Brochures", dict(quantity=300, size="A5", paper_gsm=130, color="Full Colour", folding="Bi-fold", design="Design Service"), "Ready for Collection", 12, paid=2000)
        # Current production load (this is what makes the flyer deadline scenario conflict)
        make(custs[3], "Flyers", dict(quantity=4000, size="A5", paper_gsm=130, color="Full Colour", sides="Double-sided", design="Customer File"),
             "In Production", 4, paid=3000, slots=[(wdays[0], 240), (wdays[1], 200)])
        make(custs[2], "Brochures", dict(quantity=800, size="A4", paper_gsm=130, color="Full Colour", folding="Tri-fold", design="Customer File"),
             "Approved for Production", 3, paid=0, slots=[(wdays[0], 180), (wdays[1], 200), (wdays[2], 200)])
        make(custs[0], "Visiting Cards", dict(vc, quantity=200, paper_gsm=300, sides="Double-sided", finishing="Glossy Lamination"), "Quality Check", 2, paid=500)
        make(custs[4], "Visiting Cards", dict(vc, quantity=250, paper_gsm=350, sides="Single-sided", finishing="Matte Lamination"), "Awaiting Owner Approval", 1, code=False)
        make(custs[1], "Flyers", dict(quantity=1000, size="A6", paper_gsm=170, color="Full Colour", sides="Double-sided", design="Customer File"), "Cancelled", 20, code=False)

        # Suppliers + one pending purchase order for the demo shop
        s1 = Supplier(business_id=biz.id, name="Godavari Paper Mart", contact_person="Suresh", phone="9440000001",
                      address="Paper Market, Rajahmundry")
        s2 = Supplier(business_id=biz.id, name="Andhra Inks & Films", contact_person="Lalitha", email="sales@aif.example")
        db.add_all([s1, s2]); db.flush()
        for it in db.query(InventoryItem).filter_by(business_id=biz.id):
            it.supplier_id = s1.id if it.material_type == "paper" else s2.id
            it.unit_cost = {"paper": 2.5, "ink": 1.2, "lamination": 1.8}.get(it.material_type)
        p170 = db.query(InventoryItem).filter_by(business_id=biz.id, match_key="paper:170").first()
        db.add(PurchaseOrder(business_id=biz.id, supplier_id=s1.id, number=f"PO-{biz.id}-0001", status="Pending",
                             total_cost=1000 * 3.0, created_by="Lakshmi Prasad", notes="Restock for brochure orders",
                             items=[PurchaseItem(inventory_item_id=p170.id, quantity=1000, unit_cost=3.0)]))
        # A second business proves data isolation (different login, different data)
        b2 = Business(name="Coastal Print Hub", slug="coastal-print-hub", tax_percent=12,
                      city="Kakinada", pincode="533001", description="Visiting cards only. (Sample shop)",
                      latitude=16.9891, longitude=82.2475)
        db.add(b2); db.flush()
        db.add(User(business_id=b2.id, username="coastal", full_name="Coastal Owner", password_hash=hash_password("coastal123"), role="owner"))
        p2 = Product(business_id=b2.id, name="Visiting Cards", slug="visiting-cards", keywords=["visiting card", "business card", "visiting"],
                     required_fields=PRODUCTS[0]["required_fields"], options=PRODUCTS[0]["options"], units_per_sheet=24)
        db.add(p2); db.flush()
        for key, label, cat, val in PRODUCTS[0]["rules"]:
            db.add(PricingRule(business_id=b2.id, product_id=p2.id, key=key, label=label, category=cat, value=val * 1.2))
        db.add(InventoryItem(business_id=b2.id, name="Art Card 300 GSM", material_type="paper", gsm=300, match_key="paper:300", quantity=200, unit="sheets", min_level=50))
        # Two more marketplace shops with their OWN prices (used to prove shop isolation)
        add_shop(db, "Sri Sai Printers", "sri-sai-printers", "saiowner", "Sai Kumar", 1.0,
                 dict(description="Fast visiting cards and flyers near the bus stand. (Sample shop)",
                      address="Near RTC Bus Stand", city="Rajahmundry", pincode="533101", phone="0883-0000002",
                      opening_hours="Mon–Sun, 8:30 AM – 9:00 PM", latitude=17.0050, longitude=81.7900),
                 products=("Visiting Cards", "Flyers"))
        add_shop(db, "ABC Digital Prints", "abc-digital-prints", "abcowner", "Anitha B", 1.5,
                 dict(description="Premium print studio: brochures, cards and flyers. (Sample shop)",
                      address="Main Road", city="Kakinada", pincode="533001", email="hello@abcprints.example",
                      latitude=16.9600, longitude=82.2400),  # no hours/phone on purpose: agent must not invent them
                 products=("Visiting Cards", "Brochures", "Flyers"))
        # Demo customer login (no orders or reviews are faked)
        db.add(CustomerAccount(name="Demo Customer", email="demo@printflow.test", phone="9000000099",
                               city="Rajahmundry", pincode="533103", password_hash=hash_password("demo1234")))
        db.commit()
        print("Database seeded. Owners: owner / saiowner / abcowner (owner123). Employees: manager/manager123, orders/orders123, staff/staff123. Customer: demo@printflow.test / demo1234")
    finally:
        db.close()


def add_shop(db, name, slug, username, owner_name, price_factor, profile, products):
    b = Business(name=name, slug=slug, **profile)
    db.add(b); db.flush()
    db.add(User(business_id=b.id, username=username, full_name=owner_name, password_hash=hash_password("owner123"), role="owner"))
    for p in PRODUCTS:
        if p["name"] not in products:
            continue
        prod = Product(business_id=b.id, name=p["name"], slug=p["slug"], keywords=p["keywords"],
                       required_fields=p["required_fields"], options=p["options"], units_per_sheet=p["units_per_sheet"],
                       setup_minutes=p["setup_minutes"], minutes_per_100=p["minutes_per_100"])
        db.add(prod); db.flush()
        for key, label, cat, val in p["rules"]:
            v = val if cat in ("urgent", "discount") else round(val * price_factor, 2)
            db.add(PricingRule(business_id=b.id, product_id=prod.id, key=key, label=label, category=cat, value=v))
    for iname, mtype, spec, gsm, key, qty, unit, mn in INVENTORY:
        db.add(InventoryItem(business_id=b.id, name=iname, material_type=mtype, specification=spec, gsm=gsm,
                             match_key=key, quantity=qty, unit=unit, min_level=mn))
    return b


if __name__ == "__main__":
    seed()
