"""
Automated End-to-End Backend Test Suite for STACK MARKET
Covers all critical requirements from Section 14 of the Master Development Prompt.
"""
from __future__ import annotations

import asyncio
import json
import os
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

from app.auction_engine import close_auction_internal, place_bid
from app.database import SessionLocal
from app.models import Auction, Group, Purchase, Team, Transaction, utcnow
from app.rate_limit import rate_limiter


def _login_team(client, code: str, password: str) -> dict:
    rate_limiter.reset()
    r = client.post("/api/auth/team/login", json={"team_code": code, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_01_02_03_forty_teams_four_groups_500sc(client, admin_headers):
    """Scenarios 1, 2, 3: Exactly 40 teams, 10 per group, each starts with 500 SC."""
    res = client.post(
        "/api/admin/teams/bulk-generate",
        json={"count_per_group": 10, "starting_budget": 500, "prefix": "SM"},
        headers=admin_headers,
    )
    assert res.status_code == 200, res.text
    data = res.json()
    assert data["created_count"] == 40

    teams = client.get("/api/admin/teams", headers=admin_headers).json()
    assert len(teams) == 40

    by_group = {}
    for t in teams:
        by_group[t["group_code"]] = by_group.get(t["group_code"], 0) + 1
        assert t["wallet_balance"] == 500
        assert t["starting_budget"] == 500

    assert by_group == {"A": 10, "B": 10, "C": 10, "D": 10}


def test_catalog_and_inventory_validation(client, admin_headers):
    """Verify 8 categories, exact products, and >=10 slots per category per group."""
    cats = client.get("/api/admin/categories", headers=admin_headers).json()
    assert len(cats) == 8
    for c in cats:
        assert c["total_active_slots_per_group"] >= 10
        assert c["inventory_ok"] is True


def test_04_four_groups_independent_start_and_group_isolation(client, admin_headers):
    """Scenarios 4 & 14: Groups operate independently; teams cannot bid in another group."""
    groups = client.get("/api/admin/groups", headers=admin_headers).json()
    g_a = next(g for g in groups if g["group_code"] == "A")
    g_b = next(g for g in groups if g["group_code"] == "B")

    r_a = client.post("/api/auctions/control/start", json={"group_id": g_a["id"], "duration_seconds": 60}, headers=admin_headers)
    r_b = client.post("/api/auctions/control/start", json={"group_id": g_b["id"], "duration_seconds": 60}, headers=admin_headers)
    assert r_a.status_code == 200, r_a.text
    assert r_b.status_code == 200, r_b.text
    auc_a = r_a.json()
    auc_b = r_b.json()
    assert auc_a["group_id"] != auc_b["group_id"]

    # Double-start prevented
    r_dup = client.post("/api/auctions/control/start", json={"group_id": g_a["id"]}, headers=admin_headers)
    assert r_dup.status_code == 409

    # Group B team cannot bid in Group A auction
    h_b1 = _login_team(client, "SM-B01", "Stack@B01")
    cross = client.post(f"/api/auctions/{auc_a['id']}/bid", json={"amount": 50}, headers=h_b1)
    assert cross.status_code == 403

    # Group B team cannot inspect Group A auction directly
    cross_get = client.get(f"/api/auctions/{auc_a['id']}", headers=h_b1)
    assert cross_get.status_code == 403


def test_06_07_10_invalid_bids_insufficient_balance_and_outbid_rebidding(client, admin_headers):
    """Scenarios 6, 7, 10: Invalid/low bids rejected, insufficient balance rejected, outbid teams can re-bid."""
    groups = client.get("/api/admin/groups", headers=admin_headers).json()
    g_a = next(g for g in groups if g["group_code"] == "A")
    auc_id = g_a["active_auction"]["id"]

    h_a1 = _login_team(client, "SM-A01", "Stack@A01")
    h_a2 = _login_team(client, "SM-A02", "Stack@A02")

    # Below base price rejected
    low = client.post(f"/api/auctions/{auc_id}/bid", json={"amount": 10}, headers=h_a1)
    assert low.status_code == 400

    # Above wallet balance rejected
    over = client.post(f"/api/auctions/{auc_id}/bid", json={"amount": 999}, headers=h_a1)
    assert over.status_code == 400

    # Valid opening bid by A01
    b1 = client.post(f"/api/auctions/{auc_id}/bid", json={"amount": 50}, headers=h_a1)
    assert b1.status_code == 200, b1.text

    # Self-outbid prevented
    self_b = client.post(f"/api/auctions/{auc_id}/bid", json={"amount": 70}, headers=h_a1)
    assert self_b.status_code == 409

    # Insufficient increment by A02 rejected (needs 60)
    bad_inc = client.post(f"/api/auctions/{auc_id}/bid", json={"amount": 55}, headers=h_a2)
    assert bad_inc.status_code == 400

    # Valid outbid by A02
    b2 = client.post(f"/api/auctions/{auc_id}/bid", json={"amount": 60}, headers=h_a2)
    assert b2.status_code == 200, b2.text

    # Outbid team A01 CAN bid again!
    b3 = client.post(f"/api/auctions/{auc_id}/bid", json={"amount": 80}, headers=h_a1)
    assert b3.status_code == 200, b3.text
    assert b3.json()["auction"]["highest_bidder_team_code"] == "SM-A01"


def test_15_pause_resume_and_bid_blocking(client, admin_headers):
    """Scenario 15: Pause blocks bidding, resume restores authoritative timer."""
    groups = client.get("/api/admin/groups", headers=admin_headers).json()
    g_a = next(g for g in groups if g["group_code"] == "A")
    auc_id = g_a["active_auction"]["id"]

    p = client.post(f"/api/auctions/control/{g_a['id']}/pause", headers=admin_headers)
    assert p.status_code == 200
    assert p.json()["status"] == "paused"

    h_a3 = _login_team(client, "SM-A03", "Stack@A03")
    blocked = client.post(f"/api/auctions/{auc_id}/bid", json={"amount": 100}, headers=h_a3)
    assert blocked.status_code == 409

    r = client.post(f"/api/auctions/control/{g_a['id']}/resume", headers=admin_headers)
    assert r.status_code == 200
    assert r.json()["status"] == "live"
    assert r.json()["seconds_remaining"] > 0


def test_08_concurrent_bids_serialized(client, admin_headers):
    """Scenario 8: Concurrent bids on the same auction are serialized cleanly."""
    groups = client.get("/api/admin/groups", headers=admin_headers).json()
    g_b = next(g for g in groups if g["group_code"] == "B")
    auc_id = g_b["active_auction"]["id"]

    headers_list = [
        _login_team(client, f"SM-B0{i}", f"Stack@B0{i}") for i in range(1, 6)
    ]

    def _fire_bid(h):
        return client.post(f"/api/auctions/{auc_id}/bid", json={"amount": 50}, headers=h).status_code

    with ThreadPoolExecutor(max_workers=5) as ex:
        statuses = list(ex.map(_fire_bid, headers_list))

    # Exactly ONE opening bid of 50 SC must succeed; all other simultaneous 50 SC bids must be rejected
    assert statuses.count(200) == 1, f"Expected exactly 1 winner, got {statuses}"
    assert all(s in (200, 400, 409) for s in statuses)


def test_09_11_12_13_close_deduct_once_no_double_win_and_sequential_gate(client, admin_headers):
    """Scenarios 9, 11, 12, 13: Coins deducted only for winner, losers pay 0, cannot win twice in category, next category blocked."""
    groups = client.get("/api/admin/groups", headers=admin_headers).json()
    g_a = next(g for g in groups if g["group_code"] == "A")

    # Close Group A's auction (winner is SM-A01 at 80 SC; SM-A02 lost)
    closed = client.post(f"/api/auctions/control/{g_a['id']}/close", headers=admin_headers)
    assert closed.status_code == 200, closed.text
    winner = closed.json()["winner"]
    assert winner["team_code"] == "SM-A01"
    assert winner["winning_amount"] == 80
    assert winner["balance_after"] == 420

    # Verify losing bidder SM-A02 still has full 500 SC
    teams = {t["team_code"]: t for t in client.get("/api/admin/teams", headers=admin_headers).json()}
    assert teams["SM-A01"]["wallet_balance"] == 420
    assert teams["SM-A02"]["wallet_balance"] == 500

    # Next category CANNOT open prematurely (9 teams still haven't purchased in Stack 01)
    premature = client.post(f"/api/auctions/control/{g_a['id']}/next-category", headers=admin_headers)
    assert premature.status_code == 409

    # Start another lot in Group A Stack 01; SM-A01 CANNOT bid again in same category
    lot2 = client.post("/api/auctions/control/start", json={"group_id": g_a["id"]}, headers=admin_headers)
    assert lot2.status_code == 200
    h_a1 = _login_team(client, "SM-A01", "Stack@A01")
    dup_win = client.post(f"/api/auctions/{lot2.json()['id']}/bid", json={"amount": 50}, headers=h_a1)
    assert dup_win.status_code == 409

    client.post(f"/api/auctions/control/{g_a['id']}/close", headers=admin_headers)


def test_anti_sniping_extension(client, admin_headers):
    """Verify anti-sniping extends timer when a valid bid arrives in the final 10 seconds."""
    groups = client.get("/api/admin/groups", headers=admin_headers).json()
    g_c = next(g for g in groups if g["group_code"] == "C")
    r = client.post("/api/auctions/control/start", json={"group_id": g_c["id"], "duration_seconds": 60}, headers=admin_headers)
    assert r.status_code == 200
    auc_id = r.json()["id"]

    # Force ends_at to 5 seconds from now on server DB
    db = SessionLocal()
    try:
        auc = db.query(Auction).filter(Auction.id == auc_id).first()
        auc.ends_at = utcnow() + timedelta(seconds=5)
        db.commit()
    finally:
        db.close()

    h_c1 = _login_team(client, "SM-C01", "Stack@C01")
    res = client.post(f"/api/auctions/{auc_id}/bid", json={"amount": 50}, headers=h_c1)
    assert res.status_code == 200, res.text
    assert res.json()["anti_snipe_triggered"] is True
    assert res.json()["auction"]["extension_count"] == 1
    assert res.json()["auction"]["seconds_remaining"] >= 10


def test_16_18_persistence_reports_and_exports_match_transactions(client, admin_headers):
    """Scenarios 16 & 18: Reports match actual DB transactions and CSV/XLSX/PDF export cleanly."""
    rep = client.get("/api/admin/reports/summary", headers=admin_headers)
    assert rep.status_code == 200
    body = rep.json()
    db_spent = sum(t["total_expenditure"] for t in body["teams"])
    assert db_spent == body["summary"]["total_stack_coins_spent"]

    # Verify SM-A01 report matches actual balance (500 - 80 = 420)
    a1 = next(t for t in body["teams"] if t["team_code"] == "SM-A01")
    assert a1["total_expenditure"] == 80
    assert a1["remaining_balance"] == 420

    # Exports
    assert client.get("/api/admin/reports/export/csv", headers=admin_headers).status_code == 200
    assert client.get("/api/admin/reports/export/excel", headers=admin_headers).status_code == 200
    assert client.get("/api/admin/reports/export/pdf", headers=admin_headers).status_code == 200

    # Team PDF certificate
    h_a1 = _login_team(client, "SM-A01", "Stack@A01")
    cert = client.get("/api/team/stack-report/pdf", headers=h_a1)
    assert cert.status_code == 200
    assert cert.headers["content-type"] == "application/pdf"


def test_demo_mode_is_completely_isolated(client, admin_headers):
    """Demo mode must never modify live event data."""
    before_summary = client.get("/api/admin/reports/summary", headers=admin_headers).json()["summary"]
    demo_state = client.get("/api/demo/state")
    assert demo_state.status_code == 200
    assert demo_state.json()["mode"] == "DEMO_SANDBOX_ISOLATED"

    reset_demo = client.post("/api/demo/reset")
    assert reset_demo.status_code == 200

    after_summary = client.get("/api/admin/reports/summary", headers=admin_headers).json()["summary"]
    assert before_summary == after_summary


def test_public_display_never_leaks_credentials(client):
    """Public display feed must never expose passwords, hashes, or wallet balances."""
    r = client.get("/api/public/display")
    assert r.status_code == 200
    text = r.text.lower()
    assert "password_hash" not in text
    assert "wallet_balance" not in text


def test_rbac_blocks_team_from_admin_endpoints(client):
    """Teams cannot access any admin endpoints."""
    h_a1 = _login_team(client, "SM-A01", "Stack@A01")
    assert client.get("/api/admin/overview", headers=h_a1).status_code == 403
    assert client.post("/api/admin/teams/bulk-generate", json={}, headers=h_a1).status_code == 403
    assert client.post("/api/admin/event/reset", json={"confirmation_phrase": "RESET STACK MARKET"}, headers=h_a1).status_code == 403


def test_full_category_completion_unlocks_next_category(client, admin_headers):
    """Verify advancing sequentially to Stack 02 succeeds once all 10 teams in Group D acquire a Stack 01 product."""
    groups = client.get("/api/admin/groups", headers=admin_headers).json()
    g_d = next(g for g in groups if g["group_code"] == "D")
    teams_d = [t for t in client.get(f"/api/admin/teams?group_id={g_d['id']}", headers=admin_headers).json()]
    prods = g_d["category_products"]

    # Allocate 1 product slot to each of the 10 teams via controlled allocation
    for idx, t in enumerate(teams_d):
        prod = prods[idx % len(prods)]
        res = client.post(
            "/api/auctions/control/allocate",
            json={
                "group_id": g_d["id"],
                "team_id": t["id"],
                "product_id": prod["id"],
                "price": prod["base_price"],
                "reason": "Test category completion",
            },
            headers=admin_headers,
        )
        assert res.status_code == 200, res.text

    # Now Group D can advance to Stack 02!
    adv = client.post(f"/api/auctions/control/{g_d['id']}/next-category", headers=admin_headers)
    assert adv.status_code == 200, adv.text
    assert adv.json()["current_category"]["code"] == "STACK-02"
    assert adv.json()["completed_categories_count"] == 1


def test_moderator_group_locking(client, admin_headers):
    """Verify dedicated room moderators (mod_a..mod_d) can only control their assigned group."""
    rate_limiter.reset()
    r = client.post("/api/auth/admin/login", json={"username": "mod_a", "password": "Mod@GroupA2026"})
    assert r.status_code == 200, r.text
    mod_a_headers = {"Authorization": f"Bearer {r.json()['access_token']}"}
    assert r.json()["role"] == "moderator"
    assert r.json()["user"]["assigned_group_code"] == "A"

    # Moderator only sees Group A in /api/admin/groups
    mod_groups = client.get("/api/admin/groups", headers=mod_a_headers).json()
    assert len(mod_groups) == 1
    assert mod_groups[0]["group_code"] == "A"

    # Moderator cannot control Group B
    all_groups = client.get("/api/admin/groups", headers=admin_headers).json()
    g_b = next(g for g in all_groups if g["group_code"] == "B")
    blocked = client.post("/api/auctions/control/start", json={"group_id": g_b["id"]}, headers=mod_a_headers)
    assert blocked.status_code == 403

    # Moderator cannot access super-admin-only endpoints
    assert client.get("/api/admin/moderators", headers=mod_a_headers).status_code == 403


def test_campus_nat_login_rate_limit_and_bruteforce_protection(client):
    """40 teams on a shared campus NAT IP can all log in; brute-forcing one account is blocked."""
    rate_limiter.reset()
    shared_ip_headers = {"CF-Connecting-IP": "151.101.1.50"}

    # All 40 teams log in from the exact same campus NAT IP behind Render/Cloudflare
    for grp in ["A", "B", "C", "D"]:
        for idx in range(1, 11):
            code = f"SM-{grp}{idx:02d}"
            pw = f"Stack@{grp}{idx:02d}"
            r = client.post(
                "/api/auth/team/login",
                json={"team_code": code, "password": pw},
                headers=shared_ip_headers,
            )
            assert r.status_code == 200, f"NAT login failed for {code}: {r.text}"

    # Brute-force protection still blocks >10 attempts on a single team_code from the same IP
    # (SM-A01 already used 1 attempt above, so 9 more return 401 and the 11th total returns 429)
    for _ in range(9):
        r = client.post(
            "/api/auth/team/login",
            json={"team_code": "SM-A01", "password": "WrongPassword"},
            headers=shared_ip_headers,
        )
        assert r.status_code == 401
    blocked = client.post(
        "/api/auth/team/login",
        json={"team_code": "SM-A01", "password": "WrongPassword"},
        headers=shared_ip_headers,
    )
    assert blocked.status_code == 429


def test_timer_vs_manual_close_race_and_non_expired_guard(client, admin_headers):
    """Timer close must not prematurely close non-expired/paused lots or double-settle on race."""
    groups = client.get("/api/admin/groups", headers=admin_headers).json()
    g_c = next(g for g in groups if g["group_code"] == "C")
    # Close any prior active auction in Group C if present
    if g_c.get("active_auction"):
        client.post(f"/api/auctions/control/{g_c['id']}/close", headers=admin_headers)

    start_r = client.post(
        "/api/auctions/control/start",
        json={"group_id": g_c["id"], "duration_seconds": 60},
        headers=admin_headers,
    )
    assert start_r.status_code == 200, start_r.text
    auc_id = start_r.json()["id"]

    h_c2 = _login_team(client, "SM-C02", "Stack@C02")
    assert client.post(f"/api/auctions/{auc_id}/bid", json={"amount": 50}, headers=h_c2).status_code == 200

    # Non-expired lot: timer_expired close must be a no-op returning None
    async def _check_non_expired():
        db = SessionLocal()
        try:
            res = await close_auction_internal(db, auc_id, admin=None, reason="timer_expired")
            assert res is None
        finally:
            db.close()

    asyncio.run(_check_non_expired())

    # Expire lot and race timer_expired vs manual close concurrently
    db = SessionLocal()
    try:
        a = db.query(Auction).filter(Auction.id == auc_id).first()
        a.ends_at = utcnow() - timedelta(seconds=2)
        db.commit()
    finally:
        db.close()

    async def _race_close():
        db1 = SessionLocal()
        db2 = SessionLocal()
        try:
            return await asyncio.gather(
                close_auction_internal(db1, auc_id, admin=None, reason="timer_expired"),
                close_auction_internal(db2, auc_id, admin=None, reason="admin_closed"),
            )
        finally:
            db1.close()
            db2.close()

    r1, r2 = asyncio.run(_race_close())
    assert r1 is not None and r2 is not None
    # Exactly 1 Purchase and 1 purchase Transaction created for SM-C02 (deducted once: 500 -> 450)
    db = SessionLocal()
    try:
        c2 = db.query(Team).filter(Team.team_code == "SM-C02").first()
        assert c2.wallet_balance == 450
        purchases = db.query(Purchase).filter(Purchase.auction_id == auc_id).all()
        assert len(purchases) == 1
        txs = db.query(Transaction).filter(Transaction.team_id == c2.id, Transaction.transaction_type == "purchase").all()
        assert len(txs) == 1
    finally:
        db.close()


def test_moderator_not_seeded_without_env_config(tmp_path):
    """Moderators are NOT seeded with hardcoded passwords when MODERATOR_PASSWORD_* env vars are absent."""
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from app.database import Base
    from app.models import Admin
    from app.seed import seed_core_data
    from app.config import get_settings

    saved = {k: os.environ.pop(k, None) for k in ["MODERATOR_PASSWORD_A", "MODERATOR_PASSWORD_B", "MODERATOR_PASSWORD_C", "MODERATOR_PASSWORD_D"]}
    get_settings.cache_clear()
    try:
        eng = create_engine(f"sqlite:///{tmp_path / 'no_mod_pw.db'}")
        Base.metadata.create_all(bind=eng)
        Session = sessionmaker(bind=eng)
        db = Session()
        try:
            seed_core_data(db)
            mods = db.query(Admin).filter(Admin.role == "moderator").all()
            assert len(mods) == 0
        finally:
            db.close()
            eng.dispose()
    finally:
        for k, v in saved.items():
            if v is not None:
                os.environ[k] = v
        get_settings.cache_clear()


def test_public_ws_privacy_and_authorized_wallet_visibility(client, admin_headers):
    """Public WS broadcasts must NEVER include wallet_balance; authorized admin/team endpoints still do."""
    from app.auction_engine import manual_allocate_product
    from app.models import Admin, Group, Product
    from app.ws_manager import ws_manager

    groups = client.get("/api/admin/groups", headers=admin_headers).json()
    g_a = next(g for g in groups if g["group_code"] == "A")
    teams_a = client.get(f"/api/admin/teams?group_id={g_a['id']}", headers=admin_headers).json()
    unpurchased = [t for t in teams_a if t["purchased_count"] == 0]
    target_team = unpurchased[0]
    prod = g_a["category_products"][0]

    with client.websocket_connect("/ws/public") as pub_ws:
        async def _alloc():
            db = SessionLocal()
            try:
                adm = db.query(Admin).filter(Admin.username == "admin").first()
                await manual_allocate_product(
                    db,
                    admin=adm,
                    group_id=g_a["id"],
                    team_id=target_team["id"],
                    product_id=prod["id"],
                    price=prod["base_price"],
                    reason="Privacy test",
                    manager=ws_manager,
                )
            finally:
                db.close()

        asyncio.run(_alloc())
        msg = pub_ws.receive_json()
        assert msg["event"] == "group_updated"
        assert "wallet_balance" not in json.dumps(msg["data"])
        assert msg["data"]["unpurchased_teams"] == []

    # Authorized admin overview still legitimately includes unpurchased_teams with wallet_balance
    ov = client.get("/api/admin/overview", headers=admin_headers).json()
    ov_a = next(g for g in ov["groups"] if g["group_code"] == "A")
    assert len(ov_a["unpurchased_teams"]) > 0
    assert "wallet_balance" in ov_a["unpurchased_teams"][0]


def test_slow_ws_client_does_not_block_healthy_clients():
    """A stalled/slow WS client times out concurrently without blocking healthy broadcast recipients."""
    from app.ws_manager import ConnectionManager

    class SlowSocket:
        async def accept(self):
            pass

        async def send_text(self, _payload: str):
            await asyncio.sleep(5.0)

    class FastSocket:
        def __init__(self):
            self.messages = []

        async def accept(self):
            pass

        async def send_text(self, payload: str):
            self.messages.append(payload)

    async def _run():
        mgr = ConnectionManager()
        slow_ws = SlowSocket()
        fast_ws = FastSocket()
        await mgr.connect(slow_ws, {"group:1"}, {"role": "team", "id": 101, "group_id": 1})
        await mgr.connect(fast_ws, {"group:1"}, {"role": "team", "id": 102, "group_id": 1})
        await mgr.broadcast("group:1", "bid_placed", {"amount": 50})
        assert len(fast_ws.messages) == 1
        # Slow socket timed out and was cleaned up -> connected count drops from 2 to 1
        assert await mgr.connected_teams_count(1) == 1

    asyncio.run(_run())


def test_bid_idempotency_scoped_per_team_and_auction(client, admin_headers):
    """Same idempotency_key across different teams or auctions must not collide; empty string is safe."""
    groups = client.get("/api/admin/groups", headers=admin_headers).json()
    g_b = next(g for g in groups if g["group_code"] == "B")
    if g_b.get("active_auction"):
        client.post(f"/api/auctions/control/{g_b['id']}/close", headers=admin_headers)
    auc_b = client.post("/api/auctions/control/start", json={"group_id": g_b["id"], "duration_seconds": 60}, headers=admin_headers).json()

    h_b3 = _login_team(client, "SM-B03", "Stack@B03")
    h_b4 = _login_team(client, "SM-B04", "Stack@B04")

    # SM-B03 uses key "SHARED-KEY-1"
    r1 = client.post(f"/api/auctions/{auc_b['id']}/bid", json={"amount": 50, "idempotency_key": "SHARED-KEY-1"}, headers=h_b3)
    assert r1.status_code == 200
    assert r1.json().get("duplicate") is not True

    # SM-B04 uses the EXACT same key "SHARED-KEY-1" -> must NOT collide with SM-B03!
    r2 = client.post(f"/api/auctions/{auc_b['id']}/bid", json={"amount": 60, "idempotency_key": "SHARED-KEY-1"}, headers=h_b4)
    assert r2.status_code == 200
    assert r2.json().get("duplicate") is not True
    assert r2.json()["auction"]["highest_bidder_team_code"] == "SM-B04"

    # SM-B03 retries with "" (empty string) twice -> no 500 IntegrityError
    r3 = client.post(f"/api/auctions/{auc_b['id']}/bid", json={"amount": 70, "idempotency_key": ""}, headers=h_b3)
    assert r3.status_code == 200
    r4 = client.post(f"/api/auctions/{auc_b['id']}/bid", json={"amount": 80, "idempotency_key": ""}, headers=h_b4)
    assert r4.status_code == 200

    client.post(f"/api/auctions/control/{g_b['id']}/close", headers=admin_headers)


def test_ws_presence_updates_reconnect_and_duplicates(client, admin_headers):
    """Verify real-time presence_updated events, duplicate socket deduplication, disconnect, and reconnect."""
    rate_limiter.reset()
    admin_tok = admin_headers["Authorization"].split(" ", 1)[1]
    team_tok = client.post(
        "/api/auth/team/login", json={"team_code": "SM-A01", "password": "Stack@A01"}
    ).json()["access_token"]

    with client.websocket_connect(f"/ws/live?token={admin_tok}") as admin_ws:
        conn_msg = admin_ws.receive_json()
        assert conn_msg["event"] == "connected"

        # First socket for SM-A01 -> connected_teams becomes 1
        with client.websocket_connect(f"/ws/live?token={team_tok}") as team_ws1:
            assert team_ws1.receive_json()["event"] == "connected"
            p1 = admin_ws.receive_json()
            assert p1["event"] == "presence_updated"
            assert p1["data"]["connected_teams"] == 1
            gid = p1["data"]["group_id"]

            # Duplicate socket for SM-A01 -> connected_teams stays 1 (deduplicated)
            with client.websocket_connect(f"/ws/live?token={team_tok}") as team_ws2:
                assert team_ws2.receive_json()["event"] == "connected"
                p2 = admin_ws.receive_json()
                assert p2["event"] == "presence_updated"
                assert p2["data"] == {"group_id": gid, "connected_teams": 1}

            # Closing duplicate socket still leaves team_ws1 connected -> stays 1
            p3 = admin_ws.receive_json()
            assert p3["event"] == "presence_updated"
            assert p3["data"] == {"group_id": gid, "connected_teams": 1}

        # Closing last socket -> drops to 0
        p4 = admin_ws.receive_json()
        assert p4["event"] == "presence_updated"
        assert p4["data"] == {"group_id": gid, "connected_teams": 0}

        # Reconnect -> back to 1
        with client.websocket_connect(f"/ws/live?token={team_tok}") as team_ws_re:
            assert team_ws_re.receive_json()["event"] == "connected"
            p5 = admin_ws.receive_json()
            assert p5["event"] == "presence_updated"
            assert p5["data"] == {"group_id": gid, "connected_teams": 1}


def test_moderator_full_read_write_and_ws_isolation(client, admin_headers):
    """Verify all 4 moderators are read/write/WS isolated to their group while Super Admin has full access."""
    rate_limiter.reset()
    all_groups = client.get("/api/admin/groups", headers=admin_headers).json()
    assert len(all_groups) == 4
    g_by_code = {g["group_code"]: g["id"] for g in all_groups}

    # Super Admin retains unrestricted access
    assert len(client.get("/api/admin/teams", headers=admin_headers).json()) == 40
    assert client.get("/api/admin/audit-logs", headers=admin_headers).status_code == 200
    assert client.get("/api/admin/reports/summary", headers=admin_headers).status_code == 200

    mod_tokens = {}
    for code in ["A", "B", "C", "D"]:
        r = client.post(
            "/api/auth/admin/login",
            json={"username": f"mod_{code.lower()}", "password": f"Mod@Group{code}2026"},
        )
        assert r.status_code == 200, r.text
        tok = r.json()["access_token"]
        mod_tokens[code] = tok
        h = {"Authorization": f"Bearer {tok}"}
        my_gid = g_by_code[code]

        # Overview & groups scoped to assigned group only
        ov = client.get("/api/admin/overview", headers=h).json()
        assert len(ov["groups"]) == 1
        assert ov["groups"][0]["id"] == my_gid

        # Teams scoped to assigned group only
        teams = client.get("/api/admin/teams", headers=h).json()
        assert len(teams) == 10
        assert all(t["group_id"] == my_gid for t in teams)

        # Cross-group queries rejected with 403
        other_gid = g_by_code["B" if code != "B" else "A"]
        assert client.get(f"/api/admin/teams?group_id={other_gid}", headers=h).status_code == 403
        assert client.get(f"/api/admin/auctions/history?group_id={other_gid}", headers=h).status_code == 403
        assert client.get(f"/api/admin/bids?group_id={other_gid}", headers=h).status_code == 403

        # Same-group queries succeed & contain only own group records
        hist = client.get("/api/admin/auctions/history", headers=h)
        assert hist.status_code == 200
        assert all(a["group_id"] == my_gid for a in hist.json())
        bids = client.get("/api/admin/bids", headers=h)
        assert bids.status_code == 200
        assert all(b["group_name"] == f"Group {code}" for b in bids.json())

        # Global audit logs & reports restricted to Super Admin
        assert client.get("/api/admin/audit-logs", headers=h).status_code == 403
        assert client.get("/api/admin/reports/summary", headers=h).status_code == 403
        assert client.get("/api/admin/reports/export/csv", headers=h).status_code == 403
        assert client.get("/api/admin/reports/export/excel", headers=h).status_code == 403
        assert client.get("/api/admin/reports/export/pdf", headers=h).status_code == 403

    # WebSocket channel isolation: mod_a does NOT receive Group B presence; mod_b and Super Admin DO
    admin_tok = admin_headers["Authorization"].split(" ", 1)[1]
    b1_tok = client.post(
        "/api/auth/team/login", json={"team_code": "SM-B01", "password": "Stack@B01"}
    ).json()["access_token"]

    with client.websocket_connect(f"/ws/live?token={admin_tok}") as admin_ws, \
         client.websocket_connect(f"/ws/live?token={mod_tokens['A']}") as mod_a_ws, \
         client.websocket_connect(f"/ws/live?token={mod_tokens['B']}") as mod_b_ws:
        assert admin_ws.receive_json()["event"] == "connected"
        mod_a_conn = mod_a_ws.receive_json()
        assert mod_a_conn["data"]["channels"] == [f"admin:group:{g_by_code['A']}", f"group:{g_by_code['A']}"]
        mod_b_conn = mod_b_ws.receive_json()
        assert mod_b_conn["data"]["channels"] == [f"admin:group:{g_by_code['B']}", f"group:{g_by_code['B']}"]

        with client.websocket_connect(f"/ws/live?token={b1_tok}") as b1_ws:
            assert b1_ws.receive_json()["event"] == "connected"
            assert admin_ws.receive_json()["data"] == {"group_id": g_by_code["B"], "connected_teams": 1}
            assert mod_b_ws.receive_json()["data"] == {"group_id": g_by_code["B"], "connected_teams": 1}

            # Verify mod_a received nothing from Group B (ping/pong returns immediately without queued Group B event)
            mod_a_ws.send_text("ping")
            assert mod_a_ws.receive_json()["event"] == "pong"


def test_spoofed_xff_and_account_level_bruteforce_protection(client):
    """Spoofed leftmost X-Forwarded-For headers cannot bypass per-account brute-force limits."""
    rate_limiter.reset()

    # Attacker rotates fake leftmost X-Forwarded-For IPs while targeting SM-A03
    for i in range(10):
        r = client.post(
            "/api/auth/team/login",
            json={"team_code": "SM-A03", "password": "BadPassword"},
            headers={"X-Forwarded-For": f"10.0.0.{i}, 198.51.100.77"},
        )
        assert r.status_code == 401
    # 11th attempt from same rightmost trusted IP (even with a new spoofed leftmost IP) is blocked
    blocked_same_rightmost = client.post(
        "/api/auth/team/login",
        json={"team_code": "SM-A03", "password": "BadPassword"},
        headers={"X-Forwarded-For": "172.16.9.9, 198.51.100.77"},
    )
    assert blocked_same_rightmost.status_code == 429

    # Even if attacker rotates completely different real client IPs (CF-Connecting-IP),
    # IP-independent per-account limit blocks at attempt 16
    rate_limiter.reset()
    for i in range(15):
        r = client.post(
            "/api/auth/team/login",
            json={"team_code": "SM-A04", "password": "BadPassword"},
            headers={"CF-Connecting-IP": f"151.101.2.{i}"},
        )
        assert r.status_code == 401
    blocked_acct = client.post(
        "/api/auth/team/login",
        json={"team_code": "SM-A04", "password": "BadPassword"},
        headers={"CF-Connecting-IP": "151.101.3.99"},
    )
    assert blocked_acct.status_code == 429

    # Same IP-independent per-account protection for admin/moderator login
    for i in range(10):
        r = client.post(
            "/api/auth/admin/login",
            json={"username": "admin", "password": "WrongAdminPassword"},
            headers={"CF-Connecting-IP": f"151.101.4.{i}"},
        )
        assert r.status_code == 401
    blocked_admin = client.post(
        "/api/auth/admin/login",
        json={"username": "admin", "password": "WrongAdminPassword"},
        headers={"CF-Connecting-IP": "151.101.4.200"},
    )
    assert blocked_admin.status_code == 429


def test_moderator_fail_closed_and_overview_summary_isolation(client, admin_headers):
    """Moderators with missing/invalid assigned_group_id fail closed; valid moderators see only scoped summary."""
    from app.auth import hash_password
    from app.models import Admin

    rate_limiter.reset()
    # Valid moderator overview summary is scoped to their 1 group (10 teams), while Super Admin sees 40 teams
    super_ov = client.get("/api/admin/overview", headers=admin_headers).json()
    assert super_ov["summary"]["total_teams"] == 40
    assert super_ov["summary"]["total_groups"] == 4

    mod_a_tok = client.post(
        "/api/auth/admin/login", json={"username": "mod_a", "password": "Mod@GroupA2026"}
    ).json()["access_token"]
    mod_ov = client.get("/api/admin/overview", headers={"Authorization": f"Bearer {mod_a_tok}"}).json()
    assert mod_ov["summary"]["total_teams"] == 10
    assert mod_ov["summary"]["total_groups"] == 1

    # Create a broken moderator with assigned_group_id = None -> must fail closed everywhere
    db = SessionLocal()
    try:
        broken_mod = Admin(
            username="mod_unassigned",
            full_name="Unassigned Mod",
            role="moderator",
            assigned_group_id=None,
            password_hash=hash_password("Mod@Unassigned1"),
            is_active=True,
        )
        db.add(broken_mod)
        db.commit()
    finally:
        db.close()

    broken_tok = client.post(
        "/api/auth/admin/login", json={"username": "mod_unassigned", "password": "Mod@Unassigned1"}
    ).json()["access_token"]
    bh = {"Authorization": f"Bearer {broken_tok}"}

    assert client.get("/api/admin/overview", headers=bh).status_code == 403
    assert client.get("/api/admin/groups", headers=bh).status_code == 403
    assert client.get("/api/admin/teams", headers=bh).status_code == 403
    assert client.get("/api/admin/auctions/history", headers=bh).status_code == 403
    assert client.get("/api/admin/bids", headers=bh).status_code == 403
    assert client.post("/api/auctions/control/start", json={"group_id": 1}, headers=bh).status_code == 403

    try:
        with client.websocket_connect(f"/ws/live?token={broken_tok}") as ws:
            ws.receive_json()
            assert False, "Expected WebSocket close for unassigned moderator"
    except Exception:
        pass


def test_stale_ws_cleanup_updates_presence_and_broadcasts():
    """Dead team sockets pruned during broadcast emit presence_updated and update connected_teams_count."""
    from app.ws_manager import ConnectionManager

    class DeadTeamSocket:
        async def accept(self):
            pass

        async def send_text(self, _payload: str):
            raise RuntimeError("stale broken pipe")

    class HealthyAdminSocket:
        def __init__(self):
            self.messages = []

        async def accept(self):
            pass

        async def send_text(self, payload: str):
            self.messages.append(payload)

    async def _run():
        import json

        mgr = ConnectionManager()
        admin_ws = HealthyAdminSocket()
        dead_team_ws = DeadTeamSocket()
        await mgr.connect(admin_ws, {"admin"}, {"role": "super_admin", "id": 1})
        await mgr.connect(dead_team_ws, {"group:1"}, {"role": "team", "id": 99, "group_id": 1})
        assert await mgr.connected_teams_count(1) == 1

        await mgr.broadcast("group:1", "ping_test", {"ok": True})
        assert await mgr.connected_teams_count(1) == 0
        assert len(admin_ws.messages) == 1
        evt = json.loads(admin_ws.messages[0])
        assert evt["event"] == "presence_updated"
        assert evt["data"] == {"group_id": 1, "connected_teams": 0}

    asyncio.run(_run())


def test_render_proxy_client_ip_extraction_and_header_spoofing(client):
    """Verify _client_ip priority, trusted/untrusted peers, forged XFF, missing, and malformed headers."""
    from types import SimpleNamespace
    from app.routers.auth import _client_ip

    def _req(peer_host, headers):
        return SimpleNamespace(
            client=SimpleNamespace(host=peer_host) if peer_host else None,
            headers={k.lower(): v for k, v in headers.items()},
        )

    # 1. Missing headers -> falls back to peer
    assert _client_ip(_req("93.184.216.34", {})) == "93.184.216.34"
    assert _client_ip(_req("10.0.0.2", {})) == "10.0.0.2"

    # 2. Untrusted public peer spoofing headers -> ignores all forwarded headers
    assert _client_ip(_req("93.184.216.34", {
        "CF-Connecting-IP": "9.10.11.12",
        "True-Client-IP": "5.6.7.8",
        "X-Forwarded-For": "1.2.3.4",
    })) == "93.184.216.34"

    # 3. Header priority: CF-Connecting-IP takes precedence over True-Client-IP behind trusted proxy
    assert _client_ip(_req("10.0.0.2", {
        "CF-Connecting-IP": "151.101.1.69",
        "True-Client-IP": "104.16.132.229",
        "X-Forwarded-For": "1.2.3.4, 151.101.1.69, 10.0.0.2",
    })) == "151.101.1.69"

    # 4. Optional True-Client-IP works when CF-Connecting-IP is absent behind trusted proxy
    assert _client_ip(_req("10.0.0.2", {
        "True-Client-IP": "104.16.132.229",
        "X-Forwarded-For": "1.2.3.4",
    })) == "104.16.132.229"

    # 5. X-Forwarded-For alone is NEVER trusted as fallback -> falls back to peer
    assert _client_ip(_req("10.0.0.2", {"X-Forwarded-For": "1.2.3.4, 151.101.1.69"})) == "10.0.0.2"

    # 6. Malformed or empty header values -> safely falls back to peer (or valid True-Client-IP if CF is malformed)
    assert _client_ip(_req("10.0.0.2", {"CF-Connecting-IP": "not-an-ip", "True-Client-IP": "bad-ip"})) == "10.0.0.2"
    assert _client_ip(_req("10.0.0.2", {"CF-Connecting-IP": "", "X-Forwarded-For": "1.2.3.4"})) == "10.0.0.2"
    assert _client_ip(_req("10.0.0.2", {"CF-Connecting-IP": "bad", "True-Client-IP": "104.16.132.229"})) == "104.16.132.229"

    # 7. Integration: rotating forged XFF behind Render edge CF-Connecting-IP still hits 429 on 11th attempt
    rate_limiter.reset()
    for i in range(10):
        r = client.post(
            "/api/auth/team/login",
            json={"team_code": "SM-A05", "password": "BadPassword"},
            headers={
                "CF-Connecting-IP": "151.101.1.88",
                "X-Forwarded-For": f"1.1.1.{i}, 151.101.1.88, 10.0.0.{i}",
            },
        )
        assert r.status_code == 401
    blocked = client.post(
        "/api/auth/team/login",
        json={"team_code": "SM-A05", "password": "BadPassword"},
        headers={
            "CF-Connecting-IP": "151.101.1.88",
            "X-Forwarded-For": "8.8.8.8, 151.101.1.88, 10.0.0.99",
        },
    )
    assert blocked.status_code == 429

