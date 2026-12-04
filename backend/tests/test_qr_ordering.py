"""QR-code ordering: two real shop accounts, QR decoding, guest form orders through the agent,
shop isolation, missing specs/pricing, uploads, approval and secure guest tracking."""
import io
from datetime import date, timedelta
from urllib.parse import urlparse

import numpy as np
import pytest
from PIL import Image

cv2 = pytest.importorskip("cv2")  # used only to prove the generated QR codes really scan

NEXT_WEEK = (date.today() + timedelta(days=7)).isoformat()


def new_shop(c, name, user):
    r = c.post("/api/auth/register", json={"shop_name": name, "full_name": f"{name} Owner", "username": user, "password": "secret123"})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}, r.json()["business"]["slug"]


def decode(png: bytes) -> str:
    img = cv2.imdecode(np.frombuffer(png, np.uint8), cv2.IMREAD_COLOR)
    return cv2.QRCodeDetector().detectAndDecode(img)[0]


def form(**over):
    body = {"name": "Guest Gita", "mobile": "98765 43210", "email": "gita@example.com", "product": "Visiting Cards",
            "quantity": 500, "size": "3.5 x 2 in (Standard)", "paper_gsm": 300, "color": "Full Colour",
            "sides": "Single-sided", "finishing": "None", "design": "Customer File", "needed_by": NEXT_WEEK,
            "fulfilment": "pickup", "channel": "qr"}
    body.update(over)
    return body


@pytest.fixture()
def two_shops(client):
    h1, s1 = new_shop(client, "ABC Printing", "abcp")
    h2, s2 = new_shop(client, "XYZ Prints", "xyzp")
    return client, (h1, s1), (h2, s2)


def test_each_qr_opens_its_own_shop(two_shops):
    c, (h1, s1), (h2, s2) = two_shops
    for h, slug, name in ((h1, s1, "ABC Printing"), (h2, s2, "XYZ Prints")):
        info = c.get("/api/owner/qr", headers=h).json()
        assert info["slug"] == slug and info["public_url"].endswith(f"/shop/{slug}")
        for variant in ("plain", "branded"):
            png = c.get(f"/api/owner/qr.png?variant={variant}", headers=h)
            assert png.status_code == 200 and png.headers["content-type"] == "image/png"
            url = decode(png.content)
            assert urlparse(url).path == f"/shop/{slug}"
            opened = c.get(f"/api/public/business/{slug}?src=qr").json()
            assert opened["name"] == name
        pdf = c.get("/api/owner/qr.pdf", headers=h)
        assert pdf.content.startswith(b"%PDF")
        # QR is stable: asking again gives the same link
        assert c.get("/api/owner/qr", headers=h).json()["qr_target"] == info["qr_target"]
    assert c.get("/api/owner/qr", headers=h1).json()["stats"]["page_opens_from_qr"] == 2
    # public page shows only public information
    pub = c.get(f"/api/public/business/{s1}").json()
    for secret in ("rules", "tax_percent", "inventory", "username", "password", "daily_capacity_minutes", "owner"):
        assert secret not in str(pub).lower() or secret == "owner" and "owner" not in pub
    assert c.get("/api/owner/qr").status_code == 401


def test_guest_qr_order_goes_to_right_shop_only(two_shops):
    c, (h1, s1), (h2, s2) = two_shops
    r = c.post(f"/api/public/shops/{s1}/requests", json=form())
    assert r.status_code == 200, r.text
    d = r.json()
    o = d["order"]
    assert o["status"] == "Awaiting Customer Confirmation" and o["quotation"]["total"] > 0
    assert "estimated quotation" in d["reply"].lower() and "final only when the shop approves" in d["reply"]
    ref, tok = d["enquiry_ref"], d["token"]
    rows = c.get("/api/owner/orders", headers=h1).json()["orders"]
    assert len(rows) == 1 and rows[0]["channel"] == "qr" and rows[0]["customer_email"] == "gita@example.com"
    assert c.get("/api/owner/orders", headers=h2).json()["orders"] == []
    assert c.get(f"/api/owner/orders/{o['id']}", headers=h2).status_code == 404
    notes = c.get("/api/owner/notifications", headers=h1).json()["notifications"]
    assert any(n["kind"] == "enquiry" for n in notes)
    assert not c.get("/api/owner/notifications", headers=h2).json()["notifications"]
    # confirm via secure guest link -> owner approves; customer's delivery preference kept
    assert c.post(f"/api/public/enquiries/{ref}/confirm", json={"token": tok}).json()["status"] == "Awaiting Owner Approval"
    assert c.post(f"/api/owner/orders/{o['id']}/approve", headers=h2, json={}).status_code == 404
    ap = c.post(f"/api/owner/orders/{o['id']}/approve", headers=h1, json={"fulfilment": "pickup"})
    assert ap.status_code == 409  # brand-new shop has no stock yet: never approved silently
    ap = c.post(f"/api/owner/orders/{o['id']}/approve", headers=h1, json={"fulfilment": "pickup", "acknowledge_shortage": True})
    assert ap.status_code == 200 and ap.json()["order_code"].startswith("PF-")


