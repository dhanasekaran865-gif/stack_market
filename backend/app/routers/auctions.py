from __future__ import annotations

from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.auction_engine import (
    advance_group_category,
    close_auction_internal,
    extend_group_auction,
    get_active_auction_for_group,
    manual_allocate_product,
    override_closed_auction,
    pause_group_auction,
    place_bid,
    resume_group_auction,
    serialize_auction,
    start_product_auction,
)
from app.auth import require_admin, require_admin_for_group, require_super_admin, require_team
from app.database import get_db
from app.models import Admin, Auction, Team
from app.rate_limit import rate_limiter
from app.schemas import (
    AuctionOverrideRequest,
    ExtendAuctionRequest,
    ManualAllocationRequest,
    PlaceBidRequest,
    StartAuctionRequest,
)

router = APIRouter(prefix="/api/auctions", tags=["auctions"])


@router.post("/control/start")
async def control_start(
    body: StartAuctionRequest,
    admin: Admin = Depends(require_admin),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    require_admin_for_group(admin, body.group_id)
    return await start_product_auction(
        db,
        admin=admin,
        group_id=body.group_id,
        product_id=body.product_id,
        duration_seconds=body.duration_seconds,
        min_increment=body.min_increment,
    )


@router.post("/control/{group_id}/pause")
async def control_pause(
    group_id: int,
    admin: Admin = Depends(require_admin),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    require_admin_for_group(admin, group_id)
    return await pause_group_auction(db, admin=admin, group_id=group_id)


@router.post("/control/{group_id}/resume")
async def control_resume(
    group_id: int,
    admin: Admin = Depends(require_admin),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    require_admin_for_group(admin, group_id)
    return await resume_group_auction(db, admin=admin, group_id=group_id)


@router.post("/control/{group_id}/extend")
async def control_extend(
    group_id: int,
    body: ExtendAuctionRequest,
    admin: Admin = Depends(require_admin),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    require_admin_for_group(admin, group_id)
    return await extend_group_auction(db, admin=admin, group_id=group_id, seconds=body.seconds)


@router.post("/control/{group_id}/close")
async def control_close(
    group_id: int,
    admin: Admin = Depends(require_admin),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    require_admin_for_group(admin, group_id)
    active = get_active_auction_for_group(db, group_id)
    if not active:
        raise HTTPException(status_code=404, detail="No active auction to close in this group.")
    res = await close_auction_internal(db, active.id, admin=admin, reason="admin_closed")
    return res or {}


@router.post("/control/{group_id}/next-category")
async def control_next_category(
    group_id: int,
    admin: Admin = Depends(require_admin),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    require_admin_for_group(admin, group_id)
    return await advance_group_category(db, admin=admin, group_id=group_id)


@router.post("/control/allocate")
async def control_allocate(
    body: ManualAllocationRequest,
    admin: Admin = Depends(require_super_admin),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    return await manual_allocate_product(
        db,
        admin=admin,
        group_id=body.group_id,
        team_id=body.team_id,
        product_id=body.product_id,
        price=body.price,
        reason=body.reason,
        allow_override=body.allow_override,
    )


@router.post("/{auction_id}/override")
async def control_override(
    auction_id: int,
    body: AuctionOverrideRequest,
    admin: Admin = Depends(require_super_admin),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    return await override_closed_auction(
        db,
        admin=admin,
        auction_id=auction_id,
        winner_team_id=body.winner_team_id,
        winning_amount=body.winning_amount,
        reason=body.reason,
    )


@router.get("/{auction_id}")
def get_auction_detail(
    auction_id: int,
    team: Team = Depends(require_team),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    auction = db.query(Auction).filter(Auction.id == auction_id).first()
    if not auction:
        raise HTTPException(status_code=404, detail="Auction not found.")
    if auction.group_id != team.group_id:
        raise HTTPException(status_code=403, detail="Access denied: auction belongs to another group.")
    return serialize_auction(db, auction) or {}


@router.post("/{auction_id}/bid")
async def submit_bid(
    auction_id: int,
    body: PlaceBidRequest,
    request: Request,
    team: Team = Depends(require_team),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    # Per-team rate limiting (anti-spam) while allowing rapid real bidding
    rate_limiter.check(f"bid:team:{team.id}", max_requests=15, window_seconds=5)
    return await place_bid(
        db,
        team_id=team.id,
        auction_id=auction_id,
        bid_amount=body.amount,
        idempotency_key=body.idempotency_key,
    )
