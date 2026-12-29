"""Requirement intelligence, approvals, partner requests, opportunities and orders."""
import os
import json
import re
from datetime import datetime, timezone

import httpx
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, ConfigDict
from sqlalchemy import ForeignKey

from .db import Base, M, col, Business, Requirement, Proposal, Participant, User
from .engine import extract, match, quote, capacity, normalise_product
from .extra import Listing, Event, PriceSnapshot, AccountProfile


class Note(Base):
    __tablename__ = "notifications"
    id: M[int] = col(primary_key=True)
    user_id: M[int] = col(ForeignKey("users.id"), index=True)
    text: M[str]
    created: M[datetime] = col(default=lambda: datetime.now(timezone.utc))


class Ask(Base):
    __tablename__ = "partner_requests"
    id: M[int] = col(primary_key=True)
    proposal_id: M[int] = col(ForeignKey("proposals.id"), index=True)
    listing_id: M[int] = col(ForeignKey("listings.id"), index=True)
    status: M[str] = col(default="Pending")


class Order(Base):
    __tablename__ = "orders"
    id: M[int] = col(primary_key=True)
    proposal_id: M[int] = col(ForeignKey("proposals.id"), unique=True, index=True)
    buyer_id: M[int] = col(ForeignKey("users.id"), index=True)
    status: M[str] = col(default="Confirmed")
    created: M[datetime] = col(default=lambda: datetime.now(timezone.utc))
    updated: M[datetime] = col(default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))


class Reading(BaseModel):
    model_config = ConfigDict(extra="ignore")
    product: str | None = None
    quantity: int | None = Field(None, gt=0)
    days: int | None = Field(None, gt=0)
    location: str | None = None
    budget: float | None = None
    specifications: str | None = None
    contradictions: list[str] = Field(default_factory=list)
    questions: list[str] = Field(default_factory=list)


class Text(BaseModel):
    text: str = Field(min_length=10, max_length=1000)


class Confirmed(Text):
    mode: str = Field(default="lowest_cost", pattern="^(lowest_cost|fewest_businesses|balanced)$")
    product: str = Field(default="cotton bag", min_length=2, max_length=60)
    quantity: int = Field(gt=0)
    days: int = Field(gt=0)
    location: str = Field(default="", max_length=120)
    specifications: str = Field(default="", max_length=300)


class Answer(BaseModel):
    accept: bool


class QuoteUpdate(BaseModel):
    packaging_per_unit: float = Field(ge=0)
    transport_total: float = Field(ge=0)
    margin_percent: float = Field(ge=0, le=500)


class Revision(BaseModel):
    text: str = Field(min_length=10, max_length=1000)
    product: str = Field(min_length=2, max_length=60)
    quantity: int = Field(gt=0)
    days: int = Field(gt=0)
    location: str = Field(default="", max_length=120)
    specifications: str = Field(default="", max_length=300)


ORDER_STATES = {"Confirmed", "In production", "Ready for dispatch", "Dispatched", "Delivered", "Cancelled"}


def _anthropic_json(system, payload, model):
    key = os.getenv("ANTHROPIC_API_KEY")
    if not key:
        return None, "no API key configured"
    try:
        response = httpx.post(
            "https://api.anthropic.com/v1/messages", timeout=35,
            headers={"x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json"},
            json={"model": model, "max_tokens": 1200, "system": system,
                  "messages": [{"role": "user", "content": json.dumps(payload, ensure_ascii=False)}]},
        )
        response.raise_for_status()
        content = "".join(x.get("text", "") for x in response.json().get("content", []) if x.get("type") == "text")
        match_json = re.search(r"\{.*\}", content, re.S)
        if not match_json:
            raise ValueError("The model did not return a JSON object")
        return json.loads(match_json.group()), None
    except Exception as exc:
        return None, f"LLM unavailable ({type(exc).__name__})"


