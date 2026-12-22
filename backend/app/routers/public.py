from __future__ import annotations

from typing import Any, Dict, List

from fastapi import APIRouter, Depends
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.auction_engine import get_event_settings, serialize_group_snapshot
from app.database import get_db
from app.models import Category, Group, Product, Purchase, Team, ensure_utc, utcnow

router = APIRouter(prefix="/api/public", tags=["public"])


@router.get("/catalog")
def public_catalog(db: Session = Depends(get_db)) -> Dict[str, Any]:
    """Sanitized public catalog for the landing page."""
    ev = get_event_settings(db)
    cats = db.query(Category).order_by(Category.sequence_number.asc()).all()
    categories_out = []
    for c in cats:
        prods = (
            db.query(Product)
            .filter(Product.category_id == c.id, Product.is_active.is_(True))
            .order_by(Product.id.asc())
            .all()
        )
        categories_out.append(
            {
                "id": c.id,
                "code": c.code,
                "name": c.name,
                "description": c.description,
                "sequence_number": c.sequence_number,
                "base_price": c.base_price,
                "products": [
                    {
                        "id": p.id,
                        "product_name": p.product_name,
                        "description": p.description,
                        "base_price": p.base_price,
                    }
                    for p in prods
                ],
            }
        )
    return {
        "event_name": ev.event_name,
        "tagline": ev.tagline,
        "starting_budget": ev.starting_budget,
        "min_bid_increment": ev.min_bid_increment,
        "auction_duration_seconds": ev.auction_duration_seconds,
        "categories": categories_out,
    }


@router.get("/display")
def public_display(db: Session = Depends(get_db)) -> Dict[str, Any]:
    """Sanitized live feed for large LED/projector public display. Never exposes credentials or sensitive data."""
    ev = get_event_settings(db)
    groups = db.query(Group).order_by(Group.group_code.asc()).all()
    total_teams = db.query(func.count(Team.id)).filter(Team.is_active.is_(True)).scalar() or 0
    total_purchases = db.query(func.count(Purchase.id)).scalar() or 0
    total_categories = db.query(func.count(Category.id)).scalar() or 8
    total_spent = db.query(func.coalesce(func.sum(Purchase.winning_amount), 0)).scalar() or 0

    group_cards = []
    for g in groups:
        snap = serialize_group_snapshot(db, g)
        # Strip individual wallet balances from public display
        group_cards.append(
            {
                "id": snap["id"],
                "group_code": snap["group_code"],
                "group_name": snap["group_name"],
                "status": snap["status"],
                "total_teams": snap["total_teams"],
                "completed_categories_count": snap["completed_categories_count"],
                "total_categories": snap["total_categories"],
                "current_category": snap["current_category"],
                "teams_yet_to_purchase": snap["teams_yet_to_purchase"],
                "total_spent": snap["total_spent"],
                "active_auction": (
                    {
                        "id": snap["active_auction"]["id"],
                        "product_name": snap["active_auction"]["product_name"],
                        "category_name": snap["active_auction"]["category_name"],
                        "category_code": snap["active_auction"]["category_code"],
                        "slot_number": snap["active_auction"]["slot_number"],
                        "total_slots": snap["active_auction"]["total_slots"],
                        "slots_remaining": snap["active_auction"]["slots_remaining"],
                        "status": snap["active_auction"]["status"],
                        "base_price": snap["active_auction"]["base_price"],
                        "current_highest_bid": snap["active_auction"]["current_highest_bid"],
                        "highest_bidder_team_name": snap["active_auction"]["highest_bidder_team_name"],
                        "extension_count": snap["active_auction"]["extension_count"],
                        "ends_at": snap["active_auction"]["ends_at"],
                        "seconds_remaining": snap["active_auction"]["seconds_remaining"],
                        "server_now": snap["active_auction"]["server_now"],
                    }
                    if snap["active_auction"]
                    else None
                ),
            }
        )

    recent_wins = (
        db.query(Purchase)
        .order_by(Purchase.created_at.desc(), Purchase.id.desc())
        .limit(12)
        .all()
    )
    winners_out: List[Dict[str, Any]] = [
        {
            "id": p.id,
            "group_code": p.group.group_code if p.group else "",
            "group_name": p.group.group_name if p.group else "",
            "team_name": p.team.team_name if p.team else "",
            "category_code": p.category.code if p.category else "",
            "category_name": p.category.name if p.category else "",
            "product_name": p.product.product_name if p.product else "",
            "winning_amount": p.winning_amount,
            "created_at": ensure_utc(p.created_at).isoformat() if p.created_at else None,
        }
        for p in recent_wins
    ]

    return {
        "event_name": ev.event_name,
        "tagline": ev.tagline,
        "server_now": utcnow().isoformat(),
        "stats": {
            "total_teams": total_teams,
            "total_groups": len(groups),
            "total_categories": total_categories,
            "total_purchases": total_purchases,
            "expected_purchases": total_teams * total_categories,
            "total_spent": int(total_spent),
        },
        "groups": group_cards,
        "recent_winners": winners_out,
    }
