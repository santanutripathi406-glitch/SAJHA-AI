"""Explainable market, price and sourcing intelligence grounded in saved listings."""
import csv
import io
import os
from statistics import mean

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from .db import User
from .extra import Listing, PriceSnapshot
from .flow import _anthropic_json


class MarketQuery(BaseModel):
    query: str = Field(default="", max_length=100)
    location: str = Field(default="", max_length=100)


class SourcingQuery(BaseModel):
    product: str = Field(min_length=2, max_length=80)
    quantity: int = Field(gt=0)
    location: str = Field(default="", max_length=100)


class CsvImport(BaseModel):
    csv_text: str = Field(min_length=10, max_length=100000)


def _market_stats(records):
    prices = [float(x["price"]) for x in records if x.get("price") is not None]
    return {
        "record_count": len(records),
        "minimum_price": round(min(prices), 2) if prices else None,
        "maximum_price": round(max(prices), 2) if prices else None,
        "average_price": round(mean(prices), 2) if prices else None,
        "currency": "INR",
    }


def _to_dict(x):
    return {"id": x.id, "kind": x.kind, "item": x.item, "location": x.location,
            "price": float(x.price), "quantity": x.quantity,
            "updated": x.updated.isoformat() if x.updated else None,
            "partner": getattr(x, "partner_name", None)}


