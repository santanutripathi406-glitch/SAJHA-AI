"""Production progress and quality results for each accepted allocation."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import ForeignKey
from .db import Base, Business, Participant, Proposal, Requirement, M, col

class Production(Base):
    __tablename__ = "production_progress"
    participant_id: M[int] = col(ForeignKey("participants.id"), primary_key=True)
    produced: M[int] = col(default=0); passed: M[int] = col(default=0); rejected: M[int] = col(default=0)

class Progress(BaseModel):
    produced: int = Field(ge=0); passed: int = Field(ge=0); rejected: int = Field(ge=0)

def router(me, db, only):
    r = APIRouter(prefix="/api/production")
    @r.get("")
    def jobs(u=Depends(me), s=Depends(db)):
        if u.role not in ("buyer", "entrepreneur"): raise HTTPException(403, "Not available for this role")
        q = (s.query(Participant, Proposal, Requirement, Business)
             .join(Proposal, Proposal.id == Participant.proposal_id)
             .join(Requirement, Requirement.id == Proposal.requirement_id)
             .join(Business, Business.id == Participant.business_id)
             .filter(Proposal.status == "Accepted", Participant.status == "Accepted",
                     (Requirement.buyer_id if u.role == "buyer" else Business.owner_id) == u.id))
        out = []
        for p, prop, req, b in q.order_by(Participant.id.desc()):
            x = s.get(Production, p.id)
            out.append({"id": p.id, "order": prop.id, "product": req.data.get("product"), "business": b.name,
                        "quantity": p.quantity, "produced": x.produced if x else 0,
                        "passed": x.passed if x else 0, "rejected": x.rejected if x else 0})
        return out
    @r.put("/{pid}")
    def save(pid: int, n: Progress, u=Depends(me), s=Depends(db)):
        only(u, "entrepreneur")
        p = s.get(Participant, pid); b = p and s.get(Business, p.business_id)
        if not b or b.owner_id != u.id: raise HTTPException(404, "Job not found")
        if p.status != "Accepted" or s.get(Proposal, p.proposal_id).status != "Accepted":
            raise HTTPException(409, "Order is not accepted")
        if n.produced > p.quantity: raise HTTPException(422, "Produced is more than the allocation")
        if n.passed + n.rejected > n.produced: raise HTTPException(422, "Inspected is more than produced")
        s.merge(Production(participant_id=pid, **n.model_dump())); s.commit()
        return {"ok": True}
    return r
