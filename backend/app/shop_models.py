"""Business tenancy, scoped inspection consent and credit history."""
from datetime import datetime
from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, Integer, String, UniqueConstraint, event
from sqlalchemy.orm import Mapped, mapped_column
from .db import Base, utcnow
from .models import uid, immutable


class Shop(Base):
    __tablename__ = 'shops'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    owner_id: Mapped[str] = mapped_column(ForeignKey('users.id'), unique=True)
    name: Mapped[str] = mapped_column(String(100))
    city: Mapped[str] = mapped_column(String(80))
    status: Mapped[str] = mapped_column(String(16), default='PENDING', index=True)
    reason: Mapped[str] = mapped_column(String(300), default='')
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    __table_args__ = (CheckConstraint("status IN ('PENDING','APPROVED','REJECTED','SUSPENDED')"),)


class ShopSession(Base):
    __tablename__ = 'shop_sessions'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    shop_id: Mapped[str] = mapped_column(ForeignKey('shops.id'), index=True)
    inspection_id: Mapped[str | None] = mapped_column(ForeignKey('inspections.id'), unique=True)
    token_hash: Mapped[str | None] = mapped_column(String(64), unique=True)
    state: Mapped[str] = mapped_column(String(16), default='INVITED')
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    consented_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class GuestHold(Base):
    __tablename__ = "guest_holds"
    session_id: Mapped[str] = mapped_column(ForeignKey("shop_sessions.id"), primary_key=True)
    sponsor_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    term_id: Mapped[str] = mapped_column(ForeignKey("subscriptions.id"), index=True)
    inspection_key: Mapped[str] = mapped_column(String(36), default=uid, unique=True)
    binding: Mapped[str | None] = mapped_column(String(64), unique=True)
    consent_version: Mapped[str | None] = mapped_column(String(20))
    until: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    model: Mapped[str] = mapped_column(String(100), default="")
    progress: Mapped[int] = mapped_column(Integer, default=0)
    total: Mapped[int] = mapped_column(Integer, default=0)
    remaining: Mapped[int | None] = mapped_column(Integer)


class CreditOffer(Base):
    __tablename__ = 'credit_offers'
    plan_id: Mapped[str] = mapped_column(ForeignKey('plans.id'), primary_key=True)
    audience: Mapped[str] = mapped_column(String(12))
    __table_args__ = (CheckConstraint("audience IN ('SHOP','PERSONAL')"),)


class CreditEntry(Base):
    __tablename__ = 'credit_ledger'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    wallet: Mapped[str] = mapped_column(String(48), index=True)
    kind: Mapped[str] = mapped_column(String(12))
    quantity: Mapped[int] = mapped_column(Integer)
    transaction_id: Mapped[str | None] = mapped_column(ForeignKey('transactions.id'))
    inspection_id: Mapped[str | None] = mapped_column(ForeignKey('inspections.id'), unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    __table_args__ = (UniqueConstraint('kind','transaction_id'), CheckConstraint(
        "(kind='PURCHASE' AND quantity>0 AND transaction_id IS NOT NULL AND inspection_id IS NULL) OR "
        "(kind='REFUND' AND quantity<0 AND transaction_id IS NOT NULL AND inspection_id IS NULL) OR "
        "(kind='CONSUME' AND quantity=-1 AND inspection_id IS NOT NULL AND transaction_id IS NULL)"),)


event.listen(CreditEntry,'before_update',immutable)
event.listen(CreditEntry,'before_delete',immutable)


class Notice(Base):
    __tablename__ = 'account_notices'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    user_id: Mapped[str] = mapped_column(ForeignKey('users.id'), index=True)
    message: Mapped[str] = mapped_column(String(300))
    seen: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Ticket(Base):
    __tablename__ = 'support_tickets'
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    user_id: Mapped[str] = mapped_column(ForeignKey('users.id'), index=True)
    kind: Mapped[str] = mapped_column(String(24))
    message: Mapped[str] = mapped_column(String(500))
    resolution: Mapped[str | None] = mapped_column(String(500))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
