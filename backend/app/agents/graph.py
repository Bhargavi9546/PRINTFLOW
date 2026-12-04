"""LangGraph orchestrator: the agentic workflow for one customer message.

intake -> requirements --(conflict)--> clarify -> END
                       --(missing)---> ask -> END
                       --(confirm)---> confirm -> END
                       --(complete)--> quotation -> inventory -> scheduling -> order_management -> present_quote -> END

Every node writes a real AgentEvent row, which the owner's Agent Activity panel shows.
Business tools (pricing, inventory, scheduling, order service) are deterministic Python."""
import re
import uuid
from datetime import date
from typing import TypedDict, Any

from langgraph.graph import StateGraph, END
from sqlalchemy.orm import Session

from ..config import settings
from ..models import Order, Product, Business, ConversationMessage
from ..services import pricing, inventory, scheduling, orders as order_svc
from . import extraction, llm

IMMUTABLE_STATUSES = {"Awaiting Owner Approval", "Design Pending", "Approved for Production", "In Production",
                      "Quality Check", "Ready for Collection", "Dispatched", "Completed", "Cancelled"}
INFO_TOPICS = {
    "address": re.compile(r"\b(address|location|located|where (are|is) (you|the shop)|directions?)\b", re.I),
    "hours": re.compile(r"\b(timings?|hours|open(ing)?|clos(e|ing)|working days?)\b", re.I),
    "contact": re.compile(r"\b(contact|phone|call you|mobile number|whatsapp|e-?mail)\b", re.I),
    "services": re.compile(r"\b(services|what (do|can) you (print|make|offer)|products|what you offer)\b", re.I),
    "prices": re.compile(r"\b(price list|rate card|rates|how much (do you|does it) charge)\b", re.I),
}
# Common print jobs. If a customer asks for one the shop does not list, the agent says so and escalates.
COMMON_PRODUCTS = ["flex banner", "banner", "poster", "sticker", "wedding card", "invitation card", "letterhead",
                   "t-shirt", "tshirt", "mug", "calendar", "envelope", "bill book", "id card", "standee", "booklet",
                   "certificate", "menu card", "visiting card", "business card", "brochure", "flyer", "leaflet"]
HUMAN_RE = re.compile(r"\b(talk|speak|chat) (to|with) (a |the )?(human|person|owner|someone|staff)|\bcall me\b|real person", re.I)
MAX_SAME_QUESTION = 3
CONFIRM_RE = re.compile(r"^(yes[,! ]*)?(i\s+)?(confirm|accept|go ahead|place (the |my )?order|proceed|book it)", re.I)


class OrderState(TypedDict, total=False):
    run_id: str
    order_id: int
    business_id: int
    message: str
    mode: str                 # "ai" | "demo"
    spec: dict
    extracted: dict
    conflicts: list[str]
    notes: list[str]
    missing: list[str]
    changed: list[str]
    intent: str               # "update" | "confirm"
    quote: dict
    inventory: dict
    schedule: dict
    reply: str
    reply_source: str
    route: str
    structured: dict | None
    info_topics: list[str]
    escalation: str | None


def _ctx(config) -> tuple[Session, Order, Business]:
    c = config["configurable"]
    return c["db"], c["order"], c["business"]


def _products(db: Session, business_id: int) -> list[dict]:
    return [{"name": p.name, "slug": p.slug, "keywords": p.keywords, "options": p.options,
             "required": p.required_fields}
            for p in db.query(Product).filter_by(business_id=business_id, active=True).all()]


