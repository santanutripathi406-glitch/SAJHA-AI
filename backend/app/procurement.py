"""RFQ -> supplier quotes -> purchase order -> dispatch -> receipt into inventory."""
from decimal import Decimal
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import ForeignKey, UniqueConstraint, update
from sqlalchemy.exc import IntegrityError
from .db import Base, Business, M, col
from .inventory import Item, Movement

class Rfq(Base):
    __tablename__ = "rfqs"
    id: M[int] = col(primary_key=True); business_id: M[int] = col(ForeignKey("businesses.id"), index=True)
    item_id: M[int] = col(ForeignKey("inventory_items.id")); quantity: M[int]
    status: M[str] = col(default="Open"); quote_id: M[int | None] = col(default=None)
class Quote(Base):
    __tablename__ = "rfq_quotes"
    __table_args__ = (UniqueConstraint("rfq_id", "partner_id"),)
    id: M[int] = col(primary_key=True); rfq_id: M[int] = col(ForeignKey("rfqs.id"), index=True)
    partner_id: M[int] = col(ForeignKey("users.id")); price_paise: M[int]; lead_days: M[int]

class NewRfq(BaseModel): item_id: int; quantity: int = Field(gt=0, le=10**7)
class NewQuote(BaseModel):
    unit_price: Decimal = Field(gt=0, le=10**7, decimal_places=2); lead_days: int = Field(ge=0, le=365)

def router(me, db, only):
    r = APIRouter(prefix="/api/rfqs")
    def mine(u, s):
        b = s.query(Business).filter_by(owner_id=u.id).first()
        if not b: raise HTTPException(409, "Complete your business profile first")
        return b
    def step(s, rid, old, new, **extra):  # atomic state change, so it can happen only once
        if s.execute(update(Rfq).where(Rfq.id == rid, Rfq.status == old).values(status=new, **extra)).rowcount != 1:
            raise HTTPException(409, f"Request is not {old.lower()}")
    def owned(rid, u, s):
        only(u, "entrepreneur"); x = s.get(Rfq, rid)
        if not x or x.business_id != mine(u, s).id: raise HTTPException(404, "Request not found")
        return x
    @r.get("")
    def listing(u=Depends(me), s=Depends(db)):
        if u.role not in ("entrepreneur", "partner"): raise HTTPException(403, "Not available for this role")
        buyer = u.role == "entrepreneur"
        q = s.query(Rfq)
        if buyer: q = q.filter_by(business_id=mine(u, s).id)
        out = []
        for x in q.order_by(Rfq.id.desc()):
            quotes = s.query(Quote).filter_by(rfq_id=x.id).order_by(Quote.price_paise).all()
            if not buyer:
                quotes = [a for a in quotes if a.partner_id == u.id]
                if x.status != "Open" and not any(a.id == x.quote_id for a in quotes): continue
            i = s.get(Item, x.item_id)
            out.append({"id": x.id, "item": i.name, "unit": i.unit, "quantity": x.quantity, "status": x.status,
                "quotes": [{"id": a.id, "unit_price": a.price_paise / 100, "total": a.price_paise * x.quantity / 100,
                            "lead_days": a.lead_days, "chosen": a.id == x.quote_id} for a in quotes]})
        return out
    @r.post("", status_code=201)
    def create(n: NewRfq, u=Depends(me), s=Depends(db)):
        only(u, "entrepreneur"); b = mine(u, s); i = s.get(Item, n.item_id)
        if not i or i.business_id != b.id: raise HTTPException(404, "Item not found")
        x = Rfq(business_id=b.id, item_id=i.id, quantity=n.quantity); s.add(x); s.commit()
        return {"id": x.id}
    @r.post("/{rid}/quotes", status_code=201)
    def quote(rid: int, n: NewQuote, u=Depends(me), s=Depends(db)):
        only(u, "partner"); step(s, rid, "Open", "Open")
        s.add(Quote(rfq_id=rid, partner_id=u.id, price_paise=int(n.unit_price * 100), lead_days=n.lead_days))
        try: s.commit()
        except IntegrityError: raise HTTPException(409, "You already quoted this request")
        return {"ok": True}
    @r.post("/{rid}/accept/{qid}")
    def accept(rid: int, qid: int, u=Depends(me), s=Depends(db)):
        owned(rid, u, s); a = s.get(Quote, qid)
        if not a or a.rfq_id != rid: raise HTTPException(404, "Quote not found")
        step(s, rid, "Open", "Ordered", quote_id=qid); s.commit(); return {"ok": True}
    @r.post("/{rid}/dispatch")
    def dispatch(rid: int, u=Depends(me), s=Depends(db)):
        only(u, "partner"); x = s.get(Rfq, rid); a = s.get(Quote, x.quote_id) if x and x.quote_id else None
        if not a or a.partner_id != u.id: raise HTTPException(404, "Order not found")
        step(s, rid, "Ordered", "Dispatched"); s.commit(); return {"ok": True}
    @r.post("/{rid}/receive")
    def receive(rid: int, u=Depends(me), s=Depends(db)):
        x = owned(rid, u, s); item, qty = x.item_id, x.quantity
        step(s, rid, "Dispatched", "Received")
        s.execute(update(Item).where(Item.id == item).values(on_hand=Item.on_hand + qty))
        s.add(Movement(item_id=item, kind="receive", quantity=qty, note=f"Purchase order #{rid}")); s.commit()
        return {"ok": True}
    return r
