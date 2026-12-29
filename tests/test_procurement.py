import uuid
from fastapi.testclient import TestClient
from app.main import app

def test_rfq_to_stock():
    with TestClient(app) as c:
        def auth(r): return {"Authorization": "Bearer " + r.json()["token"]}
        owner = auth(c.post("/api/auth/login", json={"email": "a@demo.in", "password": "demo1234"}))
        sup = auth(c.post("/api/auth/register", json={"email": f"{uuid.uuid4().hex}@t.in", "password": "password123", "name": "Supplier", "role": "partner"}))
        item = c.post("/api/inventory", json={"name": uuid.uuid4().hex[:8], "unit": "m"}, headers=owner).json()["id"]
        rid = c.post("/api/rfqs", json={"item_id": item, "quantity": 50}, headers=owner).json()["id"]
        post = lambda p, h, body=None: c.post(f"/api/rfqs/{rid}{p}", headers=h, json=body)
        assert post("/quotes", sup, {"unit_price": "12.50", "lead_days": 3}).status_code == 201
        assert post("/quotes", sup, {"unit_price": "11", "lead_days": 3}).status_code == 409
        row = c.get("/api/rfqs", headers=owner).json()[0]
        assert row["quotes"][0]["total"] == 625
        assert post("/receive", owner).status_code == 409
        assert post(f"/accept/{row['quotes'][0]['id']}", owner).status_code == 200
        assert post("/dispatch", sup).status_code == 200
        assert post("/receive", owner).status_code == 200
        assert post("/receive", owner).status_code == 409
        stock = [i for i in c.get("/api/inventory", headers=owner).json() if i["id"] == item][0]
        assert stock["on_hand"] == 50
