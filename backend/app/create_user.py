"""Add a new owner/staff login, optionally for a brand-new print shop.

Examples (run inside the backend folder):
  python -m app.create_user --username ravi --password ravi1234 --name "Ravi Kumar"
  python -m app.create_user --username meena --password meena1234 --name "Meena" --role staff
  python -m app.create_user --username anil --password anil1234 --name "Anil" --new-business "Anil Digital Prints"
"""
import argparse
import re

from .database import Base, engine, SessionLocal
from .models import Business, User, Product, PricingRule, InventoryItem
from .services.auth import hash_password


def main():
    ap = argparse.ArgumentParser(description="Create a PrintFlow AI login")
    ap.add_argument("--username", required=True)
    ap.add_argument("--password", required=True)
    ap.add_argument("--name", required=True, help="Full name shown in the dashboard")
    ap.add_argument("--role", choices=["owner", "manager", "order_staff", "production"], default="owner")
    ap.add_argument("--business", default="sri-lakshmi-printers", help="Slug of an existing business")
    ap.add_argument("--new-business", help="Create a new business with this name (copies the sample price list)")
    a = ap.parse_args()

    if len(a.password) < 8:
        raise SystemExit("Password must be at least 8 characters.")
    Base.metadata.create_all(engine)
    db = SessionLocal()
    try:
        if db.query(User).filter_by(username=a.username).first():
            raise SystemExit(f"Username '{a.username}' already exists. Pick another.")
        template = db.query(Business).filter_by(slug="sri-lakshmi-printers").first()
        if a.new_business:
            slug = re.sub(r"[^a-z0-9]+", "-", a.new_business.lower()).strip("-")
            if db.query(Business).filter_by(slug=slug).first():
                raise SystemExit(f"Business '{slug}' already exists. Use --business {slug}")
            biz = Business(name=a.new_business, slug=slug)
            db.add(biz); db.flush()
            # copy products + prices from the sample shop so quotes work immediately
            for p in db.query(Product).filter_by(business_id=template.id).all() if template else []:
                np = Product(business_id=biz.id, name=p.name, slug=p.slug, keywords=p.keywords,
                             required_fields=p.required_fields, options=p.options, units_per_sheet=p.units_per_sheet,
                             setup_minutes=p.setup_minutes, minutes_per_100=p.minutes_per_100)
                db.add(np); db.flush()
                for r in p.rules:
                    db.add(PricingRule(business_id=biz.id, product_id=np.id, key=r.key, label=r.label,
                                       category=r.category, value=r.value))
            for i in db.query(InventoryItem).filter_by(business_id=template.id).all() if template else []:
                db.add(InventoryItem(business_id=biz.id, name=i.name, material_type=i.material_type,
                                     specification=i.specification, gsm=i.gsm, match_key=i.match_key,
                                     quantity=0, unit=i.unit, min_level=i.min_level))
        else:
            biz = db.query(Business).filter_by(slug=a.business).first()
            if not biz:
                slugs = ", ".join(b.slug for b in db.query(Business).all())
                raise SystemExit(f"Business '{a.business}' not found. Existing: {slugs}")
        db.add(User(business_id=biz.id, username=a.username, full_name=a.name,
                    password_hash=hash_password(a.password), role=a.role))
        db.commit()
        print(f"Created {a.role} '{a.username}' for business '{biz.name}' ({biz.slug}).")
    finally:
        db.close()


if __name__ == "__main__":
    main()
