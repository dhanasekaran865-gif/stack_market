from __future__ import annotations

from typing import Any, Dict

from fastapi import APIRouter

from app.demo_service import (
    get_demo_snapshot,
    reset_demo_db,
    start_demo_simulation,
    stop_demo_simulation,
)

router = APIRouter(prefix="/api/demo", tags=["demo"])


@router.get("/state")
def demo_state() -> Dict[str, Any]:
    return get_demo_snapshot()


@router.post("/start")
async def demo_start() -> Dict[str, Any]:
    start_demo_simulation()
    return {"status": "simulation_started", "snapshot": get_demo_snapshot()}


@router.post("/stop")
async def demo_stop() -> Dict[str, Any]:
    stop_demo_simulation()
    return {"status": "simulation_stopped", "snapshot": get_demo_snapshot()}


@router.post("/reset")
def demo_reset() -> Dict[str, Any]:
    res = reset_demo_db()
    return {**res, "snapshot": get_demo_snapshot()}
