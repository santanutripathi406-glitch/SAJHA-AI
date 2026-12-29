import os, tempfile
os.environ["DATABASE_URL"] = f"sqlite:///{tempfile.mkdtemp()}/t.db"
from fastapi.testclient import TestClient
from app.main import app

def test_workflow():
    with TestClient(app) as c:
        def auth(e):
            r = c.post("/api/auth/login", json={"email": e, "password": "demo1234"})
            return {"Authorization": "Bearer " + r.json()["token"]}
        buyer = auth("buyer@demo.in")
        assert c.post("/api/requirements", json={"text": "We need cotton bags soon"}, headers=buyer).status_code == 422
        r = c.post("/api/requirements", json={"text": "An institution needs 500 reusable cotton bags within 15 days."}, headers=buyer).json()
        assert [a["quantity"] for a in r["match"]["allocation"]] == [200, 180, 120]
        assert r["match"]["production_cost"] == 16720
        assert c.post("/api/requirements", json={"text": "500 cotton bags in 15 days"}, headers=auth("a@demo.in")).status_code == 403
        for k in "abc":
            end = c.put("/api/proposals/1/status", json={"status": "Accepted"}, headers=auth(f"{k}@demo.in")).json()
        assert end["status"] == "Accepted"
        again = c.post("/api/requirements", json={"text": "Need 500 cotton bags in 15 days"}, headers=buyer).json()
        assert not again["match"]["feasible"] and again["match"]["gap"] == 470

def test_partner_pricing_and_access():
    with TestClient(app) as c:
        def auth(e):
            t = c.post("/api/auth/login", json={"email": e, "password": "demo1234"}).json()["token"]
            return {"Authorization": "Bearer " + t}
        partner, maker = auth("fabric@demo.in"), auth("a@demo.in")
        item = {"kind": "material", "item": "Thread", "location": "Madurai", "price": 20, "quantity": 5}
        lid = c.post("/api/listings", json=item, headers=partner).json()["id"]
        assert c.post("/api/listings", json=item, headers=maker).status_code == 403
        assert c.put(f"/api/listings/{lid}", json=item, headers=auth("transport@demo.in")).status_code == 404
        assert len(c.get("/api/listings?q=thread", headers=maker).json()) == 1
        costs = dict(quantity=100, material=10, manufacturing=0, labour=5, packaging=0, transport=500, other=0, margin=10)
        assert c.post("/api/pricing", json=costs, headers=maker).json()["selling_price"] == 2200
