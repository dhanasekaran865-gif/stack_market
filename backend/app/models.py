from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def ensure_utc(dt: Optional[datetime]) -> Optional[datetime]:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


class Admin(Base):
    __tablename__ = "admins"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    username: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    email: Mapped[Optional[str]] = mapped_column(String(255), unique=True, nullable=True)
    full_name: Mapped[str] = mapped_column(String(128), nullable=False, default="Super Admin")
    role: Mapped[str] = mapped_column(String(32), nullable=False, default="super_admin")
    assigned_group_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("groups.id", ondelete="SET NULL"), nullable=True
    )
    password_hash: Mapped[str] = mapped_column(Text, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)

    __table_args__ = (
        CheckConstraint("role IN ('super_admin', 'moderator')", name="ck_admin_role"),
    )


class EventSettings(Base):
    __tablename__ = "event_settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    event_name: Mapped[str] = mapped_column(String(128), nullable=False, default="STACK MARKET")
    tagline: Mapped[str] = mapped_column(
        String(255), nullable=False, default="Bid Smart. Build Better. Think Beyond."
    )
    starting_budget: Mapped[int] = mapped_column(Integer, nullable=False, default=500)
    min_bid_increment: Mapped[int] = mapped_column(Integer, nullable=False, default=10)
    auction_duration_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=60)
    extension_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=15)
    anti_snipe_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    anti_snipe_window_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=10)
    anti_snipe_extend_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=10)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)

    __table_args__ = (
        CheckConstraint("starting_budget >= 0", name="ck_settings_budget"),
        CheckConstraint("min_bid_increment >= 1", name="ck_settings_increment"),
        CheckConstraint("auction_duration_seconds >= 10", name="ck_settings_duration"),
    )


class Category(Base):
    __tablename__ = "categories"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    sequence_number: Mapped[int] = mapped_column(Integer, unique=True, nullable=False)
    base_price: Mapped[int] = mapped_column(Integer, nullable=False, default=30)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)

    products: Mapped[list["Product"]] = relationship(back_populates="category", cascade="all, delete-orphan")


class Group(Base):
    __tablename__ = "groups"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    group_code: Mapped[str] = mapped_column(String(16), unique=True, nullable=False)
    group_name: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="idle")
    current_category_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("categories.id", ondelete="SET NULL"), nullable=True
    )
    completed_categories_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)

    current_category: Mapped[Optional["Category"]] = relationship(foreign_keys=[current_category_id])
    teams: Mapped[list["Team"]] = relationship(back_populates="group")

    __table_args__ = (
        CheckConstraint(
            "status IN ('idle', 'live', 'paused', 'awaiting_allocation', 'completed')",
            name="ck_group_status",
        ),
    )


class Team(Base):
    __tablename__ = "teams"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    team_code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    team_name: Mapped[str] = mapped_column(String(128), nullable=False)
    group_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("groups.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    password_hash: Mapped[str] = mapped_column(Text, nullable=False)
    wallet_balance: Mapped[int] = mapped_column(Integer, nullable=False, default=500)
    starting_budget: Mapped[int] = mapped_column(Integer, nullable=False, default=500)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)

    group: Mapped["Group"] = relationship(back_populates="teams")
    purchases: Mapped[list["Purchase"]] = relationship(back_populates="team")

    __table_args__ = (
        CheckConstraint("wallet_balance >= 0", name="ck_team_wallet_nonneg"),
        CheckConstraint("starting_budget >= 0", name="ck_team_starting_nonneg"),
    )


class Product(Base):
    __tablename__ = "products"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    category_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("categories.id", ondelete="CASCADE"), nullable=False, index=True
    )
    product_name: Mapped[str] = mapped_column(String(128), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    base_price: Mapped[int] = mapped_column(Integer, nullable=False, default=30)
    available_slots: Mapped[int] = mapped_column(Integer, nullable=False, default=2)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)

    category: Mapped["Category"] = relationship(back_populates="products")

    __table_args__ = (
        UniqueConstraint("category_id", "product_name", name="uq_product_cat_name"),
        CheckConstraint("base_price >= 0", name="ck_product_base_price"),
        CheckConstraint("available_slots >= 1", name="ck_product_slots"),
    )


