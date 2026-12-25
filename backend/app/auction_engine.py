from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

from fastapi import HTTPException, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models import (
    Admin,
    Auction,
    Bid,
    Category,
    EventSettings,
    Group,
    Notification,
    Product,
    Purchase,
    Team,
    Transaction,
    ensure_utc,
    utcnow,
)
from app.seed import write_audit_log
from app.ws_manager import ConnectionManager, ws_manager

logger = logging.getLogger("stack_market.engine")

# Per-group asyncio locks so concurrent bids/closes within a room are strictly serialized
_group_locks: Dict[str, asyncio.Lock] = {}


def get_group_lock(group_id: int, namespace: str = "prod") -> asyncio.Lock:
    key = f"{namespace}:{group_id}"
    lock = _group_locks.get(key)
    if lock is None:
        lock = asyncio.Lock()
        _group_locks[key] = lock
    return lock


def get_event_settings(db: Session) -> EventSettings:
    ev = db.query(EventSettings).filter(EventSettings.id == 1).first()
    if not ev:
        ev = EventSettings(id=1)
        db.add(ev)
        db.commit()
        db.refresh(ev)
    return ev


def product_slots_sold_in_group(db: Session, group_id: int, product_id: int) -> int:
    return (
        db.query(func.count(Purchase.id))
        .filter(Purchase.group_id == group_id, Purchase.product_id == product_id)
        .scalar()
        or 0
    )


def category_slots_summary(db: Session, group_id: int, category_id: int) -> Dict[str, int]:
    products = (
        db.query(Product)
        .filter(Product.category_id == category_id, Product.is_active.is_(True))
        .all()
    )
    total_slots = sum(p.available_slots for p in products)
    sold_slots = (
        db.query(func.count(Purchase.id))
        .filter(Purchase.group_id == group_id, Purchase.category_id == category_id)
        .scalar()
        or 0
    )
    total_teams = (
        db.query(func.count(Team.id))
        .filter(Team.group_id == group_id, Team.is_active.is_(True))
        .scalar()
        or 0
    )
    return {
        "total_slots": total_slots,
        "sold_slots": sold_slots,
        "remaining_slots": max(0, total_slots - sold_slots),
        "total_teams": total_teams,
        "teams_remaining": max(0, total_teams - sold_slots),
    }


def serialize_auction(db: Session, auction: Optional[Auction]) -> Optional[Dict[str, Any]]:
    if not auction:
        return None
    now = utcnow()
    ends_at = ensure_utc(auction.ends_at)
    starts_at = ensure_utc(auction.starts_at)

    if auction.status == "live" and ends_at:
        seconds_remaining = max(0.0, (ends_at - now).total_seconds())
    elif auction.status == "paused" and auction.remaining_seconds_on_pause is not None:
        seconds_remaining = max(0.0, auction.remaining_seconds_on_pause)
    else:
        seconds_remaining = 0.0

    sold_slots = product_slots_sold_in_group(db, auction.group_id, auction.product_id)
    total_slots = auction.product.available_slots if auction.product else 1
    slots_remaining = max(0, total_slots - sold_slots)

    min_next_bid = (
        auction.base_price
        if auction.current_highest_bid is None
        else auction.current_highest_bid + auction.min_increment
    )

    recent_bids = (
        db.query(Bid)
        .filter(Bid.auction_id == auction.id)
        .order_by(Bid.created_at.desc(), Bid.id.desc())
        .limit(12)
        .all()
    )

    return {
        "id": auction.id,
        "group_id": auction.group_id,
        "group_code": auction.group.group_code if auction.group else None,
        "group_name": auction.group.group_name if auction.group else None,
        "category_id": auction.category_id,
        "category_code": auction.category.code if auction.category else None,
        "category_name": auction.category.name if auction.category else None,
        "category_sequence": auction.category.sequence_number if auction.category else None,
        "product_id": auction.product_id,
        "product_name": auction.product.product_name if auction.product else None,
        "product_description": auction.product.description if auction.product else "",
        "slot_number": auction.slot_number,
        "total_slots": total_slots,
        "sold_slots": sold_slots,
        "slots_remaining": slots_remaining,
        "status": auction.status,
        "base_price": auction.base_price,
        "min_increment": auction.min_increment,
        "current_highest_bid": auction.current_highest_bid,
        "highest_bidder_team_id": auction.highest_bidder_team_id,
        "highest_bidder_team_code": auction.highest_bidder.team_code if auction.highest_bidder else None,
        "highest_bidder_team_name": auction.highest_bidder.team_name if auction.highest_bidder else None,
        "min_next_bid": min_next_bid,
        "anti_snipe_enabled": auction.anti_snipe_enabled,
        "anti_snipe_window_seconds": auction.anti_snipe_window_seconds,
        "anti_snipe_extend_seconds": auction.anti_snipe_extend_seconds,
        "extension_count": auction.extension_count,
        "starts_at": starts_at.isoformat() if starts_at else None,
        "ends_at": ends_at.isoformat() if ends_at else None,
        "closed_at": ensure_utc(auction.closed_at).isoformat() if auction.closed_at else None,
        "seconds_remaining": round(seconds_remaining, 2),
        "server_now": now.isoformat(),
        "recent_bids": [
            {
                "id": b.id,
                "team_id": b.team_id,
                "team_code": b.team.team_code if b.team else None,
                "team_name": b.team.team_name if b.team else None,
                "bid_amount": b.bid_amount,
                "status": b.status,
                "created_at": ensure_utc(b.created_at).isoformat() if b.created_at else None,
            }
            for b in recent_bids
        ],
    }


def get_active_auction_for_group(db: Session, group_id: int) -> Optional[Auction]:
    return (
        db.query(Auction)
        .filter(Auction.group_id == group_id, Auction.status.in_(["live", "paused"]))
        .order_by(Auction.id.desc())
        .first()
    )


