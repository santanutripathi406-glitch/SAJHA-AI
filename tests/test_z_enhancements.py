from fastapi.testclient import TestClient
from app.main import app
from app.engine import extract, normalise_product


def test_general_product_fallback_parser():
    parsed = extract("We need 250 stainless steel water bottles within 20 days.")
    assert parsed["product"] == "stainless steel water bottle"
    assert parsed["quantity"] == 250
    assert parsed["days"] == 20
    location = extract("Need 500 cotton bags delivered to Madurai in 15 days.")
    assert location["location"] == "Madurai"
    assert normalise_product("Reusable cotton bags") == "cotton bag"


def test_market_history_csv_and_account_profile():
    with TestClient(app) as client:
        login = client.post("/api/auth/login", json={"email": "fabric@demo.in", "password": "demo1234"}).json()
        headers = {"Authorization": "Bearer " + login["token"]}
        csv_body = {"csv_text": "kind,item,location,price,quantity\nmaterial,Organic cotton yarn,Madurai,125,300"}
        imported = client.post("/api/market/prices/import-csv", json=csv_body, headers=headers)
        assert imported.status_code == 200
        assert imported.json()["imported"] == 1
        prices = client.get("/api/market/prices?q=Organic%20cotton", headers=headers)
        assert prices.status_code == 200
        assert prices.json()["records"][0]["price"] == 125
        history = client.get("/api/market/price-history?q=Organic%20cotton", headers=headers)
        assert len(history.json()["records"]) == 1
        profile = client.put("/api/account-profile", json={
            "organisation": "Sample Textile Partner", "location": "Madurai", "phone": "",
            "category": "Raw materials", "description": "Partner-entered textile supplies"
        }, headers=headers)
        assert profile.status_code == 200
        assert profile.json()["organisation"] == "Sample Textile Partner"


def test_market_and_sourcing_analysis_are_data_grounded():
    with TestClient(app) as client:
        login = client.post("/api/auth/login", json={"email": "a@demo.in", "password": "demo1234"}).json()
        headers = {"Authorization": "Bearer " + login["token"]}
        market = client.post("/api/intelligence/market-analysis", json={"query": "cotton", "location": "Madurai"}, headers=headers)
        assert market.status_code == 200
        assert market.json()["statistics"]["record_count"] >= 1
        assert "partner-entered" in market.json()["data_quality"].lower()
        sourcing = client.post("/api/intelligence/sourcing", json={"product": "cotton bag", "quantity": 500, "location": "Madurai"}, headers=headers)
        assert sourcing.status_code == 200
        assert len(sourcing.json()["matches"]) >= 1



def test_generic_product_collective_matching():
    with TestClient(app) as client:
        def auth(email):
            token = client.post("/api/auth/login", json={"email": email, "password": "demo1234"}).json()["token"]
            return {"Authorization": "Bearer " + token}
        for email in ("a@demo.in", "b@demo.in", "c@demo.in"):
            headers = auth(email)
            profile = client.get("/api/profile", headers=headers).json()
            profile.update({"product": "stainless steel water bottle", "daily_capacity": 100,
                            "free_capacity": 1000, "material_units": 1000, "working_days": 6,
                            "unit_cost": 50, "available": True})
            assert client.put("/api/profile", json=profile, headers=headers).status_code == 200
        buyer = auth("buyer@demo.in")
        analysis = client.post("/api/requirements/analyse", json={
            "text": "We need 250 stainless steel water bottles within 10 days."
        }, headers=buyer).json()
        assert analysis["product"] == "stainless steel water bottle"
        result = client.post("/api/requirements/confirm", json={
            "text": "We need 250 stainless steel water bottles within 10 days.",
            "product": analysis["product"], "quantity": 250, "days": 10,
            "location": "Madurai", "specifications": "Food-grade reusable bottles"
        }, headers=buyer)
        assert result.status_code == 200
        assert result.json()["feasible"] is True
        assert sum(x["quantity"] for x in result.json()["allocation"]) == 250


def test_confirmed_order_status_progression():
    with TestClient(app) as client:
        def auth(email):
            token = client.post("/api/auth/login", json={"email": email, "password": "demo1234"}).json()["token"]
            return {"Authorization": "Bearer " + token}

        buyer = auth("buyer@demo.in")
        buyer_orders = client.get("/api/orders", headers=buyer).json()
        assert buyer_orders, "The preceding end-to-end proposal test should create a confirmed order"
        order = buyer_orders[0]
        order_id, proposal_id = order["id"], order["proposal_id"]

        maker = None
        for email in ("a@demo.in", "b@demo.in", "c@demo.in"):
            candidate = auth(email)
            rows = client.get("/api/orders", headers=candidate).json()
            if any(x["id"] == order_id for x in rows):
                maker = candidate
                break
        assert maker is not None
        assert client.put(f"/api/orders/{order_id}/status", json={"status": "In production"}, headers=maker).status_code == 200
        assert client.put(f"/api/orders/{order_id}/status", json={"status": "Ready for dispatch"}, headers=maker).status_code == 200

        partner = auth("transport@demo.in")
        for request in client.get("/api/partner-requests", headers=partner).json():
            if request["proposal"] == proposal_id and request["status"] == "Pending":
                client.put(f"/api/partner-requests/{request['id']}", json={"accept": True}, headers=partner)
        assert any(x["id"] == order_id for x in client.get("/api/orders", headers=partner).json())
        assert client.put(f"/api/orders/{order_id}/status", json={"status": "Dispatched"}, headers=partner).status_code == 200
        assert client.put(f"/api/orders/{order_id}/status", json={"status": "Delivered"}, headers=buyer).status_code == 200
        assert client.get("/api/orders", headers=buyer).json()[0]["status"] == "Delivered"
