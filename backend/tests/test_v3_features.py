"""v3 features: invoices/payments, tracking, notifications, roles, scheduling, suppliers, insights,
agent escalation, artwork versions. Demo Mode (no LLM)."""
import io
from datetime import date, timedelta

import pymupdf
from PIL import Image
from conftest import login

FULL = "500 visiting cards, standard size, 300 gsm, full colour, single sided, no lamination, I have my own design, in 7 days"


def customer(c, email="cv3@example.com"):
    t = c.post("/api/customer/auth/register", json={"name": "Cara V", "email": email, "password": "secret123"}).json()["token"]
    return {"Authorization": f"Bearer {t}"}


def placed_order(c, h, shop="sri-lakshmi-printers", msg=FULL):
    conv = c.post("/api/customer/conversations", headers=h, json={"shop_slug": shop}).json()
    c.post(f"/api/customer/conversations/{conv['code']}/messages", headers=h, json={"message": msg})
    r = c.post(f"/api/customer/conversations/{conv['code']}/confirm", headers=h).json()
    return conv["code"], r["current_order"]["id"]


def approved(c, fulfilment="pickup", email="cv3@example.com"):
    h = customer(c, email)
    code, oid = placed_order(c, h)
    oh = login(c)
    r = c.post(f"/api/owner/orders/{oid}/approve", headers=oh, json={"fulfilment": fulfilment})
    assert r.status_code == 200, r.text
    return h, oh, oid, code


# ---------------------------------------------------------------- invoices & payments
def test_invoice_and_payments(client):
    h, oh, oid, _ = approved(client)
    b = client.get(f"/api/owner/orders/{oid}/billing", headers=oh).json()
    inv = b["invoice"]
    assert inv["number"].startswith("INV-") and inv["total"] == round(inv["subtotal"] * 1.18, 2)
    assert b["summary"]["status"] == "Pending"
    total = inv["total"]
    # charges: discount + delivery, tax recalculated
    b = client.put(f"/api/owner/orders/{oid}/invoice", headers=oh, json={"discount": 100, "delivery_charge": 50}).json()
    assert b["invoice"]["total"] == round((inv["subtotal"] - 100 + 50) * 1.18, 2)
    total = b["invoice"]["total"]
    # partial, overpay blocked, final
    r = client.post(f"/api/owner/orders/{oid}/payments", headers=oh, json={"amount": 300, "kind": "advance", "method": "UPI"})
    assert r.json()["summary"]["status"] == "Partially Paid"
    assert client.post(f"/api/owner/orders/{oid}/payments", headers=oh,
                       json={"amount": total, "kind": "final", "method": "Cash"}).status_code == 400
    r = client.post(f"/api/owner/orders/{oid}/payments", headers=oh,
                    json={"amount": round(total - 300, 2), "kind": "final", "method": "Cash"}).json()
    assert r["summary"]["status"] == "Paid" and r["summary"]["balance"] == 0 and len(r["payments"]) == 2
    # order staff may record payments but not refunds
    staff = login(client, "orders", "orders123")
    assert client.post(f"/api/owner/orders/{oid}/payments", headers=staff,
                       json={"amount": 10, "kind": "refund", "method": "Cash"}).status_code == 403
    r = client.post(f"/api/owner/orders/{oid}/payments", headers=oh, json={"amount": total, "kind": "refund", "method": "UPI"}).json()
    assert r["summary"]["status"] == "Refunded"
    # PDF for owner and for the right customer only
    pdf = client.get(f"/api/owner/orders/{oid}/invoice.pdf", headers=oh)
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")
    assert inv["number"] in pymupdf.open(stream=pdf.content, filetype="pdf")[0].get_text()
    assert client.get(f"/api/customer/orders/{oid}/invoice.pdf", headers=h).status_code == 200
    other = customer(client, "other@example.com")
    assert client.get(f"/api/customer/orders/{oid}/invoice.pdf", headers=other).status_code == 404
    d = client.get(f"/api/customer/orders/{oid}", headers=h).json()
    assert d["invoice"]["status"] == "Refunded" and len(d["invoice"]["payments"]) == 3


def test_no_payment_before_approval(client):
    h = customer(client)
    _, oid = placed_order(client, h)
    assert client.post(f"/api/owner/orders/{oid}/payments", headers=login(client),
                       json={"amount": 100, "kind": "advance", "method": "UPI"}).status_code == 409


