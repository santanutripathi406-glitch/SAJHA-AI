import uuid
from fastapi.testclient import TestClient
from app.main import app
from app.db import Session, User, Business, Requirement, Proposal, Participant

def test_production_limits_and_password():
    with TestClient(app) as c:
        def token(email, pw="demo1234"):
            return {"Authorization": "Bearer " + c.post("/api/auth/login", json={"email": email, "password": pw}).json()["token"]}
        with Session.begin() as s:
            buyer = s.query(User).filter_by(email="buyer@demo.in").one()
            b = s.query(Business).filter_by(owner_id=s.query(User).filter_by(email="a@demo.in").one().id).one()
            req = Requirement(buyer_id=buyer.id, text="t", data={"product": "cotton bag"}); s.add(req); s.flush()
            prop = Proposal(requirement_id=req.id, data={}, status="Accepted"); s.add(prop); s.flush()
            part = Participant(proposal_id=prop.id, business_id=b.id, quantity=100, status="Accepted"); s.add(part); s.flush()
            pid = part.id
        a = token("a@demo.in")
        put = lambda h, p, ok, bad: c.put(f"/api/production/{pid}", headers=h, json={"produced": p, "passed": ok, "rejected": bad}).status_code
        assert put(a, 101, 0, 0) == 422 and put(a, 50, 49, 2) == 422
        assert put(a, 50, 45, 5) == 200
        assert put(token("b@demo.in"), 1, 0, 0) == 404
        assert c.get("/api/production", headers=token("buyer@demo.in")).json()[0]["passed"] == 45
        email = f"{uuid.uuid4().hex}@t.in"
        c.post("/api/auth/register", json={"email": email, "password": "password123", "name": "Tester", "role": "buyer"})
        h = token(email, "password123")
        change = lambda cur: c.post("/api/account/password", headers=h, json={"current": cur, "new": "newpassword1"}).status_code
        assert change("wrong") == 400 and change("password123") == 200
        assert "Authorization" in token(email, "newpassword1")

def test_shipping_and_admin():
    with TestClient(app) as c:
        def token(email, pw="demo1234"):
            return {"Authorization": "Bearer " + c.post("/api/auth/login", json={"email": email, "password": pw}).json()["token"]}
        a, buyer, admin = token("a@demo.in"), token("buyer@demo.in"), token("admin@demo.in")
        job = c.get("/api/production", headers=a).json()[0]
        go = lambda h: c.post(f"/api/shipments/{job['id']}/advance", headers=h).status_code
        assert go(a) == 409 and go(buyer) == 409
        c.put(f"/api/production/{job['id']}", headers=a, json={"produced": 100, "passed": 100, "rejected": 0})
        assert [go(a), go(a), go(a), go(a), go(buyer), go(buyer)] == [200, 200, 200, 409, 200, 409]
        email = f"{uuid.uuid4().hex}@t.in"
        reg = {"email": email, "password": "password123", "name": "Tester", "role": "buyer"}
        c.post("/api/auth/register", json=reg)
        assert c.post("/api/auth/register", json={**reg, "email": "x" + email, "role": "admin"}).status_code == 422
        h = token(email, "password123")
        uid = [u for u in c.get("/api/admin/overview", headers=admin).json()["users"] if u["email"] == email][0]["id"]
        url = f"/api/admin/users/{uid}/suspension"
        assert c.post(url, headers=buyer).status_code == 403
        c.post(url, headers=admin)
        assert c.get("/api/production", headers=h).status_code == 403
        c.post(url, headers=admin)
        assert c.get("/api/production", headers=h).status_code == 200

def test_market_rules():
    with TestClient(app) as c:
        def token(email):
            return {"Authorization": "Bearer " + c.post("/api/auth/login", json={"email": email, "password": "demo1234"}).json()["token"]}
        buyer, a, b = token("buyer@demo.in"), token("a@demo.in"), token("b@demo.in")
        job = [j for j in c.get("/api/shipments", headers=buyer).json() if j["status"] == "Received by buyer"][0]["id"]
        rate = lambda h: c.post(f"/api/reviews/{job}", headers=h, json={"rating": 4}).status_code
        assert rate(a) == 403 and rate(buyer) in (201, 409) and rate(buyer) == 409
        url = f"/api/messages/{job}"
        assert c.post(url, headers=a, json={"text": "Sent"}).status_code == 201
        assert c.get(url, headers=buyer).json()[-1]["text"] == "Sent"
        assert c.get(url, headers=b).status_code == 404
        assert c.post("/api/drafts", headers=buyer, json={"text": "  "}).status_code == 422
        assert any(x["reviews"] for x in c.get("/api/directory", headers=buyer).json())

def test_catalogue_and_documents():
    import base64
    with TestClient(app) as c:
        def token(email):
            return {"Authorization": "Bearer " + c.post("/api/auth/login", json={"email": email, "password": "demo1234"}).json()["token"]}
        a, b, buyer = token("a@demo.in"), token("b@demo.in"), token("buyer@demo.in")
        assert c.post("/api/catalogue", headers=a, json={"name": "Tote", "price": 45.5, "moq": 10}).status_code == 201
        pid = [p for p in c.get("/api/catalogue", headers=a).json() if p["mine"]][-1]["id"]
        assert c.delete(f"/api/catalogue/{pid}", headers=b).status_code == 404
        assert c.delete(f"/api/catalogue/{pid}", headers=a).status_code == 200
        job = c.get("/api/shipments", headers=a).json()[0]["id"]
        up = lambda h, data: c.post(f"/api/documents/{job}", headers=h, json={"name": "x.pdf", "content": base64.b64encode(data).decode()}).status_code
        assert up(a, b"MZ bad") == 422 and up(b, b"%PDF-1") == 404
        assert up(a, b"%PDF-1") in (201, 409)
        assert c.get("/api/insights", headers=buyer).status_code == 200
