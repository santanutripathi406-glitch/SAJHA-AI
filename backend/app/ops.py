"""Milestone shipment tracking (no GPS) and the admin panel."""
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import ForeignKey, update
from .db import Base, Business, Participant, Proposal, Requirement, User, Session, M, col
from .production import Production

STAGES = ["Not dispatched", "Picked up", "In transit", "Delivered", "Received by buyer"]

class Shipment(Base):
    __tablename__ = "shipments"
    participant_id: M[int] = col(ForeignKey("participants.id"), primary_key=True); stage: M[int] = col(default=0)
class Suspension(Base):
    __tablename__ = "suspensions"
    user_id: M[int] = col(ForeignKey("users.id"), primary_key=True)
class Verified(Base):
    __tablename__ = "verified_businesses"
    business_id: M[int] = col(ForeignKey("businesses.id"), primary_key=True)
class Audit(Base):
    __tablename__ = "admin_audit"
    id: M[int] = col(primary_key=True); admin_id: M[int]; action: M[str]
    created: M[datetime] = col(default=lambda: datetime.now(timezone.utc))

def seed_admin(hash_pw):
    with Session.begin() as s:
        if not s.query(User).filter_by(email="admin@demo.in").first():
            s.add(User(email="admin@demo.in", name="Demo admin", role="admin", password=hash_pw("demo1234")))

def router(me, db, only):
    r = APIRouter(prefix="/api")
    def jobs(u, s):
        if u.role not in ("buyer", "entrepreneur"): raise HTTPException(403, "Not available for this role")
        return (s.query(Participant, Requirement, Business)
            .join(Proposal, Proposal.id == Participant.proposal_id)
            .join(Requirement, Requirement.id == Proposal.requirement_id)
            .join(Business, Business.id == Participant.business_id)
            .filter(Proposal.status == "Accepted", Participant.status == "Accepted",
                    (Requirement.buyer_id if u.role == "buyer" else Business.owner_id) == u.id))
    @r.get("/shipments")
    def shipments(u=Depends(me), s=Depends(db)):
        out = []
        for p, req, b in jobs(u, s):
            x, made = s.get(Shipment, p.id), s.get(Production, p.id)
            n = x.stage if x else 0
            owner_turn = u.role == "entrepreneur" and n < 3 and (n > 0 or bool(made and made.passed >= p.quantity))
            out.append({"id": p.id, "order": p.proposal_id, "product": req.data.get("product"), "business": b.name,
                        "quantity": p.quantity, "status": STAGES[n],
                        "next": STAGES[n + 1] if owner_turn or (u.role == "buyer" and n == 3) else None})
        return out
    @r.post("/shipments/{pid}/advance")
    def advance(pid: int, u=Depends(me), s=Depends(db)):
        if not any(p.id == pid for p, _, _ in jobs(u, s)): raise HTTPException(404, "Shipment not found")
        p, x = s.get(Participant, pid), s.get(Shipment, pid)
        if not x: x = Shipment(participant_id=pid, stage=0); s.add(x); s.flush()
        n = x.stage
        if not ((u.role == "entrepreneur" and n < 3) or (u.role == "buyer" and n == 3)):
            raise HTTPException(409, "This step is not yours to confirm")
        made = s.get(Production, pid)
        if n == 0 and not (made and made.passed >= p.quantity):
            raise HTTPException(409, "All units must pass quality before pickup")
        if s.execute(update(Shipment).where(Shipment.participant_id == pid, Shipment.stage == n).values(stage=n + 1)).rowcount != 1:
            raise HTTPException(409, "Already updated")
        s.commit(); return {"status": STAGES[n + 1]}

    @r.get("/admin/overview")
    def overview(u=Depends(me), s=Depends(db)):
        only(u, "admin")
        off = {x.user_id for x in s.query(Suspension)}; ok = {x.business_id for x in s.query(Verified)}
        return {"users": [{"id": x.id, "name": x.name, "email": x.email, "role": x.role, "suspended": x.id in off} for x in s.query(User).order_by(User.id)],
                "businesses": [{"id": b.id, "name": b.name, "verified": b.id in ok} for b in s.query(Business).order_by(Business.id)],
                "audit": [a.action for a in s.query(Audit).order_by(Audit.id.desc()).limit(20)]}
    def toggle(s, u, model, key, value, action):
        row = s.get(model, value)
        s.delete(row) if row else s.add(model(**{key: value}))
        s.add(Audit(admin_id=u.id, action=f"{action} #{value}: {'off' if row else 'on'}")); s.commit()
        return {"on": not row}
    @r.post("/admin/users/{uid}/suspension")
    def suspend(uid: int, u=Depends(me), s=Depends(db)):
        only(u, "admin"); t = s.get(User, uid)
        if not t or t.role == "admin": raise HTTPException(409, "This account cannot be suspended")
        return toggle(s, u, Suspension, "user_id", uid, "Suspension of user")
    @r.post("/admin/businesses/{bid}/verification")
    def verify(bid: int, u=Depends(me), s=Depends(db)):
        only(u, "admin")
        if not s.get(Business, bid): raise HTTPException(404, "Business not found")
        return toggle(s, u, Verified, "business_id", bid, "Verification of business")
    return r
