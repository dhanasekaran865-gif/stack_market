from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional

import bcrypt
import jwt
from fastapi import Depends, HTTPException, Request, WebSocket, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.config import get_jwt_secret, get_settings
from app.database import get_db
from app.models import Admin, Team

bearer_scheme = HTTPBearer(auto_error=False)


def hash_password(password: str) -> str:
    rounds = max(4, min(14, get_settings().BCRYPT_ROUNDS))
    salt = bcrypt.gensalt(rounds=rounds)
    return bcrypt.hashpw(password.encode("utf-8"), salt).decode("utf-8")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    try:
        return bcrypt.checkpw(plain_password.encode("utf-8"), hashed_password.encode("utf-8"))
    except Exception:
        return False


def create_access_token(payload: Dict[str, Any], expires_minutes: Optional[int] = None) -> str:
    settings = get_settings()
    expire = datetime.now(timezone.utc) + timedelta(minutes=expires_minutes or settings.JWT_EXPIRE_MINUTES)
    to_encode = {**payload, "exp": expire, "iat": datetime.now(timezone.utc)}
    return jwt.encode(to_encode, get_jwt_secret(), algorithm=settings.JWT_ALGORITHM)


def decode_access_token(token: str) -> Dict[str, Any]:
    settings = get_settings()
    try:
        return jwt.decode(token, get_jwt_secret(), algorithms=[settings.JWT_ALGORITHM])
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Session expired. Please log in again.")
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid authentication token.")


def _extract_token(request: Request, credentials: Optional[HTTPAuthorizationCredentials]) -> Optional[str]:
    if credentials and credentials.credentials:
        return credentials.credentials
    cookie_token = request.cookies.get("sm_token")
    if cookie_token:
        return cookie_token
    return None


def get_current_principal(
    request: Request,
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    token = _extract_token(request, credentials)
    if not token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required.")
    payload = decode_access_token(token)
    role = payload.get("role")
    sub = payload.get("sub")
    if not role or sub is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Malformed token.")

    if role in ("super_admin", "moderator"):
        admin = db.query(Admin).filter(Admin.id == int(sub), Admin.is_active.is_(True)).first()
        if not admin:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Admin account not found or disabled.")
        return {"role": admin.role, "admin": admin, "id": admin.id, "username": admin.username}

    if role == "team":
        team = db.query(Team).filter(Team.id == int(sub), Team.is_active.is_(True)).first()
        if not team:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Team account not found or disabled.")
        return {
            "role": "team",
            "team": team,
            "id": team.id,
            "team_code": team.team_code,
            "group_id": team.group_id,
        }

    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Unsupported account role.")


def require_admin(principal: Dict[str, Any] = Depends(get_current_principal)) -> Admin:
    if principal.get("role") not in ("super_admin", "moderator"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Administrator access required.")
    return principal["admin"]


def require_super_admin(principal: Dict[str, Any] = Depends(get_current_principal)) -> Admin:
    if principal.get("role") != "super_admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Super Admin privileges required.")
    return principal["admin"]


def require_admin_for_group(admin: Admin, group_id: int) -> None:
    if admin.role == "moderator":
        if admin.assigned_group_id is None or admin.assigned_group_id != group_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied: You are only authorized to control your assigned group.",
            )


def require_moderator_group_id(admin: Admin) -> Optional[int]:
    """Return assigned_group_id for moderators (failing closed if missing), or None for super_admin."""
    if admin.role == "moderator":
        if admin.assigned_group_id is None:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Moderator account has no assigned group.",
            )
        return admin.assigned_group_id
    return None


def require_team(principal: Dict[str, Any] = Depends(get_current_principal)) -> Team:
    if principal.get("role") != "team":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Team participant access required.")
    return principal["team"]


def verify_ws_token(token: Optional[str], db: Session) -> Optional[Dict[str, Any]]:
    if not token:
        return None
    try:
        payload = decode_access_token(token)
    except HTTPException:
        return None
    role = payload.get("role")
    sub = payload.get("sub")
    if role in ("super_admin", "moderator") and sub is not None:
        admin = db.query(Admin).filter(Admin.id == int(sub), Admin.is_active.is_(True)).first()
        if admin:
            return {
                "role": admin.role,
                "id": admin.id,
                "username": admin.username,
                "assigned_group_id": admin.assigned_group_id,
            }
    if role == "team" and sub is not None:
        team = db.query(Team).filter(Team.id == int(sub), Team.is_active.is_(True)).first()
        if team:
            return {"role": "team", "id": team.id, "team_code": team.team_code, "group_id": team.group_id}
    return None