def test_form_validation_uses_this_shops_catalogue(two_shops):
    c, (h1, s1), _ = two_shops
    assert c.post(f"/api/public/shops/{s1}/requests", json=form(product="Wedding Cards")).status_code == 400
    assert c.post(f"/api/public/shops/{s1}/requests", json=form(paper_gsm=999)).status_code == 400
    assert c.post(f"/api/public/shops/{s1}/requests", json=form(size="A9 tiny")).status_code == 400
    assert c.post(f"/api/public/shops/{s1}/requests", json=form(needed_by="2020-01-01")).status_code == 400
    assert c.post(f"/api/public/shops/{s1}/requests", json=form(fulfilment="delivery")).status_code == 400
    assert c.post(f"/api/public/shops/{s1}/requests", json=form(mobile="12")).status_code == 422
    assert c.post("/api/public/shops/no-such-shop/requests", json=form()).status_code == 404
    # irrelevant field for the product is ignored (visiting cards have no folding)
    r = c.post(f"/api/public/shops/{s1}/requests", json=form(folding="Tri-fold", fulfilment="delivery",
                                                              delivery_address="12 Main Road, Kakinada"))
    assert r.status_code == 200 and "folding" not in r.json()["order"]["spec"]
    assert r.json()["order"]["delivery_address"] == "12 Main Road, Kakinada"


def test_missing_specs_lead_to_ai_follow_up(two_shops):
    c, (h1, s1), _ = two_shops
    r = c.post(f"/api/public/shops/{s1}/requests", json=form(size=None, paper_gsm=None, sides=None)).json()
    o = r["order"]
    assert o["status"] == "Collecting Requirements" and o["pending_field"] == "size" and o["quotation"] is None
    assert "size" in r["reply"].lower()
    ref, tok = r["enquiry_ref"], r["token"]
    for ans in ("Standard", "300 gsm", "single sided"):
        out = c.post(f"/api/public/enquiries/{ref}/messages", json={"token": tok, "message": ans}).json()
    assert out["order"]["quotation"] is not None


def test_missing_pricing_is_flagged_not_invented(two_shops):
    c, (h1, s1), _ = two_shops
    from app.database import SessionLocal
    from app.models import PricingRule, Product, Business
    with SessionLocal() as db:
        b = db.query(Business).filter_by(slug=s1).one()
        p = db.query(Product).filter_by(business_id=b.id, name="Visiting Cards").one()
        db.query(PricingRule).filter_by(product_id=p.id, key="paper_350").delete()
        db.commit()
    r = c.post(f"/api/public/shops/{s1}/requests", json=form(paper_gsm=350)).json()
    assert r["order"]["quotation"] is None and "couldn't calculate a price" in r["reply"]
    assert r["order"]["needs_attention"] is True
    notes = c.get("/api/owner/notifications", headers=h1).json()["notifications"]
    assert any(n["kind"] == "attention" and "350" in n["message"] for n in notes)


