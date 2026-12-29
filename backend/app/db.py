import os, hashlib, secrets
from datetime import datetime, timezone
from sqlalchemy import create_engine, ForeignKey, JSON
from sqlalchemy.orm import DeclarativeBase, Mapped as M, mapped_column as col, sessionmaker

url = os.getenv("DATABASE_URL", "sqlite:///./sajha.db")
engine = create_engine(url, connect_args={"check_same_thread": False} if url.startswith("sqlite") else {})
Session = sessionmaker(engine)
class Base(DeclarativeBase): pass
class User(Base):
    __tablename__ = "users"
    id: M[int] = col(primary_key=True); email: M[str] = col(unique=True); name: M[str]; role: M[str]; password: M[str]
class Business(Base):
    __tablename__ = "businesses"
    id: M[int] = col(primary_key=True); owner_id: M[int] = col(ForeignKey("users.id"), unique=True)
    name: M[str]; location: M[str]; product: M[str] = col(default="cotton bag")
    daily_capacity: M[int]; free_capacity: M[int]; material_units: M[int]
    working_days: M[int] = col(default=6); unit_cost: M[float]; available: M[bool] = col(default=True)
class Requirement(Base):
    __tablename__ = "requirements"
    id: M[int] = col(primary_key=True); buyer_id: M[int] = col(ForeignKey("users.id")); text: M[str]
    data: M[dict] = col(JSON); created: M[datetime] = col(default=lambda: datetime.now(timezone.utc))
class Proposal(Base):
    __tablename__ = "proposals"
    id: M[int] = col(primary_key=True); requirement_id: M[int] = col(ForeignKey("requirements.id"), unique=True)
    status: M[str] = col(default="Pending approval"); data: M[dict] = col(JSON)
class Participant(Base):
    __tablename__ = "participants"
    id: M[int] = col(primary_key=True); proposal_id: M[int] = col(ForeignKey("proposals.id"))
    business_id: M[int] = col(ForeignKey("businesses.id")); quantity: M[int]; status: M[str] = col(default="Pending")

def hash_pw(pw, salt=None):
    salt = salt or secrets.token_hex(16)
    return salt + "$" + hashlib.pbkdf2_hmac("sha256", pw.encode(), salt.encode(), 200_000).hex()

def seed():
    Base.metadata.create_all(engine)
    with Session.begin() as s:
        if s.query(User).first(): return
        def user(email, name, role):
            u = User(email=email, name=name, role=role, password=hash_pw("demo1234")); s.add(u); s.flush(); return u
        user("buyer@demo.in", "Sample Institution", "buyer")
        for k, cap, cost in (("a", 150, 35), ("b", 200, 32), ("c", 180, 34)):
            u = user(f"{k}@demo.in", f"Owner {k.upper()}", "entrepreneur")
            s.add(Business(owner_id=u.id, name=f"Sample Business {k.upper()}", location="Madurai",
                  daily_capacity=20, free_capacity=cap, material_units=cap, unit_cost=cost))
