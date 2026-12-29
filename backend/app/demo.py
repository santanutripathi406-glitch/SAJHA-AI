"""Synthetic demonstration stock and purchase request. Safe to run repeatedly."""
from .db import Session, User, Business
from .inventory import Item, Movement
from .procurement import Rfq

def seed_demo():
    with Session.begin() as s:
        u = s.query(User).filter_by(email="a@demo.in").first()
        b = u and s.query(Business).filter_by(owner_id=u.id).first()
        if not b or s.query(Item).filter_by(business_id=b.id).first(): return
        items = [Item(business_id=b.id, name=n, unit=unit, on_hand=q, low_at=low) for n, unit, q, low in
                 (("Cotton fabric (demo)", "m", 420, 100), ("Handle tape (demo)", "m", 80, 150), ("Thread (demo)", "spools", 36, 10))]
        s.add_all(items); s.flush()
        s.add_all([Movement(item_id=i.id, kind="receive", quantity=i.on_hand, note="Demo opening stock") for i in items])
        s.add(Rfq(business_id=b.id, item_id=items[1].id, quantity=300))