# ---------------------------------------------------------------- nodes
def intake_node(state: OrderState, config) -> OrderState:
    db, order, business = _ctx(config)
    products = _products(db, business.id)
    current = dict(order.spec.data or {})
    today = date.today()
    mode = "ai" if settings.ai_enabled else "demo"
    extracted, conflicts, notes, wants_confirm = {}, [], [], False
    if state.get("structured") is not None:  # order form: fields were already validated by the server
        extracted = dict(state["structured"])
        order_svc.agent_event(db, order, state["run_id"], "Order Intake Agent",
                              f"Received order form with {len([k for k in extracted if k != 'requested_deadline'])} field(s) "
                              f"from the {order.channel.replace('_', ' ')} channel", extracted=extracted)
        return {"extracted": extracted, "conflicts": [], "notes": [], "mode": "form", "intent": "update",
                "info_topics": [], "escalation": None}
    if mode == "ai":
        try:
            history = [f"{m.role}: {m.content}" for m in
                       db.query(ConversationMessage).filter_by(order_id=order.id).order_by(ConversationMessage.id)]
            raw = llm.extract(state["message"], products, current, order.pending_field, today.isoformat(), history)
            extracted, problems = extraction.normalise(raw, products, current, today)
            conflicts = list(raw.get("contradictions") or []) + problems
            wants_confirm = bool(raw.get("wants_to_confirm"))
        except Exception as e:
            mode = "demo"  # graceful fallback, labelled honestly
            order_svc.agent_event(db, order, state["run_id"], "Order Intake Agent",
                                  "LLM unavailable, switched to deterministic Demo Mode for this message",
                                  error=str(e)[:200])
    if mode == "demo":
        r = extraction.demo_extract(state["message"], products, current, order.pending_field, today)
        extracted, conflicts, notes = r["fields"], r["conflicts"], r["notes"]
        wants_confirm = bool(CONFIRM_RE.search(state["message"].strip()))
    intent = "confirm" if (wants_confirm and not extracted and order.status == "Awaiting Customer Confirmation") else "update"
    info_topics = [k for k, rx in INFO_TOPICS.items() if rx.search(state["message"])]
    if info_topics and not extracted and intent != "confirm":
        intent = "info"
    escalation = None
    low = state["message"].lower()
    if HUMAN_RE.search(state["message"]):
        escalation = "Customer asked to talk to a person"
    elif not extracted.get("product"):
        offered = [k for p in products for k in p["keywords"]] + [p["name"].lower() for p in products]
        asked = next((w for w in COMMON_PRODUCTS if re.search(rf"\b{re.escape(w)}s?\b", low)), None)
        if asked and not any(o in low for o in offered):
            escalation = f"Customer asked for '{asked}', which this shop does not list"
    if escalation:
        intent = "escalate"
    fields = [k for k in extracted if k != "requested_deadline"]
    order_svc.agent_event(db, order, state["run_id"], "Order Intake Agent",
                          f"Extracted {len(fields)} specification(s) from customer message"
                          + (f": {', '.join(fields)}" if fields else ""),
                          mode=mode, extracted=extracted)
    return {"extracted": extracted, "conflicts": conflicts, "notes": notes, "mode": mode, "intent": intent,
            "info_topics": info_topics, "escalation": escalation}