def serialize_group_snapshot(
    db: Session,
    group: Group,
    connected_count: int = 0,
    include_wallets: bool = True,
) -> Dict[str, Any]:
    active_auction = get_active_auction_for_group(db, group.id)
    last_auction = (
        active_auction
        or db.query(Auction)
        .filter(Auction.group_id == group.id)
        .order_by(Auction.id.desc())
        .first()
    )

    cat_summary = (
        category_slots_summary(db, group.id, group.current_category_id)
        if group.current_category_id
        else {"total_slots": 0, "sold_slots": 0, "remaining_slots": 0, "total_teams": 0, "teams_remaining": 0}
    )

    total_categories = db.query(func.count(Category.id)).scalar() or 8
    total_spent = (
        db.query(func.coalesce(func.sum(Purchase.winning_amount), 0))
        .filter(Purchase.group_id == group.id)
        .scalar()
        or 0
    )

    products_in_cat = []
    if group.current_category_id:
        prods = (
            db.query(Product)
            .filter(Product.category_id == group.current_category_id, Product.is_active.is_(True))
            .order_by(Product.id.asc())
            .all()
        )
        for p in prods:
            sold = product_slots_sold_in_group(db, group.id, p.id)
            products_in_cat.append(
                {
                    "id": p.id,
                    "product_name": p.product_name,
                    "description": p.description,
                    "base_price": p.base_price,
                    "available_slots": p.available_slots,
                    "sold_slots": sold,
                    "remaining_slots": max(0, p.available_slots - sold),
                }
            )

    purchased_team_ids = set()
    if group.current_category_id:
        rows = (
            db.query(Purchase.team_id)
            .filter(Purchase.group_id == group.id, Purchase.category_id == group.current_category_id)
            .all()
        )
        purchased_team_ids = {r[0] for r in rows}

    unpurchased_teams = (
        db.query(Team)
        .filter(
            Team.group_id == group.id,
            Team.is_active.is_(True),
            ~Team.id.in_(purchased_team_ids) if purchased_team_ids else True,
        )
        .order_by(Team.team_code.asc())
        .all()
    )

    return {
        "id": group.id,
        "group_code": group.group_code,
        "group_name": group.group_name,
        "status": group.status,
        "connected_teams": connected_count,
        "total_teams": cat_summary["total_teams"],
        "completed_categories_count": group.completed_categories_count,
        "total_categories": total_categories,
        "current_category": (
            {
                "id": group.current_category.id,
                "code": group.current_category.code,
                "name": group.current_category.name,
                "sequence_number": group.current_category.sequence_number,
                "base_price": group.current_category.base_price,
                "description": group.current_category.description,
            }
            if group.current_category
            else None
        ),
        "category_slots": cat_summary,
        "teams_yet_to_purchase": len(unpurchased_teams),
        "unpurchased_teams": (
            [
                {
                    "id": t.id,
                    "team_code": t.team_code,
                    "team_name": t.team_name,
                    "wallet_balance": t.wallet_balance,
                }
                for t in unpurchased_teams
            ]
            if include_wallets
            else []
        ),
        "total_spent": total_spent,
        "active_auction": serialize_auction(db, active_auction),
        "last_auction": serialize_auction(db, last_auction),
        "category_products": products_in_cat,
        "started_at": ensure_utc(group.started_at).isoformat() if group.started_at else None,
        "completed_at": ensure_utc(group.completed_at).isoformat() if group.completed_at else None,
        "server_now": utcnow().isoformat(),
    }


def _create_notification(
    db: Session,
    title: str,
    message: str,
    category: str = "info",
    severity: str = "info",
    team_id: Optional[int] = None,
    group_id: Optional[int] = None,
) -> Notification:
    n = Notification(
        team_id=team_id,
        group_id=group_id,
        category=category,
        title=title,
        message=message,
        severity=severity,
    )
    db.add(n)
    db.flush()
    return n


def _serialize_notification(n: Notification) -> Dict[str, Any]:
    return {
        "id": n.id,
        "team_id": n.team_id,
        "group_id": n.group_id,
        "category": n.category,
        "title": n.title,
        "message": n.message,
        "severity": n.severity,
        "is_read": n.is_read,
        "created_at": ensure_utc(n.created_at).isoformat() if n.created_at else utcnow().isoformat(),
    }


def _is_postgres(db: Session) -> bool:
    return db.bind is not None and db.bind.dialect.name == "postgresql"


def _lock_row(query, db: Session):
    query = query.populate_existing()
    if _is_postgres(db):
        return query.with_for_update().first()
    return query.first()


