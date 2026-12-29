from app.engine import match

def test_matching_modes():
    biz = [{"id": i, "name": n, "product": "cotton bag", "daily_capacity": 100, "free_capacity": cap,
            "material_units": cap, "working_days": 7, "unit_cost": cost, "available": True}
           for i, n, cap, cost in ((1, "A", 150, 35), (2, "B", 200, 32), (3, "C", 180, 34))]
    for mode in ("lowest_cost", "fewest_businesses", "balanced"):
        r = match({"product": "cotton bag", "quantity": 301, "days": 10, "mode": mode}, biz)
        assert r["feasible"] and sum(a["quantity"] for a in r["allocation"]) == 301
        assert all(0 < a["quantity"] <= a["capacity"] for a in r["allocation"])
    short = match({"product": "cotton bag", "quantity": 999, "days": 10, "mode": "balanced"}, biz)
    assert not short["feasible"] and short["gap"] == 999 - 530
