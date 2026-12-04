"""Deterministic pricing engine. The LLM never calculates prices: this code does,
using rates the owner saves in the dashboard (pricing_rules table)."""
from datetime import date
from sqlalchemy.orm import Session

from ..models import Product, PricingRule, Business


class PricingError(Exception):
    pass


def get_rules(db: Session, product: Product) -> dict[str, PricingRule]:
    rules = db.query(PricingRule).filter_by(product_id=product.id, business_id=product.business_id).all()
    return {r.key: r for r in rules}


def _r(rules: dict, key: str, default: float = 0.0) -> float:
    return rules[key].value if key in rules else default


def calculate_quote(db: Session, business: Business, product: Product, spec: dict,
                    today: date | None = None) -> dict:
    today = today or date.today()
    rules = get_rules(db, product)
    qty = int(spec.get("quantity") or 0)
    if qty <= 0:
        raise PricingError("Quantity must be greater than zero")

    items: list[dict] = []

    def add(category: str, label: str, amount: float, basis: str = ""):
        items.append({"category": category, "label": label, "basis": basis, "amount": round(amount, 2)})

    # --- Printing
    if "base_charge" in rules:
        add("printing", rules["base_charge"].label, rules["base_charge"].value, "flat")
    color = (spec.get("color") or "").lower()
    key = "print_bw_per_unit" if "black" in color else "print_color_per_unit"
    if key in rules:
        add("printing", rules[key].label, rules[key].value * qty, f"{qty} × ₹{rules[key].value}")
    if (spec.get("sides") or "").lower().startswith("double") and "double_sided_per_unit" in rules:
        r = rules["double_sided_per_unit"]
        add("printing", r.label, r.value * qty, f"{qty} × ₹{r.value}")

    # --- Material (paper by GSM)
    gsm = spec.get("paper_gsm")
    if gsm:
        pkey = f"paper_{int(gsm)}"
        if pkey not in rules:
            raise PricingError(f"No paper price configured for {gsm} GSM on {product.name}")
        r = rules[pkey]
        add("material", r.label, r.value * qty, f"{qty} × ₹{r.value}")

    # --- Finishing
    fin = (spec.get("finishing") or "").lower()
    if "matte" in fin and "lamination_matte_per_unit" in rules:
        r = rules["lamination_matte_per_unit"]; add("finishing", r.label, r.value * qty, f"{qty} × ₹{r.value}")
    elif "gloss" in fin and "lamination_gloss_per_unit" in rules:
        r = rules["lamination_gloss_per_unit"]; add("finishing", r.label, r.value * qty, f"{qty} × ₹{r.value}")
    folding = (spec.get("folding") or "").lower()
    if folding and folding != "none" and "folding_per_unit" in rules:
        r = rules["folding_per_unit"]; add("finishing", f"{r.label} ({spec['folding']})", r.value * qty, f"{qty} × ₹{r.value}")

    # --- Design
    if spec.get("design") == "Design Service" and "design_charge" in rules:
        add("design", rules["design_charge"].label, rules["design_charge"].value, "flat")

    # --- Quantity discount
    threshold = _r(rules, "bulk_qty_threshold")
    pct = _r(rules, "bulk_discount_percent")
    if threshold and pct and qty >= threshold:
        base = sum(i["amount"] for i in items if i["category"] in ("printing", "material"))
        add("discount", f"Bulk discount ({pct:g}% for {int(threshold)}+ units)", -base * pct / 100, f"{pct:g}%")

    # --- Urgent processing
    deadline = spec.get("requested_deadline")
    urgent_days = _r(rules, "urgent_threshold_days", 2)
    urgent_pct = _r(rules, "urgent_percent")
    if deadline and urgent_pct:
        d = date.fromisoformat(deadline) if isinstance(deadline, str) else deadline
        if (d - today).days < urgent_days:
            base = sum(i["amount"] for i in items)
            add("urgent", f"Urgent processing ({urgent_pct:g}%)", base * urgent_pct / 100,
                f"deadline within {int(urgent_days)} day(s)")

    breakdown = {c: 0.0 for c in ("printing", "material", "finishing", "design", "discount", "urgent")}
    for i in items:
        breakdown[i["category"]] = round(breakdown[i["category"]] + i["amount"], 2)
    subtotal = round(sum(i["amount"] for i in items), 2)
    tax = round(subtotal * business.tax_percent / 100, 2)
    return {
        "line_items": items, "breakdown": breakdown, "subtotal": subtotal,
        "tax_percent": business.tax_percent, "tax_amount": tax, "total": round(subtotal + tax, 2),
    }
