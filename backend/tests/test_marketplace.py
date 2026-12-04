"""Customer marketplace tests: the 13 scenarios from the task (Demo Mode, no LLM)."""
from conftest import login as owner_login


def register(c, email="asha@example.com", name="Asha Rao", pw="secret123", **extra):
    r = c.post("/api/customer/auth/register", json={"name": name, "email": email, "password": pw, **extra})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}


def chat(c, h, slug):
    r = c.post("/api/customer/conversations", headers=h, json={"shop_slug": slug})
    assert r.status_code == 200, r.text
    return r.json()


def say(c, h, code, msg):
    r = c.post(f"/api/customer/conversations/{code}/messages", headers=h, json={"message": msg})
    assert r.status_code == 200, r.text
    return r.json()


FULL_ORDER = "500 visiting cards, standard size, 300 gsm, full colour, single sided, no lamination, I have my own design, in 7 days"


# Test 1
def test_register_login_logout(client):
    h = register(client)
    assert client.get("/api/customer/me", headers=h).json()["email"] == "asha@example.com"
    assert client.post("/api/customer/auth/register", json={"name": "Asha", "email": "ASHA@example.com",
                                                              "password": "secret123"}).status_code == 409
    assert client.post("/api/customer/auth/login", json={"email": "asha@example.com", "password": "wrong"}).status_code == 401
    assert client.post("/api/customer/auth/logout", headers=h).status_code == 200
    assert client.get("/api/customer/me", headers=h).status_code == 401  # old token is dead after logout


# Test 2
def test_profile_persists(client):
    h = register(client)
    client.put("/api/customer/me", headers=h, json={"name": "Asha R", "phone": "9876543210", "city": "Rajahmundry",
                                                     "pincode": "533101"})
    client.post("/api/customer/auth/logout", headers=h)
    r = client.post("/api/customer/auth/login", json={"email": "asha@example.com", "password": "secret123"}).json()
    assert r["account"]["city"] == "Rajahmundry" and r["account"]["pincode"] == "533101" and r["account"]["name"] == "Asha R"


# Tests 3 & 4
def test_browse_and_profile(client):
    shops = client.get("/api/customer/shops").json()
    names = {s["name"] for s in shops["shops"]}
    assert {"Sri Sai Printers", "ABC Digital Prints"} <= names
    assert all(s["rating"]["count"] == 0 for s in shops["shops"])  # no fake ratings
    assert {s["name"] for s in client.get("/api/customer/shops?service=Brochures").json()["shops"]} >= {"ABC Digital Prints"}
    assert "Sri Sai Printers" not in {s["name"] for s in client.get("/api/customer/shops?service=Brochures").json()["shops"]}
    near = client.get("/api/customer/shops?lat=17.0&lng=81.78").json()["shops"]
    assert near[0]["city"] == "Rajahmundry" and near[0]["distance_km"] is not None
    p = client.get("/api/customer/shops/sri-sai-printers").json()
    assert p["name"] == "Sri Sai Printers" and p["phone"] and "rules" not in str(p)  # prices not exposed


# Tests 5, 6, 7
def test_shop_specific_conversations_and_pricing(client):
    h = register(client)
    sai = chat(client, h, "sri-sai-printers")
    abc = chat(client, h, "abc-digital-prints")
    assert sai["code"] != abc["code"]
    assert sai["shop"]["name"] == "Sri Sai Printers" and abc["shop"]["name"] == "ABC Digital Prints"
    assert chat(client, h, "sri-sai-printers")["code"] == sai["code"]  # resumes, not duplicates
    q_sai = say(client, h, sai["code"], FULL_ORDER)["conversation"]["current_order"]["quotation"]
    q_abc = say(client, h, abc["code"], FULL_ORDER)["conversation"]["current_order"]["quotation"]
    # Same request, different shop price lists (ABC rates are 1.5x in the sample data)
    assert q_sai["subtotal"] == 200 + 250 + 150  # Sri Sai base + colour + 300gsm
    assert q_abc["subtotal"] == round((200 + 250 + 150) * 1.5, 2)
    # Orders land only in the right shop's owner dashboard
    sai_owner = owner_login(client, "saiowner", "owner123")
    abc_owner = owner_login(client, "abcowner", "owner123")
    assert [o["product"] for o in client.get("/api/owner/orders", headers=sai_owner).json()["orders"]] == ["Visiting Cards"]
    assert len(client.get("/api/owner/orders", headers=abc_owner).json()["orders"]) == 1
    # Agent never invents missing shop info (ABC has no hours/phone saved)
    rep = say(client, h, abc["code"], "what are your opening hours?")["reply"]
    assert "hasn't added its opening hours" in rep
    rep = say(client, h, sai["code"], "what are your timings?")["reply"]
    assert "8:30 AM" in rep


def test_shop_cannot_be_switched(client):
    h = register(client)
    sai = chat(client, h, "sri-sai-printers")
    # Sending another shop's id in the message body is ignored by the schema; shop comes from the DB
    r = client.post(f"/api/customer/conversations/{sai['code']}/messages", headers=h,
                    json={"message": "500 visiting cards", "shop_slug": "abc-digital-prints", "business_id": 999})
    assert r.json()["conversation"]["shop"]["name"] == "Sri Sai Printers"
    from app.database import SessionLocal
    from app.models import Conversation
    with SessionLocal() as db:
        conv = db.query(Conversation).filter_by(code=sai["code"]).one()
        try:
            conv.business_id = conv.business_id + 1
            assert False, "shop change should be refused"
        except ValueError:
            pass