def requirements_node(state: OrderState, config) -> OrderState:
    db, order, business = _ctx(config)
    products = _products(db, business.id)
    spec = dict(order.spec.data or {})
    before = dict(spec)
    new = state.get("extracted", {})
    if new.get("product") and new["product"] != spec.get("product"):
        # product changed: keep only fields that still apply
        pdef = next(p for p in products if p["name"] == new["product"])
        spec = {k: v for k, v in spec.items() if k in pdef["required"] or k in ("quantity", "deadline", "requested_deadline")}
    spec.update({k: v for k, v in new.items() if v not in (None, "")})
    pdef = next((p for p in products if p["name"] == spec.get("product")), None)
    if not pdef:
        missing = ["product"]
    else:
        missing = [f for f in pdef["required"] if spec.get(f) in (None, "")]
    changed = [k for k in spec if before.get(k) != spec.get(k) and k != "requested_deadline"]
    order.spec.data = spec
    if spec.get("requested_deadline"):
        order.requested_deadline = date.fromisoformat(spec["requested_deadline"])
    conflicts = state.get("conflicts", [])
    if state.get("intent") == "confirm":
        route = "confirm"
    elif state.get("intent") == "info":
        route = "info"
    elif state.get("intent") == "escalate":
        route = "escalate"
    elif conflicts:
        route = "clarify"
    elif missing:
        route = "ask"
    else:
        route = "quote"
    if route == "ask" and missing:
        from ..models import AgentEvent
        asked = db.query(AgentEvent).filter(AgentEvent.order_id == order.id,
                                            AgentEvent.action.like(f"Requested clarification for '{missing[0]}'%")).count()
        if asked >= MAX_SAME_QUESTION:
            route = "escalate"
            state["escalation"] = f"Could not get '{missing[0]}' after {asked} tries"
    detail = f"Detected {len(missing)} missing field(s)" + (f": {', '.join(missing)}" if missing else " — specification complete")
    if conflicts:
        detail = f"Detected {len(conflicts)} contradiction(s) or invalid value(s) needing clarification"
    order_svc.agent_event(db, order, state["run_id"], "Requirement Collection Agent", detail,
                          missing=missing, changed=changed, route=route)
    return {"spec": spec, "missing": missing, "changed": changed, "route": route, "escalation": state.get("escalation")}


def _ask_text(state, order, products, field):
    spec = state["spec"]
    opts = next((p["options"] for p in products if p["name"] == spec.get("product")), {})
    if field == "product":
        return "Happy to help! What would you like to print? We offer " + ", ".join(p["name"] for p in products) + ".", "demo"
    template = extraction.question_for(field, spec.get("product"), opts)
    if state.get("mode") == "ai":
        try:
            return llm.phrase_question(spec.get("product"), field, template, spec), "llm"
        except Exception:
            pass
    return template, "demo"


def ask_node(state: OrderState, config) -> OrderState:
    db, order, business = _ctx(config)
    products = _products(db, business.id)
    field = state["missing"][0]
    q, src = _ask_text(state, order, products, field)
    ack = ""
    got = [extraction.FIELD_META[k]["label"].lower() for k in state.get("changed", []) if k in extraction.FIELD_META]
    if got and src == "demo":
        ack = "Got it — noted your " + ", ".join(got) + ". "
    elif state.get("changed") and "product" in state["changed"] and src == "demo":
        ack = f"Sure, {state['spec']['product'].lower()}! "
    notes = " ".join(state.get("notes", []))
    reply = (ack + (notes + " " if notes else "") + q).strip()
    order.pending_field = field if field != "product" else None
    if order.status in ("New Enquiry", "Awaiting Customer Confirmation", "Awaiting Quotation"):
        order_svc.set_status(db, order, "Collecting Requirements", "Requirement Collection Agent")
    order_svc.agent_event(db, order, state["run_id"], "Customer Communication Agent",
                          f"Requested clarification for '{field}' ({len(state['missing'])} field(s) still missing)",
                          source=src)
    if field != "product":
        order_svc.notify(db, order, "customer", "missing_info",
                         f"{business.name} needs one more detail for {order.enquiry_ref}: {extraction.FIELD_META[field]['label']}.",
                         event_key=f"missing:{order.id}:{field}")
    return {"reply": reply, "reply_source": src}


def clarify_node(state: OrderState, config) -> OrderState:
    db, order, business = _ctx(config)
    reply = " ".join(state["conflicts"])
    if order.status == "New Enquiry":
        order_svc.set_status(db, order, "Collecting Requirements", "Requirement Collection Agent")
    order_svc.agent_event(db, order, state["run_id"], "Customer Communication Agent",
                          "Asked the customer to resolve contradictory or invalid requirements",
                          conflicts=state["conflicts"])
    return {"reply": reply, "reply_source": "demo" if state.get("mode") == "demo" else "llm"}


