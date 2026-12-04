import os, sys, tempfile
from pathlib import Path

_tmp = tempfile.mkdtemp()
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp}/test.db"
os.environ["UPLOAD_DIR"] = f"{_tmp}/uploads"
os.environ["AI_MODE"] = "demo"  # tests must never call a real LLM
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest
from fastapi.testclient import TestClient


@pytest.fixture()
def client():
    from app.seed import seed
    from app.main import app
    seed(reset=True)
    with TestClient(app) as c:
        yield c


def login(c, user="owner", pw="owner123"):
    r = c.post("/api/auth/login", json={"username": user, "password": pw})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['token']}"}


def start(c, name="Test Customer", contact="9000000001"):
    r = c.post("/api/public/enquiries", json={"name": name, "contact": contact})
    assert r.status_code == 200, r.text
    return r.json()["enquiry_ref"], r.json()["token"]


def say(c, ref, tok, msg):
    r = c.post(f"/api/public/enquiries/{ref}/messages", json={"token": tok, "message": msg})
    assert r.status_code == 200, r.text
    return r.json()