def test_artwork_upload_validation(two_shops):
    c, (h1, s1), _ = two_shops
    d = c.post(f"/api/public/shops/{s1}/requests", json=form()).json()
    ref, tok = d["enquiry_ref"], d["token"]
    bad = c.post(f"/api/public/enquiries/{ref}/files", data={"token": tok}, files={"file": ("x.pdf", b"MZ\x90fake", "application/pdf")})
    assert bad.status_code == 400
    exe = c.post(f"/api/public/enquiries/{ref}/files", data={"token": tok}, files={"file": ("x.exe", b"MZ\x90", "application/octet-stream")})
    assert exe.status_code == 400
    big = c.post(f"/api/public/enquiries/{ref}/files", data={"token": tok}, files={"file": ("big.png", b"\x89PNG" + b"0" * (16 * 1024 * 1024), "image/png")})
    assert big.status_code in (400, 413)
    wrong = c.post(f"/api/public/enquiries/{ref}/files", data={"token": "nope"}, files={"file": ("a.png", b"\x89PNG", "image/png")})
    assert wrong.status_code == 404
    buf = io.BytesIO(); Image.new("RGB", (1050, 600), "white").save(buf, "PNG")
    ok = c.post(f"/api/public/enquiries/{ref}/files", data={"token": tok}, files={"file": ("card.png", buf.getvalue(), "image/png")})
    assert ok.status_code == 200 and ok.json()["order"]["files"][0]["version"] == 1


def test_secure_guest_tracking(two_shops):
    c, (h1, s1), _ = two_shops
    d = c.post(f"/api/public/shops/{s1}/requests", json=form()).json()
    ref, tok = d["enquiry_ref"], d["token"]
    assert c.get(f"/api/public/track/{ref}").status_code == 404                     # ID alone: nothing
    assert c.get(f"/api/public/track/{ref}?phone=9000000000").status_code == 404     # wrong mobile
    ok = c.get(f"/api/public/track/{ref}?phone=+91 98765-43210")                     # same number, any format
    assert ok.status_code == 200 and ok.json()["shop"]["slug"] == s1 and ok.json()["quotation"]["final"] is False
    assert c.get(f"/api/public/track/{ref}?token={tok}").status_code == 200
    assert c.get(f"/api/public/enquiries/{ref}?token=guess").status_code == 404
    for _ in range(5):
        c.get(f"/api/public/track/{ref}?phone=9111111111")
    assert c.get(f"/api/public/track/{ref}?phone=9876543210").status_code == 429    # locked after 5 wrong tries


def test_change_link_old_qr_behaviour(two_shops):
    c, (h1, s1), (h2, s2) = two_shops
    assert c.post("/api/owner/qr/change-link", headers=h1, json={"new_slug": s2}).status_code == 409
    assert c.post("/api/owner/qr/change-link", headers=h1, json={"new_slug": "Bad Slug!"}).status_code == 400
    info = c.post("/api/owner/qr/change-link", headers=h1, json={"new_slug": "abc-print-studio", "keep_old_link_working": True}).json()
    assert info["slug"] == "abc-print-studio" and info["old_links"][0]["active"] is True
    old = c.get(f"/api/public/business/{s1}").json()
    assert old["name"] == "ABC Printing" and old["slug"] == "abc-print-studio" and old["redirected_from"] == s1
    assert urlparse(decode(c.get("/api/owner/qr.png", headers=h1).content)).path == "/shop/abc-print-studio"
    # orders through the old link still land in the same shop
    assert c.post(f"/api/public/shops/{s1}/requests", json=form()).status_code == 200
    assert len(c.get("/api/owner/orders", headers=h1).json()["orders"]) == 1
    # switch the old link off -> old printed QR stops working, clearly explained
    c.put(f"/api/owner/qr/old-links/{s1}", headers=h1, json={"active": False})
    gone = c.get(f"/api/public/business/{s1}")
    assert gone.status_code == 404 and "switched off" in gone.json()["detail"]
    # another shop can't claim or toggle that old link
    assert c.post("/api/owner/qr/change-link", headers=h2, json={"new_slug": s1}).status_code == 409
    assert c.put(f"/api/owner/qr/old-links/{s1}", headers=h2, json={"active": True}).status_code == 404


def test_qr_management_is_owner_only(client):
    from conftest import login
    for u, p in (("staff", "staff123"), ("manager", "manager123"), ("orders", "orders123")):
        assert client.get("/api/owner/qr", headers=login(client, u, p)).status_code == 403
    cust = client.post("/api/customer/auth/register", json={"name": "Cu Stomer", "email": "c@q.com", "password": "secret123"}).json()["token"]
    assert client.get("/api/owner/qr.png", headers={"Authorization": f"Bearer {cust}"}).status_code == 403
