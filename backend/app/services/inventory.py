"""Inventory checks: estimate materials an order needs and compare with stock."""
import math
from sqlalchemy.orm import Session

from ..models import InventoryItem, Product

WASTAGE = 0.05  # 5% make-ready / spoilage allowance
INK_ML_PER_SHEET_SIDE = 0.4


def estimate_requirements(product: Product, spec: dict) -> list[dict]:
    qty = int(spec.get("quantity") or 0)
    sheets = math.ceil(qty / max(product.units_per_sheet, 0.01) * (1 + WASTAGE))
    sides = 2 if (spec.get("sides") or "").lower().startswith("double") else 1
    if product.slug == "brochures":
        sides = 2  # brochures are always printed both sides
    reqs = [{"match_key": f"paper:{spec.get('paper_gsm')}", "label": f"{spec.get('paper_gsm')} GSM paper",
             "needed": sheets, "unit": "sheets"}]
    ink = "ink:bw" if "black" in (spec.get("color") or "").lower() else "ink:color"
    reqs.append({"match_key": ink, "label": "Black ink" if ink == "ink:bw" else "CMYK ink",
                 "needed": round(sheets * sides * INK_ML_PER_SHEET_SIDE, 1), "unit": "ml"})
    fin = (spec.get("finishing") or "").lower()
    if "matte" in fin or "gloss" in fin:
        kind = "matte" if "matte" in fin else "gloss"
        reqs.append({"match_key": f"lamination:{kind}", "label": f"{kind.title()} lamination film",
                     "needed": sheets * sides if sides == 2 else sheets, "unit": "sheets"})
    return reqs


def stock_status(item: InventoryItem) -> str:
    if item.quantity <= 0:
        return "Out of Stock"
    if item.quantity < item.min_level:
        return "Low Stock"
    return "In Stock"


def check_availability(db: Session, business_id: int, product: Product, spec: dict) -> dict:
    reqs = estimate_requirements(product, spec)
    results, shortages = [], []
    for r in reqs:
        items = db.query(InventoryItem).filter_by(business_id=business_id, match_key=r["match_key"]).all()
        available = sum(i.quantity for i in items)
        ok = available >= r["needed"]
        row = {**r, "available": available, "sufficient": ok,
               "item_names": [i.name for i in items] or ["Not stocked"]}
        results.append(row)
        if not ok:
            shortages.append(row)
    return {"materials": results, "sufficient": not shortages, "shortages": shortages}


def deduct_stock(db: Session, business_id: int, product: Product, spec: dict) -> list[str]:
    """Consume stock when the owner approves an order. Returns low-stock alerts."""
    alerts = []
    for r in estimate_requirements(product, spec):
        remaining = r["needed"]
        for item in db.query(InventoryItem).filter_by(business_id=business_id, match_key=r["match_key"]).all():
            use = min(item.quantity, remaining)
            item.quantity = round(item.quantity - use, 2)
            remaining -= use
            if stock_status(item) != "In Stock":
                alerts.append(f"{item.name}: {item.quantity:g} {item.unit} left (min {item.min_level:g})")
            if remaining <= 0:
                break
    return alerts


def low_stock_alerts(db: Session, business_id: int) -> list[dict]:
    out = []
    for i in db.query(InventoryItem).filter_by(business_id=business_id).all():
        s = stock_status(i)
        if s != "In Stock":
            out.append({"id": i.id, "name": i.name, "quantity": i.quantity, "unit": i.unit,
                        "min_level": i.min_level, "status": s,
                        "suggestion": f"Reorder at least {max(i.min_level * 2 - i.quantity, 0):g} {i.unit}"})
    return out
