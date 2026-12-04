"""End-to-end tests of the agent workflow and business rules (Demo Mode, no LLM)."""
import io
from PIL import Image
import pymupdf
from conftest import login, start, say

VC_FLOW = ["Hi, I need 500 visiting cards by tomorrow.", "Standard", "300 GSM", "Full colour, double sided",
           "Matte lamination", "I have my own design file"]


def run_vc(c, contact="9000000001"):
    ref, tok = start(c, contact=contact)
    for m in VC_FLOW:
        out = say(c, ref, tok, m)
    return ref, tok, out


def test_extraction_does_not_invent(client):
    ref, tok = start(client)
    out = say(client, ref, tok, "Hi, I need 500 visiting cards by tomorrow.")
    spec = out["order"]["spec"]
    assert spec["product"] == "Visiting Cards" and spec["quantity"] == 500 and spec["deadline"] == "Tomorrow"
    for f in ("size", "paper_gsm", "color", "sides", "finishing", "design"):
        assert f not in spec
    assert "size" in out["reply"].lower()
    assert out["order"]["pending_field"] == "size"


def test_full_demo_scenario(client):
    ref, tok, out = run_vc(client)
    o = out["order"]
    assert o["status"] == "Awaiting Customer Confirmation"
    q = o["quotation"]
    assert q["version"] == 1
    # deterministic: 200 + 250 colour + 150 double + 150 paper + 175 matte = 925, +25% urgent, +18% tax
    assert q["subtotal"] == 1156.25 and q["total"] == 1364.37
    assert o["feasibility"]["inventory"]["sufficient"] is True
    # customer confirms (twice: duplicate submission is harmless)
    r = client.post(f"/api/public/enquiries/{ref}/confirm", json={"token": tok})
    r = client.post(f"/api/public/enquiries/{ref}/confirm", json={"token": tok})
    assert r.status_code == 200 and r.json()["status"] == "Awaiting Owner Approval"

    h = login(client)
    pending = client.get("/api/owner/approvals", headers=h).json()["orders"]
    order = next(p for p in pending if p["enquiry_ref"] == ref)
    stock_before = {i["name"]: i["quantity"] for i in client.get("/api/owner/inventory", headers=h).json()["items"]}
    r = client.post(f"/api/owner/orders/{order['id']}/approve", headers=h, json={"note": "OK"})
    assert r.status_code == 200, r.text
    code = r.json()["order_code"]
    assert code.startswith("PF-") and r.json()["status"] == "Approved for Production"
    stock_after = {i["name"]: i["quantity"] for i in client.get("/api/owner/inventory", headers=h).json()["items"]}
    assert stock_after["Art Card 300 GSM (12×18 in)"] < stock_before["Art Card 300 GSM (12×18 in)"]

    for s in ("In Production", "Quality Check", "Ready for Collection"):
        assert client.post(f"/api/owner/orders/{order['id']}/status", headers=h, json={"status": s}).status_code == 200
    assert client.get(f"/api/public/track/{code}").status_code == 404  # an order ID alone reveals nothing
    t = client.get(f"/api/public/track/{code}?phone=9000000001").json()
    assert t["status"] == "Ready for Collection" and t["progress"] == 90
    assert "contact" not in str(t).lower()
    acts = client.get(f"/api/owner/activity?order_id={order['id']}", headers=h).json()["events"]
    agents = {e["agent"] for e in acts}
    assert {"Order Intake Agent", "Requirement Collection Agent", "Quotation Agent", "Inventory Management Agent",
            "Production Scheduling Agent", "Order Management Agent", "Customer Communication Agent"} <= agents


def test_multiple_specs_in_one_message(client):
    ref, tok = start(client)
    out = say(client, ref, tok, "1000 business cards, standard size, 350 gsm, full colour, single sided, glossy, "
                                "I have my own design, in 7 days")
    assert out["order"]["status"] == "Awaiting Customer Confirmation"
    labels = [i["label"] for i in out["order"]["quotation"]["line_items"]]
    assert any("Bulk discount" in l for l in labels) and not any("Urgent" in l for l in labels)