class Auction(Base):
    __tablename__ = "auctions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    group_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("groups.id", ondelete="CASCADE"), nullable=False
    )
    category_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("categories.id", ondelete="RESTRICT"), nullable=False
    )
    product_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("products.id", ondelete="RESTRICT"), nullable=False
    )
    slot_number: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="pending")
    base_price: Mapped[int] = mapped_column(Integer, nullable=False)
    min_increment: Mapped[int] = mapped_column(Integer, nullable=False, default=10)
    current_highest_bid: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    highest_bidder_team_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("teams.id", ondelete="SET NULL"), nullable=True
    )
    anti_snipe_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    anti_snipe_window_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=10)
    anti_snipe_extend_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=10)
    extension_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    ending_soon_notified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    remaining_seconds_on_pause: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    starts_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    ends_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    closed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)

    group: Mapped["Group"] = relationship()
    category: Mapped["Category"] = relationship()
    product: Mapped["Product"] = relationship()
    highest_bidder: Mapped[Optional["Team"]] = relationship(foreign_keys=[highest_bidder_team_id])

    __table_args__ = (
        UniqueConstraint("group_id", "product_id", "slot_number", name="uq_auction_group_prod_slot"),
        CheckConstraint(
            "status IN ('pending', 'live', 'paused', 'closed', 'cancelled')",
            name="ck_auction_status",
        ),
        Index("idx_auctions_group_status", "group_id", "status"),
        Index("idx_auctions_group_cat", "group_id", "category_id"),
    )


class Bid(Base):
    __tablename__ = "bids"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    auction_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("auctions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    team_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("teams.id", ondelete="CASCADE"), nullable=False, index=True
    )
    bid_amount: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="active_highest")
    idempotency_key: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)

    auction: Mapped["Auction"] = relationship()
    team: Mapped["Team"] = relationship()

    __table_args__ = (
        UniqueConstraint("auction_id", "team_id", "idempotency_key", name="uq_bid_auction_team_idemp"),
        CheckConstraint(
            "status IN ('active_highest', 'outbid', 'won', 'lost', 'cancelled')",
            name="ck_bid_status",
        ),
        CheckConstraint("bid_amount >= 0", name="ck_bid_amount"),
    )


class Purchase(Base):
    __tablename__ = "purchases"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    group_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("groups.id", ondelete="CASCADE"), nullable=False
    )
    team_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("teams.id", ondelete="CASCADE"), nullable=False, index=True
    )
    category_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("categories.id", ondelete="RESTRICT"), nullable=False
    )
    product_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("products.id", ondelete="RESTRICT"), nullable=False
    )
    auction_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("auctions.id", ondelete="SET NULL"), nullable=True
    )
    winning_amount: Mapped[int] = mapped_column(Integer, nullable=False)
    allocation_type: Mapped[str] = mapped_column(String(24), nullable=False, default="auction")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)

    team: Mapped["Team"] = relationship(back_populates="purchases")
    category: Mapped["Category"] = relationship()
    product: Mapped["Product"] = relationship()
    group: Mapped["Group"] = relationship()

    __table_args__ = (
        UniqueConstraint("team_id", "category_id", name="uq_purchase_team_category"),
        CheckConstraint(
            "allocation_type IN ('auction', 'admin_allocation', 'admin_override')",
            name="ck_purchase_allocation_type",
        ),
        Index("idx_purchases_group_cat", "group_id", "category_id"),
    )


class Transaction(Base):
    __tablename__ = "transactions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    team_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("teams.id", ondelete="CASCADE"), nullable=False, index=True
    )
    transaction_type: Mapped[str] = mapped_column(String(32), nullable=False)
    amount: Mapped[int] = mapped_column(Integer, nullable=False)
    balance_after: Mapped[int] = mapped_column(Integer, nullable=False)
    reference_id: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)

    team: Mapped["Team"] = relationship()

    __table_args__ = (
        CheckConstraint("balance_after >= 0", name="ck_tx_balance_nonneg"),
    )


class Notification(Base):
    __tablename__ = "notifications"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    team_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("teams.id", ondelete="CASCADE"), nullable=True, index=True
    )
    group_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("groups.id", ondelete="CASCADE"), nullable=True, index=True
    )
    category: Mapped[str] = mapped_column(String(48), nullable=False, default="info")
    title: Mapped[str] = mapped_column(String(128), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    severity: Mapped[str] = mapped_column(String(16), nullable=False, default="info")
    is_read: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    admin_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("admins.id", ondelete="SET NULL"), nullable=True
    )
    admin_username: Mapped[str] = mapped_column(String(64), nullable=False, default="system")
    action: Mapped[str] = mapped_column(String(96), nullable=False, index=True)
    target_type: Mapped[Optional[str]] = mapped_column(String(48), nullable=True)
    target_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    details: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, index=True)
