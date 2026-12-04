"""Order Intake Agent helpers.
- Demo Mode: deterministic rule-based extraction (no LLM, clearly labelled).
- Both modes: normalise values against the product's allowed options so nothing is invented."""
import re
from datetime import date, timedelta

FIELD_META = {
    "quantity": {"label": "Quantity", "q": "How many {product} do you need?"},
    "size": {"label": "Size", "q": "What size would you like for the {product}? Options: {options}."},
    "paper_gsm": {"label": "paper thickness", "q": "What paper thickness would you prefer? We offer {options} GSM."},
    "color": {"label": "Colour", "q": "Should they be printed in {options}?"},
    "sides": {"label": "Printing sides", "q": "Single-sided or double-sided printing?"},
    "finishing": {"label": "Finishing", "q": "Would you like any finishing? Options: {options}."},
    "folding": {"label": "Folding", "q": "What type of folding do you need? Options: {options}."},
    "design": {"label": "Design", "q": "Do you already have a design file, or would you like our design service (extra charge)?"},
    "deadline": {"label": "Deadline", "q": "By when do you need the {product}?"},
}
WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
MONTHS = {m: i + 1 for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"])}
WORD_NUMS = {"hundred": 100, "thousand": 1000, "one hundred": 100, "five hundred": 500, "one thousand": 1000}


def question_for(field: str, product: str | None, options: dict) -> str:
    meta = FIELD_META[field]
    opts = options.get(field) or []
    opt_text = ", ".join(str(o) for o in opts[:-1]) + (f" or {opts[-1]}" if len(opts) > 1 else (str(opts[0]) if opts else ""))
    return meta["q"].format(product=(product or "items").lower(), options=opt_text)


def parse_deadline(text: str, today: date) -> tuple[str, str] | None:
    t = text.lower()
    if "day after tomorrow" in t:
        return "Day after tomorrow", (today + timedelta(days=2)).isoformat()
    if re.search(r"\b(today|tonight|same day)\b", t):
        return "Today", today.isoformat()
    if "tomorrow" in t:
        return "Tomorrow", (today + timedelta(days=1)).isoformat()
    m = re.search(r"\b(?:in|within)\s+(\d{1,2})\s+days?\b", t)
    if m:
        n = int(m.group(1)); return f"In {n} days", (today + timedelta(days=n)).isoformat()
    if "next week" in t:
        return "Next week", (today + timedelta(days=7)).isoformat()
    m = re.search(r"\b(\d{4})-(\d{2})-(\d{2})\b", t)
    if m:
        try:
            d = date(int(m.group(1)), int(m.group(2)), int(m.group(3))); return d.isoformat(), d.isoformat()
        except ValueError:
            pass
    m = re.search(r"\b(\d{1,2})(?:st|nd|rd|th)?\s+(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\b", t) or \
        re.search(r"\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\s+(\d{1,2})(?:st|nd|rd|th)?\b", t)
    if m:
        a, b = m.groups()
        day, mon = (int(a), MONTHS[b]) if a.isdigit() else (int(b), MONTHS[a])
        try:
            d = date(today.year, mon, day)
            if d < today:
                d = date(today.year + 1, mon, day)
            return d.strftime("%d %b %Y"), d.isoformat()
        except ValueError:
            pass
    for i, wd in enumerate(WEEKDAYS):
        if re.search(rf"\b(by|on|this|next|before)?\s*{wd}\b", t):
            delta = (i - today.weekday()) % 7 or 7
            return wd.title(), (today + timedelta(days=delta)).isoformat()
    return None


def _match_option(value: str, options: list) -> str | None:
    v = value.lower().strip()
    for o in options:
        if v == str(o).lower():
            return o
    for o in options:
        if v and (v in str(o).lower() or str(o).lower() in v):
            return o
    return None


def detect_product(text: str, products: list[dict]) -> str | None:
    t = text.lower()
    for p in products:
        if any(re.search(rf"\b{re.escape(k)}", t) for k in p["keywords"]):
            return p["name"]
    return None


def demo_extract(message: str, products: list[dict], current: dict, pending: str | None, today: date) -> dict:
    """Rule-based extraction. Returns {'fields': {...}, 'conflicts': [...], 'notes': [...]}"""
    t = message.lower().strip()
    found, conflicts, notes = {}, [], []
    product_name = detect_product(t, products)
    if product_name and product_name != current.get("product"):
        found["product"] = product_name
    pname = found.get("product") or current.get("product")
    pdef = next((p for p in products if p["name"] == pname), None)
    opts = pdef["options"] if pdef else {}

    # Strip things that look like numbers but aren't quantities
    scrub = re.sub(r"\d{2,3}\s*gsm", " ", t)
    scrub = re.sub(r"\d+(\.\d+)?\s*[x×]\s*\d+(\.\d+)?", " ", scrub)
    scrub = re.sub(r"\b\d{4}-\d{2}-\d{2}\b", " ", scrub)
    scrub = re.sub(r"\b(in|within)\s+\d{1,2}\s+days?", " ", scrub)
    scrub = re.sub(r"\b\d{1,2}(st|nd|rd|th)?\s+(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*", " ", scrub)
    scrub = re.sub(r"\b(a[3-6])\b", " ", scrub)

    # --- quantity
    qty = None
    m = re.search(r"(?:quantity|qty|copies|make it|change (?:it|quantity|qty) to|instead)\D{0,12}(\d[\d,]*)", scrub) \
        or re.search(r"(\d[\d,]*)\s*(?:k\b)?\s*(?:[a-z\-]+\s+){0,4}?(?:visiting|business|cards?|brochures?|flyers?|leaflets?|pamphlets?|notices?|handbills?)", scrub)
    if not m and (found.get("product") or pending in (None, "quantity")):
        nums = [n for n in re.findall(r"\b(\d[\d,]*)\b", scrub) if int(n.replace(",", "")) >= 10]
        if len(nums) == 1 and found.get("product"):
            m = re.search(rf"\b({re.escape(nums[0])})\b", scrub)
    if m:
        qty = int(m.group(1).replace(",", ""))
        if re.search(rf"{m.group(1)}\s*k\b", scrub):
            qty *= 1000
    elif pending == "quantity":
        m = re.search(r"\b(\d[\d,]*)\b", scrub)
        if m:
            qty = int(m.group(1).replace(",", ""))
    if qty:
        if qty > 1_000_000:
            notes.append("That quantity looks unusually large. Please confirm the number.")
        else:
            found["quantity"] = qty

    # --- deadline
    dl = parse_deadline(t, today)
    if dl:
        found["deadline"], found["requested_deadline"] = dl
        if date.fromisoformat(dl[1]) < today:
            conflicts.append("The deadline you mentioned is in the past. Could you share a future date?")

    # --- size
    if opts.get("size"):
        size = None
        if re.search(r"\bstandard\b", t) and pending in (None, "size") or re.search(r"standard\s+size|3\.5\s*[x×]\s*2", t):
            size = next((o for o in opts["size"] if "standard" in o.lower()), None)
        for tok in ("a3", "a4", "a5", "a6", "dl"):
            if re.search(rf"\b{tok}\b", t):
                size = _match_option(tok.upper(), opts["size"]) or size
        if re.search(r"\bcustom\b", t):
            size = "Custom"
            notes.append("Custom sizes are priced as the nearest standard size; the owner will confirm.")
        if size:
            found["size"] = size

    # --- gsm
    gsms = re.findall(r"(\d{2,3})\s*gsm", t)
    if not gsms and pending == "paper_gsm":
        gsms = re.findall(r"\b(\d{2,3})\b", t)
    if len(set(gsms)) > 1:
        conflicts.append(f"You mentioned more than one paper thickness ({', '.join(sorted(set(gsms)))} GSM). Which one should we use?")
    elif gsms:
        g = int(gsms[0])
        allowed = [int(x) for x in opts.get("paper_gsm", [])]
        if allowed and g not in allowed:
            conflicts.append(f"We don't stock {g} GSM for {pname}. Available: {', '.join(map(str, allowed))} GSM. Which would you like?")
        else:
            found["paper_gsm"] = g

    # --- colour
    bw = bool(re.search(r"black\s*(and|&|n)\s*white|\bb\s*/?\s*&?\s*w\b|\bmonochrome\b|\bgreyscale\b", t))
    col = bool(re.search(r"\bfull\s*colou?r|\bcolou?r(ed)?\b|\bcmyk\b|\bmulti\s*colou?r", t)) and not bw
    if bw and re.search(r"full\s*colou?r", t):
        conflicts.append("You mentioned both full colour and black & white. Which one would you like?")
    elif bw:
        found["color"] = "Black & White"
    elif col:
        found["color"] = "Full Colour"

    # --- sides
    dbl = bool(re.search(r"double[\s-]*sided|both\s*sides|two[\s-]*sided|front\s*(and|&)\s*back|\bdouble\b", t))
    sgl = bool(re.search(r"single[\s-]*sided|one[\s-]*sided|one\s*side|\bsingle\b|front\s*only", t))
    if dbl and sgl:
        conflicts.append("You mentioned both single-sided and double-sided. Which one should we print?")
    elif dbl:
        found["sides"] = "Double-sided"
    elif sgl:
        found["sides"] = "Single-sided"

    # --- finishing
    if opts.get("finishing"):
        matte, gloss = "matte" in t or "matt " in t, bool(re.search(r"\bgloss(y)?\b", t))
        if matte and gloss:
            conflicts.append("You mentioned both matte and glossy lamination. Which finish do you prefer?")
        elif matte:
            found["finishing"] = "Matte Lamination"
        elif gloss:
            found["finishing"] = "Glossy Lamination"
        elif re.search(r"no\s+(lamination|finishing)|without\s+lamination|\bplain\b", t) or \
                (pending == "finishing" and re.search(r"^(no|none|nope|not needed|no thanks)\b", t)):
            found["finishing"] = "None"

    # --- folding
    if opts.get("folding"):
        if re.search(r"tri[\s-]*fold", t):
            found["folding"] = "Tri-fold"
        elif re.search(r"bi[\s-]*fold|half[\s-]*fold", t):
            found["folding"] = "Bi-fold"
        elif re.search(r"no\s+fold|without\s+fold|flat\b", t) or (pending == "folding" and re.search(r"^(no|none)\b", t)):
            found["folding"] = "None"

    # --- design
    if re.search(r"(have|got|ready|upload|send|own)\s+(my\s+|a\s+|the\s+)?(own\s+)?(design|file|artwork|pdf)|design (is )?ready|i'?ll upload", t):
        found["design"] = "Customer File"
    elif re.search(r"(need|want|require|create|make)\s+(a\s+|the\s+)?design|design (service|for me)|you design|design it", t):
        found["design"] = "Design Service"
    elif pending == "design":
        if re.search(r"^(yes|yeah|yep|i do|have)\b", t):
            found["design"] = "Customer File"
        elif re.search(r"^(no|nope|don'?t)\b", t):
            found["design"] = "Design Service"

    return {"fields": found, "conflicts": conflicts, "notes": notes}


def normalise(fields: dict, products: list[dict], current: dict, today: date) -> tuple[dict, list[str]]:
    """Validate LLM output against allowed options. Unknown values are dropped (never invented)."""
    clean, problems = {}, []
    pname = fields.get("product") or current.get("product")
    if fields.get("product"):
        p = next((p for p in products if p["name"].lower() == str(fields["product"]).lower()), None)
        if p:
            clean["product"] = p["name"]; pname = p["name"]
        else:
            problems.append(f"Sorry, we don't currently offer \"{fields['product']}\". We print: "
                            + ", ".join(p["name"] for p in products) + ".")
    pdef = next((p for p in products if p["name"] == pname), None)
    opts = pdef["options"] if pdef else {}
    if fields.get("quantity"):
        try:
            q = int(fields["quantity"])
            if 0 < q <= 1_000_000:
                clean["quantity"] = q
        except (TypeError, ValueError):
            pass
    for f in ("size", "color", "sides", "finishing", "folding", "design"):
        v = fields.get(f)
        if v in (None, "", "null"):
            continue
        allowed = opts.get(f) or {"design": ["Customer File", "Design Service"],
                                   "sides": ["Single-sided", "Double-sided"],
                                   "color": ["Full Colour", "Black & White"]}.get(f, [])
        m = _match_option(str(v), allowed) if allowed else None
        if m:
            clean[f] = m
    if fields.get("paper_gsm"):
        try:
            g = int(fields["paper_gsm"])
            allowed = [int(x) for x in opts.get("paper_gsm", [])]
            if not allowed or g in allowed:
                clean["paper_gsm"] = g
            else:
                problems.append(f"We don't stock {g} GSM for {pname}. Available: {', '.join(map(str, allowed))} GSM.")
        except (TypeError, ValueError):
            pass
    if fields.get("deadline_date"):
        try:
            d = date.fromisoformat(fields["deadline_date"])
            clean["requested_deadline"] = d.isoformat()
            clean["deadline"] = fields.get("deadline_text") or d.isoformat()
            if d < today:
                problems.append("The deadline you mentioned is in the past. Could you share a future date?")
                clean.pop("requested_deadline"); clean.pop("deadline")
        except ValueError:
            pass
    return clean, problems
