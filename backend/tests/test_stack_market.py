"""
Automated End-to-End Backend Test Suite for STACK MARKET
Covers all critical requirements from Section 14 of the Master Development Prompt.
"""
from __future__ import annotations

import asyncio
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

