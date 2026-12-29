import httpx, json
from fastapi.testclient import TestClient
from app.main import app
from app import flow

def test_llm_and_fallback(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    assert "fallback" in flow.read("500 cotton bags in 15 days")["source"]
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test")
    body = {"content": [{"type": "text", "text": json.dumps({"product": "cotton bag", "quantity": 40, "days": 5})}]}
    monkeypatch.setattr(httpx, "post", lambda *a, **k: httpx.Response(200, json=body, request=httpx.Request("POST", a[0])))
    assert flow.read("forty bags")["source"] == "LLM"

def test_full_flow():
    with TestClient(app) as c:
        def call(who, method, path, body=None):
            t = c.post("/api/auth/login", json={"email": f"{who}@demo.in", "password": "demo1234"}).json()["token"]
            return c.request(method, "/api" + path, json=body, headers={"Authorization": "Bearer " + t})
        for p in call("buyer", "get", "/proposals").json():
            if p["status"] == "Accepted": call("buyer", "put", f"/proposals/{p['id']}/buyer", {"accept": False})
        assert call("buyer", "post", "/requirements/confirm", {"text": "300 cotton bags please", "quantity": 300, "days": 15}).json()["feasible"]
        pid = call("buyer", "get", "/proposals").json()[0]["id"]
        ask = call("fabric", "get", "/partner-requests").json()[-1]
        assert call("fabric", "put", f"/partner-requests/{ask['id']}", {"accept": True}).status_code == 200
        assert call("b", "put", f"/proposals/{pid}/status", {"status": "Rejected"}).json()["status"] == "Pending approval"
        for k in "ca": end = call(k, "put", f"/proposals/{pid}/status", {"status": "Accepted"}).json()
        assert end["status"] == "Accepted"
        adjusted = call("buyer", "put", f"/proposals/{pid}/quote", {
            "packaging_per_unit": 3, "transport_total": 1200, "margin_percent": 12
        })
        assert adjusted.status_code == 200
        assert adjusted.json()["quote"]["packaging"] == 900
        assert call("buyer", "put", f"/proposals/{pid}/buyer", {"accept": True}).json()["status"] == "Confirmed by buyer"
        assert call("buyer", "get", "/notifications").json()