def test_contradiction_is_clarified(client):
    ref, tok = start(client)
    out = say(client, ref, tok, "500 visiting cards single sided and double sided")
    assert "single-sided and double-sided" in out["reply"]
    assert "sides" not in out["order"]["spec"]


def test_modification_creates_new_version(client):
    ref, tok, out = run_vc(client)
    out = say(client, ref, tok, "Actually change quantity to 1000")
    o = out["order"]
    assert o["spec"]["quantity"] == 1000 and o["quotation"]["version"] == 2
    detail_versions = client.get(f"/api/public/enquiries/{ref}?token={tok}").json()["quotation_versions"]
    assert [v["version"] for v in detail_versions] == [1, 2]
    assert "Quantity" in detail_versions[1]["reason"]


def test_brochure_inventory_shortage(client):
    ref, tok = start(client)
    out = say(client, ref, tok, "I need 1000 A4 tri-fold brochures on 170 gsm, full colour, I have the design, needed in 10 days")
    o = out["order"]
    assert o["feasibility"]["inventory"]["sufficient"] is False
    assert "short" in out["reply"].lower()
    client.post(f"/api/public/enquiries/{ref}/confirm", json={"token": tok})
    h = login(client)
    oid = o["id"]
    r = client.post(f"/api/owner/orders/{oid}/approve", headers=h, json={})
    assert r.status_code == 409  # never auto-approved with insufficient stock
    # restock, then approval works (inventory changes affect checks)
    inv = client.get("/api/owner/inventory", headers=h).json()["items"]
    paper = next(i for i in inv if i["match_key"] == "paper:170")
    client.patch(f"/api/owner/inventory/{paper['id']}", headers=h, json={"add": 1000})
    r = client.post(f"/api/owner/orders/{oid}/approve", headers=h, json={})
    assert r.status_code == 200 and r.json()["status"] == "Approved for Production"


def test_flyer_deadline_conflict(client):
    ref, tok = start(client)
    out = say(client, ref, tok, "5000 A5 flyers on 130 gsm, full colour double sided, by tomorrow. I have my own design.")
    sched = out["order"]["feasibility"]["schedule"]
    assert sched["deadline_conflict"] is True and sched["suggested_date"]
    assert out["order"]["estimated_deadline"] > out["order"]["requested_deadline"]
    assert "can't promise" in out["reply"]


def test_pricing_config_changes_quote(client):
    h = login(client)
    pricing = client.get("/api/owner/pricing", headers=h).json()
    vc = next(p for p in pricing["products"] if p["name"] == "Visiting Cards")
    base = next(r for r in vc["rules"] if r["key"] == "base_charge")
    assert client.put("/api/owner/pricing", headers=h, json={"rules": [{"id": base["id"], "value": 400}]}).status_code == 200
    ref, tok, out = run_vc(client)
    assert out["order"]["quotation"]["subtotal"] == (925 + 200) * 1.25


def test_roles_and_isolation(client):
    staff = login(client, "staff", "staff123")
    pending = client.get("/api/owner/approvals", headers=staff).json()["orders"]
    assert pending
    assert client.post(f"/api/owner/orders/{pending[0]['id']}/approve", headers=staff, json={}).status_code == 403
    assert client.put("/api/owner/pricing", headers=staff, json={"tax_percent": 5}).status_code == 403
    other = login(client, "coastal", "coastal123")
    assert client.get("/api/owner/orders", headers=other).json()["orders"] == []
    assert client.get(f"/api/owner/orders/{pending[0]['id']}", headers=other).status_code == 404
    assert client.get("/api/owner/orders").status_code == 401


def test_wrong_token_cannot_read_enquiry(client):
    ref, tok = start(client)
    assert client.get(f"/api/public/enquiries/{ref}?token=wrong").status_code == 404


def test_request_changes_and_reject(client):
    ref, tok, _ = run_vc(client)
    client.post(f"/api/public/enquiries/{ref}/confirm", json={"token": tok})
    h = login(client)
    oid = next(o for o in client.get("/api/owner/approvals", headers=h).json()["orders"] if o["enquiry_ref"] == ref)["id"]
    r = client.post(f"/api/owner/orders/{oid}/request-changes", headers=h, json={"note": "Please choose 350 GSM"})
    assert r.json()["status"] == "Collecting Requirements"
    out = say(client, ref, tok, "ok make it 350 gsm")
    assert out["order"]["status"] == "Awaiting Customer Confirmation" and out["order"]["quotation"]["version"] == 2