def quotation_node(state: OrderState, config) -> OrderState:
    db, order, business = _ctx(config)
    product = db.query(Product).filter_by(business_id=business.id, name=state["spec"]["product"]).one()
    try:
        quote = pricing.calculate_quote(db, business, product, state["spec"])
    except pricing.PricingError as e:
        order_svc.agent_event(db, order, state["run_id"], "Quotation Agent", f"Could not price order: {e}")
        flag_attention(db, order, f"Missing price: {e}")
        return {"quote": {"error": str(e)}}
    reason = "Initial quotation"
    if order.quotation and order.quotation.versions:
        labels = [extraction.FIELD_META.get(k, {"label": k})["label"] for k in state.get("changed", [])]
        reason = "Customer changed " + ", ".join(labels) if labels else "Recalculated"
    v = order_svc.save_quote_version(db, order, quote, state["spec"], reason, "Quotation Agent")
    order_svc.agent_event(db, order, state["run_id"], "Quotation Agent",
                          f"Calculated quotation v{v.version} with the pricing engine: ₹{v.total:,.2f} (incl. {v.tax_percent:g}% tax)",
                          total=v.total, version=v.version)
    return {"quote": {**quote, "version": v.version}}


def inventory_node(state: OrderState, config) -> OrderState:
    db, order, business = _ctx(config)
    product = db.query(Product).filter_by(business_id=business.id, name=state["spec"]["product"]).one()
    inv = inventory.check_availability(db, business.id, product, state["spec"])
    msg = ("Verified material availability: all materials in stock" if inv["sufficient"] else
           "Material shortage: " + "; ".join(f"{s['label']} needs {s['needed']:g} {s['unit']}, {s['available']:g} available"
                                             for s in inv["shortages"]))
    order_svc.agent_event(db, order, state["run_id"], "Inventory Management Agent", msg, sufficient=inv["sufficient"])
    return {"inventory": inv}


def scheduling_node(state: OrderState, config) -> OrderState:
    db, order, business = _ctx(config)
    product = db.query(Product).filter_by(business_id=business.id, name=state["spec"]["product"]).one()
    sched = scheduling.plan(db, business, product, state["spec"], state["inventory"]["sufficient"], order_id=order.id)
    msg = (f"Evaluated production feasibility: {sched['estimated_minutes']:g} min of work, "
           f"estimated completion {sched['estimated_completion']}")
    if sched["deadline_conflict"]:
        msg += f" — CONFLICT with requested {sched['requested_deadline']}"
    order_svc.agent_event(db, order, state["run_id"], "Production Scheduling Agent", msg,
                          feasible=sched["feasible"], conflict=sched["deadline_conflict"])
    return {"schedule": sched}


def order_management_node(state: OrderState, config) -> OrderState:
    db, order, business = _ctx(config)
    sched, inv = state["schedule"], state["inventory"]
    order.estimated_deadline = date.fromisoformat(sched["estimated_completion"])
    order.feasibility = {"inventory": inv, "schedule": sched}
    order.pending_field = None
    if order.status != "Awaiting Customer Confirmation":
        order_svc.set_status(db, order, "Awaiting Customer Confirmation", "Order Management Agent",
                             "Quotation ready for customer review")
    flags = []
    if not inv["sufficient"]:
        flags.append("material shortage")
    if sched["deadline_conflict"]:
        flags.append("deadline conflict")
    order_svc.agent_event(db, order, state["run_id"], "Order Management Agent",
                          "Prepared order summary for customer confirmation" + (f" (flags: {', '.join(flags)})" if flags else ""),
                          flags=flags)
    order_svc.notify(db, order, "customer", "quotation",
                     f"Quotation v{state['quote']['version']} is ready: ₹{state['quote']['total']:,.2f}")
    return {}


