from __future__ import annotations

from typing import Optional, Set

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.auth import verify_ws_token
from app.database import SessionLocal
from app.ws_manager import demo_ws_manager, ws_manager

router = APIRouter(tags=["websocket"])


@router.websocket("/ws/public")
async def ws_public(websocket: WebSocket):
    await ws_manager.connect(websocket, {"public"}, {"role": "public"})
    try:
        while True:
            msg = await websocket.receive_text()
            if msg == "ping":
                await websocket.send_text('{"event":"pong","data":{}}')
    except WebSocketDisconnect:
        await ws_manager.disconnect(websocket)
    except Exception:
        await ws_manager.disconnect(websocket)


@router.websocket("/ws/live")
async def ws_live(websocket: WebSocket, token: Optional[str] = None):
    if not token:
        token = websocket.cookies.get("sm_token")
    db = SessionLocal()
    try:
        principal = verify_ws_token(token, db)
    finally:
        db.close()

    if not principal:
        await websocket.close(code=4401, reason="Unauthorized")
        return

    channels: Set[str] = set()
    if principal["role"] in ("super_admin", "moderator"):
        channels.update({"admin", "public"})
    elif principal["role"] == "team":
        channels.add(f"group:{principal['group_id']}")
        channels.add(f"team:{principal['id']}")
    else:
        await websocket.close(code=4403, reason="Forbidden")
        return

    await ws_manager.connect(websocket, channels, principal)
    try:
        await websocket.send_json({"event": "connected", "data": {"role": principal["role"], "channels": sorted(channels)}})
        while True:
            msg = await websocket.receive_text()
            if msg == "ping":
                await websocket.send_text('{"event":"pong","data":{}}')
    except WebSocketDisconnect:
        await ws_manager.disconnect(websocket)
    except Exception:
        await ws_manager.disconnect(websocket)


@router.websocket("/ws/demo")
async def ws_demo(websocket: WebSocket):
    await demo_ws_manager.connect(websocket, {"admin", "public"}, {"role": "demo"})
    try:
        while True:
            msg = await websocket.receive_text()
            if msg == "ping":
                await websocket.send_text('{"event":"pong","data":{}}')
    except WebSocketDisconnect:
        await demo_ws_manager.disconnect(websocket)
    except Exception:
        await demo_ws_manager.disconnect(websocket)