def router(me, db, only):
    r = APIRouter(prefix="/api")

    @r.get("/market/prices")
    def prices(q: str = "", location: str = "", u=Depends(me), s=Depends(db)):
        query = s.query(Listing).filter(Listing.item.icontains(q), Listing.location.icontains(location))
        items = query.order_by(Listing.item, Listing.price).all()
        records = [_to_dict(x) for x in items]
        groups = {}
        for item in records:
            groups.setdefault(item["item"], []).append(item["price"])
        return {"source_note": "Partner-entered listings; not independently verified live market prices.",
                "records": records,
                "by_item": [{"item": name, **_market_stats([{"price": p} for p in values])}
                            for name, values in sorted(groups.items())]}

    @r.get("/market/price-history")
    def history(q: str = "", u=Depends(me), s=Depends(db)):
        snapshots = s.query(PriceSnapshot).filter(PriceSnapshot.item.icontains(q)).order_by(PriceSnapshot.recorded_at.asc()).all()
        return {"source_note": "Snapshots captured when partners create or update listings. Historical depth grows as listings are updated.",
                "records": [{"id": x.id, "item": x.item, "location": x.location, "price": x.price,
                             "quantity": x.quantity, "recorded_at": x.recorded_at} for x in snapshots]}

    @r.post("/market/prices/import-csv")
    def import_csv(body: CsvImport, u=Depends(me), s=Depends(db)):
        only(u, "partner")
        try:
            reader = csv.DictReader(io.StringIO(body.csv_text))
            required = {"kind", "item", "location", "price", "quantity"}
            if not reader.fieldnames or not required.issubset({x.strip().lower() for x in reader.fieldnames}):
                raise ValueError("CSV headers must include kind,item,location,price,quantity")
            count = 0
            for raw in reader:
                item = {k.strip().lower(): (v or "").strip() for k, v in raw.items() if k}
                if item.get("kind") not in ("material", "logistics"):
                    raise ValueError("kind must be material or logistics")
                price_value, quantity_value = float(item["price"]), int(item["quantity"])
                if price_value <= 0 or quantity_value < 0 or len(item.get("item", "")) < 2 or len(item.get("location", "")) < 2:
                    raise ValueError("Every row needs a valid item, location, positive price and non-negative quantity")
                listing = Listing(owner_id=u.id, kind=item["kind"], item=item["item"], location=item["location"],
                                  price=price_value, quantity=quantity_value)
                s.add(listing); s.flush()
                s.add(PriceSnapshot(listing_id=listing.id, owner_id=u.id, kind=listing.kind, item=listing.item,
                                    location=listing.location, price=listing.price, quantity=listing.quantity))
                count += 1
            if not count:
                raise ValueError("CSV contains no data rows")
            s.commit()
            return {"imported": count, "message": f"Imported {count} partner listings and created price snapshots."}
        except (ValueError, KeyError, TypeError) as exc:
            s.rollback()
            raise HTTPException(422, str(exc))

    @r.post("/intelligence/market-analysis")
    def market_analysis(body: MarketQuery, u=Depends(me), s=Depends(db)):
        query = s.query(Listing).filter(Listing.item.icontains(body.query), Listing.location.icontains(body.location))
        records = [_to_dict(x) for x in query.order_by(Listing.price).limit(60).all()]
        stats = _market_stats(records)
        names = sorted({x["item"] for x in records})
        payload = {"query": body.query, "location": body.location, "observed_supplier_records": records,
                   "calculated_statistics": stats}
        ai, reason = _anthropic_json(
            "You are a cautious market research assistant. Analyse ONLY the supplied partner-entered listings and calculated statistics. Never invent competitor names, market size, market share, price trends, or external facts. Return JSON with keys summary (string), observations (array of strings), risks (array of strings), opportunities (array of strings). Clearly say when evidence is insufficient.",
            payload, os.getenv("LLM_MODEL", "claude-haiku-5-5"),
        )
        if not ai:
            if records:
                observations = [f"{stats['record_count']} saved supplier listings match this search.",
                                f"Recorded prices range from ₹{stats['minimum_price']} to ₹{stats['maximum_price']}; average ₹{stats['average_price']}.",
                                "These are partner-entered asking prices, not verified market benchmarks."]
                summary = "A limited supplier landscape was calculated from the records currently stored in SAJHA AI."
                risks = ["The sample may not represent the wider market.", "Listings may be outdated or unverified."]
                opportunities = [f"Compare quotations for: {', '.join(names[:5])}.", "Request updated quotations before committing to an order."]
            else:
                summary = "No matching supplier records are available yet. Add partner listings before drawing market conclusions."
                observations, risks, opportunities = [], ["There is insufficient local data for competitor or price conclusions."], ["Invite relevant partners to add current quotations."]
            ai = {"summary": summary, "observations": observations, "risks": risks, "opportunities": opportunities}
            source = "Deterministic analysis of saved records; not generative AI"
        else:
            source = "LLM interpretation grounded in saved records"
        return {**ai, "statistics": stats, "records": records,
                "data_quality": "Partner-entered, may be unverified", "analysis_source": source,
                "llm_fallback_reason": reason if not ai else None}

    @r.post("/intelligence/sourcing")
    def sourcing(body: SourcingQuery, u=Depends(me), s=Depends(db)):
        tokens = [x for x in body.product.lower().replace("-", " ").split() if len(x) > 2]
        listings = s.query(Listing).filter(Listing.kind == "material").order_by(Listing.price).all()
        matched = []
        for listing in listings:
            item = listing.item.lower()
            item_match = any(token in item for token in tokens) or ("cotton" in body.product.lower() and "fabric" in item)
            location_match = not body.location or body.location.lower() in listing.location.lower() or listing.location.lower() in body.location.lower()
            if item_match and location_match:
                matched.append({"id": listing.id, "partner": s.get(User, listing.owner_id).name,
                                "item": listing.item, "location": listing.location, "price": listing.price,
                                "available_quantity": listing.quantity,
                                "quantity_gap": max(0, body.quantity - listing.quantity),
                                "availability": "Sufficient for requested quantity" if listing.quantity >= body.quantity else "Partial availability"})
        payload = {"requested_product": body.product, "requested_quantity": body.quantity,
                   "requested_location": body.location, "matched_supplier_listings": matched}
        ai, reason = _anthropic_json(
            "You are a sourcing assistant. Recommend only from the supplied matching supplier listings. Do not invent suppliers, prices, availability or delivery commitments. Return JSON with keys summary (string), recommendations (array of strings), cautions (array of strings). If no listings match, say so.",
            payload, os.getenv("LLM_MODEL", "claude-haiku-5-5"),
        )
        if ai:
            advice, source = ai, "LLM recommendations grounded in saved supplier listings"
        else:
            advice = {
                "summary": f"Found {len(matched)} matching material listing(s)." if matched else "No matching material listings were found.",
                "recommendations": ([f"Compare {x['partner']}'s {x['item']} listing at ₹{x['price']} with {x['available_quantity']} units available." for x in matched[:5]]
                                     if matched else ["Ask partners to publish relevant materials and current quantities."]),
                "cautions": ["Availability and prices are partner-entered and should be reconfirmed before purchase."]
            }
            source = "Deterministic supplier matching; not generative AI"
        return {**advice, "matches": matched, "analysis_source": source,
                "llm_fallback_reason": reason if not ai else None}

    return r
