from __future__ import annotations

import ipaddress
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy.orm import Session

from app.auth import create_access_token, get_current_principal, verify_password
from app.database import get_db
from app.models import Admin, Group, Team
from app.rate_limit import rate_limiter
from app.schemas import AdminLoginRequest, TeamLoginRequest

router = APIRouter(prefix="/api/auth", tags=["auth"])


def _set_auth_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        key="sm_token",
        value=token,
        httponly=True,
        samesite="lax",
        max_age=60 * 60 * 12,
        path="/",
    )


def _parse_ip(raw: Optional[str]) -> Optional[str]:
    if not raw:
        return None
    try:
        return str(ipaddress.ip_address(raw.strip()))
    except ValueError:
        return None


def _is_trusted_proxy(host: Optional[str]) -> bool:
    """Only trust proxy headers when the immediate TCP peer is a local/private/CGNAT proxy (or TestClient)."""
    if not host:
        return False
    if host == "testclient":
        return True
    try:
        ip = ipaddress.ip_address(host)
        return ip.is_private or ip.is_loopback or ip.is_link_local
    except ValueError:
        return False


def _client_ip(request: Request) -> str:
    peer = request.client.host if request.client else None
    if not _is_trusted_proxy(peer):
        return _parse_ip(peer) or (peer or "unknown")

    # Prioritize Cloudflare/Render edge headers (True-Client-IP is optional);
    # never fall back to arbitrary X-Forwarded-For entries.
    for hdr in ("cf-connecting-ip", "true-client-ip"):
        edge_ip = _parse_ip(request.headers.get(hdr))
        if edge_ip:
            return edge_ip

    return _parse_ip(peer) or (peer or "unknown")


@router.post("/team/login")
def team_login(
    body: TeamLoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    client_ip = _client_ip(request)
    code = body.team_code.strip().upper()
    # IP-independent per-account limit blocks brute force even with spoofed/rotated IPs
    rate_limiter.check(f"login_acct:{code}", max_requests=15, window_seconds=60)
    # Per-(IP, account) + generous campus NAT IP ceiling allows 40+ teams on shared Wi-Fi
    rate_limiter.check(f"login:{client_ip}:{code}", max_requests=10, window_seconds=60)
    rate_limiter.check(f"login_ip:{client_ip}", max_requests=200, window_seconds=60)

    team = db.query(Team).filter(Team.team_code == code).first()
    if not team or not verify_password(body.password, team.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid Team ID or password.")
    if not team.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="This team account has been disabled by the administrator.")

    group = db.query(Group).filter(Group.id == team.group_id).first()
    token = create_access_token(
        {"sub": str(team.id), "role": "team", "team_code": team.team_code, "group_id": team.group_id}
    )
    _set_auth_cookie(response, token)
    return {
        "access_token": token,
        "token_type": "bearer",
        "role": "team",
        "user": {
            "id": team.id,
            "team_code": team.team_code,
            "team_name": team.team_name,
            "group_id": team.group_id,
            "group_code": group.group_code if group else "",
            "group_name": group.group_name if group else "",
            "wallet_balance": team.wallet_balance,
            "starting_budget": team.starting_budget,
        },
    }


@router.post("/admin/login")
def admin_login(
    body: AdminLoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    client_ip = _client_ip(request)
    username = body.username.strip()
    rate_limiter.check(f"admin_acct:{username}", max_requests=10, window_seconds=60)
    rate_limiter.check(f"admin_login:{client_ip}:{username}", max_requests=10, window_seconds=60)
    rate_limiter.check(f"admin_login_ip:{client_ip}", max_requests=60, window_seconds=60)

    admin = db.query(Admin).filter(Admin.username == username).first()
    if not admin or not verify_password(body.password, admin.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid admin username or password.")
    if not admin.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin account is disabled.")

    assigned_group = (
        db.query(Group).filter(Group.id == admin.assigned_group_id).first()
        if admin.assigned_group_id
        else None
    )
    token = create_access_token(
        {
            "sub": str(admin.id),
            "role": admin.role,
            "username": admin.username,
            "assigned_group_id": admin.assigned_group_id,
        }
    )
    _set_auth_cookie(response, token)
    return {
        "access_token": token,
        "token_type": "bearer",
        "role": admin.role,
        "user": {
            "id": admin.id,
            "username": admin.username,
            "email": admin.email,
            "full_name": admin.full_name,
            "role": admin.role,
            "assigned_group_id": admin.assigned_group_id,
            "assigned_group_code": assigned_group.group_code if assigned_group else None,
            "assigned_group_name": assigned_group.group_name if assigned_group else None,
        },
    }


@router.post("/logout")
def logout(response: Response) -> Dict[str, str]:
    response.delete_cookie("sm_token", path="/")
    return {"status": "logged_out"}


@router.get("/me")
def get_me(principal: Dict[str, Any] = Depends(get_current_principal), db: Session = Depends(get_db)) -> Dict[str, Any]:
    role = principal["role"]
    if role == "team":
        team: Team = principal["team"]
        group = db.query(Group).filter(Group.id == team.group_id).first()
        return {
            "role": "team",
            "user": {
                "id": team.id,
                "team_code": team.team_code,
                "team_name": team.team_name,
                "group_id": team.group_id,
                "group_code": group.group_code if group else "",
                "group_name": group.group_name if group else "",
                "wallet_balance": team.wallet_balance,
                "starting_budget": team.starting_budget,
            },
        }
    admin: Admin = principal["admin"]
    assigned_group = (
        db.query(Group).filter(Group.id == admin.assigned_group_id).first()
        if admin.assigned_group_id
        else None
    )
    return {
        "role": admin.role,
        "user": {
            "id": admin.id,
            "username": admin.username,
            "email": admin.email,
            "full_name": admin.full_name,
            "role": admin.role,
            "assigned_group_id": admin.assigned_group_id,
            "assigned_group_code": assigned_group.group_code if assigned_group else None,
            "assigned_group_name": assigned_group.group_name if assigned_group else None,
        },
    }
