"""Product catalogue, private order documents and simple insights from real records."""
import base64, binascii
from collections import Counter
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import ForeignKey
from .db import Base, Business, Participant, Proposal, Requirement, M, col
from .inventory import Item
from .ops import Shipment, STAGES

class Product(Base):
    __tablename__ = "catalogue_products"
    id: M[int] = col(primary_key=True); business_id: M[int] = col(ForeignKey("businesses.id"), index=True)
    name: M[str]; details: M[str]; price_paise: M[int]; moq: M[int]
class Document(Base):
    __tablename__ = "order_documents"
    id: M[int] = col(primary_key=True); participant_id: M[int] = col(ForeignKey("participants.id"), index=True)
    name: M[str]; content: M[str]

class NewProduct(BaseModel):
    name: str = Field(min_length=2, max_length=80); details: str = Field(default="", max_length=300)
    price: float = Field(gt=0, le=10**7); moq: int = Field(ge=1, le=10**7)
class Upload(BaseModel):
    name: str = Field(min_length=1, max_length=100); content: str = Field(max_length=1_400_000)

def router(me, db, only):
    r = APIRouter(prefix="/api")
    def jobs(u, s):
        q = (s.query(Participant).join(Proposal, Proposal.id == Participant.proposal_id)
             .join(Requirement, Requirement.id == Proposal.requirement_id).join(Business, Business.id == Participant.business_id)
             .filter(Proposal.status == "Accepted", Participant.status == "Accepted"))
        if u.role not in ("buyer", "entrepreneur"): raise HTTPException(403, "Not available for this role")
        return q.filter((Requirement.buyer_id if u.role == "buyer" else Business.owner_id) == u.id).all()
    def check(pid, u, s):
        if not any(p.id == pid for p in jobs(u, s)): raise HTTPException(404, "Order not found")
    @r.get("/catalogue")
    def catalogue(u=Depends(me), s=Depends(db)):
        rows = s.query(Product, Business).join(Business, Business.id == Product.business_id).order_by(Product.name)
        return [{"id": p.id, "name": p.name, "details": p.details, "price": p.price_paise / 100, "moq": p.moq,
                 "business": b.name, "mine": b.owner_id == u.id} for p, b in rows]
    @r.post("/catalogue", status_code=201)
    def add(n: NewProduct, u=Depends(me), s=Depends(db)):
        only(u, "entrepreneur"); b = s.query(Business).filter_by(owner_id=u.id).first()
        if not b: raise HTTPException(409, "Complete your business profile first")
        s.add(Product(business_id=b.id, name=n.name, details=n.details, price_paise=round(n.price * 100), moq=n.moq)); s.commit()
        return {"ok": True}
    @r.delete("/catalogue/{pid}")
    def remove(pid: int, u=Depends(me), s=Depends(db)):
        p = s.get(Product, pid)
        if not p or s.get(Business, p.business_id).owner_id != u.id: raise HTTPException(404, "Product not found")
        s.delete(p); s.commit(); return {"ok": True}
    @r.get("/documents/{pid}")
    def files(pid: int, u=Depends(me), s=Depends(db)):
        check(pid, u, s)
        return [{"id": d.id, "name": d.name, "content": d.content} for d in s.query(Document).filter_by(participant_id=pid)]
    @r.post("/documents/{pid}", status_code=201)
    def upload(pid: int, f: Upload, u=Depends(me), s=Depends(db)):
        check(pid, u, s)
        try: raw = base64.b64decode(f.content, validate=True)
        except binascii.Error: raise HTTPException(422, "Invalid file")
        if len(raw) > 1_000_000 or not raw.startswith((b"%PDF", b"\x89PNG", b"\xff\xd8\xff")):
            raise HTTPException(422, "Only PDF, PNG or JPG up to 1 MB")
        if s.query(Document).filter_by(participant_id=pid).count() >= 5: raise HTTPException(409, "Limit of 5 files reached")
        s.add(Document(participant_id=pid, name=f.name, content=f.content)); s.commit(); return {"ok": True}
    @r.get("/insights")
    def insights(u=Depends(me), s=Depends(db)):
        ps = jobs(u, s)
        stages = Counter(STAGES[x.stage] if (x := s.get(Shipment, p.id)) else STAGES[0] for p in ps)
        charts = [{"title": "Orders by shipment status", "bars": [{"label": k, "value": v} for k, v in stages.items()]}]
        if u.role == "entrepreneur":
            items = s.query(Item).join(Business, Business.id == Item.business_id).filter(Business.owner_id == u.id)
            charts.append({"title": "Available stock", "bars": [{"label": f"{i.name} ({i.unit})", "value": i.on_hand - i.reserved} for i in items]})
        return charts
    return r
