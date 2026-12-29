from datetime import datetime, timezone
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import ForeignKey
from .db import Base, M, col, User

now = lambda: datetime.now(timezone.utc)

class Listing(Base):
    __tablename__ = "listings"
    id: M[int] = col(primary_key=True)
    owner_id: M[int] = col(ForeignKey("users.id"), index=True)
    kind: M[str]; item: M[str]; location: M[str]; price: M[float]; quantity: M[int]
    updated: M[datetime] = col(default=now, onupdate=now)

class PriceSnapshot(Base):
    __tablename__ = "price_snapshots"
    id: M[int] = col(primary_key=True)
    listing_id: M[int] = col(ForeignKey("listings.id"), index=True)
    owner_id: M[int] = col(ForeignKey("users.id"), index=True)
    kind: M[str]; item: M[str]; location: M[str]; price: M[float]; quantity: M[int]
    recorded_at: M[datetime] = col(default=now, index=True)

class AccountProfile(Base):
    __tablename__ = "account_profiles"
    id: M[int] = col(primary_key=True)
    user_id: M[int] = col(ForeignKey("users.id"), unique=True, index=True)
    organisation: M[str] = col(default="")
    location: M[str] = col(default="")
    phone: M[str] = col(default="")
    category: M[str] = col(default="")
    description: M[str] = col(default="")

class Event(Base):
    __tablename__ = "proposal_events"
    id: M[int] = col(primary_key=True)
    proposal_id: M[int] = col(ForeignKey("proposals.id"), index=True)
    user_id: M[int] = col(ForeignKey("users.id"))
    status: M[str]
    at: M[datetime] = col(default=now)

class Item(BaseModel):
    kind: Literal["material", "logistics"]
    item: str = Field(min_length=2, max_length=100)
    location: str = Field(min_length=2, max_length=100)
    price: float = Field(gt=0)
    quantity: int = Field(ge=0)

class Costs(BaseModel):
    quantity: int = Field(gt=0)
    material: float = Field(ge=0)
    manufacturing: float = Field(ge=0)
    labour: float = Field(ge=0)
    packaging: float = Field(ge=0)
    transport: float = Field(ge=0)
    other: float = Field(ge=0)
    margin: float = Field(ge=0, le=500)

class AccountDetails(BaseModel):
    organisation: str = Field(default="", max_length=120)
    location: str = Field(default="", max_length=120)
    phone: str = Field(default="", max_length=30)
    category: str = Field(default="", max_length=80)
    description: str = Field(default="", max_length=500)


def price(c: Costs):
    parts = {k: round(getattr(c, k) * c.quantity, 2)
             for k in ("material", "manufacturing", "labour", "packaging")}
    parts.update(transport=round(c.transport, 2), other=round(c.other, 2))
    total = round(sum(parts.values()), 2)
    selling = round(total * (1 + c.margin / 100), 2)
    return {"breakdown": parts, "total_cost": total, "unit_cost": round(total / c.quantity, 2),
            "selling_price": selling, "unit_selling_price": round(selling / c.quantity, 2),
            "profit": round(selling - total, 2), "margin_percent": c.margin,
            "assumptions": "Calculated only from the values you entered. Taxes and unlisted costs are excluded."}


def router(me, db, only, row):
    r = APIRouter(prefix="/api")

    @r.get("/listings")
    def listings(q: str = "", location: str = "", kind: str = "", u=Depends(me), s=Depends(db)):
        found = s.query(Listing).filter(Listing.item.icontains(q), Listing.location.icontains(location))
        if kind in ("material", "logistics"):
            found = found.filter(Listing.kind == kind)
        return [{**row(x), "mine": x.owner_id == u.id, "partner_name": getattr(s.get(User, x.owner_id), "name", "Partner")}
                for x in found.order_by(Listing.kind, Listing.price)]

    @r.post("/listings")
    def add(i: Item, u=Depends(me), s=Depends(db)):
        only(u, "partner")
        x = Listing(owner_id=u.id, **i.model_dump()); s.add(x); s.flush()
        s.add(PriceSnapshot(listing_id=x.id, owner_id=u.id, kind=x.kind, item=x.item,
                            location=x.location, price=x.price, quantity=x.quantity))
        s.commit(); return row(x)

    @r.put("/listings/{lid}")
    def edit(lid: int, i: Item, u=Depends(me), s=Depends(db)):
        only(u, "partner"); x = s.get(Listing, lid)
        if not x or x.owner_id != u.id: raise HTTPException(404, "Listing not found")
        for k, v in i.model_dump().items(): setattr(x, k, v)
        s.flush()
        s.add(PriceSnapshot(listing_id=x.id, owner_id=u.id, kind=x.kind, item=x.item,
                            location=x.location, price=x.price, quantity=x.quantity))
        s.commit(); return row(x)

    @r.get("/account-profile")
    def get_account_profile(u=Depends(me), s=Depends(db)):
        p = s.query(AccountProfile).filter_by(user_id=u.id).first()
        return row(p) if p else {"organisation": "", "location": "", "phone": "", "category": "", "description": ""}

    @r.put("/account-profile")
    def put_account_profile(p: AccountDetails, u=Depends(me), s=Depends(db)):
        x = s.query(AccountProfile).filter_by(user_id=u.id).first() or AccountProfile(user_id=u.id)
        for k, v in p.model_dump().items(): setattr(x, k, v)
        s.add(x); s.commit(); return row(x)

    @r.post("/pricing")
    def pricing(c: Costs, u=Depends(me)):
        only(u, "entrepreneur"); return price(c)

    return r
