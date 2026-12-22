from __future__ import annotations

from typing import Any, Dict, List

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.auction_engine import serialize_group_snapshot
from app.auth import require_team
from app.database import get_db
from app.models import (
    Auction,
    Bid,
    Category,
    Group,
    Notification,
    Purchase,
    Team,
    Transaction,
    ensure_utc,
)
from app.reports import export_team_stack_pdf

router = APIRouter(prefix="/api/team", tags=["team"])


@router.get("/dashboard")
def team_dashboard(
    team: Team = Depends(require_team),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    group = db.query(Group).filter(Group.id == team.group_id).first()
    if not group:
        raise HTTPException(status_code=404, detail="Assigned group not found.")

    group_snap = serialize_group_snapshot(db, group)
    categories = db.query(Category).order_by(Category.sequence_number.asc()).all()
    purchases = (
        db.query(Purchase)
        .filter(Purchase.team_id == team.id)
        .order_by(Purchase.category_id.asc())
        .all()
    )
    purchase_map = {p.category_id: p for p in purchases}
    total_spent = sum(p.winning_amount for p in purchases)

    stack_slots = []
    for c in categories:
        p = purchase_map.get(c.id)
        stack_slots.append(
            {
                "category_id": c.id,
                "code": c.code,
                "name": c.name,
                "sequence_number": c.sequence_number,
                "base_price": c.base_price,
                "status": "purchased" if p else ("current" if group.current_category_id == c.id else "upcoming"),
                "purchase": (
                    {
                        "id": p.id,
                        "product_id": p.product_id,
                        "product_name": p.product.product_name if p.product else "",
                        "product_description": p.product.description if p.product else "",
                        "winning_amount": p.winning_amount,
                        "allocation_type": p.allocation_type,
                        "created_at": ensure_utc(p.created_at).isoformat() if p.created_at else None,
                    }
                    if p
                    else None
                ),
            }
        )

    my_active_bids = (
        db.query(Bid)
        .join(Auction, Bid.auction_id == Auction.id)
        .filter(Bid.team_id == team.id, Auction.status.in_(["live", "paused"]))
        .order_by(Bid.created_at.desc())
        .limit(10)
        .all()
    )

    notifications = (
        db.query(Notification)
        .filter(
            (Notification.team_id == team.id)
            | ((Notification.group_id == team.group_id) & (Notification.team_id.is_(None)))
        )
        .order_by(Notification.created_at.desc(), Notification.id.desc())
        .limit(25)
        .all()
    )

    has_purchased_current_category = (
        group.current_category_id in purchase_map if group.current_category_id else False
    )

    return {
        "team": {
            "id": team.id,
            "team_code": team.team_code,
            "team_name": team.team_name,
            "group_id": team.group_id,
            "group_code": group.group_code,
            "group_name": group.group_name,
            "wallet_balance": team.wallet_balance,
            "starting_budget": team.starting_budget,
            "total_spent": total_spent,
            "purchased_count": len(purchases),
            "total_categories": len(categories),
            "has_purchased_current_category": has_purchased_current_category,
        },
        "group": group_snap,
        "stack_slots": stack_slots,
        "current_bids": [
            {
                "id": b.id,
                "auction_id": b.auction_id,
                "product_name": b.auction.product.product_name if b.auction and b.auction.product else "",
                "bid_amount": b.bid_amount,
                "status": b.status,
                "created_at": ensure_utc(b.created_at).isoformat() if b.created_at else None,
            }
            for b in my_active_bids
        ],
        "notifications": [
            {
                "id": n.id,
                "category": n.category,
                "title": n.title,
                "message": n.message,
                "severity": n.severity,
                "is_read": n.is_read,
                "created_at": ensure_utc(n.created_at).isoformat() if n.created_at else None,
            }
            for n in notifications
        ],
    }


@router.get("/history")
def team_history(
    team: Team = Depends(require_team),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    bids = (
        db.query(Bid)
        .filter(Bid.team_id == team.id)
        .order_by(Bid.created_at.desc(), Bid.id.desc())
        .limit(100)
        .all()
    )
    txs = (
        db.query(Transaction)
        .filter(Transaction.team_id == team.id)
        .order_by(Transaction.created_at.desc(), Transaction.id.desc())
        .limit(100)
        .all()
    )
    return {
        "bids": [
            {
                "id": b.id,
                "auction_id": b.auction_id,
                "category_name": b.auction.category.name if b.auction and b.auction.category else "",
                "product_name": b.auction.product.product_name if b.auction and b.auction.product else "",
                "bid_amount": b.bid_amount,
                "status": b.status,
                "created_at": ensure_utc(b.created_at).isoformat() if b.created_at else None,
            }
            for b in bids
        ],
        "transactions": [
            {
                "id": tx.id,
                "transaction_type": tx.transaction_type,
                "amount": tx.amount,
                "balance_after": tx.balance_after,
                "reference_id": tx.reference_id,
                "description": tx.description,
                "created_at": ensure_utc(tx.created_at).isoformat() if tx.created_at else None,
            }
            for tx in txs
        ],
    }


@router.post("/notifications/read-all")
def mark_notifications_read(
    team: Team = Depends(require_team),
    db: Session = Depends(get_db),
) -> Dict[str, str]:
    db.query(Notification).filter(Notification.team_id == team.id, Notification.is_read.is_(False)).update(
        {"is_read": True}, synchronize_session=False
    )
    db.commit()
    return {"status": "ok"}


@router.get("/stack-report/pdf")
def download_my_stack_pdf(
    team: Team = Depends(require_team),
    db: Session = Depends(get_db),
):
    pdf_bytes = export_team_stack_pdf(db, team)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f"attachment; filename={team.team_code}_stack_certificate.pdf"},
    )