def present_quote_node(state: OrderState, config) -> OrderState:
    db, order, business = _ctx(config)
    q, s, inv = state["quote"], state.get("schedule"), state.get("inventory")
    if "error" in q:
        return {"reply": f"I have all the details, but I couldn't calculate a price: {q['error']}. "
                         "The shop owner has been notified.", "reply_source": "system"}
    spec = state["spec"]
    lines = [f"Here's your estimated quotation (v{q['version']}) for {spec['quantity']} {spec['product']}, "
             f"calculated from {business.name}'s price list:",
             f"Estimated total: ₹{q['total']:,.2f}" + (f" (incl. {q['tax_percent']:g}% GST)." if q['tax_percent'] else "."),
             f"Estimated completion: {s['estimated_completion']} (requested: {spec.get('deadline', '—')})."]
    if s["deadline_conflict"]:
        lines.append(f"⚠ Our current workload means we can't promise your requested date. "
                     f"The earliest we estimate is {s['suggested_date']}.")
    if not inv["sufficient"]:
        names = ", ".join(x["label"] for x in inv["shortages"])
        lines.append(f"⚠ We are short on {names} and will need to restock first, which may delay your order.")
    lines.append("This is an estimate: the price and date become final only when the shop approves your order. "
                 "Reply \"confirm\" or use the Confirm button to send it for approval, or tell me what to change.")
    order_svc.agent_event(db, order, state["run_id"], "Customer Communication Agent",
                          "Sent quotation and estimated delivery date to customer")
    return {"reply": " ".join(lines), "reply_source": "system"}


def confirm_node(state: OrderState, config) -> OrderState:
    db, order, business = _ctx(config)
    order_svc.customer_confirm(db, order)
    order_svc.agent_event(db, order, state["run_id"], "Order Management Agent",
                          "Customer confirmed quotation; order queued for owner approval (human checkpoint)"
                          + (f" — possible duplicate of {order.duplicate_of}" if order.duplicate_of else ""))
    return {"reply": "Thank you! Your order has been sent to the shop owner for approval. "
                     f"Your reference is {order.enquiry_ref}. You'll see updates here.", "reply_source": "system"}


def info_node(state: OrderState, config) -> OrderState:
    """Answers questions about THIS shop only, from fields its owner saved. Never invents missing info."""
    db, order, business = _ctx(config)
    products = _products(db, business.id)
    parts, missing = [], []
    for t in state.get("info_topics", []):
        if t == "address":
            loc = ", ".join(x for x in (business.address, business.city, business.pincode) if x)
            parts.append(f"{business.name} is at {loc}.") if loc else missing.append("address")
        elif t == "hours":
            parts.append(f"Opening hours: {business.opening_hours}.") if business.opening_hours else missing.append("opening hours")
        elif t == "contact":
            c = " · ".join(x for x in (business.phone, business.email) if x)
            parts.append(f"You can contact the shop at {c}.") if c else missing.append("contact details")
        elif t == "services":
            parts.append(f"{business.name} prints: " + ", ".join(p["name"] for p in products) + "." if products
                         else "This shop hasn't listed any printing services yet.")
        elif t == "prices":
            parts.append("I don't share a fixed rate card, but I calculate an exact itemised quote from this shop's "
                         "price list as soon as I know your requirements.")
    if missing:
        parts.append(f"The shop hasn't added its {', '.join(missing)} yet, so I can't confirm that. "
                     "Please ask the shop owner directly.")
    if order.pending_field:
        spec = state.get("spec", {})
        opts = next((p["options"] for p in products if p["name"] == spec.get("product")), {})
        parts.append("Back to your order: " + extraction.question_for(order.pending_field, spec.get("product"), opts))
    order_svc.agent_event(db, order, state["run_id"], "Customer Communication Agent",
                          f"Answered shop information question ({', '.join(state.get('info_topics', []))}) from {business.name}'s saved profile",
                          missing=missing)
    return {"reply": " ".join(parts), "reply_source": "system"}


def flag_attention(db, order, reason: str):
    order.needs_attention, order.attention_reason = True, reason
    order_svc.notify(db, order, "owner", "attention", f"{order.enquiry_ref} needs your help: {reason}",
                     event_key=f"attention:{order.id}:{abs(hash(reason)) % 10**8}")