# Test 8
def test_reopen_conversation_keeps_messages(client):
    h = register(client)
    sai = chat(client, h, "sri-sai-printers")
    say(client, h, sai["code"], "I need 500 visiting cards by tomorrow")
    client.post("/api/customer/auth/logout", headers=h)
    h2 = {"Authorization": "Bearer " + client.post("/api/customer/auth/login", json={"email": "asha@example.com",
                                                                                      "password": "secret123"}).json()["token"]}
    conv = client.get(f"/api/customer/conversations/{sai['code']}", headers=h2).json()
    assert any("500 visiting cards" in m["content"] for m in conv["messages"])
    lst = client.get("/api/customer/conversations", headers=h2).json()["conversations"]
    assert lst[0]["shop"]["name"] == "Sri Sai Printers" and lst[0]["last_message"]


# Test 9
def test_recent_shops(client):
    h = register(client)
    sai = chat(client, h, "sri-sai-printers")
    chat(client, h, "abc-digital-prints")  # opened but never messaged
    assert client.get("/api/customer/home", headers=h).json()["recent_shops"] == []
    say(client, h, sai["code"], "hi, 100 flyers please")
    recent = client.get("/api/customer/home", headers=h).json()["recent_shops"]
    assert [r["shop"]["name"] for r in recent] == ["Sri Sai Printers"]


# Tests 10 & 11
def test_orders_and_reviews(client):
    h = register(client)
    sai = chat(client, h, "sri-sai-printers")
    say(client, h, sai["code"], FULL_ORDER)
    conv = client.post(f"/api/customer/conversations/{sai['code']}/confirm", headers=h).json()
    oid = conv["current_order"]["id"]
    orders = client.get("/api/customer/orders", headers=h).json()["orders"]
    assert orders[0]["shop"]["name"] == "Sri Sai Printers" and orders[0]["quotation"]["total"]
    # not completed yet -> no review
    assert client.post(f"/api/customer/orders/{oid}/review", headers=h, json={"rating": 5}).status_code == 409
    oh = owner_login(client, "saiowner", "owner123")
    assert client.post(f"/api/owner/orders/{oid}/approve", headers=oh, json={}).status_code == 200
    for s in ("In Production", "Quality Check", "Ready for Collection", "Completed"):
        assert client.post(f"/api/owner/orders/{oid}/status", headers=oh, json={"status": s}).status_code == 200
    assert client.get(f"/api/customer/orders/{oid}", headers=h).json()["status"] == "Completed"
    assert client.post(f"/api/customer/orders/{oid}/review", headers=h, json={"rating": 4, "comment": "Good"}).status_code == 200
    assert client.post(f"/api/customer/orders/{oid}/review", headers=h, json={"rating": 5}).status_code == 409
    assert client.put(f"/api/customer/orders/{oid}/review", headers=h, json={"rating": 5, "comment": "Great"}).status_code == 200
    prof = client.get("/api/customer/shops/sri-sai-printers").json()
    assert prof["rating"] == {"average": 5.0, "count": 1} and prof["reviews"][0]["comment"] == "Great"
    # next message after completion starts a fresh order in the same conversation
    conv = say(client, h, sai["code"], "200 flyers please")["conversation"]
    assert conv["current_order"]["id"] != oid and conv["shop"]["name"] == "Sri Sai Printers"


# Test 12
def test_customers_isolated(client):
    a = register(client, "a@example.com", "Alice A")
    b = register(client, "b@example.com", "Bob B")
    conv = chat(client, a, "sri-sai-printers")
    say(client, a, conv["code"], FULL_ORDER)
    oid = client.get("/api/customer/orders", headers=a).json()["orders"][0]["id"]
    assert client.get(f"/api/customer/conversations/{conv['code']}", headers=b).status_code == 404
    assert client.post(f"/api/customer/conversations/{conv['code']}/messages", headers=b,
                       json={"message": "hi"}).status_code == 404
    assert client.get(f"/api/customer/orders/{oid}", headers=b).status_code == 404
    assert client.get("/api/customer/orders", headers=b).json()["orders"] == []
    assert client.get("/api/customer/conversations", headers=b).json()["conversations"] == []


# Test 13 (+ token separation)
def test_owner_side_still_works_and_tokens_separate(client):
    r = client.post("/api/auth/register", json={"shop_name": "Fresh Shop", "full_name": "Fresh Owner",
                                                "username": "fresh", "password": "secret123"})
    assert r.status_code == 200
    oh = owner_login(client)
    assert client.get("/api/owner/overview", headers=oh).status_code == 200
    ch = register(client)
    assert client.get("/api/owner/overview", headers=ch).status_code == 403    # customer can't use owner API
    assert client.get("/api/customer/me", headers=oh).status_code == 403       # owner token isn't a customer
    prof = client.put("/api/owner/shop-profile", headers=oh, json={"name": "Sri Lakshmi Printers", "city": "Rajahmundry",
                                                                     "pincode": "533103", "listed": True})
    assert prof.status_code == 200