# ---------------------------------------------------------------- tracking
def test_tracking_pickup_vs_delivery(client):
    h, oh, oid, _ = approved(client)
    t = client.get(f"/api/customer/orders/{oid}", headers=h).json()["tracking"]
    keys = [s["key"] for s in t["stages"]]
    assert "out" not in keys and "delivered" not in keys
    assert next(s for s in t["stages"] if s["key"] == "approved")["state"] == "current"
    assert client.post(f"/api/owner/orders/{oid}/status", headers=oh, json={"status": "In Production"}).status_code == 200
    for st in ("Quality Check", "Ready for Collection"):
        client.post(f"/api/owner/orders/{oid}/status", headers=oh, json={"status": st})
    assert client.post(f"/api/owner/orders/{oid}/status", headers=oh, json={"status": "Dispatched"}).status_code == 409
    h2, oh2, oid2, _ = approved(client, "delivery", "deliv@example.com")
    for st in ("In Production", "Quality Check", "Ready for Collection", "Dispatched", "Delivered"):
        assert client.post(f"/api/owner/orders/{oid2}/status", headers=oh2, json={"status": st}).status_code == 200
    t2 = client.get(f"/api/customer/orders/{oid2}", headers=h2).json()["tracking"]
    assert [s["state"] for s in t2["stages"] if s["key"] == "delivered"] == ["current"]
    assert all("at" in s for s in t2["stages"] if s["state"] == "done")
    assert all(s["state"] in ("done", "skipped", "current", "upcoming") for s in t2["stages"]) and t2["stages"][1]["state"] == "skipped"


# ---------------------------------------------------------------- notifications
def test_notifications_dedupe_and_prefs(client):
    h, oh, oid, _ = approved(client)
    client.post(f"/api/owner/orders/{oid}/approve", headers=oh, json={})  # repeat: idempotent
    ns = client.get("/api/customer/notifications", headers=h).json()["notifications"]
    assert sum(1 for n in ns if "approved your order" in n["message"]) == 1
    assert any(n["kind"] == "payment" for n in ns)  # invoice ready / payment pending
    client.put("/api/customer/notification-preferences", headers=h, json={"payment": False})
    assert not any(n["kind"] == "payment" for n in client.get("/api/customer/notifications", headers=h).json()["notifications"])
    prefs = client.get("/api/customer/notification-preferences", headers=h).json()
    assert {c["name"]: c["configured"] for c in prefs["channels"]} == {"in_app": True, "email": False, "whatsapp": False}
    # low stock alert for owner, once per item per day
    inv = client.get("/api/owner/inventory", headers=oh).json()["items"]
    item = next(i for i in inv if i["match_key"] == "paper:350")
    client.patch(f"/api/owner/inventory/{item['id']}", headers=oh, json={"quantity": 5})
    client.patch(f"/api/owner/inventory/{item['id']}", headers=oh, json={"quantity": 4})
    owner_ns = client.get("/api/owner/notifications?limit=100", headers=oh).json()["notifications"]
    assert sum(1 for n in owner_ns if n["kind"] == "inventory" and "350 GSM" in n["message"]) == 1
    assert client.post("/api/customer/notifications/read", headers=h).status_code == 200
    assert client.get("/api/customer/notifications", headers=h).json()["unread"] == 0


# ---------------------------------------------------------------- employees & permissions
def test_roles_and_employee_management(client):
    oh = login(client)
    prod = login(client, "staff", "staff123")
    mgr = login(client, "manager", "manager123")
    h = customer(client)
    _, oid = placed_order(client, h)
    assert client.post(f"/api/owner/orders/{oid}/approve", headers=prod, json={}).status_code == 403
    assert client.get("/api/owner/employees", headers=mgr).status_code == 403
    assert client.put("/api/owner/pricing", headers=mgr, json={"tax_percent": 5}).status_code == 403
    assert client.post(f"/api/owner/orders/{oid}/approve", headers=mgr, json={}).status_code == 200
    # owner adds an employee; can't create another owner
    assert client.post("/api/owner/employees", headers=oh, json={"username": "boss2", "full_name": "Boss Two",
                                                                  "password": "secret123", "role": "owner"}).status_code == 422
    r = client.post("/api/owner/employees", headers=oh, json={"username": "neha", "full_name": "Neha P",
                                                               "password": "secret123", "role": "production"})
    eid = r.json()["id"]
    eh = login(client, "neha", "secret123")
    assert client.get("/api/owner/orders", headers=eh).status_code == 200
    # self-promotion impossible: employees endpoints are owner-only
    assert client.patch(f"/api/owner/employees/{eid}", headers=eh, json={"role": "manager"}).status_code == 403
    me = client.get("/api/auth/me", headers=oh).json()["user"]
    owner_id = next(e["id"] for e in client.get("/api/owner/employees", headers=oh).json()["employees"] if e["role"] == "owner")
    assert client.patch(f"/api/owner/employees/{owner_id}", headers=oh, json={"active": False}).status_code == 400
    assert me["role"] == "owner"
    # deactivate -> existing session stops working, login refused
    client.patch(f"/api/owner/employees/{eid}", headers=oh, json={"active": False})
    assert client.get("/api/owner/orders", headers=eh).status_code == 401
    assert client.post("/api/auth/login", json={"username": "neha", "password": "secret123"}).status_code == 403
    # other shop can't touch this employee; activity log records who did what
    other = login(client, "saiowner", "owner123")
    assert client.patch(f"/api/owner/employees/{eid}", headers=other, json={"active": True}).status_code == 404
    log = client.get(f"/api/owner/activity-log", headers=oh).json()["entries"]
    assert any(e["action"] == "status_change" and e["actor"] == "Meera (Manager)" for e in log)


