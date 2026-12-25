from __future__ import annotations

import csv
import io
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.auction_engine import (
    category_slots_summary,
    get_event_settings,
    product_slots_sold_in_group,
    serialize_auction,
    serialize_group_snapshot,
)
from app.auth import (
    hash_password,
    require_admin,
    require_admin_for_group,
    require_moderator_group_id,
    require_super_admin,
)
from app.database import get_db
from app.models import (
    Admin,
    Auction,
    AuditLog,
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
)
from app.reports import (
    build_event_summary,
    build_group_reports,
    build_team_reports,
    export_event_pdf,
    export_teams_csv,
    export_teams_excel,
)
from app.schemas import (
    BulkGenerateTeamsRequest,
    CategoryCreate,
    CategoryUpdate,
    EventSettingsUpdate,
    GroupCreate,
    GroupUpdate,
    ProductCreate,
    ProductUpdate,
    ResetEventRequest,
    TeamCreate,
    TeamUpdate,
)
from app.seed import generate_bulk_teams, seed_core_data, write_audit_log
from app.ws_manager import ws_manager

router = APIRouter(prefix="/api/admin", tags=["admin"])


@router.get("/overview")
async def admin_overview(
    admin: Admin = Depends(require_admin),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    mod_gid = require_moderator_group_id(admin)
    summary = build_event_summary(db, group_id=mod_gid)
    q = db.query(Group).order_by(Group.group_code.asc())
    if mod_gid is not None:
        q = q.filter(Group.id == mod_gid)
    groups = q.all()
    if mod_gid is not None and not groups:
        raise HTTPException(status_code=403, detail="Moderator assigned group does not exist.")
    group_snaps = []
    for g in groups:
        connected = await ws_manager.connected_teams_count(g.id)
        group_snaps.append(serialize_group_snapshot(db, g, connected_count=connected))
    settings = get_event_settings(db)
    return {
        "summary": summary,
        "groups": group_snaps,
        "settings": {
            "event_name": settings.event_name,
            "tagline": settings.tagline,
            "starting_budget": settings.starting_budget,
            "min_bid_increment": settings.min_bid_increment,
            "auction_duration_seconds": settings.auction_duration_seconds,
            "extension_seconds": settings.extension_seconds,
            "anti_snipe_enabled": settings.anti_snipe_enabled,
            "anti_snipe_window_seconds": settings.anti_snipe_window_seconds,
            "anti_snipe_extend_seconds": settings.anti_snipe_extend_seconds,
        },
    }


# --- Settings ---
@router.put("/settings")
def update_settings(
    body: EventSettingsUpdate,
    admin: Admin = Depends(require_super_admin),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    ev = get_event_settings(db)
    updates = body.model_dump(exclude_unset=True)
    for k, v in updates.items():
        setattr(ev, k, v)
    write_audit_log(db, admin, "SETTINGS_UPDATED", "event_settings", "1", updates)
    db.commit()
    db.refresh(ev)
    return {"status": "updated", "updates": updates}


# --- Groups ---
@router.get("/groups")
async def list_groups(
    admin: Admin = Depends(require_admin),
    db: Session = Depends(get_db),
) -> List[Dict[str, Any]]:
    mod_gid = require_moderator_group_id(admin)
    q = db.query(Group).order_by(Group.group_code.asc())
    if mod_gid is not None:
        q = q.filter(Group.id == mod_gid)
    groups = q.all()
    if mod_gid is not None and not groups:
        raise HTTPException(status_code=403, detail="Moderator assigned group does not exist.")
    result = []
    for g in groups:
        conn = await ws_manager.connected_teams_count(g.id)
        result.append(serialize_group_snapshot(db, g, connected_count=conn))
    return result


@router.get("/moderators")
def list_moderators(
    admin: Admin = Depends(require_super_admin),
    db: Session = Depends(get_db),
) -> List[Dict[str, Any]]:
    mods = db.query(Admin).order_by(Admin.id.asc()).all()
    g_map = {g.id: g for g in db.query(Group).all()}
    return [
        {
            "id": m.id,
            "username": m.username,
            "full_name": m.full_name,
            "role": m.role,
            "assigned_group_id": m.assigned_group_id,
            "assigned_group_code": g_map[m.assigned_group_id].group_code if m.assigned_group_id in g_map else None,
            "assigned_group_name": g_map[m.assigned_group_id].group_name if m.assigned_group_id in g_map else None,
            "is_active": m.is_active,
        }
        for m in mods
    ]


@router.post("/groups", status_code=status.HTTP_201_CREATED)
def create_group(
    body: GroupCreate,
    admin: Admin = Depends(require_super_admin),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    code = body.group_code.strip().upper()
    if db.query(Group).filter((Group.group_code == code) | (Group.group_name == body.group_name.strip())).first():
        raise HTTPException(status_code=409, detail="Group code or name already exists.")
    first_cat = db.query(Category).order_by(Category.sequence_number.asc()).first()
    g = Group(
        group_code=code,
        group_name=body.group_name.strip(),
        status="idle",
        current_category_id=first_cat.id if first_cat else None,
    )
    db.add(g)
    db.flush()
    write_audit_log(db, admin, "GROUP_CREATED", "group", str(g.id), {"group_code": code, "group_name": g.group_name})
    db.commit()
    db.refresh(g)
    return {"id": g.id, "group_code": g.group_code, "group_name": g.group_name, "status": g.status}


@router.put("/groups/{group_id}")
def update_group(
    group_id: int,
    body: GroupUpdate,
    admin: Admin = Depends(require_super_admin),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    g = db.query(Group).filter(Group.id == group_id).first()
    if not g:
        raise HTTPException(status_code=404, detail="Group not found.")
    updates = body.model_dump(exclude_unset=True)
    if "group_name" in updates:
        g.group_name = updates["group_name"].strip()
    if "status" in updates:
        if updates["status"] not in ("idle", "live", "paused", "awaiting_allocation", "completed"):
            raise HTTPException(status_code=400, detail="Invalid group status.")
        g.status = updates["status"]
    write_audit_log(db, admin, "GROUP_UPDATED", "group", str(g.id), updates)
    db.commit()
    return {"id": g.id, "group_code": g.group_code, "group_name": g.group_name, "status": g.status}


# --- Teams ---
@router.get("/teams")
def list_teams(
    group_id: Optional[int] = None,
    admin: Admin = Depends(require_admin),
    db: Session = Depends(get_db),
) -> List[Dict[str, Any]]:
    q = db.query(Team)
    mod_gid = require_moderator_group_id(admin)
    if mod_gid is not None:
        if group_id is not None:
            require_admin_for_group(admin, group_id)
        q = q.filter(Team.group_id == mod_gid)
    elif group_id is not None:
        q = q.filter(Team.group_id == group_id)
    teams = q.order_by(Team.group_id.asc(), Team.team_code.asc()).all()
    results = []
    for t in teams:
        spent = (
            db.query(func.coalesce(func.sum(Purchase.winning_amount), 0))
            .filter(Purchase.team_id == t.id)
            .scalar()
            or 0
        )
        p_count = db.query(func.count(Purchase.id)).filter(Purchase.team_id == t.id).scalar() or 0
        results.append(
            {
                "id": t.id,
                "team_code": t.team_code,
                "team_name": t.team_name,
                "group_id": t.group_id,
                "group_code": t.group.group_code if t.group else "",
                "group_name": t.group.group_name if t.group else "",
                "wallet_balance": t.wallet_balance,
                "starting_budget": t.starting_budget,
                "total_spent": int(spent),
                "purchased_count": p_count,
                "is_active": t.is_active,
                "created_at": ensure_utc(t.created_at).isoformat() if t.created_at else None,
            }
        )
    return results


@router.post("/teams", status_code=status.HTTP_201_CREATED)
def create_team(
    body: TeamCreate,
    admin: Admin = Depends(require_super_admin),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    code = body.team_code.strip().upper()
    if db.query(Team).filter(Team.team_code == code).first():
        raise HTTPException(status_code=409, detail=f"Team code '{code}' already exists.")
    grp = db.query(Group).filter(Group.id == body.group_id).first()
    if not grp:
        raise HTTPException(status_code=404, detail="Target group not found.")
    settings = get_event_settings(db)
    budget = body.starting_budget if body.starting_budget is not None else settings.starting_budget
    team = Team(
        team_code=code,
        team_name=body.team_name.strip(),
        group_id=grp.id,
        password_hash=hash_password(body.password),
        wallet_balance=budget,
        starting_budget=budget,
        is_active=True,
    )
    db.add(team)
    db.flush()
    db.add(
        Transaction(
            team_id=team.id,
            transaction_type="initial_credit",
            amount=budget,
            balance_after=budget,
            reference_id=f"INIT-{code}",
            description=f"Initial Stack Coins allocation ({budget} SC)",
        )
    )
    write_audit_log(db, admin, "TEAM_CREATED", "team", str(team.id), {"team_code": code, "group": grp.group_name, "budget": budget})
    db.commit()
    db.refresh(team)
    return {"id": team.id, "team_code": team.team_code, "team_name": team.team_name, "group_id": team.group_id, "wallet_balance": team.wallet_balance}


@router.put("/teams/{team_id}")
def update_team(
    team_id: int,
    body: TeamUpdate,
    admin: Admin = Depends(require_super_admin),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    team = db.query(Team).filter(Team.id == team_id).first()
    if not team:
        raise HTTPException(status_code=404, detail="Team not found.")
    audit_details: Dict[str, Any] = {}
    if body.team_name is not None:
        team.team_name = body.team_name.strip()
        audit_details["team_name"] = team.team_name
    if body.group_id is not None:
        grp = db.query(Group).filter(Group.id == body.group_id).first()
        if not grp:
            raise HTTPException(status_code=404, detail="Group not found.")
        team.group_id = grp.id
        audit_details["group_id"] = grp.id
    if body.password:
        team.password_hash = hash_password(body.password)
        audit_details["password_reset"] = True
    if body.is_active is not None:
        team.is_active = body.is_active
        audit_details["is_active"] = body.is_active
    if body.wallet_adjustment is not None and body.wallet_adjustment != 0:
        new_bal = team.wallet_balance + body.wallet_adjustment
        if new_bal < 0:
            raise HTTPException(status_code=400, detail="Adjustment would make wallet balance negative.")
        team.wallet_balance = new_bal
        db.add(
            Transaction(
                team_id=team.id,
                transaction_type="admin_adjustment",
                amount=body.wallet_adjustment,
                balance_after=new_bal,
                reference_id=f"ADMIN-ADJ-{admin.id}",
                description=body.adjustment_reason or "Manual admin wallet adjustment",
            )
        )
        audit_details["wallet_adjustment"] = body.wallet_adjustment
        audit_details["balance_after"] = new_bal
        audit_details["reason"] = body.adjustment_reason

    write_audit_log(db, admin, "TEAM_UPDATED", "team", str(team.id), audit_details)
    db.commit()
    return {"id": team.id, "team_code": team.team_code, "wallet_balance": team.wallet_balance, "is_active": team.is_active}


@router.delete("/teams/{team_id}")
def delete_team(
    team_id: int,
    admin: Admin = Depends(require_super_admin),
    db: Session = Depends(get_db),
) -> Dict[str, str]:
    team = db.query(Team).filter(Team.id == team_id).first()
    if not team:
        raise HTTPException(status_code=404, detail="Team not found.")
    has_purchases = db.query(Purchase).filter(Purchase.team_id == team_id).first()
    if has_purchases:
        raise HTTPException(status_code=409, detail="Cannot delete a team that has recorded purchases. Disable the team instead.")
    write_audit_log(db, admin, "TEAM_DELETED", "team", str(team.id), {"team_code": team.team_code})
    db.delete(team)
    db.commit()
    return {"status": "deleted"}


@router.post("/teams/bulk-generate")
def bulk_generate(
    body: BulkGenerateTeamsRequest,
    admin: Admin = Depends(require_super_admin),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    settings = get_event_settings(db)
    budget = body.starting_budget if body.starting_budget is not None else settings.starting_budget
    creds = generate_bulk_teams(
        db,
        count_per_group=body.count_per_group,
        starting_budget=budget,
        prefix=body.prefix.upper().strip(),
    )
    write_audit_log(
        db,
        admin,
        "TEAMS_BULK_GENERATED",
        "team",
        None,
        {"count_created": len(creds), "target_per_group": body.count_per_group, "starting_budget": budget},
    )
    db.commit()
    return {"created_count": len(creds), "credentials": creds}


# --- Categories & Products ---
@router.get("/categories")
def list_categories(
    admin: Admin = Depends(require_admin),
    db: Session = Depends(get_db),
) -> List[Dict[str, Any]]:
    cats = db.query(Category).order_by(Category.sequence_number.asc()).all()
    results = []
    for c in cats:
        prods = db.query(Product).filter(Product.category_id == c.id).order_by(Product.id.asc()).all()
        total_slots = sum(p.available_slots for p in prods if p.is_active)
        results.append(
            {
                "id": c.id,
                "code": c.code,
                "name": c.name,
                "description": c.description,
                "sequence_number": c.sequence_number,
                "base_price": c.base_price,
                "total_active_slots_per_group": total_slots,
                "inventory_ok": total_slots >= 10,
                "products": [
                    {
                        "id": p.id,
                        "category_id": p.category_id,
                        "product_name": p.product_name,
                        "description": p.description,
                        "base_price": p.base_price,
                        "available_slots": p.available_slots,
                        "is_active": p.is_active,
                    }
                    for p in prods
                ],
            }
        )
    return results


@router.post("/categories", status_code=status.HTTP_201_CREATED)
def create_category(
    body: CategoryCreate,
    admin: Admin = Depends(require_super_admin),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    if db.query(Category).filter((Category.code == body.code) | (Category.sequence_number == body.sequence_number)).first():
        raise HTTPException(status_code=409, detail="Category code or sequence number already exists.")
    cat = Category(**body.model_dump())
    db.add(cat)
    db.flush()
    write_audit_log(db, admin, "CATEGORY_CREATED", "category", str(cat.id), body.model_dump())
    db.commit()
    return {"id": cat.id, "code": cat.code, "name": cat.name}


@router.put("/categories/{category_id}")
def update_category(
    category_id: int,
    body: CategoryUpdate,
    admin: Admin = Depends(require_super_admin),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    cat = db.query(Category).filter(Category.id == category_id).first()
    if not cat:
        raise HTTPException(status_code=404, detail="Category not found.")
    updates = body.model_dump(exclude_unset=True)
    for k, v in updates.items():
        setattr(cat, k, v)
    write_audit_log(db, admin, "CATEGORY_UPDATED", "category", str(cat.id), updates)
    db.commit()
    return {"id": cat.id, "name": cat.name, "base_price": cat.base_price}


@router.post("/products", status_code=status.HTTP_201_CREATED)
def create_product(
    body: ProductCreate,
    admin: Admin = Depends(require_super_admin),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    cat = db.query(Category).filter(Category.id == body.category_id).first()
    if not cat:
        raise HTTPException(status_code=404, detail="Category not found.")
    if db.query(Product).filter(Product.category_id == body.category_id, Product.product_name == body.product_name.strip()).first():
        raise HTTPException(status_code=409, detail="Product already exists in this category.")
    prod = Product(**{**body.model_dump(), "product_name": body.product_name.strip()})
    db.add(prod)
    db.flush()
    write_audit_log(db, admin, "PRODUCT_CREATED", "product", str(prod.id), body.model_dump())
    db.commit()
    return {"id": prod.id, "product_name": prod.product_name, "available_slots": prod.available_slots}


@router.put("/products/{product_id}")
def update_product(
    product_id: int,
    body: ProductUpdate,
    admin: Admin = Depends(require_super_admin),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    prod = db.query(Product).filter(Product.id == product_id).first()
    if not prod:
        raise HTTPException(status_code=404, detail="Product not found.")
    updates = body.model_dump(exclude_unset=True)
    for k, v in updates.items():
        setattr(prod, k, v)
    write_audit_log(db, admin, "PRODUCT_UPDATED", "product", str(prod.id), updates)
    db.commit()
    return {"id": prod.id, "product_name": prod.product_name, "base_price": prod.base_price, "available_slots": prod.available_slots, "is_active": prod.is_active}


# --- Bidding History, Winners & Audit Logs ---
@router.get("/auctions/history")
def admin_auction_history(
    group_id: Optional[int] = None,
    limit: int = 100,
    admin: Admin = Depends(require_admin),
    db: Session = Depends(get_db),
) -> List[Dict[str, Any]]:
    q = db.query(Auction)
    mod_gid = require_moderator_group_id(admin)
    if mod_gid is not None:
        if group_id is not None:
            require_admin_for_group(admin, group_id)
        q = q.filter(Auction.group_id == mod_gid)
    elif group_id:
        q = q.filter(Auction.group_id == group_id)
    auctions = q.order_by(Auction.id.desc()).limit(limit).all()
    return [serialize_auction(db, a) for a in auctions]


@router.get("/bids")
def admin_all_bids(
    group_id: Optional[int] = None,
    limit: int = 200,
    admin: Admin = Depends(require_admin),
    db: Session = Depends(get_db),
) -> List[Dict[str, Any]]:
    q = db.query(Bid).join(Auction, Bid.auction_id == Auction.id)
    mod_gid = require_moderator_group_id(admin)
    if mod_gid is not None:
        if group_id is not None:
            require_admin_for_group(admin, group_id)
        q = q.filter(Auction.group_id == mod_gid)
    elif group_id:
        q = q.filter(Auction.group_id == group_id)
    bids = q.order_by(Bid.created_at.desc(), Bid.id.desc()).limit(limit).all()
    return [
        {
            "id": b.id,
            "auction_id": b.auction_id,
            "group_name": b.auction.group.group_name if b.auction and b.auction.group else "",
            "category_name": b.auction.category.name if b.auction and b.auction.category else "",
            "product_name": b.auction.product.product_name if b.auction and b.auction.product else "",
            "team_code": b.team.team_code if b.team else "",
            "team_name": b.team.team_name if b.team else "",
            "bid_amount": b.bid_amount,
            "status": b.status,
            "created_at": ensure_utc(b.created_at).isoformat() if b.created_at else None,
        }
        for b in bids
    ]


@router.get("/audit-logs")
def get_audit_logs(
    limit: int = 200,
    admin: Admin = Depends(require_super_admin),
    db: Session = Depends(get_db),
) -> List[Dict[str, Any]]:
    logs = db.query(AuditLog).order_by(AuditLog.timestamp.desc(), AuditLog.id.desc()).limit(limit).all()
    return [
        {
            "id": l.id,
            "admin_username": l.admin_username,
            "action": l.action,
            "target_type": l.target_type,
            "target_id": l.target_id,
            "details": l.details,
            "timestamp": ensure_utc(l.timestamp).isoformat() if l.timestamp else None,
        }
        for l in logs
    ]


# --- Reports & Exports ---
@router.get("/reports/summary")
def reports_summary(
    admin: Admin = Depends(require_super_admin),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    return {
        "summary": build_event_summary(db),
        "teams": build_team_reports(db),
        "groups": build_group_reports(db),
    }


@router.get("/reports/export/csv")
def export_csv(
    admin: Admin = Depends(require_super_admin),
    db: Session = Depends(get_db),
):
    data = export_teams_csv(db)
    return Response(
        content=data,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": "attachment; filename=stack_market_report.csv"},
    )


@router.get("/reports/export/excel")
def export_excel(
    admin: Admin = Depends(require_super_admin),
    db: Session = Depends(get_db),
):
    data = export_teams_excel(db)
    return Response(
        content=data,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": "attachment; filename=stack_market_report.xlsx"},
    )


@router.get("/reports/export/pdf")
def export_pdf(
    admin: Admin = Depends(require_super_admin),
    db: Session = Depends(get_db),
):
    data = export_event_pdf(db)
    return Response(
        content=data,
        media_type="application/pdf",
        headers={"Content-Disposition": "attachment; filename=stack_market_report.pdf"},
    )


# --- Reset Event Data (Explicit Confirmation Required) ---
@router.post("/event/reset")
async def reset_event(
    body: ResetEventRequest,
    admin: Admin = Depends(require_super_admin),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    if body.confirmation_phrase.strip() != "RESET STACK MARKET":
        raise HTTPException(
            status_code=400,
            detail="Explicit confirmation failed. Type exactly: RESET STACK MARKET",
        )
    settings = get_event_settings(db)
    db.query(Notification).delete()
    db.query(Bid).delete()
    db.query(Purchase).delete()
    db.query(Transaction).delete()
    db.query(Auction).delete()

    if not body.keep_teams:
        db.query(Team).delete()
    elif body.reset_balances:
        for t in db.query(Team).all():
            t.wallet_balance = settings.starting_budget
            t.starting_budget = settings.starting_budget
            db.add(
                Transaction(
                    team_id=t.id,
                    transaction_type="initial_credit",
                    amount=settings.starting_budget,
                    balance_after=settings.starting_budget,
                    reference_id="EVENT-RESET",
                    description=f"Balance reset to {settings.starting_budget} SC",
                )
            )

    first_cat = db.query(Category).order_by(Category.sequence_number.asc()).first()
    for g in db.query(Group).all():
        g.status = "idle"
        g.current_category_id = first_cat.id if first_cat else None
        g.completed_categories_count = 0
        g.started_at = None
        g.completed_at = None

    write_audit_log(
        db,
        admin,
        "EVENT_RESET",
        "event",
        "global",
        {"keep_teams": body.keep_teams, "reset_balances": body.reset_balances},
    )
    db.commit()
    await ws_manager.broadcast_many({"admin", "public"}, "event_reset", {"status": "reset"})
    return {"status": "reset_complete", "keep_teams": body.keep_teams}
