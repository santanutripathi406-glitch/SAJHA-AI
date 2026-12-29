"""Business directory, verified-transaction reviews, order messages and buyer drafts."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import ForeignKey
from .db import Base, Business, Participant, Proposal, Requirement, M, col
from .ops import Shipment, Verified

class Review(Base):
    __tablename__ = "reviews"
    participant_id: M[int] = col(ForeignKey("participants.id"), primary_key=True)
    rating: M[int]; comment: M[str]
class Message(Base):
    __tablename__ = "order_messages"
    id: M[int] = col(primary_key=True); participant_id: M[int] = col(ForeignKey("participants.id"), index=True)
    sender: M[str]; body: M[str]
class Draft(Base):
    __tablename__ = "requirement_drafts"
    id: M[int] = col(primary_key=True); buyer_id: M[int] = col(ForeignKey("users.id"), index=True); text: M[str]

class NewReview(BaseModel): rating: int = Field(ge=1, le=5); comment: str = Field(default="", max_length=300)
class NewText(BaseModel): text: str = Field(min_length=1, max_length=1000, pattern=r"\S")

def router(me, db, only):
    r = APIRouter(prefix="/api")
    def party(pid, u, s):  # only the buyer and the manufacturer of this job
        p = s.get(Participant, pid)
        if p:
            prop = s.get(Proposal, p.proposal_id); req = s.get(Requirement, prop.requirement_id)
            if prop.status == "Accepted" and p.status == "Accepted" and u.id in (req.buyer_id, s.get(Business, p.business_id).owner_id):
                return p
        raise HTTPException(404, "Order not found")
    @r.get("/directory")
    def directory(u=Depends(me), s=Depends(db)):
        out = []
        for b in s.query(Business).order_by(Business.name):
            marks = [x.rating for x in s.query(Review).join(Participant, Participant.id == Review.participant_id).filter(Participant.business_id == b.id)]
            out.append({"id": b.id, "name": b.name, "product": getattr(b, "product", ""), "location": getattr(b, "location", ""),
                        "verified": s.get(Verified, b.id) is not None, "reviews": len(marks),
                        "rating": round(sum(marks) / len(marks), 1) if marks else None})
        return out
    @r.post("/reviews/{pid}", status_code=201)
    def review(pid: int, n: NewReview, u=Depends(me), s=Depends(db)):
        only(u, "buyer"); party(pid, u, s); x = s.get(Shipment, pid)
        if not x or x.stage != 4: raise HTTPException(409, "Confirm receipt before reviewing")
        if s.get(Review, pid): raise HTTPException(409, "You already reviewed this order")
        s.add(Review(participant_id=pid, **n.model_dump())); s.commit(); return {"ok": True}
    @r.get("/messages/{pid}")
    def thread(pid: int, u=Depends(me), s=Depends(db)):
        party(pid, u, s)
        return [{"sender": m.sender, "text": m.body} for m in s.query(Message).filter_by(participant_id=pid).order_by(Message.id)]
    @r.post("/messages/{pid}", status_code=201)
    def send(pid: int, n: NewText, u=Depends(me), s=Depends(db)):
        party(pid, u, s); s.add(Message(participant_id=pid, sender=u.name, body=n.text.strip())); s.commit(); return {"ok": True}
    @r.get("/drafts")
    def drafts(u=Depends(me), s=Depends(db)):
        only(u, "buyer")
        return {"drafts": [{"id": d.id, "text": d.text} for d in s.query(Draft).filter_by(buyer_id=u.id).order_by(Draft.id.desc())],
                "previous": [{"id": q.id, "text": q.text} for q in s.query(Requirement).filter_by(buyer_id=u.id).order_by(Requirement.id.desc()).limit(10)]}
    @r.post("/drafts", status_code=201)
    def save(n: NewText, u=Depends(me), s=Depends(db)):
        only(u, "buyer"); s.add(Draft(buyer_id=u.id, text=n.text)); s.commit(); return {"ok": True}
    return r