# ---------------------------------------------------------------- production scheduling
def test_tasks_calendar_and_status_link(client):
    h, oh, oid, _ = approved(client)
    cal = client.get("/api/owner/production/calendar?days=14", headers=oh).json()
    tasks = [t for d in cal["days"] for t in d["tasks"] if t["order_id"] == oid]
    assert tasks and all(t["machine"] == "Konica Digital Press" for t in tasks)
    assert cal["capacity_source"].startswith("1 printing machine")
    prod = login(client, "staff", "staff123")
    staff_id = next(e["id"] for e in cal["employees"] if e["name"].startswith("Ravi"))
    assert client.patch(f"/api/owner/production/tasks/{tasks[0]['id']}", headers=prod,
                        json={"assignee_id": staff_id}).status_code == 403  # can't re-plan
    assert client.patch(f"/api/owner/production/tasks/{tasks[0]['id']}", headers=oh,
                        json={"assignee_id": staff_id}).json()["assignee"].startswith("Ravi")
    r = client.patch(f"/api/owner/production/tasks/{tasks[0]['id']}", headers=prod, json={"status": "In Progress"})
    assert r.json()["order_status"] == "In Production"
    for t in tasks:
        client.patch(f"/api/owner/production/tasks/{t['id']}", headers=prod, json={"status": "Done"})
    assert client.get(f"/api/owner/orders/{oid}", headers=oh).json()["status"] == "Quality Check"


def test_schedule_conflicts(client):
    oh = login(client)
    cal = client.get("/api/owner/production/calendar?days=14", headers=oh).json()
    all_tasks = [t for d in cal["days"] for t in d["tasks"]]
    target = date.today() + timedelta(days=1)
    while target.weekday() == 6:
        target += timedelta(days=1)
    for t in all_tasks:  # pile everything onto one day -> capacity conflict
        client.patch(f"/api/owner/production/tasks/{t['id']}", headers=oh, json={"day": target.isoformat()})
    cal = client.get("/api/owner/production/calendar?days=14", headers=oh).json()
    assert any(c["type"] in ("capacity", "machine") for c in cal["conflicts"])


# ---------------------------------------------------------------- suppliers & purchases
def test_purchase_receive_updates_stock_once(client):
    oh = login(client)
    sup = client.get("/api/owner/suppliers", headers=oh).json()["suppliers"][0]
    inv = client.get("/api/owner/inventory", headers=oh).json()["items"]
    item = next(i for i in inv if i["match_key"] == "paper:300")
    po = client.post("/api/owner/purchases", headers=oh, json={"supplier_id": sup["id"], "items": [
        {"inventory_item_id": item["id"], "quantity": 500, "unit_cost": 2.4}]}).json()
    assert po["status"] == "Pending" and po["total_cost"] == 1200
    assert client.post(f"/api/owner/purchases/{po['id']}/receive", headers=oh).status_code == 200
    assert client.post(f"/api/owner/purchases/{po['id']}/receive", headers=oh).status_code == 409
    after = next(i for i in client.get("/api/owner/inventory", headers=oh).json()["items"] if i["id"] == item["id"])
    assert after["quantity"] == item["quantity"] + 500
    s = client.get("/api/owner/purchases", headers=oh).json()["summary"]
    assert s["spent_this_month"] >= 1200
    other = login(client, "saiowner", "owner123")
    assert client.post("/api/owner/purchases", headers=other, json={"supplier_id": sup["id"], "items": [
        {"inventory_item_id": item["id"], "quantity": 1, "unit_cost": 1}]}).status_code == 400
    assert client.post(f"/api/owner/purchases/{po['id']}/receive", headers=other).status_code == 404