def read(text):
    model = os.getenv("LLM_MODEL", "claude-haiku-5-5")
    result, why = _anthropic_json(
        "Extract one buyer requirement. Never infer missing facts. Return JSON only with keys: product (string or null), quantity (integer or null), days (integer or null), location (string or null), budget (number or null), specifications (string or null), contradictions (array of strings), questions (array of short clarification questions). Convert weeks to days. Keep product names concise and singular where possible.",
        {"buyer_request": text}, model,
    )
    if result is not None:
        try:
            parsed = Reading.model_validate(result).model_dump()
            parsed["product"] = normalise_product(parsed.get("product"))
            if not parsed["questions"]:
                parsed["questions"] = []
            return {**parsed, "source": "LLM", "model": model}
        except Exception:
            why = "LLM returned data that failed validation"
    f = extract(text)
    qs = {
        "quantity": "How many units do you need?",
        "days": "By when do you need the order?",
        "product": "Which product do you need?",
    }
    return {
        "product": f["product"], "quantity": f["quantity"], "days": f["days"],
        "location": f.get("location"), "budget": None, "specifications": f.get("specifications"),
        "contradictions": [],
        "questions": [qs[k] for k in f["missing"]] + ["What quality or size specifications are required?"],
        "source": f"Rule-based fallback, not AI ({why})",
    }


def tell(s, user_id, text):
    if user_id:
        s.add(Note(user_id=user_id, text=text))


def free_businesses(s, skip=None):
    out = []
    for b in s.query(Business):
        held = sum(x.quantity for x in s.query(Participant).join(Proposal, Proposal.id == Participant.proposal_id).filter(
            Participant.business_id == b.id, Participant.status == "Accepted", Participant.proposal_id != skip,
            Proposal.status.notin_(["Needs revision", "Declined by buyer", "Cancelled"])))
        out.append({c.name: getattr(b, c.name) for c in b.__table__.columns} |
                   {"free_capacity": max(0, b.free_capacity - held), "material_units": max(0, b.material_units - held)})
    return out


def _relevant_listings(s, requirement):
    product = (requirement.get("product") or "").lower()
    words = {w for w in re.findall(r"[a-z]+", product) if len(w) > 2}
    location = (requirement.get("location") or "").strip().lower()
    selected = []
    for listing in s.query(Listing).order_by(Listing.price):
        item = listing.item.lower()
        if listing.kind == "logistics":
            if not location or not listing.location or location in listing.location.lower() or listing.location.lower() in location:
                selected.append(listing)
            continue
        if not words or any(w in item for w in words) or ("cotton" in product and "fabric" in item):
            selected.append(listing)
    return selected


def invite(s, pid, business_id, qty):
    business = s.get(Business, business_id)
    if business:
        tell(s, business.owner_id, f"Proposal {pid}: please review your proposed share of {qty} units.")


def create_partner_requests(s, pid, requirement):
    for listing in _relevant_listings(s, requirement):
        exists = s.query(Ask).filter_by(proposal_id=pid, listing_id=listing.id).first()
        if not exists:
            s.add(Ask(proposal_id=pid, listing_id=listing.id))
            tell(s, listing.owner_id, f"New relevant sourcing request for proposal {pid}: {listing.item} ({requirement.get('quantity')} units requested).")


def open_proposal(s, req, f, m):
    proposal = Proposal(requirement_id=req.id, data={**m, "requirement": f, "quote": quote(m["production_cost"], f["quantity"])})
    s.add(proposal); s.flush()
    for allocation in m["allocation"]:
        s.add(Participant(proposal_id=proposal.id, business_id=allocation["business_id"], quantity=allocation["quantity"]))
        invite(s, proposal.id, allocation["business_id"], allocation["quantity"])
    create_partner_requests(s, proposal.id, f)
    tell(s, req.buyer_id, f"Collective proposal {proposal.id} created for review by entrepreneurs.")
    return proposal


def reallocate(s, proposal):
    """Recompute the order after a maker rejects. No rejected maker is re-invited."""
    rows = s.query(Participant).filter_by(proposal_id=proposal.id).all()
    declined = {x.business_id for x in rows if x.status == "Rejected"}
    requirement = proposal.data["requirement"]
    result = match(requirement, [b for b in free_businesses(s, proposal.id) if b["id"] not in declined])
    buyer_id = s.get(Requirement, proposal.requirement_id).buyer_id
    if not result["feasible"]:
        proposal.status = "Needs revision"
        tell(s, buyer_id, f"Proposal {proposal.id}: collective capacity is short by {result['gap']} units after a rejection.")
        return
    old = {x.business_id: x for x in rows if x.business_id not in declined}
    for allocation in result["allocation"]:
        participant = old.pop(allocation["business_id"], None)
        if participant and participant.quantity == allocation["quantity"]:
            continue
        if participant:
            participant.quantity = allocation["quantity"]
            participant.status = "Pending"
        else:
            s.add(Participant(proposal_id=proposal.id, business_id=allocation["business_id"], quantity=allocation["quantity"]))
        invite(s, proposal.id, allocation["business_id"], allocation["quantity"])
    for participant in old.values():
        s.delete(participant)
    proposal.data = {**result, "requirement": requirement, "quote": quote(result["production_cost"], requirement["quantity"])}
    proposal.status = "Pending approval"
    create_partner_requests(s, proposal.id, requirement)
    tell(s, buyer_id, f"Proposal {proposal.id}: collective capacity was recalculated after a rejection.")


