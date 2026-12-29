import os, hmac, hashlib, time, secrets
from pathlib import Path
from dotenv import load_dotenv
load_dotenv(Path(__file__).resolve().parents[2] / ".env")
from contextlib import asynccontextmanager
from typing import Literal
from fastapi import FastAPI, HTTPException, Depends, Header
from pydantic import BaseModel, Field
from .db import *
from . import flow
from . import inventory
from . import procurement
from . import production
from . import ops
from . import market
from . import extras2
from .demo import seed_demo
from . import intelligence
from .engine import extract, match, quote
from .extra import Listing, Event, PriceSnapshot, router

SECRET = (os.getenv("SECRET_KEY") or secrets.token_hex(32)).encode()
@asynccontextmanager
async def life(_):
    seed()
    seed_demo()
    ops.seed_admin(hash_pw)
    with Session.begin() as s:
        if not s.query(Listing).first():
            for k, kind, item, price in (("fabric", "material", "Cotton fabric (metre)", 85), ("transport", "logistics", "Local delivery (trip)", 1500)):
                u = User(email=f"{k}@demo.in", name=f"Sample {k} partner", role="partner", password=hash_pw("demo1234")); s.add(u); s.flush()
                listing = Listing(owner_id=u.id, kind=kind, item=item, location="Madurai", price=price, quantity=400 if kind == "material" else 2)
                s.add(listing); s.flush()
        # Capture a baseline snapshot for listings that existed before price history was added.
        if not s.query(PriceSnapshot).first():
            for listing in s.query(Listing).all():
                s.add(PriceSnapshot(listing_id=listing.id, owner_id=listing.owner_id, kind=listing.kind,
                                    item=listing.item, location=listing.location, price=listing.price,
                                    quantity=listing.quantity))
    yield
app = FastAPI(title="SAJHA AI", lifespan=life)

def db():
    with Session() as s: yield s
def sign(v): return hmac.new(SECRET, v.encode(), hashlib.sha256).hexdigest()
def token(u):
    v = f"{u.id}.{int(time.time()) + 86400}"; return f"{v}.{sign(v)}"
def me(authorization: str = Header(""), s=Depends(db)):
    try:
        uid, exp, sig = authorization.removeprefix("Bearer ").split(".")
        assert hmac.compare_digest(sig, sign(f"{uid}.{exp}")) and int(exp) > time.time()
        user = s.get(User, int(uid))
    except Exception: raise HTTPException(401, "Please sign in")
    if s.get(ops.Suspension, user.id): raise HTTPException(403, "This account is suspended")
    return user
def only(u, role):
    if u.role != role: raise HTTPException(403, f"Only a {role} can do this")

class Login(BaseModel):
    email: str; password: str
class Register(Login):
    password: str = Field(min_length=8); name: str = Field(min_length=2)
    role: Literal["buyer", "entrepreneur", "partner"]
class Profile(BaseModel):
    name: str = Field(min_length=2); location: str; product: str = Field(default="cotton bag", min_length=2, max_length=60); daily_capacity: int = Field(ge=0)
    free_capacity: int = Field(ge=0); material_units: int = Field(ge=0)
    working_days: int = Field(ge=1, le=7); unit_cost: float = Field(gt=0); available: bool = True
class Need(BaseModel): text: str = Field(min_length=10, max_length=1000)
class Decision(BaseModel): status: Literal["Accepted", "Rejected", "Needs revision"]

def row(o): return {c.name: getattr(o, c.name) for c in o.__table__.columns if c.name != "password"}
def session_for(u): return {"token": token(u), "user": row(u)}

@app.post("/api/auth/register")
def register(b: Register, s=Depends(db)):
    if s.query(User).filter_by(email=b.email.lower()).first(): raise HTTPException(409, "Email already registered")
    u = User(email=b.email.lower(), name=b.name, role=b.role, password=hash_pw(b.password)); s.add(u); s.commit()
    return session_for(u)
@app.post("/api/auth/login")
def login(b: Login, s=Depends(db)):
    u = s.query(User).filter_by(email=b.email.lower()).first()
    if not u or not hmac.compare_digest(u.password, hash_pw(b.password, u.password.split("$")[0])):
        raise HTTPException(401, "Wrong email or password")
    return session_for(u)
@app.get("/api/profile")
def get_profile(u=Depends(me), s=Depends(db)):
    only(u, "entrepreneur"); b = s.query(Business).filter_by(owner_id=u.id).first(); return row(b) if b else None
@app.put("/api/profile")
def put_profile(p: Profile, u=Depends(me), s=Depends(db)):
    only(u, "entrepreneur"); b = s.query(Business).filter_by(owner_id=u.id).first() or Business(owner_id=u.id)
    for k, v in p.model_dump().items(): setattr(b, k, v)
    s.add(b); s.commit(); return row(b)
@app.get("/api/proposals/{pid}/history")
def history(pid: int, u=Depends(me), s=Depends(db)):
    proposal = s.get(Proposal, pid)
    if not proposal:
        raise HTTPException(404, "Proposal not found")
    requirement = s.get(Requirement, proposal.requirement_id)
    allowed = u.role == "buyer" and requirement.buyer_id == u.id
    if u.role == "entrepreneur":
        business = s.query(Business).filter_by(owner_id=u.id).first()
        allowed = bool(business and s.query(Participant).filter_by(proposal_id=pid, business_id=business.id).first())
    if u.role == "partner":
        allowed = any(s.get(Listing, a.listing_id).owner_id == u.id for a in s.query(flow.Ask).filter_by(proposal_id=pid) if s.get(Listing, a.listing_id))
    if not allowed:
        raise HTTPException(404, "Proposal not found")
    return [row(e) for e in s.query(Event).filter_by(proposal_id=pid).order_by(Event.id)]
app.include_router(router(me, db, only, row))
app.include_router(flow.router(me, db, only))
app.include_router(inventory.router(me, db, only))
app.include_router(procurement.router(me, db, only))
app.include_router(production.router(me, db, only))
app.include_router(ops.router(me, db, only))
app.include_router(market.router(me, db, only))
app.include_router(extras2.router(me, db, only))

class PasswordChange(BaseModel):
    current: str
    new: str = Field(min_length=8, max_length=100)

@app.post("/api/account/password")
def change_password(b: PasswordChange, u=Depends(me), s=Depends(db)):
    if not hmac.compare_digest(u.password, hash_pw(b.current, u.password.split("$")[0])):
        raise HTTPException(400, "Current password is wrong")
    u.password = hash_pw(b.new); s.commit()
    return {"ok": True}
app.include_router(intelligence.router(me, db, only))