def escalate_node(state: OrderState, config) -> OrderState:
    """Hands the conversation to a person instead of guessing."""
    db, order, business = _ctx(config)
    reason = state.get("escalation") or "Unclear request"
    products = _products(db, business.id)
    flag_attention(db, order, reason)
    if "does not list" in reason:
        reply = (f"{business.name} doesn't list that service. They currently offer: "
                 + ", ".join(p["name"] for p in products) + ". Would one of these work? "
                 "I've also told the shop owner, in case they can help with your request.")
    elif "person" in reason:
        reply = f"Sure. I've asked {business.name}'s team to reply to you here. You can keep adding details meanwhile."
    else:
        reply = ("I'm having trouble understanding this detail, so I've asked the shop owner to help. "
                 "They'll reply here. You can also rephrase it, for example: \"300 GSM\".")
    order_svc.agent_event(db, order, state["run_id"], "Order Management Agent",
                          f"Escalated to the shop owner: {reason}", reason=reason)
    return {"reply": reply, "reply_source": "system"}


def _route(state: OrderState) -> str:
    return state["route"]


def build_graph():
    g = StateGraph(OrderState)
    for name, fn in [("intake", intake_node), ("requirements", requirements_node), ("ask", ask_node),
                     ("clarify", clarify_node), ("quotation", quotation_node), ("inventory", inventory_node),
                     ("scheduling", scheduling_node), ("order_management", order_management_node),
                     ("present_quote", present_quote_node), ("confirm", confirm_node), ("info", info_node),
                     ("escalate", escalate_node)]:
        g.add_node(name, fn)
    g.set_entry_point("intake")
    g.add_edge("intake", "requirements")
    g.add_conditional_edges("requirements", _route,
                            {"ask": "ask", "clarify": "clarify", "quote": "quotation", "confirm": "confirm", "info": "info", "escalate": "escalate"})
    # if the price can't be calculated (missing shop price rule), stop here: no stock/schedule/order prep
    g.add_conditional_edges("quotation", lambda st: "present_quote" if "error" in st.get("quote", {}) else "inventory",
                            {"present_quote": "present_quote", "inventory": "inventory"})
    g.add_edge("inventory", "scheduling")
    g.add_edge("scheduling", "order_management")
    g.add_edge("order_management", "present_quote")
    for n in ("ask", "clarify", "present_quote", "confirm", "info", "escalate"):
        g.add_edge(n, END)
    return g.compile()


GRAPH = build_graph()


def run_turn(db: Session, order: Order, business: Business, message: str, structured: dict | None = None) -> dict:
    """Process one customer message through the agent graph, inside one DB transaction."""
    run_id = uuid.uuid4().hex[:10]
    if order.status == "New Enquiry":
        order_svc.notify(db, order, "owner", "enquiry", f"New enquiry {order.enquiry_ref} from {order.customer.name}: \"{message[:80]}\"",
                         event_key=f"enquiry:{order.id}")
    order_svc.add_message(db, order, "customer", message, "customer")
    if order.status in IMMUTABLE_STATUSES:
        reply = (f"Your order is currently '{order.status}', so it can't be changed in chat. "
                 "Please contact the shop directly if something needs to change, or start a new order.")
        order_svc.add_message(db, order, "agent", reply, "system")
        db.commit()
        return {"reply": reply, "source": "system", "mode": "ai" if settings.ai_enabled else "demo", "run_id": run_id}
    result: dict[str, Any] = GRAPH.invoke(
        {"run_id": run_id, "order_id": order.id, "business_id": business.id, "message": message, "structured": structured},
        config={"configurable": {"db": db, "order": order, "business": business}},
    )
    order_svc.add_message(db, order, "agent", result["reply"], result.get("reply_source", "demo"))
    db.commit()
    return {"reply": result["reply"], "source": result.get("reply_source"), "mode": result.get("mode"),
            "run_id": run_id, "route": result.get("route")}


def graph_diagram() -> str:
    return GRAPH.get_graph().draw_mermaid()
