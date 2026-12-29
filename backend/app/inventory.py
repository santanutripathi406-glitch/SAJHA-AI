"""Inventory: additive tables, ledger-backed, stock can never go negative."""
from datetime import datetime, timezone
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import ForeignKey, UniqueConstraint, update
from sqlalchemy.exc import IntegrityError
from .db import Base, Business, M, col

class Item(Base):
    __tablename__ = "inventory_items"
    __table_args__ = (UniqueConstraint("business_id", "name"),)
    id: M[int] = col(primary_key=True); business_id: M[int] = col(ForeignKey("businesses.id"), index=True)
    name: M[str]; unit: M[str]; on_hand: M[int] = col(default=0); reserved: M[int] = col(default=0); low_at: M[int] = col(default=0)
class Movement(Base):
    __tablename__ = "stock_movements"
    id: M[int] = col(primary_key=True); item_id: M[int] = col(ForeignKey("inventory_items.id"), index=True)
    kind: M[str]; quantity: M[int]; note: M[str] = col(default="")
    created: M[datetime] = col(default=lambda: datetime.now(timezone.utc))

class NewItem(BaseModel):
    name: str = Field(min_length=2, max_length=80); unit: str = Field(min_length=1, max_length=20)
    low_at: int = Field(default=0, ge=0, le=10**9)
class Move(BaseModel):
    kind: Literal["receive", "consume", "reserve", "release"]
    quantity: int = Field(gt=0, le=10**9); note: str = Field(default="", max_length=200)

def view(i):
    free = i.on_hand - i.reserved
    return {"id": i.id, "name": i.name, "unit": i.unit, "on_hand": i.on_hand, "reserved": i.reserved,
            "available": free, "low_at": i.low_at, "low": free <= i.low_at}

def router(me, db, only):
    r = APIRouter(prefix="/api/inventory")
    def business(u, s):
        only(u, "entrepreneur")
        b = s.query(Business).filter_by(owner_id=u.id).first()
        if not b: raise HTTPException(409, "Complete your business profile first")
        return b
    def owned(iid, u, s):
        i = s.get(Item, iid)
        if not i or i.business_id != business(u, s).id: raise HTTPException(404, "Item not found")
        return i
    @r.get("")
    def items(u=Depends(me), s=Depends(db)):
        return [view(i) for i in s.query(Item).filter_by(business_id=business(u, s).id).order_by(Item.name)]
    @r.post("", status_code=201)
    def add(n: NewItem, u=Depends(me), s=Depends(db)):
        i = Item(business_id=business(u, s).id, name=n.name.strip(), unit=n.unit.strip(), low_at=n.low_at); s.add(i)
        try: s.commit()
        except IntegrityError: raise HTTPException(409, "That item already exists")
        return view(i)
    @r.post("/{iid}/movements")
    def move(iid: int, m: Move, u=Depends(me), s=Depends(db)):
        owned(iid, u, s)
        q, free = m.quantity, Item.on_hand - Item.reserved
        change, guard = {
            "receive": ({"on_hand": Item.on_hand + q}, True),
            "consume": ({"on_hand": Item.on_hand - q}, free >= q),
            "reserve": ({"reserved": Item.reserved + q}, free >= q),
            "release": ({"reserved": Item.reserved - q}, Item.reserved >= q)}[m.kind]
        # one conditional UPDATE, so concurrent requests cannot oversell
        done = s.execute(update(Item).where(Item.id == iid, *([] if guard is True else [guard])).values(**change))
        if done.rowcount != 1: raise HTTPException(409, "Not enough stock for this movement")
        s.add(Movement(item_id=iid, kind=m.kind, quantity=q, note=m.note)); s.commit()
        return view(s.get(Item, iid, populate_existing=True))
    @r.get("/{iid}/movements")
    def ledger(iid: int, u=Depends(me), s=Depends(db)):
        owned(iid, u, s)
        return [{"kind": x.kind, "quantity": x.quantity, "note": x.note, "created": x.created}
                for x in s.query(Movement).filter_by(item_id=iid).order_by(Movement.id.desc()).limit(50)]
    return r