async def start_product_auction(
    db: Session,
    admin: Optional[Admin],
    group_id: int,
    product_id: Optional[int] = None,
    duration_seconds: Optional[int] = None,
    min_increment: Optional[int] = None,
    manager: ConnectionManager = ws_manager,
    namespace: str = "prod",
) -> Dict[str, Any]:
    async with get_group_lock(group_id, namespace):
        group = _lock_row(db.query(Group).filter(Group.id == group_id), db)
        if not group:
            raise HTTPException(status_code=404, detail="Group not found.")
        if group.status == "completed":
            raise HTTPException(status_code=400, detail="This group has already completed all categories.")

        existing_active = get_active_auction_for_group(db, group_id)
        if existing_active:
            raise HTTPException(
                status_code=409,
                detail=f"An auction is already {existing_active.status} in {group.group_name} ({existing_active.product.product_name}). Close or finish it before starting another.",
            )

        if not group.current_category_id:
            first_cat = db.query(Category).order_by(Category.sequence_number.asc()).first()
            if not first_cat:
                raise HTTPException(status_code=400, detail="No categories configured.")
            group.current_category_id = first_cat.id
            db.flush()

        cat = db.query(Category).filter(Category.id == group.current_category_id).first()
        if not cat:
            raise HTTPException(status_code=400, detail="Current category not found.")

        summary = category_slots_summary(db, group.id, cat.id)
        if summary["total_teams"] == 0:
            raise HTTPException(status_code=400, detail=f"No active teams are assigned to {group.group_name}.")
        if summary["teams_remaining"] == 0:
            raise HTTPException(
                status_code=400,
                detail=f"All teams in {group.group_name} already purchased a product in {cat.name}. Advance to the next category.",
            )
        if summary["remaining_slots"] < summary["teams_remaining"]:
            raise HTTPException(
                status_code=400,
                detail=f"Insufficient inventory in {cat.name}: {summary['remaining_slots']} slots left for {summary['teams_remaining']} remaining teams.",
            )

        # Pick target product
        product: Optional[Product] = None
        if product_id is not None:
            product = (
                db.query(Product)
                .filter(Product.id == product_id, Product.category_id == cat.id, Product.is_active.is_(True))
                .first()
            )
            if not product:
                raise HTTPException(status_code=404, detail="Selected product is not active in the current category.")
            if product_slots_sold_in_group(db, group.id, product.id) >= product.available_slots:
                raise HTTPException(status_code=400, detail=f"No remaining slots for {product.product_name} in {group.group_name}.")
        else:
            candidates = (
                db.query(Product)
                .filter(Product.category_id == cat.id, Product.is_active.is_(True))
                .order_by(Product.id.asc())
                .all()
            )
            for p in candidates:
                if product_slots_sold_in_group(db, group.id, p.id) < p.available_slots:
                    product = p
                    break
            if not product:
                raise HTTPException(status_code=400, detail=f"No available product slots remain in {cat.name}.")

        settings = get_event_settings(db)
        dur = duration_seconds if duration_seconds is not None else settings.auction_duration_seconds
        inc = min_increment if min_increment is not None else settings.min_bid_increment

        max_slot = (
            db.query(func.coalesce(func.max(Auction.slot_number), 0))
            .filter(Auction.group_id == group.id, Auction.product_id == product.id)
            .scalar()
            or 0
        )
        next_slot = max_slot + 1
        now = utcnow()
        ends_at = now + timedelta(seconds=dur)

        auction = Auction(
            group_id=group.id,
            category_id=cat.id,
            product_id=product.id,
            slot_number=next_slot,
            status="live",
            base_price=product.base_price,
            min_increment=inc,
            anti_snipe_enabled=settings.anti_snipe_enabled,
            anti_snipe_window_seconds=settings.anti_snipe_window_seconds,
            anti_snipe_extend_seconds=settings.anti_snipe_extend_seconds,
            starts_at=now,
            ends_at=ends_at,
        )
        db.add(auction)

        if not group.started_at:
            group.started_at = now
        group.status = "live"

        notif = _create_notification(
            db,
            title="Auction Started",
            message=f"{product.product_name} (Slot {next_slot}) is LIVE in {group.group_name} — Base price {product.base_price} SC.",
            category="auction_started",
            severity="info",
            group_id=group.id,
        )
        write_audit_log(
            db,
            admin,
            action="AUCTION_STARTED",
            target_type="auction",
            target_id=str(group.id),
            details={
                "group": group.group_name,
                "category": cat.name,
                "product": product.product_name,
                "slot_number": next_slot,
                "duration_seconds": dur,
                "base_price": product.base_price,
                "min_increment": inc,
            },
        )
        db.commit()
        db.refresh(auction)

        serialized = serialize_auction(db, auction)
        await manager.broadcast_many(
            {f"group:{group.id}", "admin", "public"},
            "auction_started",
            serialized,
        )
        await manager.broadcast(f"group:{group.id}", "notification", _serialize_notification(notif))
        return serialized


