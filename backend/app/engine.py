"""Deterministic requirement parsing, capacity allocation and costing.

Numerical decisions are intentionally deterministic; an LLM may explain them but
must not replace these calculations.
"""
import math
import re

PRODUCT_ALIASES = {
    "bags": "bag", "totes": "bag", "tote bags": "bag", "cotton bags": "cotton bag",
    "shirts": "shirt", "t-shirts": "shirt", "bottles": "bottle", "mugs": "mug",
    "boxes": "box", "pieces": "unit", "units": "unit", "items": "item",
}


def normalise_product(value):
    if not value:
        return None
    text = re.sub(r"[^a-z0-9 -]", " ", str(value).lower())
    text = re.sub(r"\s+", " ", text).strip()
    if "cotton" in text and ("bag" in text or "tote" in text):
        return "cotton bag"
    for alias, canonical in PRODUCT_ALIASES.items():
        if text == alias or text.endswith(" " + alias):
            prefix = text[:-len(alias)].strip()
            return (prefix + " " + canonical).strip() if prefix else canonical
    if text.endswith("s") and not text.endswith("ss"):
        text = text[:-1]
    return text or None


def extract(text):
    """Conservative offline parser. It supports common product nouns, not only bags."""
    t = text.lower()
    quantity = re.search(
        r"\b(\d[\d,]*)\s+(?:((?:[a-z][a-z-]*\s+){0,5}))?(bags?|totes?|shirts?|t-shirts?|bottles?|mugs?|boxes?|pieces?|units?|items?)\b",
        t,
    )
    q = int(quantity.group(1).replace(",", "")) if quantity else None
    product = normalise_product(((quantity.group(2) or "") + quantity.group(3)).strip()) if quantity else None
    # A simple noun fallback for requests such as "500 cotton bags".
    if not product and ("cotton" in t and ("bag" in t or "tote" in t)):
        product = "cotton bag"
    d = re.search(r"\b(\d+)\s*(days?|weeks?)\b", t)
    days = int(d.group(1)) * (7 if d and d.group(2).startswith("week") else 1) if d else None
    loc = re.search(r"\b(?:(?:deliver(?:ed)?|ship|send)\s+to\s*|location\s*:\s*)([a-z][a-z .-]{1,40}?)(?=\s+(?:within|in|by|before)\b|[,.;]|$)", text, re.I)
    location = loc.group(1).strip(" .,;") if loc else None
    missing = [k for k, v in (("product", product), ("quantity", q), ("days", days)) if not v]
    return {
        "product": product, "quantity": q, "days": days,
        "location": location, "specifications": None,
        "material": "cotton" if "cotton" in t else None,
        "missing": missing,
        "to_confirm": ["delivery location", "size and specifications", "quality requirements"],
    }


def capacity(b, days):
    if not b.get("available", True) or days <= 0:
        return 0
    working = math.floor(days * int(b.get("working_days", 6)) / 7)
    return max(0, min(int(b.get("free_capacity", 0)), int(b.get("daily_capacity", 0)) * working,
                      int(b.get("material_units", 0))))


def match(req, businesses):
    product = normalise_product(req.get("product"))
    rows = []
    for b in businesses:
        if normalise_product(b.get("product")) != product:
            continue
        cap = capacity(b, int(req["days"]))
        if cap > 0:
            rows.append((b, cap))
    rows.sort(key=lambda r: (float(r[0].get("unit_cost", 0)), r[0]["id"]))
    mode = req.get("mode", "lowest_cost")
    if mode == "fewest_businesses":
        rows.sort(key=lambda r: (-r[1], float(r[0].get("unit_cost", 0)), r[0]["id"]))
    left, alloc = int(req["quantity"]), []
    total = sum(c for _, c in rows)
    shares = {}
    if mode == "balanced" and total >= left:  # proportional to capacity, whole units
        shares = {b["id"]: left * c // total for b, c in rows}
        spare = left - sum(shares.values())
        for b, c in sorted(rows, key=lambda r: (-(left * r[1] % total), r[0]["id"]))[:spare]:
            shares[b["id"]] += 1
    for b, cap in rows:
        take = shares[b["id"]] if shares else min(cap, left)
        if take:
            left -= take
            alloc.append({
                "business_id": b["id"], "name": b["name"], "product": product,
                "quantity": take, "capacity": cap, "unit_cost": float(b["unit_cost"]),
                "cost": round(take * float(b["unit_cost"]), 2),
                "reason": f"Matches {product}; can supply up to {cap} units in {req['days']} days at ₹{b['unit_cost']}/unit.",
            })
    return {
        "allocation": alloc, "combined_capacity": sum(c for _, c in rows), "gap": max(0, left),
        "feasible": left == 0, "production_cost": round(sum(a["cost"] for a in alloc), 2),
        "individual": [b["name"] for b, c in rows if c >= int(req["quantity"])],
        "evaluated_businesses": len(rows),
    }


def quote(production, qty, packaging=2.0, transport=1500.0, margin=15.0):
    if qty <= 0:
        raise ValueError("Quantity must be greater than zero")
    material_and_labour = round(float(production), 2)
    packaging_total = round(float(packaging) * qty, 2)
    transport_total = round(float(transport), 2)
    total = material_and_labour + packaging_total + transport_total
    price = total * (1 + float(margin) / 100)
    return {
        "production": material_and_labour, "packaging": packaging_total, "transport": transport_total,
        "margin_percent": float(margin), "packaging_per_unit": float(packaging),
        "transport_total": float(transport), "total_cost": round(total, 2),
        "unit_cost": round(total / qty, 2), "selling_price": round(price, 2),
        "unit_price": round(price / qty, 2),
        "cost_breakdown": {"production": material_and_labour, "packaging": packaging_total,
                           "transport": transport_total},
        "assumptions": "Sample estimates, not live market prices. Production cost is based on entrepreneur-entered unit cost. Packaging and transport are illustrative defaults; taxes are excluded.",
    }