# ---------------------------------------------------------------- insights
def test_insights_real_numbers_and_isolation(client):
    h, oh, oid, _ = approved(client)
    s = client.get("/api/owner/insights/summary?period=this_month", headers=oh).json()
    bill = client.get(f"/api/owner/orders/{oid}/billing", headers=oh).json()
    assert s["revenue"] >= bill["invoice"]["total"]
    a = client.post("/api/owner/insights/ask", headers=oh, json={"question": "What were my total sales this month?"}).json()
    assert a["tool"] == "total_sales" and f"{s['revenue']:,.2f}" in a["answer"]
    a = client.post("/api/owner/insights/ask", headers=oh, json={"question": "Which customers have pending payments?"}).json()
    assert a["tool"] == "pending_payment_customers" and "Cara V" in a["answer"]
    a = client.post("/api/owner/insights/ask", headers=oh, json={"question": "What's the weather in Delhi?"}).json()
    assert a["tool"] is None and "only answer from your shop" in a["answer"]
    other = login(client, "abcowner", "owner123")
    o = client.get("/api/owner/insights/summary?period=all_time", headers=other).json()
    assert o["revenue"] == 0 and o["pending_payments"] == []
    assert client.get("/api/owner/insights/summary", headers=login(client, "staff", "staff123")).status_code == 403


# ---------------------------------------------------------------- agent escalation
def test_agent_escalates_unsupported_and_human(client):
    h = customer(client)
    conv = client.post("/api/customer/conversations", headers=h, json={"shop_slug": "sri-sai-printers"}).json()
    r = client.post(f"/api/customer/conversations/{conv['code']}/messages", headers=h,
                    json={"message": "I need 200 brochures"}).json()
    assert "doesn't list" in r["reply"] and "Visiting Cards" in r["reply"]
    assert r["conversation"]["current_order"]["needs_attention"] is True
    sai = login(client, "saiowner", "owner123")
    ns = client.get("/api/owner/notifications", headers=sai).json()["notifications"]
    assert any(n["kind"] == "attention" for n in ns) and any(n["kind"] == "enquiry" for n in ns)
    r = client.post(f"/api/customer/conversations/{conv['code']}/messages", headers=h,
                    json={"message": "can I talk to a human please"}).json()
    assert "team to reply" in r["reply"]


# ---------------------------------------------------------------- artwork
def _png(w, h):
    b = io.BytesIO(); Image.new("RGB", (w, h)).save(b, "PNG"); return b.getvalue()


def test_artwork_versions_and_review(client):
    h = customer(client)
    code, oid = placed_order(client, h)
    up = lambda data: client.post(f"/api/customer/conversations/{code}/files", headers=h,
                                  files={"file": ("card.png", data, "image/png")})
    r1 = up(_png(200, 114)).json()["report"]
    assert r1["errors"] >= 1 and any(c["status"] == "not_checked" for c in r1["checks"])
    assert any(c["fix"] for c in r1["checks"] if c["status"] == "error")
    up(_png(1050, 600))
    oh = login(client)
    files = client.get(f"/api/owner/orders/{oid}", headers=oh).json()["files"]
    assert [f["version"] for f in files] == [2, 1] and files[1]["superseded"] and not files[0]["superseded"]
    assert client.post(f"/api/owner/orders/{oid}/artwork/{files[1]['id']}/review", headers=oh,
                       json={"decision": "approved"}).status_code == 400  # old version
    assert client.post(f"/api/owner/orders/{oid}/artwork/{files[0]['id']}/review", headers=oh,
                       json={"decision": "changes_requested"}).status_code == 400  # needs a note
    r = client.post(f"/api/owner/orders/{oid}/artwork/{files[0]['id']}/review", headers=oh,
                    json={"decision": "changes_requested", "note": "Logo is cut off"})
    assert r.json()["files"][0]["review_status"] == "Changes requested"
    assert any("Logo is cut off" in n["message"] for n in client.get("/api/customer/notifications", headers=h).json()["notifications"])
    assert client.get(f"/api/owner/files/{files[0]['id']}", headers=oh).status_code == 200
    assert client.get(f"/api/owner/files/{files[0]['id']}", headers=login(client, "saiowner", "owner123")).status_code == 404
