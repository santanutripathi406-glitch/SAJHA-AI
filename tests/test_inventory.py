import uuid
from fastapi.testclient import TestClient
from app.main import app

def login(c, email):
    return {"Authorization": "Bearer " + c.post("/api/auth/login", json={"email": email, "password": "demo1234"}).json()["token"]}

def test_stock_rules_and_ownership():
    with TestClient(app) as c:
        a, b, buyer = login(c, "a@demo.in"), login(c, "b@demo.in"), login(c, "buyer@demo.in")
        item = {"name": f"Cotton {uuid.uuid4().hex[:6]}", "unit": "m", "low_at": 10}
        i = c.post("/api/inventory", json=item, headers=a).json()["id"]
        assert c.post("/api/inventory", json=item, headers=a).status_code == 409
        url = f"/api/inventory/{i}/movements"
        move = lambda kind, q, h=a: c.post(url, json={"kind": kind, "quantity": q}, headers=h)
        assert move("receive", 100).json()["available"] == 100
        assert move("reserve", 80).json()["available"] == 20
        assert move("consume", 21).status_code == 409   # reserved stock is protected
        assert move("release", 81).status_code == 409
        assert move("consume", 20).json()["on_hand"] == 80
        assert move("consume", 0).status_code == 422
        assert move("receive", 1, b).status_code == 404
        assert c.get("/api/inventory", headers=buyer).status_code == 403
        assert len(c.get(url, headers=a).json()) == 3