async def place_bid(
    db: Session,
    team_id: int,
    auction_id: int,
    bid_amount: int,
    idempotency_key: Optional[str] = None,
    manager: ConnectionManager = ws_manager,
    namespace: str = "prod",
) -> Dict[str, Any]:
    # Pre-fetch auction group_id for lock selection
    pre = db.query(Auction.group_id).filter(Auction.id == auction_id).first()
    if not pre:
        raise HTTPException(status_code=404, detail="Auction not found.")
    group_id = pre[0]

    norm_idemp = idempotency_key.strip() or None if idempotency_key is not None else None
    insufficient_notif_payload = None
    bid_broadcast_payload = None
    outbid_notif_payload = None
    high_bid_notif_payload = None
    outbid_target_id: Optional[int] = None
    result_payload: Optional[Dict[str, Any]] = None

    async with get_group_lock(group_id, namespace):
        db.expire_all()
        # Always re-query inside lock
        auction = _lock_row(db.query(Auction).filter(Auction.id == auction_id), db)
        if not auction:
            raise HTTPException(status_code=404, detail="Auction not found.")
        team = _lock_row(db.query(Team).filter(Team.id == team_id), db)
        if not team or not team.is_active:
            raise HTTPException(status_code=403, detail="Team account is inactive or not found.")

        # Rule 1: Group isolation (check before idempotency lookup)
        if auction.group_id != team.group_id:
            raise HTTPException(
                status_code=403,
                detail="Access denied: You can only bid inside your assigned group.",
            )

        # Idempotency check scoped strictly to (auction_id, team_id, idempotency_key)
        if norm_idemp is not None:
            dup = (
                db.query(Bid)
                .filter(
                    Bid.auction_id == auction.id,
                    Bid.team_id == team.id,
                    Bid.idempotency_key == norm_idemp,
                )
                .first()
            )
            if dup:
                return {"bid_id": dup.id, "auction": serialize_auction(db, auction), "duplicate": True}

        # Rule 2: Auction must be live & not expired on server clock
        now = utcnow()
        ends_at = ensure_utc(auction.ends_at)
        if auction.status == "paused":
            raise HTTPException(status_code=409, detail="This auction is currently paused by the administrator.")
        if auction.status != "live":
            raise HTTPException(status_code=409, detail="This auction is not currently accepting bids.")
        if ends_at and now >= ends_at:
            raise HTTPException(status_code=409, detail="Bidding time has expired for this product.")

        # Rule 3: Sequential category check
        group = db.query(Group).filter(Group.id == auction.group_id).first()
        if not group or group.current_category_id != auction.category_id:
            raise HTTPException(status_code=409, detail="This category is not currently open in your group.")

        # Rule 4: Product availability check
        sold_slots = product_slots_sold_in_group(db, auction.group_id, auction.product_id)
        if sold_slots >= auction.product.available_slots:
            raise HTTPException(status_code=409, detail="All winning slots for this product have already been claimed.")

        # Rule 5: A team cannot win multiple products in the same category
        already_bought = (
            db.query(Purchase)
            .filter(Purchase.team_id == team.id, Purchase.category_id == auction.category_id)
            .first()
        )
        if already_bought:
            raise HTTPException(
                status_code=409,
                detail=f"You already acquired {already_bought.product.product_name} in this category (limit: 1 per category).",
            )

        # Rule 6: Cannot bid on another product while holding active highest bid in same category
        other_leading = (
            db.query(Auction)
            .filter(
                Auction.group_id == auction.group_id,
                Auction.category_id == auction.category_id,
                Auction.status.in_(["live", "paused"]),
                Auction.highest_bidder_team_id == team.id,
                Auction.product_id != auction.product_id,
            )
            .first()
        )
        if other_leading:
            raise HTTPException(
                status_code=409,
                detail=f"You currently hold the highest bid on {other_leading.product.product_name}. Wait until you are outbid or it closes.",
            )

        # Prevent self-outbidding
        if auction.highest_bidder_team_id == team.id:
            raise HTTPException(
                status_code=409,
                detail="You already hold the highest bid on this product.",
            )

        # Rule 7: Minimum bid & increment check
        min_required = (
            auction.base_price
            if auction.current_highest_bid is None
            else auction.current_highest_bid + auction.min_increment
        )
        if bid_amount < min_required:
            raise HTTPException(
                status_code=400,
                detail=f"Minimum valid bid is {min_required} SC (increment: +{auction.min_increment} SC).",
            )

        # Rule 8: Wallet balance check
        if bid_amount > team.wallet_balance:
            notif = _create_notification(
                db,
                title="Insufficient Balance",
                message=f"Bid of {bid_amount} SC exceeds your available balance of {team.wallet_balance} SC.",
                category="insufficient_balance",
                severity="error",
                team_id=team.id,
                group_id=team.group_id,
            )
            db.commit()
            insufficient_notif_payload = _serialize_notification(notif)
        else:
            # Mark previous highest bidder outbid
            previous_bidder_id = auction.highest_bidder_team_id
            if previous_bidder_id is not None:
                db.query(Bid).filter(
                    Bid.auction_id == auction.id,
                    Bid.status == "active_highest",
                ).update({"status": "outbid"}, synchronize_session=False)

            # Record new bid
            new_bid = Bid(
                auction_id=auction.id,
                team_id=team.id,
                bid_amount=bid_amount,
                status="active_highest",
                idempotency_key=norm_idemp,
                created_at=now,
            )
            db.add(new_bid)

            auction.current_highest_bid = bid_amount
            auction.highest_bidder_team_id = team.id

            # Anti-sniping rule
            anti_snipe_triggered = False
            if auction.anti_snipe_enabled and ends_at:
                remaining = (ends_at - now).total_seconds()
                if 0 < remaining <= auction.anti_snipe_window_seconds:
                    auction.ends_at = ends_at + timedelta(seconds=auction.anti_snipe_extend_seconds)
                    auction.extension_count += 1
                    auction.ending_soon_notified = False
                    anti_snipe_triggered = True

            outbid_notif = None
            if previous_bidder_id is not None and previous_bidder_id != team.id:
                outbid_target_id = previous_bidder_id
                outbid_notif = _create_notification(
                    db,
                    title="You Were Outbid!",
                    message=f"{team.team_name} placed {bid_amount} SC on {auction.product.product_name}. You can bid again!",
                    category="outbid",
                    severity="warning",
                    team_id=previous_bidder_id,
                    group_id=auction.group_id,
                )

            high_bid_notif = _create_notification(
                db,
                title="New Highest Bid",
                message=(
                    f"{team.team_name} bid {bid_amount} SC on {auction.product.product_name}"
                    + (f" (+{auction.anti_snipe_extend_seconds}s anti-snipe extension)" if anti_snipe_triggered else ".")
                ),
                category="new_highest_bid",
                severity="info",
                group_id=auction.group_id,
            )

            db.commit()
            db.refresh(auction)
            db.refresh(new_bid)

            serialized = serialize_auction(db, auction)
            bid_broadcast_payload = {
                "auction": serialized,
                "bid": {
                    "id": new_bid.id,
                    "team_id": team.id,
                    "team_code": team.team_code,
                    "team_name": team.team_name,
                    "bid_amount": bid_amount,
                    "created_at": now.isoformat(),
                },
                "anti_snipe_triggered": anti_snipe_triggered,
            }
            if outbid_notif:
                outbid_notif_payload = _serialize_notification(outbid_notif)
            high_bid_notif_payload = _serialize_notification(high_bid_notif)
            result_payload = {"bid_id": new_bid.id, "auction": serialized, "anti_snipe_triggered": anti_snipe_triggered}

    # Broadcast outside per-group lock so slow WS clients never stall bidding
    if insufficient_notif_payload is not None:
        await manager.send_to_team(team_id, "notification", insufficient_notif_payload)
        raise HTTPException(
            status_code=400,
            detail=f"Insufficient Stack Coins. Required: {bid_amount} SC.",
        )

    if bid_broadcast_payload is not None:
        await manager.broadcast_many(
            {f"group:{group_id}", "admin", f"admin:group:{group_id}", "public"},
            "bid_placed",
            bid_broadcast_payload,
        )
    if outbid_notif_payload is not None and outbid_target_id is not None:
        await manager.send_to_team(outbid_target_id, "notification", outbid_notif_payload)
    if high_bid_notif_payload is not None:
        await manager.broadcast(f"group:{group_id}", "notification", high_bid_notif_payload)

    return result_payload  # type: ignore[return-value]


