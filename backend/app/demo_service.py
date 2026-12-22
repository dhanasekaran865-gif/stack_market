from __future__ import annotations

import asyncio
import random
from typing import Any, Dict, List

from app.auction_engine import (
    close_auction_internal,
    get_active_auction_for_group,
    place_bid,
    serialize_group_snapshot,
    start_product_auction,
)
from app.database import DemoSessionLocal, init_demo_db
from app.models import Admin, Auction, Bid, Group, Notification, Product, Purchase, Team, Transaction
from app.seed import generate_bulk_teams, seed_core_data
from app.ws_manager import demo_ws_manager

_demo_sim_task: asyncio.Task | None = None
_demo_sim_running: bool = False


def ensure_demo_seeded() -> None:
    init_demo_db()
    db = DemoSessionLocal()
    try:
        seed_core_data(db, is_demo=True)
        if db.query(Team).count() == 0:
            generate_bulk_teams(db, count_per_group=10, starting_budget=500, prefix="DEMO", password_prefix="Demo")
    finally:
        db.close()


def reset_demo_db() -> Dict[str, Any]:
    global _demo_sim_running
    _demo_sim_running = False
    db = DemoSessionLocal()
    try:
        db.query(Notification).delete()
        db.query(Bid).delete()
        db.query(Purchase).delete()
        db.query(Transaction).delete()
        db.query(Auction).delete()
        db.query(Team).delete()
        db.query(Group).delete()
        db.commit()
        seed_core_data(db, is_demo=True)
        creds = generate_bulk_teams(db, count_per_group=10, starting_budget=500, prefix="DEMO", password_prefix="Demo")
        return {"status": "reset", "teams_created": len(creds)}
    finally:
        db.close()


def get_demo_snapshot() -> Dict[str, Any]:
    ensure_demo_seeded()
    db = DemoSessionLocal()
    try:
        groups = db.query(Group).order_by(Group.group_code.asc()).all()
        return {
            "mode": "DEMO_SANDBOX_ISOLATED",
            "warning": "Demo Mode uses an isolated database and never modifies real event data.",
            "simulation_running": _demo_sim_running,
            "groups": [serialize_group_snapshot(db, g, connected_count=10) for g in groups],
        }
    finally:
        db.close()


async def _simulation_loop() -> None:
    global _demo_sim_running
    while _demo_sim_running:
        try:
            db = DemoSessionLocal()
            try:
                groups = db.query(Group).order_by(Group.group_code.asc()).all()
                for g in groups:
                    active = get_active_auction_for_group(db, g.id)
                    if not active and g.status not in ("completed",):
                        # Auto-start a 25s demo lot if teams remain
                        try:
                            admin = db.query(Admin).first()
                            await start_product_auction(
                                db,
                                admin=admin,
                                group_id=g.id,
                                duration_seconds=25,
                                manager=demo_ws_manager,
                                namespace="demo",
                            )
                        except Exception:
                            pass
                    elif active and active.status == "live":
                        # Pick an eligible random bot team to place a simulated bid
                        purchased_ids = {
                            r[0]
                            for r in db.query(Purchase.team_id)
                            .filter(Purchase.group_id == g.id, Purchase.category_id == active.category_id)
                            .all()
                        }
                        eligible = (
                            db.query(Team)
                            .filter(Team.group_id == g.id, Team.is_active.is_(True))
                            .all()
                        )
                        eligible = [
                            t for t in eligible
                            if t.id not in purchased_ids and t.id != active.highest_bidder_team_id
                        ]
                        min_next = (
                            active.base_price
                            if active.current_highest_bid is None
                            else active.current_highest_bid + active.min_increment
                        )
                        eligible = [t for t in eligible if t.wallet_balance >= min_next]
                        if eligible and random.random() < 0.65:
                            bot = random.choice(eligible)
                            bid_amt = min_next + random.choice([0, 0, active.min_increment])
                            if bid_amt <= bot.wallet_balance:
                                try:
                                    await place_bid(
                                        db,
                                        team_id=bot.id,
                                        auction_id=active.id,
                                        bid_amount=bid_amt,
                                        manager=demo_ws_manager,
                                        namespace="demo",
                                    )
                                except Exception:
                                    db.rollback()
            finally:
                db.close()
        except asyncio.CancelledError:
            break
        except Exception:
            pass
        await asyncio.sleep(2.2)


def start_demo_simulation() -> bool:
    global _demo_sim_task, _demo_sim_running
    ensure_demo_seeded()
    if _demo_sim_running:
        return True
    _demo_sim_running = True
    _demo_sim_task = asyncio.create_task(_simulation_loop())
    return True


def stop_demo_simulation() -> bool:
    global _demo_sim_running, _demo_sim_task
    _demo_sim_running = False
    if _demo_sim_task and not _demo_sim_task.done():
        _demo_sim_task.cancel()
    _demo_sim_task = None
    return True