def router(me, db, only):
    r = APIRouter(prefix="/api")

    @r.post("/requirements/analyse")
    def analyse(t: Text, u=Depends(me)):
        only(u, "buyer")
        return read(t.text)

    @r.post("/requirements")
    def create_requirement(t: Text, u=Depends(me), s=Depends(db)):
        only(u, "buyer")
        f = read(t.text)
        if not f.get("product") or not f.get("quantity") or not f.get("days"):
            raise HTTPException(422, {"message": "Please clarify the missing product, quantity or delivery deadline.", "analysis": f})
        result = _confirm_requirement(s, u, t.text, f["product"], f["quantity"], f["days"], f.get("location") or "", f.get("specifications") or "")
        return {"requirement": {"product": f["product"], "quantity": f["quantity"], "days": f["days"],
                                "location": f.get("location"), "specifications": f.get("specifications")},
                "match": {k: v for k, v in result.items() if k not in ("requirement_id", "message")},
                "message": result["message"]}

    @r.post("/requirements/confirm")
    def confirm(c: Confirmed, u=Depends(me), s=Depends(db)):
        only(u, "buyer")
        return _confirm_requirement(s, u, c.text, c.product, c.quantity, c.days, c.location, c.specifications, c.mode)

    @r.get("/proposals")
    def proposals(u=Depends(me), s=Depends(db)):
        output = []
        for proposal in s.query(Proposal).order_by(Proposal.id.desc()):
            requirement = s.get(Requirement, proposal.requirement_id)
            participants = s.query(Participant).filter_by(proposal_id=proposal.id).all()
            base = {"id": proposal.id, "status": proposal.status, "requirement": proposal.data["requirement"]}
            if u.role == "buyer" and requirement.buyer_id == u.id:
                output.append({**base, "quote": proposal.data["quote"], "participants": [
                    {"business_id": x.business_id, "name": s.get(Business, x.business_id).name,
                     "quantity": x.quantity, "status": x.status} for x in participants]})
            elif u.role == "entrepreneur":
                for participant in participants:
                    business = s.get(Business, participant.business_id)
                    if business and business.owner_id == u.id:
                        output.append({**base, "quantity": participant.quantity, "mine": participant.status})
        return output

    @r.put("/proposals/{pid}/status")
    def decide(pid: int, d: DecisionModel, u=Depends(me), s=Depends(db)):
        only(u, "entrepreneur")
        proposal = s.get(Proposal, pid)
        business = s.query(Business).filter_by(owner_id=u.id).first()
        participant = business and s.query(Participant).filter_by(proposal_id=pid, business_id=business.id).first()
        if not proposal or not participant:
            raise HTTPException(404, "Proposal not found")
        if participant.status != "Pending" or proposal.status != "Pending approval":
            raise HTTPException(409, "This proposal can no longer be changed")
        if d.status == "Accepted":
            held = sum(q.quantity for q in s.query(Participant).join(Proposal, Proposal.id == Participant.proposal_id).filter(
                Participant.business_id == business.id, Participant.status == "Accepted", Proposal.id != pid,
                Proposal.status.notin_(["Needs revision", "Declined by buyer", "Cancelled"])))
            available = min(business.free_capacity, business.material_units) - held
            if participant.quantity > available or not business.available:
                raise HTTPException(409, "Not enough free capacity or material to accept")
        participant.status = d.status
        s.add(Event(proposal_id=pid, user_id=u.id, status=d.status)); s.flush()
        buyer_id = s.get(Requirement, proposal.requirement_id).buyer_id
        if d.status == "Rejected":
            reallocate(s, proposal)
        elif d.status == "Needs revision":
            proposal.status = "Needs revision"
            tell(s, buyer_id, f"Proposal {pid}: an entrepreneur requested a revision.")
        else:
            statuses = [x.status for x in s.query(Participant).filter_by(proposal_id=pid) if x.status != "Rejected"]
            if statuses and all(value == "Accepted" for value in statuses):
                proposal.status = "Accepted"
                tell(s, buyer_id, f"Proposal {pid}: all participating entrepreneurs approved the collective proposal.")
        s.commit()
        return {"status": proposal.status}

    @r.put("/proposals/{pid}/revision")
    def revise(pid: int, body: Revision, u=Depends(me), s=Depends(db)):
        only(u, "buyer")
        proposal = s.get(Proposal, pid)
        if not proposal or s.get(Requirement, proposal.requirement_id).buyer_id != u.id:
            raise HTTPException(404, "Proposal not found")
        if proposal.status != "Needs revision":
            raise HTTPException(409, "Only proposals needing revision can be revised")
        requirement = s.get(Requirement, proposal.requirement_id)
        requirement.text = body.text
        f = {"mode": requirement.data.get("mode", "lowest_cost"), "product": normalise_product(body.product), "quantity": body.quantity, "days": body.days,
             "location": body.location, "specifications": body.specifications,
             "to_confirm": [k for k in ("location", "specifications") if not getattr(body, k)] or ["quality on sample"]}
        requirement.data = f
        for participant in s.query(Participant).filter_by(proposal_id=pid).all():
            s.delete(participant)
        # Discard stale partner requests because the revised order may need different resources.
        for ask in s.query(Ask).filter_by(proposal_id=pid).all():
            s.delete(ask)
        m = match(f, free_businesses(s, pid))
        proposal.data = {**m, "requirement": f, "quote": quote(m["production_cost"], f["quantity"])}
        if m["feasible"]:
            proposal.status = "Pending approval"
            for a in m["allocation"]:
                s.add(Participant(proposal_id=pid, business_id=a["business_id"], quantity=a["quantity"]))
                invite(s, pid, a["business_id"], a["quantity"])
            create_partner_requests(s, pid, f)
        else:
            proposal.status = "Needs revision"
        s.add(Event(proposal_id=pid, user_id=u.id, status="Buyer revised requirement"))
        s.commit()
        return {"status": proposal.status, "feasible": m["feasible"], "gap": m["gap"], "match": m}

    @r.put("/proposals/{pid}/quote")
    def update_quote(pid: int, body: QuoteUpdate, u=Depends(me), s=Depends(db)):
        only(u, "buyer")
        proposal = s.get(Proposal, pid)
        if not proposal or s.get(Requirement, proposal.requirement_id).buyer_id != u.id:
            raise HTTPException(404, "Proposal not found")
        if proposal.status not in ("Pending approval", "Accepted"):
            raise HTTPException(409, "Quotation can only be adjusted before the buyer confirms the order")
        requirement = proposal.data["requirement"]
        proposal.data = {**proposal.data, "quote": quote(
            proposal.data["production_cost"], requirement["quantity"],
            packaging=body.packaging_per_unit, transport=body.transport_total, margin=body.margin_percent)}
        s.add(Event(proposal_id=pid, user_id=u.id, status="Quotation assumptions updated"))
        s.commit()
        return {"quote": proposal.data["quote"], "status": proposal.status}

    @r.put("/proposals/{pid}/buyer")
    def buyer_answer(pid: int, a: Answer, u=Depends(me), s=Depends(db)):
        only(u, "buyer")
        proposal = s.get(Proposal, pid)
        if not proposal or s.get(Requirement, proposal.requirement_id).buyer_id != u.id:
            raise HTTPException(404, "Proposal not found")
        if proposal.status != "Accepted":
            raise HTTPException(409, "All entrepreneurs must accept before buyer confirmation")
        proposal.status = "Confirmed by buyer" if a.accept else "Declined by buyer"
        s.add(Event(proposal_id=pid, user_id=u.id, status=proposal.status))
        if a.accept:
            order = s.query(Order).filter_by(proposal_id=pid).first()
            if not order:
                s.add(Order(proposal_id=pid, buyer_id=u.id, status="Confirmed"))
        for participant in s.query(Participant).filter_by(proposal_id=pid, status="Accepted"):
            business = s.get(Business, participant.business_id)
            tell(s, business.owner_id, f"Proposal {pid}: {proposal.status}.")
        s.commit()
        return {"status": proposal.status}

    @r.get("/partner-requests")
    def asks(u=Depends(me), s=Depends(db)):
        only(u, "partner")
        output = []
        for ask, listing in s.query(Ask, Listing).join(Listing, Listing.id == Ask.listing_id).filter(Listing.owner_id == u.id):
            proposal = s.get(Proposal, ask.proposal_id)
            output.append({"id": ask.id, "proposal": ask.proposal_id, "item": listing.item,
                           "kind": listing.kind, "listing_price": listing.price, "available_quantity": listing.quantity,
                           "status": ask.status, "units": proposal.data["requirement"]["quantity"],
                           "product": proposal.data["requirement"].get("product"),
                           "days": proposal.data["requirement"].get("days")})
        return output

    @r.put("/partner-requests/{aid}")
    def answer(aid: int, a: Answer, u=Depends(me), s=Depends(db)):
        only(u, "partner")
        ask = s.get(Ask, aid)
        if not ask or s.get(Listing, ask.listing_id).owner_id != u.id:
            raise HTTPException(404, "Request not found")
        if ask.status != "Pending":
            raise HTTPException(409, "This request has already been answered")
        ask.status = "Accepted" if a.accept else "Rejected"
        buyer = s.get(Requirement, s.get(Proposal, ask.proposal_id).requirement_id).buyer_id
        tell(s, buyer, f"Proposal {ask.proposal_id}: {u.name} {ask.status.lower()} the sourcing request.")
        s.commit()
        return {"status": ask.status}

    @r.get("/opportunities")
    def radar(u=Depends(me), s=Depends(db)):
        only(u, "entrepreneur")
        free = free_businesses(s)
        mine = next((b for b in free if b["owner_id"] == u.id), None)
        if not mine:
            return []
        output = []
        for requirement in s.query(Requirement).order_by(Requirement.id.desc()):
            f = requirement.data
            proposal = s.query(Proposal).filter_by(requirement_id=requirement.id).first()
            if normalise_product(mine.get("product")) != normalise_product(f.get("product")):
                continue
            if proposal and proposal.status not in ("Needs revision", "Pending approval"):
                continue
            cap = capacity(mine, int(f.get("days") or 0))
            if cap <= 0:
                continue
            output.append({"id": requirement.id, "product": f["product"], "quantity": f["quantity"],
                           "days": f["days"], "location": f.get("location"), "specifications": f.get("specifications"),
                           "capacity": cap, "gap_after_me": max(0, int(f["quantity"]) - cap),
                           "why": f"Your business can contribute up to {cap} units in the available time. " +
                                 ("You may fulfil this alone." if cap >= f["quantity"] else "You would need additional entrepreneurs."),
                           "status": proposal.status if proposal else "Open"})
        return output

    @r.get("/notifications")
    def notes(u=Depends(me), s=Depends(db)):
        return [{"id": n.id, "text": n.text, "created": n.created} for n in
                s.query(Note).filter_by(user_id=u.id).order_by(Note.id.desc()).limit(20)]

    @r.get("/orders")
    def orders(u=Depends(me), s=Depends(db)):
        output = []
        for order in s.query(Order).order_by(Order.id.desc()):
            proposal = s.get(Proposal, order.proposal_id)
            requirement = s.get(Requirement, proposal.requirement_id)
            participants = s.query(Participant).filter_by(proposal_id=proposal.id).all()
            maker_ids = {s.get(Business, p.business_id).owner_id for p in participants
                         if p.status == "Accepted" and s.get(Business, p.business_id)}
            partner_ids = {s.get(Listing, a.listing_id).owner_id for a in s.query(Ask).filter_by(proposal_id=proposal.id, status="Accepted") if s.get(Listing, a.listing_id)}
            if u.id == order.buyer_id or u.id in maker_ids or u.id in partner_ids:
                output.append({"id": order.id, "proposal_id": proposal.id, "status": order.status,
                               "product": proposal.data["requirement"].get("product"),
                               "quantity": proposal.data["requirement"].get("quantity"),
                               "days": proposal.data["requirement"].get("days"), "created": order.created,
                               "buyer": s.get(User, order.buyer_id).name})
        return output

    @r.put("/orders/{oid}/status")
    def update_order(oid: int, body: OrderStatus, u=Depends(me), s=Depends(db)):
        order = s.get(Order, oid)
        if not order:
            raise HTTPException(404, "Order not found")
        proposal = s.get(Proposal, order.proposal_id)
        participants = s.query(Participant).filter_by(proposal_id=proposal.id).all()
        maker_ids = {s.get(Business, p.business_id).owner_id for p in participants
                     if p.status == "Accepted" and s.get(Business, p.business_id)}
        partner_ids = {s.get(Listing, a.listing_id).owner_id for a in s.query(Ask).filter_by(proposal_id=proposal.id, status="Accepted") if s.get(Listing, a.listing_id)}
        if u.id not in maker_ids and u.id not in partner_ids and u.id != order.buyer_id:
            raise HTTPException(404, "Order not found")
        if body.status not in ORDER_STATES:
            raise HTTPException(422, "Invalid order status")
        if u.role == "buyer":
            if body.status not in ("Cancelled", "Delivered"):
                raise HTTPException(403, "Buyer can only cancel or confirm delivery")
            if body.status == "Delivered" and order.status != "Dispatched":
                raise HTTPException(409, "The order must be dispatched before delivery can be confirmed")
            if body.status == "Cancelled" and order.status in ("Delivered", "Cancelled"):
                raise HTTPException(409, "This order can no longer be cancelled")
        elif u.role == "entrepreneur":
            if body.status == "In production" and order.status != "Confirmed":
                raise HTTPException(409, "Production can begin only after order confirmation")
            if body.status == "Ready for dispatch" and order.status != "In production":
                raise HTTPException(409, "Mark the order in production before preparing dispatch")
            if body.status not in ("In production", "Ready for dispatch"):
                raise HTTPException(403, "Entrepreneurs can update production progress only")
        elif u.role == "partner":
            if body.status == "Dispatched" and order.status != "Ready for dispatch":
                raise HTTPException(409, "The entrepreneurs must mark the order ready for dispatch first")
            if body.status != "Dispatched":
                raise HTTPException(403, "Partners can mark an approved order as dispatched only")
        order.status = body.status
        tell(s, order.buyer_id, f"Order {oid} status updated to {body.status}.")
        for participant in participants:
            business = s.get(Business, participant.business_id)
            tell(s, business.owner_id, f"Order {oid} status updated to {body.status}.")
        s.commit()
        return {"id": oid, "status": order.status}

    @r.get("/dashboard")
    def dashboard(u=Depends(me), s=Depends(db)):
        if u.role == "buyer":
            reqs = s.query(Requirement).filter_by(buyer_id=u.id).all()
            ids = [p.id for p in s.query(Proposal).filter(Proposal.requirement_id.in_([q.id for q in reqs])).all()] if reqs else []
            return {"role": u.role, "requirements": len(reqs), "proposals": len(ids),
                    "confirmed_orders": s.query(Order).filter_by(buyer_id=u.id).count()}
        if u.role == "entrepreneur":
            business = s.query(Business).filter_by(owner_id=u.id).first()
            participants = s.query(Participant).filter(Participant.business_id == business.id).all() if business else []
            return {"role": u.role, "business_profile": bool(business), "opportunities": len(radar(u, s)),
                    "collaboration_requests": sum(1 for x in participants if x.status == "Pending"),
                    "accepted_allocations": sum(1 for x in participants if x.status == "Accepted")}
        listing_count = s.query(Listing).filter_by(owner_id=u.id).count()
        request_count = s.query(Ask).join(Listing, Listing.id == Ask.listing_id).filter(Listing.owner_id == u.id, Ask.status == "Pending").count()
        return {"role": u.role, "listings": listing_count, "pending_requests": request_count}

    return r


class DecisionModel(BaseModel):
    status: str = Field(pattern="^(Accepted|Rejected|Needs revision)$")


class OrderStatus(BaseModel):
    status: str = Field(min_length=3, max_length=40)


def _confirm_requirement(s, user, text, product, quantity, days, location, specifications, mode="lowest_cost"):
    product = normalise_product(product)
    if not product:
        raise HTTPException(422, "Please enter a valid product")
    requirement_data = {"mode": mode, "product": product, "quantity": quantity, "days": days,
                        "location": location, "specifications": specifications,
                        "to_confirm": [k for k in ("location", "specifications") if not (location if k == "location" else specifications)] or ["quality on sample"]}
    requirement = Requirement(buyer_id=user.id, text=text, data=requirement_data)
    s.add(requirement); s.flush()
    result = match(requirement_data, free_businesses(s))
    if result["feasible"]:
        open_proposal(s, requirement, requirement_data, result)
    else:
        tell(s, user.id, f"Requirement {requirement.id} saved. Current suitable collective capacity is {result['combined_capacity']}; short by {result['gap']} units.")
    s.commit()
    return {**result, "requirement_id": requirement.id,
            "message": "A collective proposal was created." if result["feasible"] else "Requirement saved, but current capacity is insufficient."}