async def pause_group_auction(
    db: Session,
    admin: Optional[Admin],
    group_id: int,
    manager: ConnectionManager = ws_manager,
    namespace: str = "prod",
) -> Dict[str, Any]:
    async with get_group_lock(group_id, namespace):
        auction = _lock_row(
            db.query(Auction).filter(Auction.group_id == group_id, Auction.status == "live"),
            db,
        )
        if not auction:
            raise HTTPException(status_code=404, detail="No live auction to pause in this group.")
        now = utcnow()
        ends_at = ensure_utc(auction.ends_at)
        remaining = max(0.0, (ends_at - now).total_seconds()) if ends_at else 0.0
        auction.remaining_seconds_on_pause = remaining
        auction.status = "paused"

        group = db.query(Group).filter(Group.id == group_id).first()
        if group:
            group.status = "paused"

        notif = _create_notification(
            db,
            title="Auction Paused",
            message=f"{auction.product.product_name} auction in {group.group_name if group else ''} has been paused ({int(remaining)}s left).",
            category="auction_paused",
            severity="warning",
            group_id=group_id,
        )
        write_audit_log(
            db,
            admin,
            action="AUCTION_PAUSED",
            target_type="auction",
            target_id=str(auction.id),
            details={"group_id": group_id, "product": auction.product.product_name, "remaining_seconds": round(remaining, 2)},
        )
        db.commit()
        db.refresh(auction)
        serialized = serialize_auction(db, auction)
        await manager.broadcast_many({f"group:{group_id}", "admin", "public"}, "auction_paused", serialized)
        await manager.broadcast(f"group:{group_id}", "notification", _serialize_notification(notif))
        return serialized


async def resume_group_auction(
    db: Session,
    admin: Optional[Admin],
    group_id: int,
    manager: ConnectionManager = ws_manager,
    namespace: str = "prod",
) -> Dict[str, Any]:
    async with get_group_lock(group_id, namespace):
        auction = _lock_row(
            db.query(Auction).filter(Auction.group_id == group_id, Auction.status == "paused"),
            db,
        )
        if not auction:
            raise HTTPException(status_code=404, detail="No paused auction to resume in this group.")
        now = utcnow()
        rem = auction.remaining_seconds_on_pause if auction.remaining_seconds_on_pause is not None else 15.0
        rem = max(5.0, rem)  # Ensure fair brief window upon resume
        auction.ends_at = now + timedelta(seconds=rem)
        auction.remaining_seconds_on_pause = None
        auction.status = "live"

        group = db.query(Group).filter(Group.id == group_id).first()
        if group:
            group.status = "live"

        notif = _create_notification(
            db,
            title="Auction Resumed",
            message=f"{auction.product.product_name} auction resumed with {int(rem)}s remaining.",
            category="auction_resumed",
            severity="info",
            group_id=group_id,
        )
        write_audit_log(
            db,
            admin,
            action="AUCTION_RESUMED",
            target_type="auction",
            target_id=str(auction.id),
            details={"group_id": group_id, "product": auction.product.product_name, "resumed_seconds": round(rem, 2)},
        )
        db.commit()
        db.refresh(auction)
        serialized = serialize_auction(db, auction)
        await manager.broadcast_many({f"group:{group_id}", "admin", "public"}, "auction_resumed", serialized)
        await manager.broadcast(f"group:{group_id}", "notification", _serialize_notification(notif))
        return serialized


async def extend_group_auction(
    db: Session,
    admin: Optional[Admin],
    group_id: int,
    seconds: Optional[int] = None,
    manager: ConnectionManager = ws_manager,
    namespace: str = "prod",
) -> Dict[str, Any]:
    async with get_group_lock(group_id, namespace):
        auction = _lock_row(
            db.query(Auction).filter(Auction.group_id == group_id, Auction.status.in_(["live", "paused"])),
            db,
        )
        if not auction:
            raise HTTPException(status_code=404, detail="No active auction to extend in this group.")
        settings = get_event_settings(db)
        add_sec = seconds if seconds is not None else settings.extension_seconds
        now = utcnow()
        if auction.status == "paused":
            auction.remaining_seconds_on_pause = (auction.remaining_seconds_on_pause or 0.0) + add_sec
        else:
            base_end = max(ensure_utc(auction.ends_at) or now, now)
            auction.ends_at = base_end + timedelta(seconds=add_sec)
        auction.extension_count += 1
        auction.ending_soon_notified = False

        notif = _create_notification(
            db,
            title="Timer Extended",
            message=f"Administrator extended {auction.product.product_name} by +{add_sec}s.",
            category="timer_extended",
            severity="info",
            group_id=group_id,
        )
        write_audit_log(
            db,
            admin,
            action="AUCTION_EXTENDED",
            target_type="auction",
            target_id=str(auction.id),
            details={"group_id": group_id, "seconds_added": add_sec},
        )
        db.commit()
        db.refresh(auction)
        serialized = serialize_auction(db, auction)
        await manager.broadcast_many({f"group:{group_id}", "admin", "public"}, "auction_extended", serialized)
        await manager.broadcast(f"group:{group_id}", "notification", _serialize_notification(notif))
        return serialized