def test_owner_quote_adjustment_requires_reconfirm(client):
    ref, tok, _ = run_vc(client)
    client.post(f"/api/public/enquiries/{ref}/confirm", json={"token": tok})
    h = login(client)
    oid = next(o for o in client.get("/api/owner/approvals", headers=h).json()["orders"] if o["enquiry_ref"] == ref)["id"]
    r = client.post(f"/api/owner/orders/{oid}/adjust-quote", headers=h,
                    json={"label": "Loyalty discount", "amount": -100, "reason": "Regular customer"})
    assert r.status_code == 200 and r.json()["status"] == "Awaiting Customer Confirmation"
    assert r.json()["quotation"]["version"] == 2


def test_duplicate_detection(client):
    ref1, tok1, _ = run_vc(client, contact="9111111111")
    client.post(f"/api/public/enquiries/{ref1}/confirm", json={"token": tok1})
    ref2, tok2, _ = run_vc(client, contact="9111111111")
    r = client.post(f"/api/public/enquiries/{ref2}/confirm", json={"token": tok2})
    assert r.json()["duplicate_of"] == ref1


def test_file_inspection(client):
    ref, tok, _ = run_vc(client)
    # PDF exactly at trim size => no-bleed issue detected
    doc = pymupdf.open(); doc.new_page(width=88.9 / 25.4 * 72, height=50.8 / 25.4 * 72)
    pdf = doc.tobytes()
    r = client.post(f"/api/public/enquiries/{ref}/files", data={"token": tok},
                    files={"file": ("card.pdf", pdf, "application/pdf")})
    assert r.status_code == 200
    rep = r.json()["report"]
    assert any("bleed" in i.lower() for i in rep["detected_issues"]) and rep["print_ready_claimed"] is False
    # low-res RGB PNG
    buf = io.BytesIO(); Image.new("RGB", (300, 170)).save(buf, "PNG")
    rep = client.post(f"/api/public/enquiries/{ref}/files", data={"token": tok},
                      files={"file": ("logo.png", buf.getvalue(), "image/png")}).json()["report"]
    assert any("DPI" in i for i in rep["detected_issues"])
    # disguised file rejected
    r = client.post(f"/api/public/enquiries/{ref}/files", data={"token": tok},
                    files={"file": ("evil.pdf", b"MZ\x90\x00notapdf", "application/pdf")})
    assert r.status_code == 400


def test_dashboard_values_from_db(client):
    h = login(client)
    before = client.get("/api/owner/overview", headers=h).json()["stats"]["total_orders"]
    start(client)
    after = client.get("/api/owner/overview", headers=h).json()["stats"]
    assert after["total_orders"] == before + 1
    a = client.get("/api/owner/analytics", headers=h).json()
    assert a["top_products"] and a["monthly"]


def test_owner_signup_creates_isolated_shop(client):
    r = client.post("/api/auth/register", json={"shop_name": "My Print Shop", "full_name": "New Owner",
                                                "username": "newowner", "password": "secret123"})
    assert r.status_code == 200, r.text
    slug = r.json()["business"]["slug"]
    h = {"Authorization": f"Bearer {r.json()['token']}"}
    assert client.get("/api/owner/orders", headers=h).json()["orders"] == []
    assert all(i["quantity"] == 0 for i in client.get("/api/owner/inventory", headers=h).json()["items"])
    # duplicate username blocked; customers can order from the new shop
    assert client.post("/api/auth/register", json={"shop_name": "X Shop", "full_name": "Xavier",
                                                   "username": "newowner", "password": "secret123"}).status_code == 409
    e = client.post("/api/public/enquiries", json={"business_slug": slug, "name": "Cust", "contact": "9000000777"})
    assert e.status_code == 200
    assert len(client.get("/api/owner/orders", headers=h).json()["orders"]) == 1
