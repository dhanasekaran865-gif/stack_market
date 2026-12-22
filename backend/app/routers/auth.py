from __future__ import annotations

from typing import Any, Dict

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


@router.post("/team/login")
def team_login(
    body: TeamLoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    client_ip = request.client.host if request.client else "unknown"
    rate_limiter.check(f"login:{client_ip}", max_requests=30, window_seconds=60)

    code = body.team_code.strip().upper()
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
    client_ip = request.client.host if request.client else "unknown"
    rate_limiter.check(f"admin_login:{client_ip}", max_requests=20, window_seconds=60)

    admin = db.query(Admin).filter(Admin.username == body.username.strip()).first()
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