async def close_auction_internal(
    db: Session,
    auction_id: int,
    admin: Optional[Admin] = None,
    manager: ConnectionManager = ws_manager,
    namespace: str = "prod",
    reason: str = "timer_expired",
) -> Optional[Dict[str, Any]]:
    pre = db.query(Auction.group_id).filter(Auction.id == auction_id).first()
    if not pre:
        return None
    group_id = pre[0]

    serialized = None
    winner_payload = None
    notif_payloads: List[Tuple[Optional[int], int, Dict[str, Any]]] = []

    async with get_group_lock(group_id, namespace):
        db.expire_all()
        auction = _lock_row(db.query(Auction).filter(Auction.id == auction_id), db)
        if not auction or auction.status in ("closed", "cancelled"):
            return serialize_auction(db, auction) if auction else None

        now = utcnow()
        if reason == "timer_expired":
            ends_at = ensure_utc(auction.ends_at)
            if auction.status != "live" or not ends_at or ends_at > now:
                return None

        auction.status = "closed"
        auction.closed_at = now
        auction.remaining_seconds_on_pause = None

        notifications_to_push: List[Tuple[Optional[int], int, Notification]] = []

        if auction.highest_bidder_team_id is not None and auction.current_highest_bid is not None:
            winner = _lock_row(db.query(Team).filter(Team.id == auction.highest_bidder_team_id), db)
            winning_price = auction.current_highest_bid

            # Final safety checks before atomic deduction
            already = (
                db.query(Purchase)
                .filter(Purchase.team_id == winner.id, Purchase.category_id == auction.category_id)
                .first()
                if winner
                else None
            )
            if winner and not already and winner.wallet_balance >= winning_price:
                winner.wallet_balance -= winning_price
                purchase = Purchase(
                    group_id=auction.group_id,
                    team_id=winner.id,
                    category_id=auction.category_id,
                    product_id=auction.product_id,
                    auction_id=auction.id,
                    winning_amount=winning_price,
                    allocation_type="auction",
                    created_at=now,
                )
                db.add(purchase)
                db.flush()

                tx = Transaction(
                    team_id=winner.id,
                    transaction_type="purchase",
                    amount=-winning_price,
                    balance_after=winner.wallet_balance,
                    reference_id=f"AUCTION-{auction.id}",
                    description=f"Won {auction.product.product_name} ({auction.category.name}) for {winning_price} SC",
                    created_at=now,
                )
                db.add(tx)

                # Update bid statuses
                db.query(Bid).filter(
                    Bid.auction_id == auction.id,
                    Bid.team_id == winner.id,
                    Bid.bid_amount == winning_price,
                    Bid.status == "active_highest",
                ).update({"status": "won"}, synchronize_session=False)
                db.query(Bid).filter(
                    Bid.auction_id == auction.id,
                    Bid.status.in_(["active_highest", "outbid"]),
                ).update({"status": "lost"}, synchronize_session=False)

                win_notif = _create_notification(
                    db,
                    title="Product Won!",
                    message=f"Congratulations! You won {auction.product.product_name} for {winning_price} SC. Remaining balance: {winner.wallet_balance} SC.",
                    category="product_won",
                    severity="success",
                    team_id=winner.id,
                    group_id=auction.group_id,
                )
                notifications_to_push.append((winner.id, auction.group_id, win_notif))

                # Notify losing bidders
                loser_ids = [
                    r[0]
                    for r in db.query(Bid.team_id)
                    .filter(Bid.auction_id == auction.id, Bid.team_id != winner.id)
                    .distinct()
                    .all()
                ]
                for lid in loser_ids:
                    ln = _create_notification(
                        db,
                        title="Auction Closed",
                        message=f"{winner.team_name} won {auction.product.product_name} for {winning_price} SC. No coins were deducted from your wallet.",
                        category="product_lost",
                        severity="info",
                        team_id=lid,
                        group_id=auction.group_id,
                    )
                    notifications_to_push.append((lid, auction.group_id, ln))

                winner_payload = {
                    "team_id": winner.id,
                    "team_code": winner.team_code,
                    "team_name": winner.team_name,
                    "product_id": auction.product_id,
                    "product_name": auction.product.product_name,
                    "category_name": auction.category.name,
                    "group_name": auction.group.group_name,
                    "winning_amount": winning_price,
                    "balance_after": winner.wallet_balance,
                }
            else:
                # Unexpected edge case — mark bids cancelled and log
                db.query(Bid).filter(Bid.auction_id == auction.id).update({"status": "cancelled"}, synchronize_session=False)
                write_audit_log(
                    db,
                    admin,
                    action="AUCTION_CLOSE_SKIPPED_AWARD",
                    target_type="auction",
                    target_id=str(auction.id),
                    details={"reason": "Winner ineligible or insufficient balance", "team_id": auction.highest_bidder_team_id},
                )
        else:
            # No bids received
            db.query(Bid).filter(Bid.auction_id == auction.id).update({"status": "cancelled"}, synchronize_session=False)
            grp_notif = _create_notification(
                db,
                title="Auction Ended (No Bids)",
                message=f"No bids were placed for {auction.product.product_name}. Slot remains available.",
                category="auction_closed",
                severity="info",
                group_id=auction.group_id,
            )
            notifications_to_push.append((None, auction.group_id, grp_notif))

        # Update group status
        group = db.query(Group).filter(Group.id == auction.group_id).first()
        category_complete_notif = None
        if group:
            summary = category_slots_summary(db, group.id, auction.category_id)
            if summary["teams_remaining"] == 0 and summary["total_teams"] > 0:
                group.status = "awaiting_allocation"
                category_complete_notif = _create_notification(
                    db,
                    title="Category Completed!",
                    message=f"All teams in {group.group_name} have secured a product in {auction.category.name}. Ready for next category.",
                    category="category_completed",
                    severity="success",
                    group_id=group.id,
                )
                notifications_to_push.append((None, group.id, category_complete_notif))
            else:
                group.status = "idle"

        write_audit_log(
            db,
            admin,
            action="AUCTION_CLOSED" if admin else "AUCTION_AUTO_CLOSED",
            target_type="auction",
            target_id=str(auction.id),
            details={"reason": reason, "winner": winner_payload},
        )
        db.commit()
        db.refresh(auction)

        serialized = serialize_auction(db, auction)
        notif_payloads = [(tid, gid, _serialize_notification(n)) for tid, gid, n in notifications_to_push]

    # Broadcast outside per-group lock
    await manager.broadcast_many(
        {f"group:{group_id}", "admin", f"admin:group:{group_id}", "public"},
        "auction_closed",
        {"auction": serialized, "winner": winner_payload, "reason": reason},
    )
    for tid, gid, n_payload in notif_payloads:
        if tid is not None:
            await manager.send_to_team(tid, "notification", n_payload)
        else:
            await manager.broadcast(f"group:{gid}", "notification", n_payload)

    return {"auction": serialized, "winner": winner_payload}


async def advance_group_category(
    db: Session,
    admin: Optional[Admin],
    group_id: int,
    manager: ConnectionManager = ws_manager,
    namespace: str = "prod",
) -> Dict[str, Any]:
    async with get_group_lock(group_id, namespace):
        group = _lock_row(db.query(Group).filter(Group.id == group_id), db)
        if not group:
            raise HTTPException(status_code=404, detail="Group not found.")
        if group.status == "completed":
            raise HTTPException(status_code=400, detail="This group has already completed all categories.")

        active = get_active_auction_for_group(db, group_id)
        if active:
            raise HTTPException(
                status_code=409,
                detail=f"Cannot advance category while {active.product.product_name} auction is {active.status}. Close it first.",
            )

        current_cat = db.query(Category).filter(Category.id == group.current_category_id).first()
        if not current_cat:
            raise HTTPException(status_code=400, detail="Group has no active category.")

        summary = category_slots_summary(db, group.id, current_cat.id)
        if summary["total_teams"] == 0:
            raise HTTPException(status_code=400, detail="No teams assigned to this group.")
        if summary["teams_remaining"] > 0:
            raise HTTPException(
                status_code=409,
                detail=f"Cannot open next category yet: {summary['teams_remaining']} team(s) in {group.group_name} have not purchased a product in {current_cat.name}. Complete bidding or run controlled allocation first.",
            )

        next_cat = (
            db.query(Category)
            .filter(Category.sequence_number > current_cat.sequence_number)
            .order_by(Category.sequence_number.asc())
            .first()
        )
        group.completed_categories_count += 1

        if next_cat:
            group.current_category_id = next_cat.id
            group.status = "idle"
            notif = _create_notification(
                db,
                title="Next Category Unlocked!",
                message=f"{group.group_name} advanced to {next_cat.code}: {next_cat.name} (Base: {next_cat.base_price} SC).",
                category="next_category",
                severity="success",
                group_id=group.id,
            )
            action_name = "CATEGORY_ADVANCED"
        else:
            group.status = "completed"
            group.completed_at = utcnow()
            notif = _create_notification(
                db,
                title="All Auctions Complete!",
                message=f"{group.group_name} has completed all {group.completed_categories_count} technology categories.",
                category="group_completed",
                severity="success",
                group_id=group.id,
            )
            action_name = "GROUP_AUCTIONS_COMPLETED"

        write_audit_log(
            db,
            admin,
            action=action_name,
            target_type="group",
            target_id=str(group.id),
            details={
                "group": group.group_name,
                "completed_category": current_cat.name,
                "next_category": next_cat.name if next_cat else None,
            },
        )
        db.commit()
        db.refresh(group)

        snap = serialize_group_snapshot(db, group, include_wallets=True)
        public_snap = serialize_group_snapshot(db, group, include_wallets=False)
        notif_payload = _serialize_notification(notif)

    await manager.broadcast_many(
        {f"group:{group_id}", "admin", f"admin:group:{group_id}"},
        "category_advanced",
        snap,
    )
    await manager.broadcast("public", "category_advanced", public_snap)
    await manager.broadcast(f"group:{group_id}", "notification", notif_payload)
    return snap


async def manual_allocate_product(
    db: Session,
    admin: Admin,
    group_id: int,
    team_id: int,
    product_id: int,
    price: int,
    reason: str,
    allow_override: bool = False,
    manager: ConnectionManager = ws_manager,
    namespace: str = "prod",
) -> Dict[str, Any]:
    async with get_group_lock(group_id, namespace):
        group = db.query(Group).filter(Group.id == group_id).first()
        if not group:
            raise HTTPException(status_code=404, detail="Group not found.")
        team = _lock_row(db.query(Team).filter(Team.id == team_id, Team.group_id == group_id), db)
        if not team:
            raise HTTPException(status_code=404, detail="Team not found in this group.")
        product = db.query(Product).filter(Product.id == product_id).first()
        if not product:
            raise HTTPException(status_code=404, detail="Product not found.")
        if product.category_id != group.current_category_id:
            raise HTTPException(status_code=400, detail="Product must belong to the group's current category.")

        existing_purchase = (
            db.query(Purchase)
            .filter(Purchase.team_id == team.id, Purchase.category_id == product.category_id)
            .first()
        )
        if existing_purchase:
            raise HTTPException(status_code=409, detail=f"{team.team_name} already owns {existing_purchase.product.product_name} in this category.")

        sold = product_slots_sold_in_group(db, group_id, product_id)
        if sold >= product.available_slots and not allow_override:
            raise HTTPException(status_code=409, detail=f"No slots left for {product.product_name} in {group.group_name}.")

        if price > team.wallet_balance:
            raise HTTPException(
                status_code=400,
                detail=f"Insufficient balance for allocation. Price: {price} SC, Team balance: {team.wallet_balance} SC.",
            )

        now = utcnow()
        team.wallet_balance -= price
        purchase = Purchase(
            group_id=group_id,
            team_id=team.id,
            category_id=product.category_id,
            product_id=product.id,
            auction_id=None,
            winning_amount=price,
            allocation_type="admin_override" if allow_override else "admin_allocation",
            created_at=now,
        )
        db.add(purchase)
        db.flush()

        tx = Transaction(
            team_id=team.id,
            transaction_type="override" if allow_override else "allocation",
            amount=-price,
            balance_after=team.wallet_balance,
            reference_id=f"ALLOC-{purchase.id}",
            description=f"Controlled allocation: {product.product_name} ({price} SC) — {reason}",
            created_at=now,
        )
        db.add(tx)

        notif = _create_notification(
            db,
            title="Product Allocated",
            message=f"Admin allocated {product.product_name} to your team for {price} SC ({reason}).",
            category="product_won",
            severity="success",
            team_id=team.id,
            group_id=group_id,
        )
        write_audit_log(
            db,
            admin,
            action="CONTROLLED_ALLOCATION" if not allow_override else "AUDITED_OVERRIDE_ALLOCATION",
            target_type="purchase",
            target_id=str(purchase.id),
            details={
                "group": group.group_name,
                "team": f"{team.team_code} ({team.team_name})",
                "product": product.product_name,
                "price": price,
                "balance_after": team.wallet_balance,
                "reason": reason,
            },
        )
        db.commit()

        notif_payload = _serialize_notification(notif)
        snap = serialize_group_snapshot(db, group, include_wallets=True)
        public_snap = serialize_group_snapshot(db, group, include_wallets=False)
        alloc_result = {"purchase_id": purchase.id, "team_id": team.id, "product": product.product_name, "price": price, "balance_after": team.wallet_balance}

    await manager.send_to_team(team_id, "notification", notif_payload)
    await manager.broadcast_many({f"group:{group_id}", "admin", f"admin:group:{group_id}"}, "group_updated", snap)
    await manager.broadcast("public", "group_updated", public_snap)
    return alloc_result


async def override_closed_auction(
    db: Session,
    admin: Admin,
    auction_id: int,
    winner_team_id: Optional[int],
    winning_amount: Optional[int],
    reason: str,
    manager: ConnectionManager = ws_manager,
    namespace: str = "prod",
) -> Dict[str, Any]:
    """Audited administrative override to reassign or void a closed auction purchase."""
    auction = db.query(Auction).filter(Auction.id == auction_id).first()
    if not auction:
        raise HTTPException(status_code=404, detail="Auction not found.")
    if auction.status != "closed":
        raise HTTPException(status_code=400, detail="Only closed auctions can be overridden. Close the auction first.")

    async with get_group_lock(auction.group_id, namespace):
        now = utcnow()
        old_purchase = db.query(Purchase).filter(Purchase.auction_id == auction.id).first()
        old_details = None
        if old_purchase:
            old_team = _lock_row(db.query(Team).filter(Team.id == old_purchase.team_id), db)
            old_details = {"team_id": old_purchase.team_id, "amount": old_purchase.winning_amount}
            if old_team:
                old_team.wallet_balance += old_purchase.winning_amount
                db.add(
                    Transaction(
                        team_id=old_team.id,
                        transaction_type="refund",
                        amount=old_purchase.winning_amount,
                        balance_after=old_team.wallet_balance,
                        reference_id=f"OVERRIDE-REFUND-{auction.id}",
                        description=f"Refund due to admin override on {auction.product.product_name}: {reason}",
                        created_at=now,
                    )
                )
            db.delete(old_purchase)
            db.flush()

        new_details = None
        if winner_team_id is not None:
            price = winning_amount if winning_amount is not None else (auction.current_highest_bid or auction.base_price)
            new_team = _lock_row(db.query(Team).filter(Team.id == winner_team_id, Team.group_id == auction.group_id), db)
            if not new_team:
                raise HTTPException(status_code=404, detail="Target team not found in this auction's group.")
            conflict = (
                db.query(Purchase)
                .filter(Purchase.team_id == new_team.id, Purchase.category_id == auction.category_id)
                .first()
            )
            if conflict:
                raise HTTPException(status_code=409, detail="Target team already owns a product in this category.")
            if price > new_team.wallet_balance:
                raise HTTPException(status_code=400, detail="Target team has insufficient wallet balance for override price.")
            new_team.wallet_balance -= price
            new_purchase = Purchase(
                group_id=auction.group_id,
                team_id=new_team.id,
                category_id=auction.category_id,
                product_id=auction.product_id,
                auction_id=auction.id,
                winning_amount=price,
                allocation_type="admin_override",
                created_at=now,
            )
            db.add(new_purchase)
            db.flush()
            db.add(
                Transaction(
                    team_id=new_team.id,
                    transaction_type="override",
                    amount=-price,
                    balance_after=new_team.wallet_balance,
                    reference_id=f"OVERRIDE-{auction.id}",
                    description=f"Admin override awarded {auction.product.product_name} ({price} SC): {reason}",
                    created_at=now,
                )
            )
            new_details = {"team_id": new_team.id, "team_name": new_team.team_name, "amount": price}

        write_audit_log(
            db,
            admin,
            action="AUCTION_OVERRIDE",
            target_type="auction",
            target_id=str(auction.id),
            details={"reason": reason, "previous": old_details, "new": new_details},
        )
        db.commit()

        snap = None
        public_snap = None
        group = db.query(Group).filter(Group.id == auction.group_id).first()
        if group:
            snap = serialize_group_snapshot(db, group, include_wallets=True)
            public_snap = serialize_group_snapshot(db, group, include_wallets=False)
        override_result = {"auction_id": auction.id, "previous": old_details, "new": new_details, "reason": reason}

    if snap is not None and public_snap is not None:
        await manager.broadcast_many({f"group:{auction.group_id}", "admin", f"admin:group:{auction.group_id}"}, "group_updated", snap)
        await manager.broadcast("public", "group_updated", public_snap)
    return override_result


async def process_expired_auctions(
    session_factory,
    manager: ConnectionManager = ws_manager,
    namespace: str = "prod",
) -> None:
    """Called periodically by FastAPI background task to enforce authoritative server-side timers."""
    expired_ids: List[int] = []
    ending_soon_events: List[Tuple[int, Dict[str, Any]]] = []

    db = session_factory()
    try:
        now = utcnow()
        live_auctions = db.query(Auction).filter(Auction.status == "live").all()
        for a in live_auctions:
            ends_at = ensure_utc(a.ends_at)
            if not ends_at:
                continue
            remaining = (ends_at - now).total_seconds()
            if remaining <= 0:
                expired_ids.append(a.id)
            elif remaining <= 15 and not a.ending_soon_notified:
                a.ending_soon_notified = True
                notif = _create_notification(
                    db,
                    title="Ending Soon!",
                    message=f"{a.product.product_name} closes in {max(1, int(remaining))} seconds!",
                    category="ending_soon",
                    severity="warning",
                    group_id=a.group_id,
                )
                ending_soon_events.append((a.group_id, _serialize_notification(notif)))

        if ending_soon_events:
            db.commit()
    finally:
        db.close()

    for gid, n_payload in ending_soon_events:
        await manager.broadcast(f"group:{gid}", "notification", n_payload)

    for aid in expired_ids:
        # Use a dedicated fresh session per settlement so identity maps never serve stale data
        close_db = session_factory()
        try:
            await close_auction_internal(
                close_db,
                aid,
                admin=None,
                manager=manager,
                namespace=namespace,
                reason="timer_expired",
            )
        except Exception as exc:
            logger.exception("Error auto-closing auction %s: %s", aid, exc)
            close_db.rollback()
        finally:
            close_db.close()
